from autoscraper import zernio


def test_post_body_is_scheduled_public():
    b = zernio.post_body("x" * 3000, "https://h/v.mp4", "acc1", "2026-12-05T10:00:00")
    assert "draft" not in b["tiktokSettings"] and "publishNow" not in b
    assert b["scheduledFor"] == "2026-12-05T10:00:00" and b["timezone"] == "Europe/Tallinn"
    assert len(b["content"]) == 2200
    assert b["platforms"] == [{"platform": "tiktok", "accountId": "acc1"}]
    assert b["mediaItems"][0]["url"] == "https://h/v.mp4"


def test_skips_without_key(tmp_path, monkeypatch):
    monkeypatch.delenv("ZERNIO_API_KEY", raising=False)
    assert zernio.main(["--dir", str(tmp_path), "--raw-base", "https://h"]) == 0


def test_schedules_videos_in_order(tmp_path, monkeypatch):
    d = tmp_path / "2026-12-05"
    d.mkdir()
    for n in (10, 2, 1):
        (d / f"{n}-bmw.mp4").write_bytes(b"0")
        (d / f"{n}-bmw.txt").write_text(f"tekst{n}", encoding="utf-8")
    calls = []

    def fake(method, path, key, body=None):
        calls.append((method, path, body))
        return {"accounts": [{"_id": "a1", "platform": "tiktok"}]} if path == "/accounts" else {"_id": "p1"}
    monkeypatch.setenv("ZERNIO_API_KEY", "k")
    monkeypatch.setattr(zernio, "call", fake)
    zernio.main(["--dir", str(d), "--raw-base", "https://raw/x/"])
    posts = [c[2] for c in calls[1:]]
    assert [p["content"] for p in posts] == ["tekst1", "tekst2", "tekst10"]
    assert posts[0]["scheduledFor"] == "2026-12-05T08:00:00"
    assert posts[1]["scheduledFor"] == "2026-12-05T10:00:00"
    assert posts[0]["mediaItems"][0]["url"] == "https://raw/x/2026-12-05/1-bmw.mp4"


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
    assert post["content"] == "tekst" and "draft" not in post["tiktokSettings"]
