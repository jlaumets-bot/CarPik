"""Saadab hommikul tänase ostunimekirja e-kirjaga (Resend).

  python -m autoscraper.mailer                    # saadab site/report.json põhjal
  python -m autoscraper.mailer --dry out.html     # ainult kirjutab kirja faili, ei saada
  python -m autoscraper.mailer --demo nimi@firma.ee --sent demo_saadetud.txt   # ühekordne tasuta demo (5 autot)

Igahommikune kiri läheb ainult MAKSVATELE klientidele: Start-paketiga email.max_cars (10) autot,
Pro-paketiga email.pro_max_cars (30) autot:
  - aktiivse Stripe'i tellimusega kliendid (secret STRIPE_API_KEY; aadressid loetakse Stripe'ist, mitte repost)
  - pluss GitHubi secret EMAIL_TO (komaga eraldatud; nt Jörgeni enda koopia või arvega maksjad).
    Kui EMAIL_TO puudub, settings.yaml email.to.
Demo: üks kord aadressi kohta, ainult 5 autot. --sent failis on aadresside räsid (sha256), mitte aadressid.
Iga saaja saab eraldi kirja, nii et keegi ei näe teiste aadresse.
Käivitub ainult siis, kui secret RESEND_API_KEY on olemas.
Resend API: POST https://api.resend.com/emails (https://resend.com/docs/api-reference/emails/send-email).
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import logging
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

from . import config, stripe_billing
from .normalize import photo_url

API = "https://api.resend.com/emails"
log = logging.getLogger(__name__)

COUNTRY = {"DE": "Saksamaa", "SE": "Rootsi", "DK": "Taani", "FI": "Soome", "NL": "Holland", "BE": "Belgia",
           "AT": "Austria", "FR": "Prantsusmaa", "IT": "Itaalia", "ES": "Hispaania", "LU": "Luksemburg"}
FUEL = {"Petrol": "bensiin", "Diesel": "diisel", "Hybrid": "hübriid", "Plug-in": "pistikhübriid",
        "Electric": "elekter", "LPG": "gaas", "CNG": "gaas", "Other": ""}
MONTHS = ["jaanuar", "veebruar", "märts", "aprill", "mai", "juuni", "juuli", "august", "september",
          "oktoober", "november", "detsember"]


def eur(x) -> str:
    return f"{round(x or 0):,}".replace(",", " ") + " €"


def et_date(iso: str) -> str:
    y, m, d = (int(p) for p in iso[:10].split("-"))
    return f"{d}. {MONTHS[m - 1]}"


def recipients(settings: dict, paying: list[str] | None = None) -> list[str]:
    """Maksvad Stripe'i tellijad + EMAIL_TO (või settings email.to), ilma kordusteta."""
    env = os.environ.get("EMAIL_TO", "")
    raw = list(paying or []) + (env.split(",") if env.strip() else settings.get("email", {}).get("to", []))
    seen, out = set(), []
    for r in raw:
        r = r.strip()
        if r and "@" in r and r.lower() not in seen:
            seen.add(r.lower())
            out.append(r)
    return out


def equip_text(c: dict) -> str | None:
    """Varustuse märge kirja: tase + olulised varustused + nelikveo märkus. None, kui andmeid pole."""
    from .equipment import label_et
    eq = c.get("equip") or {}
    parts = [p for p in (label_et(eq), eq.get("awdNote")) if p]
    if not parts:
        return None
    have = eq.get("have") or []
    return ". ".join(parts) + (f". Olemas: {', '.join(have[:6])}" if have and eq.get("level") else "")


def _car_html(i: int, c: dict) -> str:
    e = html.escape
    title = f"{c['make']} {c['model']} · {c['year']}"
    sub = " · ".join(x for x in [f"{eur(c['km']).replace(' €', '')} km", FUEL.get(c.get("fuel"), ""),
                                 COUNTRY.get(c["src"]["c"], c["src"]["c"]), c["src"].get("site", "")] if x)
    img = (f'<img src="{e(photo_url(c["img"]))}" width="560" alt="" style="width:100%;max-width:560px;height:auto;'
           f'border-radius:8px;display:block;margin:0 0 10px">') if c.get("img") else ""
    tax_note = " (hinnang)" if c.get("estimated") else ""
    vat = "käibemaks maha arvatav" if c.get("vat") else "kasuminormi erikord"
    rows = [
        ("Ostuhind", eur(c["buy"])),
        ("Transport Tallinnasse", eur(c["transport"])),
        (f"Registreerimistasu{tax_note}", eur(c["reg"])),
        ("Aastamaks laos olles", eur(c["tax"])),
        ("Ettevalmistus + riskivaru", eur(c["prep"] + c["risk"])),
        ("Omahind Eestis kokku", eur(c["landed"])),
        (f"Müügihind Eestis ({c['comps']} sarnast auto24-s)", eur(c["sale"])),
        (f"Käibemaks ({vat})", "−" + eur(c["vatCost"])),
    ]
    table = "".join(
        f'<tr><td style="padding:3px 0;color:#555">{e(k)}</td><td style="padding:3px 0;text-align:right">{v}</td></tr>'
        for k, v in rows)
    link = (f'<a href="{e(c["url"])}" style="color:#0b5cff">Ava kuulutus →</a>') if c.get("url") else ""
    eq = equip_text(c)
    eq_html = f'<div style="font-size:13px;color:#444;margin:0 0 8px">{e(eq)}</div>' if eq else ""
    return f"""
<div style="border:1px solid #e5e5e5;border-radius:10px;padding:16px;margin:0 0 16px">
  {img}
  <div style="font-size:17px;font-weight:600">{i}. {e(title)}</div>
  <div style="color:#666;font-size:13px;margin:2px 0 10px">{e(sub)}</div>
  <div style="font-size:20px;font-weight:700;color:#0a8a3a;margin:0 0 8px">Kasum ~{eur(c['profit'])}
    <span style="font-size:13px;font-weight:400;color:#666">({round(c['margin'] * 100)}%)</span></div>
  {eq_html}<table style="width:100%;font-size:13px;border-collapse:collapse">{table}</table>
  <div style="margin-top:10px;font-size:14px">{link}</div>
</div>"""


def build(report: dict, settings: dict, demo: bool = False, tier: str = "start") -> tuple[str, str, str]:
    """Tagastab (teema, html, tekst). demo=True: ühekordne tasuta näidiskiri vähemate autodega.
    tier='pro': Pro-paketi kiri rohkemate autodega (email.pro_max_cars)."""
    m = settings.get("email", {})
    if demo:
        n = m.get("demo_cars", 5)
    elif tier == "pro":
        n = m.get("pro_max_cars", 30)
    else:
        n = m.get("max_cars", 10)
    cars = report.get("cars", [])[:n]
    day = et_date(report.get("stats", {}).get("date") or report.get("generated", "")[:10])
    best = cars[0]["profit"] if cars else 0
    btn = ('<p style="margin:20px 0"><a href="{}" style="background:#0b5cff;color:#fff;padding:10px 16px;'
           'border-radius:6px;text-decoration:none">{}</a></p>')
    if demo:
        title = f"Carpik demo · {day}"
        subject = f"Carpik demo: {len(cars)} EL-i autot, mida Eestis kasumiga edasi müüa"
        intro = (f"Siin on sinu tasuta Carpiku demo: {len(cars)} tänast EL-i autot, mis peaksid Eestis "
                 "kasumit tooma. Hinnad on päris kuulutustest; omahind sisaldab transporti ja Eesti "
                 "registreerimistasu. Kliendid saavad sellise nimekirja igal hommikul.")
        sub = subscribe_url(settings)
        if sub:
            more = ('<p style="font-size:15px;line-height:1.5;margin:20px 0 8px"><b>Tahad sellist nimekirja igal hommikul?</b>'
                    '<br>Telli Carpik: 10 autot iga hommik kell 8-ks sinu postkasti. 99 € kuus, '
                    'saad igal ajal lõpetada.</p>' + btn.format(html.escape(sub), "Telli 99 € kuus →")
                    + '<p style="font-size:13px;color:#666;margin:0 0 20px">Küsimusi? Vasta sellele kirjale.</p>')
            tail = f"Tahad sellist nimekirja igal hommikul? Telli 99 € kuus: {sub}"
        else:
            more = ('<p style="font-size:15px;line-height:1.5;margin:20px 0"><b>Tahad sellist nimekirja igal hommikul?</b>'
                    '<br>Vasta sellele kirjale ja räägime.</p>')
            tail = "Tahad sellist nimekirja igal hommikul? Vasta sellele kirjale."
        foot = "Kasum on hinnang: müügihind põhineb sarnastel auto24 kuulutustel. Kontrolli autot enne ostu."
    else:
        title = f"Carpik · {day}"
        subject = (f"Carpik {day}: {len(cars)} autot, parim kasum ~{eur(best)}" if cars
                   else f"Carpik {day}: täna uusi kasumlikke autosid pole")
        intro = ("Tänased EL-i autod, mis peaksid Eestis kasumit tooma. Kõik hinnad on päris kuulutustest; "
                 "omahind sisaldab transporti ja Eesti registreerimistasu.") if cars else \
                "Täna ei leidnud me ühtegi autot, mis annaks piisavalt kasumit. Homme vaatame uuesti."
        full = m.get("report_url", "")
        more = btn.format(html.escape(full), "Vaata kogu nimekirja") if full else ""
        foot = ("Kasum on hinnang: müügihind põhineb sarnastel auto24 kuulutustel. Kontrolli autot enne ostu. "
                "Tellimuse lõpetamiseks vasta sellele kirjale sõnaga „stopp“.")
        tail = f"Kogu nimekiri: {full}" if full else ""
    body = "".join(_car_html(i, c) for i, c in enumerate(cars, 1))
    page = f"""<!DOCTYPE html><html><body style="margin:0;background:#f6f6f6">
<div style="max-width:600px;margin:0 auto;background:#fff;padding:24px;font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;color:#111">
  <div style="font-size:22px;font-weight:700">{title}</div>
  <p style="color:#444;font-size:14px;line-height:1.5">{intro}</p>
  {body}{more}
  <p style="color:#888;font-size:12px;line-height:1.5">{foot}</p>
</div></body></html>"""
    lines = [title, "", intro, ""]
    for i, c in enumerate(cars, 1):
        lines += [f"{i}. {c['make']} {c['model']} {c['year']}, {c['km']} km, {COUNTRY.get(c['src']['c'], c['src']['c'])}",
                  f"   Ost {eur(c['buy'])} · omahind Eestis {eur(c['landed'])} · müük {eur(c['sale'])} · kasum ~{eur(c['profit'])}"]
        if equip_text(c):
            lines.append(f"   {equip_text(c)}")
        lines += [f"   {c.get('url') or ''}", ""]
    if tail:
        lines.append(tail)
    return subject, page, "\n".join(lines)


def subscribe_url(settings: dict) -> str:
    """Stripe'i maksmise link; kui seda pole, email.subscribe_url."""
    return (settings.get("stripe", {}).get("payment_link_url") or settings.get("email", {}).get("subscribe_url") or "")


def paying_customers(settings: dict | None = None) -> dict[str, str]:
    """{aadress: 'start'|'pro'} aktiivse Stripe'i tellimusega klientidele. Ilma võtmeta tühi."""
    key = os.environ.get("STRIPE_API_KEY")
    if not key:
        log.info("STRIPE_API_KEY puudub, Stripe'i tellijaid ei loe")
        return {}
    pro_cents = ((settings or {}).get("stripe", {}).get("pro") or {}).get("amount_cents")
    subs = stripe_billing.active_subscribers(key, pro_cents)
    pro = sum(1 for t in subs.values() if t == "pro")
    log.info("Aktiivseid Stripe'i tellijaid: %d (Pro %d)", len(subs), pro)
    return subs


def send(key: str, sender: str, to: str, subject: str, page: str, text: str, idem: str,
         reply_to: str | None = None) -> dict:
    body = {"from": sender, "to": [to], "subject": subject, "html": page, "text": text}
    if reply_to:
        body["reply_to"] = reply_to
    req = urllib.request.Request(API, method="POST", data=json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                                          "Idempotency-Key": idem, "User-Agent": "carpik-mailer"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read() or b"{}")


def addr_hash(addr: str) -> str:
    return hashlib.sha256(addr.strip().lower().encode()).hexdigest()


def send_demo(key: str, addr: str, sent: Path | None, m: dict, subject: str, page: str, text: str) -> int:
    """Üks tasuta demo aadressi kohta. Tagastab 0 (saadetud või juba saadetud) või 1 (viga)."""
    if "@" not in addr:
        log.error("Vigane aadress")
        return 1
    h = addr_hash(addr)
    done = set(sent.read_text().split()) if sent and sent.exists() else set()
    if h in done:
        log.info("Sellele aadressile on demo juba saadetud, teist korda ei saada")
        return 0
    try:
        res = send(key, m.get("from", "Carpik <hommik@carpik.eu>"), addr, subject, page, text,
                   f"carpik-demo-{h[:32]}", m.get("reply_to"))
    except urllib.error.HTTPError as e:
        log.error("Ei saanud saata (%s): %s", e.code, e.read()[:300].decode(errors="replace"))
        return 1
    if sent:
        with sent.open("a") as f:
            f.write(h + "\n")
    log.info("Demo saadetud (%s)", res.get("id"))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", type=Path, default=config.ROOT / "site" / "report.json")
    ap.add_argument("--dry", type=Path, help="kirjuta kiri sellesse faili, ära saada")
    ap.add_argument("--demo", metavar="AADRESS", help="ühekordne tasuta demo sellele aadressile (5 autot)")
    ap.add_argument("--sent", type=Path, help="demo: fail juba saadetud demode räsidega (sama aadress ei saa 2. korda)")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    settings = config.load_settings()
    if not a.report.exists():
        log.info("Ostunimekirja pole (%s), jätan vahele", a.report)
        return 0
    report = json.loads(a.report.read_text(encoding="utf-8"))
    subject, page, text = build(report, settings, demo=bool(a.demo))
    if a.dry:
        a.dry.write_text(page, encoding="utf-8")
        log.info("Teema: %s -> %s", subject, a.dry)
        return 0
    m = settings.get("email", {})
    if not report.get("cars") and not m.get("send_when_empty", False):
        log.info("Täna autosid pole, kirja ei saada")
        return 0
    key = os.environ.get("RESEND_API_KEY")
    if not key:
        log.info("RESEND_API_KEY puudub, jätan vahele")
        return 0
    if a.demo:
        return send_demo(key, a.demo.strip(), a.sent, m, subject, page, text)
    try:
        paying = paying_customers(settings)
    except stripe_billing.StripeError as e:
        # Stripe ei vasta: maksvatele ei saa kirja saata. Saadame ainult EMAIL_TO-le ja märgime töö vigaseks.
        log.error("Ei saanud Stripe'ist tellijaid lugeda: %s", e)
        paying, stripe_failed = {}, True
    else:
        stripe_failed = False
    to = recipients(settings, list(paying))
    tier_of = {k.lower(): v for k, v in paying.items()}
    mails = {"start": (subject, page, text), "pro": build(report, settings, tier="pro")}
    day = (report.get("stats", {}).get("date") or "")[:10]
    failed = 0
    for r in to:
        subject, page, text = mails[tier_of.get(r.lower(), "start")]
        try:
            res = send(key, m.get("from", "Carpik <hommik@carpik.eu>"), r, subject, page, text,
                       f"carpik-{day}-{r.lower()}", m.get("reply_to"))
            log.info("Saadetud: %s (%s)", r.split("@")[0][:2] + "…@" + r.split("@")[-1], res.get("id"))
        except urllib.error.HTTPError as e:
            failed += 1
            log.error("Ei saanud saata (%s): %s", e.code, e.read()[:300].decode(errors="replace"))
    return 1 if stripe_failed or (failed and failed == len(to)) else 0


if __name__ == "__main__":
    sys.exit(main())
