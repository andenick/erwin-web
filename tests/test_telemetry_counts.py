"""Count-asserting verification of the site's usage-telemetry wiring.

Runs OFFLINE — no docker, no network, no fastapi, no pytest. Drives
``app.telemetry.UsageTelemetryMiddleware`` directly with hand-built ASGI scopes,
then asserts EXACT row counts and privacy properties in a throwaway SQLite DB.

    python tests/test_telemetry_counts.py     # from the repo root; exit 0 = PASS

Why counts and not "it returned 200": an earlier revision of this site returned
HTTP 200 on every page while serving an empty catalog. A telemetry check that
only proves the process is up would repeat that mistake — this proves rows land,
with the right service labels, and that no raw IP or user-agent is persisted.

Requires the first-party ``carson-telemetry`` package (see the README); paths are
resolved relative to this file, so no machine-specific path appears here.
"""
from __future__ import annotations

import asyncio
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

ERWIN = Path(__file__).resolve().parent.parent          # repo root
_tmp = Path(tempfile.mkdtemp(prefix="erwin_telemetry_verify_"))
os.environ["CARSON_TELEMETRY_DB"] = str(_tmp / "telemetry.db")
os.environ["CARSON_TELEMETRY_SALT_DIR"] = str(_tmp)

sys.path.insert(0, str(ERWIN))
from app import telemetry as T  # noqa: E402

RAW_IP = "203.0.113.77"                                  # TEST-NET-3, never a real client
BROWSER_UA = b"Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0 Safari/537.36"
BODY = b'{"count": 330}'


async def inner_app(scope, receive, send):
    """Minimal ASGI app standing in for the FastAPI app."""
    if scope.get("type") != "http":
        return
    await send({"type": "http.response.start", "status": 200,
                "headers": [(b"content-type", b"application/json")]})
    await send({"type": "http.response.body", "body": BODY})


mw = T.UsageTelemetryMiddleware(inner_app)


async def hit(path: str, ua: bytes | None, extra: list | None = None) -> None:
    headers = [(b"host", b"erwin.heterodata.org")]
    if ua is not None:
        headers.append((b"user-agent", ua))
    headers.extend(extra or [])
    scope = {"type": "http", "method": "GET", "path": path,
             "headers": headers, "client": (RAW_IP, 51234)}

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        return None

    await mw(scope, receive, send)


async def drive() -> None:
    # 4 REAL requests.
    for p in ("/", "/explore", "/api/series-list"):
        await hit(p, BROWSER_UA)                          # ordinary browser traffic
    # An UNDECLARED curl against the public API is REAL USAGE, not monitoring.
    # `curl/` and `wget/` were removed from the UA markers on purpose: the site
    # ships llms.txt and stable bundle URLs precisely to invite programmatic
    # consumers, and sniffing them as synthetic would erase that audience
    # invisibly. A first-party smoke must DECLARE itself with the header instead
    # (see the last hit below) — declaration beats sniffing because it cannot
    # silently reclassify a stranger's traffic. This case asserts that contract;
    # it previously asserted the opposite and contradicted app/telemetry.py.
    await hit("/api/series-list", b"curl/8.5.0")
    # 4 SYNTHETIC requests, one per classification path.
    await hit("/healthz", b"Python-urllib/3.12")          # compose healthcheck (UA + path)
    await hit("/healthz", BROWSER_UA)                     # probe path beats a browser UA
    await hit("/", b"Uptime-Kuma/1.23.0")                 # uptime monitor
    await hit("/api/series/D300", BROWSER_UA,             # declared by header
              [(b"x-erwin-synthetic", b"1")])

    # A lifespan message must pass through and be recorded NOWHERE.
    async def _recv():
        return {"type": "lifespan.startup"}

    async def _send(m):
        return None

    await mw({"type": "lifespan"}, _recv, _send)


asyncio.run(drive())

db = sqlite3.connect(os.environ["CARSON_TELEMETRY_DB"])
counts = dict(db.execute(
    "SELECT service, COUNT(*) FROM usage_events GROUP BY service").fetchall())
total = db.execute("SELECT COUNT(*) FROM usage_events").fetchone()[0]
cols = [r[1] for r in db.execute("PRAGMA table_info(usage_events)")]
rows = db.execute(
    "SELECT service, surface, endpoint, client_id, status, latency_ms, bytes, meta "
    "FROM usage_events ORDER BY id").fetchall()

failures: list[str] = []


def check(label: str, got, want) -> None:
    ok = got == want
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}: got {got!r}, want {want!r}")
    if not ok:
        failures.append(label)


print(f"per-service counts: {counts}\ntotal rows: {total}\n\nASSERTIONS")
check("service='erwin' (REAL usage) rows", counts.get("erwin"), 4)
check("service='erwin-synthetic' rows", counts.get("erwin-synthetic"), 4)
check("total usage_events rows (lifespan not recorded)", total, 8)
check("exactly two service labels", sorted(counts), ["erwin", "erwin-synthetic"])
check("usage_events schema", cols,
      ["id", "ts", "service", "surface", "endpoint", "client_id",
       "status", "latency_ms", "bytes", "meta"])
check("every row status='200'", sorted({r[4] for r in rows}), ["200"])
check("response bytes recorded", sorted({r[6] for r in rows}), [len(BODY)])
check("surface='rest' (no /api/download route hit)",
      sorted({r[1] for r in rows}), ["rest"])
check("endpoints are route names only",
      sorted({r[2] for r in rows}),
      ["/", "/api/series-list", "/api/series/D300", "/explore", "/healthz"])
check("one client_id for one IP within one UTC day", len({r[3] for r in rows}), 1)
check("client_id is a 16-char truncated hash", len(rows[0][3]), 16)
check("raw IP NEVER stored",
      any(RAW_IP in str(v) for r in rows for v in r), False)
check("user-agent NEVER stored — meta stays NULL",
      sorted({r[7] for r in rows}), [None])

print("\nRESULT:", "ALL PASS" if not failures else f"{len(failures)} FAILED: {failures}")
sys.exit(1 if failures else 0)
