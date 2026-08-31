#!/usr/bin/env python3
"""
L08: Fetch defense-related employment from the BLS Current Employment
Statistics survey (national), via the public BLS API v2.

Key-free (a free registration key raises rate limits; optional - set
BLS_API_KEY if you have one).

Seven CES series, employment in thousands, seasonally adjusted, monthly +
annual averages (period M01-M12 and A01), 2006-present:

    CES3133640001  NAICS 3364    Aerospace Product and Parts Manufacturing (D281)
    CES3133641101  NAICS 336411  Aircraft Manufacturing (D282)
    CES3133660001  NAICS 3366    Ship and Boat Building (D283)
    CES3133661101  NAICS 336611  Ship Building and Repairing (D284)
    CES3133299401  NAICS 332992-4 Small Arms, Ammunition & Ordnance, combined (D285)
    CES3133451101  NAICS 334511  Search/Detection/Navigation Instruments (D286)
    CES6054170001  NAICS 5417    Scientific R&D Services (D287)

CRITICAL CAVEAT (also in dpr/D08): CES classifies employment by NAICS industry,
NOT by defense customer. NAICS 3364 includes Boeing 737 lines beside F-35
lines; 3366 includes commercial shipbuilding. Cross-reference USAspending and
DoD budget exhibits to isolate defense shares. Two related series are NOT
published by BLS as separate CES series (guided missiles/space vehicles
336414; military armored vehicles 336992) - they are covered inside the parent
series above.

Output: anu/data/raw/bls/bls_defense_employment.csv
Serves: D281-D287 (family: BLS defense employment)
"""
from __future__ import annotations

import csv
import os
import sys
import time
from pathlib import Path

import requests

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw" / "bls"
API = "https://api.bls.gov/publicAPI/v2/timeseries/data/"

SERIES = [
    ("CES3133640001", "3364",    "Aerospace Product and Parts Manufacturing"),
    ("CES3133641101", "336411",  "Aircraft Manufacturing"),
    ("CES3133660001", "3366",    "Ship and Boat Building"),
    ("CES3133661101", "336611",  "Ship Building and Repairing"),
    ("CES3133299401", "332992-4", "Small Arms, Ammunition, Ordnance (combined)"),
    ("CES3133451101", "334511",  "Search, Detection, Navigation Instruments"),
    ("CES6054170001", "5417",    "Scientific Research and Development Services"),
]


def fetch(series_ids: list[str], start: str, end: str, key: str) -> list[dict]:
    body: dict = {"seriesid": series_ids, "startyear": start, "endyear": end}
    headers = {}
    if key:
        body["registrationkey"] = key
    r = requests.post(API, json=body, headers=headers, timeout=120)
    r.raise_for_status()
    payload = r.json()
    if payload.get("status") != "REQUEST_SUCCEEDED":
        raise RuntimeError(f"BLS API: {payload.get('status')} {payload.get('message')}")
    return payload["Results"]["series"]


#: The API caps a single query at ~10 years. Two decade windows cover 2006-2025
#: whether or not a registration key is present.
WINDOWS = [("2006", "2015"), ("2016", "2025")]


def main() -> int:
    key = os.environ.get("BLS_API_KEY", "").strip()
    print(f"L08: {len(SERIES)} CES series, 2006-2025")
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    meta = {sid: (naics, desc) for sid, naics, desc in SERIES}
    out_rows = []
    try:
        for start, end in WINDOWS:
            results = fetch([s[0] for s in SERIES], start, end, key)
            for sr in results:
                sid = sr["seriesID"]
                naics, desc = meta.get(sid, ("", ""))
                for obs in sr["data"]:
                    footnotes = ";".join(
                        fn.get("code", "") for fn in obs.get("footnotes", [])
                        if isinstance(fn, dict) and fn.get("code")
                    )
                    out_rows.append([
                        sid, naics, desc,
                        obs.get("year", ""), obs.get("period", ""),
                        obs.get("periodName", ""),
                        obs.get("value", ""), footnotes,
                        "Seasonally Adjusted", "available",
                    ])
    except Exception as e:
        print(f"  FAILED {type(e).__name__}: {e}")
        return 1

    if not out_rows:
        print("  no observations returned")
        return 1
    out = RAW_DIR / "bls_defense_employment.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["series_id", "naics_code", "naics_description", "year",
                    "period", "period_name", "value", "footnotes",
                    "seasonality", "status"])
        w.writerows(out_rows)
    print(f"  {len(out_rows):,} observations -> {out.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
