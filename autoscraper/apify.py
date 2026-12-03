"""Väike Apify REST API klient (ilma apify-client teegita).

Token tuleb keskkonnamuutujast APIFY_TOKEN. Tokenit ei logita kunagi.
Dokumentatsioon: https://docs.apify.com/api/v2
"""
from __future__ import annotations

import logging
import os
import time

import requests

API = "https://api.apify.com/v2"
log = logging.getLogger(__name__)


class ApifyError(RuntimeError):
    pass


class Apify:
    def __init__(self, token: str | None = None, timeout_s: int = 3 * 3600):
        self.token = token or os.environ.get("APIFY_TOKEN")
        if not self.token:
            raise ApifyError("APIFY_TOKEN puudub. Lisa see GitHubi secretiks või keskkonnamuutujaks.")
        self.timeout_s = timeout_s
        self.s = requests.Session()
        self.s.headers["Authorization"] = f"Bearer {self.token}"

    def _req(self, method: str, path: str, **kw):
        for attempt in range(5):
            r = self.s.request(method, API + path, timeout=60, **kw)
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(2 ** attempt * 5)
                continue
            if r.status_code >= 400:
                raise ApifyError(f"{method} {path} -> {r.status_code}: {r.text[:300]}")
            return r
        raise ApifyError(f"{method} {path} ebaõnnestus 5 korda")

    def start(self, actor: str, run_input: dict, memory_mb: int | None = None,
              max_usd: float | None = None) -> dict:
        params = {"memory": memory_mb} if memory_mb else {}
        if max_usd:
            # Apify peatab tasulise (pay-per-event) aktori, kui selle käivituse kulu jõuab selle piirini.
            params["maxTotalChargeUsd"] = max_usd
        return self._req("POST", f"/acts/{actor}/runs", json=run_input, params=params).json()["data"]

    def wait(self, run_id: str) -> dict:
        deadline = time.time() + self.timeout_s
        while True:
            # waitForFinish hoiab päringut kuni 60 s lahti, nii on vähem päringuid
            run = self._req("GET", f"/actor-runs/{run_id}", params={"waitForFinish": 60}).json()["data"]
            if run["status"] in ("SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT"):
                return run
            if time.time() > deadline:
                raise ApifyError(f"Käivitus {run_id} ei lõppenud {self.timeout_s} s jooksul")

    def items(self, dataset_id: str, page: int = 1000):
        offset = 0
        while True:
            r = self._req("GET", f"/datasets/{dataset_id}/items",
                          params={"offset": offset, "limit": page, "clean": "true", "format": "json"})
            batch = r.json()
            yield from batch
            if len(batch) < page:
                return
            offset += page

    def run(self, actor: str, run_input: dict, max_usd: float | None = None) -> tuple[dict, list[dict]]:
        run = self.start(actor, run_input, max_usd=max_usd)
        log.info("Käivitasin %s (run %s)", actor, run["id"])
        run = self.wait(run["id"])
        if run["status"] != "SUCCEEDED":
            raise ApifyError(f"{actor} lõppes olekuga {run['status']}")
        items = list(self.items(run["defaultDatasetId"]))
        usage = run.get("usageTotalUsd")
        log.info("%s: %d kirjet, kulu %s USD", actor, len(items), usage)
        return run, items
