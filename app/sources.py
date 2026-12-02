"""Registro de fuentes (v0.5, D1-D2; v1.2: varias categorías por fuente)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SourceConfig:
    slug: str
    name: str
    website_url: str
    api_url: str
    # v1.2 D1: ids de categoría WooCommerce; se consultan juntos (`category=a,b,c`).
    category_ids: tuple[int, ...]
    enabled: bool = True


IMPORTMUSIC = SourceConfig(
    slug="importmusic-ec",
    name="Import Music",
    website_url="https://importmusic.ec",
    api_url="https://importmusic.ec/wp-json/wc/store/v1/products",
    # guitarras 41/42/44, amplificador-de-guitarra 52, pedaleras-efectos 97,
    # estuches 280, accesorios-instrumentos-musicales 62, cables 265
    category_ids=(41, 42, 44, 52, 97, 280, 62, 265),
)

DITRONICS = SourceConfig(
    slug="ditronics-ec",
    name="Ditronics Ecuador",
    website_url="https://ditronics.ec",
    api_url="https://ditronics.ec/wp-json/wc/store/v1/products",
    # guitarra-electrica 129, electroacusticas 128, acusticas 130,
    # amplificadores-de-guitarra 278, pedaleras 303, cables-y-accesorios 656
    category_ids=(129, 128, 130, 278, 303, 656),
)

SOURCES: dict[str, SourceConfig] = {s.slug: s for s in (IMPORTMUSIC, DITRONICS)}
DEFAULT_SOURCE = IMPORTMUSIC


class UnknownSource(ValueError):
    pass


def get_source(slug: str) -> SourceConfig:
    try:
        return SOURCES[slug]
    except KeyError:
        known = ", ".join(sorted(SOURCES))
        raise UnknownSource(f"fuente desconocida: {slug!r} (disponibles: {known})") from None


def source_for_url(api_url: str) -> SourceConfig:
    for source in SOURCES.values():
        if source.api_url == api_url:
            return source
    raise UnknownSource(f"ninguna fuente registrada usa la URL {api_url!r}")
