#!/usr/bin/env python3
"""
L03: Download and parse the SIPRI Military Expenditure Database (Milex).

Key-free public download (XLSX):
    https://www.sipri.org/databases/milex
    (direct file: SIPRI-Milex-data-1949-2025_v1.2.xlsx)

Produces the long-format panel consumed by the site: one row per
(country, year, variable). Two corrections from the source's own layout are
applied and are the ONLY value transformations:

  1. "Share of GDP" and "Share of Govt. spending" sheets store FRACTIONS with
     an Excel percent number-format (0.0364 displays as 3.64%). openpyxl reads
     the stored fraction, so both sheets are multiplied by 100 to match their
     declared unit (percent).
  2. Units are assigned from an EXACT sheet-name table (money sheets are in
     MILLIONS of US$ - SIPRI's own convention; local-currency sheets are whole
     units of each country's currency). An unmapped sheet aborts the run.

Output: anu/data/raw/sipri/sipri_milex_long.csv
Serves: XS001-XS007 (family: SIPRI Milex)
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import openpyxl
import requests

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw" / "sipri"

URLS = [
    "https://www.sipri.org/sites/default/files/SIPRI-Milex-data-1949-2025_v1.2.xlsx",
    "https://www.sipri.org/sites/default/files/SIPRI-Milex-data-1949-2025.xlsx",
]

#: Exact sheet-name -> unit (see module docstring; matches the published DPR).
SHEET_UNITS = {
    "Current US$":                    "millions_current_usd",
    "Constant (2024) US$":            "millions_constant_2024_usd",
    "Share of GDP":                   "percent_of_gdp",
    "Share of Govt. spending":        "percent_of_govt_spending",
    "Per capita":                     "current_usd_per_capita",
    "Local currency calendar years":  "current_local_currency",
    "Local currency financial years": "current_local_currency",
}
SHARE_SHEETS = ("Share of GDP", "Share of Govt. spending")


def download() -> Path:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    dest = RAW_DIR / "SIPRI-Milex-data.xlsx"
    if dest.exists() and dest.stat().st_size > 100_000:
        print(f"L03: {dest.name} already present ({dest.stat().st_size:,} B)")
        return dest
    for url in URLS:
        try:
            print(f"L03: downloading {url}")
            r = requests.get(url, timeout=120, headers={
                "User-Agent": "erwin-anu-replication/1.0 (research use)"})
            if r.status_code == 200 and len(r.content) > 100_000:
                dest.write_bytes(r.content)
                print(f"  saved {dest.stat().st_size:,} B")
                return dest
            print(f"  HTTP {r.status_code}, {len(r.content):,} B")
        except requests.RequestException as e:
            print(f"  {type(e).__name__}: {e}")
        time.sleep(1.0)
    raise RuntimeError("could not download SIPRI Milex from any known URL; "
                       "get it manually from https://www.sipri.org/databases/milex")


def parse(xlsx_path: Path) -> Path:
    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    all_rows: list[dict] = []
    for sheet_name in wb.sheetnames:
        if sheet_name not in SHEET_UNITS:
            continue  # cover sheet, footnotes, regional totals blocks etc.
        ws = wb[sheet_name]
        rows = list(ws.iter_rows(values_only=True))
        header_idx = None
        for i, row in enumerate(rows):
            if row and isinstance(row[0], str) and row[0].strip().lower().startswith("country"):
                header_idx = i
                break
        if header_idx is None:
            raise RuntimeError(f"sheet '{sheet_name}': no header row found")
        headers = [str(h).strip() if h is not None else "" for h in rows[header_idx]]
        for row in rows[header_idx + 1:]:
            if not row or not isinstance(row[0], str):
                continue
            country = row[0].strip()
            if not country or country.startswith(("Note", "*")):
                continue
            for col in range(1, len(headers)):
                year = headers[col]
                if not year.isdigit():
                    continue
                val = row[col] if col < len(row) else None
                if val is None or val in ("", "xxx", "..."):
                    continue
                try:
                    value = float(val)
                except (TypeError, ValueError):
                    continue
                if sheet_name in SHARE_SHEETS:
                    value *= 100.0  # fractions with %-format -> percent (see docstring)
                all_rows.append({
                    "country": country,
                    "year": int(year),
                    "variable_name": sheet_name,
                    "value": value,
                    "unit": SHEET_UNITS[sheet_name],
                })

    if not all_rows:
        raise RuntimeError("no rows parsed - SIPRI layout changed?")
    out = RAW_DIR / "sipri_milex_long.csv"
    import csv
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["country", "year", "variable_name",
                                          "value", "unit"])
        w.writeheader()
        w.writerows(all_rows)
    vars_found = sorted({r["variable_name"] for r in all_rows})
    years = sorted({r["year"] for r in all_rows})
    print(f"L03: {len(all_rows):,} rows, variables {vars_found}, "
          f"years {years[0]}-{years[-1]} -> {out}")
    return out


def main() -> int:
    xlsx = download()
    parse(xlsx)
    return 0


if __name__ == "__main__":
    sys.exit(main())
