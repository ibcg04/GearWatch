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
    # v1.2: las facetas de categoría usan la clase propia del producto.
    sql(db, "UPDATE products SET category = 'pedales' WHERE name <> 'NUX MG-300'")
    sql(db, "UPDATE products SET category = 'pedaleras' WHERE name = 'NUX MG-300'")
    body = get(client, "/facets")
    # Boss y BOSS son la misma marca; empate 1-1 → forma alfabética ("BOSS" < "Boss").
    assert body["brands"] == [{"name": "BOSS", "count": 2}, {"name": "Nux", "count": 1}]
    # «vacía» no tiene ofertas publicadas: no cuenta.
    assert body["categories"] == [{"name": "pedales", "count": 3},
                                  {"name": "pedaleras", "count": 1}]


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


# --- v1.2 D13: categoría propia y slug de tienda --------------------------------

def test_category_uses_own_taxonomy_and_is_validated(client, db):
    from app.ingest import parse_export

    ingest(db, parse_export({"store": "importmusic-ec", "scraped_at": T0.isoformat(), "products": [
        {"id": 1, "name": "Pedal Boss DS-1", "price": "90.00", "currency": "USD", "url": "https://x/1",
         "in_stock": True, "categories": ["pedaleras-efectos"], "category": "pedales"},
        {"id": 2, "name": "Correa Levy's M8", "price": "20.00", "currency": "USD", "url": "https://x/2",
         "in_stock": True, "categories": ["accesorios"], "category": "accesorios"},
    ]}))
    assert [p["name"] for p in get(client, "/products?category=accesorios")["items"]] == ["Correa Levy's M8"]
    assert get(client, "/products?category=accesorios")["items"][0]["category"] == "accesorios"
    assert client.get("/products?category=pedaleras-efectos").status_code == 422
    assert get(client, "/products?source_category=pedaleras-efectos")["total"] == 1
    assert get(client, "/offers?source_category=accesorios")["total"] == 1
    assert {c["name"] for c in get(client, "/facets")["categories"]} == {"pedales", "accesorios"}


def test_ingest_rejects_unknown_category():
    import pytest
    from app.ingest import IngestError, parse_export

    with pytest.raises(IngestError):
        parse_export({"store": "importmusic-ec", "scraped_at": T0.isoformat(), "products": [
            {"id": 1, "name": "x", "price": "1.00", "currency": "USD", "url": "https://x/1",
             "in_stock": True, "categories": [], "category": "baterias"}]})


def test_subcategory_filter_and_facets(client, db):
    """v1.5: accesorios con subcategoría filtrable y facetas propias."""
    from app.ingest import parse_export

    rows = [(1, "Capo Kyser", "accesorios", "capos"), (2, "Cuerdas Ernie Ball", "accesorios", "cuerdas"),
            (3, "Cuerdas D'Addario", "accesorios", "cuerdas"), (4, "Pedal Boss DS-1", "pedales", None)]
    ingest(db, parse_export({"store": "importmusic-ec", "scraped_at": T0.isoformat(), "products": [
        {"id": i, "name": n, "price": "10.00", "currency": "USD", "url": f"https://x/{i}",
         "in_stock": True, "categories": [], "category": c, "subcategory": s} for i, n, c, s in rows]}))
    body = get(client, "/products?category=accesorios&subcategory=cuerdas")
    assert body["total"] == 2 and {p["subcategory"] for p in body["items"]} == {"cuerdas"}
    assert client.get("/products?subcategory=bateria").status_code == 422
    assert get(client, "/facets")["subcategories"] == [{"name": "cuerdas", "count": 2},
                                                      {"name": "capos", "count": 1}]


def test_ingest_rejects_subcategory_outside_accesorios():
    import pytest
    from app.ingest import IngestError, parse_export

    with pytest.raises(IngestError):
        parse_export({"store": "importmusic-ec", "scraped_at": T0.isoformat(), "products": [
            {"id": 1, "name": "x", "price": "1.00", "currency": "USD", "url": "https://x/1",
             "in_stock": True, "categories": [], "category": "pedales", "subcategory": "capos"}]})


def test_brand_counts_follow_the_selected_category(client, db):
    """v1.8: «Fender (2)» dentro de guitarras, no el total de productos Fender."""
    from app.ingest import parse_export

    rows = [(1, "Fender Stratocaster", "guitarras", None), (2, "Fender Telecaster", "guitarras", None),
            (3, "Fender Mustang LT25", "amplificadores", None), (4, "Fender cable 3m", "accesorios", "cables"),
            (5, "Boss DS-1", "pedales", None), (6, "Gibson Les Paul", "guitarras", None)]
    ingest(db, parse_export({"store": "importmusic-ec", "scraped_at": T0.isoformat(), "products": [
        {"id": i, "name": n, "price": "10.00", "currency": "USD", "url": f"https://x/{i}",
         "in_stock": True, "categories": [], "category": c, "subcategory": s} for i, n, c, s in rows]}))
    with db.begin() as c:
        c.execute(text("UPDATE products SET brand = split_part(name, ' ', 1)"))
    brands = lambda q: {b["name"]: b["count"] for b in get(client, f"/facets{q}")["brands"]}
    assert brands("") == {"Fender": 4, "Boss": 1, "Gibson": 1}
    assert brands("?category=guitarras") == {"Fender": 2, "Gibson": 1}
    assert brands("?category=accesorios&subcategory=cables") == {"Fender": 1}
    assert brands("?category=bajos") == {}
    # Las categorías no cambian al filtrar (los chips mantienen sus totales).
    assert {c["name"] for c in get(client, "/facets?category=guitarras")["categories"]} == {
        "guitarras", "amplificadores", "accesorios", "pedales"}
    assert client.get("/facets?category=nope").status_code == 422
