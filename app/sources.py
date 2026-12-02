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
    # v1.5: cuerdas 289; v1.6: bajos 191, amplificador-de-bajo 195
    category_ids=(41, 42, 44, 52, 97, 280, 62, 265, 289, 191, 195),
)

DITRONICS = SourceConfig(
    slug="ditronics-ec",
    name="Ditronics Ecuador",
    website_url="https://ditronics.ec",
    api_url="https://ditronics.ec/wp-json/wc/store/v1/products",
    # guitarra-electrica 129, electroacusticas 128, acusticas 130,
    # amplificadores-de-guitarra 278, pedaleras 303, cables-y-accesorios 656
    # v1.5: cuerdas 1009; v1.6: bajo-electrico 122, amplificadores-de-bajo 162
    category_ids=(129, 128, 130, 278, 303, 656, 1009, 122, 162),
)

# v1.2 D2/D15: fuentes nuevas; se activan solo con su ficha en docs/sources/.
ECMUSIKA = SourceConfig(
    slug="ecmusika-ec",
    name="EcMusika",
    website_url="https://www.ecmusika.com.ec",
    api_url="https://www.ecmusika.com.ec/wp-json/wc/store/v1/products",
    # guitarras 54/55/56/57, amplificadores-de-instrumentos 78, accesorios-cuerdas 74
    category_ids=(54, 55, 56, 57, 78, 74, 62, 101),  # v1.5: cuerdas 62; v1.6: bajos 101
    enabled=True,  # docs/sources/ecmusika.md: sin términos publicados
)

AUDIOPRO = SourceConfig(
    slug="audiopro-ec",
    name="AudioPro Music",
    website_url="https://audiopromusic.com",
    api_url="https://audiopromusic.com/wp-json/wc/store/v1/products",
    # guitarras 129/130/131, amplificadores 136/138/139, pedales 143, pedalboards 161,
    # cables 165, correas 166, estuches 164, otros-accesorios 173
    category_ids=(129, 130, 131, 136, 138, 139, 143, 161, 165, 166, 164, 173),
    enabled=False,  # docs/sources/audiopro.md: términos prohíben acceso automatizado
)

DISTRIMUSIC = SourceConfig(
    slug="distrimusic-ec",
    name="Distrimusic",
    website_url="https://distrimusicstore.com",
    api_url="https://distrimusicstore.com/wp-json/wc/store/v1/products",
    # guitarras 208/460/213/495/214/345, amplificadores 1031/572/857, pedal 1129,
    # pedaleras-multiefectos 1124, procesador 2261, cable-instrumento 387,
    # correa-de-guitarra 832, estuches de guitarra 843/858
    category_ids=(208, 460, 213, 495, 214, 345, 1031, 572, 857, 1129, 1124, 2261, 387, 832,
                  843, 858),
    enabled=False,  # docs/sources/distrimusic.md: términos prohíben republicar
)

MASMUSIKA = SourceConfig(
    slug="masmusika-ec",
    name="Mas Musika",
    website_url="https://masmusika.com",
    api_url="https://masmusika.com/wp-json/wc/store/v1/products",
    # guitarras 293 + 1015-1020/1586; amplificadores de guitarra 2084/2083 y gabinetes 2119/2120;
    # efectos 292/1009/2118/2117 y pedales-y-efectos 1585/2135/1595/1593/2136;
    # cables-para-instrumento 2100; correas 905; bolsos y estuches 278/2090/2091/2097/2098/909/1409
    category_ids=(293, 1015, 1016, 1017, 1018, 1019, 1020, 1586, 2084, 2083, 2119, 2120, 292,
                  1009, 2118, 2117, 1585, 2135, 1595, 1593, 2136, 2100, 905, 278, 2090, 2091,
                  2097, 2098, 909, 1409,
                  # v1.3: stands de guitarra 1804/2201/1802/2200, seguros de correa 2068/2047,
                  # afinadores 1343
                  1804, 2201, 1802, 2200, 2068, 2047, 1343,
                  # v1.5: accesorios-de-guitarra 271 (capos, limpiadores, afinadores…),
                  # cuerdas 287, accesorios-de-efecto 1770, fuentes 2134/2036, otros 2128/1756
                  271, 287, 1770, 2134, 2036, 2128, 1756,
                  # v1.6: bajos 276/963, amplificadores de bajo 1368/2082, fundas de bajo
                  # 2088/2094/2093, accesorios-de-bajo 270, multiefectos de bajo 2116
                  276, 963, 1368, 2082, 2088, 2094, 2093, 270, 2116),
    enabled=True,  # docs/sources/masmusika.md
)

EQMUSIC = SourceConfig(
    slug="eqmusic-ec",
    name="EQMusic",
    website_url="https://eqmusic.net",
    api_url="https://eqmusic.net/wp-json/wc/store/v1/products",
    # guitarras 73/254/74/91/252/340/2233, amplificadores 174, pedales 2173,
    # p-guitarras (accesorios para guitarra) 82
    # v1.5: accesorios 81; v1.6: bajos-electricos 255
    category_ids=(73, 254, 74, 91, 252, 340, 2233, 174, 2173, 82, 81, 255),
    enabled=True,  # docs/sources/eqmusic.md
)

SOURCES: dict[str, SourceConfig] = {
    s.slug: s for s in (IMPORTMUSIC, DITRONICS, ECMUSIKA, AUDIOPRO, DISTRIMUSIC, MASMUSIKA, EQMUSIC)
}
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
