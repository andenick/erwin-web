# D08: BLS Defense-Related Employment (CES) — Data Provenance Record

## What this covers

7 series (D281–D287): Current Employment Statistics (national) employment
for defense-relevant NAICS industries — aerospace products & parts (3364),
aircraft manufacturing (336411), ship & boat building (3366), ship building
& repairing (336611), small arms/ammunition/ordnance combined
(332992-4), search/detection/navigation instruments (334511), and
scientific R&D services (5417). Monthly, seasonally adjusted, 2006–2025,
employment in thousands.

## Source

- **Name**: U.S. Bureau of Labor Statistics, Current Employment Statistics —
  National, via BLS Public Data API v2
- **API**: `https://api.bls.gov/publicAPI/v2/timeseries/data/` (key-free; a
  free registration key raises rate limits — optional `BLS_API_KEY`)
- **License**: public domain
- **Retrieved**: 2026-07-05 (site build); this package re-fetches live
- **Format**: JSON API → CSV

## Construction method

1. `L08_fetch_bls_defense_employment.py` posts the seven CES series IDs in
   two decade windows (the API caps a single query at ~10 years) and writes
   `data/raw/bls/bls_defense_employment.csv` with columns
   `series_id, naics_code, naics_description, year, period, period_name,
   value, footnotes, seasonality, status`.
2. `P01_harmonise.py` filters to each series' CES id and writes
   `data/final/<sid>.csv`.

## Transformations applied

None — employment counts as published. Footnote codes (P = preliminary,
(I) = independently seasonally adjusted) are preserved when the API returns
them.

## CRITICAL CAVEAT — industry ≠ customer

CES classifies employment by NAICS **industry**, not by defense/commercial
customer split:

- NAICS 3364 (aerospace) includes F-35 lines *and* Boeing 737 lines.
- NAICS 3366 (ship building) includes naval *and* commercial construction
  and repair.
- NAICS 334511 includes radar/sonar *and* civilian avionics/GPS.
- NAICS 5417 covers ALL R&D — defense labs *and* pharma/software research.

To isolate defense shares, cross-reference USAspending contract data (D11),
DoD budget exhibits (D05), and BEA input-output tables.

Two related industries are NOT published as separate CES series: guided
missiles & space vehicles (336414) and military armored vehicles (336992) —
their workers are inside the parent series above. QCEW offers finer detail
(~6-month lag) for codes CES does not publish.

## Validation

`V01_validate.py`: presence (7 files), coverage 2006–2025, units declared
(thousands_employees); magnitude sanity — employment values in the tens to
hundreds of thousands per industry.
