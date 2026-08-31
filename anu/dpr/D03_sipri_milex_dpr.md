# D03: SIPRI Military Expenditure Database (Milex) — Data Provenance Record

## What this covers

7 series (XS001–XS007): SIPRI's cross-country military expenditure panel in
seven measures — current US$, constant (2024) US$, share of GDP, share of
government spending, per capita, and local currency (calendar and financial
years), 174 countries plus regional totals, 1949–2025.

## Source

- **Name**: SIPRI Military Expenditure Database
- **URL**: https://www.sipri.org/databases/milex (DOI 10.55163/CQGC9685)
- **Direct file**: `https://www.sipri.org/sites/default/files/SIPRI-Milex-data-1949-2025_v1.2.xlsx`
- **License**: free for non-commercial research; attribution required
  (https://www.sipri.org/about/terms-and-conditions)
- **Retrieved**: 2026-07-05; this package re-downloads live (key-free)
- **Format**: XLSX (one sheet per measure) → long CSV

## Construction method

1. `L03_fetch_sipri_milex.py` downloads the workbook and melts each of the
   seven data sheets to long format
   (`country, year, variable_name, value, unit`).
2. `P01_harmonise.py` filters the long CSV to each series' sheet and writes
   `data/final/<sid>.csv`.

## Transformations applied — exactly two, both documented corrections

1. **Percent rescale (×100)**. SIPRI stores "Share of GDP" and "Share of
   Govt. spending" as *fractions* with an Excel percent number-format: the
   cell holds `0.0364157637` and displays `3.64%`. openpyxl reads the stored
   fraction, so both share sheets are multiplied by 100 to agree with their
   declared unit (percent). Anchor: United States 2020 share of GDP =
   3.6416 after rescale (the pre-fix value 0.0364 was a 100× scale error
   against WDI's MS.MIL.XPND.GD.ZS, which reports 3.65051 for the same
   country-year; the residual 0.24% is a genuine publisher difference).
2. **Exact sheet-name unit table.** Units are assigned from an exact
   sheet-name map, not a keyword scan. An earlier keyword mapper tested for
   `"usd"` and missed SIPRI's actual sheet names ("Current US$"), labelling
   35,202 of 54,326 rows `unit == "unknown"`; an unmapped sheet now aborts
   the run instead.

**Units (per SIPRI's own workbook headers):** current and constant US$ sheets
are in **millions** ("US$ m." / "constant (2024) US$ m." — US 2024 =
1,004,901 = $1.005tn); local-currency sheets are whole units of each
country's currency (not USD, not millions); per-capita is current USD.

## Known issues

- SIPRI applies its own estimation methodology; figures can differ from
  national government reports. Non-reporting years carry SIPRI gap estimates
  (see the workbook's footnotes sheet).
- Constant-dollar series use 2024 as base year.
- The two corrections above mean anyone who consumed the pre-2026-07-31
  package saw shares 100× too small and money rows with ambiguous units;
  re-derive from this package.

## Validation

`V01_validate.py` anchors (reproduced at build time):
XS001[United States of America, 2024] = 1,004,901 ($m current);
XS003[United States of America, 2020] = 3.6416 (% GDP).
