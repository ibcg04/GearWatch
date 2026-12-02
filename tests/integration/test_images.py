"""Imagen por producto (v1.1)."""
import pytest
from sqlalchemy import text

import scraper
from app.ingest import IngestError, ingest, parse_export
from tests.integration.test_multistore import T0


def item(images):
    return {"id": 1, "name": "Boss DS-1", "permalink": "https://t/1", "is_in_stock": True,
            "prices": {"price": "9000", "currency_code": "USD", "currency_minor_unit": 2},
            "categories": [], "images": images}


@pytest.mark.parametrize("images,expected", [
    ([{"src": "https://t/a.jpg", "thumbnail": "https://t/a-300.jpg"}], "https://t/a-300.jpg"),
    ([{"src": "https://t/a.jpg"}], "https://t/a.jpg"),
    ([{"thumbnail": "http://t/a.jpg", "src": "javascript:alert(1)"}], None),
    ([], None), (None, None), ("x", None),
])
def test_scraper_takes_first_https_thumbnail(images, expected):
    products, discarded = scraper.parse_products([item(images)])
    assert not discarded and products[0].image_url == expected


def export(image, ts=T0, ext=1, store="importmusic-ec", name="PEDAL BOSS DS-1"):
    return parse_export({"store": store, "scraped_at": ts.isoformat(), "products": [
        {"id": ext, "name": name, "price": "90.00", "currency": "USD", "url": "https://x/1",
         "in_stock": True, "categories": [], "image_url": image}]})


def images(db):
    with db.connect() as c:
        return c.execute(text("SELECT p.image_url, o.image_url FROM offers o "
                              "JOIN products p ON p.id = o.product_id ORDER BY o.id")).all()


def test_ingest_stores_image_on_offer_and_product(db):
    ingest(db, export("https://t/a.jpg"))
    assert images(db) == [("https://t/a.jpg", "https://t/a.jpg")]


def test_product_without_image_gets_the_first_one_later(db):
    from datetime import timedelta

    ingest(db, export(None))
    ingest(db, export("https://t/b.jpg", T0 + timedelta(hours=1)))
    assert images(db) == [("https://t/b.jpg", "https://t/b.jpg")]
    ingest(db, export("https://t/c.jpg", T0 + timedelta(hours=2)))
    assert images(db)[0][0] == "https://t/b.jpg"  # el producto conserva la suya


def test_second_store_does_not_replace_product_image(db):
    ingest(db, export("https://a/1.jpg"))
    ingest(db, export("https://b/1.jpg", store="ditronics-ec", ext=11, name="Boss DS-1"))
    assert [r[0] for r in images(db)] == ["https://a/1.jpg", "https://a/1.jpg"]


def test_ingest_rejects_non_https_images():
    with pytest.raises(IngestError):
        export("http://t/a.jpg")


def test_api_exposes_image_url(client, db):
    ingest(db, export("https://t/a.jpg"))
    assert client.get("/products").json()["items"][0]["image_url"] == "https://t/a.jpg"
    assert client.get("/offers").json()["items"][0]["image_url"] == "https://t/a.jpg"
