# D02: World Bank WDI Military Indicators — Data Provenance Record

## What this covers

6 series (XS020–XS025): the World Bank's military indicators, all countries —
armed forces personnel (total, % of labor force) and military expenditure
(current USD, current LCU, % of GDP, % of general government expenditure).

## Source

- **Name**: World Bank, World Development Indicators
- **URL**: https://data.worldbank.org/indicator/<CODE> (each series' own page)
- **API** (key-free): `https://api.worldbank.org/v2/country/all/indicator/<CODE>?format=json`
- **License**: CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/)
- **Retrieved**: 2026-07-05 (site build, from the 2025-10-10 WDI snapshot);
  this package re-fetches live
- **Format**: JSON API

## Construction method

1. `L02_fetch_wdi_military.py` pulls the six indicator codes across all
   countries (paged API), drops null observations.
2. `P01_harmonise.py` filters the long panel to each series' own indicator
   code and writes `data/final/<sid>.csv` with columns
   `Country Name, Country Code, Indicator Name, Indicator Code, year, value`.

## Transformations applied

None — values as published. Nulls dropped (missing country-years stay
missing; nothing is imputed).

**Packaging note**: the deployed site package carries the full 6-indicator
panel inside every WDI download file; this replication package emits one
indicator per series ID instead. Same data, unambiguous per-series contract.

## Known issues

- WDI military expenditure is sourced primarily from SIPRI — values should
  match SIPRI Milex (D03) for overlapping country-years; small differences are
  vintage/methodology wedges (see D03's US-2020 note).
- Armed-forces personnel comes from national reports and IISS Military
  Balance; pre-1970 coverage is sparse.
- % of general government expenditure depends on country-reported fiscal
  aggregates; fiscal-vs-calendar-year alignment varies.
- Regional aggregates (World, OECD members, …) are included alongside
  countries; disaggregate before country-level analysis.

## Validation

`V01_validate.py`: presence, coverage, units; the SIPRI US anchors in D03's
refvals act as the cross-check for the expenditure-share concept.
