#!/usr/bin/env python3
"""
L05: DoD Comptroller FY2027 budget exhibits.

Two lanes:

  1. Stage the canonical per-series extracts bundled with this package
     (../bundled/dod/) - these carry the registered values for D288-D293.
  2. Attempt a fresh download of the seven exhibit XLSX files from
     https://comptroller.defense.gov/Budget-Materials/ for the record.

NOTE ON THE DOWNLOAD LANE: comptroller.defense.gov sits behind bot protection
and may answer scripted downloads with HTTP 403. If that happens, download the
exhibits manually from the Budget Materials page and drop the XLSX files next
to this package's data/raw/dod/ directory. The bundled extracts remain the
canonical inputs either way; the download exists so a fresh vintage can be
diffed against them.

Seven exhibits (values in THOUSANDS of dollars, as published; FY2027 =
1 Oct 2026 - 30 Sep 2027):

    M-1  Military Personnel      -> m1_display_FY_2027_Total.csv   (D288)
    O-1  Operation & Maintenance -> o1_display_FY_2027_Total.csv   (D289)
    P-1  Procurement             -> p1_display_FY_2027_Total.csv   (D290)
    R-1  RDT&E                   -> r1_display_FY_2027_Total.csv   (D291)
    C-1  Military Construction   -> c1_display_FY_2027.csv         (D292)
    RF-1 Revolving Funds         -> rf1_display_FY_2027_Total.csv  (D293)
    (P-1R Procurement Reserve downloaded for completeness; not registered)

No value transformations are applied - figures as published by the DoD
Comptroller. Multi-line headers are preserved as-is.

Output: anu/data/raw/dod/*.csv (+ attempted *.xlsx downloads)
Serves: D288-D293 (family: DoD budget)
"""
from __future__ import annotations

import shutil
import sys
import time
from pathlib import Path

import requests

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw" / "dod"
BUNDLED = Path(__file__).resolve().parent.parent / "bundled" / "dod"

EXHIBITS = {
    "m1":  "https://comptroller.defense.gov/Portals/45/Documents/defbudget/FY2027/m1_display.xlsx",
    "o1":  "https://comptroller.defense.gov/Portals/45/Documents/defbudget/FY2027/o1_display.xlsx",
    "p1":  "https://comptroller.defense.gov/Portals/45/Documents/defbudget/FY2027/p1_display.xlsx",
    "p1r": "https://comptroller.defense.gov/Portals/45/Documents/defbudget/FY2027/p1r_display.xlsx",
    "r1":  "https://comptroller.defense.gov/Portals/45/Documents/defbudget/FY2027/r1_display.xlsx",
    "c1":  "https://comptroller.defense.gov/Portals/45/Documents/defbudget/FY2027/c1_display.xlsx",
    "rf1": "https://comptroller.defense.gov/Portals/45/Documents/defbudget/FY2027/rf1_display.xlsx",
}

BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/126.0.0.0 Safari/537.36",
    "Accept": "*/*",
}


def stage_bundled() -> int:
    n = 0
    for f in sorted(BUNDLED.glob("*.csv")):
        shutil.copy2(f, RAW_DIR / f.name)
        n += 1
    print(f"L05: staged {n} canonical exhibit extracts -> data/raw/dod/")
    return n


def try_downloads() -> None:
    ok = blocked = 0
    for exhibit, url in EXHIBITS.items():
        dest = RAW_DIR / f"{exhibit}_display.xlsx"
        if dest.exists() and dest.stat().st_size > 10_000:
            ok += 1
            continue
        try:
            r = requests.get(url, timeout=120, headers=BROWSER_HEADERS)
            if r.status_code == 200 and len(r.content) > 10_000:
                dest.write_bytes(r.content)
                ok += 1
            else:
                blocked += 1
        except requests.RequestException:
            blocked += 1
        time.sleep(0.5)
    if blocked:
        print(f"L05: {blocked} exhibit download(s) refused (HTTP 403 bot protection).")
        print("     Manual fallback: https://comptroller.defense.gov/Budget-Materials/")
        print("     -> FY2027 -> download the *-1 display XLSX files into data/raw/dod/.")
        print("     The bundled extracts remain canonical for D288-D293.")
    else:
        print(f"L05: all {ok} exhibit workbooks downloaded for the record.")


def main() -> int:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    if stage_bundled() == 0:
        print("L05: WARNING - no bundled extracts found")
    try_downloads()
    return 0


if __name__ == "__main__":
    sys.exit(main())
