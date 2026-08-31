#!/usr/bin/env python3
"""
L01: Fetch defense/military series from FRED.

Key-free: uses FRED's public CSV endpoint, one file per series:
    https://fred.stlouisfed.org/graph/fredgraph.csv?id=<SERIES_ID>

The list of series to fetch is read from ../series_registry.json — every entry
whose construction references this script (275 series: NBER Macrohistory
pre-WWII construction contracts, NIPA defense aggregates, defense PPI, defense
industrial production, veterans series, DoD metro employment, state military
GDP, and more).

Output: anu/data/raw/fred/<sid>_<FRED_ID>.csv
Serves: D001-D275 (family: FRED)
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import requests

REGISTRY = Path(__file__).resolve().parent.parent / "series_registry.json"
RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw" / "fred"
FREDGRAPH = "https://fred.stlouisfed.org/graph/fredgraph.csv"


def fred_series_from_registry() -> list[dict]:
    with REGISTRY.open(encoding="utf-8") as f:
        reg = json.load(f)
    out = [
        s for s in reg["series"]
        if any("L01_fetch_fred_defense.py" in x
               for x in s["construction"]["scripts"])
    ]
    return out


def fetch_one(fred_id: str, session: requests.Session) -> str | None:
    try:
        r = session.get(FREDGRAPH, params={"id": fred_id}, timeout=60)
        if r.status_code != 200:
            print(f"  {fred_id}: HTTP {r.status_code}")
            return None
        text = r.text.strip()
        if not text or text.startswith("<"):
            print(f"  {fred_id}: non-CSV response")
            return None
        return text
    except requests.RequestException as e:
        print(f"  {fred_id}: {type(e).__name__}: {e}")
        return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--limit", type=int, default=0,
                    help="fetch only the first N series (smoke test)")
    ap.add_argument("--only", default="",
                    help="comma-separated sids to fetch (smoke test)")
    ap.add_argument("--sleep", type=float, default=0.35,
                    help="seconds between requests (default 0.35)")
    args = ap.parse_args()

    series = fred_series_from_registry()
    if args.only:
        wanted = {x.strip() for x in args.only.split(",") if x.strip()}
        series = [s for s in series if s["series_id"] in wanted]
    if args.limit:
        series = series[: args.limit]

    print(f"L01: {len(series)} FRED series to fetch")
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    ok = miss = skip = 0
    session = requests.Session()
    session.headers["User-Agent"] = "erwin-anu-replication/1.0 (research use)"
    for s in series:
        sid, fred_id = s["series_id"], s["family_source_id"]
        out = RAW_DIR / f"{sid}_{fred_id}.csv"
        if out.exists():
            skip += 1
            continue
        text = fetch_one(fred_id, session)
        if text is None:
            miss += 1
        else:
            out.write_text(text + "\n", encoding="utf-8")
            ok += 1
        time.sleep(args.sleep)

    print(f"L01 done: {ok} fetched, {miss} failed, {skip} already present "
          f"-> {RAW_DIR}")
    if miss and ok == 0 and skip == 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
