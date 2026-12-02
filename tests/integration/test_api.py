"""API contra PostgreSQL real (D5, D6-D8, D10, D11, D13, D15)."""
import time
from datetime import datetime, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.db import make_api_engine
from app.ingest import ingest, parse_export
from tests.integration.conftest import api_client, count_statements, read_only_guard

T0 = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)

SEED = [
    # id, nombre, precio, en stock, categorías
    (1, "Pedal Boss DS-1", "59.90", True, ["pedales"]),
    (2, "Pedal 100%_Wah", "120.00", False, ["pedales", "wah"]),
    (3, "Guitarra Fender", "900.00", True, ["guitarras"]),
    (4, "Cable Plug", "5.00", True, ["accesorios"]),
    (5, "Pedal Ibanez", "80.00", True, ["pedales"]),
]


def seed(engine, rows=SEED):
    ingest(engine, parse_export({
        "store": "importmusic-ec",
        "scraped_at": T0.isoformat(),
        "products": [
            {"id": i, "name": n, "price": p, "currency": "USD", "url": f"https://x/{i}",
             "in_stock": s, "categories": c}
            for i, n, p, s, c in rows
        ],
    }))


def get(client, url):
    r = client.get(url)
    assert r.status_code == 200, r.text
    return r.json()


def names(page):
    return [i["name"] for i in page["items"]]


def test_health_and_stores(client, db):
    seed(db)
    assert get(client, "/health") == {"status": "ok"}
    stores = get(client, "/stores")
    assert [s["slug"] for s in stores] == ["importmusic-ec"]


def test_pagination_is_disjoint_with_stable_total(client, db):
    seed(db)
    a = get(client, "/products?limit=2&offset=0")
    b = get(client, "/products?limit=2&offset=2")
    assert a["total"] == b["total"] == 5
    assert not {i["id"] for i in a["items"]} & {i["id"] for i in b["items"]}
    assert [i["id"] for i in a["items"]] == sorted(i["id"] for i in a["items"])
    assert (a["limit"], a["offset"]) == (2, 0)
    assert get(client, "/products?offset=100")["items"] == []


def test_sort_orders(client, db):
    seed(db)
    with db.begin() as conn:  # producto sin ofertas: va al final en sort=price
        conn.execute(text("INSERT INTO products (name) VALUES ('Sin ofertas')"))
    assert names(get(client, "/products?sort=name"))[:2] == ["Cable Plug", "Guitarra Fender"]
    assert names(get(client, "/products?sort=-name"))[0] == "Sin ofertas"
    assert names(get(client, "/products?sort=price"))[:2] == ["Cable Plug", "Pedal Boss DS-1"]
    assert names(get(client, "/products?sort=price"))[-1] == "Sin ofertas"
    assert names(get(client, "/products?sort=-price"))[0] == "Guitarra Fender"
    assert names(get(client, "/products?sort=-price"))[-1] == "Sin ofertas"
    newest = get(client, "/products?sort=newest")["items"]
    assert newest[0]["id"] == 6  # created_at más reciente
    assert get(client, "/offers?sort=-price")["items"][0]["external_id"] == "3"


def test_product_filters(client, db):
    seed(db)
    assert names(get(client, "/products?q=pedal")) == [
        "Pedal Boss DS-1", "Pedal 100%_Wah", "Pedal Ibanez"]
    assert names(get(client, "/products?store=importmusic-ec"))
    assert get(client, "/products?store=otra")["total"] == 0
    assert get(client, "/products?source_category=pedales")["total"] == 3
    assert get(client, "/products?source_category=wah")["total"] == 1
    assert get(client, "/products?min_price=80&max_price=120")["total"] == 2
    assert get(client, "/products?in_stock=false")["total"] == 1
    assert names(get(client, "/products?source_category=pedales&in_stock=true&max_price=70")) == [
        "Pedal Boss DS-1"]


@pytest.mark.parametrize("q,expected", [
    ("%", ["Pedal 100%_Wah"]), ("_", ["Pedal 100%_Wah"]), ("\\", []),
    ("'; DROP TABLE offers; --", []), ("100%_", ["Pedal 100%_Wah"]),
])
def test_q_wildcards_are_literal(client, db, q, expected):
    seed(db)
    from urllib.parse import quote
    assert names(get(client, f"/products?q={quote(q)}")) == expected
    assert [o["original_name"] for o in get(client, f"/offers?q={quote(q)}")["items"]] == expected


def test_offer_filters_and_product_offers(client, db):
    seed(db)
    assert get(client, "/offers")["total"] == 5
    assert get(client, "/offers?product_id=3")["items"][0]["external_id"] == "3"
    assert get(client, "/offers?source_category=accesorios")["total"] == 1
    assert get(client, "/offers?min_price=100")["total"] == 2
    assert get(client, "/offers?in_stock=false")["total"] == 1
    assert get(client, "/offers?store=nope")["total"] == 0
    page = get(client, "/products/1/offers")
    assert page["total"] == 1 and page["items"][0]["store"]["slug"] == "importmusic-ec"


def test_404_and_422(client, db):
    seed(db)
    assert client.get("/products/999").status_code == 404
    assert client.get("/products/999/offers").status_code == 404
    assert client.get("/products?min_price=9&max_price=1").status_code == 422


def test_prices_are_strings_with_two_decimals(client, db):
    seed(db)
    body = client.get("/products?sort=-price").text
    assert '"current_price":"900.00"' in body and '"current_price":"5.00"' in body
    assert '"current_price":"59.90"' in client.get("/offers?product_id=1").text
    assert '"current_price":"59.90"' in client.get("/products/1").text


def test_best_offer_rule(client, db):
    """D11: misma moneda que la oferta de menor id; stock primero; luego precio y id."""
    seed(db)
    with db.begin() as conn:
        conn.execute(text("INSERT INTO stores (slug, name, website_url) VALUES ('s2', 'S2', 'x')"))
        ts = "'2026-01-01T12:00:00Z'"
        rows = [  # producto 1: store 2
            ("a", "9.00", "USD", False), ("b", "1.00", "EUR", True),
            ("c", "70.00", "USD", True), ("d", "70.00", "USD", True),
        ]
        for ext, price, cur, stock in rows:
            conn.execute(text(
                "INSERT INTO offers (product_id, store_id, external_id, original_name, "
                "current_price, currency, product_url, in_stock, source_categories, "
                f"first_seen_at, last_checked_at) VALUES (1, 2, '{ext}', 'n', {price}, "
                f"'{cur}', 'u', {stock}, '{{}}', {ts}, {ts})"))
    best = get(client, "/products/1")["best_offer"]
    # 59.90 (stock, USD, id menor) gana a 9.00 sin stock, a EUR y a 70.00.
    assert best == {"current_price": "59.90", "currency": "USD", "in_stock": True,
                    "store_slug": "importmusic-ec"}
    assert get(client, "/products/1/offers")["total"] == 5
    assert get(client, "/products?min_price=50&max_price=60")["total"] == 1
    assert get(client, "/products?max_price=5")["total"] == 1  # solo el cable


def test_total_matches_filtered_set_and_statement_count_is_constant(db):
    queries = ["", "?q=pedal", "?store=importmusic-ec", "?source_category=pedales",
               "?min_price=10&max_price=500", "?in_stock=true", "?sort=price",
               "?sort=-price&in_stock=true&source_category=pedales", "?limit=100"]

    def run(n):
        seed(db, [(i, f"Pedal {i}", f"{10 + i}.00", i % 2 == 0, ["pedales"])
                  for i in range(1, n + 1)])
        counts = {}
        with api_client(db) as client:
            for q in queries:
                with count_statements(db) as stmts:
                    body = client.get("/products" + q).json()
                counts[q] = len(stmts)
                # `total` coincide con el conjunto filtrado completo (D13).
                everything = client.get(
                    "/products" + (q + "&" if q else "?") + "limit=100"
                ).json()
                assert body["total"] == everything["total"] == len(everything["items"])
            with count_statements(db) as stmts:
                client.get("/offers?sort=price")
            counts["offers"] = len(stmts)
        return counts

    small = run(5)
    with db.begin() as conn:
        conn.execute(text("TRUNCATE offers, products, stores RESTART IDENTITY CASCADE"))
    large = run(22)
    assert small == large
    assert all(v <= 3 for v in small.values())


def test_api_never_writes(db):
    seed(db)

    def snapshot():
        with db.connect() as c:
            return [c.execute(text(f"SELECT * FROM {t} ORDER BY id")).all()
                    for t in ("stores", "products", "offers")]

    before = snapshot()
    urls = ["/health", "/stores", "/products", "/products/1", "/products/1/offers",
            "/offers", "/products?q=x&sort=price", "/products/999", "/offers?sort=bad"]
    with api_client(db) as client, read_only_guard(db):
        for u in urls:
            assert client.get(u).status_code in (200, 404, 422), u
    assert snapshot() == before


def test_read_only_guard_blocks_writes(db):
    with read_only_guard(db):
        with pytest.raises(AssertionError):
            with db.begin() as conn:
                conn.execute(text("DELETE FROM offers"))


# --- Timeouts y errores de base de datos (D5, D10) ---------------------------


def test_api_engine_applies_statement_timeout(test_url):
    eng = make_api_engine(test_url, statement_timeout_ms=200)
    try:
        with eng.connect() as conn:
            assert conn.execute(text("SHOW statement_timeout")).scalar() == "200ms"
            with pytest.raises(OperationalError):
                conn.execute(text("SELECT pg_sleep(2)"))
    finally:
        eng.dispose()


def test_health_503_when_database_unreachable(test_url):
    bad = make_api_engine("postgresql+psycopg://u:SECRETPW@127.0.0.1:1/nope", connect_timeout=1)
    try:
        with api_client(bad) as client:
            start = time.monotonic()
            r = client.get("/health/ready")
            assert time.monotonic() - start < 10
        assert r.status_code == 503
        assert r.json() == {"detail": "database unavailable"}
        assert "SECRETPW" not in r.text and "127.0.0.1" not in r.text
    finally:
        bad.dispose()


def test_503_on_any_route_when_database_fails(test_url):
    bad = make_api_engine("postgresql+psycopg://u:p@127.0.0.1:1/nope", connect_timeout=1)
    try:
        with api_client(bad) as client:
            for url in ("/stores", "/products", "/products/1", "/offers"):
                r = client.get(url)
                assert r.status_code == 503, url
                assert r.json() == {"detail": "database unavailable"}
    finally:
        bad.dispose()


def test_health_503_when_pool_exhausted(test_url):
    eng = make_api_engine(test_url, pool_size=1, max_overflow=0, pool_timeout=1)
    try:
        held = eng.connect()  # agota el pool
        try:
            with api_client(eng) as client:
                start = time.monotonic()
                r = client.get("/health/ready")
                assert time.monotonic() - start < 10
            assert r.status_code == 503
            assert r.json() == {"detail": "database unavailable"}
        finally:
            held.close()
    finally:
        eng.dispose()


def test_health_503_when_statement_times_out(test_url):
    eng = make_api_engine(test_url, statement_timeout_ms=100)
    from app.api.main import app
    from app.api.deps import get_session
    from app.db import make_session_factory
    factory = make_session_factory(eng)

    def slow():
        s = factory()
        try:
            s.execute(text("SELECT pg_sleep(1)"))  # supera el timeout: lanza OperationalError
            yield s
        finally:
            s.close()

    from fastapi.testclient import TestClient
    app.dependency_overrides[get_session] = slow
    try:
        r = TestClient(app, raise_server_exceptions=False).get("/health/ready")
    finally:
        app.dependency_overrides.pop(get_session, None)
        eng.dispose()
    assert r.status_code == 503 and r.json() == {"detail": "database unavailable"}


# --- v0.9 D5/D18 -----------------------------------------------------------------

def test_liveness_does_not_touch_the_database(test_url):
    bad = make_api_engine("postgresql+psycopg://u:p@127.0.0.1:1/nope", connect_timeout=1)
    try:
        with api_client(bad) as client:
            assert client.get("/health").json() == {"status": "ok"}
    finally:
        bad.dispose()


def test_ready_ok_and_detects_pending_migrations(client, db):
    assert client.get("/health/ready").json() == {"status": "ok"}
    with db.begin() as c:
        head = c.execute(text("SELECT version_num FROM alembic_version")).scalar()
        c.execute(text("UPDATE alembic_version SET version_num = 'b1e6c0a3d5f7'"))
    try:
        r = client.get("/health/ready")
        assert r.status_code == 503 and r.json() == {"detail": "migrations pending"}
    finally:
        with db.begin() as c:
            c.execute(text("UPDATE alembic_version SET version_num = :h"), {"h": head})
