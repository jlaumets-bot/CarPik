"""SQLite andmebaas: kuulutused, hinnaajalugu, käivitused.

Fail: data/autoscraper.db (GitHub Actions hoiab seda cache'is ööst öösse).
Kui fail kaob, ehitab järgmine täisvärskendus (auto24 iga esmaspäev) koduturu uuesti üles.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS listings (
  listing_id TEXT PRIMARY KEY,
  source TEXT NOT NULL,
  role TEXT NOT NULL,            -- source | home
  make TEXT, model_key TEXT, fuel TEXT, gearbox TEXT, year INT, mileage_km INT,
  price_eur REAL,
  first_seen TEXT NOT NULL,
  last_seen TEXT NOT NULL,
  removed_at TEXT,
  data TEXT NOT NULL             -- kogu normaliseeritud kirje JSON-ina
);
CREATE INDEX IF NOT EXISTS ix_match ON listings(role, make, model_key, removed_at);
CREATE TABLE IF NOT EXISTS price_history (
  listing_id TEXT NOT NULL, seen_on TEXT NOT NULL, price_eur REAL NOT NULL,
  PRIMARY KEY (listing_id, seen_on)
);
CREATE TABLE IF NOT EXISTS runs (
  source TEXT NOT NULL, run_on TEXT NOT NULL, items INT, usd REAL, status TEXT
);
"""


class DB:
    def __init__(self, path: str | Path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.c = sqlite3.connect(str(path))
        self.c.row_factory = sqlite3.Row
        self.c.executescript(SCHEMA)

    def close(self):
        self.c.commit()
        self.c.close()

    # ---------- kirjutamine ----------
    def upsert(self, rows: list[dict], role: str, today: date) -> dict:
        t = today.isoformat()
        stats = {"new": 0, "updated": 0, "expired": 0}
        for r in rows:
            lid = r["listing_id"]
            if str(r.get("change_type") or "").upper() == "EXPIRED":
                self.c.execute("UPDATE listings SET removed_at=? WHERE listing_id=? AND removed_at IS NULL", (t, lid))
                stats["expired"] += 1
                continue
            old = self.c.execute("SELECT price_eur, first_seen FROM listings WHERE listing_id=?", (lid,)).fetchone()
            if old:
                # säilitame esimese nägemise kuupäeva
                r = {**r, "first_seen": old["first_seen"]}
                if old["price_eur"] and r["price_eur"] < old["price_eur"] - 1 and not r.get("price_drop_eur"):
                    r["price_drop_eur"] = round(old["price_eur"] - r["price_eur"], 2)
                self.c.execute(
                    """UPDATE listings SET make=?, model_key=?, fuel=?, gearbox=?, year=?, mileage_km=?, price_eur=?,
                       last_seen=?, removed_at=NULL, data=? WHERE listing_id=?""",
                    (r["make"], r["model_key"], r["fuel"], r["gearbox"], r["year"], r["mileage_km"], r["price_eur"],
                     t, json.dumps(r, ensure_ascii=False), lid))
                stats["updated"] += 1
            else:
                first = r.get("first_seen") or t
                self.c.execute(
                    """INSERT INTO listings(listing_id, source, role, make, model_key, fuel, gearbox, year, mileage_km,
                       price_eur, first_seen, last_seen, data) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (lid, r["source"], role, r["make"], r["model_key"], r["fuel"], r["gearbox"], r["year"],
                     r["mileage_km"], r["price_eur"], first[:10], t, json.dumps(r, ensure_ascii=False)))
                stats["new"] += 1
            self.c.execute("INSERT OR REPLACE INTO price_history VALUES (?,?,?)", (lid, t, r["price_eur"]))
        self.c.commit()
        return stats

    def close_unseen(self, source: str, today: date) -> int:
        """Täisvärskenduse järel: mida täna ei nähtud, on müüdud või maha võetud."""
        cur = self.c.execute("UPDATE listings SET removed_at=? WHERE source=? AND last_seen<? AND removed_at IS NULL",
                             (today.isoformat(), source, today.isoformat()))
        self.c.commit()
        return cur.rowcount

    def log_run(self, source: str, today: date, items: int, usd: float | None, status: str):
        self.c.execute("INSERT INTO runs VALUES (?,?,?,?,?)", (source, today.isoformat(), items, usd, status))
        self.c.commit()

    def prune(self, today: date, keep_days: int = 120):
        cut = (today - timedelta(days=keep_days)).isoformat()
        self.c.execute("DELETE FROM price_history WHERE listing_id IN "
                       "(SELECT listing_id FROM listings WHERE removed_at IS NOT NULL AND removed_at<?)", (cut,))
        self.c.execute("DELETE FROM listings WHERE removed_at IS NOT NULL AND removed_at<?", (cut,))
        self.c.commit()

    # ---------- lugemine ----------
    def has_source(self, source: str) -> bool:
        return self.c.execute("SELECT 1 FROM listings WHERE source=? LIMIT 1", (source,)).fetchone() is not None

    def active(self, role: str, seen_since: date) -> list[dict]:
        rows = self.c.execute("SELECT data, first_seen, last_seen FROM listings WHERE role=? AND removed_at IS NULL "
                              "AND last_seen>=?", (role, seen_since.isoformat())).fetchall()
        out = []
        for row in rows:
            d = json.loads(row["data"])
            d["first_seen"], d["last_seen"] = row["first_seen"], row["last_seen"]
            out.append(d)
        return out

    def days_on_market(self, min_samples: int = 5) -> dict[tuple[str, str], float]:
        """Koduturu mediaanne müügiaeg (päevades) margi+mudeli kaupa, eemaldatud kuulutuste põhjal."""
        rows = self.c.execute("SELECT make, model_key, julianday(removed_at)-julianday(first_seen) AS d FROM listings "
                              "WHERE role='home' AND removed_at IS NOT NULL").fetchall()
        groups: dict[tuple[str, str], list[float]] = {}
        for r in rows:
            if r["d"] is not None and r["d"] > 0:
                groups.setdefault((r["make"], r["model_key"]), []).append(r["d"])
        out = {}
        for k, v in groups.items():
            if len(v) >= min_samples:
                v.sort()
                out[k] = v[len(v) // 2]
        return out

    def listings_count(self, since: date) -> int:
        return self.c.execute("SELECT COUNT(*) FROM listings WHERE last_seen>=?", (since.isoformat(),)).fetchone()[0]

    def month_usd(self, today: date) -> float:
        row = self.c.execute("SELECT SUM(COALESCE(usd,0)) FROM runs WHERE run_on>=?",
                             (today.replace(day=1).isoformat(),)).fetchone()
        return float(row[0] or 0)

    def run_history(self, days: int = 7) -> list[dict]:
        rows = self.c.execute("SELECT run_on, SUM(items) n, SUM(COALESCE(usd,0)) usd FROM runs GROUP BY run_on "
                              "ORDER BY run_on DESC LIMIT ?", (days,)).fetchall()
        return [dict(r) for r in reversed(rows)]
