# D05: DoD Comptroller Budget Exhibits FY2027 — Data Provenance Record

## What this covers

6 series (D288–D293): the FY2027 President's Budget request exhibits —
M-1 Military Personnel, O-1 Operation & Maintenance, P-1 Procurement, R-1
RDT&E, C-1 Military Construction, RF-1 Revolving Funds.

## Source

- **Name**: U.S. Department of Defense, Office of the Under Secretary of
  Defense (Comptroller) — FY2027 Budget Materials
- **URL**: https://comptroller.defense.gov/Budget-Materials/
  (direct files under `/Portals/45/Documents/defbudget/FY2027/`, e.g.
  `m1_display.xlsx` … `rf1_display.xlsx`)
- **License**: public domain (U.S. federal government publication)
- **Retrieved**: 2026-07-05; this package stages the canonical extracts and
  attempts a fresh download
- **Format**: XLSX → CSV

## Construction method

1. `L05_fetch_dod_budget.py` first stages the canonical per-exhibit extracts
   bundled in `anu/bundled/dod/` (these carry the registered values).
2. It then attempts to download the seven exhibit workbooks for the record.
   **comptroller.defense.gov sits behind bot protection and answers scripted
   requests with HTTP 403**; if that happens, fetch the exhibits manually
   from the Budget Materials page and drop them in `data/raw/dod/`. The
   bundled extracts remain canonical either way.
3. `P01_harmonise.py` passes each exhibit's extract through as
   `data/final/<sid>.csv` — the series IS the exhibit table.

## Transformations applied

None — figures as published. Values are in **thousands of dollars**.
Multi-line headers are preserved as-is (some header cells contain data-row
values where the exhibit layout puts summary figures; that is the source's
own layout, reproduced honestly).

## Known issues

- Fiscal years: FY2027 = 1 Oct 2026 – 30 Sep 2027. Sheets cover FY2025
  actuals, FY2026 enacted, FY2027 request.
- The President's Budget is a *request*; enacted appropriations differ.
- C-1 (D292) is the project-level construction sheet, not a totals sheet.
- P-1R (Procurement Reserve, downloaded for completeness) is not a
  registered series.
- Cross-validations: P-1 procurement totals vs USAspending obligations
  (D11); M-1 personnel costs vs BEA NIPA military compensation (D06/D01).
- The traditional "Green Book" PDF was not available at the expected URL for
  FY2027 at acquisition time.

## Validation

`V01_validate.py`: presence and non-empty units; row counts in the low
hundreds to ~1,100 per exhibit as published.
