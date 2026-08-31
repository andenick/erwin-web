#!/usr/bin/env python3
"""
L11: USAspending.gov verification lane (quarantined series D294-D296).

The three registered USAspending series (D294 obligations by PSC, D295 by
NAICS, D296 top contractors - all labeled "FY2024") are QUARANTINED
(publish:false, status:data_unavailable). Their cached API responses were
built with agency/fiscal-year filters placed at the top level of the POST
body, which /search/spending_by_category/ ignores - so the responses hold
government-wide, all-award-type totals from 2007 onward, not DoD FY2024
(row 1 of the recipients file was a $40.35 trillion "MULTIPLE RECIPIENTS"
aggregation artifact against a true DoD FY2024 contract total of $465.5bn).

This fetcher exists to verify the corrected request-body contract and to
support lifting the quarantine. It runs two probe calls:

  1. /search/spending_by_category/recipient/ with filters NESTED CORRECTLY
     (filters.agencies by name, filters.time_period spanning FY2024,
     contracts-only award_type_codes). Expected FY2024 DoD top recipients:
     Lockheed Martin ~$14.4bn, Boeing ~$8.6bn, Electric Boat ~$8.6bn.
  2. /search/spending_by_geography/ (already verified correct): state-level
     FY2024 DoD contract obligations, ~57 rows, total ~$426.7bn.

Lifting the quarantine requires: a corrected re-fetch of the three categories,
reconciliation of the total against the bulk-file $465.5bn figure, confirmation
that row 1 is a real recipient, and only then flipping publish in the registry.

Key-free: https://api.usaspending.gov (public API, no key).
Output: anu/data/raw/usaspending/*.json
Serves: D294-D296 (quarantined - verification lane only)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import requests

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw" / "usaspending"
BASE = "https://api.usaspending.gov/api/v2"


def probe_recipients() -> int:
    """Correctly-filtered DoD FY2024 contract recipients (top 10)."""
    body = {
        "filters": {
            "agencies": [{
                "type": "awarding",
                "tier": "toptier",
                "name": "Department of Defense",
            }],
            "time_period": [{
                "start_date": "2023-10-01", "end_date": "2024-09-30",
                "date_type": "action_date",
            }],
            "award_type_codes": ["A", "B", "C", "D"],
        },
        "category": "recipient",
        "limit": 10,
    }
    r = requests.post(f"{BASE}/search/spending_by_category/recipient/",
                      json=body, timeout=120)
    if r.status_code != 200:
        print(f"  recipients probe: HTTP {r.status_code}: {r.text[:200]}")
        return 1
    results = r.json().get("results", [])
    out = RAW_DIR / "dod_fy2024_top_recipients_probe.json"
    out.write_text(json.dumps(r.json(), indent=2), encoding="utf-8")
    print(f"  recipients probe: {len(results)} rows -> {out.name}")
    for row in results[:5]:
        print(f"    {row.get('name', '?')}: {row.get('amount', 0):,.0f}")
    print("  (expected leading order: Lockheed Martin, Boeing, Electric Boat,"
          " Humana Government Business, Raytheon)")
    return 0


def probe_geography() -> int:
    """State-level FY2024 DoD contract obligations (verified-correct call)."""
    body = {
        "filters": {
            "agencies": [{
                "type": "awarding",
                "tier": "toptier",
                "name": "Department of Defense",
            }],
            "time_period": [{
                "start_date": "2023-10-01", "end_date": "2024-09-30",
                "date_type": "action_date",
            }],
            "award_type_codes": ["A", "B", "C", "D"],
        },
        "scope": "place_of_performance",
        "geo_layer": "state",
    }
    r = requests.post(f"{BASE}/search/spending_by_geography/", json=body,
                      timeout=120)
    if r.status_code != 200:
        print(f"  geography probe: HTTP {r.status_code}: {r.text[:200]}")
        return 1
    results = r.json().get("results", [])
    out = RAW_DIR / "dod_fy2024_by_state_probe.json"
    out.write_text(json.dumps(r.json(), indent=2), encoding="utf-8")
    total = sum(x.get("amount", 0) for x in results if isinstance(x, dict))
    print(f"  geography probe: {len(results)} states, total ${total/1e9:,.1f}bn "
          f"-> {out.name}")
    return 0


def main() -> int:
    print("L11: USAspending verification probes (quarantine lane)")
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    rc = probe_recipients()
    rc |= probe_geography()
    if rc == 0:
        print("L11 done. Probes only - no quarantined series data is ingested.")
    return rc


if __name__ == "__main__":
    sys.exit(main())
