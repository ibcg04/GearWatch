import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from scraper import InvalidProduct, parse_products, parse_retry_after

FIXTURE = Path(__file__).parent / "fixtures" / "store_api_sample.json"


@pytest.fixture
def api_items():
    """Respuesta real de la Store API recortada: 2 productos válidos y 1 con precio 0."""
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_parse_valid_products(api_items):
    products = parse_products(api_items)

    assert [p.id for p in products] == [19029, 18094]
    first = products[0]
    assert first.price == "2972.43"  # 297243 en centavos
    assert first.currency == "USD"
    assert first.url.startswith("https://importmusic.ec/")
    assert first.in_stock is True


def test_invalid_price_is_excluded(api_items):
    api_items[0]["prices"]["price"] = "abc"

    products = parse_products(api_items)

    assert [p.id for p in products] == [18094]


def test_zero_valid_products(api_items):
    assert parse_products([api_items[2]]) == []  # solo el de precio 0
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
