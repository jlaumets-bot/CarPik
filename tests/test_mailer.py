import json

from autoscraper import config, mailer

CAR = {"make": "BMW", "model": "X5 xDrive30d", "fuel": "Diesel", "year": 2020, "km": 98000,
       "src": {"c": "DE", "site": "mobile.de"}, "buy": 30000, "transport": 690, "reg": 1200, "tax": 40,
       "prep": 350, "risk": 600, "landed": 32880, "sale": 41000, "vatCost": 1600, "profit": 6520,
       "margin": 0.198, "comps": 7, "vat": False, "estimated": True, "url": "https://x/1", "img": "https://x/1.jpg"}
REPORT = {"generated": "2026-12-05T02:30+00:00", "stats": {"date": "2026-12-05"}, "cars": [CAR]}


def test_build_has_real_numbers_and_link():
    s = config.load_settings()
    subject, page, text = mailer.build(REPORT, s)
    assert subject == "Carpik 5. detsember: 1 autot, parim kasum ~6 520 €"
    assert "32 880 €" in page and "https://x/1" in page and "(hinnang)" in page
    assert "Kasum ~6 520 €" in page and "https://x/1" in text


def test_html_is_escaped():
    car = {**CAR, "model": "<script>"}
    _, page, _ = mailer.build({**REPORT, "cars": [car]}, config.load_settings())
    assert "<script>" not in page


def test_recipients_from_secret_dedup(monkeypatch):
    monkeypatch.setenv("EMAIL_TO", "a@x.ee, A@x.ee,,b@y.ee,bad")
    assert mailer.recipients({}) == ["a@x.ee", "b@y.ee"]
    monkeypatch.delenv("EMAIL_TO")
    assert mailer.recipients({"email": {"to": ["t@g.com"]}}) == ["t@g.com"]


def test_sends_one_mail_per_recipient(tmp_path, monkeypatch):
    rep = tmp_path / "r.json"
    rep.write_text(json.dumps(REPORT), encoding="utf-8")
    calls = []
    monkeypatch.setenv("RESEND_API_KEY", "k")
    monkeypatch.setenv("EMAIL_TO", "a@x.ee,b@y.ee")
    monkeypatch.setattr(mailer, "send", lambda *a, **k: calls.append(a) or {"id": "1"})
    assert mailer.main(["--report", str(rep)]) == 0
    assert [c[2] for c in calls] == ["a@x.ee", "b@y.ee"]
    assert calls[0][6] == "carpik-2026-12-05-a@x.ee"


def test_skips_empty_and_without_key(tmp_path, monkeypatch):
    rep = tmp_path / "r.json"
    rep.write_text(json.dumps({**REPORT, "cars": []}), encoding="utf-8")
    monkeypatch.setattr(mailer, "send", lambda *a, **k: (_ for _ in ()).throw(AssertionError))
    monkeypatch.setenv("RESEND_API_KEY", "k")
    assert mailer.main(["--report", str(rep)]) == 0
    rep.write_text(json.dumps(REPORT), encoding="utf-8")
    monkeypatch.delenv("RESEND_API_KEY")
    assert mailer.main(["--report", str(rep)]) == 0


def test_demo_has_max_5_cars_and_offer():
    rep = {**REPORT, "cars": [dict(CAR, url=f"https://x/{i}") for i in range(8)]}
    subject, page, text = mailer.build(rep, config.load_settings(), demo=True)
    assert subject == "Carpik demo: 5 EL-i autot, mida Eestis kasumiga edasi müüa"
    assert page.count("Ava kuulutus") == 5 and "igal hommikul" in page
    assert "stopp" not in page


def test_demo_only_once_per_address(tmp_path, monkeypatch):
    rep = tmp_path / "r.json"
    rep.write_text(json.dumps(REPORT), encoding="utf-8")
    sent = tmp_path / "sent.txt"
    calls = []
    monkeypatch.setenv("RESEND_API_KEY", "k")
    monkeypatch.setattr(mailer, "send", lambda *a, **k: calls.append(a) or {"id": "1"})
    for addr in ["Uus@Firma.ee", "uus@firma.ee "]:
        assert mailer.main(["--report", str(rep), "--demo", addr, "--sent", str(sent)]) == 0
    assert len(calls) == 1 and calls[0][2] == "Uus@Firma.ee"
    assert "uus@firma.ee" not in sent.read_text()          # ainult räsi, mitte aadress
