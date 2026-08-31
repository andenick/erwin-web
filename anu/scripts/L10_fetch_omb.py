#!/usr/bin/env python3
"""
L10: OMB Historical Tables - national defense (Function 050).

Downloads the public OMB Historical Tables workbook bundle and stages the two
registered series from Tables 3.2 and 9.4 (FY2027 vintage, published 2026-04):

    D310  U.S. National Defense Outlays (Function 050), 1962-2025 actuals.
          millions_usd. Constructed as the sum of the seven Function-050
          subfunctions per year: Military Personnel (051), Operation &
          Maintenance, Procurement, RDT&E, Military Construction, Family
          Housing, Other. Sanity anchor: 2024 actual = $826.3B.
    D311  National Defense direct physical capital investment (Table 9.4
          total), 1940-2025. millions_usd.

OMB workbooks use a transposed layout (years as columns, line items as rows).
This fetcher downloads the bundle for the record; the canonical per-series
extracts for D310/D311 (which encode the Function-050 subfunction sum and the
Table 9.4 pivot performed at acquisition time) are bundled with this package
under ../bundled/omb/ and staged by this script. Re-deriving them from a fresh
vintage means re-opening Table 3.2 / Table 9.4 and pivoting the
Function-050/subfunction rows - see dpr/D10_omb_dpr.md.

Source: https://www.whitehouse.gov/omb/historical-tables/ (public domain)
Output: anu/data/raw/omb/hist_tables_fy2027.zip (+ staged extracts)
Serves: D310, D311 (family: OMB historical tables)
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import requests

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw" / "omb"
BUNDLED = Path(__file__).resolve().parent.parent / "bundled" / "omb"
BUNDLE_URL = "https://www.whitehouse.gov/wp-content/uploads/2026/04/hist_fy2027.zip"


def main() -> int:
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    # Stage the canonical extracts first (they carry the registered values).
    staged = 0
    for name in ("D310.csv", "D311.csv"):
        src = BUNDLED / name
        if src.exists():
            shutil.copy2(src, RAW_DIR / name)
            staged += 1
    if staged == 2:
        print(f"L10: staged {staged} canonical table extracts -> data/raw/omb/")
    else:
        print(f"L10: WARNING - only {staged}/2 bundled extracts found")

    zdest = RAW_DIR / "hist_tables_fy2027.zip"
    if zdest.exists() and zdest.stat().st_size > 100_000:
        print(f"L10: workbook bundle already present ({zdest.stat().st_size:,} B)")
        return 0
    try:
        r = requests.get(BUNDLE_URL, timeout=180, headers={
            "User-Agent": "erwin-anu-replication/1.0 (research use)"})
        if r.status_code == 200 and len(r.content) > 100_000:
            zdest.write_bytes(r.content)
            print(f"L10: downloaded workbook bundle ({len(r.content):,} B)")
            return 0
        print(f"L10: bundle fetch returned HTTP {r.status_code}, {len(r.content):,} B "
              f"(canonical extracts remain staged)")
    except requests.RequestException as e:
        print(f"L10: bundle fetch failed ({type(e).__name__}); canonical extracts "
              f"remain staged")
    return 0


if __name__ == "__main__":
    sys.exit(main())
