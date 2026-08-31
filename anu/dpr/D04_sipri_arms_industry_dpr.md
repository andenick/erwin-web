# D04: SIPRI Arms Industry Database (Top 100) — Data Provenance Record

## What this covers

6 registered series: XS010 (per-company arms revenues, 100 firms × 23 years),
XS011 (per-company total revenues, same panel), XS014 and XS015 (aggregate
Top-100 totals, current and constant 2024 US$ billions), plus XS012/XS013
(profit, employment) which are **quarantined — publish:false,
status:data_unavailable**.

## Source

- **Name**: SIPRI Arms Industry Database (Top 100, 2002–2024)
- **URL**: https://www.sipri.org/databases/armsindustry
- **Direct files**:
  - companies: `https://www.sipri.org/sites/default/files/SIPRI-Top-100-2002-2024%20%282%29.xlsx`
  - totals: `https://www.sipri.org/sites/default/files/Total-arms-revenues-SIPRI-Top-100-2002-2024.xlsx`
- **License**: free for non-commercial research; attribution required
- **Retrieved**: 2026-07-05; this package re-downloads live (key-free)
- **Format**: XLSX (companies: one sheet per year; totals: one transposed
  sheet) → CSV

## Construction method

1. `L04_fetch_sipri_arms_industry.py` downloads both workbooks.
2. Company parsing is **year-anchored**: every money header in the Top-100
   workbook is year-qualified ("Arms revenues (2024)", "Arms revenues
   (2023)", "Arms revenues as a % of total revenues (2024)", …), so a field
   is accepted only when its header names that sheet's own year and carries
   no disqualifying term (constant / % / share / change). Zero or multiple
   matches raise. Rank must be an integer 1–200, which also rejects the 2002
   sheet's four footnote rows. Result: exactly 100 companies per year,
   2,300 rows.
3. Totals parsing handles the transposed layout (years across a header row;
   "current US$ (billion)" and "constant 2024 US$ (billion)" label rows;
   % change rows skipped).
4. `P01_harmonise.py` passes the panel through (XS010/XS011) and the totals
   through (XS014/XS015).

## Transformations applied

None to values. Revenue figures stay in source units: **USD millions,
current prices** (companies, per row 2 of every sheet) and **USD billions**
(totals file).

## Why XS012/XS013 are quarantined

No sheet of the 2002–2024 workbook publishes a profit or an employment
column — checked sheet by sheet. The old loader carried unreachable mapping
branches for both; the registry and an earlier DPR nevertheless advertised
them as extracted. Rather than repoint those series IDs at a different
measure (candidates: arms share of total revenue; constant-price arms
revenue), they were quarantined. An sid must not silently change what it
measures.

## History worth knowing

The company mapper originally matched headers by keyword without stopping,
so the *last* matching column won: `arms_revenue` came from the prior-year
column on 2003–2024 sheets and from the arms-share column on the 2002 sheet
(shares of 0.004–1.0 beside 41,100-scale levels). The year-anchored resolver
above is the fix, and the fix is *provable*: summing company arms revenues
per year now reproduces SIPRI's independently published totals to +0.000% in
22 of 23 years. The single non-zero year, 2023 (+1.14%), is a documented
source-vintage difference (the 2024 sheet revises 2023 over its own 100
firms; the 2023 sheet carries the 2023 edition) and was not adjusted.

## Known issues

- Chinese company arms revenues are SIPRI estimates (no public disclosure);
  post-2022 Russian state-owned data is opaque.
- Fiscal years vary by company; SIPRI assigns the most-overlapping calendar
  year.

## Validation

`V01_validate.py` anchor: XS014[2024] = 679.2 ($bn current). The companies
sum per year must reconcile to XS014 (Δ = 0.000% in 22/23 years; 2023 =
+1.139%, documented vintage difference).
