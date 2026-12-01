import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from scraper import Discarded, InvalidProduct, parse_products, parse_retry_after, to_categories

FIXTURE = Path(__file__).parent / "fixtures" / "store_api_sample.json"


@pytest.fixture
def api_items():
    """Respuesta real de la Store API recortada: 2 productos válidos y 1 con precio 0."""
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_parse_valid_products(api_items):
    products, discarded = parse_products(api_items)

    assert [p.id for p in products] == [19029, 18094]
    first = products[0]
    assert first.price == "2972.43"  # 297243 en centavos
    assert first.currency == "USD"
    assert first.url.startswith("https://importmusic.ec/")
    assert first.in_stock is True
    assert first.categories == ("instrumentos-musicales", "line-6", "pedaleras-efectos")
    assert discarded == [Discarded(17921, "precio no positivo: 0")]


def test_invalid_price_is_excluded(api_items):
    api_items[0]["prices"]["price"] = "abc"

    products, discarded = parse_products(api_items)

    assert [p.id for p in products] == [18094]
    assert [d.id for d in discarded] == [19029, 17921]


def test_zero_valid_products(api_items):
    products, discarded = parse_products([api_items[2]])  # solo el de precio 0
    assert products == []
    assert len(discarded) == 1
    with pytest.raises(InvalidProduct):
        parse_products({"error": "no es una lista"})


def test_retry_after_seconds():
    assert parse_retry_after("5") == 5.0
    assert parse_retry_after("999") == 60.0  # tope
    assert parse_retry_after("abc") is None


def test_retry_after_http_date():
    now = datetime(2026, 12, 1, 12, 0, 0, tzinfo=timezone.utc)
    assert parse_retry_after("Tue, 01 Dec 2026 12:00:30 GMT", now) == 30.0
    assert parse_retry_after("Tue, 01 Dec 2026 11:00:00 GMT", now) == 0.0  # pasada


def test_discarded_id_is_none_when_invalid():
    _, discarded = parse_products([{"id": True, "name": "x"}, "no es un objeto"])

    assert [d.id for d in discarded] == [None, None]
    assert all(d.reason for d in discarded)


def test_categories_keep_only_valid_slugs(api_items):
    raw = [{"slug": "line-6"}, {"slug": ""}, {"slug": 5}, "texto", {"name": "sin slug"}]
    assert to_categories(raw) == ("line-6",)
    assert to_categories(None) == ()
    assert to_categories({"slug": "x"}) == ()

    del api_items[0]["categories"]  # sin categorías el producto sigue siendo válido
    products, _ = parse_products(api_items)
    assert products[0].categories == ()
