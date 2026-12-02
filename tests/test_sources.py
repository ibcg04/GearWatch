"""Registro de fuentes y scraper parametrizado, con un fixture real de Ditronics (v0.5, D1-D3)."""
import dataclasses
import json
from pathlib import Path

import pytest

import scraper
from app.ingest import IngestError, parse_export, resolve_source
from app.normalize import normalize
from app.sources import (
    DITRONICS, IMPORTMUSIC, SOURCES, UnknownSource, get_source, source_for_url,
)
from fakes import FakeResponse

FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "ditronics_sample.json").read_text(encoding="utf-8")
)


def page():
    return FakeResponse(200, FIXTURE["items"], {"X-WP-Total": "5", "X-WP-TotalPages": "1"})


def test_registry_has_both_stores_with_distinct_ids():
    assert set(SOURCES) == {"importmusic-ec", "ditronics-ec", "ecmusika-ec", "audiopro-ec",
                            "distrimusic-ec", "masmusika-ec", "eqmusic-ec"}
    assert get_source("ditronics-ec") is DITRONICS
    assert 303 in DITRONICS.category_ids and 97 in IMPORTMUSIC.category_ids
    assert len({s.api_url for s in SOURCES.values()}) == 7
    assert all(s.category_ids and len(set(s.category_ids)) == len(s.category_ids)
               for s in SOURCES.values())


def test_unknown_source():
    with pytest.raises(UnknownSource):
        get_source("nope")
    with pytest.raises(UnknownSource):
        source_for_url("https://otra.tienda/api")
    assert source_for_url(DITRONICS.api_url) is DITRONICS


def test_ditronics_sample_is_parsed_and_the_free_price_is_discarded():
    products, discarded = scraper.parse_products(FIXTURE["items"])
    assert len(products) == 4 and len(discarded) == 1
    assert discarded[0].id == 42826 and "precio" in discarded[0].reason
    by_id = {p.id: p for p in products}
    assert by_id[46929].price == "244.99" and by_id[46929].currency == "USD"
    assert by_id[32623].price == "154.50"
    assert by_id[46929].categories == ("pedaleras",)


def test_ditronics_names_produce_match_keys():
    products, _ = scraper.parse_products(FIXTURE["items"])
    keys = {p.id: normalize(p.name).match_key for p in products}
    assert keys[46929] == "boss:ds1x"
    assert keys[32623] == "boss:ce5"
    assert keys[24437] == "nux:mg300"
    assert keys[17021] == "zoom:x1on"  # "&#8211;" se decodifica como separador


def test_fetch_catalog_uses_the_source_url_and_category(http, sleeps):
    fake = http(page())
    products, discarded, received, expected, out = scraper.fetch_catalog(DITRONICS)
    assert fake.calls[0]["url"] == DITRONICS.api_url
    assert fake.calls[0]["params"]["category"] == ",".join(map(str, DITRONICS.category_ids))
    assert (len(products), len(discarded), received, expected) == (4, 1, 5, 5)


def test_export_records_store_and_source(tmp_path):
    products, discarded = scraper.parse_products(FIXTURE["items"])
    path = scraper.export_json(products, discarded, 5, 5, tmp_path, source=DITRONICS)
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["store"] == "ditronics-ec"
    assert payload["source"] == DITRONICS.api_url and payload["categories"] == list(DITRONICS.category_ids)


def test_default_export_is_still_import_music(tmp_path):
    products, discarded = scraper.parse_products(FIXTURE["items"])
    payload = json.loads(scraper.export_json(products, discarded, 5, 5, tmp_path)
                         .read_text(encoding="utf-8"))
    assert payload["store"] == "importmusic-ec" and payload["source"] == IMPORTMUSIC.api_url


def test_main_with_source_writes_that_stores_export(http, sleeps, tmp_path, monkeypatch):
    http(page())
    real = scraper.export_json
    monkeypatch.setattr(scraper, "export_json", lambda *a, **k: real(*a, output_dir=tmp_path, **k))
    assert scraper.main(["--source", "ditronics-ec"]) == 0
    (out,) = tmp_path.glob("products_*.json")
    assert json.loads(out.read_text(encoding="utf-8"))["store"] == "ditronics-ec"


def test_main_refuses_a_disabled_source(monkeypatch):
    off = dataclasses.replace(DITRONICS, enabled=False)
    monkeypatch.setattr(scraper, "get_source", lambda slug: off)
    assert scraper.main(["--source", "ditronics-ec"]) == 1


def test_main_rejects_unknown_source_name():
    with pytest.raises(SystemExit):
        scraper.main(["--source", "nope"])


# --- resolución de la tienda de un export (D3) --------------------------------

BASE = {"scraped_at": "2026-01-01T12:00:00+00:00", "products": []}


@pytest.mark.parametrize("extra,slug", [
    ({"store": "ditronics-ec"}, "ditronics-ec"),
    ({"store": "ditronics-ec", "source": DITRONICS.api_url}, "ditronics-ec"),
    ({"source": IMPORTMUSIC.api_url}, "importmusic-ec"),  # export de v0.2/v0.3
])
def test_resolve_source_accepts(extra, slug):
    assert resolve_source(parse_export({**BASE, **extra})).slug == slug


@pytest.mark.parametrize("extra", [
    {}, {"store": "nope"}, {"source": "https://otra.tienda/api"},
    {"store": "ditronics-ec", "source": IMPORTMUSIC.api_url}, {"store": 5},
])
def test_resolve_source_rejects(extra):
    with pytest.raises(IngestError):
        resolve_source(parse_export({**BASE, **extra}))


def test_nginx_csp_allows_images_of_every_enabled_source():
    """v1.3: una tienda activa sin su dominio en img-src muestra imágenes rotas."""
    import re
    from urllib.parse import urlsplit

    conf = (Path(__file__).parents[1] / "frontend" / "nginx.conf").read_text(encoding="utf-8")
    img_src = re.search(r"img-src 'self' ([^;]+);", conf).group(1).split()
    for source in SOURCES.values():
        if source.enabled:
            assert f"https://{urlsplit(source.website_url).netloc}" in img_src, source.slug
