import json
from pathlib import Path

from autoscraper.__main__ import main
from autoscraper.normalize import normalize

FIX = Path(__file__).parent / "fixtures"


def test_normalize_blocket_sek():
    rec = json.loads((FIX / "blocket.json").read_text())[0]
    n = normalize("blocket", "Blocket", "SE", rec, "SEK", {"SEK": 0.087})
    assert n["price_eur"] == round(rec["price"] * 0.087, 2)
    assert n["gearbox"] == "auto" and n["country"] == "SE"


def test_full_dry_run(tmp_path):
    main(["run", "--fixtures", str(FIX), "--db", str(tmp_path / "t.db"), "--today", "2026-12-02"])
    data = json.loads((Path(__file__).parent.parent / "site" / "report.json").read_text())
    assert data["cars"], "ostunimekiri on tühi"
    c = data["cars"][0]
    for k in ("buy", "transport", "reg", "tax", "prep", "landed", "sale", "profit", "conf", "src", "url"):
        assert k in c
    assert c["landed"] == c["buy"] + c["transport"] + c["reg"] + c["tax"] + c["prep"] + c["risk"] or abs(
        c["landed"] - (c["buy"] + c["transport"] + c["reg"] + c["tax"] + c["prep"] + c["risk"])) <= 2
    assert c["profit"] == c["sale"] - c["vatCost"] - c["landed"]
