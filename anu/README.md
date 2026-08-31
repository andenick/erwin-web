# Erwin — Anu Replication Package

Self-contained replication layer for the data behind the Erwin defense
economics site. It documents every series the site serves — 331 of them —
where each number comes from, and how to reproduce the fetch-and-build chain
from public sources only.

**The rule the package obeys**: nothing in `data/` is synthetic, estimated,
interpolated or proxied. Every value traces to a faithful fetch of a named
public source. Where a source does not publish a measure (SIPRI
profit/employment) or an extraction was defective (three USAspending
category series), the series is quarantined with `publish: false` and stays
out of the output — it is never silently filled.

## Layout

```
anu/
  series_registry.json   the data contract: 331 series, sources, units, construction
  scripts/               fetchers (L01-L12), harmoniser (P01), formula (P02), validator (V01)
  dpr/                   12 Data Provenance Records (one per source family)
  bundled/               small canonical extracts for inputs that cannot be re-fetched
                         at their vintage (HSUS historical tables, NATO PDF extract,
                         OMB/DoD pivots, BEA 2000 snapshot)
  data/                  produced by the scripts (gitignored)
    raw/ processed/ final/
  requirements.txt       requests + openpyxl
```

## Series coverage (331 total, 325 published)

| Family | Series | Source | Key needed |
|--------|--------|--------|------------|
| FRED defense (8 categories) | D001–D275 | FRED fredgraph CSV | none |
| SIPRI Milex (cross-country, 7 measures) | XS001–XS007 | SIPRI XLSX | none |
| SIPRI Arms Industry (Top 100) | XS010–XS015 | SIPRI XLSX | none |
| WDI military (6 indicators, all countries) | XS020–XS025 | World Bank API | none |
| HSUS (US 1789–1970 personnel, outlays, war costs) | XS030–XS035 | bundled + public PDFs | none |
| BEA NIPA (5 tables) + legacy snapshot | D276–D280, D297 | BEA API | free key |
| BLS CES defense employment (7 NAICS) | D281–D287 | BLS API | none |
| DoD budget exhibits FY2027 | D288–D293 | comptroller.defense.gov | none* |
| USAspending (quarantined) | D294–D296 | USAspending API | none |
| BEA GDP-by-Industry 3364OT profit rates | D298–D300 | BEA API | free key |
| NATO defence expenditure | XS036–XS039 | NATO PDF + bundled extract | none |
| OMB Function 050 | D310–D311 | whitehouse.gov/omb + bundled extracts | none |

\* the DoD download lane hits bot protection (HTTP 403); canonical extracts
are bundled, the manual fallback is one click away.

## Reproduce

```bash
pip install -r anu/requirements.txt
cd anu/

# key-free sources (no setup beyond internet)
python scripts/L01_fetch_fred_defense.py     # 275 FRED series (~5 min)
python scripts/L02_fetch_wdi_military.py     # World Bank
python scripts/L03_fetch_sipri_milex.py      # SIPRI Milex
python scripts/L04_fetch_sipri_arms_industry.py
python scripts/L05_fetch_dod_budget.py       # bundles + attempts download
python scripts/L08_fetch_bls_defense_employment.py
python scripts/L09_fetch_nato.py
python scripts/L10_fetch_omb.py
python scripts/L12_load_bundled_inputs.py    # HSUS + BEA snapshot

# BEA (free key: https://apps.bea.gov/API/signup/index.cfm)
export BEA_API_KEY=...
python scripts/L06_fetch_bea_nipa.py
python scripts/L07_fetch_bea_profit_inputs.py

# optional verification lane for the quarantined USAspending series
python scripts/L11_fetch_usaspending.py

# build + validate
python scripts/P01_harmonise.py
python scripts/P02_compute_profit_rates.py
python scripts/V01_validate.py
```

`data/final/` then holds one CSV per published series (325 files + the
cross-sectional war-costs table), matching the registry contract.

`make all` runs the key-free chain; `make full` adds the BEA lanes.

## What is validated

`V01_validate.py` checks presence (every published series has output;
quarantined series have none), file counts against the registry, unit
declarations, coverage overlap, and **year-keyed anchor values** published in
the DPRs — SIPRI US milex 2024 = $1,004,901m and US share-of-GDP 2020 =
3.6416%, NATO total 2023 = $1,276,559m and 2.44% of GDP, OMB Function-050
2024 = $826.3bn, SIPRI Top-100 2024 = $679.2bn, BEA 3364OT 1997 VA = 62.5 /
GOS = 14.8 / share = 0.2368. A scale or unit regression in any lane fails
the build.

## Known vintage behavior

The site was built from fetches dated 2026-07-05/2026-07-26. FRED, WDI, BEA
and BLS revise and extend continuously: a fresh run legitimately gains rows
and revises late observations (the validator warns on end-point drift, and
the deployed-site row counts differ where sources have published since).
SIPRI, NATO, DoD and OMB files are vintage-stable documents.

## Where the DPRs live

See `dpr/README.md` — twelve records covering all 331 series, including the
two documented unit corrections (SIPRI share rescale; BEA
millions-not-billions) and the three quarantined series with the exact
procedure to lift quarantine.
