#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_web_manifest.py — enrich Erwin's WEB_MANIFEST.json with per-series facts.

WHY
---
The published manifest carried counts only. Every per-series fact the site needs —
does this series have a CSV, a Parquet, can it be charted, and if not why not — had
to be recomputed per request, which is how ``/api/series/D276`` came to burn
32.7 CPU-seconds per 200 requests. Worse, ``/data`` could not list per-series
download links at all, so the site shipped **zero** data links.

This tool does that work ONCE, on the workstation, and writes it into the package.
The serving box then only reads (RESOURCE_POLICY.md: no derivation on the box).

It also generates ``PROVENANCE.csv`` and ``TERMS.md``, which the kit's bundle
builder requires (an honest bundle must carry a license, a dictionary and a
provenance record or ``make_bundles.py`` refuses to build it).

The chartability verdict comes from ``app/shapes.py`` — the SAME module the API
uses at request time, so the manifest can never disagree with the served payload.

USAGE
    python tools/build_web_manifest.py --pkg <path to Erwin_Web_v1.0.0>
    python tools/build_web_manifest.py --pkg <...> --with-bundle   # after the zip exists

EXIT CODES
    0 written   2 usage / package not found
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import shapes  # noqa: E402  (needs the path insert above)

TERMS = """# Erwin data — terms of use

This package is a **compilation** of military and defense economics statistics
drawn from the public sources named, series by series, in `PROVENANCE.csv` and
`data_dictionary.csv`.

**The upstream sources keep their own terms.** Each series names the body that
published it — the Stockholm International Peace Research Institute (SIPRI), NATO,
the US Bureau of Economic Analysis, the US Bureau of Labor Statistics, the Federal
Reserve Bank of St. Louis (FRED), USAspending.gov, the US Department of Defense
comptroller, the World Bank (WDI), and Historical Statistics of the United States.
Consult that body for the terms that apply to that series. No term is asserted here
on any upstream publisher's behalf. SIPRI in particular requires attribution and
restricts commercial redistribution of its expenditure database — check SIPRI's own
terms before republishing those series.

**The compilation** — the series identifiers, the per-series files, the data
dictionary and the provenance record — is offered under **CC-BY-4.0**, as declared
in `CITATION.cff`. That grant covers this compilation only; it cannot and does not
re-license anyone else's underlying data.

It is a reconstruction: it can lag official revisions and can contain
reconstruction error, and it is not a substitute for the original source. For
authoritative figures, defer to the source named for that series.

**No warranty.** Provided as is.

Cite per `CITATION.cff`.
"""

#: llms.txt. Generated, never typed: the old one advertised "chopped CSV + parquet;
#: see WEB_MANIFEST.json and data_dictionary.csv" when the site served no file of
#: any kind and had no route for either name. EVERY url below must resolve —
#: check_cdf.py check (d) fetches them, and so does tools/check_llms_txt.py.
LLMS_TXT = """# Erwin — Defense Economics

> Military and defense economics: US federal defense spending, cross-country
> military expenditure (SIPRI), NATO burden-sharing, the arms industry and arms
> trade, defense employment, veterans' benefits, and defense-adjacent
> manufacturing profit rates. {published} published series, {obs:,} observations,
> {categories} categories, built with the Anu Framework.

Sources: SIPRI, NATO, BEA, BLS, FRED, USAspending.gov, US Department of Defense,
World Bank WDI, and Historical Statistics of the United States.

Formats: CSV and Parquet. JSON is not offered as a data format; the series
registry is served as metadata.

## Data
- [Whole dataset (zip, {bundle_bytes:,} bytes)](https://erwin.heterodata.org/downloads/data.zip): {csv} per-series CSV files and {parquet} Parquet files, plus the data dictionary, the provenance record, the terms of use and the citation file.
- [Data dictionary (CSV)](https://erwin.heterodata.org/downloads/data_dictionary.csv): one row per published series — name, category, units, frequency, coverage, source.
- [Provenance record (CSV)](https://erwin.heterodata.org/downloads/PROVENANCE.csv): per series, who published it, how it was constructed, and what shape the file is.
- [Bundle manifest (CSV)](https://erwin.heterodata.org/downloads/BUNDLE_MANIFEST.csv): every bundle member's byte count and SHA-256, and the bundle's own TOTAL.
- [Terms of use](https://erwin.heterodata.org/downloads/TERMS.md) and [citation](https://erwin.heterodata.org/downloads/CITATION.cff).
- Per-series files follow `/downloads/series/<id>.csv` and `/downloads/series/<id>.parquet`, e.g. [D028 as CSV](https://erwin.heterodata.org/downloads/series/D028.csv).

## Metadata
- [Series registry (JSON)](https://erwin.heterodata.org/metadata/series_registry.json): provenance, construction and triage per series. Metadata, not a data offering.
- [Web manifest (JSON)](https://erwin.heterodata.org/metadata/WEB_MANIFEST.json): the counts every page renders, so they can be checked.

## Pages
- [Explore](https://erwin.heterodata.org/explore): chart any of the {chartable} chartable series ({lines} as lines over time, {bars} as ranked bar charts).
- [Data](https://erwin.heterodata.org/data): every series with its own CSV and Parquet links, and the bulk bundle.
- [Methodology](https://erwin.heterodata.org/methodology): construction, units, limits, and what is withheld and why.
- [Code](https://erwin.heterodata.org/code) · [About](https://erwin.heterodata.org/about)

Site: https://erwin.heterodata.org
"""

#: Human-readable explanation per shape kind, for the site and the dictionary.
KIND_NOTE = {
    "time_series": "Time series — plotted as a line.",
    "time_series_wide": "Time series in wide form — one line per measure or group.",
    "cross_section": "Cross-section — a single-vintage snapshot, plotted as a ranked bar chart.",
    "empty": "The per-series file has headers and no data rows.",
    "not_chartable": "No time column and no numeric measure could be identified.",
    "unreadable": "The per-series file could not be parsed.",
    "no_file": "No per-series time-series file: cross-sectional table, documented in the dictionary.",
}


def _num(v, default=None):
    try:
        if v is None or v != v:  # NaN
            return default
        return int(v)
    except (TypeError, ValueError):
        return default


def build(pkg: Path, with_bundle: bool) -> dict:
    import pandas as pd

    man = json.loads((pkg / "WEB_MANIFEST.json").read_text(encoding="utf-8"))
    dd = pd.read_csv(pkg / "data_dictionary.csv")
    chopped, parquet = pkg / "chopped", pkg / "chopped_parquet"

    series: list[dict] = []
    kinds: dict[str, int] = {}
    obs_total = 0

    for rec in dd.to_dict("records"):
        sid = str(rec["sid"])
        csv_path, pq_path = chopped / f"{sid}.csv", parquet / f"{sid}.parquet"
        row = {
            "sid": sid,
            "display_name": str(rec.get("display_name") or sid),
            "category": str(rec.get("category") or "other"),
            "subcategory": str(rec.get("subcategory") or ""),
            "units": str(rec.get("units") or ""),
            "frequency": str(rec.get("frequency") or ""),
            "source": str(rec.get("source") or ""),
            "content_type": str(rec.get("content_type") or ""),
            "start_year": _num(rec.get("start_year")),
            "end_year": _num(rec.get("end_year")),
            "observations": _num(rec.get("observations"), 0),
            "has_csv": csv_path.is_file(),
            "has_parquet": pq_path.is_file(),
            "csv_relpath": f"chopped/{sid}.csv" if csv_path.is_file() else None,
            "parquet_relpath": f"chopped_parquet/{sid}.parquet" if pq_path.is_file() else None,
            "csv_bytes": csv_path.stat().st_size if csv_path.is_file() else 0,
            "parquet_bytes": pq_path.stat().st_size if pq_path.is_file() else 0,
            "csv_href": f"/downloads/series/{sid}.csv" if csv_path.is_file() else None,
            "parquet_href": f"/downloads/series/{sid}.parquet" if pq_path.is_file() else None,
        }
        if csv_path.is_file():
            spec = shapes.describe(csv_path)
            row.update({
                "kind": spec["kind"],
                "chartable": bool(spec.get("chartable")),
                "chart_kind": spec.get("chart_kind"),
                "rows": spec.get("rows", 0),
                "x_col": spec.get("x_col"),
                "y_col": spec.get("y_col"),
                "group_col": spec.get("group_col"),
                "shape_note": spec.get("reason") or KIND_NOTE.get(spec["kind"], ""),
                "header_note": spec.get("header_note"),
            })
            obs_total += int(spec.get("rows", 0))
        else:
            row.update({
                "kind": "no_file", "chartable": False, "chart_kind": None,
                "rows": 0, "x_col": None, "y_col": None, "group_col": None,
                "shape_note": KIND_NOTE["no_file"], "header_note": None,
            })
        kinds[row["kind"]] = kinds.get(row["kind"], 0) + 1
        series.append(row)

    counts = dict(man.get("counts", {}))
    counts.update({
        "series_published": len(series),
        "chopped_csv": sum(1 for s in series if s["has_csv"]),
        "chopped_parquet": sum(1 for s in series if s["has_parquet"]),
        "series_chartable": sum(1 for s in series if s["chartable"]),
        "series_time_series": kinds.get("time_series", 0) + kinds.get("time_series_wide", 0),
        "series_cross_section": kinds.get("cross_section", 0),
        "series_no_file": kinds.get("no_file", 0),
        "series_not_chartable": sum(1 for s in series if not s["chartable"]),
        "observations_total": obs_total,
        "data_dictionary_rows": len(series),
        "categories": len({s["category"] for s in series}),
    })
    man["counts"] = counts
    man["series"] = series
    man["by_kind"] = kinds
    man["formats"] = ["csv", "parquet"]
    man["generated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    man["excluded_note"] = (
        "series_total (%s) minus series_published (%s) = %s series carrying "
        "publish:false. Of the %s published series, %s have a per-series CSV + "
        "Parquet download and %s (%s) is a cross-sectional table with no "
        "time-series file — it is still fully described in data_dictionary.csv and "
        "series_registry.json, and it is in the bulk bundle's dictionary. %s "
        "published series can be charted: %s as lines, %s as ranked bar charts "
        "(single-vintage cross-sections)." % (
            counts.get("series_total"), counts["series_published"],
            counts.get("excluded"), counts["series_published"],
            counts["chopped_csv"],
            counts["series_no_file"],
            ", ".join(s["sid"] for s in series if s["kind"] == "no_file") or "none",
            counts["series_chartable"], counts["series_time_series"],
            counts["series_cross_section"]))
    # Name the excluded series. This tool reads the PUBLISH-FILTERED registry, so it
    # cannot discover them itself; generate_web_package.py records them in
    # counts.excluded_sids. Withholding the names is the weaker claim: two of them
    # (XS012/XS013) were published and charted until 2026-07-30.
    if counts.get("excluded_sids"):
        man["excluded_note"] += (
            " The publish:false series are %s — see their triage.reason in the "
            "internal registry for why each is withheld."
            % ", ".join(counts["excluded_sids"]))

    # --- companions the honest-bundle rule requires -----------------------------
    (pkg / "TERMS.md").write_text(TERMS, encoding="utf-8")
    with (pkg / "PROVENANCE.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["sid", "display_name", "source", "construction", "units",
                    "frequency", "first_year", "last_year", "observations",
                    "rows_in_file", "kind", "shape_note"])
        for s in series:
            src_rec = dd[dd["sid"] == s["sid"]].iloc[0]
            constr = src_rec.get("construction")
            w.writerow([s["sid"], s["display_name"], s["source"],
                        "" if constr != constr else constr, s["units"],
                        s["frequency"], s["start_year"], s["end_year"],
                        s["observations"], s["rows"], s["kind"], s["shape_note"]])

    # --- bundle facts, read from the artifacts, never typed ---------------------
    man["bundles"] = _bundle_block(pkg)

    # --- llms.txt, generated from the same numbers -------------------------------
    b = man.get("bundles", {}).get("data") or {}
    (pkg / "llms.txt").write_text(LLMS_TXT.format(
        published=counts["series_published"],
        obs=counts["observations_total"],
        categories=counts["categories"],
        csv=counts["chopped_csv"],
        parquet=counts["chopped_parquet"],
        chartable=counts["series_chartable"],
        lines=counts["series_time_series"],
        bars=counts["series_cross_section"],
        bundle_bytes=b.get("manifest_total_bytes") or b.get("bytes") or 0,
    ), encoding="utf-8")

    return man


def _bundle_block(pkg: Path) -> dict:
    z = pkg / "bundles" / "data" / "erwin_data_v1.zip"
    bm = pkg / "bundles" / "data" / "BUNDLE_MANIFEST.csv"
    if not z.is_file():
        return {}
    total = None
    members = 0
    if bm.is_file():
        with bm.open(encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                if (row.get("arcname") or "").strip().upper() == "TOTAL":
                    try:
                        total = int(row["bytes"])
                    except (KeyError, TypeError, ValueError):
                        total = None
                else:
                    members += 1
    return {
        "data": {
            "href": "/downloads/data.zip",
            "filename": z.name,
            "bytes": z.stat().st_size,
            # The label authority. check_cdf.py check (e) compares any on-page
            # data-cdf-size against THIS number, so the page must render it and
            # never a typed literal.
            "manifest_total_bytes": total,
            "members": members,
            "manifest_href": "/downloads/BUNDLE_MANIFEST.csv",
        }
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pkg", required=True, help="path to Erwin_Web_v1.0.0")
    ap.add_argument("--with-bundle", action="store_true",
                    help="also record the built bundle's exact byte size")
    args = ap.parse_args(argv)
    pkg = Path(args.pkg)
    if not (pkg / "WEB_MANIFEST.json").is_file():
        print("ERROR: no WEB_MANIFEST.json under %s" % pkg, file=sys.stderr)
        return 2
    man = build(pkg, args.with_bundle)
    (pkg / "WEB_MANIFEST.json").write_text(
        json.dumps(man, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    c = man["counts"]
    print("WEB_MANIFEST.json: %d series | csv %d parquet %d | chartable %d "
          "(line %d, bar %d) | not chartable %d | obs %d"
          % (c["series_published"], c["chopped_csv"], c["chopped_parquet"],
             c["series_chartable"], c["series_time_series"],
             c["series_cross_section"], c["series_not_chartable"],
             c["observations_total"]))
    if man.get("bundles", {}).get("data"):
        b = man["bundles"]["data"]
        print("bundle: %s  %d bytes (manifest TOTAL %s, %d members)"
              % (b["filename"], b["bytes"], b["manifest_total_bytes"], b["members"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
