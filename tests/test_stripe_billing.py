import io
import json
import urllib.error

from autoscraper import config, mailer, stripe_billing as sb

OURS = {"price": {"id": "price_1", "metadata": {"plan": sb.TAG}}}
OTHER = {"price": {"id": "price_x", "metadata": {}}}


def sub(email, items):
    return {"id": "sub_" + email, "customer": {"email": email}, "items": {"data": items}}


def test_active_emails_only_our_plan_dedup(monkeypatch):
    pages = [{"data": [sub("A@x.ee", [OURS]), sub("b@y.ee", [OTHER])], "has_more": True},
             {"data": [sub("a@x.ee", [OURS]), sub("c@z.ee", [OTHER, OURS])], "has_more": False}]
    seen = []
    monkeypatch.setattr(sb, "call", lambda k, m, path, params=None, idem=None: seen.append(params) or pages.pop(0))
    assert sb.active_emails("k") == ["A@x.ee", "c@z.ee"]
    assert seen[0]["status"] == "active" and seen[1]["starting_after"] == "sub_b@y.ee"


def test_error_message_hides_key(monkeypatch):
    body = json.dumps({"error": {"message": "The provided key 'rk_live_...usS2' lacks permission"}}).encode()
    def boom(*a, **k):
        raise urllib.error.HTTPError("u", 403, "x", {}, io.BytesIO(body))
    monkeypatch.setattr(sb.urllib.request, "urlopen", boom)
    try:
        sb.call("k", "GET", "subscriptions")
    except sb.StripeError as e:
        assert "usS2" not in str(e) and "rk_live_***" in str(e)
    else:
        raise AssertionError


def test_flat_params():
    assert sb._flat({"line_items": [{"price": "p", "quantity": 1}], "x": {"on": True}}) == [
        ("line_items[0][price]", "p"), ("line_items[0][quantity]", "1"), ("x[on]", "true")]


def test_daily_mail_goes_to_paying_and_email_to(tmp_path, monkeypatch):
    rep = tmp_path / "r.json"
    rep.write_text(json.dumps({"stats": {"date": "2026-12-05"}, "cars": [{"make": "BMW", "model": "X5", "year": 2020,
        "km": 1, "fuel": "Diesel", "src": {"c": "DE"}, "buy": 1, "transport": 1, "reg": 1, "tax": 1, "prep": 1,
        "risk": 1, "landed": 1, "sale": 2, "vatCost": 0, "profit": 1, "margin": 0.1, "comps": 3}]}), encoding="utf-8")
    calls = []
    monkeypatch.setenv("RESEND_API_KEY", "k")
    monkeypatch.setenv("STRIPE_API_KEY", "s")
    monkeypatch.setenv("EMAIL_TO", "omanik@x.ee")
    monkeypatch.setattr(sb, "active_subscribers", lambda k, c=None: {"klient@firma.ee": "start", "Omanik@x.ee": "start"})
    monkeypatch.setattr(mailer, "send", lambda *a, **k: calls.append(a[2]) or {"id": "1"})
    assert mailer.main(["--report", str(rep)]) == 0
    assert calls == ["klient@firma.ee", "Omanik@x.ee"]   # sama aadress ainult üks kord


def test_stripe_down_sends_only_email_to_and_fails(tmp_path, monkeypatch):
    rep = tmp_path / "r.json"
    rep.write_text(json.dumps({"stats": {"date": "2026-12-05"}, "cars": [{"make": "BMW", "model": "X5", "year": 2020,
        "km": 1, "src": {"c": "DE"}, "buy": 1, "transport": 1, "reg": 1, "tax": 1, "prep": 1, "risk": 1,
        "landed": 1, "sale": 2, "vatCost": 0, "profit": 1, "margin": 0.1, "comps": 3}]}), encoding="utf-8")
    calls = []
    monkeypatch.setenv("RESEND_API_KEY", "k")
    monkeypatch.setenv("STRIPE_API_KEY", "s")
    monkeypatch.setenv("EMAIL_TO", "omanik@x.ee")
    def down(k, c=None):
        raise sb.StripeError("403")
    monkeypatch.setattr(sb, "active_subscribers", down)
    monkeypatch.setattr(mailer, "send", lambda *a, **k: calls.append(a[2]) or {"id": "1"})
    assert mailer.main(["--report", str(rep)]) == 1
    assert calls == ["omanik@x.ee"]


def test_demo_ends_with_payment_link():
    s = config.load_settings()
    rep = {"stats": {"date": "2026-12-05"}, "cars": []}
    _, page, text = mailer.build(rep, s, demo=True)
    url = s["stripe"]["payment_link_url"]
    assert url.startswith("https://buy.stripe.com/")
    assert url in page and url in text and "Tahad sellist nimekirja igal hommikul?" in page and "99 €" in page


PRO = {"price": {"id": "price_2", "unit_amount": 19900, "metadata": {"plan": sb.TAG, "tier": "pro"}}}


def test_active_subscribers_tier(monkeypatch):
    pages = [{"data": [sub("a@x.ee", [OURS]), sub("p@y.ee", [PRO]), sub("A@x.ee", [PRO]), sub("o@z.ee", [OTHER])],
              "has_more": False}]
    monkeypatch.setattr(sb, "call", lambda *a, **k: pages.pop(0))
    assert sb.active_subscribers("k") == {"a@x.ee": "pro", "p@y.ee": "pro"}


def _car(i):
    return {"make": "BMW", "model": f"X{i}", "year": 2020, "km": 1, "fuel": "Diesel", "src": {"c": "DE"}, "buy": 1,
            "transport": 1, "reg": 1, "tax": 1, "prep": 1, "risk": 1, "landed": 1, "sale": 2, "vatCost": 0,
            "profit": 1, "margin": 0.1, "comps": 3}


def test_pro_gets_30_cars_start_gets_10(tmp_path, monkeypatch):
    rep = tmp_path / "r.json"
    rep.write_text(json.dumps({"stats": {"date": "2026-12-05"}, "cars": [_car(i) for i in range(40)]}), encoding="utf-8")
    sent = {}
    monkeypatch.setenv("RESEND_API_KEY", "k")
    monkeypatch.setenv("STRIPE_API_KEY", "s")
    monkeypatch.setenv("EMAIL_TO", "omanik@x.ee")
    monkeypatch.setattr(sb, "active_subscribers", lambda k, c=None: {"start@firma.ee": "start", "pro@firma.ee": "pro"})
    monkeypatch.setattr(mailer, "send", lambda *a, **k: sent.update({a[2]: a[4]}) or {"id": "1"})
    assert mailer.main(["--report", str(rep)]) == 0
    assert set(sent) == {"start@firma.ee", "pro@firma.ee", "omanik@x.ee"}
    assert sent["pro@firma.ee"].count("Ostuhind") == 30
    assert sent["start@firma.ee"].count("Ostuhind") == 10
    assert sent["omanik@x.ee"].count("Ostuhind") == 10


def test_settings_have_pro_plan():
    s = config.load_settings()
    plans = sb.plans(s)
    assert plans["start"]["amount_cents"] == 9900 and plans["pro"]["amount_cents"] == 19900
    assert plans["pro"]["success_url"] == plans["start"]["success_url"]
    assert s["email"]["max_cars"] == 10 and s["email"]["pro_max_cars"] == 30


def test_setup_creates_pro_price_and_link(monkeypatch):
    s = config.load_settings()
    created = []
    def fake(key, method, path, params=None, idem=None):
        if method == "GET":
            if path == "products":
                return {"data": [{"id": "prod_1", "active": True, "metadata": {"plan": sb.TAG},
                                  "name": s["stripe"]["product_name"], "description": "vana: autod Euroopast"}]}
            if path == "prices":
                return {"data": [{"id": "price_s", "unit_amount": 9900, "currency": "eur", "recurring": {"interval": "month"}}]}
            if path == "payment_links":
                return {"data": [{"id": "plink_s", "url": "https://buy.stripe.com/s", "active": True,
                                  "metadata": {"plan": sb.TAG},
                                  "after_completion": {"redirect": {"url": "https://carpik.eu/?tellitud=1"}}}]}
            if path.endswith("/line_items"):
                return {"data": [{"price": {"id": "price_s"}}]}
        created.append((path, params))
        return {"id": path + "_new", "url": "https://buy.stripe.com/pro"}
    monkeypatch.setattr(sb, "call", fake)
    r = sb.setup("k", s)
    assert r["start_url"] == "https://buy.stripe.com/s" and r["pro_url"] == "https://buy.stripe.com/pro"
    assert [c[0] for c in created] == ["products/prod_1", "prices", "payment_links"]
    assert "Euroopast" not in created[0][1]["description"]
    assert created[1][1]["unit_amount"] == 19900 and created[1][1]["metadata"]["tier"] == "pro"
    assert created[2][1]["after_completion"]["redirect"]["url"] == "https://carpik.eu/?tellitud=1"
