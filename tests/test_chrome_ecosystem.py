"""Regression guard for the 2026-07-29 empty-ecosystem defect.

`app/chrome.py` resolved the shared site manifest as
``Path(__file__).parent / "static" / "_shared" / "ecosystem.json"`` — i.e. under
``app/`` — but the static tree is a SIBLING of ``app/``. The loader therefore
always fell into its except branch and every page rendered with an empty
ecosystem: the site switcher showed 2 hardcoded entries instead of the estate,
and the server-rendered Research Triad had no ``cdf`` block.

It survived undetected because (a) the except branch was bare and logged nothing,
and (b) `arcanum-chrome.js` only repopulates a switcher whose menu is EMPTY — the
`{%- else %}` fallback put two anchors inside it, so the JS saw children and
bailed. Permanent, silent, and JS-proof.

These tests fail loudly if any part of that combination returns.

Run directly (`python tests/test_chrome_ecosystem.py`) or under pytest. Note the
sibling `test_telemetry_counts.py` is a standalone script that calls `sys.exit`,
so `pytest tests/` cannot collect the whole directory — target this file.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import chrome  # noqa: E402


def test_eco_path_resolves_to_a_real_file():
    """The manifest path must exist. This is the original defect."""
    assert chrome.ECO_PATH.is_file(), (
        f"ecosystem.json not found at {chrome.ECO_PATH}. "
        "app/ and static/ are SIBLINGS - the path must be PROJECT/static/_shared/, "
        "not BASE/static/_shared/."
    )


def test_eco_path_is_not_under_the_app_package():
    """Guard the specific wrong shape, not just the symptom."""
    assert "app" not in chrome.ECO_PATH.relative_to(chrome.PROJECT).parts, (
        f"{chrome.ECO_PATH} resolves inside the app package again - "
        "that directory does not exist in the tree or the image."
    )


def test_ecosystem_parses_and_is_not_empty():
    eco = chrome._load_ecosystem()
    assert eco.get("sites"), (
        "ecosystem.json parsed but has no sites - the switcher would fall back to "
        "its 2-anchor stub, which the JS will then refuse to replace."
    )


def test_this_site_has_its_own_entry_with_a_cdf_block():
    entry = chrome.site_entry()
    assert entry, f"no {chrome.SITE_KEY!r} entry in the vendored ecosystem.json"
    assert entry.get("cdf"), (
        f"{chrome.SITE_KEY!r} entry has no cdf block - the Research Triad would "
        "render without one, and D13 depends on it."
    )


def test_context_processor_exposes_a_populated_ecosystem_and_cdf():
    """End-to-end: what a template actually receives."""

    class _URL:
        path = "/"

    class _Req:
        url = _URL()

    ctx = chrome.ark_context(_Req())
    assert ctx["ecosystem"].get("sites"), "context processor handed templates an empty ecosystem"
    assert ctx["cdf"], "context processor handed templates no cdf block"
    assert ctx["site_key"] == chrome.SITE_KEY


if __name__ == "__main__":
    failures = []
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS {name}")
            except AssertionError as exc:
                failures.append(name)
                print(f"FAIL {name}: {exc}")
    print(f"\n{'FAILED' if failures else 'OK'} - {len(failures)} failure(s)")
    sys.exit(1 if failures else 0)
