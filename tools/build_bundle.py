#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_bundle.py — build Erwin's bulk data bundle (decision D-29).

WHY
---
``/data`` advertised a ``/downloads/data.zip`` bulk bundle as "pending deploy"; the
route did not exist and neither did the zip, so the promise was simply untrue. This
tool produces the real artifact, plus the ``BUNDLE_MANIFEST.csv`` whose ``TOTAL``
row is the ONLY permitted source of the on-page size label (kit ``check_cdf.py``
check (e) compares them; the FN-3 lesson is that a typed size label drifts, and a
drifted size label is the methodex defect).

The zipping is delegated to the kit's own ``tools/make_bundles.py`` so Erwin's
bundle is byte-reproducible in exactly the same way as every sibling site's. That
tool's path is a REQUIRED argument: no absolute workspace path is written into this
file (P10/P11 FAIL-severity).

WHAT LANDS WHERE
    <pkg>/bundles/data/erwin_data_v1.zip     + BUNDLE_MANIFEST.csv

Inside the pkg, because that package is the single read-only volume the container
mounts — the serving box never builds anything (RESOURCE_POLICY.md).

ZIP LAYOUT
    erwin-defense-economics-data-<YYYY-MM-DD>/csv/<sid>.csv          (329)
    erwin-defense-economics-data-<YYYY-MM-DD>/parquet/<sid>.parquet  (329)
    data_dictionary.csv, PROVENANCE.csv, TERMS.md   (bundle-root, kit convention)
    erwin-defense-economics-data-<...>/CITATION.cff, llms.txt
    metadata/series_registry.json                   (the one JSON carve-out)

WEB_MANIFEST.json is deliberately NOT a member: it records this bundle's own byte
size and is rewritten AFTER the zip is built, so shipping it inside would guarantee
a copy one generation stale. It is served separately at /metadata/WEB_MANIFEST.json.

ORDER OF OPERATIONS
    1. python tools/build_web_manifest.py --pkg <pkg>              (writes TERMS/PROVENANCE)
    2. python tools/build_bundle.py --pkg <pkg> --make-bundles <kit>/tools/make_bundles.py
    3. python tools/build_web_manifest.py --pkg <pkg> --with-bundle   (records exact bytes)

EXIT CODES
    0 bundle written    2 usage / refused
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

ZIP_NAME = "erwin_data_v1.zip"


def build_manifest(pkg: Path, stamp: str) -> Path:
    top = f"erwin-defense-economics-data-{stamp}"
    man = json.loads((pkg / "WEB_MANIFEST.json").read_text(encoding="utf-8"))
    if not man.get("series"):
        print("ERROR: WEB_MANIFEST.json has no per-series list. Run "
              "tools/build_web_manifest.py first.", file=sys.stderr)
        raise SystemExit(2)

    def _abs(rel: str) -> str:
        # make_bundles resolves a RELATIVE src against the MANIFEST's own directory
        # (bundles/data/), not the package root. Absolute is the only unambiguous form.
        return str((pkg / rel).resolve())

    files = []
    for s in man["series"]:
        if s.get("csv_relpath"):
            files.append({"src": _abs(s["csv_relpath"]),
                          "arcname": f"{top}/csv/{s['sid']}.csv"})
        if s.get("parquet_relpath"):
            files.append({"src": _abs(s["parquet_relpath"]),
                          "arcname": f"{top}/parquet/{s['sid']}.parquet"})
    files.append({"src": _abs("CITATION.cff"), "arcname": f"{top}/CITATION.cff"})
    files.append({"src": _abs("llms.txt"), "arcname": f"{top}/llms.txt"})
    # JSON only under a top-level metadata/ prefix — the kit's bundle rule matches
    # the prefix at the START of the arcname, so it cannot be nested in the dated
    # folder. That is also the honest place for it: it describes the whole bundle.
    files.append({"src": _abs("series_registry.json"),
                  "arcname": "metadata/series_registry.json"})

    missing = [f["src"] for f in files if not Path(f["src"]).is_file()]
    if missing:
        print("ERROR: %d bundle member(s) missing, first: %s"
              % (len(missing), missing[0]), file=sys.stderr)
        raise SystemExit(2)

    bm = {
        "name": "erwin-defense-economics-data",
        "license": _abs("TERMS.md"),
        "dictionary": _abs("data_dictionary.csv"),
        "provenance": _abs("PROVENANCE.csv"),
        "files": files,
    }
    out = pkg / "bundles" / "data" / "bundle_manifest.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(bm, indent=2) + "\n", encoding="utf-8")
    print("bundle manifest: %d payload members + license/dictionary/provenance"
          % len(files))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pkg", required=True, help="path to Erwin_Web_v1.0.0")
    ap.add_argument("--make-bundles", required=True,
                    help="path to the kit's tools/make_bundles.py")
    args = ap.parse_args(argv)

    pkg, mb = Path(args.pkg), Path(args.make_bundles)
    if not pkg.is_dir():
        print("ERROR: --pkg %s is not a directory" % pkg, file=sys.stderr)
        return 2
    if not mb.is_file():
        print("ERROR: --make-bundles %s not found" % mb, file=sys.stderr)
        return 2

    stamp = f"{date.today():%Y-%m-%d}"
    manifest = build_manifest(pkg, stamp)
    out = pkg / "bundles" / "data" / ZIP_NAME
    cmd = [sys.executable, str(mb), "--manifest", str(manifest), "--out", str(out)]
    print("$ " + " ".join(cmd))
    rc = subprocess.call(cmd)
    if rc:
        return 2
    # The build INPUT holds absolute workstation paths for every member. The package
    # is shipped to the serving box, so leaving it there would place ~660 workspace
    # paths inside a deployed tree — a P10/P11 FAIL-severity leak even though no
    # route serves it. It is regenerated on every run, so deleting it costs nothing.
    manifest.unlink(missing_ok=True)
    print("bundle: %s  %d bytes" % (out.name, out.stat().st_size))
    print("removed the build input %s (held absolute workstation paths)"
          % manifest.name)
    print("NEXT: python tools/build_web_manifest.py --pkg %s --with-bundle" % pkg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
