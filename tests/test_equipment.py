from autoscraper.equipment import Equipment, is_awd, key_features, label_et
from autoscraper.mailer import equip_text

FULL = ["Navigation system", "Panoramic roof", "Head-up display", "Adaptive Cruise Control", "Heated seats",
        "Electric tailgate", "LED headlights", "Sound system", "Four-wheel drive"]
BASIC = ["Navigation system", "Heated seats"]


def car(feats, year=2018, **k):
    return {"make": "bmw", "model_key": "x5", "fuel": "diesel", "year": year, "features": feats, **k}


def test_key_features_and_missing_data():
    assert "navi" in key_features(car(BASIC))
    assert "nahksisu" in key_features(car(BASIC, interior="Full leather"))
    assert key_features(car(None)) is None


def test_level_better_similar_worse():
    peers = [car(BASIC + ["LED headlights", "Sound system"]) for _ in range(6)]   # 4 olulist
    eq = Equipment(peers)
    assert eq.note(car(FULL), [])["level"] == "better"
    assert eq.note(car(BASIC + ["LED headlights", "Sound system"]), [])["level"] == "similar"
    assert eq.note(car([]  + ["Heated seats"]), [])["level"] == "worse"


def test_no_label_without_enough_peers_or_data():
    eq = Equipment([car(BASIC)] * 2)
    assert eq.note(car(FULL), [])["level"] is None
    assert Equipment([car(BASIC)] * 6).note(car(None), [])["level"] is None
    assert label_et(None) is None


def test_awd_note_vs_estonian_comps():
    comps = [{"drive": "Four-wheel drive"}] * 4
    n = Equipment([]).note(car(["Navigation system"], model="520", variant="d Touring"), comps)
    assert n["awd"] is False and "nelikveoga" in n["awdNote"]
    assert is_awd({"model": "520", "variant": "d xDrive Sport Line"}) is True
    assert is_awd({"drive": "Rear-wheel drive"}) is False


def test_email_text():
    c = {"equip": {"level": "better", "peers": 7, "have": ["navi", "panoraamkatus"], "awd": True, "awdNote": None}}
    assert equip_text(c) == "Varustus parem kui sama mudeli EL-i kuulutustel (7 autot). Olemas: navi, panoraamkatus"
    assert equip_text({"equip": None}) is None


def test_similar_wording():
    assert label_et({"level": "similar", "peers": 5}) == "Varustus sarnane sama mudeli EL-i kuulutustega (5 autot)"
