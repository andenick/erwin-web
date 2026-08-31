# D06: BEA NIPA Defense Tables — Data Provenance Record

## What this covers

5 series fetched live (D276–D280) plus 1 bundled snapshot (D297): U.S.
Bureau of Economic Analysis National Income and Product Accounts tables
carrying national-defense lines.

## Source

- **Name**: U.S. Bureau of Economic Analysis, NIPA (BEA Data API)
- **API**: `https://apps.bea.gov/api/data` — free key at
  https://apps.bea.gov/API/signup/index.cfm (set `BEA_API_KEY`)
- **License**: public domain
- **Retrieved**: 2026-07-05 (site build); this package re-fetches live
- **Format**: JSON API → CSV

## Tables fetched (official titles from the API's own Notes)

| Sid | Table | Official BEA title | Freq | Coverage |
|-----|-------|--------------------|------|----------|
| D276 | T10505 | Gross Domestic Product, Expanded Detail | Q | 1947Q1– |
| D277 | T31600 | Government Current Expenditures by Function | A | 1959– |
| D278 | T31700 | Selected Government Current and Capital Expenditures by Function | A | 1959– |
| D279 | T31800A | Relation of Federal Government Current Receipts and Expenditures in the NIPAs to the Consolidated Cash Statement | A | 1952–1967 |
| D280 | T31800B | Relation of Federal Government Current Receipts and Expenditures in the NIPAs to the Budget | A | 1968– |

Each series IS the whole table extract (one row per line × period) — filter
on `LineNumber`/`SeriesCode` to isolate a line. A line description repeats
across panels (T31600 has "National defense" in both the Government and
Federal panels); group by `LineNumber`, never by `LineDescription` alone.

## UNITS — read this before using the numbers

Every row of all five extracts is `METRIC_NAME=Current Dollars`,
`CL_UNIT=Level`, `UNIT_MULT=6` → **millions of current US dollars**. BEA's
published table headers say "[Billions of dollars]" — that is the
*presentation* convention; the API payload is millions (1947Q1 GDP =
`243,164` = $243.164bn). Do not "correct" back to billions on the strength
of the table header. Quarterly values are seasonally adjusted at **annual
rates**. `DataValue` carries BEA's thousands separators (`"243,164"`);
strip them before casting. No unit conversion is applied by this package.

## Construction method

1. `L06_fetch_bea_nipa.py` pulls the five tables (`Year=ALL`) and writes
   `data/raw/bea/T*.csv`, then stages the bundled 2000-only snapshot.
2. `P01_harmonise.py` passes each table through as `data/final/<sid>.csv`.

## D297 — the bundled legacy snapshot

D297 (`publish:false`) is a 2000Q1–2000Q4 defense/nondefense line extract
from a 2025-09-29 vintage snapshot, staged from `anu/bundled/bea/`. It
cannot be re-fetched at that vintage; the live API series above supersede
it. It stays in the registry for provenance completeness.

## Known issues

- D279/D280 are reconciliation tables with **no** national-defense line;
  they were corrected from an earlier claim that all five extracts were
  defense tables.
- BEA revises NIPA monthly (and in ~5-year comprehensive revisions);
  vintage matters when comparing against published studies.
- There are no chained-dollar or index rows in these extracts — current
  dollars only (the FRED family D01 carries the chained/real versions of
  several defense lines).

## Validation

`V01_validate.py`: presence, coverage, units; T10505's first data row
(1947Q1 GDP = 243,164) is the natural scale anchor when re-fetching.
