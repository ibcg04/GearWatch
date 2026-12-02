"""Taxonomía propia de RiffScout (v1.2 D3/D12; v1.5: accesorios con subcategorías).

`classify_full(name, source_categories)` devuelve `(categoría, subcategoría)`:
- categorías: guitarras, amplificadores, pedales, pedaleras y accesorios;
- accesorios es «todo lo demás» de guitarra y lleva una subcategoría (SUBCATEGORIES);
- `(None, None)` = fuera del catálogo (otros instrumentos, micrófonos de voz, audio…).

Reglas exactas por tokens: minúsculas, sin acentos, tokens alfanuméricos; una regla casa
solo con tokens (o secuencias de tokens) completos, nunca con subcadenas. Gana la regla
que empieza más a la izquierda del nombre (el tipo suele ir primero: «Funda para guitarra»
frente a «Guitarra con funda»); en empate gana la frase más larga y luego el orden.
"""
from __future__ import annotations

import re
import unicodedata

# v1.6: «bajos» es categoría principal (instrumentos); amplis, cuerdas y fundas de bajo van a
# amplificadores y accesorios.
CATEGORIES = ("guitarras", "bajos", "amplificadores", "pedales", "pedaleras", "accesorios")

SUBCATEGORIES = (
    "cables", "correas", "forros", "soportes", "cuerdas", "puas", "afinadores", "capos",
    "limpieza", "interfaces", "ecualizadores", "energia", "inalambricos", "repuestos", "otros",
)

LABELS = {
    "guitarras": "Guitarras", "bajos": "Bajos", "amplificadores": "Amplificadores", "pedales": "Pedales",
    "pedaleras": "Pedaleras", "accesorios": "Accesorios",
}

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokens(text: str) -> list[str]:
    plain = unicodedata.normalize("NFKD", text.lower())
    plain = "".join(ch for ch in plain if not unicodedata.combining(ch))
    return _TOKEN_RE.findall(plain)


def _first(toks: list[str], phrases: tuple[str, ...]) -> tuple[int, int] | None:
    """(posición, -longitud) de la coincidencia más a la izquierda y, en empate, más larga."""
    best = None
    for phrase in phrases:
        words = phrase.split()
        n = len(words)
        for i in range(len(toks) - n + 1):
            if toks[i:i + n] == words:
                if best is None or (i, -n) < best:
                    best = (i, -n)
                break
    return best


# Fuera del catálogo: otros instrumentos, voz, audio general, iluminación.
_EXCLUDE = (
    "pedal de sostenido", "pedal sostenido", "sustain pedal", "pedal sustain", "pedal de sustain",
    "pedal de bombo", "pedal para bombo", "bass drum pedal", "hi hat", "hihat",
    "baqueta", "baquetas", "sticks", "platillo", "platillos", "cymbal", "cymbals", "redoblante",
    "snare", "timbal", "timbales", "bombo", "parche", "parches", "cajon", "maraca", "maracas",
    "teclado", "keyboard", "piano", "bateria", "drum", "drums", "ukulele", "ukelele", "violin",
    "viola", "violoncello", "cello", "saxo", "saxofon", "clarinete", "flauta", "trompeta",
    "microfono", "microfonos", "microphone", "audifonos", "headphones", "parlante", "parlantes",
    "altavoz", "subwoofer", "luz", "luces", "iluminacion", "partitura", "partituras", "atril",
    "atriles", "hdmi", "ethernet", "rj45", "pedal de voz", "vocal", "consola", "mezcladora",
    "cable de poder", "cable de corriente", "power cable", "computadora", "laptop", "celular",
    "pad de practica", "pad practica", "mallet", "mazo", "caja directa", "di box",
    "contrabajo", "sub bajo", "sub bajos", "subbajo",
)

# Accesorios: (subcategoría, frases). La posición en el nombre manda; el orden solo
# desempata coincidencias de igual posición y longitud.
_ACCESSORY_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("correas", ("correa", "correas", "strap", "straps", "tahali", "strap lock", "strap locks",
                 "seguro de correa", "seguros de correa", "straplock", "straplocks")),
    ("forros", ("forro", "forros", "funda", "fundas", "estuche", "estuches", "gig bag", "gigbag",
                "case", "hard case", "bag", "maleta", "bolso")),
    ("soportes", ("soporte", "soportes", "pedestal", "pedestales", "stand", "stands", "colgador",
                  "colgadores", "hanger", "wall mount", "gancho")),
    ("cuerdas", ("cuerda", "cuerdas", "string", "strings", "string set", "encordado",
                 "juego de cuerdas")),
    ("puas", ("pua", "puas", "pick", "picks", "plumilla", "plumillas", "vitela", "vitelas",
              "pickholder")),
    ("afinadores", ("afinador", "afinadores", "tuner", "sintonizador")),
    ("capos", ("capo", "capos", "capotraste", "cejilla")),
    ("limpieza", ("limpiador", "limpiadores", "limpieza", "kit de limpieza", "polish", "pulidor",
                  "cleaner", "lemon oil", "aceite de limon", "fingerease", "pano", "microfibra")),
    ("interfaces", ("interfaz", "interface", "interfase", "interfaces", "interfases")),
    ("ecualizadores", ("ecualizador", "ecualizadores", "equalizer", "equaliser", "eq")),
    ("energia", ("fuente de poder", "fuente de alimentacion", "fuentes de poder", "power supply",
                 "adaptador", "adapter", "banco de energia", "power bank", "eliminador")),
    ("inalambricos", ("inalambrico", "inalambrica", "inhalambrico", "wireless")),
    ("cables", ("cable", "cables", "patch", "plug a plug", "conector", "conectores", "plug")),
    ("repuestos", ("pastilla", "pastillas", "pickup", "pickups", "microfono de guitarra",
                   "microfonos de guitarra", "microfono para guitarra", "perilla", "perillas",
                   "potenciometro", "potenciometros", "clavija", "clavijas", "clavijero",
                   "clavijeros", "cejuela", "puente", "golpeador", "pickguard", "selector",
                   "enrollador", "slide", "tremolo arm", "palanca")),
    ("otros", ("exhibidor", "exhibidores", "display", "organizador")),
)

# Clases fuertes del resto (sin subcategoría).
_MAIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("pedaleras", ("pedalera", "pedaleras", "multiefecto", "multiefectos", "multi efecto",
                   "multi efectos", "multi effects", "multi effect", "procesador", "processor",
                   "pedalboard", "pedal board", "pedaltrain", "amp modeler", "modeler")),
    ("amplificadores", ("amplificador", "amplificadores", "amplifier", "amplifiers", "amp", "amps",
                        "combo", "cabezal", "head", "cabinet", "gabinete", "cabina")),
    ("pedales", ("pedal", "pedales")),
)

_RULES = tuple((("accesorios", sub), phrases) for sub, phrases in _ACCESSORY_RULES) + tuple(
    ((cat, None), phrases) for cat, phrases in _MAIN_RULES)

# Palabras débiles: suelen ser adjetivos o modelos («Guitar Wah Pedal»). Solo deciden si
# ninguna regla fuerte casa.
_GUITAR = ("guitarra", "guitarras", "guitar", "guitars", "electroacustica", "requinto")
_BASS = ("bajo", "bajos", "bass", "basses")
_STRING_INSTRUMENT = _GUITAR + _BASS + ("guit",)
_EFFECTS = ("efectos", "overdrive", "distortion", "distorsion", "fuzz", "delay", "reverb",
            "chorus", "looper", "wah", "compressor", "compresor", "booster", "phaser",
            "flanger", "tremolo", "octaver")
_WEAK: tuple[tuple[tuple[str, str | None], tuple[str, ...]], ...] = (
    (("guitarras", None), _GUITAR),
    (("bajos", None), _BASS),
    (("amplificadores", None), ("preamplificador", "preamp")),
    (("pedales", None), _EFFECTS),
)

# Combos: «Guitarra X + Estuche», «… con funda», «… w/bag», «… C/ESTUCHE».
_BUNDLE_RE = re.compile(r"\s(?:con|incluye|includes|with)\s|\s(?:w|c)/\s*|\s?\+\s?",
                        re.IGNORECASE)

# Respaldo por slug de categoría de la tienda: (categoría, subcategoría).
_G, _B, _A, _P, _PD, _X = (
    "guitarras", "bajos", "amplificadores", "pedales", "pedaleras", "accesorios")
_SLUG_MAP: dict[str, tuple[str, str | None]] = {
    **{s: (_G, None) for s in (
        "guitarras", "guitarras-electricas", "guitarras-acusticas", "guitarra-electrica",
        "electroacusticas", "acusticas", "guitarras-electroacusticas", "electrica",
        "electroacustica", "clasica", "electroclasica", "acustica",
        "guitarras-acusticas-electroacusticas", "guitarras-clasicas", "guitarras-electroclasicas",
        "guitarras-electricas-inteligentes", "guitarras-electroacusticas-y-clasicas")},
    **{s: (_B, None) for s in ("bajos", "bajo-electrico", "bajos-electricos")},
    **{s: (_A, None) for s in (
        "amplificador-de-bajo", "amplificadores-de-bajo", "amplificadores-de-bajo-electrico",
        "amplificadores-para-bajo", "amplificadores-para-bajo-electrico",
        "amplificador-de-guitarra", "amplificadores-de-guitarra",
        "amplificadores-para-guitarra-electrica", "amplificadores-para-guitarra-electroacustica",
        "amplificadores-para-guitarra-acustica", "cabinas-para-guitarra",
        "amplificadores-de-instrumentos", "combo-de-guitarra", "amplificadores",
        "amplificadores-de-guitarra-electrica", "amplificadores-de-guitarra-electroacustica",
        "gabinetes-para-guitarra-electrica", "preamplificadores")},
    **{s: (_P, None) for s in (
        "pedaleras-efectos", "pedaleras", "pedales", "pedal", "efectos", "pedales-y-efectos",
        "pedales-de-efecto", "pedales-de-guitarra-electrica")},
    **{s: (_PD, None) for s in (
        "pedalboards", "pedaleras-multiefectos", "procesador-multiefectos",
        "multiefectos-para-guitarra-electrica", "multiefectos-para-guitarra-electroacustica",
        "multiefectos-inteligentes", "multiefectos-para-bajo-electrico")},
    **{s: (_X, "cables") for s in ("cables", "cable-instrumento", "cables-para-instrumento")},
    **{s: (_X, "correas") for s in (
        "correas", "correa-de-guitarra", "seguros-de-correa-de-guitarra", "aseguradores-de-correa",
        "accesorios-correas-para-guitarra")},
    **{s: (_X, "forros") for s in (
        "estuches", "estuche-de-guitarra-electrica", "estuche-de-guitarra-acustica-clasica",
        "bolsos-y-estuches", "bolsos-para-guitarra-electrica", "bolsos-para-guitarra-clasica",
        "estuches-para-guitarra", "estuches-de-guitarra", "estuches-para-pedal",
        "bolsos-de-guitarra", "bolsos-para-bajo-electrico", "estuches-para-bajo",
        "estuches-para-bajo-electrico")},
    **{s: (_X, "soportes") for s in (
        "stands-para-guitarra-y-bajo", "stands-de-guitarra-y-bajo",
        "stands-de-pie-para-guitarra-y-bajo", "pedestales-para-guitarra")},
    **{s: (_X, "cuerdas") for s in (
        "cuerdas", "cuerdas-para-guitarra-electrica", "cuerdas-para-guitarra-acustica",
        "cuerdas-para-guitarra-acustica-electroacustica", "cuerdas-para-guitarra-clasica",
        "cuerdas-para-guitarra-clasica-electroclasica",
        "cuerdas-para-guitarra-acustica-y-o-electrica", "cuerdas-para-guitarra-electroacustica",
        "cuerdas-de-guitarra-electrica", "cuerdas-para-bajo-electrico", "cuerdas-de-bajo")},
    **{s: (_X, "afinadores") for s in ("afinadores", "afinadores-para-guitarra")},
    **{s: (_X, "capos") for s in ("capos",)},
    **{s: (_X, "limpieza") for s in ("limpiadores",)},
    **{s: (_X, "energia") for s in ("fuentes-de-poder", "fuentes-de-alimentacion")},
    **{s: (_X, "repuestos") for s in (
        "microfonos-de-guitarra", "microfonos-de-guitarra-electrica",
        "repuestos-de-guitarra-electrica", "perillas-para-guitarra", "potenciometros-de-guitarra",
        "pickups-para-guitarra")},
    **{s: (_X, "puas") for s in ("vitelas-para-guitarra", "vitelas", "porta-vitelas")},
    **{s: (_X, "correas") for s in ("seguros",)},
    **{s: (_X, "soportes") for s in ("soportes", "angulos-para-guitarra")},
    **{s: (_X, "repuestos") for s in (
        "microfonos-de-bajo-electrico", "winders", "herramientas", "silencciadores-de-cuerda",
        "silenciadores-de-cuerda")},
    **{s: (_X, "cables") for s in ("adaptadores",)},
    **{s: (_P, None) for s in ("efectos-de-sonido",)},
    **{s: (_X, "otros") for s in (
        "accesorios-de-guitarra", "accesorios-para-guitarra", "accesorios-cuerdas",
        "accesorios-instrumentos-musicales", "cables-y-accesorios", "p-guitarras", "accesorios",
        "accesorios-de-efecto", "accesorios-para-guitarra-y-bajo", "otros-accesorios",
        "accesorios-de-bajo")},
}

_SLUG_ID_RE = re.compile(r"-\d+$")


def _slug(value: str) -> str:
    """«guitarras-electricas-1018» → «guitarras-electricas» (Mas Musika añade el id)."""
    return _SLUG_ID_RE.sub("", value)


def _hint(source_categories) -> tuple[str, str | None] | None:
    """La pista más específica: una subcategoría concreta gana a «accesorios/otros»."""
    hints = [_SLUG_MAP[s] for s in map(_slug, source_categories) if s in _SLUG_MAP]
    specific = [h for h in hints if h != (_X, "otros")]
    return (specific or hints or [None])[0]


_FOREIGN_SLUGS = frozenset({
    "baquetas", "baterias", "bateria", "percusion", "accesorios-de-bateria", "pad", "zildjian",
    "pdp", "regaltip", "teclados", "pianos", "accesorios-de-viento", "violines",
})


def classify_full(name: str, source_categories=()) -> tuple[str | None, str | None]:
    if any(_slug(s) in _FOREIGN_SLUGS for s in source_categories):
        return None, None  # «Baquetas», «Zildjian»… llegan por categorías amplias
    toks = tokens(_BUNDLE_RE.split(name, maxsplit=1)[0])
    full = tokens(name)
    hint = _hint(source_categories)
    strong = [(*at, prio, cls) for prio, (cls, phrases) in enumerate(_RULES)
              if (at := _first(toks, phrases)) is not None]
    weak = [(*at, prio, cls) for prio, (cls, phrases) in enumerate(_WEAK)
            if (at := _first(toks, phrases)) is not None]
    excluded = _first(toks, _EXCLUDE)
    # Una exclusión manda solo si aparece antes (o igual de pronto y más larga) que toda
    # clase: «Guitarra … | Cuerdas nylon» es guitarra; «micrófono de guitarra», repuesto.
    first_class = min([c[:2] for c in strong + weak], default=None)
    if excluded is not None and (first_class is None or excluded <= first_class):
        return None, None
    if toks[:1] == ["kit"] and (_first(full, _GUITAR) is not None or hint == (_G, None)):
        return _G, None  # «Kit Fender Squier … Combo + amplificador»
    guitar_at = _first(toks, _GUITAR)
    if guitar_at is not None and guitar_at[0] == 0 and not any(c[0] == 0 for c in strong):
        return _G, None  # en español el tipo va primero: «Guitarra X … EB/ estuche»
    bass_at = _first(toks, _BASS)
    if bass_at is not None and bass_at[0] == 0 and not any(c[0] == 0 for c in strong)             and not _first(toks, _EFFECTS):
        return _B, None  # «Bajo eléctrico Fender Precision»
    if strong:
        cls = min(strong)[3]
        if cls == (_X, "soportes") and not (
                _first(full, _STRING_INSTRUMENT) is not None or hint == (_X, "soportes")):
            return None, None  # «pedestal de teclado» no es de guitarra
        # «Pedal multiefectos» es una pedalera; la tienda también lo distingue mejor.
        if cls == (_P, None) and (hint == (_PD, None) or any(c[3] == (_PD, None) for c in strong)):
            return _PD, None
        # «Pedal ecualizador», «pedal afinador», «pedal … fuente de poder»: el sustantivo
        # que importa es el accesorio.
        if cls == (_P, None):
            for c in sorted(strong):
                if c[3] in ((_X, "ecualizadores"), (_X, "afinadores"), (_X, "energia")):
                    return c[3]
        return cls
    if weak:
        cls = min(weak)[3]
        # «Bass Overdrive», «Bass Chorus»: el efecto manda sobre el adjetivo «bass».
        if cls == (_B, None) and _first(toks, _EFFECTS):
            return _P, None
        # «Ampeg Rocket Bass RB-108» en «amplificador-de-bajo»: guitarra/bajo es solo un
        # adjetivo; si la tienda dice amplificador, pedal o accesorio, manda la tienda.
        if cls in ((_G, None), (_B, None)) and hint is not None and hint[0] not in (_G, _B):
            return hint
        return cls
    if hint is not None:
        return hint
    # v1.5: lo demás que llega de categorías de guitarra es un accesorio.
    return _X, "otros"


def classify(name: str, source_categories=()) -> str | None:
    return classify_full(name, source_categories)[0]
