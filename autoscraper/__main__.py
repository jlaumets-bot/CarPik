"""Käsurida.

  python -m autoscraper run                 # igaöine töö: Apify -> andmebaas -> ostunimekiri -> site/
  python -m autoscraper run --only blocket  # ainult üks allikas
  python -m autoscraper run --fixtures tests/fixtures   # ilma Apifyta, näidisandmetega
  python -m autoscraper report              # ainult ostunimekiri olemasolevast andmebaasist
  python -m autoscraper probe               # 5 kirjet igast allikast: kontrolli väljanimesid
  python -m autoscraper tiktok              # TikToki video(d) tänasest ostunimekirjast -> tiktok/<kuupäev>/
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import date, timedelta
from pathlib import Path

from . import config, costs, fx, report
from .db import DB
from .equipment import Equipment
from .matching import Comparables, SpecFiller
from .normalize import normalize

log = logging.getLogger("autoscraper")
ROOT = config.ROOT


def expected_usd(src: dict) -> float:
    """Ühe käivituse oodatav ülemkulu: kuulutuste piir × hind (+ käivitustasu ja proxy varu), max kulupiir."""
    inp = src.get("input", {})
    n = inp.get("maxResults") or inp.get("maxItems") or 0
    est = n * src.get("usd_per_1000", 0) / 1000 + src.get("usd_per_run_extra", 0)
    cap = src.get("max_usd_per_run") or 0
    return min(cap, est) if est else cap


def due_today(src: dict, name: str, db: DB, today: date, force: bool) -> bool:
    if force or src.get("schedule", "daily") == "daily":
        return True
    if not db.has_source(name):
        return True                                          # andmeid pole: käivita kohe
    if src.get("schedule") == "biweekly":
        return today.weekday() == 0 and today.isocalendar()[1] % 2 == 0   # paaris nädala esmaspäev
    return today.weekday() == 0                              # weekly: esmaspäeval


def actor_inputs(src: dict, values: dict) -> list[dict]:
    """Üks sisend iga käivituse kohta. targets: iga sihtmärgi väljad kirjutatakse üle põhisisendi peale."""
    if src.get("targets"):
        base = config.fill(src["input"], values)
        return [{**base, **config.fill(t, values)} for t in src["targets"]]
    if src.get("per_make"):
        return [config.fill(src["input"], {**values, "make": m}) for m in src["per_make"]]
    return [config.fill(src["input"], values)]


def fetch(name: str, src: dict, inputs: list[dict], fixtures: Path | None):
    """Tagastab (kirjed, kulu USD, kas kõik käivitused õnnestusid)."""
    if fixtures:
        f = fixtures / f"{name}.json"
        return (json.loads(f.read_text(encoding="utf-8")) if f.exists() else []), 0.0, True
    from .apify import Apify, ApifyError
    api = Apify()
    items, usd, ok = [], 0.0, True
    for inp in inputs:
        try:
            run, got = api.run(src["actor"], inp, max_usd=src.get("max_usd_per_run"))
            items += got
            usd += run.get("usageTotalUsd") or 0.0
        except ApifyError as e:
            ok = False
            log.error("%s: %s", name, e)
    return items, usd, ok


def effective_budget(bcfg: dict, today: date, cycle_start: str | None) -> float:
    """Ajutine erand: kõrgem eelarve kehtib, kuni Apify arveldusperiood vahetub.

    override.cycle_started_before: erand kehtib ainult perioodis, mis algas enne seda kuupäeva.
    Uus periood (hilisem algus) = tagasi tavaeelarvele. Kui perioodi algust ei saa, kehtib kuni override.until.
    """
    o = bcfg.get("override") or {}
    if not o.get("monthly_usd"):
        return bcfg["monthly_usd"]
    if cycle_start:
        active = cycle_start < str(o["cycle_started_before"])
    else:
        active = today.isoformat() <= str(o["until"])
    return o["monthly_usd"] if active else bcfg["monthly_usd"]


def ingest(db: DB, settings: dict, sources: dict, rates: dict, today: date, only: str | None,
           fixtures: Path | None, force: bool, ignore_budget: bool = False) -> dict:
    values = config.placeholders(settings, rates, today)
    summary = {}
    bcfg = settings.get("budget", {})
    budget = None if ignore_budget else bcfg.get("monthly_usd")
    spent = db.month_usd(today)
    if budget and not fixtures:
        from .apify import Apify
        real, cycle_start = Apify().usage()       # Apify konto tegelik kuukulu (kõik käivitused kokku)
        if real is not None:
            spent = max(spent, real)
        budget = effective_budget(bcfg, today, cycle_start)
        log.info("Kuukulu %.2f $ / eelarve %s $ (Apify periood algas %s)", spent, budget, cycle_start)
    for name, src in sources.items():
        if not src.get("enabled") or (only and name != only):
            continue
        if not due_today(src, name, db, today, force or bool(fixtures)):
            log.info("%s: täna ei käivitu (%s)", name, src.get("schedule"))
            continue
        inputs = actor_inputs(src, values)
        worst = expected_usd(src) * len(inputs)
        if budget and not fixtures and spent + worst > budget:
            log.warning("%s: jätan vahele, kuueelarve %s $ (kulutatud %.2f $, see käivitus kuni %.2f $)",
                        name, budget, spent, worst)
            continue
        raw, usd, ok = fetch(name, src, inputs, fixtures)
        spent += usd
        cur = src.get("currency", "EUR")
        rows = [r for r in (normalize(name, src["site"], src["country"], x, cur, rates, today) for x in raw) if r]
        st = db.upsert(rows, src["role"], today)
        if src["role"] == "home" and ok and rows and not fixtures:
            st["closed"] = db.close_unseen(name, today)   # täisvärskendus: nägemata = müüdud
        db.log_run(name, today, len(raw), usd, "ok" if ok else "partial")
        summary[name] = {"raw": len(raw), "kept": len(rows), "usd": round(usd, 3), **st}
        log.info("%s: %s", name, summary[name])
    return summary


def in_filters(car: dict, settings: dict, today: date) -> bool:
    f = settings["filters"]
    makes = {m.lower() for m in f.get("makes") or []}
    if makes and car["make"] not in makes:
        return False
    targets = f.get("targets")
    if targets and not any(car["make"] == t["make"].lower() and car["model_key"] in t["models"]
                           and car["fuel"] == t["fuel"] for t in targets):
        return False
    p = car.get("net_price_eur") or car["price_eur"]
    return (f["price_min_eur"] <= p <= f["price_max_eur"] and car["year"] >= today.year - f["max_age_years"]
            and (car.get("mileage_km") or 0) <= f["mileage_max_km"])


def is_damaged(car: dict) -> bool:
    """Kahjustatud, õnnetuses olnud või sõidukõlbmatu (allika enda väljad)."""
    return car.get("damaged") is True or car.get("accident_free") is False or car.get("roadworthy") is False


def dedup(cars: list[dict]) -> list[dict]:
    """Sama auto mitme kuulutusena (sama mark, mudel, aasta, läbisõit ja hind): jätame ühe."""
    seen, out = set(), []
    for c in sorted(cars, key=lambda c: c["listing_id"]):
        key = (c["make"], c["model_key"], c["year"], c.get("mileage_km"), round(c["price_eur"]))
        if c.get("mileage_km") and key in seen:
            continue
        seen.add(key)
        out.append(c)
    return out


def build_report(db: DB, settings: dict, today: date, run_summary: dict | None = None) -> list[dict]:
    m, rcfg = settings["matching"], settings["report"]
    home = db.active("home", today - timedelta(days=m["comps_max_age_days"]))
    cands = dedup(db.active("source", today - timedelta(days=rcfg["candidate_max_age_days"])))
    comps = Comparables(home, m)
    specs = SpecFiller(cands)
    equip = Equipment(cands)
    dom = db.days_on_market()
    cards, checked = [], 0
    from collections import Counter
    why = Counter()
    best = []
    for car in cands:
        if not in_filters(car, settings, today):
            why["filtrist väljas"] += 1
            continue
        if is_damaged(car):
            why["kahjustatud/õnnetus"] += 1
            continue
        checked += 1
        est = comps.estimate(car)
        if not est:
            why["alla 3 sarnase auto24-s"] += 1
            continue
        car = specs.fill(car)
        cost = costs.compute(car, est["sale"], settings, today)
        if car.get("spec_borrowed"):
            cost["tax_estimated"] = True
            cost["tax_notes"] = ["CO2/mass võetud sama mudeli teistest kuulutustest"] + [
                n for n in cost["tax_notes"] if "puudub" not in n]
        if rcfg.get("min_buy_to_sale") and car["price_eur"] < est["sale"] * rcfg["min_buy_to_sale"]:
            why["kahtlaselt odav"] += 1
            log.info("Kahtlaselt odav, välja: %s %s %s %s € (müük Eestis ~%s €) %s", car["make"], car["model"],
                     car["year"], round(car["price_eur"]), est["sale"], car.get("url"))
            continue
        best.append((cost["profit"], car["make"], car["model"], car["year"], car.get("mileage_km"),
                     cost["buy"], cost["landed"], est["sale"], est["comps"]))
        if cost["profit"] < rcfg["min_profit_eur"] or cost["margin"] < rcfg["min_margin"]:
            why["kasum liiga väike"] += 1
            continue
        days = dom.get((car["make"], car["model_key"]), settings["dealer"]["holding_days"])
        cards.append(report.to_card(car, est, cost, days, today, equip.note(car, est["comp_list"])))
    log.info("Põhjused: %s", dict(why))
    key = lambda x: (x["make"], x["model_key"], x["fuel"], x["gearbox"])  # noqa: E731
    log.info("auto24 top mudelid: %s", Counter(key(h) for h in home).most_common(12))
    log.info("Välismaa top mudelid: %s", Counter(key(c) for c in cands if in_filters(c, settings, today)).most_common(12))
    for b in sorted(best, reverse=True)[:8]:
        log.info("Parim: kasum %s | %s %s %s %s km | ost %s omahind %s müük %s (%s sarnast)", *b)
    cards.sort(key=lambda c: c["profit"], reverse=True)
    cards = cards[: rcfg["max_cars"]]
    hist = db.run_history(7)
    stats = {
        "date": today.isoformat(),
        "listingsChecked": db.listings_count(today - timedelta(days=7)),
        "candidates": checked,
        "homeListings": len(home),
        "history": [h["n"] for h in hist],
        "costUsd": round(sum(h["usd"] for h in hist[-1:]), 2) if hist else 0,
        "runs": run_summary or {},
    }
    report.write(cards, stats, ROOT / "site")
    log.info("Ostunimekiri: %d autot (%d kandidaati, %d koduturu kuulutust)", len(cards), checked, len(home))
    return cards


def probe(sources: dict, settings: dict, rates: dict, only: str | None, match: str | None = None):
    """Võtab iga sihtmärgi kohta 5 kuulutust. match: ainult sisendid, mille mark/mudel sisaldab seda teksti."""
    from .apify import Apify
    api = Apify()
    values = config.placeholders(settings, rates)
    out_dir = ROOT / "data" / "probe"
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, src in sources.items():
        if only and name != only:
            continue
        if not src.get("enabled") and not only:
            continue
        for i, inp in enumerate(actor_inputs(src, values)):
            label = f"{name} {inp.get('make', '')} {inp.get('model', '')} {inp.get('fuelType', '')}".strip()
            if match and not any(m.strip().lower() in label.lower() for m in match.split(",")):
                continue
            for k in ("maxResults", "maxItems"):
                if k in inp:
                    inp[k] = 5
            inp.pop("incrementalMode", None)   # ära riku igaöist olekut
            inp.pop("onlyNew", None)
            try:
                run, items = api.run(src["actor"], inp, max_usd=max(0.5, src.get("max_usd_per_run") or 0))
            except Exception as e:  # noqa: BLE001
                print(f"\n=== {label}: VIGA {e}")
                continue
            (out_dir / f"{name}_{i}.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"\n=== {label}: {len(items)} kirjet, kulu {run.get('usageTotalUsd')} $")
            for it in items:
                n = normalize(name, src["site"], src["country"], it, src.get("currency", "EUR"), rates)
                print("  ", it.get("make"), "|", it.get("model"), "|", it.get("fuelType"), "->",
                      (n["make"], n["model_key"], n["fuel"], n["year"], n["price_eur"]) if n else "EI NORMALISEERU")


def abort_active():
    """Peatab kõik Apify käivitused failist data/active_runs.txt (workflow kutsub katkestamisel)."""
    from .apify import ACTIVE_RUNS, Apify
    if not ACTIVE_RUNS.exists():
        print("Käimasolevaid Apify käivitusi pole.")
        return
    api = Apify()
    for rid in ACTIVE_RUNS.read_text().split():
        try:
            print(rid, api.abort(rid))
        except Exception as e:  # noqa: BLE001
            print(rid, "ei õnnestunud:", e)
    ACTIVE_RUNS.unlink()


def main(argv=None):
    ap = argparse.ArgumentParser(prog="autoscraper")
    ap.add_argument("cmd", choices=["run", "report", "probe", "abort", "tiktok"])
    ap.add_argument("--only", help="ainult see allikas (nimi sources.yaml-ist)")
    ap.add_argument("--fixtures", type=Path, help="loe kirjed failidest Apify asemel")
    ap.add_argument("--db", type=Path, default=ROOT / "data" / "autoscraper.db")
    ap.add_argument("--today", type=date.fromisoformat, default=date.today())
    ap.add_argument("--force", action="store_true", help="käivita ka iganädalased allikad")
    ap.add_argument("--match", help="probe: ainult sihtmärgid, mille mark/mudel sisaldab seda teksti")
    ap.add_argument("--ignore-budget", action="store_true", help="ühekordne erand kuueelarvest (käivituse kulupiirid jäävad)")
    ap.add_argument("--count", type=int, help="tiktok: mitu videot (vaikimisi settings.yaml)")
    ap.add_argument("--dry", action="store_true", help="tiktok: ainult tekstid, ilma videota")
    ap.add_argument("--ids", help="tiktok: komaga eraldatud kuulutuste id-d (käsitsi valik)")
    ap.add_argument("--report", type=Path, help="tiktok: report.json muu asukoht")
    ap.add_argument("--used", type=Path, help="tiktok: fail juba näidatud kuulutuste id-dega (neid ei korrata)")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    settings, sources = config.load_settings(), config.load_sources()
    rates = settings["fx_fallback"] if a.fixtures else fx.rates_to_eur(settings["fx_fallback"])
    if a.cmd == "abort":
        return abort_active()
    if a.cmd == "probe":
        return probe(sources, settings, rates, a.only, a.match)
    if a.cmd == "tiktok":
        from . import tiktok
        t = settings.get("tiktok", {})
        tiktok.run(ROOT, a.today, a.count or t.get("count", 1), t.get("hold_back_top_n", 0),
                   t.get("min_profit_eur", 800), t.get("fps", 30), a.dry,
                   a.ids.split(",") if a.ids else None, a.report, t.get("listing_photos", True), a.used)
        return
    db = DB(a.db)
    try:
        summary = None
        if a.cmd == "run":
            summary = ingest(db, settings, sources, rates, a.today, a.only, a.fixtures, a.force, a.ignore_budget)
        build_report(db, settings, a.today, summary)
        db.prune(a.today)
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
