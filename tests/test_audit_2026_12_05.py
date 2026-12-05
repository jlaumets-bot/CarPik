"""Auditi 05.12.2026 leitud vead: CO2 väli, kahjustatud autod, topeltkuulutused, võimsus, kahtlaselt odavad."""
from datetime import date

import yaml

from autoscraper.__main__ import dedup, is_damaged
from autoscraper.config import CONFIG_DIR
from autoscraper.matching import Comparables
from autoscraper.normalize import kw, normalize

S = yaml.safe_load((CONFIG_DIR / "settings.yaml").read_text())

# Päris mobile.de kirje kuju (blackfalcondata~mobile-de-scraper, 03.12.2026), lühendatud.
MOBILE = {"listingKey": "55384470904224", "canonicalUrl": "https://suchen.mobile.de/x/55384470904224.html",
          "make": "Toyota", "model": "RAV 4", "subTitle": "RAV4 Team D", "price": 14199, "netPrice": None,
          "vatDeductible": False, "mileageKm": 103628, "firstRegistrationDate": "2018-07-01",
          "fuelType": "HYBRID", "transmission": "AUTOMATIC", "powerKw": 160, "co2EmissionsGPerKm": 118,
          "weight": "1,795 kg", "isCurrentlyDamaged": True, "accidentFree": False, "isRoadworthy": True,
          "country": "DE"}


def norm(**kw_):
    return normalize("mobile_de", "mobile.de", "DE", {**MOBILE, **kw_}, "EUR", {"EUR": 1.0}, date(2026, 12, 5))


def test_mobile_co2_is_read():
    n = norm(firstRegistrationDate="2019-03-01")
    assert n["co2_wltp"] == 118 and n["co2_nedc"] is None
    assert n["kerb_mass_kg"] == 1795


def test_mobile_co2_before_wltp_is_nedc():
    n = norm()  # 07/2018: enne 01.09.2018 -> NEDC
    assert n["co2_nedc"] == 118 and n["co2_wltp"] is None


def test_damaged_car_is_flagged():
    n = norm()
    assert n["damaged"] is True and is_damaged(n)
    ok = norm(isCurrentlyDamaged=None, accidentFree=True)
    assert not is_damaged(ok)
    assert is_damaged(norm(isCurrentlyDamaged=None, accidentFree=None, isRoadworthy=False))


def test_power_text_parsing():
    assert kw("195 kW", None) == 195
    assert kw("2.0 140kW", None) == 140
    assert kw(None, 190) == round(190 * 0.7355, 1)


def car(**k):
    base = {"listing_id": "x", "make": "bmw", "model_key": "x5", "fuel": "diesel", "gearbox": "auto",
            "year": 2018, "mileage_km": 120000, "price_eur": 30000, "power_kw": 195}
    base.update(k)
    return base


def test_duplicate_listings_removed():
    a = car(listing_id="mobile_de:461724619")
    b = car(listing_id="mobile_de:58316905681184")
    c = car(listing_id="mobile_de:1", price_eur=31000)
    assert len(dedup([a, b, c])) == 2


def test_power_window_excludes_other_engines():
    home = [car(price_eur=p) for p in (40000, 41000, 42000)] + [car(price_eur=60000, power_kw=294)] * 3
    est = Comparables(home, S["matching"]).estimate(car(power_kw=190))
    assert est["comps"] == 3 and est["median_asking"] == 41000


def test_duplicate_comps_counted_once():
    home = [car(price_eur=40000)] * 3 + [car(price_eur=41000, mileage_km=110000)]
    assert Comparables(home, S["matching"]).estimate(car()) is None   # 2 erinevat autot < min_comps


def test_budget_override_until_apify_cycle_changes():
    from autoscraper.__main__ import effective_budget
    b = {"monthly_usd": 15, "override": {"monthly_usd": 40, "cycle_started_before": "2026-12-05", "until": "2027-01-04"}}
    assert effective_budget(b, date(2026, 12, 6), "2026-11-20") == 40     # vana periood: erand
    assert effective_budget(b, date(2026, 12, 21), "2026-12-20") == 15    # uus periood: tagasi 15
    assert effective_budget(b, date(2026, 12, 6), None) == 40
    assert effective_budget(b, date(2027, 1, 5), None) == 15
    assert effective_budget({"monthly_usd": 15}, date(2026, 12, 6), None) == 15
