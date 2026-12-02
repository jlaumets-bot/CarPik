"""Igapäevane TikToki video ostunimekirjast.

  python -m autoscraper tiktok               # loeb site/report.json, kirjutab tiktok/<kuupäev>/
  python -m autoscraper tiktok --count 2     # mitu videot

Iga auto kohta tuleb 9:16 MP4 (1080x1920), kaanepilt ja postituse tekst.
Postitamine käib käsitsi pärast ülevaatust: see moodul ei postita midagi.

Klientide eelis jääb alles:
- parimad `skip_top` autot (kasumi järgi) jäetakse videotest välja;
- müüja nime, linna ega kuulutuse linki ei näidata;
- hinnad ümardatakse.
Kõik videod kannavad silti "NÄIDE": kasum on hinnang, mitte tehtud tehing.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, asdict
from datetime import date
from pathlib import Path

log = logging.getLogger("autoscraper.tiktok")

TEMPLATE = Path(__file__).with_name("tiktok_template.html")
W, H = 1080, 1920
DURATION = 27.6   # sekundit; peab klappima malli ajajoonega

# Riik -> (nimi, "kust" vorm)
COUNTRY = {
    "SE": ("Rootsi", "Rootsist"), "DE": ("Saksamaa", "Saksamaalt"), "DK": ("Taani", "Taanist"),
    "FI": ("Soome", "Soomest"), "NL": ("Holland", "Hollandist"), "BE": ("Belgia", "Belgiast"),
    "PL": ("Poola", "Poolast"), "AT": ("Austria", "Austriast"), "FR": ("Prantsusmaa", "Prantsusmaalt"),
    "IT": ("Itaalia", "Itaaliast"), "ES": ("Hispaania", "Hispaaniast"), "LU": ("Luksemburg", "Luksemburgist"),
    "LT": ("Leedu", "Leedust"), "LV": ("Läti", "Lätist"), "CZ": ("Tšehhi", "Tšehhist"),
}
FUEL = {"Petrol": "bensiin", "Diesel": "diisel", "Hybrid": "hübriid", "Plug-in": "pistikhübriid",
        "Electric": "elekter", "LPG": "gaas", "CNG": "gaas", "Other": ""}

# Fotod saidi kaustast (Wikimedia Commons, vt CREDITS). Kuulutuse fotosid ei kasuta: need kuuluvad müüjale.
PHOTOS = {
    ("toyota", "rav4"): ("toyota-rav4.webp", "Foto: Rutger van der Maar, CC BY 2.0, Wikimedia Commons"),
    ("volvo", "xc60"): ("volvo-xc60.webp", "Foto: Alexander Migl, CC BY-SA 4.0, Wikimedia Commons"),
    ("audi", "q5"): ("audi-q5.webp", "Foto: Alexander Migl, CC BY-SA 4.0, Wikimedia Commons"),
    ("skoda", "octavia"): ("skoda-octavia.webp", "Foto: Alexander Migl, CC BY-SA 4.0, Wikimedia Commons"),
    ("volkswagen", "passat"): ("vw-passat.webp", "Foto: Alexander Migl, CC BY-SA 4.0, Wikimedia Commons"),
    ("vw", "passat"): ("vw-passat.webp", "Foto: Alexander Migl, CC BY-SA 4.0, Wikimedia Commons"),
    ("bmw", "x5"): ("bmw-x5.webp", "Foto: Charles from Port Chester, New York, CC0, Wikimedia Commons"),
}


def r(x: float, step: int) -> int:
    return int(round(x / step) * step)


@dataclass
class Clip:
    """Ekraanile minevad numbrid. Ümardatud ja omavahel kokku klappivad: müük - kulud = kasum."""
    title: str
    year: int
    km: int
    fuel: str
    country: str
    country_name: str
    country_from: str
    route_km: int
    vat_mode: str            # "net" = KM tagasi, "margin" = kasuminormi erikord
    buy: int
    transport: int
    reg: int
    other: int
    vat: int
    sale: int
    comps: int
    comp_prices: list
    profit: int
    margin_pct: float
    photo: str | None
    photo_credit: str | None
    estimated_tax: bool
    scanned: int = 0          # mitu kuulutust Carpik viimase 7 päeva jooksul läbi vaatas
    countries: list = None    # allikariigid
    on_list: int = 0          # mitu autot tänases nimekirjas

    @property
    def costs_total(self) -> int:
        return self.buy + self.transport + self.reg + self.other + self.vat


def to_clip(card: dict) -> Clip:
    c = card["src"]["c"]
    name, frm = COUNTRY.get(c, (c, c))
    net = bool(card.get("vat"))
    buy = r(card["buy"] if net else card["buyGross"], 100)
    tr, reg = r(card["transport"], 10), r(card["reg"], 10)
    other = r(card["prep"] + card["risk"] + card["tax"], 10)
    vat = r(card["vatCost"], 10)
    sale = r(card["sale"], 100)
    profit = sale - (buy + tr + reg + other + vat)
    key = (card["make"].lower().split()[0], card["model"].lower().split()[0])
    photo, credit = PHOTOS.get(key, (None, None))
    return Clip(
        title=f'{card["make"]} {card["model"]}'.strip(), year=card["year"], km=r(card.get("km") or 0, 1000),
        fuel=FUEL.get(card.get("fuel"), ""), country=c, country_name=name, country_from=frm,
        route_km=card["src"].get("km") or 0, vat_mode="net" if net else "margin",
        buy=buy, transport=tr, reg=reg, other=other, vat=vat, sale=sale,
        comps=card.get("comps") or 0, comp_prices=[r(p, 100) for p in (card.get("compPrices") or [])][:12],
        profit=profit, margin_pct=round(profit / max(buy + tr + reg + other, 1) * 100, 1),
        photo=photo, photo_credit=credit, estimated_tax=bool(card.get("estimated")),
    )


def pick(cards: list[dict], count: int, skip_top: int, min_profit: int) -> list[dict]:
    """Jätab parimad `skip_top` maksvatele klientidele, eelistab kindlamaid hinnanguid ja eri marke."""
    ranked = sorted(cards, key=lambda c: c["profit"], reverse=True)[skip_top:]
    ok = [c for c in ranked if c["profit"] >= min_profit and c.get("conf") in ("medium", "high")]
    out, makes = [], set()
    for c in ok + [c for c in ranked if c not in ok and c["profit"] >= min_profit]:
        if c["make"] in makes:
            continue
        out.append(c)
        makes.add(c["make"])
        if len(out) == count:
            break
    return out


def eur(x: int) -> str:
    return f"{x:,}".replace(",", " ") + " €"


def caption(clip: Clip) -> str:
    lines = [
        f"{clip.title} {clip.year} {clip.country_from}. Kas toomine tasub ära? 🚗",
        "",
        f"Ostuhind {clip.country_name}s: {eur(clip.buy)}" + (" (ilma KM-ta)" if clip.vat_mode == "net" else ""),
        f"Kulud kokku koos käibemaksuga: {eur(clip.costs_total)}",
        f"Sarnased autod Eestis: ~{eur(clip.sale)} ({clip.comps} kuulutust)",
        f"Hinnanguline kasum: {eur(clip.profit)}",
        "",
        "NÄIDE: arvutus põhineb kuulutuse hinnal ja meie eeldustel, mitte tehtud tehingul.",
        "Carpik saadab sellise ostunimekirja igal hommikul kell 7:00. Link profiilis.",
        "",
        "#autod #autoäri #autoimport #kasutatudautod #eesti #carpik",
    ]
    if clip.photo_credit:
        lines += ["", clip.photo_credit + " (illustreeriv foto, mitte müüdav auto)"]
    return "\n".join(lines)


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40]


def _browser(p):
    exe = os.environ.get("CHROMIUM_PATH") or None
    return p.chromium.launch(executable_path=exe, args=["--no-sandbox"]) if exe else p.chromium.launch()


def render(clip: Clip, out_mp4: Path, cover_png: Path, site_dir: Path, fps: int = 30):
    from playwright.sync_api import sync_playwright

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg puudub (apt install ffmpeg)")
    data = asdict(clip)
    data["photo"] = (site_dir / "img" / clip.photo).resolve().as_uri() if clip.photo else None
    html = TEMPLATE.read_text(encoding="utf-8").replace("/*__DATA__*/null", json.dumps(data, ensure_ascii=False))
    tmp_html = out_mp4.with_suffix(".html")
    tmp_html.write_text(html, encoding="utf-8")

    cmd = [ffmpeg, "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(fps), "-c:v", "mjpeg",
           "-i", "-", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-shortest",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "medium", "-crf", "20",
           "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(out_mp4)]
    frames = int(DURATION * fps)
    with sync_playwright() as p:
        b = _browser(p)
        page = b.new_page(viewport={"width": W, "height": H})
        page.goto(tmp_html.as_uri())
        page.wait_for_function("window.ready === true", timeout=20000)
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        try:
            for i in range(frames):
                page.evaluate(f"render({i / fps:.4f})")
                proc.stdin.write(page.screenshot(type="jpeg", quality=92))
        finally:
            proc.stdin.close()
            proc.wait()
        page.evaluate("render(22.6)")   # kasumi stseen
        page.screenshot(path=str(cover_png), type="png")
        b.close()
    tmp_html.unlink(missing_ok=True)
    if proc.returncode:
        raise RuntimeError(f"ffmpeg lõpetas veaga {proc.returncode}")


def run(root: Path, today: date, count: int, skip_top: int, min_profit: int, fps: int, dry: bool = False) -> list[Path]:
    report = json.loads((root / "site" / "report.json").read_text(encoding="utf-8"))
    chosen = pick(report["cars"], count, skip_top, min_profit)
    if not chosen:
        log.warning("TikTok: sobivat autot pole (nimekirjas %d autot, %d parimat jäetakse välja)",
                    len(report["cars"]), skip_top)
        return []
    from . import config
    countries = sorted({s["country"] for s in config.load_sources().values() if s.get("country") in COUNTRY
                        and s.get("enabled") and s.get("role") == "source"})
    stats = report.get("stats", {})
    out_dir = root / "tiktok" / today.isoformat()
    out_dir.mkdir(parents=True, exist_ok=True)
    made = []
    for n, card in enumerate(chosen, 1):
        clip = to_clip(card)
        clip.scanned, clip.countries, clip.on_list = stats.get("listingsChecked", 0), countries, len(report["cars"])
        base = out_dir / f"{n}-{slug(clip.title)}-{clip.year}"
        base.with_suffix(".txt").write_text(caption(clip), encoding="utf-8")
        base.with_suffix(".json").write_text(json.dumps(asdict(clip), ensure_ascii=False, indent=1), encoding="utf-8")
        if not dry:
            render(clip, base.with_suffix(".mp4"), base.with_name(base.name + "-kaas.png"), root / "site", fps)
        log.info("TikTok: %s (kasum %s)", base.name, eur(clip.profit))
        made.append(base)
    return made
