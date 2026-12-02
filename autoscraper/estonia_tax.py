"""Eesti registreerimistasu ja mootorsõiduki aastamaks M1-kategooria sõiduautole.

Allikad (kontrollitud 02.12.2026):
- Registreerimistasu: liiklusseadus § 190^22 (määrad) ja § 190^24 (vanusekordaja).
  https://maksud.eu/mootorsoiduki-registreerimistasu ja TalTechi lõputöö (LS § 190^22 tabelid).
- Aastamaks: mootorsõidukimaksu seadus § 12 (M1 määrad) ja § 14 (vanusekordaja).
  https://www.riigiteataja.ee/akt/114112025028
- Ametlik kontroll: Transpordiameti kalkulaator / API
  https://apimsm.transpordiamet.ee/v2/msm/regTasu/by-technical-parameters

Kehtib kuni 31.12.2027. Registreerimistasu määrad tõusevad 2028. ja 2031. aastal (Transpordiamet).

Piirangud:
- Seadus kasutab täismassi. Kuulutustes on enamasti tühimass, siis hindame täismassi
  (tühimass + GROSS_FROM_KERB_KG) ja märgime tulemuse hinnanguks.
- M1 üle 7 istekoha ja "elamu" maksustatakse N1 määradega. Seda ei käsitleta.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

VALID_UNTIL = date(2027, 12, 31)
GROSS_FROM_KERB_KG = 500  # OLETUS: täismass on tavaliselt ~450-550 kg suurem kui tühimass
NEDC_TO_WLTP = 1.21

# Registreerimistasu (LS § 190^22 lg 1)
REG_BASE = 150.0
REG_CO2_TIERS = [(1, 117, 5.0), (118, 150, 10.0), (151, 200, 30.0), (201, 10_000, 50.0)]
REG_MASS_RATE, REG_MASS_CAP = 2.0, 2000.0
REG_EV_MASS_FROM, REG_EV_MASS_CAP = 2400, 2200.0
# LS § 190^24 lg 1: täisaastad -> kordaja
REG_AGE_COEF = {1: 0.87, 2: 0.75, 3: 0.65, 4: 0.56, 5: 0.48, 6: 0.42, 7: 0.36, 8: 0.31, 9: 0.26,
                10: 0.22, 11: 0.19, 12: 0.16, 13: 0.14, 14: 0.12, 15: 0.10, 16: 0.09, 17: 0.08,
                18: 0.07, 19: 0.06, 20: 0.05}

# Aastamaks (MSMS § 12)
TAX_BASE = 50.0
TAX_CO2_TIERS = [(118, 150, 3.0), (151, 200, 3.5), (201, 10_000, 4.0)]
TAX_MASS_RATE, TAX_MASS_CAP = 0.40, 400.0
TAX_EV_MASS_FROM, TAX_EV_MASS_CAP = 2400, 440.0
# MSMS § 14 lg 1: vähemalt N aastat -> kordaja
TAX_AGE_COEF = [(20, 0.0), (15, 0.1), (14, 0.18), (13, 0.26), (12, 0.35), (11, 0.43), (10, 0.51),
                (9, 0.59), (8, 0.67), (7, 0.75), (6, 0.84), (5, 0.92)]


@dataclass
class Vehicle:
    first_registration: date
    fuel: str                      # petrol, diesel, hybrid, phev, electric, lpg, cng, other
    co2_wltp: float | None = None
    co2_nedc: float | None = None
    power_kw: float | None = None
    kerb_mass_kg: float | None = None
    gross_mass_kg: float | None = None


@dataclass
class TaxResult:
    registration_fee: float
    annual_tax: float
    estimated: bool                # True, kui mõni sisend oli hinnatud
    notes: list[str]


def full_years(start: date, end: date) -> int:
    years = end.year - start.year
    if (end.month, end.day) < (start.month, start.day):
        years -= 1
    return max(0, years)


def _tiered(value: float, tiers) -> float:
    total = 0.0
    for lo, hi, rate in tiers:
        if value >= lo:
            grams = min(value, hi) - lo + 1
            total += grams * rate
    return total


def _reference_co2(v: Vehicle, age_years: int) -> float:
    """MSMS § 12 lg 3-5: CO2 WLTP referentsväärtus, kui CO2 andmed puuduvad."""
    kw = v.power_kw or 0.0
    kerb = v.kerb_mass_kg or ((v.gross_mass_kg or 0) - GROSS_FROM_KERB_KG)
    ref = kw * 0.29 + max(kerb, 0) * 0.07 + age_years * 4.92
    if v.fuel == "diesel":
        ref -= 35
    elif v.fuel == "hybrid":  # välise laadimiseta hübriid (NOVC-HEV); eeldame bensiini
        ref -= 39
    return float(min(round(ref), 350))


def _co2(v: Vehicle, age_years: int, notes: list[str]) -> tuple[float, bool]:
    if v.co2_wltp:
        return float(v.co2_wltp), False
    if v.co2_nedc:
        notes.append("CO2 NEDC järgi, korrutatud 1,21")
        return float(v.co2_nedc) * NEDC_TO_WLTP, False
    notes.append("CO2 puudub, kasutatud seaduse referentsvalemit (võimsus, mass, vanus)")
    return _reference_co2(v, age_years), True


def _gross(v: Vehicle, notes: list[str]) -> tuple[float, bool]:
    if v.gross_mass_kg:
        return float(v.gross_mass_kg), False
    if v.kerb_mass_kg:
        notes.append(f"täismass hinnatud: tühimass + {GROSS_FROM_KERB_KG} kg")
        return float(v.kerb_mass_kg) + GROSS_FROM_KERB_KG, True
    notes.append("mass puudub, massiosa = 0")
    return 0.0, True


def registration_fee(v: Vehicle, on: date) -> tuple[float, bool, list[str]]:
    notes: list[str] = []
    age = full_years(v.first_registration, on)
    gross, est_m = _gross(v, notes)
    if v.fuel == "electric":
        var = min(max(gross - REG_EV_MASS_FROM, 0) * REG_MASS_RATE, REG_EV_MASS_CAP)
        est_c = False
    else:
        co2, est_c = _co2(v, age, notes)
        mass_from = 2200 if v.fuel == "phev" else 2000
        var = _tiered(round(co2), REG_CO2_TIERS) + min(max(gross - mass_from, 0) * REG_MASS_RATE, REG_MASS_CAP)
    coef = 1.0 if age < 1 else REG_AGE_COEF.get(min(age, 20), 0.05)
    return round(REG_BASE + var * coef, 2), (est_m or est_c), notes


def annual_tax(v: Vehicle, on: date) -> tuple[float, bool, list[str]]:
    notes: list[str] = []
    age = full_years(v.first_registration, on)
    gross, est_m = _gross(v, notes)
    if v.fuel == "electric":
        var = min(max(gross - TAX_EV_MASS_FROM, 0) * TAX_MASS_RATE, TAX_EV_MASS_CAP)
        est_c = False
    else:
        mass_from = 2200 if v.fuel == "phev" else 2000
        mass = min(max(gross - mass_from, 0) * TAX_MASS_RATE, TAX_MASS_CAP)
        if v.fuel == "phev" and not (v.co2_wltp or v.co2_nedc):
            var, est_c = mass, False   # § 12 lg 7: OVC-HEV ilma CO2 andmeteta = baas + mass
        else:
            co2, est_c = _co2(v, age, notes)
            var = _tiered(round(co2), TAX_CO2_TIERS) + mass
    coef = 1.0
    for years, c in TAX_AGE_COEF:
        if age >= years:
            coef = c
            break
    return round(TAX_BASE + var * coef, 2), (est_m or est_c), notes


def compute(v: Vehicle, on: date | None = None) -> TaxResult:
    on = on or date.today()
    notes: list[str] = []
    if on > VALID_UNTIL:
        notes.append("HOIATUS: määrad kehtivad kuni 2027. aasta lõpuni, uuenda estonia_tax.py")
    reg, e1, n1 = registration_fee(v, on)
    tax, e2, n2 = annual_tax(v, on)
    for n in n1 + n2:
        if n not in notes:
            notes.append(n)
    return TaxResult(reg, tax, e1 or e2, notes)
