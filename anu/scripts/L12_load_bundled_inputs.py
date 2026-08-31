#!/usr/bin/env python3
"""
L12: Stage bundled historical inputs (HSUS + BEA legacy snapshot).

Some inputs cannot be re-fetched from a live API at their original vintage:

  HSUS Bicentennial (1975), Ch. Y  - XS030, XS031, XS032 (military personnel
      1789-1810), XS035 (war costs by conflict, 9 wars 1775-Vietnam).
      Public-domain scanned PDF at
      https://www.census.gov/library/publications/1975/compendia/hist_stats_colonial-1970.html
      The bundled CSVs are OCR table extractions of that PDF (0.95 table
      confidence); continuation pages 1811-1970 were not extracted as tables -
      see dpr/D12_hsus_defense_dpr.md for scope and limits.

  HSUS Millennial (2006)  - XS033 (federal defense expenditure 1791-1970),
      XS034 (veterans' compensation and pensions). Tables Ea636-643 from
      https://hsus.cambridge.org/HSUSWeb/ (copyright Cambridge University
      Press 2006; extracted for scholarly reproduction - check the DPR for
      terms before redistributing further).

  BEA NIPA 2000 snapshot   - D297: a 2000Q1-2000Q4 defense/nondefense line
      extract taken from a 2025-09-29 vintage snapshot; superseded for live
      use by the BEA API series (D276-D280) and staged by L06.

Staged by this script from ../bundled/ into data/raw/ so that P01_harmonise
sees one uniform raw tree.

Output: anu/data/raw/hsus/*, anu/data/raw/bea/bea_nipa_defense_2000_snapshot.csv
Serves: XS030-XS035, D297
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

BUNDLED = Path(__file__).resolve().parent.parent / "bundled"
RAW = Path(__file__).resolve().parent.parent / "data" / "raw"

TARGETS = [
    (BUNDLED / "hsus", RAW / "hsus"),
    (BUNDLED / "bea" / "bea_nipa_defense_2000_snapshot.csv",
     RAW / "bea" / "bea_nipa_defense_2000_snapshot.csv"),
]


def main() -> int:
    n = 0
    for src, dest in TARGETS:
        if src.is_dir():
            dest.mkdir(parents=True, exist_ok=True)
            for f in sorted(src.glob("*.csv")):
                shutil.copy2(f, dest / f.name)
                n += 1
            print(f"L12: staged {len(list(src.glob('*.csv')))} files -> {dest}")
        elif src.is_file():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
            n += 1
            print(f"L12: staged {src.name} -> {dest}")
        else:
            print(f"L12: WARNING - missing bundled input {src}")
    print(f"L12 done: {n} files staged.")
    return 0 if n else 1


if __name__ == "__main__":
    sys.exit(main())
