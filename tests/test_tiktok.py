from autoscraper import tiktok


def card(i, profit, make="Volvo", conf="medium", vat=True):
    return {"id": i, "make": make, "model": "XC60 AWD", "year": 2022, "km": 85400, "fuel": "Diesel",
            "src": {"c": "SE", "km": 420}, "buy": 28327, "buyGross": 35409, "transport": 540, "reg": 1668,
            "tax": 31, "prep": 350, "risk": 567, "vatCost": 7972, "sale": 41190, "profit": profit,
            "comps": 7, "compPrices": [41900, 44200], "conf": conf, "vat": vat, "estimated": True}


def test_pick_holds_back_top_and_diversifies():
    cards = [card(1, 5000, "BMW"), card(2, 4000, "Volvo"), card(3, 3000, "Volvo"), card(4, 2000, "Audi")]
    assert [c["id"] for c in tiktok.pick(cards, 2, 0, 800)] == [1, 2]
    assert [c["id"] for c in tiktok.pick(cards, 2, 1, 800)] == [2, 4]   # sama mark ei kordu


def test_pick_prefers_confident_estimates():
    cards = [card(1, 5000, "BMW", conf="low"), card(2, 3000, "Audi")]
    assert [c["id"] for c in tiktok.pick(cards, 1, 0, 800)] == [2]


def test_clip_numbers_add_up():
    c = tiktok.to_clip(card(1, 1735))
    assert c.sale - c.costs_total == c.profit          # ekraanil olev arvutus klapib
    assert c.buy % 100 == 0 and c.sale % 100 == 0
    assert c.country_from == "Rootsist"


def test_caption_marks_example():
    text = tiktok.caption(tiktok.to_clip(card(1, 1735)))
    assert "Hinnang" in text and "Link profiilis" in text


def test_short_model_and_accident_filter():
    assert tiktok.short_model("X5 xDrive 30 d M Pano Memory AHK") == "X5 xDrive"
    assert tiktok.short_model("Kodiaq 2.0 TD 110 kW") == "Kodiaq"
    bad = card(9, 9000, "BMW"); bad["accident"] = False          # accident = accident_free (report.py)
    good = card(2, 3000); good["accident"] = True
    assert [c["id"] for c in tiktok.pick([bad, good], 1, 0, 800)] == [2]


def test_fetch_photo_rejects_non_image(tmp_path, monkeypatch):
    import io
    import urllib.request
    from autoscraper import tiktok

    class R(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): pass
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: R(b"<html>" * 2000))
    assert tiktok.fetch_photo("https://x/y.jpg", tmp_path / "f.jpg") is False
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: R(b"\xff\xd8\xff" + b"0" * 6000))
    assert tiktok.fetch_photo("https://x/y.jpg", tmp_path / "f.jpg") is True


def test_pick_skips_used_but_keeps_hold_back():
    from autoscraper.tiktok import pick
    cars = [{"id": str(i), "make": f"M{i}", "profit": 5000 - i * 100, "conf": "high"} for i in range(5)]
    assert [c["id"] for c in pick(cars, 1, 1, 800, {"1"})] == ["2"]
    assert [c["id"] for c in pick(cars, 1, 0, 800, {"0"})] == ["1"]


def test_run_records_used_ids(tmp_path, monkeypatch):
    import json
    from datetime import date
    from autoscraper import tiktok
    cars = [{"id": f"x{i}", "make": f"M{i}", "model": "A", "year": 2020, "km": 1, "fuel": "diesel",
             "src": {"c": "DE", "km": 1600}, "vat": False, "buy": 10000, "buyGross": 10000, "transport": 900,
             "reg": 300, "tax": 100, "prep": 300, "risk": 300, "vatCost": 500, "sale": 16000, "profit": 4000 - i,
             "conf": "high"} for i in range(3)]
    rep = tmp_path / "r.json"
    rep.write_text(json.dumps({"cars": cars, "stats": {}}))
    used = tmp_path / "used.txt"
    used.write_text("x0\n")
    monkeypatch.setattr(tiktok, "render", lambda *a, **k: None)
    made = tiktok.run(tmp_path, date(2026, 12, 4), 1, 0, 800, 30, report_path=rep, listing_photos=False, used_file=used)
    assert len(made) == 1 and "m1" in made[0].name
    assert used.read_text().split() == ["x0", "x1"]


def test_only_cars_with_real_listing_photo(tmp_path, monkeypatch):
    import json
    from datetime import date
    from autoscraper import tiktok
    base = {"model": "A", "year": 2020, "km": 1, "fuel": "diesel", "src": {"c": "DE", "km": 1600}, "vat": False,
            "buy": 10000, "buyGross": 10000, "transport": 900, "reg": 300, "tax": 100, "prep": 300, "risk": 300,
            "vatCost": 500, "sale": 16000, "conf": "high"}
    cars = [dict(base, id="nophoto", make="M0", profit=5000),
            dict(base, id="broken", make="M1", profit=4000, img="https://x/broken.jpg"),
            dict(base, id="ok", make="M2", profit=3000, img="https://x/good.jpg")]
    rep = tmp_path / "r.json"
    rep.write_text(json.dumps({"cars": cars, "stats": {}}))
    used = tmp_path / "used.txt"
    shown = []
    monkeypatch.setattr(tiktok, "fetch_photo", lambda url, dest: "good" in url and (dest.write_bytes(b"j") or True))
    monkeypatch.setattr(tiktok, "render", lambda clip, *a, **k: shown.append(clip.photo))
    made = tiktok.run(tmp_path, date(2026, 12, 5), 1, 0, 800, 30, report_path=rep, used_file=used)
    assert len(made) == 1 and made[0].name.startswith("1-m2")
    assert shown[0].endswith("-foto.jpg")
    assert used.read_text().split() == ["ok"]


def test_no_video_when_no_listing_photo(tmp_path, monkeypatch):
    import json
    from datetime import date
    from autoscraper import tiktok
    cars = [{"id": "x", "make": "M", "model": "A", "year": 2020, "km": 1, "fuel": "diesel",
             "src": {"c": "DE", "km": 1}, "vat": False, "buy": 1, "buyGross": 1, "transport": 1, "reg": 1, "tax": 1,
             "prep": 1, "risk": 1, "vatCost": 1, "sale": 9000, "profit": 5000, "conf": "high"}]
    rep = tmp_path / "r.json"
    rep.write_text(json.dumps({"cars": cars, "stats": {}}))
    monkeypatch.setattr(tiktok, "render", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no render")))
    assert tiktok.run(tmp_path, date(2026, 12, 5), 1, 0, 800, 30, report_path=rep) == []


def test_mobile_de_photo_url_gets_size_rule():
    from autoscraper.normalize import photo_url
    raw = "https://m.mobile.de/yams-proxy/img.classistatic.de/api/v1/mo-prod/images/0d/0dba9af7-a23c"
    assert photo_url(raw) == "https://img.classistatic.de/api/v1/mo-prod/images/0d/0dba9af7-a23c?rule=mo-1024.jpg"
    ok = "https://img.classistatic.de/api/v1/mo-prod/images/0d/x?rule=mo-640.jpg"
    assert photo_url(ok) == ok
    assert photo_url("https://example.com/a.jpg") == "https://example.com/a.jpg"
    assert photo_url(None) is None
