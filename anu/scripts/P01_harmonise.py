#!/usr/bin/env python3
"""
P01: Harmonise raw fetches into the per-series final output.

Registry-driven: reads ../series_registry.json and emits data/final/<sid>.csv
for every publishable series whose raw input exists, in the same per-family
shapes the site serves. No value transformations beyond the documented ones:

  - FRED: fredgraph CSV -> (date, value); values untouched.
  - WDI: full panel filtered to the series' own indicator code. (The deployed
    site package carries the full 6-indicator panel in every WDI file; this
    package emits one indicator per series ID - a documented packaging
    divergence, not a data difference.)
  - SIPRI Milex: long panel filtered to the series' sheet/variable; the x100
    percent rescale already happened at parse time (L03).
  - SIPRI Arms: company panel (XS010/XS011) and aggregate totals (XS014/XS015)
    passed through whole - the series IS the panel.
  - BLS: employment CSV filtered to the series' CES id.
  - BEA NIPA: each series IS the whole table extract - passthrough.
  - NATO: long panel filtered to (aggregate, measure).
  - HSUS / OMB / DoD / BEA-snapshot: bundled extracts passed through, with
    the war-costs table filtered for XS035.
  - Profit rates (D298/D299): year/value long from the GDP-by-Industry
    component file; D300 is computed by P02, never spliced.

Usage: python scripts/P01_harmonise.py [--lenient]
Exit code 1 if any publishable series has no output after the run (unless
--lenient), 2 if the registry is unreadable.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent
RAW = PKG / "data" / "raw"
FINAL = PKG / "data" / "final"

NATO_FILTERS = {
    "XS036": ("NATO Total", "defence_expenditure"),
    "XS037": ("NATO Total", "defence_expenditure_share_gdp"),
    "XS038": ("NATO Europe and Canada", "defence_expenditure"),
    "XS039": ("NATO Europe and Canada", "defence_expenditure_share_gdp"),
}
DOD_FILES = {
    "D288": "m1_display_FY_2027_Total.csv",
    "D289": "o1_display_FY_2027_Total.csv",
    "D290": "p1_display_FY_2027_Total.csv",
    "D291": "r1_display_FY_2027_Total.csv",
    "D292": "c1_display_FY_2027.csv",
    "D293": "rf1_display_FY_2027_Total.csv",
}
BEA_TABLES = {
    "D276": "T10505_Q.csv",
    "D277": "T31600_A.csv",
    "D278": "T31700_A.csv",
    "D279": "T31800A_A.csv",
    "D280": "T31800B_A.csv",
}


def read_csv(path: Path) -> tuple[list[str], list[dict]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        r = csv.DictReader(f)
        return list(r.fieldnames or []), list(r)


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def emit_fred(sid: str, src_id: str) -> bool:
    src = RAW / "fred" / f"{sid}_{src_id}.csv"
    if not src.exists():
        return False
    fields, rows = read_csv(src)
    if not rows or len(fields) < 2:
        return False
    out_rows = [{"date": r[fields[0]], "value": r[fields[1]]} for r in rows]
    write_csv(FINAL / f"{sid}.csv", ["date", "value"], out_rows)
    return True


def emit_wdi(sid: str, indicator: str) -> bool:
    src = RAW / "wdi" / "wdi_military_long.csv"
    if not src.exists():
        return False
    fields, rows = read_csv(src)
    keep = [r for r in rows if r.get("Indicator Code") == indicator]
    if not keep:
        return False
    write_csv(FINAL / f"{sid}.csv", fields, keep)
    return True


def emit_sipri_milex(sid: str, sheet: str) -> bool:
    src = RAW / "sipri" / "sipri_milex_long.csv"
    if not src.exists():
        return False
    fields, rows = read_csv(src)
    keep = [r for r in rows if r.get("variable_name") == sheet]
    if not keep:
        return False
    write_csv(FINAL / f"{sid}.csv",
              ["country", "year", "variable_name", "value", "unit"], keep)
    return True


def emit_passthrough(sid: str, rel: str) -> bool:
    src = RAW / rel
    if not src.exists():
        return False
    fields, rows = read_csv(src)
    if not rows:
        return False
    write_csv(FINAL / f"{sid}.csv", fields, rows)
    return True


def emit_bls(sid: str, ces_id: str) -> bool:
    src = RAW / "bls" / "bls_defense_employment.csv"
    if not src.exists():
        return False
    fields, rows = read_csv(src)
    keep = [r for r in rows if r.get("series_id") == ces_id]
    if not keep:
        return False
    write_csv(FINAL / f"{sid}.csv", fields, keep)
    return True


def emit_nato(sid: str) -> bool:
    src = RAW / "nato" / "nato_defence_expenditure_2014_2025_long.csv"
    if not src.exists() or sid not in NATO_FILTERS:
        return False
    country, measure = NATO_FILTERS[sid]
    fields, rows = read_csv(src)
    keep = [r for r in rows
            if r.get("country") == country and r.get("measure") == measure]
    if not keep:
        return False
    out_fields = ["year", "variable", "value", "unit", "source"]
    out_rows = [{
        "year": r["year"], "variable": measure, "value": r["value"],
        "unit": r.get("unit", ""), "source": r.get("source", ""),
    } for r in keep]
    write_csv(FINAL / f"{sid}.csv", out_fields, out_rows)
    return True


def emit_hsus(sid: str) -> bool:
    if sid == "XS035":
        src = RAW / "hsus" / "hsus_defense_long.csv"
        if not src.exists():
            return False
        fields, rows = read_csv(src)
        keep = [r for r in rows if r.get("table_id") == "hsus_chY_p073_war_costs"]
        if not keep:
            return False
        out_fields = ["year", "variable", "value", "unit", "table_id"]
        write_csv(FINAL / f"{sid}.csv", out_fields, keep)
        return True
    return emit_passthrough(sid, f"hsus/{sid}.csv")


def emit_profit_component(sid: str, match_kw: str, variable: str) -> bool:
    src = RAW / "bea" / "bea_3364ot_components.csv"
    if not src.exists():
        return False
    _, rows = read_csv(src)
    # In GDP-by-Industry T6 the value-added row is labelled with the industry
    # name ('Other transportation equipment'); components carry their own
    # labels ('Gross operating surplus', ...). match_kw is lowercase.
    keep = [r for r in rows if match_kw in (r.get("Indicator") or "").lower()]
    if not keep:
        return False
    out_fields = ["year", "variable", "value", "unit", "source"]
    out_rows = []
    for r in sorted(keep, key=lambda x: x.get("Year", "")):
        try:
            value = float(str(r.get("DataValue", "")).replace(",", ""))
        except ValueError:
            continue
        out_rows.append({
            "year": r.get("Year", ""), "variable": variable,
            "value": value, "unit": "billions_usd",
            "source": r.get("source") or "BEA GDPbyIndustry 3364OT T6 (public replication fetch)",
        })
    if not out_rows:
        return False
    write_csv(FINAL / f"{sid}.csv", out_fields, out_rows)
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--lenient", action="store_true",
                    help="do not fail when some series are missing")
    args = ap.parse_args()

    reg_path = PKG / "series_registry.json"
    try:
        reg = json.loads(reg_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"P01: cannot read registry: {e}")
        return 2

    FINAL.mkdir(parents=True, exist_ok=True)
    done: list[str] = []
    skipped_quarantined: list[str] = []
    missing: list[str] = []

    for s in reg["series"]:
        sid = s["series_id"]
        script = " ".join(s["construction"]["scripts"])
        src_id = s.get("family_source_id", "")
        ok = False
        if not s.get("publish", True) or s.get("status") == "data_unavailable":
            skipped_quarantined.append(sid)
            continue
        if "L01_fetch_fred" in script:
            ok = emit_fred(sid, src_id)
        elif "L02_fetch_wdi" in script:
            ok = emit_wdi(sid, src_id)
        elif "L03_fetch_sipri_milex" in script:
            ok = emit_sipri_milex(sid, src_id)
        elif "L04_fetch_sipri_arms" in script:
            rel = ("sipri/sipri_arms_industry_companies.csv"
                   if sid in ("XS010", "XS011")
                   else "sipri/sipri_arms_industry_totals.csv")
            ok = emit_passthrough(sid, rel)
        elif "L05_fetch_dod" in script:
            ok = emit_passthrough(sid, f"dod/{DOD_FILES[sid]}")
        elif "L06_fetch_bea_nipa" in script:
            ok = emit_passthrough(sid, f"bea/{BEA_TABLES[sid]}")
        elif "L07_fetch_bea_profit" in script:
            if sid == "D298":
                ok = emit_profit_component(sid, "gross operating surplus",
                                           "gross_operating_surplus")
            elif sid == "D299":
                ok = emit_profit_component(sid, "other transportation equipment",
                                           "value_added")
            # D300 is computed by P02 from D298/D299 - never here.
        elif "L08_fetch_bls" in script:
            ok = emit_bls(sid, src_id)
        elif "L09_fetch_nato" in script:
            ok = emit_nato(sid)
        elif "L10_fetch_omb" in script:
            ok = emit_passthrough(sid, f"omb/{sid}.csv")
        elif "L12_load_bundled" in script:
            if sid == "D297":
                ok = False  # publish:false - already skipped above
            else:
                ok = emit_hsus(sid)
        if sid == "D300":
            ok = False  # computed by P02 after D298/D299 exist
        if ok:
            done.append(sid)
        else:
            missing.append(sid)

    print(f"P01: {len(done)} series written -> data/final/")
    print(f"P01: {len(skipped_quarantined)} unpublished/quarantined series skipped "
          f"({', '.join(skipped_quarantined)})")
    if missing:
        print(f"P01: {len(missing)} series have no output yet: "
              f"{', '.join(missing[:20])}{' ...' if len(missing) > 20 else ''}")
        print("     (D300 is expected here until P02 runs; run the missing "
              "family's L## loader first.)")
        hard_missing = [s for s in missing if s != "D300"]
        if hard_missing and not args.lenient:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
