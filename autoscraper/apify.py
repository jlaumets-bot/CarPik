"""Väike Apify REST API klient (ilma apify-client teegita).

Token tuleb keskkonnamuutujast APIFY_TOKEN. Tokenit ei logita kunagi.
Dokumentatsioon: https://docs.apify.com/api/v2
"""
from __future__ import annotations

import logging
import os
import time
from pathlib import Path

import requests

API = "https://api.apify.com/v2"
# Siia kirjutame käimasolevad Apify käivitused. Kui GitHubi töö katkestatakse, peatab workflow need.
ACTIVE_RUNS = Path(os.environ.get("APIFY_ACTIVE_RUNS", "data/active_runs.txt"))
RUN_TIMEOUT_S = 2 * 3600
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
            try:
                # waitForFinish hoiab päringut kuni 60 s lahti, seega peab ooteaeg olema pikem
                r = self.s.request(method, API + path, timeout=120, **kw)
            except requests.RequestException as e:
                log.warning("%s %s: %s, proovin uuesti", method, path, e)
                time.sleep(2 ** attempt * 5)
                continue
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
        if not max_usd:
            raise ApifyError(f"{actor}: max_usd_per_run puudub. Ilma kulupiirita käivitust ei tehta.")
        # Apify peatab tasulise (pay-per-event) aktori, kui selle käivituse kulu jõuab selle piirini.
        params["maxTotalChargeUsd"] = max_usd
        params["timeout"] = RUN_TIMEOUT_S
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

    def month_usage_usd(self) -> float | None:
        """Selle Apify kuu tegelik kulu kontol (GET /v2/users/me/limits). None, kui ei õnnestu."""
        return self.usage()[0]

    def usage(self) -> tuple[float | None, str | None]:
        """(arveldusperioodi kulu USD, perioodi algus 'YYYY-MM-DD'). None, kui ei õnnestu."""
        try:
            d = self._req("GET", "/users/me/limits").json()["data"]
            v = (d.get("current") or {}).get("monthlyUsageUsd")
            start = (d.get("monthlyUsageCycle") or {}).get("startAt")
            return (float(v) if v is not None else None), (str(start)[:10] if start else None)
        except Exception as e:  # noqa: BLE001
            log.warning("Apify kuukulu ei saanud lugeda: %s", e)
            return None, None

    def abort(self, run_id: str) -> str:
        return self._req("POST", f"/actor-runs/{run_id}/abort").json()["data"]["status"]

    def run(self, actor: str, run_input: dict, max_usd: float | None = None) -> tuple[dict, list[dict]]:
        for k in ("maxResults", "maxItems"):
            if run_input.get(k) == 0:
                raise ApifyError(f"{actor}: {k}=0 tähendab piiramatut. Pane kindel arv.")
        run = self.start(actor, run_input, max_usd=max_usd)
        rid = run["id"]
        log.info("Käivitasin %s (run %s, kulupiir %s $)", actor, rid, max_usd)
        ACTIVE_RUNS.parent.mkdir(parents=True, exist_ok=True)
        with ACTIVE_RUNS.open("a") as f:
            f.write(rid + "\n")
        try:
            run = self.wait(rid)
        except BaseException:
            # katkestus (Ctrl+C, GitHubi cancel) või viga: ära jäta Apify käivitust jooksma
            try:
                log.warning("Peatan Apify käivituse %s: %s", rid, self.abort(rid))
            except Exception:  # noqa: BLE001
                pass
            raise
        finally:
            left = [x for x in ACTIVE_RUNS.read_text().split() if x != rid] if ACTIVE_RUNS.exists() else []
            ACTIVE_RUNS.write_text("".join(x + "\n" for x in left))
        if run["status"] != "SUCCEEDED":
            raise ApifyError(f"{actor} lõppes olekuga {run['status']}")
        items = list(self.items(run["defaultDatasetId"]))
        usage = run.get("usageTotalUsd")
        log.info("%s: %d kirjet, kulu %s USD", actor, len(items), usage)
        return run, items
