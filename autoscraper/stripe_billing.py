"""Stripe: Carpiku igahommikuse ostunimekirja tellimus.

  python -m autoscraper.stripe_billing setup      # loob toote, 99 €/kuu hinna ja maksmise lingi (kordamisel ei loo uut)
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


def setup(key: str, s: dict) -> dict:
    """Leiab või loob toote, hinna ja maksmise lingi. Tagastab nende id-d ja lingi URL-i."""
    p = s["stripe"]
    product = next((x for x in _list(key, "products", {"active": True}) if _ours(x)), None)
    if not product:
        product = call(key, "POST", "products", {
            "name": p["product_name"], "description": p["product_description"],
            "metadata": {"plan": TAG}}, idem=f"{TAG}-product-v1")
        log.info("Toode loodud: %s", product["id"])
    price = next((x for x in _list(key, "prices", {"product": product["id"], "active": True})
                  if x.get("unit_amount") == p["amount_cents"] and x.get("currency") == p["currency"]
                  and (x.get("recurring") or {}).get("interval") == p["interval"]), None)
    if not price:
        price = call(key, "POST", "prices", {
            "product": product["id"], "currency": p["currency"], "unit_amount": p["amount_cents"],
            "recurring": {"interval": p["interval"]}, "nickname": p["price_nickname"],
            "metadata": {"plan": TAG}}, idem=f"{TAG}-price-{p['amount_cents']}-{p['interval']}-v1")
        log.info("Hind loodud: %s", price["id"])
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
            "metadata": {"plan": TAG}}, idem=f"{TAG}-link-{price['id']}-v1")
        log.info("Maksmise link loodud: %s", link["id"])
    return {"product": product["id"], "price": price["id"], "payment_link": link["id"], "url": link["url"]}


def _link_price(key: str, link: dict) -> str | None:
    items = call(key, "GET", f"payment_links/{link['id']}/line_items").get("data", [])
    return items[0]["price"]["id"] if items else None


def active_emails(key: str) -> list[str]:
    """Kõigi aktiivse Carpiku tellimusega klientide e-postid (ilma kordusteta)."""
    seen, out = set(), []
    for sub in _list(key, "subscriptions", {"status": "active", "expand": ["data.customer"]}):
        items = (sub.get("items") or {}).get("data", [])
        if not any(_ours_price(i.get("price") or {}) for i in items):
            continue
        cust = sub.get("customer")
        email = (cust.get("email") if isinstance(cust, dict) else None) or ""
        email = email.strip()
        if "@" in email and email.lower() not in seen:
            seen.add(email.lower())
            out.append(email)
    return out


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
            print(f"Aktiivseid tellijaid: {len(active_emails(key))}")
        else:
            log.error("Tundmatu käsk: %s", cmd)
            return 1
    except StripeError as e:
        log.error("%s", e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
