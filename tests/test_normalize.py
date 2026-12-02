"""Normalización de nombres con casos reales de Import Music y Ditronics (D5, D6)."""
import pytest

from app.normalize import normalize


@pytest.mark.parametrize("name,brand,model,key", [
    # Ditronics
    ("Boss Distortion DS-1", "Boss", "DS-1", "boss:ds1"),
    ("BOSS DS-1X", "Boss", "DS-1X", "boss:ds1x"),
    ("Boss Metal Zone MT-2", "Boss", "MT-2", "boss:mt2"),
    ("BOSS Digital Delay DD-3T", "Boss", "DD-3T", "boss:dd3t"),
    ("Nux NML-3DLS | Pedal de Efectos Dual Loop", "Nux", "NML-3DLS", "nux:nml3dls"),
    ("Nux MG-300 MKII", "Nux", "MG-300 MKII", "nux:mg300mkii"),
    ("Nux MG-300", "Nux", "MG-300", "nux:mg300"),
    ("Zoom G6/120GL | Pedal Multiefecto para Guitarra", "Zoom", "G6/120GL", "zoom:g6120gl"),
    ("ZOOM  X1on – Pedal de Efectos Para Guitarra", "Zoom", "X1on", "zoom:x1on"),
    ("Dunlop MXR M77 | Pedal de Overdrive", "Dunlop", "M77", "dunlop:m77"),
    ("Mooer GE150 Pro Li | Pedal de Guitarra", "Mooer", "GE150 Pro Li", "mooer:ge150proli"),
    # Import Music
    ("PEDAL HOTONE TPSOD2", "Hotone", "TPSOD2", "hotone:tpsod2"),
    ("MXR M77 PEDAL", "Dunlop", "M77", "dunlop:m77"),
    ("ORANGE FS-1 MINI PEDAL", "Orange", "FS-1 MINI", "orange:fs1mini"),
    ("VOX FLAT 4 BOOST TG-1 PEDAL", "Vox", "4 BOOST TG-1", "vox:4boosttg1"),
])
def test_known_names(name, brand, model, key):
    n = normalize(name)
    assert (n.brand, n.model, n.match_key) == (brand, model, key)


@pytest.mark.parametrize("name", [
    "PEDAL DE EFECTOS LINE 6 HX STOMP XL",       # marca sin modelo con dígitos
    "LINE 6 POD HD BEAN",
    "Procesador de Guitarra Profesional Line 6 Helix Stadium XL Floor",
    "PS901 On Stage | Banco de Energía para Pedalera",  # marca desconocida
    "Cable genérico de 3 metros",
    "Boss",                                        # sin modelo
    "",
])
def test_no_key_when_brand_or_model_missing(name):
    assert normalize(name).match_key is None


def test_same_model_different_stores_share_key():
    assert normalize("Boss Distortion DS-1").match_key == normalize("PEDAL BOSS DS-1").match_key
    assert normalize("Dunlop MXR M77").match_key == normalize("MXR M77 PEDAL").match_key


def test_variants_do_not_collide():
    assert normalize("Nux MG-300").match_key != normalize("Nux MG-300 MKII").match_key
    assert normalize("Boss DS-1").match_key != normalize("BOSS DS-1X").match_key
    assert normalize("Nux MG-50LI DB").match_key != normalize("Nux MG-50LI WH").match_key


def test_brand_is_whole_word():
    assert normalize("Tcxyz AB-123").brand is None
    assert normalize("Bossanova AB-123").brand is None


def test_html_entities_are_decoded():
    assert normalize("Boss&nbsp;DS-1").match_key == "boss:ds1"
    assert normalize("Boss&#8211;DS-1").match_key is None  # sin espacios no hay marca aislada


def test_descriptive_words_after_model_are_a_known_false_negative():
    # Conservador: un texto extra tras el modelo impide la unión en lugar de arriesgar una mala.
    assert normalize("Boss DS-1 Distortion").match_key != normalize("Boss DS-1").match_key


def test_is_deterministic():
    assert normalize("Boss DS-1") == normalize("Boss DS-1")


# v1.2 D5: marcas nuevas; colores y tipos no entran al modelo.
@pytest.mark.parametrize("a,b", [
    ("Marshall MG15CFR Reverb Amplificador", "Amplificador Marshall MG15CFR"),
    ("Taylor 114ce Natural", "Guitarra electroacústica Taylor 114ce"),
    ("ESP LTD EC-256 Black", "ESP LTD EC256"),
])
def test_new_brands_match_across_wordings(a, b):
    assert normalize(a).match_key == normalize(b).match_key is not None
