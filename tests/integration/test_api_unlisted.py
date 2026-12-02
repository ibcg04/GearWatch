"""La API y las alertas ignoran ofertas no listadas (v1.0, D3, D13)."""
from sqlalchemy import text

from app.alerts import evaluate
from app.ingest import ingest
from tests.integration.test_api_multistore import product_id, seed_two_stores
from tests.integration.test_delisting import ROWS, export


def get(client, url):
    r = client.get(url)
    assert r.status_code == 200, r.text
    return r.json()


def delist(db, store, ext):
    with db.begin() as c:
        c.execute(text("UPDATE offers SET is_listed = false WHERE external_id = :e AND store_id = "
                       "(SELECT id FROM stores WHERE slug = :s)"), {"e": ext, "s": store})


def test_comparison_counts_and_best_offer_skip_unlisted(client, db):
    seed_two_stores(db)
    pid = product_id(db, "boss:ds1")
    delist(db, "importmusic-ec", "1")  # era la más barata (90.00)
    body = get(client, f"/products/{pid}/comparison")
    assert [o["store"]["slug"] for o in body["offers"]] == ["ditronics-ec"]
    assert [o["current_price"] for o in body["unlisted_offers"]] == ["90.00"]
    assert body["unlisted_offers"][0]["is_listed"] is False
    p = body["product"]
    assert (p["offers_count"], p["stores_count"]) == (1, 1)
    assert p["best_offer"]["current_price"] == "99.00"


def test_product_with_only_unlisted_offers_stays_without_best_offer(client, db):
    ingest(db, export(ROWS))
    delist(db, "importmusic-ec", "1")
    with db.connect() as c:
        pid = c.execute(text("SELECT product_id FROM offers WHERE external_id = '1'")).scalar()
    p = get(client, f"/products/{pid}")
    assert p["best_offer"] is None and (p["offers_count"], p["stores_count"]) == (0, 0)
    assert get(client, "/products?store=importmusic-ec")["total"] == 3
    assert get(client, "/products?source_category=pedales")["total"] == 3
    assert get(client, "/products")["total"] == 4  # el producto sigue en el catálogo


def test_offer_listings_hide_unlisted_unless_asked(client, db):
    ingest(db, export(ROWS))
    delist(db, "importmusic-ec", "2")
    assert get(client, "/offers")["total"] == 3
    assert get(client, "/offers?include_unlisted=true")["total"] == 4
    with db.connect() as c:
        pid = c.execute(text("SELECT product_id FROM offers WHERE external_id = '2'")).scalar()
    assert get(client, f"/products/{pid}/offers")["total"] == 0
    assert get(client, f"/products/{pid}/offers?include_unlisted=true")["total"] == 1


def test_facets_and_deals_skip_unlisted(client, db):
    ingest(db, export(ROWS))
    ingest(db, export([(1, "Pedal 1", "5.00")] + ROWS[1:], 1))  # bajó: es un deal
    assert get(client, "/deals")["total"] == 1
    delist(db, "importmusic-ec", "1")
    assert get(client, "/deals")["total"] == 0
    with db.begin() as c:
        c.execute(text("UPDATE offers SET is_listed = false"))
    assert get(client, "/facets")["categories"] == []


def test_alerts_ignore_unlisted_offers(db):
    ingest(db, export(ROWS))
    with db.begin() as c:
        c.execute(text("INSERT INTO users (email, password_hash, email_verified_at) "
                       "VALUES ('a@b.co', 'x', now())"))
        c.execute(text("INSERT INTO watches (user_id, product_id, target_price, currency) "
                       "SELECT 1, product_id, 100, 'USD' FROM offers WHERE external_id = '1'"))
    delist(db, "importmusic-ec", "1")
    assert evaluate(db).triggered == 0
