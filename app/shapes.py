"""app/shapes.py — read an Erwin chopped CSV and say honestly what it IS.

WHY THIS MODULE EXISTS (defect ERW-DATA-3, 2026-07-29)
-----------------------------------------------------
``/api/series/{sid}`` used to assume exactly three column layouts and raise
``HTTPException(500, "no x column in <sid>")`` for anything else. Erwin's package
has SIX layouts, so 20 of 330 series returned HTTP 500 forever — deterministically,
including D276, the largest series on the site (19,030 rows). A 500 is a *server*
error: it says "we are broken", when the truth was "this file is a cross-section
and cannot be a line chart". D276 alone burned 32.7 CPU-seconds and 197 MiB
serving 200 consecutive 500s during the review sweep, because the handler re-read
the 70 KB data dictionary and the 19k-row CSV on every one of them.

THE RULE THIS MODULE ENFORCES: **a series that cannot be charted returns HTTP 200
with ``chartable: false`` and a stated reason the frontend renders.** Never a 500.
"Not chartable" is a fact about the data, not a failure of the server, and the
reason is always named (the cross-section precedent on a sibling site).

THE SIX LAYOUTS IN THE ERWIN PACKAGE
------------------------------------
1. ``year,value`` / ``date,value``                  — 309 series. Plain time series.
2. ``country,year,variable_name,value``             — panels (SIPRI, 174 countries).
3. ``TableName,...,TimePeriod,...,DataValue,...``   — D276-D280, the BEA NIPA API's
   own wire format. ``TimePeriod`` ("1947Q1") is the x, ``DataValue``
   ("243,164" — thousands separators) the y, ``LineDescription`` the trace.
4. ``year,<named numeric columns>``                 — XS010-XS015. Wide: no column
   literally called "value"; each numeric column is a measure.
5. ``<label>,<amount>`` with no time column         — D288-D296. Cross-sections:
   one budget vintage / one snapshot of top-100 contractors. Chartable, but as a
   ranked BAR chart, never a line.
6. A header row shifted down one line (``col_0,col_1,...`` on line 1)
                                                    — D290, D292, the DOD
   comptroller exports. Recovered by re-reading with ``header=1``; the recovery is
   reported in the payload rather than hidden.

Anything still unrecognised after all six is reported as ``chartable: false`` with
the reason and the actual column names, so the next reader can see what it is.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd

# ------------------------------------------------------------------ vocabulary -

#: Column names that carry the x axis, in preference order. Matched case- and
#: separator-insensitively (``TimePeriod`` == ``time_period`` == ``time period``).
X_NAMES = ("date", "year", "timeperiod", "period", "fiscalyear", "obsdate", "quarter")

#: Column names that carry the single y value in a long-format file.
Y_NAMES = ("value", "datavalue", "obsvalue", "amount")

#: Column names that split a long-format file into traces, in preference order.
GROUP_NAMES = (
    "country", "variable", "variable_name", "linedescription", "series_name",
    "company", "state", "metro_area", "industry", "series",
)

#: Columns never offered as a measure: identifiers and ordinals dressed as numbers.
#: Without this, XS010's chart defaults to the arms-industry *rank* (1..100) rather
#: than arms revenue, and D290's chart defaults to the Budget Line Item *code* —
#: both technically numeric and completely uninformative.
NON_MEASURE = re.compile(
    r"^(rank|id|uei|code|line_?number|lineno|notes?ref|unit_?mult|classification"
    r"|.*_id|.*_code|account|organization|budget_?activity|bsa|ag/bsa|pe/bli"
    r"|sag/bli|budget_?line_?item|construction_?project|state_?country"
    r"|add/non-?add|include_?in_?toa|cost_?type|fiscal_?year|quantity"
    r"|.*_quantity|year|date|timeperiod|period)$"
)

#: A numeric column whose name matches one of these IS the measure, in preference
#: order, and beats the largest-magnitude fallback. Chosen by name rather than by
#: magnitude because a 10-digit budget-line-item *code* outweighs a real dollar
#: total, which is exactly how D290's bar chart came out plotting item numbers.
MEASURE_HINTS = (
    r"obligated_?amount", r"total_?obligation_?authority", r"total_?outlays?",
    r"appropriation_?amount", r"authorization_?amount", r"total_?amount",
    r"arms_?revenue", r".*revenue.*", r".*_total$", r"^fy.*total$",
    r".*amount.*", r".*outlays?.*", r".*spending.*", r".*expenditure.*",
    r".*_usd.*", r".*dollars.*", r"^value$",
)

#: Columns that uniquely key a row within a period when the *label* column does
#: not. BEA NIPA table T10505 (D276) reuses one ``LineDescription`` at three
#: different ``LineNumber``s ("Consumption expenditures" appears under three
#: parents), so grouping by the description alone silently sums three unrelated
#: lines into one line on the chart.
DISAMBIGUATORS = ("linenumber", "seriescode", "lineno", "series_code")

#: Preferred label columns for a cross-section bar chart, most specific first.
LABEL_HINTS = (
    "recipient_name", "company", "naics_description", "psc_description",
    "construction_project_title", "location_title", "budget_line_item_(bli)_title",
    "sag/budget_line_item_(bli)_title", "budget_subactivity_(bsa)_title",
    "ag/budget_subactivity_(bsa)_title", "budget_activity_title", "account_title",
    "state_country_title", "facility_category_title", "conflict", "war",
)

#: BEA's ``UNIT_MULT`` is a power of ten stated by the SOURCE in the file itself.
#: D276's dictionary row says ``billions_usd``; the file says ``UNIT_MULT=6``, i.e.
#: MILLIONS, and its 1947Q1 GDP value is 243,164 — $243 billion. Labelling that axis
#: "billions_usd" overstates every value by a factor of 1,000. The file's own
#: declaration wins, and the disagreement is reported rather than papered over.
UNIT_MULT_WORDS = {0: "units", 1: "tens", 2: "hundreds", 3: "thousands",
                   6: "millions", 9: "billions", 12: "trillions"}

MAX_TRACES = 12        # cap panels (SIPRI: 174 countries) for a readable legend
MAX_BARS = 20          # cap ranked cross-sections
MAX_POINTS_PER_TRACE = 4000  # a defensive ceiling; no Erwin series comes near it

_COL_RE = re.compile(r"^col_\d+$")


def _norm(name: str) -> str:
    """Fold a column name for matching: lowercase, strip, collapse separators."""
    return re.sub(r"[\s_\-]+", "", str(name).strip().lower())


def _key(name: str) -> str:
    """Fold a column name for *hint* matching: lowercase, spaces -> underscores."""
    return re.sub(r"\s+", "_", str(name).strip().lower())


def _pick(cols: list[str], wanted: tuple[str, ...]) -> str | None:
    """First column matching ``wanted`` (in ``wanted``'s preference order)."""
    folded = {_norm(c): c for c in cols}
    for w in wanted:
        hit = folded.get(_norm(w))
        if hit is not None:
            return hit
    return None


def _numeric(series: pd.Series) -> pd.Series:
    """Coerce to float, tolerating thousands separators, currency and blanks.

    The BEA API ships ``DataValue`` as ``"243,164"``. ``pd.read_csv`` reads that as
    an object column, and ``float("243,164")`` raises — which is the other half of
    why D276 failed.
    """
    if pd.api.types.is_numeric_dtype(series):
        return series
    cleaned = (series.astype(str)
               .str.replace(",", "", regex=False)
               .str.replace("$", "", regex=False)
               .str.replace("%", "", regex=False)
               .str.strip()
               .replace({"": None, "nan": None, "None": None,
                         "(NA)": None, "NA": None, "-": None, "...": None}))
    return pd.to_numeric(cleaned, errors="coerce")


def _numeric_cols(df: pd.DataFrame) -> list[str]:
    """Columns that are usefully numeric — >=50% parseable and not an identifier."""
    out = []
    for c in df.columns:
        if NON_MEASURE.match(_key(c)):
            continue
        vals = _numeric(df[c])
        if vals.notna().sum() >= max(1, int(0.5 * len(df))):
            out.append(c)
    return out


# --------------------------------------------------------------------- reading -

def read_frame(path: Path) -> tuple[pd.DataFrame, str | None]:
    """Read a chopped CSV, recovering a header that landed one row too low.

    D290 and D292 are DOD comptroller exports whose first line is a stray totals
    row, so ``read_csv`` names the columns ``col_0..col_15``. That is recoverable
    and the recovery is *reported*, not hidden: silent repair is how a wrong shape
    becomes a wrong chart.
    """
    df = pd.read_csv(path, low_memory=False)
    placeholder = sum(1 for c in df.columns if _COL_RE.match(str(c)))
    if placeholder >= max(2, len(df.columns) // 2):
        try:
            df2 = pd.read_csv(path, header=1, low_memory=False)
        except Exception:
            return df, None
        if sum(1 for c in df2.columns if _COL_RE.match(str(c))) < placeholder:
            note = ("Header recovered from line 2: the source export puts a "
                    "totals row above the column names.")
            return df2, note
    return df, None


# ---------------------------------------------------------------- classifying -

def classify(df: pd.DataFrame) -> dict[str, Any]:
    """Describe the frame's chartable shape. Pure; no I/O; never raises."""
    cols = [str(c) for c in df.columns]
    df.columns = cols
    xcol = _pick(cols, X_NAMES)
    ycol = _pick(cols, Y_NAMES)
    gcol = _pick(cols, GROUP_NAMES)
    numeric = _numeric_cols(df)

    if len(df) == 0:
        return {"kind": "empty", "chartable": False,
                "reason": "The file has column headers and no data rows.",
                "columns": cols}

    if xcol and ycol:
        # A time column can still be a constant (D292's single-vintage "Fiscal
        # Year"), in which case this is a cross-section wearing a year column.
        if df[xcol].nunique(dropna=True) <= 1:
            return _cross_section_spec(df, cols, numeric,
                                       single_period=str(df[xcol].dropna().iloc[0])
                                       if df[xcol].notna().any() else None)
        return {"kind": "time_series", "chartable": True, "chart_kind": "line",
                "x_col": xcol, "y_col": ycol, "group_col": gcol,
                "measures": [ycol], "columns": cols}

    if xcol and numeric:
        if df[xcol].nunique(dropna=True) <= 1:
            return _cross_section_spec(df, cols, numeric,
                                       single_period=str(df[xcol].dropna().iloc[0]))
        # Wide: each numeric column is a measure. With a categorical splitter
        # present (XS010: company) the first measure is charted per group.
        return {"kind": "time_series_wide", "chartable": True, "chart_kind": "line",
                "x_col": xcol, "y_col": _pick_measure(df, numeric),
                "group_col": gcol, "measures": numeric, "columns": cols}

    if numeric:
        return _cross_section_spec(df, cols, numeric, single_period=None)

    return {"kind": "not_chartable", "chartable": False,
            "reason": ("No time column and no numeric measure could be identified "
                       "in this file, so there is nothing to plot. The data is "
                       "complete in the CSV and Parquet downloads."),
            "columns": cols}


def _cross_section_spec(df: pd.DataFrame, cols: list[str], numeric: list[str],
                        single_period: str | None) -> dict[str, Any]:
    """Spec for a one-vintage snapshot: a ranked bar chart, honestly labelled."""
    if not numeric:
        return {"kind": "not_chartable", "chartable": False,
                "reason": ("This is a single-period snapshot with no numeric "
                           "measure that could be plotted."),
                "columns": cols}
    measure = _pick_measure(df, numeric)
    label = _pick_label(df, cols, numeric)
    if label is None:
        return {"kind": "not_chartable", "chartable": False,
                "reason": ("This is a single-period snapshot with no label column "
                           "to rank the values by."),
                "columns": cols}
    period = (" for %s" % single_period) if single_period else ""
    return {
        "kind": "cross_section", "chartable": True, "chart_kind": "bar",
        "x_col": label, "y_col": measure, "group_col": None,
        "measures": numeric, "columns": cols,
        "reason": ("Cross-section: a single-vintage snapshot%s, not a time series. "
                   "Shown as a ranked bar chart of %s by %s." %
                   (period, _pretty(measure), _pretty(label))),
    }


def _pick_measure(df: pd.DataFrame, numeric: list[str]) -> str:
    """The numeric column that is actually the *quantity of interest*.

    Name first (``MEASURE_HINTS``), magnitude only as a last resort. Magnitude
    alone chose D290's ten-digit budget-line-item code over its dollar total.
    """
    for pat in MEASURE_HINTS:
        rx = re.compile(pat + r"$" if not pat.endswith("$") else pat)
        for c in numeric:
            if rx.match(_key(c)):
                return c
    sums = {c: float(_numeric(df[c]).abs().sum()) for c in numeric}
    return max(sums, key=lambda c: sums[c])


def _pick_label(df: pd.DataFrame, cols: list[str], numeric: list[str]) -> str | None:
    """The most informative text column to rank a cross-section by."""
    keys = {_key(c): c for c in cols}
    for hint in LABEL_HINTS:
        if hint in keys:
            return keys[hint]
    candidates = [c for c in cols
                  if c not in numeric and df[c].nunique(dropna=True) > 1]
    if not candidates:
        candidates = [c for c in cols if c not in numeric]
    if not candidates:
        return None
    # Highest cardinality wins: the most granular description available.
    return max(candidates, key=lambda c: df[c].nunique(dropna=True))


# ------------------------------------------------------------------- plotting -

def build_traces(df: pd.DataFrame, spec: dict[str, Any],
                 measure: str | None = None) -> dict[str, Any]:
    """Turn a frame + spec into plot-ready traces. Never raises on shape."""
    if not spec.get("chartable"):
        return {"traces": [], "capped_note": None, "chart_kind": None}

    kind = spec["kind"]
    if kind == "cross_section":
        return _bar_traces(df, spec, measure)

    xcol = spec["x_col"]
    gcol = spec.get("group_col")
    measures = spec.get("measures") or []
    ycol = measure if measure in measures else (spec.get("y_col") or
                                               (measures[0] if measures else None))
    if ycol is None:
        return {"traces": [], "capped_note": None, "chart_kind": None}

    work = df.copy()
    work["_y"] = _numeric(work[ycol])
    work["_x"] = work[xcol].astype(str).str.strip()
    work = work[work["_x"].ne("") & work["_x"].ne("nan")]

    traces: list[dict] = []
    capped = None

    aggregated = False
    if gcol:
        work["_g"] = work[gcol].fillna("(unlabelled)").astype(str)
        # If the label repeats within a period but a key column does not, split on
        # the key and disambiguate the label. Otherwise D276's three distinct
        # "Consumption expenditures" NIPA lines collapse into one wrong line — and
        # this must happen BEFORE the "is there more than one group?" test, since a
        # single reused label can still be several distinct series.
        dcol = _pick(list(work.columns), DISAMBIGUATORS)
        if (dcol and work.duplicated(subset=["_g", "_x"]).any()
                and not work.duplicated(subset=[dcol, "_x"]).any()):
            counts = work.groupby("_g")[dcol].nunique()
            ambiguous = set(counts[counts > 1].index)
            label = "line" if "line" in _norm(dcol) else _pretty(dcol).lower()
            work["_g"] = [
                ("%s (%s %s)" % (g, label, d)) if g in ambiguous else g
                for g, d in zip(work["_g"], work[dcol].astype(str))
            ]

    if gcol and work["_g"].nunique(dropna=True) > 1:
        # A (group, period) pair must be unique or the "line" doubles back on
        # itself. XS010-XS013 are one row per COMPANY per year, so grouping by
        # country gives ~40 rows at the same x. Summing is the honest reading —
        # total arms revenue for that country that year — and it is declared.
        if work.duplicated(subset=["_g", "_x"]).any():
            work = (work.groupby(["_g", "_x"], as_index=False)["_y"].sum(min_count=1))
            aggregated = True
        groups = work["_g"].unique().tolist()
        total = len(groups)
        if total > MAX_TRACES:
            means = work.groupby("_g")["_y"].apply(lambda s: s.abs().mean())
            groups = means.sort_values(ascending=False).head(MAX_TRACES).index.tolist()
            capped = ("Top %d of %d %s by mean absolute value. Every one is in the "
                      "CSV and Parquet downloads." % (MAX_TRACES, total, _pretty(gcol)))
        for g in groups:
            sub = work[work["_g"] == g].sort_values("_x").head(MAX_POINTS_PER_TRACE)
            traces.append(_trace(str(g), sub))
    elif kind == "time_series_wide" and not gcol and len(measures) > 1:
        # No splitter, several measures (XS014: current vs constant dollars) —
        # one trace per measure is the honest reading of a wide file.
        sub = work.sort_values("_x").head(MAX_POINTS_PER_TRACE)
        for m in measures[:MAX_TRACES]:
            vals = _numeric(df.loc[sub.index, m])
            traces.append({"name": _pretty(m),
                           "x": sub["_x"].tolist(),
                           "y": [None if pd.isna(v) else float(v) for v in vals]})
    else:
        sub = work.sort_values("_x").head(MAX_POINTS_PER_TRACE)
        traces.append(_trace(_pretty(ycol), sub))

    if aggregated:
        note = ("Values are summed across all rows sharing a %s and a %s (the file "
                "is finer-grained than the chart)." % (_pretty(gcol), _pretty(xcol)))
        capped = (capped + " " + note) if capped else note

    return {"traces": traces, "capped_note": capped, "chart_kind": "line",
            "measure": ycol}


def file_declared_unit(df: pd.DataFrame) -> str | None:
    """The unit the FILE states for itself, or None.

    Only BEA's wire format carries this (``UNIT_MULT`` plus optionally ``CL_UNIT``).
    Returns e.g. ``"millions of US dollars"``. A file that states its own unit is a
    better authority on that unit than a dictionary row typed alongside it.
    """
    cols = [str(c) for c in df.columns]
    mult_col = _pick(cols, ("unitmult", "unit_mult"))
    if mult_col is None:
        return None
    vals = pd.to_numeric(df[mult_col], errors="coerce").dropna().unique()
    if len(vals) != 1:
        return None          # a mixed-multiplier file cannot state one unit
    word = UNIT_MULT_WORDS.get(int(vals[0]))
    if word is None:
        return None
    metric_col = _pick(cols, ("metricname", "metric_name"))
    metric = ""
    if metric_col is not None:
        uniq = df[metric_col].dropna().unique()
        if len(uniq) == 1:
            metric = str(uniq[0]).strip().lower()
    if "dollar" in metric:
        return "%s of %s" % (word, metric.replace("dollars", "US dollars"))
    return "%s%s" % (word, (" (%s)" % metric) if metric else "")


def _pretty(name: str) -> str:
    """Column name as a legend/axis label: no underscores, no embedded newlines.

    D292's header genuinely contains ``"Construction\\nProject"``. CamelCase names
    that arrive straight off an API (``TimePeriod``, ``LineDescription``) get split
    so an axis label reads as English.
    """
    s = re.sub(r"\s+", " ", str(name).replace("_", " ")).strip()
    if " " not in s:
        s = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", s)
    return s


def _trace(name: str, sub: pd.DataFrame) -> dict:
    return {"name": name,
            "x": sub["_x"].tolist(),
            "y": [None if pd.isna(v) else float(v) for v in sub["_y"]]}


#: Cross-section labels are prose, not codes ("SUPPORT- PROFESSIONAL: ENGINEERING/
#: TECHNICAL" is 43 characters). Truncated for the axis; the full string travels in
#: ``hovertext`` so nothing is actually lost.
MAX_LABEL = 46


def _bar_traces(df: pd.DataFrame, spec: dict, measure: str | None) -> dict:
    """A ranked HORIZONTAL bar chart.

    Vertical bars put these labels on the x axis, where they are 40+ characters of
    prose: Plotly rotates them, ``automargin`` then eats the whole plot area, and
    the labels spill hundreds of pixels outside the container. Horizontal bars put
    the long text on the y axis, where it reads left-to-right at full size, and the
    ranking reads top-to-bottom.
    """
    label, measures = spec["x_col"], spec.get("measures") or []
    ycol = measure if measure in measures else spec["y_col"]
    work = df.copy()
    work["_y"] = _numeric(work[ycol])
    work["_l"] = work[label].fillna("(unlabelled)").astype(str).map(_pretty)
    agg = (work.groupby("_l", dropna=False)["_y"].sum()
           .sort_values(ascending=False))
    total = len(agg)
    shown = agg.head(MAX_BARS)
    capped = None
    if total > MAX_BARS:
        capped = ("Top %d of %d %s by %s. All %d are in the CSV and Parquet "
                  "downloads." % (MAX_BARS, total, _pretty(label),
                                  _pretty(ycol), total))
    full = [str(i) for i in shown.index]
    short = [s if len(s) <= MAX_LABEL else s[:MAX_LABEL - 1].rstrip() + "…"
             for s in full]
    # Reversed so the largest bar sits at the TOP once Plotly draws y upward.
    return {
        "traces": [{
            "name": _pretty(ycol),
            "orientation": "h",
            "type": "bar",
            "x": [None if pd.isna(v) else float(v) for v in shown.values][::-1],
            "y": short[::-1],
            "hovertext": full[::-1],
            "hoverinfo": "text+x",
        }],
        "capped_note": capped, "chart_kind": "bar", "measure": ycol,
        "bar_count": len(short),
        "axis_labels": {"value": _pretty(ycol), "category": _pretty(label)},
    }


# ------------------------------------------------------- one-shot convenience -

def describe(path: Path) -> dict[str, Any]:
    """Classify a chopped CSV on disk. Used by tools/build_web_manifest.py.

    Returns the spec plus ``rows`` and any ``header_note``. Never raises: a file
    that cannot even be parsed is reported as ``not_chartable`` with the parse
    error as its stated reason, because "we could not read it" is itself an honest
    answer and is far better than a 500.
    """
    try:
        df, note = read_frame(path)
    except Exception as exc:  # unreadable file — say so, do not crash
        return {"kind": "unreadable", "chartable": False, "rows": 0,
                "reason": "The file could not be parsed as CSV: %s" % exc,
                "columns": [], "header_note": None}
    spec = classify(df)
    spec["rows"] = int(len(df))
    spec["header_note"] = note
    return spec
