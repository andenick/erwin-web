"""First-party usage telemetry for the Erwin site.

WHAT THIS DOES
--------------
Wraps the ASGI app in ``carson_telemetry.ASGIMiddleware`` so exactly one
``usage_events`` row is written per HTTP request into a local SQLite database at
``$CARSON_TELEMETRY_DB``. The only question it exists to answer is *is anyone
actually using this site?*

THE CANARY SPLIT
----------------
The container declares a ``/healthz`` healthcheck that runs every 30 s, i.e.
roughly 2,880 self-generated requests per day. Recorded under one service label
those would swamp real traffic by orders of magnitude and make the usage number
meaningless. So requests are classified before they are recorded, and synthetic
traffic is written under a **separate service name** rather than silently
dropped:

* ``service="erwin"``            → real, human/third-party traffic. THIS is the
  number that answers "is anyone using this?".
* ``service="erwin-synthetic"``  → the container healthcheck, uptime monitors,
  scripted smokes, headless-browser audits. Still counted and still visible, but
  it can never inflate the real number.

Tagging rather than dropping keeps the probes' own liveness observable (a
healthcheck that stopped running is itself a signal) while keeping the two
populations un-mixable. Aggregation groups by the ``service`` column, so the two
arrive as two independent rows from one database file.

PRIVACY CONTRACT
----------------
``client_id = sha256(client_ip + daily_salt)[:16]``, salt rotating by UTC day and
persisted under ``$CARSON_TELEMETRY_SALT_DIR`` (shared storage, so every gunicorn
worker agrees within a day). **A raw IP is never stored.** No user-agent, query
string, referrer or cookie is persisted — ``meta`` stays ``None``. The synthetic
classifier reads the user-agent header in memory and throws it away; only the
resulting service label survives.

NOTE ON THE DEPENDENCY
----------------------
``carson-telemetry`` is a first-party package that is not published to PyPI and
is not distributed with this repository. Default startup requires the package.
For a local session, set ERWIN_TELEMETRY_DISABLE=1 before importing the app.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Awaitable, Callable, Optional

# carson-telemetry is NOT on PyPI; it is vendored alongside the app. The
# Dockerfile pip-installs vendor/carson-telemetry[fastapi], so in the image the
# installed copy is used. This sys.path fallback exists ONLY so a developer can
# run the app straight from the tree without a pip install; when the package is
# installed, the installed copy wins (it is already on sys.path).
_VENDOR_SRC = Path(__file__).resolve().parent.parent / "vendor" / "carson-telemetry" / "src"
if _VENDOR_SRC.is_dir() and str(_VENDOR_SRC) not in sys.path:
    sys.path.append(str(_VENDOR_SRC))


def _disabled() -> bool:
    return os.environ.get("ERWIN_TELEMETRY_DISABLE", "").strip().lower() in ("1", "true", "yes")


# Only an explicit opt-out skips the private dependency. Keep the required
# import for normal deployments so missing telemetry still fails at startup.
if _disabled():
    telemetry = None
else:
    from carson_telemetry import telemetry  # noqa: E402

# Service names. Keep BOTH stable: aggregation groups by this column, and
# renaming one orphans its history.
SERVICE_REAL = "erwin"
SERVICE_SYNTHETIC = "erwin-synthetic"

# Explicit opt-in header. Any first-party synthetic client (a smoke script, a
# future load harness) should send `X-Erwin-Synthetic: 1` so it is classified by
# DECLARATION rather than by user-agent guesswork. The UA heuristics below are
# the backstop for clients we do not control (Kuma, netdata, cloudflared).
SYNTHETIC_HEADER = b"x-erwin-synthetic"

# User-agent substrings (lower-cased match) that mark a request as NOT a human
# using the site. Deliberately narrow — a real third-party consumer scripting the
# public /api/series-list is genuine usage and must NOT be filtered out.
# Everything here is either our own monitoring or a headless-browser signature.
_SYNTHETIC_UA_MARKERS = (
    "python-urllib",      # the docker-compose healthcheck (urllib.request.urlopen)
    "docker-healthcheck",
    "uptime-kuma",        # uptime monitor
    "netdata",            # host health agent
    "headlesschrome",     # headless-browser audits
    "playwright",
    "puppeteer",
    "go-http-client",     # reverse-proxy / infrastructure probes
)

# DELIBERATELY NOT MARKERS: "curl/" and "wget/".
#
# They were listed here until a review caught the contradiction: this module's
# own contract (above) says a third-party consumer scripting the public API "is
# genuine usage and must NOT be filtered out" — and curl and wget are the two
# commonest ways anyone does that. The site ships `/llms.txt` and stable bundle
# URLs precisely to invite programmatic consumers; classifying them as synthetic
# would erase the audience those exist to serve, and would do it invisibly.
#
# First-party smokes must therefore DECLARE themselves with the SYNTHETIC_HEADER
# below rather than be inferred from a user-agent. Declaration beats sniffing:
# it cannot silently reclassify a stranger's traffic.

# Paths that are health/liveness probes by construction. A probe hitting /healthz
# is never "someone using the site", regardless of the user-agent it presents.
_PROBE_PATHS = frozenset({
    "/healthz",
    "/readyz",
    "/api/healthz",
})

Scope = dict
Receive = Callable[[], Awaitable[dict]]
Send = Callable[[dict], Awaitable[None]]


def _header(scope: Scope, name: bytes) -> Optional[str]:
    """Fetch one request header (lower-cased name) as text, or None."""
    for key, value in scope.get("headers") or []:
        if key == name:
            try:
                return value.decode("latin-1")
            except Exception:  # noqa: BLE001 — a malformed header is not a crash
                return None
    return None


def is_synthetic(scope: Scope) -> bool:
    """True when this request is our own monitoring rather than real usage.

    Order: declared header > probe path > user-agent signature. The user-agent
    value is examined here and discarded; it is never persisted (privacy
    contract above).
    """
    declared = _header(scope, SYNTHETIC_HEADER)
    if declared and declared.strip().lower() not in ("", "0", "false", "no"):
        return True

    path = (scope.get("path") or "/").rstrip("/") or "/"
    if path in _PROBE_PATHS:
        return True

    ua = (_header(scope, b"user-agent") or "").lower()
    if not ua:
        # A browser always sends a UA; an empty UA on a non-probe path is a
        # script. Count it as synthetic rather than let unattributable traffic
        # inflate usage.
        return True
    return any(marker in ua for marker in _SYNTHETIC_UA_MARKERS)


class UsageTelemetryMiddleware:
    """Routes each request to one of two stock ``ASGIMiddleware`` instances.

    Both instances wrap the SAME inner app and are the shared middleware — this
    class adds the classification and nothing else, so erwin's event rows are
    byte-for-byte contract-identical to every sibling site's.

    Pure ASGI (``__call__(scope, receive, send)``): erwin is FastAPI served by
    gunicorn with ``-k uvicorn.workers.UvicornWorker``. A sync-WSGI-shaped
    middleware here would 500 every route including /healthz.
    """

    def __init__(
        self,
        app: Callable,
        *,
        service: str = SERVICE_REAL,
        synthetic_service: str = SERVICE_SYNTHETIC,
        db_path: Optional[str] = None,
    ) -> None:
        self.app = app
        self.service = service
        self.synthetic_service = synthetic_service
        self._real = telemetry.ASGIMiddleware(app, service=service, db_path=db_path)
        self._synthetic = telemetry.ASGIMiddleware(
            app, service=synthetic_service, db_path=db_path
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope.get("type") != "http":
            # Pass lifespan / websocket through untouched.
            await self.app(scope, receive, send)
            return
        try:
            synthetic = is_synthetic(scope)
        except Exception:  # noqa: BLE001 — classification must never break a request
            synthetic = False
        inner = self._synthetic if synthetic else self._real
        await inner(scope, receive, send)


def install(app) -> bool:
    """Attach the middleware to the FastAPI app. Returns True if attached.

    Never raises: a wiring failure must not take the site down (the shared
    middleware already swallows per-event write errors for the same reason).
    An IMPORT failure, by contrast, is deliberately fatal — see the module
    docstring. Set ``ERWIN_TELEMETRY_DISABLE=1`` to turn Layer-3 recording off
    without a code change.
    """
    if telemetry is None or _disabled():
        return False
    try:
        app.add_middleware(UsageTelemetryMiddleware)
        return True
    except Exception:  # noqa: BLE001
        return False
