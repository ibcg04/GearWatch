"""API multi-tienda: comparison, min_offers, conteos y last_run (v0.5, D11, D12)."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app.ingest import ingest
from tests.integration.test_multistore import A_ROWS, B_ROWS, T0, mk

NOW = datetime.now(timezone.utc)


def get(client, url):
    r = client.get(url)
    assert r.status_code == 200, r.text
    return r.json()


def product_id(db, key):
    with db.connect() as c:
        return c.execute(text("SELECT id FROM products WHERE match_key = :k"), {"k": key}).scalar()


def seed_two_stores(db):
    ingest(db, mk("importmusic-ec", A_ROWS))
    ingest(db, mk("ditronics-ec", B_ROWS))


def add_offer(db, pid, store_slug, ext, price, currency="USD", in_stock=True):
    with db.begin() as c:
        c.execute(text("INSERT INTO stores (slug, name, website_url) VALUES (:s, :s, 'x') "
                       "ON CONFLICT DO NOTHING"), {"s": store_slug})
        c.execute(text(
            "INSERT INTO offers (product_id, store_id, external_id, original_name, current_price, "
            "currency, product_url, in_stock, source_categories, first_seen_at, last_checked_at) "
            "SELECT :p, id, :e, 'n', :pr, :cur, 'u', :s, '{}', now(), now() FROM stores WHERE slug = :sl"),
            {"p": pid, "e": ext, "pr": price, "cur": currency, "s": in_stock, "sl": store_slug})


def test_comparison_between_two_stores(client, db):
    seed_two_stores(db)
    pid = product_id(db, "boss:ds1")
    body = get(client, f"/products/{pid}/comparison")
    assert body["currency"] == "USD"
    cheap, dear = body["offers"]
    assert cheap["store"]["slug"] == "importmusic-ec" and cheap["is_best"] is True
    assert (cheap["current_price"], cheap["diff_amount"], cheap["diff_pct"]) == ("90.00", "0.00", "0.0")
    assert dear["store"]["slug"] == "ditronics-ec" and dear["is_best"] is False
    assert (dear["current_price"], dear["diff_amount"], dear["diff_pct"]) == ("99.00", "9.00", "10.0")
    assert body["other_currency_offers"] == []
    assert body["product"]["offers_count"] == 2 and body["product"]["stores_count"] == 2
    assert body["product"]["best_offer"]["current_price"] == "90.00"


def test_comparison_is_404_for_unknown_product(client, db):
    assert client.get("/products/999/comparison").status_code == 404


def test_comparison_of_product_without_offers(client, db):
    with db.begin() as c:
        c.execute(text("INSERT INTO products (name) VALUES ('Vacío')"))
    body = get(client, "/products/1/comparison")
    assert body["currency"] is None and body["offers"] == [] and body["other_currency_offers"] == []
    assert body["product"]["best_offer"] is None
    assert (body["product"]["offers_count"], body["product"]["stores_count"]) == (0, 0)


def test_comparison_two_phases_with_crossed_currency_stock_and_ids(client, db):
    """Moneda por menor id; luego stock, precio e id. Una oferta más barata sin stock queda detrás."""
    ingest(db, mk("importmusic-ec", [(1, "PEDAL BOSS DS-1", "90.00")]))  # oferta de menor id: USD
    pid = product_id(db, "boss:ds1")
    ingest(db, mk("ditronics-ec", [(11, "Boss DS-1", "70.00")]))  # se une al producto
    with db.begin() as c:
        c.execute(text("UPDATE offers SET in_stock = false WHERE external_id = '11'"))
    add_offer(db, pid, "importmusic-ec", "x1", "1.00", currency="EUR")  # otra moneda, la más barata
    add_offer(db, pid, "ditronics-ec", "x2", "90.00")  # empate de precio con id mayor
    body = get(client, f"/products/{pid}/comparison")
    assert body["currency"] == "USD"
    got = [(o["current_price"], o["in_stock"], o["is_best"]) for o in body["offers"]]
    # En stock primero (90.00 por id, luego 90.00 empatado); la de 70.00 sin stock va al final.
    assert got == [("90.00", True, True), ("90.00", True, False), ("70.00", False, False)]
    assert [o["offer_id"] for o in body["offers"][:2]] == sorted(o["offer_id"] for o in body["offers"][:2])
    # diff contra la única referencia: la sin stock más barata da diferencia negativa.
    assert body["offers"][2]["diff_amount"] == "-20.00" and body["offers"][2]["diff_pct"] == "-22.2"
    assert [o["currency"] for o in body["other_currency_offers"]] == ["EUR"]
    assert body["other_currency_offers"][0]["current_price"] == "1.00"
    # best_offer de /products usa la misma regla y la misma referencia.
    assert body["product"]["best_offer"]["current_price"] == "90.00"
    assert body["product"]["offers_count"] == 4 and body["product"]["stores_count"] == 2


def test_comparison_rounding_half_up(client, db):
    ingest(db, mk("importmusic-ec", [(1, "PEDAL BOSS DS-1", "30.00")]))
    pid = product_id(db, "boss:ds1")
    add_offer(db, pid, "ditronics-ec", "r1", "30.05")  # +0.1667 % -> 0.2
    add_offer(db, pid, "ditronics-ec", "r2", "30.03")  # +0.1 % -> 0.1
    add_offer(db, pid, "ditronics-ec", "r3", "30.00")  # empate: diff 0
    body = get(client, f"/products/{pid}/comparison")
    assert [(o["diff_amount"], o["diff_pct"]) for o in body["offers"]] == [
        ("0.00", "0.0"), ("0.00", "0.0"), ("0.03", "0.1"), ("0.05", "0.2")]


def test_min_offers_filter_and_counts_match_listing(client, db):
    seed_two_stores(db)
    everything = get(client, "/products?limit=100")
    assert everything["total"] == 7
    shared = get(client, "/products?min_offers=2&limit=100")
    assert shared["total"] == len(shared["items"]) == 3
    assert all(p["offers_count"] == p["stores_count"] == 2 for p in shared["items"])
    assert get(client, "/products?min_offers=3")["total"] == 0
    assert get(client, "/products?min_offers=2&store=ditronics-ec")["total"] == 3
    # Un producto con ofertas en ambas tiendas aparece al filtrar por cualquiera de ellas.
    assert get(client, "/products?store=importmusic-ec")["total"] == 5
    assert get(client, "/products?store=ditronics-ec")["total"] == 5
    assert get(client, "/products?min_offers=2&max_price=100")["total"] == 1
    single = [p for p in everything["items"] if p["offers_count"] == 1]
    assert len(single) == 4 and all(p["stores_count"] == 1 for p in single)


def test_offers_count_includes_every_currency_and_stock(client, db):
    ingest(db, mk("importmusic-ec", [(1, "PEDAL BOSS DS-1", "90.00")]))
    pid = product_id(db, "boss:ds1")
    add_offer(db, pid, "ditronics-ec", "a", "1.00", currency="EUR", in_stock=False)
    p = get(client, f"/products/{pid}")
    assert (p["offers_count"], p["stores_count"]) == (2, 2)
    assert p["best_offer"]["currency"] == "USD"


def test_stores_report_last_run(client, db):
    seed_two_stores(db)
    assert all(s["last_run"] is None for s in get(client, "/stores"))
    with db.begin() as c:
        c.execute(text(
            "INSERT INTO source_runs (store_id, started_at, finished_at, status) "
            "SELECT id, :t, :t, 'error' FROM stores WHERE slug = 'importmusic-ec'"),
            {"t": NOW - timedelta(days=1)})
        c.execute(text(
            "INSERT INTO source_runs (store_id, started_at, finished_at, status) "
            "SELECT id, :t, :t, 'ok' FROM stores WHERE slug = 'importmusic-ec'"),
            {"t": NOW - timedelta(hours=2)})
        c.execute(text(
            "INSERT INTO source_runs (store_id, started_at, status) "
            "SELECT id, :t, 'running' FROM stores WHERE slug = 'ditronics-ec'"),
            {"t": NOW - timedelta(hours=3)})
    by_slug = {s["slug"]: s["last_run"] for s in get(client, "/stores")}
    assert by_slug["importmusic-ec"]["status"] == "ok"  # la última, no la primera
    assert by_slug["importmusic-ec"]["is_stale"] is False
    assert by_slug["ditronics-ec"]["status"] == "running"
    assert by_slug["ditronics-ec"]["is_stale"] is True and by_slug["ditronics-ec"]["finished_at"] is None


def test_running_recent_run_is_not_stale(client, db):
    seed_two_stores(db)
    with db.begin() as c:
        c.execute(text("INSERT INTO source_runs (store_id, started_at, status) "
                       "SELECT id, :t, 'running' FROM stores WHERE slug = 'ditronics-ec'"),
                  {"t": NOW - timedelta(minutes=5)})
    run = {s["slug"]: s["last_run"] for s in get(client, "/stores")}["ditronics-ec"]
    assert run["status"] == "running" and run["is_stale"] is False
