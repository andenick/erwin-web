#!/usr/bin/env python3
"""
L06: Fetch BEA NIPA defense tables from the BEA Data API.

REQUIRES a free BEA API key: https://apps.bea.gov/API/signup/index.cfm
Set the BEA_API_KEY environment variable.

Five tables (each series IS the whole table extract - filter on LineNumber /
SeriesCode to isolate a line; see dpr/D06_bea_nipa_dpr.md):

    D276  T10505  Table 1.5.5  Gross Domestic Product, Expanded Detail  (Q)
    D277  T31600  Table 3.16   Government Current Expenditures by Function (A)
    D278  T31700  Table 3.17   Selected Government Current and Capital
                                Expenditures by Function (A)
    D279  T31800A Table 3.18A  Federal Receipts/Expenditures vs Cash
                                Statement, 1952-1967 (A)
    D280  T31800B Table 3.18B  Federal Receipts/Expenditures vs the Budget,
                                1968- (A)

UNITS: millions of current US dollars (UNIT_MULT=6 in every row). BEA's
published table headers say "[Billions of dollars]" - that is the presentation
convention only. The API payload is millions. DataValue carries BEA's
thousands separators ("243,164"); strip them before casting. Quarterly values
are seasonally adjusted at ANNUAL rates.

This script also stages the bundled 2000-only NIPA snapshot (D297) from
../bundled/bea/ into data/raw/ - that series documents a 2025-09-29 vintage
extract and cannot be re-fetched at that vintage.

Output: anu/data/raw/bea/T*.csv
Serves: D276-D280 (+ D297 via bundled snapshot)
"""
from __future__ import annotations

import csv
import os
import shutil
import sys
import time
from pathlib import Path

import requests

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw" / "bea"
BUNDLED = Path(__file__).resolve().parent.parent / "bundled" / "bea"
BEA_BASE = "https://apps.bea.gov/api/data"

TABLES = [
    ("T10505", "Q"),
    ("T31600", "A"),
    ("T31700", "A"),
    ("T31800A", "A"),
    ("T31800B", "A"),
]

FIELDS = ["TableName", "SeriesCode", "LineNumber", "LineDescription",
          "TimePeriod", "METRIC_NAME", "CL_UNIT", "UNIT_MULT", "DataValue",
          "NoteRef"]


def main() -> int:
    api_key = os.environ.get("BEA_API_KEY", "").strip()
    if not api_key:
        print("BEA_API_KEY is not set. Get a free key at "
              "https://apps.bea.gov/API/signup/index.cfm and export it.")
        return 2
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    failures = []
    for table, freq in TABLES:
        params = {
            "UserID": api_key,
            "method": "GetData",
            "datasetname": "NIPA",
            "TableName": table,
            "Frequency": freq,
            # ALL returns every year the table covers (a "Y0,Y1" pair is read
            # as two discrete years, not a range).
            "Year": "ALL",
            "ResultFormat": "JSON",
        }
        print(f"L06: fetching {table} ({freq}) ...")
        try:
            r = requests.get(BEA_BASE, params=params, timeout=120)
            if r.status_code != 200:
                print(f"  HTTP {r.status_code}")
                failures.append(table)
                continue
            data = r.json().get("BEAAPI", {}).get("Results", {}).get("Data", [])
            if not data:
                print(f"  no rows returned: {r.text[:200]}")
                failures.append(table)
                continue
        except (requests.RequestException, ValueError) as e:
            print(f"  {type(e).__name__}: {e}")
            failures.append(table)
            continue

        out = RAW_DIR / f"{table}_{'Q' if freq == 'Q' else 'A'}.csv"
        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
            w.writeheader()
            for row in data:
                w.writerow({k: row.get(k, "") for k in FIELDS})
        print(f"  {len(data):,} rows -> {out.name}")
        time.sleep(0.6)

    # Stage the bundled D297 snapshot regardless of API availability.
    snap = BUNDLED / "bea_nipa_defense_2000_snapshot.csv"
    if snap.exists():
        shutil.copy2(snap, RAW_DIR / "bea_nipa_defense_2000_snapshot.csv")
        print(f"L06: staged bundled snapshot -> bea_nipa_defense_2000_snapshot.csv")

    if failures:
        print(f"L06: FAILED tables: {failures}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
