"""Clasificador de la taxonomía propia (v1.2, D3, D10, D12). Nombres reales de las tiendas."""
import pytest

from app.taxonomy import CATEGORIES, SUBCATEGORIES, classify, classify_full, tokens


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
    ("Cable para instrumento 3m Fender", [], "accesorios"),
    ("Evidence Audio – SIS PLUG – Conector para Pedales", [], "accesorios"),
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
    "HERCULES KS210B PEDESTAL DE TECLADO DOBLE",
    "HERCULES BS408B PLUS ATRIL DE PARTITURAS",
    "Pedal de voz. BOSS VE-22 Efectos voz",
    "Pedal de sostenido Yamaha FC5",
    "Cable de poder IEC 1.8m",
    "Micrófono Shure SM58",
    "Baquetas Vic Firth 5A",
    "Stand para micrófono",
])
def test_out_of_catalog(name):
    assert classify(name, ["guitarras"]) is None


@pytest.mark.parametrize("name", ["Lámpara LED para partituras", "Showcase vitrina", "Campera"])
def test_tokens_never_match_substrings(name):
    # «amp» no casa «lámpara», «case» no casa «showcase», «amp» no casa «campera»:
    # sin reglas que casen, cae en accesorios/otros (o fuera, si es una lámpara).
    assert classify_full(name) in (("accesorios", "otros"), (None, None))


def test_slug_fallback_and_vocabulary():
    assert classify("SCHECTER Hellraiser Hybrid PT-7", ["guitarras-electricas"]) == "guitarras"
    assert classify_full("Producto sin pistas", ["otra"]) == ("accesorios", "otros")
    assert tokens("Guitarra Eléctrica ÁÉÍ") == ["guitarra", "electrica", "aei"]
    assert len(CATEGORIES) == 6


# --- v1.5: accesorios como «todo lo demás», con subcategoría -------------------------

@pytest.mark.parametrize("name,cats,sub", [
    ("Kit de limpieza Dunlop System 65", [], "limpieza"),
    ("HOTONE – JOGG – USB Guitar Audio Interface", [], "interfaces"),
    ("Interfaz de guitarra iRig HD 2", [], "interfaces"),
    ("Pedal Ecualizador Boss GE-7", [], "ecualizadores"),
    ("BOSS TU-3 Pedal Afinador", [], "afinadores"),
    ("Capo Kyser KG6B", [], "capos"),
    ("ROTOSOUND PN10 PURE NICKEL 10 GAUGE SET CUERDAS", [], "cuerdas"),
    ("Púas Dunlop Tortex 0.73", [], "puas"),
    ("Micrófono para guitarra Seymour Duncan SH-4", [], "repuestos"),
    ("Sistema Wireless para guitarra 2.4GH Nux B-2 Plus", [], "inalambricos"),
    ("PS901 On Stage | Banco de Energía para Pedalera", [], "energia"),
    ("Cable para instrumento 3m Fender", [], "cables"),
    ("Correa Levy's M8", [], "correas"),
    ("Funda Gator para guitarra", [], "forros"),
    ("HERCULES GS526B PEDESTAL DE GUITARRA", [], "soportes"),
    ("Exhibidor de pedal de guit NUX NPB-M Bumblebee", [], "otros"),
    ("Producto sin pistas", ["accesorios-de-guitarra-271"], "otros"),
    ("Producto sin pistas", ["accesorios-de-guitarra-271", "capos-903"], "capos"),
])
def test_accessory_subcategories(name, cats, sub):
    assert classify_full(name, cats) == ("accesorios", sub)
    assert sub in SUBCATEGORIES


def test_main_categories_have_no_subcategory():
    assert classify_full("BOSS DS-1 Pedal de distorsión") == ("pedales", None)
    assert classify_full("Pedalera Mooer GE150") == ("pedaleras", None)
    assert classify_full("Guitarra Fender Stratocaster") == ("guitarras", None)


@pytest.mark.parametrize("name,cats,expected", [
    ("DUNLOP 483P01MD WHITE CLASCS-12/PLYPK", ["accesorios-de-guitarra-271", "vitelas-946"], ("accesorios", "puas")),
    ("DUNLOP M294 MXR SUGAR DRIVE – EA", ["accesorios-de-guitarra-271", "efectos-de-sonido-2050"], ("pedales", None)),
    ("ERNIE BALL P09604 PEGWINDER PLUS", ["winders-947"], ("accesorios", "repuestos")),
    ("Módulo de Efectos ZOOM GM-200", [], ("pedales", None)),
    ("ZILDJIAN P1201 6″ PAD PRACTICA", ["accesorios-instrumentos-musicales"], (None, None)),
    ("Vic Firth 5A", ["baquetas", "accesorios-instrumentos-musicales"], (None, None)),
])
def test_store_slug_hints_v15(name, cats, expected):
    assert classify_full(name, cats) == expected


# --- v1.6: bajos ------------------------------------------------------------------

@pytest.mark.parametrize("name,cats,expected", [
    ("Bajo eléctrico Fender Precision", [], ("bajos", None)),
    ("Fender Jazz Bass", [], ("bajos", None)),
    ("FENDER 0146472578 75TH ANNI PLYR II P BASS MN AZG", ["guitarras-1018"], ("bajos", None)),
    ("Ibanez SR300E", ["bajos-electricos-963"], ("bajos", None)),
    ("Amplificador de bajo Ampeg BA-110", [], ("amplificadores", None)),
    ("Ampeg Rocket Bass RB-108", ["amplificador-de-bajo"], ("amplificadores", None)),
    ("EHX Bass Big Muff Fuzz", [], ("pedales", None)),
    ("Cuerdas para bajo D'Addario EXL170", [], ("accesorios", "cuerdas")),
    ("Funda para bajo Gator", [], ("accesorios", "forros")),
    ("Correa Guitar/Bass Ernie Ball", [], ("accesorios", "correas")),
    ("Contrabajo Stagg", [], (None, None)),
    ("Sub bajo activo 18", [], (None, None)),
])
def test_bass(name, cats, expected):
    assert classify_full(name, cats) == expected
