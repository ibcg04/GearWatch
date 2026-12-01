"""Pruebas de export_json: contenido y escritura atómica."""

import json
from datetime import datetime, timezone

import pytest

import scraper
from scraper import Discarded, Product, export_json

NOW = datetime(2026, 12, 1, 12, 0, 0, 123456, tzinfo=timezone.utc)
PRODUCT = Product(1, "Pedal", "10.00", "USD", "https://tienda.test/p/1", True, ("pedales",))


def test_export_content(tmp_path):
    path = export_json([PRODUCT], [Discarded(None, "nombre vacío")], 2, 2, tmp_path, NOW)

    assert path.name == "products_20261201_120000123456.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["expected_total"] == 2
    assert payload["received"] == 2
    assert payload["count"] == 1
    assert payload["discarded"] == [{"id": None, "reason": "nombre vacío"}]
    assert payload["products"][0]["categories"] == ["pedales"]
    assert list(tmp_path.iterdir()) == [path]  # ningún temporal


@pytest.fixture
def failing_dump(monkeypatch):
    def boom(*args, **kwargs):
        raise OSError("disco lleno")

    monkeypatch.setattr(scraper.json, "dump", boom)


def test_failure_with_new_destination_leaves_nothing(tmp_path, failing_dump):
    with pytest.raises(OSError):
        export_json([PRODUCT], [], 1, 1, tmp_path, NOW)

    assert list(tmp_path.iterdir()) == []


def test_failure_keeps_existing_destination(tmp_path, failing_dump):
    existing = tmp_path / "products_20261201_120000123456.json"
    existing.write_text("anterior", encoding="utf-8")

    with pytest.raises(OSError):
        export_json([PRODUCT], [], 1, 1, tmp_path, NOW)

    assert existing.read_text(encoding="utf-8") == "anterior"
    assert list(tmp_path.iterdir()) == [existing]
