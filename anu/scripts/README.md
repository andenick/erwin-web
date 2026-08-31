# Running the Erwin replication pipeline

Execution order — loaders (any order among themselves), then processors,
then validator:

```bash
# key-free fetchers
L01_fetch_fred_defense.py          # 275 FRED series via fredgraph.csv (no key)
L02_fetch_wdi_military.py          # World Bank indicators API
L03_fetch_sipri_milex.py           # SIPRI Milex XLSX + parse (percent rescale)
L04_fetch_sipri_arms_industry.py   # SIPRI Top-100 XLSX + year-anchored parse
L05_fetch_dod_budget.py            # bundled canonical extracts + download attempt
L08_fetch_bls_defense_employment.py# BLS API v2 (optional BLS_API_KEY)
L09_fetch_nato.py                  # NATO PDF download + bundled extract
L10_fetch_omb.py                   # OMB bundle download + bundled extracts
L12_load_bundled_inputs.py         # stage bundled HSUS + BEA snapshot CSVs

# key-required fetchers (free keys)
L06_fetch_bea_nipa.py              # needs BEA_API_KEY
L07_fetch_bea_profit_inputs.py     # needs BEA_API_KEY

# verification only (no data ingested)
L11_fetch_usaspending.py           # corrected-filter probes for the quarantine lane

# processors
P01_harmonise.py                   # raw -> data/final/<sid>.csv per the registry
P02_compute_profit_rates.py        # D300 = D298 / D299 (formula, never spliced)

# validator
V01_validate.py                    # presence, counts, units, coverage, refval anchors
```

## Notes per loader

- **L01** derives its series list from `../series_registry.json`; `--only
  D001,D002` fetches a subset, `--limit N` the first N (smoke tests). It
  skips files already on disk, so re-runs resume.
- **L03/L04** abort loudly on unrecognized SIPRI sheet layouts or ambiguous
  column matches rather than guessing — see the DPRs for the two documented
  corrections this enforces.
- **L05** stages the canonical DoD extracts bundled in `../bundled/dod/`
  before attempting downloads; comptroller.defense.gov may answer 403 to
  scripted downloads (bot protection). Manual fallback: download the
  FY2027 `*-1 display` XLSX files from
  https://comptroller.defense.gov/Budget-Materials/ into `data/raw/dod/`.
- **L06/L07** need `BEA_API_KEY` (free:
  https://apps.bea.gov/API/signup/index.cfm). L06 also stages the bundled
  2000-only BEA snapshot (D297).
- **L08** chunks BLS queries into decade windows (the API caps ~10 years per
  call without a registration key).
- **L09/L10/L12** stage bundled canonical extracts; downloads are for the
  record and to diff future vintages.

## API keys

| Source | Key | How |
|--------|-----|-----|
| FRED | none (fredgraph CSV endpoint) | - |
| World Bank | none | - |
| SIPRI | none (public XLSX downloads) | - |
| BLS | optional (`BLS_API_KEY`) — raises rate limits | https://data.bls.gov/registrationEngine/ |
| BEA | required (`BEA_API_KEY`) | https://apps.bea.gov/API/signup/index.cfm |
| USAspending | none | - |
| DoD / OMB / NATO | none (public documents; DoD may 403 scripted XLSX downloads) | - |
