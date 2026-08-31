# D12: Historical Statistics of the United States — Defense & Veterans — Data Provenance Record

## What this covers

6 series (XS030–XS035) covering the long pre-NIPA history of U.S. defense:

| Sid | Content | Coverage |
|-----|---------|----------|
| XS030 | Army personnel on active duty (total/officers/enlisted) | 1789–1810 |
| XS031 | Navy personnel (total/officers/enlisted) | 1794–1810 |
| XS032 | Marine Corps personnel (total/officers/enlisted) | 1798–1810 |
| XS033 | Federal defense expenditure (dept sum 1791–1953; defense aggregate 1954–1970) | 1791–1970 |
| XS034 | Veterans' compensation and pensions | 1866–1970 |
| XS035 | War costs by conflict — 9 wars, American Revolution through Vietnam (cross-sectional; original costs, veterans' benefits, interest) | per-war |

## Sources

- **Bicentennial Edition (1975)** — U.S. Bureau of the Census, *Historical
  Statistics of the United States, Colonial Times to 1970*, Part 2,
  Chapter Y (Government: Armed Forces and Veterans). Public domain.
  Public download:
  https://www.census.gov/library/publications/1975/compendia/hist_stats_colonial-1970.html
  Series used: Y 849–855 (war costs), Y 904–916 (military personnel).
  Serves XS030–XS032, XS035.
- **Millennial Edition (2006)** — Cambridge University Press. Tables
  retrieved from https://hsus.cambridge.org/HSUSWeb/ :
  Ea636-643 (federal expenditure by major function — defense departmental
  sum 1791–1953, unified defense aggregate 1954–1970; veterans'
  compensation/pensions column). Serves XS033–XS034.

## Extraction provenance and licensing

- The Bicentennial PDF is scanned images. The bundled CSVs are **OCR table
  extractions** of that public-domain PDF (0.95 table confidence); OCR
  artifacts (footnote-digit bleed like `"2 5,149"`) were cleaned during
  parsing. No interpolation or imputation — missing years stay missing.
- The Millennial tables were retrieved from the Cambridge HSUS web tables.
  **The Millennial Edition is © Cambridge University Press 2006**: the two
  extracted series (XS033, XS034) are redistributed here for scholarly
  reproduction of the site's published figures. Check Cambridge's terms
  before redistributing further.
- Bundled inputs ship in `anu/bundled/hsus/` and are staged by
  `L12_load_bundled_inputs.py`; `P01_harmonise.py` passes them through
  (XS035 filters the war-costs table from the long file).

## Construction method

Direct transcription. Column names modernized to snake_case; war costs
tagged with conflict start year for sortability; wide tables melted to long
format. Units: personnel counts (XS030–XS032), thousands of dollars
(XS033–XS034 as published by HSUS), millions of dollars (XS035 war costs),
percent (war-cost share columns).

## Known issues — scope limits, documented honestly

- **Military personnel 1789–1810 only**: the Bicentennial table spans
  1789–1970 across three pages; continuation pages 1811–1970 were not
  extracted as structured tables. XS030–XS032 cover the first page's years.
- **No separate VA expenditure table**: the Bicentennial veterans-benefits
  tables (Y 971–1009) were not extracted; XS034 comes from the Millennial
  Ea636-643 column instead.
- **XS035 is cross-sectional** (one row per war), not a time series — the
  deployed site carries it in the dictionary and bulk bundle without a
  chartable time-series file; this package emits the table as
  `data/final/XS035.csv`.
- Pre-1929 overlaps: for post-1947 defense series use BEA NIPA (D06) /
  FRED (D01); for 1962+ outlays use OMB Function 050 (D10), which supersedes
  HSUS for that era.

## Validation

`V01_validate.py`: presence of all six files; coverage sanity (XS033 must
start 1791, XS035 must contain the nine conflicts).
