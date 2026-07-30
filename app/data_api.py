"""app/data_api.py — read-only JSON API over the published Erwin data package.

Endpoints
  GET /api/series-list            catalog from data_dictionary.csv, grouped by category
  GET /api/series/{sid}           chart-ready payload for one series
  GET /api/series/{sid}?measure=X select which numeric column to chart (wide files)

CONTRACTS THIS MODULE HOLDS (defect ERW-DATA-3, 2026-07-29)
-----------------------------------------------------------
1. **No 5xx for a data-shape reason, ever.** A series that cannot be drawn returns
   HTTP 200 with ``chartable: false`` and a ``reason`` string the frontend renders.
   20 of 330 series used to return ``500 {"detail":"no x column in D276"}``
   deterministically; a 500 claims the server is broken when the truth was "this
   file is a cross-section". Shape handling lives in ``app/shapes.py``.
2. **A missing per-series file is a 200, not a 404.** XS035 is a published series
   that legitimately has no chopped CSV (it is cross-sectional and was excluded
   from the per-series download set by the Anu publish step). It is in the
   catalog, so 404 on it read as a broken catalog. It now answers 200 with the
   reason and a pointer to the dictionary. Only an sid that is not a published
   series at all gets a 404.
3. **Read the dictionary once, not once per request.** The old handler re-read the
   70 KB ``data_dictionary.csv`` AND the 19,030-row D276 CSV on every hit — the
   review sweep measured 32.7 CPU-seconds and 197 MiB for 200 requests to a single
   endpoint. Both are cached on file mtime, so a fresh package still invalidates.
4. **The data root comes from ``app/package.py`` and nowhere else.**
"""
from __future__ import annotations

from functools import lru_cache
from typing import Any

import pandas as pd
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse

from app import package, shapes

router = APIRouter(prefix="/api", tags=["data"])

#: How many series payloads to keep hot. 330 small payloads is a few MB; the
#: container has a 1 GiB limit and 2 workers, so this is comfortably inside it and
#: removes the repeated parse of the large BEA files entirely.
PAYLOAD_CACHE = 384


# ------------------------------------------------------------------ catalogue -

@lru_cache(maxsize=1)
def _dictionary_cached(mtime: float) -> pd.DataFrame:
    return pd.read_csv(package.DICTIONARY)


def dictionary() -> pd.DataFrame | None:
    """The data dictionary, parsed once per package version."""
    try:
        return _dictionary_cached(package.DICTIONARY.stat().st_mtime)
    except Exception:
        return None


def _plain(v: Any) -> Any:
    """Coerce a pandas/numpy scalar to something ``json.dumps`` accepts.

    ``pd.read_csv`` yields ``numpy.int64`` for ``start_year``, and starlette's
    ``JSONResponse`` uses the stdlib encoder, which raises ``TypeError: Object of
    type int64 is not JSON serializable`` — an HTTP 500 for a *serialisation*
    reason, which is precisely the failure mode this module exists to eliminate.
    ``NaN`` becomes ``null`` rather than the non-standard bare ``NaN`` literal.
    """
    if v is None:
        return None
    if isinstance(v, (str, bool)):
        return v
    if isinstance(v, float) and v != v:
        return None
    item = getattr(v, "item", None)
    if callable(item) and not isinstance(v, (int, float)):
        try:
            v = item()
        except (ValueError, TypeError):
            return str(v)
    if isinstance(v, float) and v != v:
        return None
    if isinstance(v, (int, float, str, bool)):
        return v
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if pd.isna(v):
        return None
    return str(v)


def _rows() -> list[dict[str, Any]]:
    dd = dictionary()
    if dd is None:
        return []
    keep = ["sid", "display_name", "category", "subcategory", "units", "frequency",
            "start_year", "end_year", "observations", "source", "content_type",
            # names WHICH column a wide file's series is about — see _payload_cached
            "source_series_id"]
    have = [c for c in keep if c in dd.columns]
    out = []
    for rec in dd[have].to_dict("records"):
        out.append({k: ("" if _plain(v) is None else _plain(v)) for k, v in rec.items()})
    return out


@lru_cache(maxsize=1)
def _catalog_cached(mtime: float) -> dict:
    idx = package.series_index()
    rows = _rows()
    for r in rows:
        m = idx.get(r["sid"], {})
        # `chartable` lets the picker mark a series honestly BEFORE it is fetched,
        # so a visitor is never surprised by a chart that will not draw.
        r["chartable"] = bool(m.get("chartable", True))
        r["kind"] = m.get("kind", "")
        r["has_csv"] = bool(m.get("has_csv", True))
        r["has_parquet"] = bool(m.get("has_parquet", True))
        r["title"] = r.get("display_name") or r["sid"]
    by_cat: dict[str, list] = {}
    for r in rows:
        by_cat.setdefault(str(r.get("category") or "other"), []).append(r)
    return {"count": len(rows), "chartable": sum(1 for r in rows if r["chartable"]),
            "by_category": by_cat, "categories": len(by_cat), "series": rows}


@router.get("/series-list")
def series_list():
    """The full catalog. Shape is identical whether or not the package is mounted."""
    try:
        mtime = package.DICTIONARY.stat().st_mtime
    except OSError:
        return JSONResponse({"count": 0, "chartable": 0, "by_category": {},
                             "categories": 0, "series": [],
                             "error": "data package not mounted"})
    return JSONResponse(_catalog_cached(mtime))


# -------------------------------------------------------------- one series -

def _meta_for(sid: str) -> dict[str, Any] | None:
    dd = dictionary()
    if dd is None:
        return None
    row = dd[dd["sid"] == sid]
    if row.empty:
        return None
    r = row.iloc[0]

    def s(key, default=""):
        v = _plain(r.get(key, default))
        return default if v is None else v

    return {
        "sid": sid,
        "title": str(s("display_name", sid)) or sid,
        "unit": str(s("units")),
        "category": str(s("category")),
        "subcategory": str(s("subcategory")),
        "frequency": str(s("frequency")),
        "source": str(s("source")),
        "content_type": str(s("content_type")),
        "start": s("start_year", None),
        "end": s("end_year", None),
        "observations": s("observations", None),
        "source_series_id": str(s("source_series_id")),
    }


def _no_data_payload(meta: dict, reason: str, kind: str) -> dict:
    """A 200 that says, in the payload, exactly why there is no chart."""
    return {
        **meta,
        "chartable": False, "kind": kind, "reason": reason,
        "chart_kind": None, "x_label": None, "y_label": meta.get("unit", ""),
        "capped_note": None, "header_note": None, "n_points": 0,
        "measures": [], "measure": None, "traces": [],
        "downloads": _download_links(meta["sid"]),
    }


def _download_links(sid: str) -> dict[str, str | None]:
    """Per-series download hrefs, present only when the file really exists."""
    csv_ok = (package.CHOPPED / f"{sid}.csv").is_file()
    pq_ok = (package.CHOPPED_PARQUET / f"{sid}.parquet").is_file()
    return {"csv": f"/downloads/series/{sid}.csv" if csv_ok else None,
            "parquet": f"/downloads/series/{sid}.parquet" if pq_ok else None,
            "dictionary": "/downloads/data_dictionary.csv"}


@lru_cache(maxsize=PAYLOAD_CACHE)
def _payload_cached(sid: str, measure: str | None, mtime: float) -> dict:
    meta = _meta_for(sid) or {"sid": sid, "title": sid, "unit": "", "category": ""}
    src = package.CHOPPED / f"{sid}.csv"

    if not src.is_file():
        return _no_data_payload(
            meta,
            "This series is published and fully documented in the data dictionary, "
            "but it has no per-series time-series file: it is a cross-sectional "
            "table rather than a series of observations over time. Its values are "
            "in the data dictionary and the series registry.",
            "no_file")

    try:
        df, header_note = shapes.read_frame(src)
    except Exception as exc:
        return _no_data_payload(
            meta, "The per-series file could not be parsed: %s" % exc, "unreadable")

    spec = shapes.classify(df)
    if not spec.get("chartable"):
        p = _no_data_payload(meta, spec.get("reason", "Not chartable."), spec["kind"])
        p["header_note"] = header_note
        p["columns"] = spec.get("columns", [])
        return p

    # A wide file offers several measure columns and the series is NAMED for one of
    # them. Default to that one. Before 2026-07-30 the default was whichever column
    # sorted first, so XS011 "Total Revenue" opened on arms_revenue and XS010 and
    # XS011 drew the identical chart — a visitor had no way to know the title and the
    # line disagreed. Only honoured when it really names a column in this file, and
    # an explicit ?measure= still wins.
    if measure is None:
        named = (meta.get("source_series_id") or "").strip()
        if named and named in (spec.get("measures") or []):
            measure = named

    built = shapes.build_traces(df, spec, measure=measure)
    if not built["traces"]:
        p = _no_data_payload(
            meta, "No plottable observations were found in the per-series file.",
            "empty")
        p["header_note"] = header_note
        return p

    # For a horizontal cross-section bar chart the axes are SWAPPED: the measure is
    # on x and the category on y. Sending the time-series labelling would put
    # "psc description" on the value axis.
    # If the FILE declares its own unit (BEA ships UNIT_MULT), that beats the
    # dictionary row. D276's dictionary says billions_usd while the file says
    # millions — labelling the axis "billions_usd" overstates every value 1,000x.
    file_unit = shapes.file_declared_unit(df)
    dict_unit = meta.get("unit") or ""
    unit_note = None
    unit = dict_unit
    if file_unit:
        unit = file_unit
        if dict_unit and dict_unit.replace("_", " ").split()[0] not in file_unit:
            unit_note = ("Unit taken from the source file's own declaration (%s); the "
                         "data dictionary records \"%s\" for this series, which "
                         "disagrees." % (file_unit, dict_unit))

    if built.get("chart_kind") == "bar":
        ax = built.get("axis_labels") or {}
        x_label = unit or ax.get("value") or ""
        y_label = ax.get("category") or shapes._pretty(spec["x_col"])
    else:
        x_label = shapes._pretty(spec["x_col"])
        y_label = unit or shapes._pretty(built.get("measure") or "")
    note = spec.get("reason") if spec["kind"] == "cross_section" else None
    # _plain over the WHOLE payload is the safety net: a numpy scalar anywhere in
    # here is an HTTP 500 for a serialisation reason, and this module's contract is
    # that no data-shaped surprise produces a 5xx. Paid once per cache entry.
    return _plain({
        **meta,
        "chartable": True,
        "kind": spec["kind"],
        "chart_kind": built.get("chart_kind") or spec.get("chart_kind"),
        "reason": note,
        "x_label": x_label,
        "y_label": y_label,
        "unit": unit,
        "unit_note": unit_note,
        "capped_note": built.get("capped_note"),
        "header_note": header_note,
        "n_points": int(len(df)),
        "measures": [shapes._pretty(m) for m in (spec.get("measures") or [])],
        "measure_cols": list(spec.get("measures") or []),
        "measure": built.get("measure"),
        # Lets the page size the container to the bar count instead of forcing 20
        # bars of prose labels into a fixed 520px box.
        "bar_count": built.get("bar_count"),
        "traces": built["traces"],
        "downloads": _download_links(sid),
    })


@router.get("/series/{sid}")
def series_data(sid: str, measure: str | None = Query(default=None)):
    """Chart-ready payload for one series. Only an UNKNOWN sid can 404 here."""
    if not package.SID_RE.match(sid):
        raise HTTPException(404, "unknown series")
    try:
        mtime = package.DICTIONARY.stat().st_mtime
    except OSError:
        raise HTTPException(503, "data package not mounted")
    if _meta_for(sid) is None:
        raise HTTPException(404, f"{sid} is not a published Erwin series")
    return JSONResponse(_payload_cached(sid, measure, mtime))
