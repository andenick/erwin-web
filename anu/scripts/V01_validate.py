#!/usr/bin/env python3
"""
V01: Validate the final output against the series_registry.json contract.

Checks (exit non-zero on any failure):
  1. PRESENCE  - every publish:true series with status "loaded" has
                 data/final/<sid>.csv; quarantined series must NOT.
  2. COUNT     - number of final files equals the publishable registry count.
  3. UNITS     - every registry entry declares a non-empty unit; the formula
                 series D300 must lie in [0, 1.5] everywhere.
  4. COVERAGE  - for time-axis families, the actual first/last year must
                 overlap the declared coverage (fail if disjoint; warn on
                 vintage drift at either end).
  5. REFVALS   - year-keyed anchor values published in the DPRs must
                 reproduce within tolerance (scale/unit regression guards).

The refvals are honest published figures from the source documents (SIPRI
workbook header values, NATO press-release totals, OMB outlays, BEA
industry levels) - not internal benchmarks.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent
FINAL = PKG / "data" / "final"

#: (sid, year, expected, tolerance, what) - all documented in the DPRs.
REFVALS = [
    ("D298", 1997, 14.8, 0.05, "BEA 3364OT gross operating surplus, $bn"),
    ("D299", 1997, 62.5, 0.05, "BEA 3364OT value added, $bn"),
    ("D300", 1997, 0.2368, 0.01, "profit share GOS/VA (P02-recomputed)"),
    ("D310", 2024, 826300.0, 0.02, "OMB Function-050 outlays, $m"),
    ("XS014", 2024, 679.2, 0.03, "SIPRI Top-100 arms revenue, $bn current"),
    ("XS036", 2023, 1276559.0, 0.02, "NATO total defence expenditure, $m"),
    ("XS037", 2023, 2.44, 0.05, "NATO total defence expenditure, % GDP"),
]

#: SIPRI Milex anchors come from the workbook header values quoted in D03.
SIPRI_ANCHORS = [
    ("XS001", "United States of America", 2024, 1004901.0, 0.03,
     "SIPRI US milex, $m current"),
    ("XS003", "United States of America", 2020, 3.6416, 0.05,
     "SIPRI US milex share of GDP, %"),
]


def year_range(path: Path) -> tuple[int, int] | None:
    years: list[int] = []
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        cols = reader.fieldnames or []
        key = None
        for c in ("year", "date", "TimePeriod", "observation_date"):
            if c in cols:
                key = c
                break
        if key is None:
            return None
        for row in reader:
            m = re.search(r"(1[6-9]\d{2}|20\d{2})", str(row.get(key, "")))
            if m:
                years.append(int(m.group(1)))
    if not years:
        return None
    return min(years), max(years)


def lookup(path: Path, year: int, value_cols=("value", "DataValue"),
           where=None) -> float | None:
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            ycol = next((c for c in ("year", "date", "TimePeriod")
                         if c in row), None)
            if ycol is None:
                continue
            m = re.search(r"(1[6-9]\d{2}|20\d{2})", str(row.get(ycol, "")))
            if not m or int(m.group(1)) != year:
                continue
            if where and not all(str(row.get(k, "")) == v for k, v in where.items()):
                continue
            for c in value_cols:
                if c in row and row[c] not in ("", None):
                    try:
                        return float(str(row[c]).replace(",", ""))
                    except ValueError:
                        continue
    return None


def main() -> int:
    reg = json.loads((PKG / "series_registry.json").read_text(encoding="utf-8"))
    failures: list[str] = []
    warnings: list[str] = []

    publishable = [s for s in reg["series"]
                   if s.get("publish", True) and s.get("status") == "loaded"]
    quarantined = [s for s in reg["series"]
                   if not s.get("publish", True) or s.get("status") == "data_unavailable"]

    # 1. presence + 2. count
    present = 0
    for s in publishable:
        p = FINAL / f"{s['series_id']}.csv"
        if not p.exists():
            failures.append(f"presence: {s['series_id']} missing {p.name}")
        elif p.stat().st_size < 30:
            failures.append(f"presence: {s['series_id']} file ~empty")
        else:
            present += 1
    for s in quarantined:
        p = FINAL / f"{s['series_id']}.csv"
        if p.exists():
            failures.append(f"quarantine: {s['series_id']} has output but is "
                            f"withheld (publish:false)")
    actual = len(list(FINAL.glob("D*.csv"))) + len(list(FINAL.glob("XS*.csv")))
    if actual != len(publishable):
        failures.append(f"count: {actual} final files vs {len(publishable)} "
                        f"publishable series")

    # 3. units
    for s in reg["series"]:
        if not (s.get("units") or "").strip():
            failures.append(f"units: {s['series_id']} declares no unit")

    # 4. coverage + D300 range
    for s in publishable:
        p = FINAL / f"{s['series_id']}.csv"
        if not p.exists():
            continue
        rng = year_range(p)
        if rng is None:
            continue
        declared = (int(s["coverage"]["start"] or 0), int(s["coverage"]["end"] or 0))
        if declared[0] and rng[1] < declared[0]:
            failures.append(f"coverage: {s['series_id']} ends {rng[1]} before "
                            f"declared start {declared[0]}")
        if declared[1] and rng[0] > declared[1]:
            failures.append(f"coverage: {s['series_id']} starts {rng[0]} after "
                            f"declared end {declared[1]}")
        for end, tag in ((rng[0], "start"), (rng[1], "end")):
            ref = declared[0] if tag == "start" else declared[1]
            if ref and abs(end - ref) > 2:
                warnings.append(f"coverage: {s['series_id']} {tag} year {end} vs "
                                f"declared {ref} (vintage drift)")
        if s["series_id"] == "D300":
            with p.open(encoding="utf-8-sig", newline="") as f:
                for row in csv.DictReader(f):
                    try:
                        v = float(row["value"])
                    except (KeyError, ValueError):
                        continue
                    if not 0.0 <= v <= 1.5:
                        failures.append(f"units: D300 value {v} outside [0, 1.5] "
                                        f"at year {row.get('year')}")

    # 5. refvals
    for sid, year, expected, tol, what in REFVALS:
        p = FINAL / f"{sid}.csv"
        if not p.exists():
            warnings.append(f"refval: {sid} not present - anchor skipped")
            continue
        vcols = (("top100_arms_revenue_current_usd_billions",)
                 if sid == "XS014" else ("value", "DataValue"))
        got = lookup(p, year, value_cols=vcols)
        if got is None:
            warnings.append(f"refval: {sid} has no {year} row - anchor skipped")
            continue
        if abs(got - expected) > tol * max(abs(expected), 1e-9):
            failures.append(f"refval: {sid}[{year}] = {got:,} vs expected "
                            f"{expected:,} (+/-{tol:.0%}) - {what}")
        else:
            print(f"refval OK: {sid}[{year}] = {got:,} ({what})")
    for sid, country, year, expected, tol, what in SIPRI_ANCHORS:
        p = FINAL / f"{sid}.csv"
        if not p.exists():
            warnings.append(f"refval: {sid} not present - anchor skipped")
            continue
        got = lookup(p, year, where={"country": country})
        if got is None:
            warnings.append(f"refval: {sid} {country}/{year} row missing - "
                            f"anchor skipped")
            continue
        if abs(got - expected) > tol * max(abs(expected), 1e-9):
            failures.append(f"refval: {sid}[{country},{year}] = {got:,} vs "
                            f"expected {expected:,} (+/-{tol:.0%}) - {what}")
        else:
            print(f"refval OK: {sid}[{country},{year}] = {got:,} ({what})")

    print()
    for w in warnings:
        print(f"WARN  {w}")
    if failures:
        print()
        for x in failures:
            print(f"FAIL  {x}")
        print(f"\nV01: FAILED - {len(failures)} failure(s), "
              f"{len(warnings)} warning(s)")
        return 1
    print(f"\nV01: PASS - {present}/{len(publishable)} publishable series "
          f"present, refvals reproduced, {len(warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
