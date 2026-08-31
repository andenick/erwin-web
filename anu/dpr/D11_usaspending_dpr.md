# D11: USAspending.gov — DoD Contract Data (QUARANTINED) — Data Provenance Record

## What this covers

3 series (D294–D296), all **quarantined: publish:false,
status:data_unavailable** — "obligations by Product/Service Code",
"obligations by NAICS industry", "Top 100 defense contractors", originally
labeled FY2024. They are NOT published, and nothing in this package ingests
data for them.

## What happened

The three category extracts were requested with `agency_id`, `fiscal_year`
and `award_type_codes` placed at the **top level of the POST body**.
`/search/spending_by_category/` reads selectors only inside `filters` and
silently drops unknown top-level keys — so all three filters were ignored
and the endpoint answered its default search: **government-wide,
all-award-type totals from 2007 onward**, not DoD FY2024.

Evidence from the cached responses: the recipients file's row 1 is
`MULTIPLE RECIPIENTS` at **$40.35 trillion** (an aggregation artifact), row
2 is a state Medicaid agency at $1.06tn; the file totals $52.9tn. The
PSC and NAICS files total $7.19tn and $9.63tn. For scale: DoD FY2024
contract obligations are **$465.5bn across 39,447 vendors** (computed from
USAspending's FY2024_097_Contracts_Full bulk award file; Lockheed Martin
largest at $40.96bn). A single row of the quarantined recipients series is
87× the entire real universe.

Relabelling was considered and refused: both the agency scope and the time
window are wrong, the true window is not recorded in the response, and
repointing an sid at a different measure is exactly what the SIPRI
profit/employment quarantine (D04) refused. **Quarantined, not relabelled.**

The sibling geography call (`/search/spending_by_geography/`) had the same
body defect, was fixed first, and is correct: FY2024 DoD obligations by
state total $426.7bn across 57 rows — sitting sensibly beside the $465.5bn
bulk figure, which is precisely the sanity check the three category series
fail.

## Source

- **Name**: USAspending.gov API v2
- **URL**: https://api.usaspending.gov/ (https://api.usaspending.gov/docs/)
- **License**: public domain (DATA Act of 2014)
- **Format**: JSON API

## The verification lane

`L11_fetch_usaspending.py` runs two probes with the **corrected** body
contract (filters nested under `filters`; agency matched by *name*;
`filters.time_period` spanning 1 Oct FY-1 → 30 Sep FY; contracts-only
award_type_codes):

1. DoD FY2024 top recipients — expected order: Lockheed Martin (~$14.4bn),
   Boeing (~$8.6bn), Electric Boat (~$8.6bn), Humana Government Business,
   Raytheon.
2. DoD FY2024 obligations by state — expected ~57 rows, ~$426.7bn total.

## How to lift the quarantine

1. Re-fetch the three categories with the corrected body (L11 shows the
   contract).
2. **Reconcile** the transaction-level total against the $465.5bn bulk-file
   figure — the two are different measures and the gap must be explained,
   not averaged away.
3. Confirm row 1 of recipients is a real recipient, not an aggregation
   artifact.
4. Only then flip `publish`/`status` in `series_registry.json`.

## Known issues

- USAspending captures ALL DoD obligations — TRICARE/medical payments to
  state Medicaid agencies appear in recipients, not defense materiel.
- Obligations ≠ outlays; amounts are nominal.

## Validation

`V01_validate.py` requires that **no** output file exists for D294–D296
(quarantine enforcement) and prints the expected probe totals above.
