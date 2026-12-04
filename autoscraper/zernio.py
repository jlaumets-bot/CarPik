"""Saadab tänase TikToki video Zernio kaudu Carpiku TikToki MUSTANDITESSE (inbox).

Midagi ei muutu avalikuks: Jörgen avab TikToki, vaatab video üle ja vajutab ise "Postita".
Käivitub ainult siis, kui GitHubi secret ZERNIO_API_KEY on olemas.

  python -m autoscraper.zernio --dir tiktok-out/2026-12-05 --raw-base https://raw.githubusercontent.com/<repo>/tiktok-videod

Zernio API: https://docs.zernio.com/platforms/tiktok (POST /v1/posts, tiktokSettings.draft=true).
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import urllib.request
from pathlib import Path

API = "https://zernio.com/api/v1"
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


def draft_body(caption: str, video_url: str, account_id: str) -> dict:
    return {
        "content": caption[:2200],
        "mediaItems": [{"type": "video", "url": video_url}],
        "platforms": [{"platform": "tiktok", "accountId": account_id}],
        "publishNow": True,
        "tiktokSettings": {
            "draft": True,                      # ainult mustandisse, mitte avalikuks
            "privacy_level": "PUBLIC_TO_EVERYONE",
            "allow_comment": True,
            "allow_duet": False,
            "allow_stitch": False,
            "content_preview_confirmed": True,
            "express_consent_given": True,
        },
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, required=True, help="päeva kaust (mp4 + txt)")
    ap.add_argument("--raw-base", required=True, help="avalik URL, kust Zernio video alla laeb")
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
    account = tiktok_account(key)
    for mp4 in videos:
        caption = mp4.with_suffix(".txt").read_text(encoding="utf-8")
        url = f"{a.raw_base.rstrip('/')}/{a.dir.name}/{mp4.name}"
        res = call("POST", "/posts", key, draft_body(caption, url, account))
        log.info("Saadetud TikToki mustanditesse: %s (%s)", mp4.name, res.get("_id") or res.get("post", {}).get("_id"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
