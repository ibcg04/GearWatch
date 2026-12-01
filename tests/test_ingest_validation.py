"""Validación del JSON de entrada de la ingesta (sin base de datos)."""
import copy
import json
from decimal import Decimal

import pytest

from app.ingest import IngestError, load_export, parse_export

GOOD = {
    "id": 1, "name": "Guitarra", "price": "12.34", "currency": "USD",
    "url": "https://importmusic.ec/p/1", "in_stock": True, "categories": ["guitarras"],
}


def export(**product_overrides):
    product = {**GOOD, **product_overrides}
    return {"scraped_at": "2026-12-01T10:00:00+00:00", "products": [product]}


def test_valid_export():
    result = parse_export(export())
    assert result.offers[0].external_id == "1"
    assert result.offers[0].price == Decimal("12.34")


def test_price_with_three_decimals_rejected():
    with pytest.raises(IngestError, match="decimales"):
        parse_export(export(price="12.345"))


@pytest.mark.parametrize("price", ["0", "-1.00", "abc", "NaN", "Infinity", None])
def test_bad_prices_rejected(price):
    with pytest.raises(IngestError):
        parse_export(export(price=price))


@pytest.mark.parametrize("currency", ["usd", "US", "USDD", "", None, 5])
def test_bad_currency_rejected(currency):
    with pytest.raises(IngestError, match="moneda"):
        parse_export(export(currency=currency))


@pytest.mark.parametrize("pid", [True, "7", 1.5, None])
def test_bad_id_rejected(pid):
    with pytest.raises(IngestError, match="id"):
        parse_export(export(id=pid))


@pytest.mark.parametrize("field", ["id", "name", "price", "currency", "url", "in_stock"])
def test_missing_field_rejected(field):
    product = copy.deepcopy(GOOD)
    del product[field]
    with pytest.raises(IngestError):
        parse_export({"scraped_at": "2026-12-01T10:00:00+00:00", "products": [product]})


@pytest.mark.parametrize(
    "data",
    [
        [],
        {"products": []},
        {"scraped_at": "2026-12-01T10:00:00+00:00"},
        {"scraped_at": "ayer", "products": []},
        {"scraped_at": "2026-12-01T10:00:00", "products": []},  # sin zona horaria
    ],
)
def test_bad_envelope_rejected(data):
    with pytest.raises(IngestError):
        parse_export(data)


def test_duplicate_ids_rejected():
    data = export()
    data["products"].append(dict(GOOD))
    with pytest.raises(IngestError, match="duplicados"):
        parse_export(data)


def test_one_invalid_product_rejects_whole_export():
    data = export()
    data["products"].append({**GOOD, "id": 2, "currency": "xx"})
    with pytest.raises(IngestError, match="#1"):
        parse_export(data)


def test_load_export_errors(tmp_path):
    with pytest.raises(IngestError, match="leer"):
        load_export(tmp_path / "no_existe.json")
    bad = tmp_path / "bad.json"
    bad.write_text("{no es json", encoding="utf-8")
    with pytest.raises(IngestError, match="JSON"):
        load_export(bad)
    ok = tmp_path / "ok.json"
    ok.write_text(json.dumps(export()), encoding="utf-8")
    assert len(load_export(ok).offers) == 1
