#!/usr/bin/env python3
"""
L04: Download and parse the SIPRI Arms Industry Database (Top 100).

Key-free public downloads (XLSX), from https://www.sipri.org/databases/armsindustry:
    SIPRI-Top-100-2002-2024.xlsx            (company-level, one sheet per year)
    Total-arms-revenues-SIPRI-Top-100-...xlsx (aggregate totals)

Company parsing is YEAR-ANCHORED: every money column header in the Top-100
workbook is qualified by a year ("Arms revenues (2024)", "Arms revenues
(2023)", "Arms revenues as a % of total revenues (2024)", ...), so a field is
accepted only when its header names that sheet's own year and carries no
disqualifying term (constant / % / share / change). A field matching zero or
several columns raises instead of guessing. This matters: an earlier
keyword-based mapper silently selected the prior-year column and the arms-share
column, producing 2002 values that were shares (0.4-1.0) beside 2003 values
that were million-USD levels (41,100).

Deliberately NOT extracted: `profit` and `employment` - no sheet of the
2002-2024 workbook publishes either column (XS012/XS013 are therefore
quarantined, publish:false). Also not extracted: prior-year revenues
(duplicates the prior sheet), constant-price revenues and arms share (real
series but different units - candidates for new series IDs, not silent
relabels).

Output: anu/data/raw/sipri/sipri_arms_industry_companies.csv
        anu/data/raw/sipri/sipri_arms_industry_totals.csv
Serves: XS010, XS011, XS014, XS015 (+ quarantined XS012, XS013)
"""
from __future__ import annotations

import csv
import re
import sys
import time
from pathlib import Path

import openpyxl
import requests

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw" / "sipri"

COMPANY_URLS = [
    "https://www.sipri.org/sites/default/files/SIPRI-Top-100-2002-2024%20%282%29.xlsx",
    "https://www.sipri.org/sites/default/files/SIPRI-Top-100-2002-2024.xlsx",
]
TOTALS_URLS = [
    "https://www.sipri.org/sites/default/files/Total-arms-revenues-SIPRI-Top-100-2002-2024.xlsx",
]

_ARMS_EXCLUDE = ("constant", "%", "share", "change")


def download(urls: list[str], dest: Path) -> Path:
    if dest.exists() and dest.stat().st_size > 5_000:
        print(f"L04: {dest.name} already present ({dest.stat().st_size:,} B)")
        return dest
    for url in urls:
        try:
            print(f"L04: downloading {url}")
            r = requests.get(url, timeout=120, headers={
                "User-Agent": "erwin-anu-replication/1.0 (research use)"})
            if r.status_code == 200 and len(r.content) > 5_000:
                dest.write_bytes(r.content)
                return dest
            print(f"  HTTP {r.status_code}, {len(r.content):,} B")
        except requests.RequestException as e:
            print(f"  {type(e).__name__}: {e}")
        time.sleep(1.0)
    raise RuntimeError(f"could not download {dest.name}; get it manually from "
                       "https://www.sipri.org/databases/armsindustry")


def resolve_top100_columns(headers: list[str], sheet_year: int) -> dict:
    """Year-anchored {field: column index}; raises on ambiguity (see docstring)."""
    y = str(sheet_year)
    norm = [re.sub(r"\s+", " ", str(h or "")).strip().lower() for h in headers]

    def unique(field, predicate):
        hits = [j for j, h in enumerate(norm) if h and predicate(h)]
        if len(hits) != 1:
            raise ValueError(
                f"sheet {sheet_year}: {field} matched {len(hits)} columns "
                f"({[headers[j] for j in hits]}) - expected exactly 1")
        return hits[0]

    def money(h: str) -> bool:
        return "revenue" in h or "sales" in h

    return {
        "rank": unique("rank", lambda h: h.startswith("rank") and y in h),
        "company": unique("company", lambda h: "company" in h or "firm" in h),
        "country": unique("country", lambda h: "country" in h),
        "arms_revenue": unique(
            "arms_revenue",
            lambda h: "arms" in h and money(h) and y in h
            and not any(x in h for x in _ARMS_EXCLUDE)),
        "total_revenue": unique(
            "total_revenue",
            lambda h: "total" in h and money(h) and "arms" not in h
            and not any(x in h for x in _ARMS_EXCLUDE)),
    }


def parse_companies(xlsx_path: Path) -> Path:
    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    rows_out: list[dict] = []
    for sheet_name in wb.sheetnames:
        m = re.search(r"(\d{4})", sheet_name)
        if not m:
            raise ValueError(f"sheet {sheet_name!r} has no year in its name")
        sheet_year = int(m.group(1))
        rows = list(wb[sheet_name].iter_rows(values_only=True))
        header_idx = None
        for i, row in enumerate(rows):
            if row and isinstance(row[0], str) and any(
                    kw in row[0].lower() for kw in ("rank", "company", "country")):
                header_idx = i
                break
        if header_idx is None:
            raise ValueError(f"sheet {sheet_name!r}: no header row found")
        headers = [str(h).strip() if h is not None else "" for h in rows[header_idx]]
        col_map = resolve_top100_columns(headers, sheet_year)
        kept = 0
        for row in rows[header_idx + 1:]:
            if not row:
                continue
            # Rank must be an integer 1..200; this also rejects the 2002 sheet's
            # four footnote rows, which sit where the rank belongs.
            try:
                rank = int(row[col_map["rank"]])
            except (TypeError, ValueError):
                continue
            if not 1 <= rank <= 200:
                continue
            cj, kj = col_map["company"], col_map["country"]
            company = str(row[cj]).strip() if cj < len(row) and row[cj] else ""
            if not company:
                continue

            def num(key):
                j = col_map[key]
                if j >= len(row) or row[j] is None:
                    return None
                try:
                    return float(row[j])
                except (TypeError, ValueError):
                    return None

            rows_out.append({
                "year": sheet_year, "rank": rank, "company": company,
                "country": str(row[kj]).strip() if kj < len(row) and row[kj] else "",
                "arms_revenue": num("arms_revenue"),
                "total_revenue": num("total_revenue"),
            })
            kept += 1
    out = RAW_DIR / "sipri_arms_industry_companies.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["year", "rank", "company", "country",
                                          "arms_revenue", "total_revenue"])
        w.writeheader()
        w.writerows(rows_out)
    print(f"L04: companies {len(rows_out):,} rows -> {out}")
    return out


def parse_totals(xlsx_path: Path) -> Path:
    """Parse the transposed totals workbook: a year header row (years across
    columns), then label rows - 'current US$ (billion)', '% change' (skipped),
    'constant 2024 US$ (billion)', '% change' (skipped), notes."""
    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    year_headers: dict[int, int] = {}   # column index -> year
    series: dict[str, dict[int, float]] = {}
    for sheet_name in wb.sheetnames:
        for row in wb[sheet_name].iter_rows(values_only=True):
            cells = [c for c in row]
            if not cells:
                continue
            # year header row: >=10 four-digit year cells after position 0
            years_here = {
                j: int(c) for j, c in enumerate(cells)
                if isinstance(c, (int, float)) and 1900 < c < 2100
            }
            if len(years_here) >= 10 and not year_headers:
                year_headers = years_here
                continue
            label = str(cells[0]).strip().lower() if isinstance(cells[0], str) else ""
            if not label or not year_headers:
                continue
            target = None
            if "% change" in label or label.startswith("note") or label.startswith("source"):
                continue
            if "constant" in label:
                target = "top100_arms_revenue_constant_2024_usd_billions"
            elif "current" in label:
                target = "top100_arms_revenue_current_usd_billions"
            if target is None:
                continue
            values: dict[int, float] = {}
            for j, year in year_headers.items():
                if j < len(cells) and isinstance(cells[j], (int, float)):
                    values[year] = float(cells[j])
            if values:
                series[target] = values
    missing = [k for k in ("top100_arms_revenue_current_usd_billions",
                           "top100_arms_revenue_constant_2024_usd_billions")
               if k not in series]
    if missing:
        raise RuntimeError(f"totals workbook: could not locate series rows: {missing}")
    years = sorted(set(series["top100_arms_revenue_current_usd_billions"]))
    rows_out = []
    for y in years:
        rows_out.append({
            "year": y,
            "top100_arms_revenue_current_usd_billions":
                series["top100_arms_revenue_current_usd_billions"].get(y, ""),
            "top100_arms_revenue_constant_2024_usd_billions":
                series["top100_arms_revenue_constant_2024_usd_billions"].get(y, ""),
        })
    out = RAW_DIR / "sipri_arms_industry_totals.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["year",
                                          "top100_arms_revenue_current_usd_billions",
                                          "top100_arms_revenue_constant_2024_usd_billions"])
        w.writeheader()
        w.writerows(rows_out)
    print(f"L04: totals {len(rows_out)} rows -> {out}")
    return out


def main() -> int:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    companies = download(COMPANY_URLS, RAW_DIR / "sipri_top100_companies.xlsx")
    totals = download(TOTALS_URLS, RAW_DIR / "sipri_top100_totals.xlsx")
    parse_companies(companies)
    parse_totals(totals)
    return 0


if __name__ == "__main__":
    sys.exit(main())
