"""pytest wiring for the Erwin test tree.

TWO JOBS

1. Put the site root on ``sys.path`` so ``from app import ...`` works whether the
   suite is run from the repo root or from inside ``tests/``.

2. Exclude ``test_telemetry_counts.py`` from COLLECTION. That file is a standalone
   count-asserting script: it does its work at import time and finishes with
   ``sys.exit``, which crashes pytest's collector with ``INTERNALERROR ... caught
   unexpected SystemExit`` and takes the ENTIRE suite down with it — every other
   test reports "no tests ran", which reads exactly like a green run if you only
   look at the exit code of a wrapper. Before this file existed, ``pytest tests/``
   could not run at all and the workaround was to name each file individually.

   The script still runs, and is still part of the gate:

       python tests/test_telemetry_counts.py     # exit 0 = PASS

   ``tools/gate.py`` covers the served surface; that script covers the telemetry
   rows. Neither replaces the other.
"""
from __future__ import annotations

import sys
from pathlib import Path

SITE_ROOT = Path(__file__).resolve().parent.parent
if str(SITE_ROOT) not in sys.path:
    sys.path.insert(0, str(SITE_ROOT))

collect_ignore = ["test_telemetry_counts.py"]
