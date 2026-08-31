# Bundled canonical inputs

Small CSV extracts committed with the package because the values they carry
**cannot be re-fetched at their vintage** from a live API, or because the
source server refuses scripted downloads. Each has a DPR explaining
provenance and reproduction:

| Path | What | DPR |
|------|------|-----|
| `hsus/XS030–XS034.csv` | HSUS military personnel (1789–1810), federal defense expenditure (1791–1970), veterans' pensions — OCR-extracted from the public-domain Census 1975 Bicentennial PDF; XS033/XS034 from the Cambridge Millennial tables (© CUP 2006, scholarly reproduction) | [D12](../dpr/D12_hsus_defense_dpr.md) |
| `hsus/hsus_defense_long.csv` | War costs by conflict (Y 849–855), 9 wars | [D12](../dpr/D12_hsus_defense_dpr.md) |
| `nato/nato_defence_expenditure_2014_2025_long.csv` | Block-1 extract of NATO's def-exp-2025 PDF (792 rows, 32 allies + aggregates) | [D09](../dpr/D09_nato_dpr.md) |
| `omb/D310.csv, D311.csv` | OMB Historical Tables 3.2 (Function-050 subfunction sum) and 9.4 pivots, FY2027 vintage | [D10](../dpr/D10_omb_dpr.md) |
| `dod/*.csv` | DoD FY2027 budget exhibit extracts (M-1, O-1, P-1, R-1, C-1, RF-1) — the server 403s scripted downloads | [D05](../dpr/D05_dod_budget_dpr.md) |
| `bea/bea_nipa_defense_2000_snapshot.csv` | 2000Q1–Q4 NIPA defense/nondefense lines from a 2025-09-29 vintage snapshot (D297, publish:false) | [D06](../dpr/D06_bea_nipa_dpr.md) |

The corresponding L## fetchers stage these into `data/raw/` and, where a
public download exists (NATO PDF, OMB bundle), also fetch the source
document for the record.
