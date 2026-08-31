#!/usr/bin/env python3
"""
L02: Fetch military indicators from the World Bank World Development Indicators.

Key-free: World Bank Indicators API v2.
    https://api.worldbank.org/v2/country/all/indicator/<CODE>?format=json&per_page=20000

Indicators (6, XS020-XS025):
    MS.MIL.TOTL.P1     Armed forces personnel, total
    MS.MIL.TOTL.TF.ZS  Armed forces personnel (% of total labor force)
    MS.MIL.XPND.CD     Military expenditure (current USD)
    MS.MIL.XPND.CN     Military expenditure (current LCU)
    MS.MIL.XPND.GD.ZS  Military expenditure (% of GDP)
    MS.MIL.XPND.ZS     Military expenditure (% of general government expenditure)

Output: anu/data/raw/wdi/wdi_military_long.csv
Serves: XS020-XS025 (family: WDI)
"""
from __future__ import annotations

import csv
import json
import sys
import time
from pathlib import Path

import requests

API = "https://api.worldbank.org/v2/country/all/indicator/{code}"
RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw" / "wdi"

INDICATORS = [
    "MS.MIL.TOTL.P1",
    "MS.MIL.TOTL.TF.ZS",
    "MS.MIL.XPND.CD",
    "MS.MIL.XPND.CN",
    "MS.MIL.XPND.GD.ZS",
    "MS.MIL.XPND.ZS",
]


def fetch_indicator(code: str, session: requests.Session) -> list[dict]:
    rows: list[dict] = []
    page = 1
    while True:
        params = {
            "format": "json",
            "per_page": "15000",
            "page": str(page),
        }
        r = session.get(API.format(code=code), params=params, timeout=60)
        if r.status_code != 200:
            raise RuntimeError(f"{code}: HTTP {r.status_code}")
        payload = r.json()
        if not isinstance(payload, list) or len(payload) < 2 or payload[1] is None:
            break
        rows.extend(payload[1])
        total_pages = payload[0].get("pages", 1)
        if page >= total_pages:
            break
        page += 1
        time.sleep(0.3)
    return rows


def main() -> int:
    print(f"L02: {len(INDICATORS)} WDI military indicators")
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers["User-Agent"] = "erwin-anu-replication/1.0 (research use)"

    long_rows = []
    for code in INDICATORS:
        print(f"  fetching {code} ...")
        try:
            obs = fetch_indicator(code, session)
        except RuntimeError as e:
            print(f"  FAILED {e}")
            return 1
        n = 0
        for o in obs:
            if o.get("value") is None:
                continue  # drop nulls, same convention as the site build
            long_rows.append([
                o["country"]["value"], o["countryiso3code"],
                o["indicator"]["value"], o["indicator"]["id"],
                o["date"], o["value"],
            ])
            n += 1
        print(f"    {n} non-null observations")
        time.sleep(0.4)

    out = RAW_DIR / "wdi_military_long.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Country Name", "Country Code", "Indicator Name",
                    "Indicator Code", "year", "value"])
        w.writerows(long_rows)
    print(f"L02 done: {len(long_rows)} rows -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
