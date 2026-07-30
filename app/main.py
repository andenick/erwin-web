"""Erwin — Defense Economics (erwin.heterodata.org).

FastAPI + Jinja site served by gunicorn in Docker. Every number and every download
comes from the published data package, mounted read-only by docker-compose. The
mount path is resolved in ``app/package.py`` and NOWHERE else — that module owns the
environment variable and is the only place it is named. Two modules resolving it
independently once made the site serve an empty catalog on HTTP 200.

Nothing here fabricates or derives data. The package is built on the workstation by
``tools/build_web_manifest.py`` + ``tools/build_bundle.py``.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app import chrome                              # shared-chrome context processor
from app import package                             # THE data root
from app import telemetry as erwin_telemetry        # first-party usage telemetry
from app.data_api import router as data_router      # real-data /api endpoints
from app.downloads import router as downloads_router  # CSV / Parquet / bundle serving

#: Site tree root. ``app/`` and ``static/`` are SIBLINGS (the Dockerfile copies
#: each separately) — treating static/ as a child of app/ is the ERW chrome bug.
SITE_ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = SITE_ROOT / "static"

app = FastAPI(title="Erwin - Defense Economics")

# First-party usage telemetry. Emits one usage_events row per request into a local
# SQLite DB at $CARSON_TELEMETRY_DB. service="erwin" tags real traffic; our own
# probes (the container healthcheck, uptime monitors, scripted smokes) are tagged
# service="erwin-synthetic" so they can never inflate it. No raw IP, user-agent,
# query string or referrer is ever stored. See app/telemetry.py.
TELEMETRY_ON = erwin_telemetry.install(app)

app.include_router(data_router)
app.include_router(downloads_router)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
templates = Jinja2Templates(
    directory=str(SITE_ROOT / "templates"),
    context_processors=[chrome.ark_context],
)


def _ctx(**extra) -> dict:
    """Common template context: the package's own manifest, never typed literals."""
    return {"meta": package.meta(), **extra}


@app.get("/", response_class=HTMLResponse)
async def landing(request: Request):
    return templates.TemplateResponse(request, "landing.html", _ctx())


@app.get("/explore", response_class=HTMLResponse)
async def explore(request: Request):
    # A default series is passed to the template so the chart is ALREADY DRAWN on
    # arrival. /explore used to render an empty 520px void at every width — the
    # worst finding of the 2026-07-29 estate review. An empty plot frame reads as
    # "broken", or worse as "there is no data here".
    return templates.TemplateResponse(
        request, "explore.html", _ctx(default_sid=package.default_series()))


@app.get("/data", response_class=HTMLResponse)
async def data(request: Request):
    return templates.TemplateResponse(request, "data.html", _ctx())


@app.get("/code", response_class=HTMLResponse)
async def code(request: Request):
    return templates.TemplateResponse(request, "code.html", _ctx())


@app.get("/methodology", response_class=HTMLResponse)
async def methodology(request: Request):
    return templates.TemplateResponse(request, "methodology.html", _ctx())


@app.get("/about", response_class=HTMLResponse)
async def about(request: Request):
    return templates.TemplateResponse(request, "about.html", _ctx())


@app.get("/healthz", response_class=PlainTextResponse)
async def healthz():
    """Liveness. Deliberately NOT a data assertion — see /readyz for that."""
    return "ok"


@app.get("/readyz", response_class=PlainTextResponse)
async def readyz():
    """Readiness that asserts COUNTS, not a status code.

    ``carson-deploy``'s rule: a health check that only proves the process answers
    is how Erwin served an empty catalog on HTTP 200 for a week. This one fails if
    the package is not mounted or has no series.
    """
    m = package.meta()
    n = m.get("counts", {}).get("series_published", 0)
    if not m.get("available") or not n:
        return PlainTextResponse("data package not mounted", status_code=503)
    return "ok %d series, %d csv, %d parquet" % (
        n, m["counts"].get("chopped_csv", 0), m["counts"].get("chopped_parquet", 0))


@app.get("/llms.txt", response_class=PlainTextResponse)
async def llms_txt():
    p = package.LLMS_TXT
    return p.read_text(encoding="utf-8") if p.exists() else ""
