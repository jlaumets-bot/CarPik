"""Loob näidisandmed (välja mõeldud!) aktorite väljundi kujul. Käivita: python tests/fixtures/generate.py"""
import json
import random
from pathlib import Path

R = random.Random(20261202)
HERE = Path(__file__).parent
# mark, mudel, kütus (auto24 kujul), käigukast, kW, CO2, tühimass, EE hind 2021/80 000 km
MODELS = [
    ("Toyota", "RAV4", "Hybrid", "Automatic", 160, 126, 1680, 30400),
    ("Skoda", "Octavia", "Diesel", "Automatic", 110, 119, 1450, 18900),
    ("Volkswagen", "Passat", "Diesel", "Automatic", 110, 124, 1550, 19900),
    ("Volvo", "XC60", "Diesel", "Automatic", 145, 172, 1880, 35900),
    ("BMW", "X5", "Diesel", "Automatic", 210, 196, 2185, 49900),
    ("Audi", "Q5", "Diesel", "Automatic", 150, 162, 1880, 35500),
]


def ee_price(base, year, km):
    return base * (1 + (year - 2021) * 0.085) * (1 - (km - 80000) / 1e6 * 0.9)


auto24, mobile, blocket = [], [], []
for make, model, fuel, gear, kw, co2, mass, base in MODELS:
    for i in range(14):
        year = R.randint(2019, 2023)
        km = R.randint(3, 22) * 5000
        auto24.append({"url": f"https://www.auto24.ee/soidukid/{R.randint(4000000, 4999999)}",
                       "listingTitle": f"{make} {model}", "make": make, "model": model, "year": year,
                       "firstRegistration": f"{R.randint(1, 12):02d}/{year}", "mileage": km,
                       "price": round(ee_price(base, year, km) * R.uniform(.95, 1.06), -2),
                       "vatRate": 24, "vatStatus": "includes VAT", "fuelType": fuel, "transmission": gear,
                       "power": f"{kw} kW"})
    for i in range(5):
        year = R.randint(2019, 2023)
        km = R.randint(4, 20) * 5000
        gross = round(ee_price(base, year, km) * R.uniform(.80, .95), -2)
        ded = R.random() < .5
        mobile.append({"listingKey": f"m{len(mobile)}", "canonicalUrl": f"https://suchen.mobile.de/fahrzeuge/details.html?id={R.randint(10**8, 10**9)}",
                       "make": make, "model": model, "subTitle": f"{model} {fuel} {kw} kW", "mileageKm": km,
                       "firstRegistrationDate": f"{year}-{R.randint(1, 12):02d}", "powerKw": kw,
                       "fuelType": fuel.upper(), "transmission": "AUTOMATIC", "price": gross,
                       "netPrice": round(gross / 1.19) if ded else None, "vatDeductible": ded, "vatRate": 19 if ded else None,
                       "co2Emission": co2, "weightKg": mass,
                       "location": {"city": R.choice(["Hamburg", "Berlin", "München", "Köln"]), "country": "DE"},
                       "sellerName": R.choice(["Autohaus Müller", "Schmidt Automobile"]), "sellerType": "DEALER",
                       "imageUrls": [], "changeType": "NEW", "firstSeenAt": "2026-12-01T03:00:00Z",
                       "priceChangeAmount": R.choice([0, 0, -500])})
        sek = round(ee_price(base, year, km) * R.uniform(.82, .97) / 0.087, -3)
        blocket.append({"adId": f"b{len(blocket)}", "adUrl": f"https://www.blocket.se/mobility/item/{R.randint(10**7, 10**8)}",
                        "make": make, "model": model, "modelSpecification": f"{model} AWD", "year": year,
                        "firstRegistration": f"{year}-0{R.randint(1, 9)}-15", "mileageKm": km,
                        "enginePowerHp": round(kw / 0.7355), "price": sek, "priceExVat": round(sek / 1.25) if R.random() < .3 else None,
                        "fuel": {"Hybrid": "Hybrid", "Diesel": "Diesel"}[fuel], "transmission": "Automatisk",
                        "sellerCity": R.choice(["Stockholm", "Göteborg", "Uppsala"]), "organisationName": "Bilhandel AB",
                        "imageUrls": []})

for name, data in [("auto24", auto24), ("mobile_de", mobile), ("blocket", blocket)]:
    (HERE / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
print(len(auto24), len(mobile), len(blocket))
