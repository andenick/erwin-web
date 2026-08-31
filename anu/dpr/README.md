# Data Provenance Records

One DPR per series family / source. Together they cover all 331 series in
`series_registry.json` (the registry's `construction.dpr` field points each
series at its record).

| DPR | Family | Series | Count |
|-----|--------|--------|-------|
| [D01](D01_fred_defense_dpr.md) | FRED (NBER Macrohistory, NIPA, PPI, industrial production, veterans, state/metro) | D001–D275 | 275 |
| [D02](D02_wdi_military_dpr.md) | World Bank WDI military indicators | XS020–XS025 | 6 |
| [D03](D03_sipri_milex_dpr.md) | SIPRI Military Expenditure Database | XS001–XS007 | 7 |
| [D04](D04_sipri_arms_industry_dpr.md) | SIPRI Arms Industry (Top 100) | XS010–XS015 | 6 |
| [D05](D05_dod_budget_dpr.md) | DoD Comptroller FY2027 budget exhibits | D288–D293 | 6 |
| [D06](D06_bea_nipa_dpr.md) | BEA NIPA (API) + legacy 2000 snapshot | D276–D280, D297 | 6 |
| [D07](D07_bea_profit_rates_dpr.md) | BEA GDP-by-Industry 3364OT profit rates | D298–D300 | 3 |
| [D08](D08_bls_defense_employment_dpr.md) | BLS CES defense-related employment | D281–D287 | 7 |
| [D09](D09_nato_dpr.md) | NATO defence expenditure | XS036–XS039 | 4 |
| [D10](D10_omb_dpr.md) | OMB Historical Tables (Function 050) | D310–D311 | 2 |
| [D11](D11_usaspending_dpr.md) | USAspending (quarantined series + verification lane) | D294–D296 | 3 |
| [D12](D12_hsus_defense_dpr.md) | Historical Statistics of the United States | XS030–XS035 | 6 |
| | | **Total** | **331** |

Five series are `status: data_unavailable` and withheld from publication
(XS012, XS013 — measures the source does not publish; D294–D296 —
quarantined extraction defects, see D11). D297 is published-by-registry as a
superseded snapshot with `publish: false`. Nothing was estimated, imputed or
proxied to fill any of them.
