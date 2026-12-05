"""Ostunimekiri -> site/report.js ja site/report.json (Carpik armatuurlaua kujul)."""
from __future__ import annotations

import json
from datetime import date, datetime, timezone
from pathlib import Path

FUEL_LABEL = {"petrol": "Petrol", "diesel": "Diesel", "hybrid": "Hybrid", "phev": "Plug-in",
              "electric": "Electric", "lpg": "LPG", "cng": "CNG", "other": "Other"}


def _model_label(car: dict) -> str:
    model, variant = car["model"].strip(), (car.get("variant") or "").strip()
    if variant.lower().startswith(model.lower()):
        return variant[:60]
    return f"{model} {variant}".strip()[:60]


def to_card(car: dict, est: dict, cost: dict, days: float, today: date, equip: dict | None = None) -> dict:
    first_seen = date.fromisoformat(car["first_seen"][:10])
    return {
        "id": car["listing_id"],
        "make": car["make_label"],
        "model": _model_label(car),
        "fuel": FUEL_LABEL.get(car["fuel"], "Other"),
        "co2": round(car["co2_wltp"] or (car["co2_nedc"] or 0) * 1.21) or None,
        "mass": round(car.get("kerb_mass_kg") or 0) or None,
        "year": car["year"],
        "km": car.get("mileage_km") or 0,
        "src": {"c": car["country"], "site": car["site"], "km": cost["transport_km"], "via": cost["via"],
                "t": cost["transport"]},
        "city": car.get("city") or "",
        "seller": car.get("seller") or "",
        "buy": cost["buy"], "buyGross": cost["buy_gross"],
        "transport": cost["transport"], "reg": cost["reg"], "tax": cost["tax"], "annualTax": cost["annual_tax"],
        "prep": cost["prep"], "risk": cost["risk"], "landed": cost["landed"],
        "sale": cost["sale"], "vatCost": cost["vat_cost"], "profit": cost["profit"], "margin": cost["margin"],
        "comps": est["comps"], "conf": est["conf"], "compPrices": est["comp_prices"],
        "compUrls": [u for u in est["comp_urls"] if u], "p25": est["p25"], "p75": est["p75"],
        "days": round(days),
        "vat": cost["vat_deductible"],
        "listed": max((today - first_seen).days, 0),
        "drop": round(car.get("price_drop_eur") or 0),
        "service": car.get("service_history"),
        "accident": car.get("accident_free"),
        "url": car.get("url"),
        "img": car.get("image"),
        "estimated": cost["tax_estimated"],
        "notes": cost["tax_notes"],
        "priceRating": car.get("price_rating"),
        "equip": equip,
    }


def write(cards: list[dict], stats: dict, site_dir: Path):
    site_dir.mkdir(parents=True, exist_ok=True)
    payload = {"generated": datetime.now(timezone.utc).isoformat(timespec="minutes"), "stats": stats, "cars": cards}
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    (site_dir / "report.json").write_text(body, encoding="utf-8")
    (site_dir / "report.js").write_text("window.REPORT=" + body + ";\n", encoding="utf-8")
