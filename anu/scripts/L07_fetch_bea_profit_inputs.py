#!/usr/bin/env python3
"""
L07: Fetch BEA GDP-by-Industry components for the defense-adjacent
manufacturing profit-rate family (industry 3364OT).

REQUIRES a free BEA API key: https://apps.bea.gov/API/signup/index.cfm
Set the BEA_API_KEY environment variable.

Industry 3364OT ("Other transportation equipment") is BEA's aggregate for
NAICS 3364 (aerospace products & parts) + 3366 (ships & boats) - the finest
annual defense-relevant manufacturing industry the public BEA API publishes.
It includes civilian aerospace and shipbuilding: it is defense-ADJACENT, an
upper bound on defense-contractor manufacturing, not defense-only.

Fetches GDPbyIndustry TableID 6 (Components of Value Added): the
"Gross operating surplus" and "Value added" rows for 3364OT, current dollars
(billions, as the API returns them for this dataset).

D300 (profit share) is NOT fetched - it is computed by P02 as D298 / D299
(gross operating surplus / value added), per the no-lazy-splices rule: a
formula series is extended by extending its components and recomputing.

Output: anu/data/raw/bea/bea_3364ot_components.csv
Serves: D298, D299 (D300 via P02)
"""
from __future__ import annotations

import csv
import os
import sys
import time
from pathlib import Path

import requests

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw" / "bea"
BEA_BASE = "https://apps.bea.gov/api/data"
INDUSTRY = "3364OT"


def main() -> int:
    api_key = os.environ.get("BEA_API_KEY", "").strip()
    if not api_key:
        print("BEA_API_KEY is not set. Get a free key at "
              "https://apps.bea.gov/API/signup/index.cfm and export it.")
        return 2
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    params = {
        "UserID": api_key,
        "method": "GetData",
        "datasetname": "GDPbyIndustry",
        "TableID": "6",
        "Industry": INDUSTRY,
        "Frequency": "A",
        "Year": "ALL",
        "ResultFormat": "JSON",
    }
    print(f"L07: GDPbyIndustry T6, industry {INDUSTRY} ...")

    def _extract(payload):
        # Response shapes differ by dataset: NIPA returns Results as a dict;
        # GDPbyIndustry wraps it as a LIST of result objects
        # [{Statistic, UTCProductionTime, Dimensions, Data, Notes}]. Accept both.
        api = payload.get("BEAAPI") if isinstance(payload, dict) else None
        results = api.get("Results") if isinstance(api, dict) else None
        if isinstance(results, list) and results and isinstance(results[0], dict):
            results = results[0]
        if not isinstance(results, dict):
            print(f"  unexpected API payload: {str(payload)[:200]}")
            return [], []
        return results.get("Data", []), results.get("Notes", [])

    data: list = []
    notes: list = []
    # BEA intermittently drops the Results node (apparently short-window
    # throttling) - back off progressively rather than hammering.
    backoffs = (3.0, 10.0, 30.0)
    try:
        for attempt, wait in enumerate(((0.0,) + backoffs)[:len(backoffs) + 1], 1):
            if wait:
                print(f"  attempt {attempt}: backing off {wait:.0f}s")
                time.sleep(wait)
            r = requests.get(BEA_BASE, params=params, timeout=120)
            if r.status_code != 200:
                print(f"  HTTP {r.status_code}: {r.text[:200]}")
                return 1
            data, notes = _extract(r.json())
            if data:
                break
        for n in notes:
            if isinstance(n, dict):
                print(f"  table note: {n.get('NoteText', '')}")
    except (requests.RequestException, ValueError) as e:
        print(f"  {type(e).__name__}: {e}")
        return 1
    if not data:
        print("  no rows returned")
        return 1

    rows = []
    for d in data:
        rows.append({
            "Industry": d.get("Industry", ""),
            "Year": d.get("Year", ""),
            # BEA labels the component rows via this exact key (capital Y).
            # In TableID 6 the industry-name row IS value added; the component
            # rows are 'Gross operating surplus', 'Compensation of employees',
            # 'Taxes on production and imports less subsidies'. Units are
            # billions of current dollars (see the table note printed above).
            "Indicator": d.get("IndustrYDescription", ""),
            "CL_UNIT": d.get("CL_UNIT", ""),
            "UNIT_MULT": d.get("UNIT_MULT", ""),
            "DataValue": d.get("DataValue", ""),
        })
    out = RAW_DIR / "bea_3364ot_components.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"  {len(rows):,} rows -> {out.name}")
    print("  (filter Indicator for 'Gross operating surplus' and 'Value added'; "
          "P01/P02 consume this file)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
