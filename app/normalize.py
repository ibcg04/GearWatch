"""Normalización de nombres de producto: marca, modelo y clave de coincidencia (v0.5, D5-D6).

Funciones puras y deterministas. Se prefiere no unir (falso negativo) a unir mal
(falso positivo): si falta la marca o el modelo, no hay clave.
"""
from __future__ import annotations

import html
import re
import unicodedata
from dataclasses import dataclass

# Marca canónica -> alias (en minúsculas, sin acentos). El alias más largo gana.
BRANDS: dict[str, tuple[str, ...]] = {
    "Ampeg": ("ampeg",),
    "Behringer": ("behringer",),
    "Boss": ("boss",),
    "DigiTech": ("digitech",),
    "Dunlop": ("dunlop mxr", "dunlop", "mxr"),
    "Electro-Harmonix": ("electro harmonix", "electroharmonix", "ehx"),
    "Fender": ("fender",),
    "Hotone": ("hotone",),
    "Ibanez": ("ibanez",),
    "Joyo": ("joyo",),
    "Line 6": ("line 6", "line6"),
    "Mooer": ("mooer",),
    "Nux": ("nux",),
    "Orange": ("orange",),
    "Strymon": ("strymon",),
    "TC Electronic": ("tc electronic", "tc"),
    "Vox": ("vox",),
    "Zoom": ("zoom",),
    # v1.2 D5: guitarras, amplificadores y accesorios
    "Blackstar": ("blackstar",),
    "Cort": ("cort",),
    "D'Addario": ("d addario", "daddario"),
    "Epiphone": ("epiphone",),
    "Ernie Ball": ("ernie ball", "ernieball"),
    "ESP": ("esp",),
    "Fishman": ("fishman",),
    "Gator": ("gator",),
    "Gibson": ("gibson",),
    "Gretsch": ("gretsch",),
    "Jackson": ("jackson",),
    "Kirlin": ("kirlin",),
    "Laney": ("laney",),
    "Levy's": ("levy s", "levys"),
    "LTD": ("ltd",),
    "Marshall": ("marshall",),
    "Martin": ("martin",),
    "Peavey": ("peavey",),
    "Planet Waves": ("planet waves",),
    "PRS": ("prs",),
    "Schecter": ("schecter",),
    "Squier": ("squier",),
    "Taylor": ("taylor",),
    "Valeton": ("valeton",),
    "Washburn": ("washburn",),
    "Yamaha": ("yamaha",),
}

# Palabras descriptivas que cortan el modelo (español e inglés).
STOPWORDS = frozenset({
    "pedal", "pedales", "pedalera", "pedalboard", "efecto", "efectos", "de", "para", "la",
    "el", "y", "con", "guitarra", "guitar", "bajo", "bass", "multiefecto", "multiefectos",
    "procesador", "modulo", "amplificador", "switch", "estuche", "banco", "effects", "effect",
    # v1.2 D5: tipos de producto, colores y acabados (no forman parte del modelo)
    "amplificadores", "combo", "cabezal", "cable", "correa", "funda", "forro", "electrica",
    "electroacustica", "acustica", "clasica", "reverb", "negro", "negra", "black", "blanco",
    "blanca", "white", "natural", "sunburst", "rojo", "roja", "red", "azul", "blue", "gris",
    "gray", "grey", "verde", "green", "cafe", "brown", "vintage", "satin", "gloss", "mate",
})

MAX_MODEL_TOKENS = 3
MIN_MODEL_LEN = 3

_SEGMENT_SPLIT = re.compile(r"\s+[|–—-]\s+|\s*[|(]\s*")


@dataclass(frozen=True)
class Normalized:
    brand: str | None
    model: str | None
    match_key: str | None


def _clean_text(name: str) -> str:
    return unicodedata.normalize("NFKC", html.unescape(name)).strip()


def _fold(token: str) -> str:
    """Minúsculas, sin acentos ni signos: solo letras y dígitos."""
    decomposed = unicodedata.normalize("NFKD", token)
    ascii_only = decomposed.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]", "", ascii_only.lower())


def _brand_alias_tokens() -> list[tuple[str, tuple[str, ...]]]:
    pairs = []
    for brand, aliases in BRANDS.items():
        for alias in aliases:
            pairs.append((brand, tuple(_fold(t) for t in alias.split())))
    pairs.sort(key=lambda p: len(p[1]), reverse=True)  # el alias más largo primero
    return pairs


_ALIASES = _brand_alias_tokens()


def _find_brand(folded: list[str]) -> tuple[str, int, int] | None:
    """Devuelve (marca, índice inicial, índice final exclusivo) de la primera aparición."""
    best: tuple[int, int, str, int] | None = None  # (inicio, -largo, marca, fin)
    for brand, alias in _ALIASES:
        n = len(alias)
        for i in range(len(folded) - n + 1):
            if tuple(folded[i:i + n]) == alias:
                cand = (i, -n, brand, i + n)
                if best is None or cand[:2] < best[:2]:
                    best = cand
                break
    if best is None:
        return None
    return best[2], best[0], best[3]


def normalize(name: str) -> Normalized:
    text = _clean_text(name)
    for segment in _SEGMENT_SPLIT.split(text):
        tokens = segment.split()
        folded = [_fold(t) for t in tokens]
        found = _find_brand(folded)
        if found is None:
            continue
        brand, _, end = found
        model_tokens: list[str] = []
        for tok, fold in zip(tokens[end:], folded[end:]):
            if not model_tokens:
                if any(c.isdigit() for c in fold):
                    model_tokens.append(tok)
                continue
            if fold in STOPWORDS or not fold:
                break
            model_tokens.append(tok)
            if len(model_tokens) == MAX_MODEL_TOKENS:
                break
        model_norm = "".join(_fold(t) for t in model_tokens)
        if len(model_norm) < MIN_MODEL_LEN:
            return Normalized(brand, None, None)
        brand_slug = re.sub(r"[^a-z0-9]+", "-", brand.lower()).strip("-")
        return Normalized(brand, " ".join(model_tokens), f"{brand_slug}:{model_norm}")
    return Normalized(None, None, None)
