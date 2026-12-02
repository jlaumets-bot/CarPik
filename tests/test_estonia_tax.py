from datetime import date

from autoscraper.estonia_tax import Vehicle, annual_tax, compute, registration_fee

ON = date(2026, 12, 2)


def test_registration_touareg_new():
    # CO2 219 g/km, täismass 2850 kg, uus auto:
    # 117*5 + 33*10 + 50*30 + 19*50 = 3365; (2850-2000)*2 = 1700; 150 + 5065 = 5215
    v = Vehicle(first_registration=ON, fuel="diesel", co2_wltp=219, gross_mass_kg=2850)
    fee, est, _ = registration_fee(v, ON)
    assert fee == 5215 and not est


def test_registration_age_coefficient():
    v = Vehicle(first_registration=date(2024, 12, 1), fuel="diesel", co2_wltp=219, gross_mass_kg=2850)
    fee, _, _ = registration_fee(v, ON)          # 2 täisaastat -> 0,75
    assert fee == round(150 + 5065 * 0.75, 2)


def test_registration_mass_cap_and_ev():
    heavy = Vehicle(first_registration=ON, fuel="petrol", co2_wltp=100, gross_mass_kg=4000)
    assert registration_fee(heavy, ON)[0] == 150 + 100 * 5 + 2000          # massiosa lagi 2000
    ev = Vehicle(first_registration=ON, fuel="electric", gross_mass_kg=2600)
    assert registration_fee(ev, ON)[0] == 150 + 200 * 2


def test_annual_tax_and_age():
    v = Vehicle(first_registration=date(2023, 6, 1), fuel="petrol", co2_wltp=160, gross_mass_kg=2100)
    # 50 + 33*3 + 10*3.5 + 100*0.4 = 224
    assert annual_tax(v, ON)[0] == 224
    old = Vehicle(first_registration=date(2020, 6, 1), fuel="petrol", co2_wltp=160, gross_mass_kg=2100)
    assert annual_tax(old, ON)[0] == round(50 + 174 * 0.84, 2)               # 6 aastat -> 0,84


def test_annual_tax_ev_and_phev_threshold():
    ev = Vehicle(first_registration=ON, fuel="electric", gross_mass_kg=2600)
    assert annual_tax(ev, ON)[0] == 50 + 200 * 0.4
    phev = Vehicle(first_registration=ON, fuel="phev", co2_wltp=40, gross_mass_kg=2300)
    assert annual_tax(phev, ON)[0] == 50 + 100 * 0.4                          # PHEV lävi 2200 kg


def test_estimates_are_flagged():
    v = Vehicle(first_registration=date(2021, 1, 1), fuel="diesel", power_kw=110, kerb_mass_kg=1500)
    r = compute(v, ON)
    assert r.estimated and r.registration_fee > 150 and r.notes
