"""Clasificador de la taxonomía propia (v1.2, D3, D10, D12). Nombres reales de las tiendas."""
import pytest

from app.taxonomy import CATEGORIES, classify, tokens


@pytest.mark.parametrize("name,cats,expected", [
    # guitarras (incluidos combos con estuche/funda y kits)
    ("Guitarra SCHECTER SGR C-1 3804 Eléctrica EB/ estuche", [], "guitarras"),
    ("Fender CD140SCE NAT + Estuche rigido original", ["electroacusticas"], "guitarras"),
    ("GODIN FREEWAY SA LIGHT BURST FLAME W/ BAG", ["guitarras"], "guitarras"),
    ("Guitarra Clásica TAYSTE CG33-39 | Cuerdas Nylon – Color Natural", [], "guitarras"),
    ("Kit Fender Squier Debut Black | Stratocaster Combo PK-BLK + Amplificador",
     ["guitarra-electrica"], "guitarras"),
    ("JACKSON JS32 DINKY ARCH TOP", ["guitarras-electricas"], "guitarras"),
    # amplificadores
    ("Marshall MG15CFR Reverb – Amplificador de Guitarra", [], "amplificadores"),
    ("Combo de Guitarra Eléctrica VOZ&AUDIO | ZMS001-BK", [], "amplificadores"),
    ("BOSS KTN-50 Guitar Amplifier", ["guitarras"], "amplificadores"),
    ("SYNERGY – SOLDANO SLO – Módulo Preamplificador para Guitarra Eléctrica", [], "amplificadores"),
    # pedales: «guitar» es adjetivo y los nombres de efecto son débiles
    ("HOTONE – Wong Press – Guitar Wah/Volume/Expression Pedal", [], "pedales"),
    ("BOSS DS-1X | Pedal de distorsión efecto de Guitarra", ["pedaleras"], "pedales"),
    ("Pedal de guit. NUX NCH-4 Ukiyo- Chorus", [], "pedales"),
    ("ELECTRO-HARMONIX Big Muff Fuzz", [], "pedales"),
    # pedaleras: por nombre o porque la tienda dice multiefectos
    ("Pedalera MOOER GE150 Plus Li electrica 200 efectos looper", [], "pedaleras"),
    ("VALETON – GP-180 – Mini AMP Modeler and FX Processor", [], "pedaleras"),
    ("Pedal de Efectos MOOER GE200 PRO | Para Guitarra", ["pedaleras-multiefectos"], "pedaleras"),
    ("PEDALTRAIN – Metro 20 – 50 x 20 CM – Hard Case", [], "pedaleras"),
    ("Nux MG-50LI WH | Pedal Multiefectos para Guitarra", ["pedaleras"], "pedaleras"),
    ("Boss ME-80 | Pedal multiefecto", [], "pedaleras"),
    # cables y accesorios (correas y forros incluidos)
    ("Cable para instrumento 3m Fender", [], "cables"),
    ("Evidence Audio – SIS PLUG – Conector para Pedales", [], "cables"),
    ("Correa para guitarra Levy's M8", [], "accesorios"),
    # v1.3: accesorios (correas, soportes de guitarra, afinadores, capos)
    ("HERCULES GS526B PLUS PEDESTAL DE GUITARRA", ["guitarras"], "accesorios"),
    ("Pedestal ON- STAGE GS-7353B  de 3 guit. para escenario", [], "accesorios"),
    ("Hercules GSP40WB", ["stands-para-guitarra-y-bajo-1804"], "accesorios"),
    ("Afinador KORG GA-40 guitarra y bajo", [], "accesorios"),
    ("Capo Kyser KG6B", [], "accesorios"),
    ("ERNIE BALL P04040 RED POLYPRO STRAP", [], "accesorios"),
    # v1.3: separadores pegados y slugs con id (Mas Musika)
    ("EPIPHONE Les Paul Standard 60s w/bag Cobra Burst", ["guitarras-electricas-1018"], "guitarras"),
    ("GUITARRA ELECTROCLASICA 39 ENGLAND LEGENDS C/ESTUCHE SET DE CUERDAS", [], "guitarras"),
    ("FENDER Standard Telecaster | Olympic White", ["guitarras-1018"], "guitarras"),
    ("Funda para guitarra acústica Gator", [], "accesorios"),
    ("MONO – SLEEVE GUITAR BLACK – Bolso para Guitarra Eléctrica", [], "accesorios"),
])
def test_classify_real_names(name, cats, expected):
    assert classify(name, cats) == expected


@pytest.mark.parametrize("name", [
    "ROTOSOUND PN10 PURE NICKEL 10 GAUGE SET CUERDAS",
    "HERCULES KS210B PEDESTAL DE TECLADO DOBLE",
    "HERCULES BS408B PLUS ATRIL DE PARTITURAS",
    "Sistema Wireless para guitarra 2.4GH Nux B-2 Plus",
    "Exhibidor de pedal de guit NUX NPB-M Bumblebee",
    "Pedal de voz. BOSS VE-22 Efectos voz",
    "PS901 On Stage | Banco de Energía para Pedalera",
    "Pedal de sostenido Yamaha FC5",
    "Cable de poder IEC 1.8m",
    "Púas Dunlop Tortex 0.73",
    "Stand para micrófono",
])
def test_out_of_catalog(name):
    assert classify(name, ["guitarras"]) is None


@pytest.mark.parametrize("name", ["Lámpara LED para partituras", "Showcase vitrina", "Campera"])
def test_tokens_never_match_substrings(name):
    # «amp» no casa «lámpara», «case» no casa «showcase», «amp» no casa «campera».
    assert classify(name) is None


def test_slug_fallback_and_vocabulary():
    assert classify("SCHECTER Hellraiser Hybrid PT-7", ["guitarras-electricas"]) == "guitarras"
    assert classify("Producto sin pistas", ["otra"]) is None
    assert tokens("Guitarra Eléctrica ÁÉÍ") == ["guitarra", "electrica", "aei"]
    assert len(CATEGORIES) == 6
