"""Eesti turuhinna hindamine auto24 sarnaste kuulutuste põhjal."""
from __future__ import annotations

from collections import defaultdict
from statistics import median


class Comparables:
    def __init__(self, home_listings: list[dict], cfg: dict):
        self.cfg = cfg
        self.by_model: dict[tuple[str, str], list[dict]] = defaultdict(list)
        seen = set()
        for h in home_listings:
            if not (h.get("price_eur") and h.get("year")):
                continue
            # Sama auto mitme kuulutusega (nt kaks esindust, uuesti üles pandud): arvestame üks kord,
            # muidu kaalub üks auto mediaanis topelt.
            key = (h["make"], h["model_key"], h["fuel"], h["year"], h.get("mileage_km"), round(h["price_eur"]))
            if h.get("mileage_km") and key in seen:
                continue
            seen.add(key)
            self.by_model[(h["make"], h["model_key"])].append(h)

    def find(self, car: dict) -> list[dict]:
        m = self.cfg
        km = car.get("mileage_km") or 0
        km_win = max(km * m["mileage_window_pct"], m["mileage_window_min_km"])
        out = []
        for h in self.by_model.get((car["make"], car["model_key"]), []):
            if h["fuel"] != car["fuel"] and "other" not in (h["fuel"], car["fuel"]):
                continue
            if h["gearbox"] != car["gearbox"] and "unknown" not in (h["gearbox"], car["gearbox"]):
                continue
            if abs(h["year"] - car["year"]) > m["year_window"]:
                continue
            if km and h.get("mileage_km") and abs(h["mileage_km"] - km) > km_win:
                continue
            # Võimsus: X5 25d (170 kW) ja M50d (294 kW) on sama mudel, aga eri hinnaklass. Kui mõlemal on
            # võimsus teada, peab vahe jääma akna sisse.
            pw, hpw = car.get("power_kw"), h.get("power_kw")
            if pw and hpw and abs(hpw - pw) > pw * m.get("power_window_pct", 1.0):
                continue
            out.append(h)
        return out

    def adjusted(self, car: dict, h: dict) -> float:
        """Viib võrreldava auto hinna meie auto aasta ja läbisõidu peale."""
        m = self.cfg
        p = h["price_eur"] * (1 + m["year_adjust_pct"] * (car["year"] - h["year"]))
        if car.get("mileage_km") and h.get("mileage_km"):
            p *= 1 + m["mileage_adjust_pct_per_10k"] * (h["mileage_km"] - car["mileage_km"]) / 10_000
        return p

    def estimate(self, car: dict) -> dict | None:
        comps = self.find(car)
        if len(comps) < self.cfg["min_comps"]:
            return None
        adj = sorted(self.adjusted(car, h) for h in comps)
        n = len(adj)
        med = median(adj)
        conf = "high" if n >= self.cfg["conf_high_comps"] else "medium" if n >= self.cfg["conf_medium_comps"] else "low"
        return {
            "sale": round(med * self.cfg["asking_to_sale"] / 10) * 10,
            "median_asking": round(med),
            "p25": round(adj[n // 4]),
            "p75": round(adj[(3 * n) // 4 if n > 1 else 0]),
            "comps": n,
            "conf": conf,
            "comp_prices": [round(h["price_eur"]) for h in comps][:60],
            "comp_list": comps,
            "comp_urls": [h.get("url") for h in sorted(comps, key=lambda h: abs(self.adjusted(car, h) - med))[:5]],
        }


class SpecFiller:
    """Täidab puuduva CO2 ja massi sama margi/mudeli/kütusega teiste kuulutuste mediaaniga.

    Põhjus: Blocket ja mõni muu allikas ei anna CO2 ega massi. Ilma nendeta oleks registreerimistasu
    liiga väike (nt BMW X5 puhul sadu eurosid tuhandete asemel). mobile.de (includeDetails) annab need väljad.
    """

    def __init__(self, listings: list[dict]):
        self.idx: dict[tuple, list[dict]] = defaultdict(list)
        for x in listings:
            if x.get("co2_wltp") or x.get("kerb_mass_kg") or x.get("gross_mass_kg"):
                self.idx[(x["make"], x["model_key"], x["fuel"])].append(x)

    def fill(self, car: dict) -> dict:
        if car.get("co2_wltp") or car.get("co2_nedc"):
            if car.get("kerb_mass_kg") or car.get("gross_mass_kg"):
                return car
        sib = [s for s in self.idx.get((car["make"], car["model_key"], car["fuel"]), [])
               if abs(s["year"] - car["year"]) <= 2 and s is not car]
        if not sib:
            return car
        out = dict(car)
        borrowed = []
        for f in ("co2_wltp", "kerb_mass_kg", "gross_mass_kg"):
            if not out.get(f) and not (f == "co2_wltp" and out.get("co2_nedc")):
                vals = sorted(s[f] for s in sib if s.get(f))
                if vals:
                    out[f] = vals[len(vals) // 2]
                    borrowed.append(f)
        if borrowed:
            out["spec_borrowed"] = borrowed
        return out
