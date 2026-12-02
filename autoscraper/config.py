"""Seadete laadimine ja aktori sisendi kohahoidjate täitmine."""
from __future__ import annotations

import copy
from datetime import date
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"


def load_settings(path: Path | None = None) -> dict:
    return yaml.safe_load((path or CONFIG_DIR / "settings.yaml").read_text(encoding="utf-8"))


def load_sources(path: Path | None = None) -> dict:
    return yaml.safe_load((path or CONFIG_DIR / "sources.yaml").read_text(encoding="utf-8"))["sources"]


def placeholders(settings: dict, fx_to_eur: dict[str, float], today: date | None = None) -> dict:
    """Väärtused, millega asendatakse sources.yaml-is {price_min} jms."""
    f = settings["filters"]
    today = today or date.today()
    sek = 1 / fx_to_eur.get("SEK", settings["fx_fallback"]["SEK"])
    dkk = 1 / fx_to_eur.get("DKK", settings["fx_fallback"]["DKK"])
    return {
        "price_min": int(f["price_min_eur"]),
        "price_max": int(f["price_max_eur"]),
        "year_min": today.year - int(f["max_age_years"]),
        "mileage_max": int(f["mileage_max_km"]),
        "mileage_max_mil": int(f["mileage_max_km"] / 10),
        "price_min_sek": int(round(f["price_min_eur"] * sek, -3)),
        "price_max_sek": int(round(f["price_max_eur"] * sek, -3)),
        "price_min_dkk": int(round(f["price_min_eur"] * dkk, -3)),
        "price_max_dkk": int(round(f["price_max_eur"] * dkk, -3)),
    }


def fill(template, values: dict):
    """Asendab rekursiivselt "{nimi}" väärtused. Kui string on ainult üks kohahoidja, säilib tüüp (int)."""
    if isinstance(template, dict):
        return {k: fill(v, values) for k, v in template.items()}
    if isinstance(template, list):
        return [fill(v, values) for v in template]
    if isinstance(template, str):
        s = template.strip()
        if s.startswith("{") and s.endswith("}") and s[1:-1] in values:
            return copy.copy(values[s[1:-1]])
        try:
            return template.format(**values)
        except (KeyError, IndexError, ValueError):
            return template
    return template
