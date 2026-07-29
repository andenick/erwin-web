"""Erwin — Defense Economics (erwin.heterodata.org).

FastAPI + Jinja site served by gunicorn in Docker. Reads the published data
package (Erwin_Web_v1.0.0/) for real series metadata; the Explore section is
bounded by REAL data only (no fabrication).
"""
from __future__ import annotations
import json, os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app import chrome  # shared-chrome context processor
from app import telemetry as erwin_telemetry  # first-party usage telemetry
from app.data_api import router as data_router  # real-data /api endpoints

BASE = Path(__file__).resolve().parent          # app/
PROJECT = BASE.parent                            # repo root
STATIC = PROJECT / "static"

# Real data: the published data package (series registry + data dictionary).
# Mount it into the container (docker-compose volume) and set ERWIN_WEB_PKG.
# The default is the CONTAINER mount path, never a developer's local path: a
# machine-specific absolute path here does not exist inside the image, which
# makes every request return an empty catalog on HTTP 200 rather than fail.
# Keep app/main.py and app/data_api.py identical on this line.
PKG = Path(os.environ.get("ERWIN_WEB_PKG", "/data/Erwin_Web_v1.0.0"))
REG = PKG / "series_registry.json" if PKG.exists() else None
WEB_MANIFEST = PKG / "WEB_MANIFEST.json" if PKG.exists() else None


def _meta():
    """Load real publish metadata for templates (counts, categories)."""
    if WEB_MANIFEST and WEB_MANIFEST.exists():
        return json.loads(WEB_MANIFEST.read_text(encoding="utf-8"))
    return {"counts": {"series_published": 0, "by_category": {}}, "files": {}}


app = FastAPI(title="Erwin - Defense Economics")

# First-party usage telemetry. Emits one usage_events row per request into a
# local SQLite DB at $CARSON_TELEMETRY_DB. service="erwin" tags real traffic;
# our own probes (the container healthcheck, uptime monitors, scripted smokes)
# are tagged service="erwin-synthetic" so they can never inflate it. No raw IP,
# user-agent, query string or referrer is ever stored. See app/telemetry.py.
TELEMETRY_ON = erwin_telemetry.install(app)

app.include_router(data_router)
app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")
templates = Jinja2Templates(
    directory=str(PROJECT / "templates"),
    context_processors=[chrome.ark_context],
)


@app.get("/", response_class=HTMLResponse)
async def landing(request: Request):
    return templates.TemplateResponse(request, "landing.html", {"meta": _meta()})


@app.get("/explore", response_class=HTMLResponse)
async def explore(request: Request):
    return templates.TemplateResponse(request, "explore.html", {"meta": _meta()})


@app.get("/data", response_class=HTMLResponse)
async def data(request: Request):
    return templates.TemplateResponse(request, "data.html", {"meta": _meta()})


@app.get("/code", response_class=HTMLResponse)
async def code(request: Request):
    return templates.TemplateResponse(request, "code.html", {"meta": _meta()})


@app.get("/methodology", response_class=HTMLResponse)
async def methodology(request: Request):
    return templates.TemplateResponse(request, "methodology.html", {"meta": _meta()})


@app.get("/about", response_class=HTMLResponse)
async def about(request: Request):
    return templates.TemplateResponse(request, "about.html", {"meta": _meta()})


@app.get("/healthz", response_class=PlainTextResponse)
async def healthz():
    return "ok"


@app.get("/llms.txt", response_class=PlainTextResponse)
async def llms_txt():
    p = PKG / "llms.txt"
    return p.read_text(encoding="utf-8") if p.exists() else ""
