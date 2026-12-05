"""Iga allika kirje -> ühine kuulutuse kuju.

Aktorite väljanimed ei ole kõigil kinnitatud (vt sources.yaml "verified").
Seepärast otsib `pick` mitut võimalikku nime ja ka pesastatud välju ("price.amount").
Kui mõni allikas annab teised nimed, lisa need siia vastava allika nimekirja.
"""
from __future__ import annotations

import re
from datetime import date

# ---------- abifunktsioonid ----------

def _lookup(rec, path: str):
    cur = rec
    for part in path.split("."):
        if isinstance(cur, dict):
            if part in cur:
                cur = cur[part]
                continue
            low = {str(k).lower(): v for k, v in cur.items()}
            if part.lower() in low:
                cur = low[part.lower()]
                continue
        return None
    return cur


def pick(rec: dict, *paths):
    for p in paths:
        v = _lookup(rec, p)
        if v not in (None, "", [], {}):
            return v
    return None


def num(v) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, dict):
        return num(pick(v, "amount", "value", "raw", "gross"))
    s = re.sub(r"[^\d,.\-]", "", str(v).replace(" ", ""))
    if not s:
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", "." if len(s.split(",")[-1]) <= 2 else "")
    elif s.count(".") >= 1 and len(s.split(".")[-1]) == 3:
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def parse_date(v) -> date | None:
    """'2019-03-01', '2019-03', '03/2019', '3.2019', 2019 -> date."""
    if v is None:
        return None
    if isinstance(v, (int, float)) and 1950 < v < 2100:
        return date(int(v), 7, 1)  # ainult aasta: eeldame aasta keskpaika
    s = str(v).strip()
    m = re.match(r"^(\d{4})-(\d{1,2})(?:-(\d{1,2}))?", s)
    if m:
        return date(int(m[1]), int(m[2]), int(m[3] or 1))
    m = re.match(r"^(\d{1,2})[./-](\d{4})$", s)
    if m:
        return date(int(m[2]), int(m[1]), 1)
    m = re.match(r"^(\d{1,2})[./](\d{1,2})[./](\d{4})", s)
    if m:
        return date(int(m[3]), int(m[2]), int(m[1]))
    m = re.search(r"(19[5-9]\d|20\d\d)", s)
    if m:
        return date(int(m[1]), 7, 1)
    return None


FUEL = [
    ("phev", ["plug-in", "plugin", "phev", "laetav", "ladd", "laddhybrid", "ladattava", "ovc"]),
    ("hybrid", ["hybrid", "hübriid", "hybridi", "hev"]),
    ("electric", ["electric", "elektri", "elbil", "sähkö", "el", "ev", "bev", "elektro"]),
    ("diesel", ["diesel", "diisel"]),
    ("lpg", ["lpg", "autogas", "gaas"]),
    ("cng", ["cng", "erdgas", "biogas", "naturgas"]),
    ("petrol", ["petrol", "bensiin", "bensin", "benzin", "bensiini", "benzine", "essence", "gasoline"]),
]


def fuel(v) -> str:
    s = str(v or "").lower()
    for key, words in FUEL:
        for w in words:
            if (len(w) <= 3 and re.search(rf"\b{w}\b", s)) or (len(w) > 3 and w in s):
                return key
    return "other"


def gearbox(v) -> str:
    s = str(v or "").lower()
    return "auto" if any(w in s for w in ("auto", "automat", "dsg", "cvt", "tiptronic", "steptronic")) else (
        "manual" if s else "unknown")


MAKE_ALIASES = {"vw": "volkswagen", "mercedes": "mercedes-benz", "mb": "mercedes-benz",
                "mercedes benz": "mercedes-benz", "škoda": "skoda", "citroën": "citroen",
                "landrover": "land rover", "land-rover": "land rover"}


def make_key(v) -> str:
    s = re.sub(r"\s+", " ", str(v or "").strip().lower())
    return MAKE_ALIASES.get(s, s)


def model_key(make: str, model) -> str:
    """Mudeli võrdlusvõti: esimene sõna, BMW ja Mercedese seeriad ühtlustatud.

    Näited: 'Golf Variant' -> 'golf', '320d' -> '3', '3er' -> '3', 'C 220 d' -> 'c', 'C-Klasse' -> 'c'.
    Piirang: mõni mudel jääb valesti kokku (nt 'Grand C-Max' vs 'C-Max'). Vaata raportit ja täienda.
    """
    s = str(model or "").strip().lower()
    if not s:
        return ""
    s = re.sub(r"^rav[\s-]+4", "rav4", s)            # mobile.de: "RAV 4", auto24: "RAV4"
    s = s.replace("-klasse", "").replace(" klasse", "").replace("-class", "").replace(" class", "")
    tok = re.split(r"[\s/,]+", s)[0]
    if make == "bmw":
        m = re.match(r"^(\d)(?:\d\d|er|-?serie[s]?)", tok) or re.match(r"^(x\d|i\d|z\d|m\d)", tok)
        if m:
            return m[1]
    if make == "mercedes-benz":
        m = re.match(r"^([a-z]{1,3})[\s-]?\d{2,3}", s) or re.match(r"^([a-z]{1,3})\b", s)
        if m:
            return m[1]
    return re.sub(r"[^a-z0-9]", "", tok)


def _kw_text(v) -> float | None:
    """'195 kW' -> 195; '2.0 140kW' -> 140 (mootori maht ei tohi segi minna võimsusega)."""
    if isinstance(v, str):
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*kw\b", v.lower())
        if m:
            return float(m[1].replace(",", "."))
        if re.search(r"\d\s+\d", v.strip()):
            return None                                   # mitu arvu ilma ühikuta: ei tea, mis on võimsus
    return num(v)


def kw(power_kw, power_hp) -> float | None:
    k = _kw_text(power_kw)
    if k:
        return k
    h = num(power_hp)
    return round(h * 0.7355, 1) if h else None


# ---------- allikate kaardistused ----------
# Iga kirje: väli -> võimalikud teed allika kirjes (esimene leitud võidab).

COMMON = {
    "id": ["listingKey", "id", "adId", "listingId", "guid", "url"],
    "url": ["canonicalUrl", "url", "adUrl", "detailUrl", "link"],
    "make": ["make", "brand", "manufacturer", "vehicle.make"],
    "model": ["model", "vehicle.model", "modelName"],
    "variant": ["subTitle", "modelSpecification", "variant", "version", "title", "listingTitle"],
    "title": ["title", "listingTitle", "headline", "subject", "name"],
    "first_reg": ["firstRegistrationDate", "firstRegistration", "registrationDate", "firstRegistrationYear",
                  "year", "yearOfManufacture", "modelYear"],
    "mileage": ["mileageKm", "mileage", "km", "odometer", "kilometers", "vehicle.mileage"],
    "fuel": ["fuelType", "fuel", "fuelCategory", "engine.fuel"],
    "gearbox": ["transmission", "gearbox", "gear", "transmissionType"],
    "power_kw": ["powerKw", "power_kw", "enginePowerKw", "power", "engine.powerKw"],
    "power_hp": ["powerHp", "enginePowerHp", "hp", "horsePower", "ps"],
    "body": ["bodyType", "body", "category"],
    "price": ["price", "priceGross", "price.amount", "priceAmount", "consumerPrice", "grossPrice"],
    "net_price": ["netPrice", "priceExVat", "priceNet", "price.net"],
    "vat_deductible": ["vatDeductible", "vatReclaimable", "isVatDeductible"],
    "vat_rate": ["vatRate"],
    "co2_wltp": ["co2WltpGkm", "co2Wltp", "wltpCo2", "co2EmissionWltp", "emissions.co2Wltp",
                 "technicalData.co2Wltp", "co2Emission", "co2", "co2Emissions", "emissions.co2"],
    "co2_nedc": ["co2Nedc", "nedcCo2", "co2EmissionNedc"],
    # mobile.de: üks CO2 väli ilma meetodita. Kas WLTP või NEDC, otsustab esmaregistreerimise kuupäev.
    "co2_unknown": ["co2EmissionsGPerKm"],
    "kerb_mass": ["weightKg", "emptyWeight", "kerbWeight", "curbWeight", "weight", "mass", "technicalData.weight"],
    "gross_mass": ["grossWeight", "totalWeight", "maxWeight", "permissibleTotalWeight", "maxLadenMass"],
    "city": ["location.city", "sellerCity", "city", "location", "address.city", "municipality"],
    "seller": ["sellerName", "organisationName", "dealerName", "seller.name", "seller"],
    "seller_type": ["sellerType", "dealerSegment", "seller.type"],
    "country": ["country", "location.country", "countryCode", "address.country"],
    "image": ["imageUrls", "images", "imageUrl", "image", "photos", "thumbnail"],
    "change_type": ["changeType"],
    "price_change": ["priceChangeAmount", "priceChange"],
    "first_seen": ["firstSeenAt", "firstSeen", "publishedAt", "createdAt", "listedAt"],
    "accident_free": ["accidentFree", "isAccidentFree"],
    "damaged": ["isCurrentlyDamaged", "damaged", "isDamaged", "accidentDamaged", "hasDamage"],
    "roadworthy": ["isRoadworthy"],
    "features": ["features", "equipment"],
    "interior": ["interiorMaterial"],
    "park_assists": ["parkAssists"],
    "drive": ["drive", "driveTrain", "drivetrain"],
    "description": ["description", "descriptionText", "body", "text"],
    "price_rating": ["priceRating", "priceEvaluation"],
}

# Allikapõhised erisused (pannakse COMMON-i ette).
SOURCE_FIELDS = {
    "blocket": {"first_reg": ["firstRegistration", "year"], "price": ["price"], "net_price": ["priceExVat"]},
    "auto24": {"title": ["listingTitle"], "mileage": ["mileage"], "power_kw": ["power", "engine"],
               "first_reg": ["firstRegistration", "year"]},
    "bilbasen": {"first_reg": ["firstRegistration", "registrationDate", "year", "modelYear"]},
    "nettiauto": {"first_reg": ["firstRegistration", "year", "modelYear"]},
}


WLTP_FROM = date(2018, 9, 1)

SERVICE_WORDS = ("scheckheft", "servicebok", "servicehistorik", "huoltokirja", "service history",
                 "servicebog", "hooldusraamat", "onderhoudshistorie", "carnet d'entretien")


_MOBILE_IMG = re.compile(r"^https?://(?:m\.mobile\.de/yams-proxy/)?(img\.classistatic\.de/api/v1/mo-prod/images/[^?#]+)")


def photo_url(url: str | None) -> str | None:
    """Teeb kuulutuse foto lingi allalaaditavaks.

    mobile.de annab pildi ainult koos suuruse reegliga (?rule=...); ilma selleta vastab server 400.
    Näide: m.mobile.de/yams-proxy/img.classistatic.de/api/v1/mo-prod/images/0d/<id>
        -> https://img.classistatic.de/api/v1/mo-prod/images/0d/<id>?rule=mo-1024.jpg
    """
    if not url:
        return url
    m = _MOBILE_IMG.match(url)
    if m and "rule=" not in url:
        return f"https://{m.group(1)}?rule=mo-1024.jpg"
    return url


def _first_image(v):
    if isinstance(v, list) and v:
        v = v[0]
    if isinstance(v, dict):
        v = pick(v, "url", "src", "large", "uri")
    return photo_url(v) if isinstance(v, str) else None


def _boolish(v):
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    s = str(v).lower()
    if s in ("true", "yes", "1", "jah", "ja"):
        return True
    if s in ("false", "no", "0", "ei", "nej"):
        return False
    return None


def normalize(source: str, site: str, default_country: str, rec: dict, currency: str,
              fx: dict[str, float], today: date | None = None) -> dict | None:
    today = today or date.today()
    fields = {k: SOURCE_FIELDS.get(source, {}).get(k, []) + v for k, v in COMMON.items()}
    g = {k: pick(rec, *paths) for k, paths in fields.items()}

    make = make_key(g["make"])
    model = str(g["model"] or "").strip()
    price = num(g["price"])
    first_reg = parse_date(g["first_reg"])
    if not (make and model and price and first_reg):
        return None  # kasutu kirje

    rate = fx.get(currency, 1.0)
    net = num(g["net_price"])
    vat_rate = num(g["vat_rate"])
    vat_ded = _boolish(g["vat_deductible"])
    if vat_ded is None and net and price and net < price * 0.97:
        vat_ded = True  # neto on eraldi näidatud -> käibemaks on maha arvatav
    if vat_ded and not net and vat_rate:
        net = price / (1 + (vat_rate / 100 if vat_rate > 1 else vat_rate))

    country = g["country"] if isinstance(g["country"], str) and len(g["country"]) == 2 else default_country
    accident_free = _boolish(g["accident_free"])
    damaged = _boolish(g["damaged"])
    if accident_free is None and damaged is not None:
        accident_free = not damaged
    co2_wltp, co2_nedc = num(g["co2_wltp"]), num(g["co2_nedc"])
    co2_any = num(g["co2_unknown"])
    if co2_any and not (co2_wltp or co2_nedc):
        # WLTP on ELis kohustuslik uutele registreerimistele alates 01.09.2018. Varasemal autol on kuulutuse
        # CO2 suure tõenäosusega NEDC (seadus: NEDC x 1,21). OLETUS, sest mobile.de meetodit ei ütle.
        if first_reg < WLTP_FROM:
            co2_nedc = co2_any
        else:
            co2_wltp = co2_any
    desc = str(g["description"] or "").lower()
    service = True if any(w in desc for w in SERVICE_WORDS) else None
    city = g["city"] if isinstance(g["city"], str) else None
    seller = g["seller"] if isinstance(g["seller"], str) else None
    change = num(g["price_change"]) or 0.0

    return {
        "source": source,
        "site": site,
        "country": country.upper(),
        "listing_id": f"{source}:{g['id']}",
        "url": g["url"] if isinstance(g["url"], str) else None,
        "make": make,
        "make_label": str(g["make"]).strip(),
        "model": model,
        "model_key": model_key(make, model),
        "variant": str(g["variant"] or "")[:120],
        "title": str(g["title"] or f"{g['make']} {model}")[:160],
        "first_reg": first_reg.isoformat(),
        "year": first_reg.year,
        "mileage_km": int(num(g["mileage"]) or 0) or None,
        "fuel": fuel(g["fuel"]),
        "gearbox": gearbox(g["gearbox"]),
        "power_kw": kw(g["power_kw"], g["power_hp"]),
        "body": str(g["body"] or "")[:40] or None,
        "price": price,
        "currency": currency,
        "price_eur": round(price * rate, 2),
        "net_price_eur": round(net * rate, 2) if (vat_ded and net) else None,
        "vat_deductible": bool(vat_ded),
        "co2_wltp": co2_wltp,
        "co2_nedc": co2_nedc,
        "kerb_mass_kg": num(g["kerb_mass"]),
        "gross_mass_kg": num(g["gross_mass"]),
        "city": city,
        "seller": seller,
        "seller_type": str(g["seller_type"] or "") or None,
        "image": _first_image(g["image"]),
        "change_type": g["change_type"],
        "price_drop_eur": round(-change * rate, 2) if change < 0 else 0.0,
        "first_seen": str(g["first_seen"])[:10] if g["first_seen"] else today.isoformat(),
        "accident_free": accident_free,
        "damaged": damaged,
        "roadworthy": _boolish(g["roadworthy"]),
        "features": [str(f)[:60] for f in g["features"]][:120] if isinstance(g["features"], list) else None,
        "interior": str(g["interior"])[:60] if isinstance(g["interior"], str) else None,
        "park_assists": str(g["park_assists"])[:120] if isinstance(g["park_assists"], str) else None,
        "drive": str(g["drive"])[:40] if isinstance(g["drive"], str) else None,
        "service_history": service,
        "price_rating": g["price_rating"] if isinstance(g["price_rating"], str) else None,
    }
