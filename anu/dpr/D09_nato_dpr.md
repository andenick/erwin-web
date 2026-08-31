# D09: NATO Defence Expenditure — Data Provenance Record

## What this covers

4 series (XS036–XS039): NATO aggregate defence expenditure — NATO Total and
NATO Europe and Canada, each in million US$ (current prices and exchange
rates) and as a share of GDP, 2014–2025.

## Source

- **Name**: NATO — *Defence Expenditure of NATO Countries (2014–2025)*
  (press-release tables, 17 pp)
- **URL**: https://www.nato.int/content/dam/nato/webready/documents/finance/def-exp-2025-en.pdf
- **License**: NATO public-release document; free download, citation requested
- **Retrieved**: 2026-07-26 (site build; 4,185,609 B exactly — the download
  lane reproduces the same byte count)
- **Format**: PDF tables → long CSV (bundled extract)

## Construction method

1. `L09_fetch_nato.py` downloads the source PDF for the record and stages
   the bundled canonical extract
   (`anu/bundled/nato/nato_defence_expenditure_2014_2025_long.csv`, 792 data
   rows = 33 labels × 12 years) into `data/raw/nato/`.
2. `P01_harmonise.py` filters the long CSV on (aggregate, measure) and
   writes `data/final/<sid>.csv` as `year, variable, value, unit, source`.

The extract is a block-1-only text parse of the PDF: Table 2 (expenditure,
$M current) and Table 3 (share of GDP) each have a second block
(constant-price / annual real change) that is deliberately excluded — the
split point is the second "2025e" column header. The per-country panel (32
allies) rides along in the long CSV for future expansion. 2024e/2025e are
NATO estimates.

## Transformations applied

None to values — the parse is a transcription. Aggregates are taken from
NATO's own "NATO Total" and "NATO Europe and Canada" rows, not recomputed.

## Known issues

- NATO's definition is **broader than SIPRI's** (includes military pensions
  and some paramilitary forces): expect NATO totals ≥ SIPRI NATO-member
  sums; the wedge itself is informative (cross-check against D03).
- The 2%-of-GDP guideline (XS037) is the headline burden-sharing metric.
- Reproducing the extract from a future PDF requires the same block-1-only
  split; the parser logic is documented above and in the fetcher.

## Validation

`V01_validate.py` anchors (reproduced at build time):
XS036[2023] = 1,276,559 ($M) and XS037[2023] = 2.44 (% GDP) — both match
NATO's published totals.
