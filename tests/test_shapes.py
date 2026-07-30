"""app/shapes.py — the module that fixed the 20 permanently-500-ing series.

Defect ERW-DATA-3: ``/api/series/{sid}`` assumed three column layouts and raised
``HTTPException(500, "no x column in <sid>")`` for the other three, so 20 of 330
series returned HTTP 500 deterministically — including D276, the site's largest
series. These tests pin each of the six real layouts, built from synthetic frames so
they run without the data package mounted.
"""
from __future__ import annotations

import pandas as pd
import pytest

from app import shapes


def test_plain_time_series():
    df = pd.DataFrame({"date": ["1929-01-01", "1930-01-01"], "value": [1.0, 1.2]})
    spec = shapes.classify(df)
    assert spec["kind"] == "time_series" and spec["chartable"]
    assert shapes.build_traces(df, spec)["traces"][0]["y"] == [1.0, 1.2]


def test_country_panel_splits_into_traces():
    df = pd.DataFrame({"country": ["US", "US", "FR", "FR"],
                       "year": [2000, 2001, 2000, 2001],
                       "variable_name": ["milex"] * 4,
                       "value": [1, 2, 3, 4]})
    spec = shapes.classify(df)
    assert spec["group_col"] == "country"
    assert len(shapes.build_traces(df, spec)["traces"]) == 2


def test_bea_api_wire_format_is_a_time_series():
    """D276-D280: ``TimePeriod`` + ``DataValue`` with thousands separators.

    Neither column is named ``year``/``date``/``value``, and ``float("243,164")``
    raises — the two halves of why D276 returned 500 forever.
    """
    df = pd.DataFrame({
        "TableName": ["T10505"] * 4,
        "LineNumber": [1, 1, 2, 2],
        "LineDescription": ["GDP", "GDP", "PCE", "PCE"],
        "TimePeriod": ["1947Q1", "1947Q2", "1947Q1", "1947Q2"],
        "DataValue": ["243,164", "245,968", "156,000", "158,100"],
    })
    spec = shapes.classify(df)
    assert spec["kind"] == "time_series" and spec["chartable"]
    assert spec["x_col"] == "TimePeriod" and spec["y_col"] == "DataValue"
    built = shapes.build_traces(df, spec)
    assert len(built["traces"]) == 2
    assert built["traces"][0]["y"][0] == 243164.0


def test_repeated_label_is_disambiguated_not_summed():
    """NIPA reuses one LineDescription at several LineNumbers.

    Summing them silently merges unrelated lines into one wrong line on the chart.
    """
    df = pd.DataFrame({
        "LineNumber": [3, 3, 14, 14],
        "LineDescription": ["Goods", "Goods", "Goods", "Goods"],
        "TimePeriod": ["1947Q1", "1947Q2", "1947Q1", "1947Q2"],
        "DataValue": [10, 11, 20, 21],
    })
    built = shapes.build_traces(df, shapes.classify(df))
    assert len(built["traces"]) == 2, "two distinct NIPA lines must stay distinct"
    assert {t["y"][0] for t in built["traces"]} == {10.0, 20.0}


def test_wide_file_charts_one_trace_per_measure():
    """XS014/XS015: a year column and named numeric columns, no column called value."""
    df = pd.DataFrame({"year": [2002, 2003],
                       "top100_arms_revenue_current_usd_billions": [200.26, 237.89],
                       "top100_arms_revenue_constant_2024_usd_billions": [339.5, 378.58]})
    spec = shapes.classify(df)
    assert spec["kind"] == "time_series_wide" and spec["chartable"]
    assert len(shapes.build_traces(df, spec)["traces"]) == 2


def test_rank_is_never_chosen_as_the_measure():
    """XS010's ``rank`` is numeric and completely uninformative as a chart."""
    df = pd.DataFrame({"year": [2024, 2024], "rank": [1, 2],
                       "company": ["Lockheed", "RTX"], "country": ["US", "US"],
                       "arms_revenue": [62630.0, 41870.0],
                       "total_revenue": [71040.0, 80740.0]})
    spec = shapes.classify(df)
    assert "rank" not in (spec["measures"] or [])
    assert spec["y_col"] == "arms_revenue"


def test_cross_section_becomes_a_ranked_bar_with_a_stated_reason():
    """D294-D296: a label and an amount, no time column at all."""
    df = pd.DataFrame({"psc_code": [1510, 425],
                       "psc_description": ["AIRCRAFT", "ENGINEERING"],
                       "obligated_amount": [517681862759.66, 418525056902.17]})
    spec = shapes.classify(df)
    assert spec["kind"] == "cross_section" and spec["chartable"]
    assert spec["chart_kind"] == "bar"
    assert "Cross-section" in spec["reason"]
    assert spec["y_col"] == "obligated_amount"
    t = shapes.build_traces(df, spec)["traces"][0]
    assert t["type"] == "bar"
    # HORIZONTAL: the labels are 40+ characters of prose. On the x axis, Plotly
    # rotates them, automargin eats the plot area, and they spill hundreds of pixels
    # outside the container — measured on the live site before this changed.
    assert t["orientation"] == "h"
    assert t["y"] == ["ENGINEERING", "AIRCRAFT"], "largest bar must be at the top"
    assert t["x"][-1] > t["x"][0], "values ascend so the top bar is the largest"


def test_long_cross_section_labels_are_truncated_but_not_lost():
    long_name = "SUPPORT- PROFESSIONAL: ENGINEERING/TECHNICAL SERVICES AND OTHER THINGS"
    df = pd.DataFrame({"psc_description": [long_name, "SHORT"],
                       "obligated_amount": [10.0, 5.0]})
    t = shapes.build_traces(df, shapes.classify(df))["traces"][0]
    assert max(len(s) for s in t["y"]) <= shapes.MAX_LABEL
    assert long_name in t["hovertext"], "the full label must survive in the hover"


def test_bar_payload_reports_its_bar_count_for_container_sizing():
    df = pd.DataFrame({"naics_description": list("abcdefghij"),
                       "obligated_amount": [float(i) for i in range(10)]})
    built = shapes.build_traces(df, shapes.classify(df))
    assert built["bar_count"] == 10
    assert built["axis_labels"]["value"] == "obligated amount"


def test_cross_section_measure_is_the_amount_not_a_code():
    """D290: a ten-digit budget-line-item CODE outweighs the dollar total.

    Choosing the measure by magnitude alone plotted item numbers as if they were
    money.
    """
    df = pd.DataFrame({
        "Budget Line Item": [9670000005, 9670000006],
        "Budget Line Item (BLI) Title": ["MQ-1 UAV", "AH-64 Apache"],
        "FY 2027 Total Amount": [31514142.0, 30713031.0],
    })
    spec = shapes.classify(df)
    assert spec["y_col"] == "FY 2027 Total Amount"


def test_shifted_header_is_recovered_and_reported(tmp_path):
    """D290/D292 put a totals row above the column names.

    The repair is real but it is DECLARED — a silent repair turns a wrong shape
    into a wrong chart with nothing on screen to warn the reader.
    """
    p = tmp_path / "D290.csv"
    p.write_text("col_0,col_1,col_2,Total of Displayed Rows\n"
                 "Account,Account Title,Line Number,FY 2027 Total Amount\n"
                 "2031A,Aircraft Army,1,1000\n"
                 "2032A,Missiles Army,2,2000\n", encoding="utf-8")
    df, note = shapes.read_frame(p)
    assert note and "line 2" in note
    assert "Account Title" in df.columns


def test_a_constant_year_column_is_a_cross_section_not_a_line():
    """D292 carries a ``Fiscal Year`` column that never varies."""
    df = pd.DataFrame({"Fiscal Year": [2027, 2027, 2027],
                       "Construction Project Title": ["Design", "Maint", "Misc"],
                       "FY2027 Appropriation Amount": [10, 20, 30]})
    spec = shapes.classify(df)
    assert spec["kind"] == "cross_section"


@pytest.mark.parametrize("df,kind", [
    (pd.DataFrame({"year": [], "value": []}), "empty"),
    (pd.DataFrame({"a": ["x", "y"], "b": ["p", "q"]}), "not_chartable"),
])
def test_unchartable_frames_say_why_and_never_raise(df, kind):
    spec = shapes.classify(df)
    assert spec["kind"] == kind
    assert spec["chartable"] is False
    assert spec["reason"], "a not-chartable verdict must carry a stated reason"


def test_describe_never_raises_on_a_corrupt_file(tmp_path):
    p = tmp_path / "D999.csv"
    p.write_bytes(b"\x00\x01\x02not,a\x00csv\n\"unterminated")
    spec = shapes.describe(p)
    assert spec["chartable"] is False and spec["reason"]


def test_pretty_handles_embedded_newlines_and_camelcase():
    assert shapes._pretty("Construction\nProject") == "Construction Project"
    assert shapes._pretty("TimePeriod") == "Time Period"
    assert shapes._pretty("obligated_amount") == "obligated amount"


def test_file_declared_unit_beats_a_disagreeing_dictionary():
    """D276's dictionary says billions_usd; the file says UNIT_MULT=6 (millions).

    Labelling that axis "billions_usd" overstates every value by a factor of 1,000.
    """
    df = pd.DataFrame({"UNIT_MULT": [6, 6], "METRIC_NAME": ["Current Dollars"] * 2,
                       "TimePeriod": ["1947Q1", "1947Q2"],
                       "DataValue": ["243,164", "245,968"]})
    assert shapes.file_declared_unit(df) == "millions of current US dollars"


def test_a_mixed_multiplier_file_declares_no_unit():
    df = pd.DataFrame({"UNIT_MULT": [6, 9], "TimePeriod": ["1947Q1", "1947Q2"],
                       "DataValue": [1, 2]})
    assert shapes.file_declared_unit(df) is None


def test_a_file_without_unit_mult_declares_no_unit():
    df = pd.DataFrame({"year": [2000, 2001], "value": [1.0, 2.0]})
    assert shapes.file_declared_unit(df) is None
