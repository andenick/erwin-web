"""app/data_api.py — real-data series API for the Erwin Explore section.

Endpoints (read-only, over the published data package):
  GET /api/series-list  -> catalog from data_dictionary.csv
  GET /api/series/{sid} -> chart-ready traces from the chopped CSV/parquet

Handles the three chopped shapes: year-based (year,variable,value),
date-based (date,value), and country-panel (country,year,variable_name,value).
No fabrication — returns exactly the rows in the file; large panels are capped
to the top contributors and labeled honestly.
"""
from __future__ import annotations
import json
import os
from pathlib import Path
import pandas as pd
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

router = APIRouter(prefix="/api", tags=["data"])

# MUST honour ERWIN_WEB_PKG (same contract as app/main.py). Hardcoding a
# developer's local path makes every deployed request silently return an EMPTY
# catalog (HTTP 200, count 0) and 404 on every series, because that path does
# not exist inside the container. The fallback is therefore the CONTAINER mount
# path, so even an unset env var cannot reintroduce a machine-specific path.
PKG = Path(os.environ.get("ERWIN_WEB_PKG", "/data/Erwin_Web_v1.0.0"))
CHOPPED = PKG / "chopped"
DICT = PKG / "data_dictionary.csv"
MAX_TRACES = 12  # cap panels (e.g. SIPRI 174 countries) for readability


def _series_meta(sid: str) -> dict:
    if DICT.exists():
        dd = pd.read_csv(DICT)
        row = dd[dd["sid"] == sid]
        if not row.empty:
            r = row.iloc[0]
            return {
                "sid": sid,
                "title": str(r.get("display_name", sid)),
                "unit": str(r.get("units", "")),
                "category": str(r.get("category", "")),
                "start": r.get("start_year", ""),
                "end": r.get("end_year", ""),
            }
    return {"sid": sid, "title": sid, "unit": "", "category": ""}


@router.get("/series-list")
def series_list():
    if not DICT.exists():
        # Same shape as the success path — an empty catalog must not be
        # indistinguishable from a differently-shaped one to the caller.
        return JSONResponse({"count": 0, "by_category": {}, "error": "data package not found"})
    dd = pd.read_csv(DICT)
    out = []
    for _, r in dd.iterrows():
        out.append({
            "sid": r["sid"], "title": str(r.get("display_name", r["sid"])),
            "category": str(r.get("category", "")), "units": str(r.get("units", "")),
            "start": r.get("start_year", ""), "end": r.get("end_year", ""),
            "observations": r.get("observations", ""),
        })
    # group by category for the picker
    by_cat = {}
    for s in out:
        by_cat.setdefault(s["category"], []).append(s)
    return JSONResponse({"count": len(out), "by_category": by_cat})


@router.get("/series/{sid}")
def series_data(sid: str):
    src = CHOPPED / f"{sid}.csv"
    if not src.exists():
        raise HTTPException(404, f"no chopped data for {sid}")
    df = pd.read_csv(src)
    meta = _series_meta(sid)
    cols = set(df.columns)

    # x-axis column
    xcol = "date" if "date" in cols else ("year" if "year" in cols else None)
    if xcol is None:
        raise HTTPException(500, f"no x column in {sid}")
    ycol = "value" if "value" in cols else None
    if ycol is None:
        raise HTTPException(500, f"no value column in {sid}")

    # trace-grouping categorical
    cat_cols = [c for c in ("country", "variable", "variable_name") if c in cols]
    group_col = cat_cols[0] if cat_cols else None

    traces = []
    capped_note = None
    if group_col:
        groups = df[group_col].dropna().astype(str).unique().tolist()
        if len(groups) > MAX_TRACES:
            # cap: top MAX_TRACES by mean abs value
            means = df.groupby(group_col)[ycol].apply(lambda s: s.abs().mean())
            groups = means.sort_values(ascending=False).head(MAX_TRACES).index.astype(str).tolist()
            capped_note = f"Top {MAX_TRACES} of {len(df[group_col].unique())} {group_col}s (by mean |value|)"
        for g in groups:
            sub = df[df[group_col].astype(str) == g].sort_values(xcol)
            traces.append({
                "name": str(g),
                "x": sub[xcol].astype(str).tolist(),
                "y": [None if pd.isna(v) else float(v) for v in sub[ycol]],
            })
    else:
        sub = df.sort_values(xcol)
        traces.append({
            "name": meta.get("title", sid),
            "x": sub[xcol].astype(str).tolist(),
            "y": [None if pd.isna(v) else float(v) for v in sub[ycol]],
        })

    return JSONResponse({
        "sid": sid, "title": meta["title"], "unit": meta["unit"],
        "category": meta["category"], "x_label": xcol, "y_label": meta["unit"],
        "capped_note": capped_note, "n_points": int(len(df)), "traces": traces,
    })
