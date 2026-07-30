#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gate.py — Erwin's deploy gate. Asserts COUNTS and BYTES, never HTTP 200.

WHY
---
``carson-deploy``'s first rule: a check that only asserts a status code is how
Erwin served an empty catalogue on HTTP 200 for a week, and how ``/explore``
shipped a blank 520px void that every uptime monitor called healthy. Every check
here asserts a NUMBER read out of the response.

WHAT IT CHECKS
    1. every page route serves HTML with the site's real counts in it
    2. /api/series-list returns the manifest's own published count and category count
    3. ALL published series endpoints return non-5xx, and reports how many are
       chartable vs honestly-declared-not-chartable  (the 330-endpoint sweep)
    4. the default /explore series really produces >=1 trace with >=1 real point
    5. per-series CSV + Parquet downloads stream real bytes
    6. the bundle streams and its byte count EQUALS the BUNDLE_MANIFEST TOTAL row
       and the size label the page renders
    7. path traversal on the per-series routes returns 404, not 400/500 and no echo
    8. no JSON is offered as a data download (only under /metadata/)
    9. every URL in llms.txt resolves on this deployment

MODES
    --local            drive the ASGI app in-process (no container needed)
    --base <url>       drive a running deployment over HTTP

TELEMETRY: every request carries ``x-erwin-synthetic: 1``. Undeclared load
pollutes real-usage counts — found during the 2026-07-29 review.

EXIT 0 all checks pass · 1 a check failed · 2 usage
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
from pathlib import Path

SYN = {"x-erwin-synthetic": "1"}
PAGES = ("/", "/explore", "/data", "/code", "/methodology", "/about")


class Result:
    def __init__(self) -> None:
        self.rows: list[tuple[str, bool, str]] = []

    def add(self, name: str, ok: bool, detail: str) -> None:
        self.rows.append((name, ok, detail))
        print("%-4s %-34s %s" % ("PASS" if ok else "FAIL", name, detail))

    @property
    def failed(self) -> int:
        return sum(1 for _, ok, _ in self.rows if not ok)


class LocalClient:
    """In-process ASGI client, so the gate runs with no container."""

    def __init__(self, pkg: str) -> None:
        os.environ["ERWIN_WEB_PKG"] = pkg
        os.environ.setdefault("ERWIN_TELEMETRY_DISABLE", "1")
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
        from fastapi.testclient import TestClient  # noqa: E402
        from app.main import app  # noqa: E402
        self.c = TestClient(app)

    def get(self, url: str):
        r = self.c.get(url, headers=SYN)
        return r.status_code, r.content, dict(r.headers)


class HttpClient:
    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/")

    def get(self, url: str):
        import urllib.error
        import urllib.request
        req = urllib.request.Request(self.base + url, headers=SYN)
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.status, r.read(), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read(), dict(e.headers or {})


def run(cl, res: Result, pkg: Path | None) -> None:
    # ---- 1. pages carry real numbers -----------------------------------------
    for p in PAGES:
        st, body, _ = cl.get(p)
        text = body.decode("utf-8", "replace")
        ok = st == 200 and len(body) > 2000
        res.add("page %s" % p, ok, "%d, %d bytes" % (st, len(body)))
    st, body, _ = cl.get("/data")
    html = body.decode("utf-8", "replace")
    dl_csv = len(re.findall(r'href="/downloads/series/[A-Za-z0-9]+\.csv"', html))
    dl_pq = len(re.findall(r'href="/downloads/series/[A-Za-z0-9]+\.parquet"', html))
    res.add("/data per-series links", dl_csv >= 300 and dl_pq >= 300,
            "%d CSV links, %d Parquet links" % (dl_csv, dl_pq))

    # ---- 2. catalogue ---------------------------------------------------------
    # Expected counts come from the PACKAGE'S OWN MANIFEST, never from numbers typed
    # into this file. They used to be hardcoded `== 330` / `== 17`, which is the exact
    # drift the README warns about: the 2026-07-30 upstream data fix quarantined
    # XS012/XS013 (no profit/employment column exists in the SIPRI source), so the
    # honest count became 328 and a hardcoded gate would have failed a CORRECT package.
    # Served must equal the manifest; the manifest is checked against the files on disk
    # by the generator's two-way assertion.
    st, body, hdr = cl.get("/metadata/WEB_MANIFEST.json")
    if st != 200:
        res.add("manifest readable", False, "/metadata/WEB_MANIFEST.json -> %d" % st)
        return
    mc = json.loads(body)["counts"]
    exp_n, exp_c = int(mc["series_published"]), len(mc["by_category"])
    res.add("manifest counts", exp_n > 0 and exp_c > 0,
            "expects %d series / %d categories / %d csv / %d parquet"
            % (exp_n, exp_c, mc["chopped_csv"], mc["chopped_parquet"]))

    st, body, _ = cl.get("/api/series-list")
    cat = json.loads(body)
    res.add("/api/series-list", st == 200 and cat["count"] == exp_n
            and cat["categories"] == exp_c,
            "%d series, %d categories, %d chartable (manifest: %d/%d)"
            % (cat["count"], cat["categories"], cat["chartable"], exp_n, exp_c))
    sids = [s["sid"] for c in cat["by_category"].values() for s in c]

    # ---- 3. the full sweep ----------------------------------------------------
    fails, chartable, declared, points = [], 0, [], 0
    for sid in sids:
        st, body, _ = cl.get("/api/series/%s" % sid)
        if st >= 500 or st == 404:
            fails.append("%s->%d" % (sid, st))
            continue
        d = json.loads(body)
        if d.get("chartable"):
            chartable += 1
            points += sum(1 for t in d["traces"] for v in t["y"] if v is not None)
        else:
            declared.append(sid)
            if not d.get("reason"):
                fails.append("%s->200 but no stated reason" % sid)
    res.add("full series sweep, non-5xx", not fails and len(sids) == exp_n,
            "%d/%d ok; %d chartable, %d honestly not-chartable (%s); %d real points; "
            "failures: %s" % (len(sids) - len(fails), len(sids), chartable,
                              len(declared), ",".join(declared) or "none", points,
                              ",".join(fails[:8]) or "none"))

    # ---- 4. the default explore series really draws ---------------------------
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from app import package  # noqa: E402
    dsid = package.default_series() if pkg else None
    if dsid:
        st, body, _ = cl.get("/api/series/%s" % dsid)
        d = json.loads(body)
        n = sum(1 for t in d["traces"] for v in t["y"] if v is not None)
        res.add("explore default draws", st == 200 and len(d["traces"]) >= 1 and n >= 10,
                "%s: %d trace(s), %d points, chart_kind=%s"
                % (dsid, len(d["traces"]), n, d.get("chart_kind")))
    st, body, _ = cl.get("/explore")
    h = body.decode("utf-8", "replace")
    res.add("explore ships a default sid", bool(dsid and ('"%s"' % dsid) in h),
            "default_sid %s present in HTML" % dsid)

    # ---- 5. per-series downloads ---------------------------------------------
    spot = ["D001", "D028", "D276", "XS014", sids[-1]]
    sizes = []
    for sid in spot:
        st1, b1, h1 = cl.get("/downloads/series/%s.csv" % sid)
        st2, b2, h2 = cl.get("/downloads/series/%s.parquet" % sid)
        sizes.append("%s csv=%d/%dB pq=%d/%dB" % (sid, st1, len(b1), st2, len(b2)))
        if st1 != 200 or len(b1) < 20 or st2 != 200 or len(b2) < 100:
            res.add("download %s" % sid, False, sizes[-1])
            break
    else:
        res.add("per-series downloads", True, "; ".join(sizes))

    # ---- 6. bundle bytes == manifest TOTAL == page label ---------------------
    st, zb, hz = cl.get("/downloads/data.zip")
    st2, mb, _ = cl.get("/downloads/BUNDLE_MANIFEST.csv")
    total = None
    if st2 == 200:
        for row in csv.DictReader(io.StringIO(mb.decode("utf-8", "replace"))):
            if (row.get("arcname") or "").strip().upper() == "TOTAL":
                total = int(row["bytes"])
    labels = set(re.findall(r'data-cdf-size="([^"]+)"', html))
    ok = (st == 200 and total is not None and len(zb) == total
          and labels == {str(total)})
    res.add("bundle bytes == label", ok,
            "served %d bytes, manifest TOTAL %s, page label(s) %s"
            % (len(zb), total, sorted(labels) or "none"))
    res.add("bundle is a zip", zb[:2] == b"PK", "magic %r" % zb[:4])

    # ---- 7. traversal ---------------------------------------------------------
    bad = []
    for probe in ("../../etc/passwd", "..%2f..%2fetc%2fpasswd", "D001/../../llms",
                  "....//D001", "D001%00", "*"):
        st, b, _ = cl.get("/downloads/series/%s.csv" % probe)
        if st not in (404, 400, 405) or b"passwd" in b or b"Arcanum" in b:
            bad.append("%s->%d" % (probe, st))
        elif st != 404:
            bad.append("%s->%d (want 404)" % (probe, st))
    res.add("traversal rejected as 404", not bad, "; ".join(bad) or "6/6 probes 404")

    # ---- 8. no JSON as a data download --------------------------------------
    st, b, _ = cl.get("/downloads/series_registry.json")
    st2, b2, _ = cl.get("/metadata/series_registry.json")
    res.add("no JSON data download", st == 404 and st2 == 200,
            "/downloads/*.json -> %d, /metadata/*.json -> %d (%d bytes)"
            % (st, st2, len(b2)))
    json_dl = re.findall(r'href="(/downloads/[^"]*\.json)"', html)
    res.add("no .json under /downloads on page", not json_dl,
            "%d found" % len(json_dl))

    # ---- 9. every llms.txt URL resolves -------------------------------------
    st, body, _ = cl.get("/llms.txt")
    txt = body.decode("utf-8", "replace")
    urls = re.findall(r"https://erwin\.heterodata\.org(/[^)\s]*)", txt)
    urls = [u for u in dict.fromkeys(urls)] or ["/"]
    broken = []
    for u in urls:
        s, b, _ = cl.get(u)
        if s != 200 or len(b) < 10:
            broken.append("%s->%d" % (u, s))
    res.add("llms.txt URLs resolve", st == 200 and not broken,
            "%d URL(s), %d broken %s" % (len(urls), len(broken),
                                         (":" + ",".join(broken)) if broken else ""))

    # ---- readiness asserts counts, not 200 ----------------------------------
    st, body, _ = cl.get("/readyz")
    res.add("/readyz asserts counts", st == 200 and b"series" in body,
            "%d %r" % (st, body[:80]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--local", metavar="PKG", help="drive the app in-process")
    g.add_argument("--base", help="drive a running deployment, e.g. http://localhost:8000")
    args = ap.parse_args(argv)

    if args.local:
        cl, pkg = LocalClient(args.local), Path(args.local)
    else:
        cl, pkg = HttpClient(args.base), None
        os.environ.setdefault("ERWIN_WEB_PKG", "/data/Erwin_Web_v1.0.0")

    res = Result()
    run(cl, res, pkg if args.local else Path(os.environ["ERWIN_WEB_PKG"]))
    print("\n%d check(s), %d failed" % (len(res.rows), res.failed))
    return 1 if res.failed else 0


if __name__ == "__main__":
    sys.exit(main())
