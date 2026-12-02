"""Endpoints de historial, estadísticas y cambios (v0.6, D7, D14, D15, D17)."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app.ingest import ingest
from tests.integration.test_history_ingest import export

NOW = datetime.now(timezone.utc).replace(microsecond=0)
T = [NOW - timedelta(days=d) for d in (30, 20, 10, 2, 1)]


def get(client, url):
    r = client.get(url)
    assert r.status_code == 200, r.text
    return r.json()


def ids(db):
    with db.connect() as c:
        offer = c.execute(text("SELECT id, product_id FROM offers WHERE external_id='1'")).one()
    return offer.id, offer.product_id


def seed(db):
    """Oferta 1: 90 → 80 → 80 sin stock → 95 → 80 (empata el mínimo)."""
    for ts, price, stock in zip(T, ("90.00", "80.00", "80.00", "95.00", "80.00"),
                                (True, True, False, False, False)):
        ingest(db, export([(1, "PEDAL BOSS DS-1", price, "USD", stock)], ts))


def test_offer_history_is_ascending_and_paginated(client, db):
    seed(db)
    oid, _ = ids(db)
    body = get(client, f"/offers/{oid}/history?limit=2&offset=1")
    assert body["total"] == 5 and (body["limit"], body["offset"]) == (2, 1)
    assert [(p["price"], p["in_stock"]) for p in body["items"]] == [("80.00", True), ("80.00", False)]


def test_offer_history_404(client, db):
    assert client.get("/offers/999/history").status_code == 404


def test_price_stats_ties_and_currencies(client, db):
    seed(db)
    oid, pid = ids(db)
    with db.begin() as c:
        c.execute(text("INSERT INTO price_history (offer_id, observed_at, price, currency, in_stock) "
                       "VALUES (:o, :t, 3.00, 'EUR', true)"), {"o": oid, "t": NOW})
    stats = {s["currency"]: s for s in get(client, f"/products/{pid}/price-stats")["stats"]}
    usd = stats["USD"]
    assert (usd["min_price"], usd["max_price"], usd["first_price"], usd["last_price"]) == (
        "80.00", "95.00", "90.00", "80.00")
    assert datetime.fromisoformat(usd["min_at"]) == T[1]  # D17: el mínimo más antiguo
    assert usd["points"] == 5
    assert stats["EUR"]["points"] == 1 and stats["EUR"]["min_price"] == stats["EUR"]["max_price"] == "3.00"


def test_price_stats_without_history_and_404(client, db):
    with db.begin() as c:
        c.execute(text("INSERT INTO products (name) VALUES ('Vacío')"))
    assert get(client, "/products/1/price-stats") == {"product_id": 1, "stats": []}
    assert client.get("/products/999/price-stats").status_code == 404


def test_price_changes_default_window_and_kinds(client, db):
    seed(db)
    body = get(client, "/price-changes")  # últimos 7 días: T[3] y T[4]
    assert body["total"] == 2
    latest, older = body["items"]
    assert (latest["price"], latest["previous_price"], latest["kind"]) == ("80.00", "95.00", "price")
    assert (older["price"], older["previous_price"], older["kind"]) == ("95.00", "80.00", "price")
    assert latest["store_slug"] == "importmusic-ec"


def test_price_changes_since_excludes_first_point(client, db):
    seed(db)
    since = (T[0] - timedelta(days=1)).isoformat()
    body = get(client, f"/price-changes?since={since.replace('+', '%2B')}&limit=100")
    assert body["total"] == 4  # el punto inicial no es un cambio
    kinds = [i["kind"] for i in reversed(body["items"])]
    assert kinds == ["price", "availability", "price", "price"]
    stock_only = list(reversed(body["items"]))[1]
    assert stock_only["previous_price"] == stock_only["price"] == "80.00"
    assert (stock_only["previous_in_stock"], stock_only["in_stock"]) == (True, False)


def test_price_changes_both_and_currency(client, db):
    ingest(db, export([(1, "PEDAL BOSS DS-1", "90.00", "USD", True)], T[3]))
    ingest(db, export([(1, "PEDAL BOSS DS-1", "70.00", "USD", False)], T[4] - timedelta(hours=1)))
    ingest(db, export([(1, "PEDAL BOSS DS-1", "70.00", "EUR", False)], T[4]))
    assert [i["kind"] for i in get(client, "/price-changes")["items"]] == ["currency", "both"]


def test_history_endpoints_are_read_only(engine, db):
    from tests.integration.conftest import api_client, read_only_guard

    seed(db)
    oid, pid = ids(db)
    with api_client(db) as c, read_only_guard(db):
        for url in (f"/offers/{oid}/history", f"/products/{pid}/price-stats", "/price-changes"):
            assert c.get(url).status_code == 200
