"""Varustuse märge: kas auto varustus on parem, sarnane või kehvem kui sama mudeli teistel kuulutustel.

See on ainult märge. Kasumi arvutust ega võrdlusautode valikut see ei muuda.

Miks võrdlus EL-i kuulutustega, mitte auto24-ga: auto24 aktorid (studio-amba, devilscrapes) varustust ei anna,
ka mitte fetchDetails-iga (kontrollitud 05.12.2026). mobile.de annab `features` nimekirja (~70 rida).
auto24 annab ainult veoskeemi ("Four-wheel drive"), seda võrdleme Eesti autodega eraldi.
"""
from __future__ import annotations

import re
from collections import defaultdict
from statistics import median

# (silt eesti keeles, mobile.de features rea võtmesõnad väiketähtedega)
KEY_FEATURES = [
    ("navi", ("navigation system",)),
    ("panoraamkatus", ("panoramic roof",)),
    ("esiklaasinäidik", ("head-up display",)),
    ("adaptiivne püsikiirusehoidja", ("adaptive cruise control",)),
    ("istmesoojendus", ("heated seats",)),
    ("roolisoojendus", ("heated steering wheel",)),
    ("ventileeritavad istmed", ("seat ventilation",)),
    ("elektriline tagaluuk", ("electric tailgate",)),
    ("LED-tuled", ("led headlights",)),
    ("helisüsteem", ("sound system",)),
    ("võtmeta sisenemine", ("keyless",)),
    ("haakeseade", ("trailer coupling", "tow bar", "towbar", "trailer hitch")),
    ("elektrilised istmed", ("electric seat adjustment",)),
    ("spordipakett", ("sports package",)),
    ("nahksisu", ()),        # interiorMaterial
    ("kaamera", ()),         # parkAssists
]
AWD_WORDS = re.compile(r"\b(xdrive|xd|4x4|4motion|awd|quattro|allrad|4wd|all-wheel|four-wheel)\b", re.I)
MIN_PEERS = 5
STEP = 2          # mitu olulist varustust erinevust = "parem" / "kehvem"


def key_features(car: dict) -> list[str] | None:
    """Olemasolevad olulised varustused. None, kui kuulutus varustust ei anna."""
    feats = [str(f).lower() for f in car.get("features") or []]
    if not feats:
        return None
    have = []
    for label, words in KEY_FEATURES:
        if label == "nahksisu":
            ok = "leather" in str(car.get("interior") or "").lower()
        elif label == "kaamera":
            ok = "camera" in str(car.get("park_assists") or "").lower() or any("camera" in f for f in feats)
        else:
            ok = any(w in f for f in feats for w in words)
        if ok:
            have.append(label)
    return have


def is_awd(car: dict) -> bool | None:
    """True = nelikvedu, False = teada, et pole, None = ei tea."""
    feats = " ".join(str(f) for f in car.get("features") or []).lower()
    if "four-wheel drive" in feats:
        return True
    drive = str(car.get("drive") or "").lower()
    if drive:
        return "four" in drive or "all" in drive or "4" in drive
    text = f"{car.get('model', '')} {car.get('variant', '')} {car.get('title', '')}"
    if AWD_WORDS.search(text):
        return True
    return False if feats else None


class Equipment:
    def __init__(self, listings: list[dict]):
        self.idx: dict[tuple, list[tuple[int, int]]] = defaultdict(list)
        for x in listings:
            k = key_features(x)
            if k is not None:
                self.idx[(x["make"], x["model_key"], x["fuel"])].append((x["year"], len(k)))

    def note(self, car: dict, comps: list[dict]) -> dict:
        have = key_features(car)
        out: dict = {"level": None, "peers": 0, "have": (have or [])[:8], "awd": is_awd(car), "awdNote": None}
        if have is not None:
            peers = [n for y, n in self.idx.get((car["make"], car["model_key"], car["fuel"]), [])
                     if abs(y - car["year"]) <= 1]
            # auto ise on ka nimekirjas: võtame ühe enda tulemuse välja
            if len(have) in peers:
                peers.remove(len(have))
            if len(peers) >= MIN_PEERS:
                diff = len(have) - median(peers)
                out["level"] = "better" if diff >= STEP else "worse" if diff <= -STEP else "similar"
                out["peers"] = len(peers)
        drives = [d for d in (is_awd(h) for h in comps) if d is not None]
        if out["awd"] is not None and len(drives) >= 3:
            share = sum(drives) / len(drives)
            if out["awd"] and share <= 0.3:
                out["awdNote"] = "nelikvedu, Eesti võrdlusautod enamasti ilma"
            elif not out["awd"] and share >= 0.7:
                out["awdNote"] = "nelikveota, Eesti võrdlusautod enamasti nelikveoga"
        return out


LEVEL_ET = {"better": "parem", "similar": "sarnane", "worse": "kehvem"}


def label_et(e: dict | None) -> str | None:
    if not e or not e.get("level"):
        return None
    if e["level"] == "similar":
        return f"Varustus sarnane sama mudeli EL-i kuulutustega ({e['peers']} autot)"
    return f"Varustus {LEVEL_ET[e['level']]} kui sama mudeli EL-i kuulutustel ({e['peers']} autot)"
