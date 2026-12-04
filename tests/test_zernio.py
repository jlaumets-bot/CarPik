from autoscraper import zernio


def test_draft_body_never_publishes_directly():
    b = zernio.draft_body("x" * 3000, "https://h/v.mp4", "acc1")
    assert b["tiktokSettings"]["draft"] is True
    assert len(b["content"]) == 2200
    assert b["platforms"] == [{"platform": "tiktok", "accountId": "acc1"}]
    assert b["mediaItems"][0]["url"] == "https://h/v.mp4"


def test_skips_without_key(tmp_path, monkeypatch):
    monkeypatch.delenv("ZERNIO_API_KEY", raising=False)
    assert zernio.main(["--dir", str(tmp_path), "--raw-base", "https://h"]) == 0


def test_sends_each_video(tmp_path, monkeypatch):
    (tmp_path / "1-bmw.mp4").write_bytes(b"0")
    (tmp_path / "1-bmw.txt").write_text("tekst", encoding="utf-8")
    calls = []

    def fake(method, path, key, body=None):
        calls.append((method, path, body))
        return {"accounts": [{"_id": "a1", "platform": "tiktok"}]} if path == "/accounts" else {"_id": "p1"}
    monkeypatch.setenv("ZERNIO_API_KEY", "k")
    monkeypatch.setattr(zernio, "call", fake)
    zernio.main(["--dir", str(tmp_path), "--raw-base", "https://raw/x/"])
    post = calls[1][2]
    assert post["mediaItems"][0]["url"] == f"https://raw/x/{tmp_path.name}/1-bmw.mp4"
    assert post["content"] == "tekst" and post["tiktokSettings"]["draft"] is True
