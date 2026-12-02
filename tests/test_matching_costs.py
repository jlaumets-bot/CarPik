from datetime import date

import yaml

from autoscraper import costs
from autoscraper.config import CONFIG_DIR
from autoscraper.matching import Comparables

S = yaml.safe_load((CONFIG_DIR / "settings.yaml").read_text())


def car(**kw):
    base = {"make": "skoda", "model_key": "octavia", "fuel": "diesel", "gearbox": "auto", "year": 2021,
            "mileage_km": 80000, "price_eur": 15000, "country": "DE", "first_reg": "2021-05-01",
            "co2_wltp": 119, "kerb_mass_kg": 1450, "vat_deductible": False, "net_price_eur": None}
    base.update(kw)
    return base


def test_comparables_filter_and_median():
    home = [car(price_eur=p) for p in (19000, 20000, 21000)] + [
        car(price_eur=99999, fuel="petrol"),           # vale kütus
        car(price_eur=99999, year=2017),               # liiga vana
        car(price_eur=99999, mileage_km=200000),       # liiga palju läbisõitu
        car(price_eur=99999, model_key="superb")]      # vale mudel
    est = Comparables(home, S["matching"]).estimate(car())
    assert est["comps"] == 3 and est["conf"] == "low"
    assert est["sale"] == round(20000 * S["matching"]["asking_to_sale"] / 10) * 10


def test_too_few_comparables():
    assert Comparables([car(), car()], S["matching"]).estimate(car()) is None


def test_margin_scheme_vat_only_on_margin():
    r = costs.compute(car(price_eur=15000), 20000, S, date(2026, 12, 2))
    assert r["buy"] == 15000
    assert r["vat_cost"] == round(5000 * 0.24 / 1.24)
    assert r["profit"] == 20000 - r["vat_cost"] - r["landed"]


def test_vat_deductible_buys_net_pays_full_vat():
    r = costs.compute(car(price_eur=17850, net_price_eur=15000, vat_deductible=True), 20000, S, date(2026, 12, 2))
    assert r["buy"] == 15000 and r["vat_deductible"]
    assert r["vat_cost"] == round(20000 - 20000 / 1.24)
