"""Stripe: Carpiku igahommikuse ostunimekirja tellimus.

  python -m autoscraper.stripe_billing setup      # loob toote ning Start (99 €) ja Pro (199 €) hinnad ja maksmise lingid (kordamisel ei loo uut)
  python -m autoscraper.stripe_billing count      # mitu aktiivset tellijat on (aadresse ei prindi)

Võti: keskkonnamuutuja STRIPE_API_KEY (GitHubi secret, piiratud live-võti). Võtit ei prindita kunagi.
Aktiivsed tellijad loetakse Stripe'ist igal hommikul; kliendiandmeid koodis ega repos ei hoita.
Stripe API: https://docs.stripe.com/api
"""
from __future__ import annotations

import json
import logging
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

from . import config

API = "https://api.stripe.com/v1/"
TAG = "carpik_daily"          # metadata[plan], millega meie toode, hind ja link üles leitakse
log = logging.getLogger(__name__)


class StripeError(RuntimeError):
    pass


def _flat(d: dict, prefix: str = "") -> list[tuple[str, str]]:
    """{'a': {'b': 1}} -> [('a[b]', '1')], nagu Stripe vormiparameetrid ootavad."""
    out = []
    for k, v in d.items():
        key = f"{prefix}[{k}]" if prefix else k
        if isinstance(v, dict):
            out += _flat(v, key)
        elif isinstance(v, list):
            for i, x in enumerate(v):
                out += _flat(x, f"{key}[{i}]") if isinstance(x, dict) else [(f"{key}[{i}]", str(x))]
        elif isinstance(v, bool):
            out.append((key, "true" if v else "false"))
        elif v is not None:
            out.append((key, str(v)))
    return out


def call(key: str, method: str, path: str, params: dict | None = None, idem: str | None = None) -> dict:
    data = urllib.parse.urlencode(_flat(params or {}))
    url = API + path
    body = None
    if method == "GET":
        url += ("?" + data) if data else ""
    else:
        body = data.encode()
    headers = {"Authorization": f"Bearer {key}", "User-Agent": "carpik-billing"}
    if idem:
        headers["Idempotency-Key"] = idem
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        err = json.loads(e.read() or b"{}").get("error", {})
        msg = re.sub(r"\b(rk|sk|pk)_(live|test)_\S+", r"\1_\2_***", err.get("message", ""))   # võtit ei logi
        raise StripeError(f"Stripe {e.code} {path}: {msg}") from None


def _list(key: str, path: str, params: dict | None = None):
    params = dict(params or {}, limit=100)
    while True:
        page = call(key, "GET", path, params)
        yield from page.get("data", [])
        if not page.get("has_more") or not page.get("data"):
            return
        params["starting_after"] = page["data"][-1]["id"]


def _ours(obj: dict) -> bool:
    return (obj.get("metadata") or {}).get("plan") == TAG and obj.get("active", True)


def plans(s: dict) -> dict[str, dict]:
    """{'start': {...}, 'pro': {...}}: Pro võtab puuduvad väljad (valuuta, intervall, success_url) Startist."""
    p = s["stripe"]
    base = {k: v for k, v in p.items() if k != "pro"}
    out = {"start": base}
    if p.get("pro"):
        out["pro"] = dict(base, **p["pro"])
    return out


def setup(key: str, s: dict) -> dict:
    """Leiab või loob toote ning iga paketi (Start, Pro) hinna ja maksmise lingi.
    Tagastab id-d ja lingi URL-id, nt {'product': ..., 'start_url': ..., 'pro_url': ...}."""
    p = s["stripe"]
    product = next((x for x in _list(key, "products", {"active": True}) if _ours(x)), None)
    if not product:
        product = call(key, "POST", "products", {
            "name": p["product_name"], "description": p["product_description"],
            "metadata": {"plan": TAG}}, idem=f"{TAG}-product-v1")
        log.info("Toode loodud: %s", product["id"])
    elif product.get("description") != p["product_description"] or product.get("name") != p["product_name"]:
        product = call(key, "POST", f"products/{product['id']}", {
            "name": p["product_name"], "description": p["product_description"]})
        log.info("Toote nimi ja kirjeldus uuendatud: %s", product["id"])
    out = {"product": product["id"]}
    for tier, cfg in plans(s).items():
        price, link = _price_and_link(key, product["id"], cfg, tier)
        out[f"{tier}_price"] = price["id"]
        out[f"{tier}_payment_link"] = link["id"]
        out[f"{tier}_url"] = link["url"]
    return out


def _price_and_link(key: str, product: str, p: dict, tier: str) -> tuple[dict, dict]:
    meta = {"plan": TAG} if tier == "start" else {"plan": TAG, "tier": tier}
    price = next((x for x in _list(key, "prices", {"product": product, "active": True})
                  if x.get("unit_amount") == p["amount_cents"] and x.get("currency") == p["currency"]
                  and (x.get("recurring") or {}).get("interval") == p["interval"]), None)
    if not price:
        price = call(key, "POST", "prices", {
            "product": product, "currency": p["currency"], "unit_amount": p["amount_cents"],
            "recurring": {"interval": p["interval"]}, "nickname": p["price_nickname"],
            "metadata": meta}, idem=f"{TAG}-price-{p['amount_cents']}-{p['interval']}-v1")
        log.info("Hind loodud (%s): %s", tier, price["id"])
    link = next((x for x in _list(key, "payment_links", {"active": True}) if _ours(x)
                 and x.get("after_completion", {}).get("redirect", {}).get("url") == p["success_url"]
                 and _link_price(key, x) == price["id"]), None)
    if not link:
        link = call(key, "POST", "payment_links", {
            "line_items": [{"price": price["id"], "quantity": 1}],
            "after_completion": {"type": "redirect", "redirect": {"url": p["success_url"]}},
            "billing_address_collection": "required",
            "tax_id_collection": {"enabled": True},
            "phone_number_collection": {"enabled": True},
            "allow_promotion_codes": True,
            "metadata": meta}, idem=f"{TAG}-link-{price['id']}-v1")
        log.info("Maksmise link loodud (%s): %s", tier, link["id"])
    return price, link


def _link_price(key: str, link: dict) -> str | None:
    items = call(key, "GET", f"payment_links/{link['id']}/line_items").get("data", [])
    return items[0]["price"]["id"] if items else None


def active_subscribers(key: str, pro_cents: int | None = None) -> dict[str, str]:
    """{e-post: 'start'|'pro'} kõigile aktiivse Carpiku tellimusega klientidele.
    Pro = hinna metadata tier=pro (või summa pro_cents). Kui kliendil on mõlemad, siis Pro."""
    out: dict[str, str] = {}
    seen: dict[str, str] = {}
    for sub in _list(key, "subscriptions", {"status": "active", "expand": ["data.customer"]}):
        items = [i.get("price") or {} for i in (sub.get("items") or {}).get("data", [])]
        ours = [pr for pr in items if _ours_price(pr)]
        if not ours:
            continue
        tier = "pro" if any((pr.get("metadata") or {}).get("tier") == "pro"
                            or (pro_cents and pr.get("unit_amount") == pro_cents) for pr in ours) else "start"
        cust = sub.get("customer")
        email = ((cust.get("email") if isinstance(cust, dict) else None) or "").strip()
        if "@" not in email:
            continue
        low = email.lower()
        if low not in seen:
            seen[low] = email
            out[email] = tier
        elif tier == "pro":
            out[seen[low]] = "pro"
    return out


def active_emails(key: str) -> list[str]:
    """Kõigi aktiivse Carpiku tellimusega klientide e-postid (ilma kordusteta)."""
    return list(active_subscribers(key))


def _ours_price(price: dict) -> bool:
    return (price.get("metadata") or {}).get("plan") == TAG


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    cmd = (argv if argv is not None else sys.argv[1:] or ["count"])[0]
    key = os.environ.get("STRIPE_API_KEY")
    if not key:
        log.error("STRIPE_API_KEY puudub")
        return 1
    s = config.load_settings()
    try:
        if cmd == "setup":
            r = setup(key, s)
            for k, v in r.items():
                print(f"{k}: {v}")
            summary = os.environ.get("GITHUB_STEP_SUMMARY")
            if summary:
                with open(summary, "a") as f:
                    f.write("### Carpik Stripe\n\n" + "\n".join(f"- {k}: `{v}`" for k, v in r.items()) + "\n")
        elif cmd == "count":
            subs = active_subscribers(key, plans(s).get("pro", {}).get("amount_cents"))
            pro = sum(1 for t in subs.values() if t == "pro")
            print(f"Aktiivseid tellijaid: {len(subs)} (Start {len(subs) - pro}, Pro {pro})")
        else:
            log.error("Tundmatu käsk: %s", cmd)
            return 1
    except StripeError as e:
        log.error("%s", e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
