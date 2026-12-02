"""brand, /facets, /deals y /products/{id}/history (v0.7, D5, D6, D11-D16)."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app.ingest import ingest
from tests.integration.test_history_ingest import export

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
T = [T0 + timedelta(days=d) for d in range(6)]


def get(client, url):
    r = client.get(url)
    assert r.status_code == 200, r.text
    return r.json()


def sql(db, stmt, **params):
    with db.begin() as c:
        return c.execute(text(stmt), params)


def offer_id(db, ext):
    return sql(db, "SELECT id FROM offers WHERE external_id = :e", e=ext).scalar()


# --- brand (D15) ----------------------------------------------------------------

def test_brand_filter_ignores_case_and_spaces(client, db):
    ingest(db, export([(1, "PEDAL BOSS DS-1", "90.00", "USD", True),
                       (2, "NUX MG-300", "150.00", "USD", True),
                       (3, "Pedal sin marca", "10.00", "USD", True)]))
    sql(db, "UPDATE products SET brand = '  boss ' WHERE brand = 'Boss'")
    for value in ("Boss", "BOSS", " boss  "):
        body = get(client, f"/products?brand={value}")
        assert body["total"] == 1 and body["items"][0]["name"] == "PEDAL BOSS DS-1"
    assert get(client, "/products?brand=")["total"] == 3  # vacío se ignora
    assert get(client, "/products?brand=Fender")["total"] == 0


# --- /facets (D14) --------------------------------------------------------------

def test_facets_count_products_and_skip_empty_values(client, db):
    ingest(db, export([(1, "PEDAL BOSS DS-1", "90.00", "USD", True),
                       (2, "Boss CE-5", "80.00", "USD", True),
                       (3, "NUX MG-300", "150.00", "USD", True),
                       (4, "Pedal sin marca", "10.00", "USD", True)]))
    sql(db, "UPDATE products SET brand = 'BOSS' WHERE name = 'Boss CE-5'")
    sql(db, "INSERT INTO products (name, brand) VALUES ('vacía', '   ')")
    sql(db, "UPDATE offers SET source_categories = '{pedales,\"\",multiefectos}' WHERE external_id = '3'")
    body = get(client, "/facets")
    # Boss y BOSS son la misma marca; empate 1-1 → forma alfabética ("BOSS" < "Boss").
    assert body["brands"] == [{"name": "BOSS", "count": 2}, {"name": "Nux", "count": 1}]
    assert body["categories"] == [{"name": "pedales", "count": 4},
                                  {"name": "multiefectos", "count": 1}]


# --- /deals (D6, D11, D12) ------------------------------------------------------

def series(db, ext, prices, currencies=None, stocks=None):
    for i, price in enumerate(prices):
        cur = currencies[i] if currencies else "USD"
        stock = stocks[i] if stocks else True
        ingest(db, export([(ext, f"Pedal {ext}", price, cur, stock)], T[i]))


def test_deals_ranking_rounding_and_exclusions(client, db):
    series(db, 1, ["100.00", "90.00"])                    # 10.0 %
    series(db, 2, ["30.00", "29.95"])                     # 0.1666 → 0.2 (HALF_UP)
    series(db, 3, ["50.00", "60.00"])                     # subió: sin descuento
    series(db, 4, ["80.00", "40.00"], stocks=[True, False])  # sin stock hoy: excluida
    series(db, 5, ["70.00"])                              # un solo punto
    body = get(client, "/deals")
    assert body["total"] == 2
    first, second = body["items"]
    assert (first["discount_pct"], first["max_price"], first["current_price"]) == ("10.0", "100.00", "90.00")
    assert second["discount_pct"] == "0.2" and second["store"]["slug"] == "importmusic-ec"
    assert first["product_name"] == "Pedal 1" and first["currency"] == "USD"


def test_deals_max_includes_out_of_stock_points_and_ties_take_oldest(client, db):
    series(db, 1, ["120.00", "100.00", "120.00", "60.00"], stocks=[False, True, True, True])
    (deal,) = get(client, "/deals")["items"]
    assert deal["max_price"] == "120.00" and datetime.fromisoformat(deal["max_at"]) == T[0]
    assert deal["discount_pct"] == "50.0"


def test_deals_ignore_points_in_other_currencies(client, db):
    series(db, 1, ["500.00", "90.00", "80.00"], currencies=["EUR", "USD", "USD"])
    (deal,) = get(client, "/deals")["items"]
    assert (deal["max_price"], deal["currency"]) == ("90.00", "USD")


def test_deals_order_ties_by_offer_id_and_paginate(client, db):
    series(db, 1, ["100.00", "50.00"])
    series(db, 2, ["10.00", "5.00"])
    body = get(client, "/deals?limit=1&offset=1")
    assert body["total"] == 2 and body["items"][0]["offer_id"] == offer_id(db, "2")


# --- /products/{id}/history (D13) -----------------------------------------------

def test_product_history_uses_base_currency(client, db):
    series(db, 1, ["90.00", "85.00"])
    pid = sql(db, "SELECT product_id FROM offers WHERE external_id = '1'").scalar()
    sql(db, "INSERT INTO stores (slug, name, website_url) VALUES ('otra', 'Otra', 'x')")
    sql(db, "INSERT INTO offers (product_id, store_id, external_id, original_name, current_price, "
            "currency, product_url, in_stock, first_seen_at, last_checked_at) "
            "SELECT :p, id, 'e', 'n', 3, 'EUR', 'u', true, now(), now() FROM stores WHERE slug='otra'",
        p=pid)
    body = get(client, f"/products/{pid}/history")
    assert body["currency"] == "USD" and len(body["series"]) == 1
    assert [p["price"] for p in body["series"][0]["points"]] == ["90.00", "85.00"]


def test_product_history_empty_and_404(client, db):
    sql(db, "INSERT INTO products (name) VALUES ('Vacío')")
    assert get(client, "/products/1/history") == {"product_id": 1, "currency": None, "series": []}
    assert client.get("/products/999/history").status_code == 404
