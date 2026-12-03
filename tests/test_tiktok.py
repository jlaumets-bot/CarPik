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
    bad = card(9, 9000, "BMW"); bad["accident"] = True
    assert [c["id"] for c in tiktok.pick([bad, card(2, 3000)], 1, 0, 800)] == [2]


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
