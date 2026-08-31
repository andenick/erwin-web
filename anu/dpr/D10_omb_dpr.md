# D10: OMB Historical Tables — National Defense (Function 050) — Data Provenance Record

## What this covers

2 series (D310, D311): U.S. national defense outlays by budget function —

- **D310** — National Defense outlays (Function 050), 1962–2025 actuals,
  millions of current dollars. Constructed as the sum of the seven
  Function-050 subfunctions per year: Military Personnel (051), Operation &
  Maintenance, Procurement, RDT&E, Military Construction, Family Housing,
  Other.
- **D311** — National defense direct physical capital investment (Table 9.4
  total), 1940–2025, millions of current dollars.

## Source

- **Name**: OMB Historical Tables, FY2027 vintage (published 2026-04)
- **URL**: https://www.whitehouse.gov/omb/historical-tables/
  (Table 3.2 — Outlays by Function and Subfunction; Table 9.4 — National
  Defense Public Direct Physical Capital Investment; full bundle
  `hist_fy2027.zip`)
- **License**: public domain (U.S. federal government publication)
- **Retrieved**: 2026-07-26 (site build); this package re-downloads the
  bundle live and stages the canonical extracts
- **Format**: XLSX (transposed layout: years as columns) → per-series CSV

## Construction method

1. `L10_fetch_omb.py` stages the canonical per-series extracts bundled in
   `anu/bundled/omb/` (D310.csv, D311.csv — these encode the
   Function-050 subfunction sum and the Table 9.4 pivot performed at
   acquisition time) and downloads the workbook bundle for the record.
2. `P01_harmonise.py` passes both through as `data/final/D310.csv` and
   `data/final/D311.csv` (`year, variable, value, unit, source`).

Re-deriving the extracts from a fresh vintage means re-opening Tables 3.2 /
9.4 and pivoting the Function-050 subfunction rows; the bundled extracts
are canonical and were sanity-checked against published totals at
acquisition (D310 2024 actual = $826.3bn).

## Transformations applied

D310 is a documented sum across subfunctions (the analytical construction of
the series — not an approximation); D311 is a direct row extract. No other
transformations. 2026–2031 estimates present in the source are not
extracted.

## Known issues

- Authoritative for 1962+; the pre-1962 era needs Historical Statistics of
  the United States (D12).
- Budget fiscal years (Oct–Sep) differ from the calendar years of the NIPA
  and SIPRI families — align carefully when merging.
- Function 050 excludes veterans' benefits (Function 700) and interest on
  war debt.

## Validation

`V01_validate.py` anchor: D310[2024] = 826,300 ($m, ±2%) — the published
2024 actual.
