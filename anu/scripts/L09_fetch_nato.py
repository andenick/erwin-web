#!/usr/bin/env python3
"""
L09: NATO Defence Expenditure of NATO Countries (2014-2025).

Downloads the public NATO press-release PDF and stages the bundled long-format
table extract of it:

    https://www.nato.int/content/dam/nato/webready/documents/finance/def-exp-2025-en.pdf

The four registered series come from the PDF's Table 2 (defence expenditure,
million USD, current prices and exchange rates) and Table 3 (share of GDP):

    XS036  NATO Total - defence expenditure           (million_usd_current)
    XS037  NATO Total - defence expenditure share GDP (pct_gdp)
    XS038  NATO Europe and Canada - expenditure       (million_usd_current)
    XS039  NATO Europe and Canada - share GDP         (pct_gdp)

The per-country panel (32 allies, 792 data rows) rides along in the long CSV
for future expansion. 2024e/2025e are NATO estimates.

The bundled CSV (../bundled/nato/) is the canonical extract: a block-1-only
PyMuPDF text parse of the published PDF. Reproducing the extract from the PDF
requires the same block-1/block-2 split (the second "2025e" column header at
character offset 456 separates the primary measure from the constant-price /
real-change block); the parse is documented in dpr/D09_nato_dpr.md. This
script therefore: (1) downloads the PDF for the record, (2) copies the bundled
extract into data/raw/. Sanity anchors: NATO Total 2023 = $1,276,559M and
2.44% of GDP.

Output: anu/data/raw/nato/nato_defence_expenditure_2014_2025_long.csv
        anu/data/raw/nato/def-exp-2025-en.pdf   (source document)
Serves: XS036-XS039 (family: NATO)
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import requests

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw" / "nato"
BUNDLED = Path(__file__).resolve().parent.parent / "bundled" / "nato"
PDF_URL = ("https://www.nato.int/content/dam/nato/webready/documents/"
           "finance/def-exp-2025-en.pdf")


def main() -> int:
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    long_csv = BUNDLED / "nato_defence_expenditure_2014_2025_long.csv"
    if not long_csv.exists():
        print(f"L09: bundled extract missing: {long_csv}")
        return 1
    shutil.copy2(long_csv, RAW_DIR / long_csv.name)
    print(f"L09: staged bundled extract -> data/raw/nato/{long_csv.name}")

    pdf = RAW_DIR / "def-exp-2025-en.pdf"
    if pdf.exists() and pdf.stat().st_size > 1_000_000:
        print(f"L09: source PDF already present ({pdf.stat().st_size:,} B)")
        return 0
    try:
        r = requests.get(PDF_URL, timeout=180, headers={
            "User-Agent": "erwin-anu-replication/1.0 (research use)"})
        if r.status_code == 200 and len(r.content) > 1_000_000:
            pdf.write_bytes(r.content)
            print(f"L09: downloaded source PDF ({len(r.content):,} B)")
            return 0
        print(f"L09: PDF fetch returned HTTP {r.status_code}, {len(r.content):,} B "
              f"(continuing with the bundled extract)")
    except requests.RequestException as e:
        print(f"L09: PDF fetch failed ({type(e).__name__}); continuing with the "
              f"bundled extract")
    return 0


if __name__ == "__main__":
    sys.exit(main())
