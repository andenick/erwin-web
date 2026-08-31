# D01: FRED Defense Series — Data Provenance Record

## What this covers

275 series (D001–D275): every defense/military-related series identified in
FRED — NBER Macrohistory pre-WWII construction contracts and war-era series,
NIPA defense aggregates and sub-components, defense industrial production,
defense PPI, veterans benefits and employment, state military GDP, DoD metro
employment, and defense-adjacent indicators (population, armored-car
services, aerospace indices and more).

## Source

- **Name**: FRED — Federal Reserve Bank of St. Louis
- **URL**: one page per series, `https://fred.stlouisfed.org/series/<ID>` (the
  registry's `source.url` carries each series' own link)
- **Fetch endpoint** (key-free): `https://fred.stlouisfed.org/graph/fredgraph.csv?id=<ID>`
- **License**: public domain; FRED terms of use apply (https://fred.stlouisfed.org/legal/)
- **Retrieved**: 2026-07-05 (site build); this package re-fetches live
- **Format**: CSV (fredgraph)

## Construction method

1. The series population was identified by keyword search over FRED series
   titles (defense, military, veteran, armed forces, navy/army/air force,
   DoD, ordnance, ammunition, missile, warship, submarine, etc.) across the
   NBER Macrohistory database and current FRED releases.
2. `L01_fetch_fred_defense.py` reads the series list from
   `series_registry.json` and downloads each series' fredgraph CSV — no API
   key required, ~0.35 s spacing.
3. `P01_harmonise.py` renames the two columns to `date,value` and writes
   `data/final/<sid>.csv`. Values are untouched.

## Transformations applied

None. Direct extraction; values as published by FRED.

## Known issues

- **Vintage drift**: FRED revises many series and publishes new months between
  the site build (2026-07-05) and any later fetch — monthly/quarterly files
  legitimately gain rows and late observations can be revised. The validator
  warns (does not fail) on end-point drift.
- Two series requested at design time did not exist in FRED's catalog
  (`A824RC1Q027SBEA`, `B237RC1A027NBEA`) and are not in the registry.
- Defense PPI families include broad industry categories not specific to
  defense (e.g., marine cargo) — the subcategory field distinguishes them.
- Veterans series span multiple survey instruments (CEX, NIPA, CPS); concept
  consistency across instruments should be checked before pooling.
- Series tagged as NIPA-based in FRED cross-check against the direct BEA API
  extracts (see `D06_bea_nipa_dpr.md`).

## Validation

`V01_validate.py`: presence (all 275 files), unit declarations, coverage
overlap with declared start/end years, and vintage-drift warnings.
