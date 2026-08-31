# D07: Defense-Adjacent Manufacturing Profit Rates (BEA GDP-by-Industry 3364OT) — Data Provenance Record

## What this covers

3 series (D298–D300): gross operating surplus, value added, and the profit
share of value added for BEA industry **3364OT** ("Other transportation
equipment" = NAICS 3364 aerospace products & parts + NAICS 3366 ships &
boats), 1997–2024, annual, current dollars.

## Why this industry

3364OT is the finest annual defense-relevant manufacturing industry the
public BEA API publishes — the two manufacturing sectors most dominated by
prime defense contractors (Lockheed Martin, Boeing, RTX, General Dynamics,
Northrop Grumman, Huntington Ingalls…). BEA does **not** publish 6-digit
NAICS profit data (336415 aircraft engines, 336611 shipbuilding, 332994
small arms) through the annual GDP-by-Industry API; true prime-contractor
profit rates would need benchmark I-O tables or company 10-K data.

**Scope caveat**: 3364OT is defense-ADJACENT, not defense-only — it includes
civilian aerospace (Boeing commercial) and civilian shipbuilding. Treat it
as an upper bound on defense-contractor manufacturing profit intensity.

## Source

- **Name**: U.S. Bureau of Economic Analysis, GDP-by-Industry (BEA Data API)
- **API**: `https://apps.bea.gov/api/data`, dataset `GDPbyIndustry`,
  TableID 6 (Components of Value Added), Industry `3364OT`, Frequency A,
  Year ALL — free key required (`BEA_API_KEY`)
- **License**: public domain
- **Retrieved**: 2026-07-26 (site build); this package re-fetches live
- **Units**: **billions of current dollars** (the API's own table note:
  "Components of Value Added by Industry [Billions of dollars]"). Anchor:
  1997 value added = 62.5.

## Construction method — and the formula rule

| Sid | Variable | Units | Construction |
|-----|----------|-------|--------------|
| D298 | gross_operating_surplus | billions_usd | direct (T6 "Gross operating surplus" row, 3364OT) |
| D299 | value_added | billions_usd | direct (T6 industry row "Other transportation equipment" — in Table 6 the industry-name row IS value added) |
| D300 | profit_share_of_value_added | ratio | **formula = D298 / D299**, computed by `P02_compute_profit_rates.py` |

D300 is the registry's only formula-type series. Per the no-lazy-splices
rule, the ratio is **never spliced by growth rate** — the components are
fetched and the ratio recomputed on every build, so any component revision
flows through automatically. `P02` also enforces a range check (shares in
[0, 1.5]) as a scale-error tripwire.

Note on API row labels: GDP-by-Industry rows carry their label in the
`IndustrYDescription` key (exact casing). The value-added row is labelled
with the industry name, not "value added" — the harmoniser matches on the
label and the DPR records the mapping.

## Known issues

- Civilian/defense mix is not separable within 3364OT (see scope caveat).
- GDP-by-Industry annual data lags the NIPA release schedule; 2024 values
  are preliminary and subject to revision.

## Validation

`V01_validate.py` anchors: D298[1997] = 14.8, D299[1997] = 62.5,
D300[1997] = 0.2368 (all ±small tolerance), plus the [0, 1.5] range check
on every D300 row.
