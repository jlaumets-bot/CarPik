"""Ajastab tänased TikToki videod Zernio kaudu AVALIKULT postitamiseks, päeva peale jagatult.

Jörgeni otsus 04.12.2026: "videod sa ise teed ja postitad automaatselt". Kinnitust ei küsita.
Kellaajad: settings.yaml tiktok.post_times (Tallinna aeg). Video nr 1 läheb esimesele kellaajale jne.
Käivitub ainult siis, kui GitHubi secret ZERNIO_API_KEY on olemas.

  python -m autoscraper.zernio --dir tiktok-out/2026-12-05 --raw-base https://raw.githubusercontent.com/<repo>/tiktok-videod

Zernio API: https://docs.zernio.com/platforms/tiktok (POST /v1/posts, scheduledFor + timezone).
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import urllib.request
from datetime import date
from pathlib import Path

from .config import load_settings

API = "https://zernio.com/api/v1"
TZ = "Europe/Tallinn"
log = logging.getLogger(__name__)


def call(method: str, path: str, key: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(API + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read() or b"{}")


def tiktok_account(key: str) -> str:
    accounts = call("GET", "/accounts", key).get("accounts", [])
    tik = [a for a in accounts if a.get("platform") == "tiktok" and a.get("isActive", True)]
    if not tik:
        raise SystemExit("Zernios pole ühendatud TikToki kontot")
    return tik[0]["_id"]


def post_body(caption: str, video_url: str, account_id: str, when: str) -> dict:
    """when: kohalik aeg kujul 2026-12-05T10:00:00 (Tallinna aeg, vt TZ)."""
    return {
        "content": caption[:2200],
        "mediaItems": [{"type": "video", "url": video_url}],
        "platforms": [{"platform": "tiktok", "accountId": account_id}],
        "scheduledFor": when,
        "timezone": TZ,
        "tiktokSettings": {
            "privacy_level": "PUBLIC_TO_EVERYONE",
            "allow_comment": True,
            "allow_duet": False,
            "allow_stitch": False,
            "videoCoverTimestampMs": 1200,      # kaanepilt = auto foto (video esimesed 2,8 s)
            "content_preview_confirmed": True,
            "express_consent_given": True,
        },
    }


def slots(day: str, times: list[str]) -> list[str]:
    return [f"{day}T{t}:00" for t in times]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, required=True, help="päeva kaust (mp4 + txt)")
    ap.add_argument("--raw-base", required=True, help="avalik URL, kust Zernio video alla laeb")
    ap.add_argument("--day", default=None, help="postituspäev YYYY-MM-DD (vaikimisi kausta nimi või täna)")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    key = os.environ.get("ZERNIO_API_KEY")
    if not key:
        log.info("ZERNIO_API_KEY puudub, jätan vahele")
        return 0
    videos = sorted(a.dir.glob("*.mp4"))
    if not videos:
        log.info("Täna videot pole")
        return 0
    videos.sort(key=lambda p: int(p.name.split("-", 1)[0]) if p.name.split("-", 1)[0].isdigit() else 999)
    day = a.day or (a.dir.name if len(a.dir.name) == 10 else date.today().isoformat())
    times = slots(day, load_settings()["tiktok"]["post_times"])
    if len(videos) > len(times):
        log.warning("%d videot, aga ainult %d kellaaega: ülejäänud jäävad postitamata", len(videos), len(times))
    account = tiktok_account(key)
    for mp4, when in zip(videos, times):
        caption = mp4.with_suffix(".txt").read_text(encoding="utf-8")
        url = f"{a.raw_base.rstrip('/')}/{a.dir.name}/{mp4.name}"
        res = call("POST", "/posts", key, post_body(caption, url, account, when))
        log.info("Ajastatud %s %s: %s (%s)", when, TZ, mp4.name, res.get("_id") or res.get("post", {}).get("_id"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
