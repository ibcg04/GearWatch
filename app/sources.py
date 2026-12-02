"""Registro de fuentes (v0.5, D1-D2): una configuración por tienda WooCommerce."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SourceConfig:
    slug: str
    name: str
    website_url: str
    api_url: str
    category_id: int
    enabled: bool = True


IMPORTMUSIC = SourceConfig(
    slug="importmusic-ec",
    name="Import Music",
    website_url="https://importmusic.ec",
    api_url="https://importmusic.ec/wp-json/wc/store/v1/products",
    category_id=97,  # pedaleras-efectos
)

DITRONICS = SourceConfig(
    slug="ditronics-ec",
    name="Ditronics Ecuador",
    website_url="https://ditronics.ec",
    api_url="https://ditronics.ec/wp-json/wc/store/v1/products",
    category_id=303,  # pedaleras (Pedales de Efectos)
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
