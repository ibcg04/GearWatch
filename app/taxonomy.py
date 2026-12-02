"""Taxonomía propia de GearWatch (v1.2, D3, D12).

`classify(name, source_categories)` devuelve una de las seis clases o None.
(v1.3: «correas» y «forros» pasaron a «accesorios», que también incluye soportes de guitarra.)
Reglas exactas por tokens: el texto se pasa a minúsculas, se le quitan los acentos
y se parte en tokens alfanuméricos; una regla casa solo con tokens (o secuencias
de tokens) completos, nunca con subcadenas.
"""
from __future__ import annotations

import re
import unicodedata

# v1.3: «accesorios» reúne correas, seguros, soportes, afinadores, capos y forros
# (fundas, estuches, gig bags).
CATEGORIES = ("guitarras", "amplificadores", "pedales", "pedaleras", "cables", "accesorios")

LABELS = {
    "guitarras": "Guitarras",
    "amplificadores": "Amplificadores",
    "pedales": "Pedales",
    "pedaleras": "Pedaleras",
    "cables": "Cables",
    "accesorios": "Accesorios",
}

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokens(text: str) -> list[str]:
    plain = unicodedata.normalize("NFKD", text.lower())
    plain = "".join(ch for ch in plain if not unicodedata.combining(ch))
    return _TOKEN_RE.findall(plain)


def _first(toks: list[str], phrases: tuple[str, ...]) -> int | None:
    """Posición del primer token donde empieza alguna de las frases."""
    best = None
    for phrase in phrases:
        words = phrase.split()
        n = len(words)
        for i in range(len(toks) - n + 1):
            if toks[i:i + n] == words:
                best = i if best is None else min(best, i)
                break
    return best


# Excepciones: aunque contengan una palabra clave, quedan fuera del catálogo.
_EXCLUDE = (
    "pedal de sostenido", "pedal sostenido", "sustain pedal", "pedal sustain", "pedal de sustain",
    "pedal de bombo", "pedal para bombo", "bass drum pedal", "hi hat", "hihat",
    "cuerdas", "cuerda", "strings", "string set", "encordado",
    "pua", "puas", "pick", "picks", "plumilla", "plumillas",
    "atril", "atriles",
    "cable de poder", "cable de corriente", "power cable", "hdmi", "usb", "ethernet", "rj45",
    "slide",
    "microfono", "microphone", "audifonos", "headphones", "parlante", "altavoz",
    "teclado", "keyboard", "piano", "bateria", "drum", "ukulele", "ukelele", "violin",
    "inalambrico", "inalambrica", "wireless", "exhibidor", "pedal de voz", "vocal",
    "banco de energia", "fuente de poder", "power supply", "adaptador", "adapter",
)

# Reglas en orden de prioridad: la primera que casa gana.
_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("accesorios", ("correa", "correas", "strap", "straps", "tahali", "strap lock", "strap locks",
                    "seguro de correa", "seguros de correa", "afinador", "afinadores", "tuner",
                    "capo", "capotraste", "cejilla")),
    # Soportes: solo si son para guitarra/bajo (ver `_needs_string_instrument`).
    ("soportes", ("soporte", "soportes", "pedestal", "pedestales", "stand", "stands", "colgador",
                  "colgadores", "hanger", "wall mount", "gancho")),
    ("accesorios", ("forro", "forros", "funda", "fundas", "estuche", "estuches", "gig bag", "gigbag",
                "case", "hard case", "bag", "maleta", "bolso")),
    ("pedaleras", ("pedalera", "pedaleras", "multiefecto", "multiefectos", "multi efecto",
                   "multi efectos", "multi effects", "multi effect", "procesador", "processor",
                   "pedalboard", "pedal board", "pedaltrain", "amp modeler", "modeler")),
    ("cables", ("cable", "cables", "patch", "plug a plug", "conector", "conectores", "plug")),
    ("amplificadores", ("amplificador", "amplificadores", "amplifier", "amplifiers", "amp", "amps", "combo", "cabezal",
                        "head", "cabinet", "gabinete", "cabina")),
    ("pedales", ("pedal", "pedales")),
)

# Palabras débiles: en los nombres suelen ser adjetivos o modelos («Guitar Wah Pedal»,
# «MG15 Reverb Amplificador»). Solo deciden si ninguna regla fuerte casa; entre ellas
# gana la que aparece primero.
_GUITAR = ("guitarra", "guitarras", "guitar", "guitars", "electroacustica", "requinto")
_STRING_INSTRUMENT = _GUITAR + ("guit", "bajo", "bajos", "bass")
_WEAK: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("guitarras", _GUITAR),
    ("amplificadores", ("preamplificador", "preamp")),
    ("pedales", ("overdrive", "distortion", "distorsion", "fuzz", "delay", "reverb", "chorus",
                 "looper", "wah", "compressor", "compresor", "booster", "phaser", "flanger",
                 "tremolo", "octaver")),
)

# Combos: «Guitarra X + Estuche», «… con funda», «… w/ bag» → se clasifica lo de antes.
# «w/bag» y «C/ESTUCHE» también: el separador puede ir pegado a la palabra.
_BUNDLE_RE = re.compile(r"\s(?:con|incluye|includes|with)\s|\s(?:w|c)/\s*|\s?\+\s?",
                        re.IGNORECASE)

# Mapa de respaldo por slug de categoría de la tienda (si el nombre no decide).
_SLUG_MAP = {
    "guitarras": "guitarras", "guitarras-electricas": "guitarras", "guitarras-acusticas": "guitarras",
    "guitarra-electrica": "guitarras", "electroacusticas": "guitarras", "acusticas": "guitarras",
    "guitarras-electroacusticas": "guitarras", "electrica": "guitarras", "electroacustica": "guitarras",
    "clasica": "guitarras", "electroclasica": "guitarras", "acustica": "guitarras",
    "amplificador-de-guitarra": "amplificadores", "amplificadores-de-guitarra": "amplificadores",
    "amplificadores-para-guitarra-electrica": "amplificadores",
    "amplificadores-para-guitarra-electroacustica": "amplificadores",
    "amplificadores-para-guitarra-acustica": "amplificadores", "cabinas-para-guitarra": "amplificadores",
    "amplificadores-de-instrumentos": "amplificadores", "combo-de-guitarra": "amplificadores",
    "pedaleras-efectos": "pedales", "pedaleras": "pedales", "pedales": "pedales", "pedal": "pedales",
    "pedalboards": "pedaleras", "pedaleras-multiefectos": "pedaleras",
    "procesador-multiefectos": "pedaleras",
    "cables": "cables", "cable-instrumento": "cables",
    "correas": "accesorios", "correa-de-guitarra": "accesorios",
    "estuches": "accesorios", "estuche-de-guitarra-electrica": "accesorios",
    "estuche-de-guitarra-acustica-clasica": "accesorios",
    # v1.3: Mas Musika y EQMusic (los slugs de Mas Musika terminan en «-<id>», ver `_slug`)
    "guitarras-acusticas-electroacusticas": "guitarras", "guitarras-clasicas": "guitarras",
    "guitarras-electroclasicas": "guitarras", "guitarras-electricas-inteligentes": "guitarras",
    "guitarras-electroacusticas-y-clasicas": "guitarras",
    "amplificadores": "amplificadores", "amplificadores-de-guitarra-electrica": "amplificadores",
    "amplificadores-de-guitarra-electroacustica": "amplificadores",
    "gabinetes-para-guitarra-electrica": "amplificadores",
    "efectos": "pedales", "pedales-y-efectos": "pedales", "pedales-de-efecto": "pedales",
    "pedales-de-guitarra-electrica": "pedales", "preamplificadores": "amplificadores",
    "multiefectos-para-guitarra-electrica": "pedaleras",
    "multiefectos-para-guitarra-electroacustica": "pedaleras",
    "multiefectos-inteligentes": "pedaleras",
    "cables-para-instrumento": "cables",
    "bolsos-y-estuches": "accesorios", "bolsos-para-guitarra-electrica": "accesorios",
    "bolsos-para-guitarra-clasica": "accesorios", "estuches-para-guitarra": "accesorios",
    "estuches-de-guitarra": "accesorios", "estuches-para-pedal": "accesorios", "bolsos-de-guitarra": "accesorios",
    "stands-para-guitarra-y-bajo": "accesorios", "stands-de-guitarra-y-bajo": "accesorios",
    "stands-de-pie-para-guitarra-y-bajo": "accesorios", "pedestales-para-guitarra": "accesorios",
    "seguros-de-correa-de-guitarra": "accesorios", "aseguradores-de-correa": "accesorios",
    "afinadores-para-guitarra": "accesorios",
}

_SLUG_ID_RE = re.compile(r"-\d+$")


def _slug(value: str) -> str:
    """«guitarras-electricas-1018» → «guitarras-electricas» (Mas Musika añade el id)."""
    return _SLUG_ID_RE.sub("", value)


def classify(name: str, source_categories: list[str] | tuple[str, ...] = ()) -> str | None:
    """El tipo de producto suele ser el primer sustantivo del nombre («Funda para
    guitarra», «Guitarra con funda»): gana la regla que casa más a la izquierda;
    en empate, la exclusión y luego el orden de `_RULES`."""
    toks = tokens(_BUNDLE_RE.split(name, maxsplit=1)[0])
    slugs = [_slug(s) for s in source_categories]
    hint = next((_SLUG_MAP[s] for s in slugs if s in _SLUG_MAP), None)
    strong = [(at, prio, cat) for prio, (cat, phrases) in enumerate(_RULES)
              if (at := _first(toks, phrases)) is not None]
    weak = [(at, prio, cat) for prio, (cat, phrases) in enumerate(_WEAK)
            if (at := _first(toks, phrases)) is not None]
    excluded_at = _first(toks, _EXCLUDE)
    # Una exclusión solo manda si aparece antes que cualquier clase («Guitarra … |
    # Cuerdas nylon» es una guitarra; «Cuerdas para guitarra» no).
    first_class = min([c[0] for c in strong + weak], default=None)
    if excluded_at is not None and (first_class is None or excluded_at <= first_class):
        return None
    if toks[:1] == ["kit"] and (_first(tokens(name), _GUITAR) is not None or hint == "guitarras"):
        return "guitarras"  # «Kit Fender Squier … Combo + amplificador»
    if _first(toks, _GUITAR) == 0 and not any(at == 0 for at, _, _ in strong):
        return "guitarras"  # en español el tipo va primero: «Guitarra X … EB/ estuche»
    if strong:
        found = min(strong)[2]
        if found == "soportes":
            # «Pedestal de guitarra» es un accesorio; «pedestal de teclado», no.
            guitar_stand = _first(tokens(name), _STRING_INSTRUMENT) is not None or hint == "accesorios"
            return "accesorios" if guitar_stand else None
        # «Pedal multiefectos» es una pedalera: «pedal» es genérico. La tienda también
        # distingue multiefectos de pedales sueltos mejor que el nombre.
        if found == "pedales" and (hint == "pedaleras" or any(c == "pedaleras" for _, _, c in strong)):
            return "pedaleras"
        return found
    if weak:
        return min(weak)[2]
    return hint
