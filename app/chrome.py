"""app/chrome.py — Arcanum Site Kit (ASK) context processor for Erwin.

Injects the shared-chrome template vars (site_key, site_title, site_home,
hub_url, author_url, nav, ecosystem, cdf, dpr_url) into every Jinja2
TemplateResponse, so the vendored header / action-footer partials and the
server-rendered Research Triad render with no per-route wiring.

FIXED 2026-07-29 — this file had two defects that together were invisible:

1. ``ECO_PATH`` resolved to ``app/static/_shared/ecosystem.json``. The static tree
   is a SIBLING of ``app/``, not a child (the Dockerfile does ``COPY app /site/app``
   plus ``COPY static /site/static``), so that path existed neither in the tree nor
   in the image. Every page therefore rendered with an EMPTY ecosystem.

2. The loader swallowed the failure in a bare ``except`` with no log line, so
   nothing ever appeared in the container logs.

The visible symptom was subtle enough to survive routing: with an empty ``sites``
list, ``header.html`` falls to its ``{%- else %}`` branch and renders two
hardcoded anchors INSIDE ``.ark-switcher-menu``. ``arcanum-chrome.js`` only
repopulates a switcher whose menu is empty, so it saw two children and bailed —
meaning the switcher showed 2 entries instead of the full estate, permanently,
*with JavaScript enabled*. Silent, self-concealing degradation.

``tests/test_chrome_ecosystem.py`` now asserts the path resolves and that the
manifest parses with a non-empty site list, so this cannot regress quietly.
"""
from __future__ import annotations

import json
import logging
from functools import lru_cache
from pathlib import Path

log = logging.getLogger("erwin.chrome")

BASE = Path(__file__).resolve().parent          # app/
PROJECT = BASE.parent                            # site root — app/ and static/ are siblings
ECO_PATH = PROJECT / "static" / "_shared" / "ecosystem.json"

SITE_KEY = "erwin"
SITE_TITLE = "Erwin"

NAV = [
    {"label": "Explore", "href": "/explore"},
    {"label": "Data", "href": "/data"},
    {"label": "Code", "href": "/code"},
    {"label": "Methodology", "href": "/methodology"},
    {"label": "About", "href": "/about"},
]

_EMPTY = {"sites": [], "anchors": {}}


@lru_cache(maxsize=1)
def _load_ecosystem() -> dict:
    """Load the shared site manifest.

    Failure is non-fatal — the site must still serve — but it is LOUD. A silent
    fallback is exactly what hid the path bug above, so every failure path logs
    with the resolved path included.
    """
    try:
        data = json.loads(ECO_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        log.warning("ecosystem.json not loaded: no such file at %s "
                    "- site switcher and Research Triad will be degraded", ECO_PATH)
        return dict(_EMPTY)
    except (OSError, json.JSONDecodeError) as exc:
        log.warning("ecosystem.json not loaded from %s: %s "
                    "- site switcher and Research Triad will be degraded", ECO_PATH, exc)
        return dict(_EMPTY)

    if not data.get("sites"):
        log.warning("ecosystem.json at %s parsed but contains no sites "
                    "- site switcher will be degraded", ECO_PATH)
    return data


def site_entry() -> dict:
    """This site's own row in the shared manifest."""
    for s in _load_ecosystem().get("sites", []):
        if s.get("key") == SITE_KEY:
            return s
    log.warning("ecosystem.json has no entry with key=%r "
                "- Research Triad will have no cdf block", SITE_KEY)
    return {}


def ark_context(request):
    """Jinja2 context processor - vars for the ASK header/footer/triad partials."""
    path = request.url.path
    nav = [{**n, "active": path.startswith(n["href"])} for n in NAV]
    entry = site_entry()
    return {
        "site_key": SITE_KEY,
        "site_title": SITE_TITLE,
        "site_home": "/",
        "hub_url": "https://heterodata.org",
        "author_url": "https://nickanderson.us",
        "nav": nav,
        "ecosystem": _load_ecosystem(),
        # Consumed by the SERVER-RENDERED Research Triad
        # (partials/adapters/jinja_triad.html.j2). The kit's partials/triad.html is
        # JS-hydrated and is therefore invisible both to `check_cdf.py --mode tree`
        # and to a visitor without JavaScript - use the adapter, not that one.
        # Sourcing cdf from this site's OWN manifest entry keeps the triad's hrefs,
        # formats and size label agreeing with a single authority.
        "cdf": entry.get("cdf"),
        "dpr_url": "/methodology",
    }
