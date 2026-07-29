"""app/chrome.py — Arcanum Site Kit (ASK) context processor for Erwin.

Injects the shared-chrome template vars (site_key, site_title, site_home,
hub_url, nav, ecosystem, dpr_url) into every Jinja2 TemplateResponse, so the
vendored header.html/footer.html partials render correctly with no per-route
wiring.
"""
from __future__ import annotations
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
ECO_PATH = BASE / "static" / "_shared" / "ecosystem.json"

NAV = [
    {"label": "Explore", "href": "/explore"},
    {"label": "Data", "href": "/data"},
    {"label": "Code", "href": "/code"},
    {"label": "Methodology", "href": "/methodology"},
    {"label": "About", "href": "/about"},
]


def _load_ecosystem() -> dict:
    try:
        return json.loads(ECO_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"sites": [], "anchors": {}}


def ark_context(request):
    """Jinja2 context processor — vars for the ASK header/footer partials."""
    path = request.url.path
    nav = [{**n, "active": path.startswith(n["href"])} for n in NAV]
    return {
        "site_key": "erwin",
        "site_title": "Erwin",
        "site_home": "/",
        "hub_url": "https://heterodata.org",
        "author_url": "https://nickanderson.us",
        "nav": nav,
        "ecosystem": _load_ecosystem(),
        "dpr_url": "/methodology",
    }
