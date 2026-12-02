"""Kogukulu ("landed cost"), käibemaks ja kasum ühe auto kohta."""
from __future__ import annotations

from datetime import date

from . import estonia_tax as tax


def transport_for(country: str, settings: dict) -> dict:
    t = settings["transport"]
    return t.get(country) or t["default"]


def vehicle_from(car: dict) -> tax.Vehicle:
    return tax.Vehicle(
        first_registration=date.fromisoformat(car["first_reg"]),
        fuel=car["fuel"],
        co2_wltp=car.get("co2_wltp"),
        co2_nedc=car.get("co2_nedc"),
        power_kw=car.get("power_kw"),
        kerb_mass_kg=car.get("kerb_mass_kg"),
        gross_mass_kg=car.get("gross_mass_kg"),
    )


def compute(car: dict, sale: float, settings: dict, today: date | None = None) -> dict:
    """sale = oodatav müügihind Eestis koos käibemaksuga (nagu auto24-s)."""
    today = today or date.today()
    d = settings["dealer"]
    vat = d["vat_rate_ee"]
    tr = transport_for(car["country"], settings)
    t = tax.compute(vehicle_from(car), today)

    deductible = bool(d["vat_registered"] and car.get("vat_deductible") and car.get("net_price_eur"))
    buy = car["net_price_eur"] if deductible else car["price_eur"]
    holding_tax = round(t.annual_tax * d["holding_days"] / 365)
    risk = round(buy * d["risk_buffer_pct"])
    landed = round(buy + tr["eur"] + t.registration_fee + holding_tax + d["prep_cost_eur"] + risk)

    if not d["vat_registered"]:
        vat_cost = 0.0                                   # müüja ei arvesta käibemaksu
    elif deductible:
        vat_cost = sale - sale / (1 + vat)               # tavaline käibemaks kogu müügihinnalt
    else:
        vat_cost = max(sale - buy, 0) * vat / (1 + vat)  # kasuminormi erikord: käibemaks ainult juurdehindluselt
    vat_cost = round(vat_cost)
    profit = round(sale - vat_cost - landed)
    return {
        "buy": round(buy),
        "buy_gross": round(car["price_eur"]),
        "transport": tr["eur"],
        "transport_km": tr["km"],
        "via": tr["via"],
        "reg": round(t.registration_fee),
        "annual_tax": round(t.annual_tax),
        "tax": holding_tax,
        "prep": d["prep_cost_eur"],
        "risk": risk,
        "landed": landed,
        "sale": round(sale),
        "vat_cost": vat_cost,
        "vat_deductible": deductible,
        "profit": profit,
        "margin": round(profit / landed, 4) if landed else 0.0,
        "tax_estimated": t.estimated,
        "tax_notes": t.notes,
    }
