#!/usr/bin/env python3
"""
P02: Compute D300 - profit share of value added for BEA industry 3364OT
(other transportation equipment, including civilian and military production).

    D300[t] = D298[t] / D299[t]
            = gross operating surplus / value added   (current dollars)

Formula fidelity (the no-lazy-splices rule): a formula series is never spliced
by growth rate - the components are extended and the ratio recomputed. This
script recomputes D300 from the FINAL D298/D299 files, so any component update
flows through automatically.

Anchors for scale sanity (current-dollar billions, BEA GDP-by-Industry T6):
1997 value added = 62.5, GOS = 14.8 -> share 0.2368. Values are ratios in
[0, 1]; anything outside [0, 1.5] fails (GOS can slightly exceed VA in
downturns via CFC, but never by much).

Output: anu/data/final/D300.csv
Serves: D300 (family: BEA profit rates)
"""
from __future__ import annotations

import csv
import math
import sys
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent
FINAL = PKG / "data" / "final"


def load_component(sid: str, variable: str) -> tuple[dict[int, float], str]:
    src = FINAL / f"{sid}.csv"
    if not src.exists():
        raise FileNotFoundError(f"{src} missing - run P01 (and the BEA "
                                f"fetcher) first")
    out: dict[int, float] = {}
    sources = set()
    with src.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row.get("variable") != variable:
                continue
            year = int(row["year"])
            value = float(row["value"])
            if year in out or not math.isfinite(value):
                raise ValueError(f"{sid}: duplicate year or invalid value in {year}")
            if row.get("unit") != "billions_usd":
                raise ValueError(f"{sid}: expected billions_usd")
            sources.add(row["source"])
            out[year] = value
    if not out:
        raise ValueError(f"{src}: no rows with variable={variable!r}")
    if len(sources) != 1 or not all(sources):
        raise ValueError(f"{sid}: expected one identified data release")
    return out, sources.pop()


def main() -> int:
    gos, gos_source = load_component("D298", "gross_operating_surplus")
    va, va_source = load_component("D299", "value_added")
    if gos.keys() != va.keys() or gos_source != va_source:
        raise ValueError("D298 and D299 must have matching years and release labels")
    if min(va.values()) <= 0:
        raise ValueError("D299 must be positive")
    years = sorted(gos)
    rows = []
    bad = 0
    for y in years:
        share = gos[y] / va[y]
        if not (0.0 <= share <= 1.5):
            print(f"P02: {y} share {share:.4f} outside [0, 1.5] - scale error?")
            bad += 1
        rows.append({
            "year": y, "variable": "profit_share_of_value_added",
            "value": round(share, 4), "unit": "ratio",
            "source": f"{gos_source}, 3364OT GOS/VA from D298/D299",
        })
    if bad:
        return 1
    out = FINAL / "D300.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["year", "variable", "value", "unit",
                                          "source"])
        w.writeheader()
        w.writerows(rows)
    anchor = rows[0]
    print(f"P02: {len(rows)} years -> {out.name} "
          f"(first: {anchor['year']} share={anchor['value']}; "
          f"anchor check: 1997 expected 0.2368)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
