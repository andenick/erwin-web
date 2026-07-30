"""app/package.py — the ONE place the Erwin data root is resolved.

WHY THIS MODULE EXISTS (2026-07-28; re-hardened 2026-07-29)
----------------------------------------------------------
Erwin used to resolve its data root in TWO modules (``main.py`` and
``data_api.py``), with a comment in each telling the next reader to "keep these
two lines identical". A comment is not a mechanism: when the two drifted, every
page still returned **HTTP 200 while the site served nothing**.

The remedy is structural: **there is only one line.** Every module that needs the
package imports ``PKG`` (or a helper) from here. Adding a second ``os.environ``
read for the data root anywhere under ``app/`` is a defect, and
``tests/test_data_root_single_source.py`` fails the build if one appears.

The default is the CONTAINER MOUNT PATH, never a workstation path — a workstation
absolute path in shipped code is a publication-blocking leak, and a wrong default
is exactly how the original defect stayed invisible.

Everything served from here is PRE-GENERATED on the workstation
(``tools/build_web_manifest.py``, ``tools/build_bundle.py``) and shipped inside
the read-only mount. The serving container derives nothing.
"""
from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path

#: The environment variable every deployment sets. Named once, read once.
ENV_VAR = "ERWIN_WEB_PKG"

#: Container mount point, matching docker-compose.yml's volume target.
DEFAULT = "/data/Erwin_Web_v1.0.0"

PKG = Path(os.environ.get(ENV_VAR, DEFAULT))

CHOPPED = PKG / "chopped"
CHOPPED_PARQUET = PKG / "chopped_parquet"
MANIFEST = PKG / "WEB_MANIFEST.json"
REGISTRY = PKG / "series_registry.json"
DICTIONARY = PKG / "data_dictionary.csv"
CITATION = PKG / "CITATION.cff"
LLMS_TXT = PKG / "llms.txt"
BUNDLES = PKG / "bundles"
DATA_BUNDLE = BUNDLES / "data" / "erwin_data_v1.zip"
DATA_BUNDLE_MANIFEST = BUNDLES / "data" / "BUNDLE_MANIFEST.csv"
PROVENANCE = PKG / "PROVENANCE.csv"
TERMS = PKG / "TERMS.md"

# ------------------------------------------------------ path-traversal safety -

#: An Erwin series id: D### or XS###. Anything else is not an id, so it is not
#: looked up on disk at all. This is the FIRST of two independent gates.
SID_RE = re.compile(r"^[A-Za-z]{1,4}[0-9]{1,6}$")


def safe_file(base: Path, sid: str, suffix: str) -> Path | None:
    """Resolve ``base/<sid><suffix>`` or return None. Traversal-safe.

    Two independent gates, because one is one too few:

    1. ``sid`` must match ``SID_RE`` — no separators, no dots, no ``..``, so a
       traversal payload never reaches the filesystem.
    2. The RESOLVED path must still sit inside the RESOLVED ``base``. This catches
       what pattern-matching cannot: a symlink planted inside ``chopped/`` that
       points out of the mount. The mount is read-only, but "read-only" protects
       the data, not the reader.

    Callers turn None into a 404 — never a 400 and never an error message that
    echoes the input, since either tells a prober that their payload was
    interesting (the race site's 404-on-traversal is the reference behaviour).
    """
    if not SID_RE.match(sid or ""):
        return None
    try:
        root = base.resolve(strict=True)
        target = (root / f"{sid}{suffix}").resolve(strict=True)
    except (OSError, RuntimeError):
        return None
    if root != target.parent or not target.is_file():
        return None
    return target


#: Empty shape returned when the package is not mounted. It has the SAME KEYS as
#: a real manifest, so a template can never silently render a blank number as if
#: it were a real one — every count is 0 and `available` is False.
EMPTY_META: dict = {
    "available": False,
    "counts": {
        "series_published": 0, "series_total": 0, "chopped_csv": 0,
        "chopped_parquet": 0, "series_chartable": 0, "series_cross_section": 0,
        "series_not_chartable": 0, "series_no_file": 0, "observations_total": 0,
        "excluded": 0, "by_category": {},
    },
    "by_category": {},
    "series": [],
    "by_id": {},
    "bundles": {},
    "files": {},
    "honest_presentation": {},
}


@lru_cache(maxsize=1)
def _load_manifest_cached(mtime: float) -> dict:
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    data["available"] = True
    # `by_id` lets a template cite a per-series fact without a literal being
    # typed into the HTML. Erwin's README contradicted itself, 330 vs 326,
    # because a number was typed once and the data moved underneath it.
    data["by_id"] = {s["sid"]: s for s in data.get("series", [])}
    return data


def meta() -> dict:
    """The site's real numbers, read from the package's own WEB_MANIFEST.json."""
    try:
        return _load_manifest_cached(MANIFEST.stat().st_mtime)
    except Exception:
        return EMPTY_META


def series_index() -> dict[str, dict]:
    """sid -> the manifest's per-series record (empty dict if unmounted)."""
    return meta().get("by_id", {})


#: Preferred landing chart for /explore. A default chart on load is mandatory:
#: an empty 520px plot frame reads as "broken" or, worse, as "no data". This was
#: the single worst finding of the 2026-07-29 estate review.
#: D028 = national defense as a share of GDP, annual 1929-2024 (BEA NIPA). It is
#: the site's thesis in one line, so it is the right thing to have already drawn
#: when a visitor arrives.
PREFERRED_DEFAULTS = ("D028", "D025", "D001")


def default_series() -> str | None:
    """A sid that is CHARTABLE according to the manifest, or None.

    Never a bare hardcoded id: each preference is checked against the manifest
    first, so a package where the preferred series stopped being chartable falls
    back to a real one instead of rendering a broken default.
    """
    idx = series_index()
    for sid in PREFERRED_DEFAULTS:
        rec = idx.get(sid)
        if rec and rec.get("chartable"):
            return sid
    for sid, rec in idx.items():
        if rec.get("chartable"):
            return sid
    return None
