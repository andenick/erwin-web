"""app/downloads.py — file serving for the Erwin site.

WHY THIS MODULE EXISTS (defect ERW-DATA-1, 2026-07-29 — the worst finding of the
estate review)
-------------------------------------------------------------------------------
Erwin served **no downloadable data at all**. There was not one csv, parquet or
zip link anywhere on the site. ``/data`` *described* ``chopped/`` and
``chopped_parquet/`` in prose and linked nothing; the landing page, ``/data`` and
``llms.txt`` all claimed CSV + Parquet downloads that did not exist; and the only
way any number left the site was the JSON API — the one format
``DOWNLOAD_AND_FORMATS_STANDARD.md`` bans as a download. A research site that
cannot hand over its data is not a research site.

WHAT IS SERVED
    /downloads/series/{sid}.csv        one series, from chopped/
    /downloads/series/{sid}.parquet    one series, from chopped_parquet/
    /downloads/data.zip                the whole package (also /downloads/erwin_data_v1.zip)
    /downloads/BUNDLE_MANIFEST.csv     per-member bytes + sha256, and the TOTAL row
    /downloads/data_dictionary.csv     all 330 published series
    /downloads/CITATION.cff, /downloads/PROVENANCE.csv, /downloads/TERMS.md
    /metadata/series_registry.json     METADATA — the one JSON carve-out

Every file is PRE-GENERATED on the workstation and shipped inside the read-only
mount. Nothing is zipped, converted or derived on the serving box
(RESOURCE_POLICY.md).

**No JSON as a data offering.** ``series_registry.json`` is reachable only under
``/metadata/`` and labelled as metadata, which is the single carve-out the standard
and the D13 no-JSON check both allow.

PATH TRAVERSAL: every per-series path goes through ``package.safe_file`` (id
pattern gate + resolved-parent gate) and a rejection is an ordinary 404 with no
echo of the input, matching the race site's reference behaviour.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app import package

router = APIRouter(tags=["downloads"])

MEDIA = {
    ".csv": "text/csv; charset=utf-8",
    ".parquet": "application/octet-stream",
    ".zip": "application/zip",
    ".md": "text/markdown; charset=utf-8",
    ".cff": "text/plain; charset=utf-8",
    ".json": "application/json",
    ".txt": "text/plain; charset=utf-8",
}


def _send(path: Path | None, filename: str | None = None) -> FileResponse:
    """Stream a file, or 404. A rejected path and a missing file look identical."""
    if path is None or not path.is_file():
        raise HTTPException(404, "not available")
    return FileResponse(
        path,
        media_type=MEDIA.get(path.suffix.lower(), "application/octet-stream"),
        filename=filename or path.name,
    )


# -------------------------------------------------------------- per-series -

@router.get("/downloads/series/{sid}.csv")
def series_csv(sid: str):
    return _send(package.safe_file(package.CHOPPED, sid, ".csv"), f"erwin_{sid}.csv")


@router.get("/downloads/series/{sid}.parquet")
def series_parquet(sid: str):
    return _send(package.safe_file(package.CHOPPED_PARQUET, sid, ".parquet"),
                 f"erwin_{sid}.parquet")


# ------------------------------------------------------------------ bundle -

@router.get("/downloads/data.zip")
def data_bundle():
    """The whole published dataset in one file (decision D-29).

    The on-page size label is rendered from ``BUNDLE_MANIFEST.csv``'s TOTAL row,
    never typed — a typed size label drifts the moment the data moves, which is
    the methodex defect. ``check_cdf.py`` check (e) compares the two.
    """
    return _send(package.DATA_BUNDLE, package.DATA_BUNDLE.name)


@router.get("/downloads/erwin_data_v1.zip")
def data_bundle_named():
    """Named alias, so a saved link says what it is even after it is downloaded."""
    return _send(package.DATA_BUNDLE, package.DATA_BUNDLE.name)


@router.get("/downloads/BUNDLE_MANIFEST.csv")
def bundle_manifest():
    """Per-member bytes + sha256 for the bundle, and its TOTAL row.

    Published so a reader can verify the advertised size against the file rather
    than take it on trust.
    """
    return _send(package.DATA_BUNDLE_MANIFEST, "erwin_BUNDLE_MANIFEST.csv")


# --------------------------------------------------------- flat companions -

@router.get("/downloads/data_dictionary.csv")
def data_dictionary():
    return _send(package.DICTIONARY, "erwin_data_dictionary.csv")


@router.get("/downloads/PROVENANCE.csv")
def provenance():
    return _send(package.PROVENANCE, "erwin_provenance.csv")


@router.get("/downloads/TERMS.md")
def terms():
    return _send(package.TERMS, "erwin_TERMS.md")


@router.get("/downloads/CITATION.cff")
def citation():
    return _send(package.CITATION, "erwin_CITATION.cff")


# ---------------------------------------------------------------- metadata -

@router.get("/metadata/series_registry.json")
def series_registry():
    """METADATA, not a data offering — hence the ``/metadata/`` prefix.

    DOWNLOAD_AND_FORMATS_STANDARD.md bans JSON as a *data* format; the kit's bundle
    rule and the D13 no-JSON check both permit JSON under ``metadata/``.
    """
    return _send(package.REGISTRY, "erwin_series_registry.json")


@router.get("/metadata/WEB_MANIFEST.json")
def web_manifest():
    """METADATA: the package's own counts, so every number on the site is checkable."""
    return _send(package.MANIFEST, "erwin_WEB_MANIFEST.json")
