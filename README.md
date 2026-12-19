# Erwin — Defense Economics

The website source for **Erwin**, a research site on the economics of military
spending: US federal defense spending and its composition, cross-country military
expenditure, NATO burden-sharing, the arms industry, defense employment, and
defense-adjacent manufacturing profit rates.

The site treats military spending not as an exogenous policy variable but as an
endogenous feature of the economy — the military-Keynesianism and permanent-arms-economy
literature. It publishes 328 data series in 17 categories, every one of which traces
to a named published source. Nothing on the site is synthetic, estimated or interpolated
by the project.

This repository is **the website**: a FastAPI application, its Jinja2 templates, its
static assets and its container definition. The data-construction pipeline lives in
the internal Anu Framework workspace, but its public face ships in this repository:
the **[`anu/`](anu/)** replication package (series registry for all 331 series,
per-source fetchers, provenance records, validator) reproduces every published
series from public sources - FRED, SIPRI, NATO, BEA, BLS, WDI, USAspending, DoD
budget exhibits, OMB and Historical Statistics of the United States. See
[`anu/README.md`](anu/README.md).

---

## Where the data comes from

The site does not embed its data. At runtime it reads a **published data package**
(`Erwin_Web_v1.0.0/`) that is mounted read-only into the container at
`/data/Erwin_Web_v1.0.0`. The package contains:

| File | What it is |
|---|---|
| `series_registry.json` | the published series registry — provenance and construction per series |
| `data_dictionary.csv` | every series: name, units, frequency, coverage, source |
| `chopped/` | one CSV per time series (327 files) |
| `chopped_parquet/` | the same data as Parquet (327 files) |
| `WEB_MANIFEST.json` | counts, category breakdown and one record per series (shape, row count, download paths, whether it can be charted) — read by the templates and the API |
| `PROVENANCE.csv` | one row per series: publisher, construction, rows in the file, and what shape it is |
| `TERMS.md` | terms of use; each upstream publisher keeps its own |
| `bundles/data/erwin_data_v1.zip` | the whole dataset in one file, served at `/downloads/data.zip` |
| `bundles/data/BUNDLE_MANIFEST.csv` | every bundle member's bytes + SHA-256, and the bundle's own `TOTAL` — the only source of the on-page size label |
| `CITATION.cff`, `llms.txt` | citation record and agent-readable site map |

The underlying sources are all public and are named on the site's `/methodology`
page: SIPRI (military expenditure, arms industry, arms transfers), NATO defence
expenditure tables, BEA NIPA and GDP-by-Industry, BLS defense employment, FRED,
USAspending, US Department of Defense budget documents, the World Bank WDI, and
Historical Statistics of the United States.

**One honest caveat about downloads:** the data package is **not distributed in
this repository** (82.9 MB, 663 files, including the 15.5 MB bulk zip). It is built by
the Anu Framework publish step and shipped alongside the container. If you want it and
cannot find it published, open an issue. **You can also rebuild it yourself**
from public sources via the [`anu/`](anu/) replication package.

Downloads themselves are wired and served by `app/downloads.py`: every series as
CSV and Parquet at `/downloads/series/<id>.csv|.parquet`, the whole dataset as one
15,537,057-byte zip at `/downloads/data.zip`, and the dictionary, provenance record,
terms and citation file beside them. The `/data` page lists all 327 per-series links
without needing JavaScript. **JSON is not offered as a data format** — the series
registry is reachable as *metadata* under `/metadata/`, which is a description of
the data, not the data.

> Until 2026-07-29 none of that existed: the site served no downloadable file of any
> kind, the `/data` page described the package in prose and linked nothing, and
> `/downloads/data.zip` was advertised while having no route. The JSON API was the
> only way any number left the site.

---

## Setup

Run everything from the folder you cloned.

1. Install the dependencies: `pip install -r app/requirements.txt`
2. Copy `.env.example` to `.env` and set `ERWIN_DATA_DIR` to the folder holding the unpacked data package
   (`ERWIN_WEB_PKG` is the same location when running the app without Docker).
3. Check the setup: `python scripts/check_setup.py` prints `OK` or `MISSING <name>: <how to fix>` for each
   variable and exits 1 if a required one is missing.
4. Start the app (see "Running it" below).

Host-side paths are resolved in one module, `paths.py` (command line, environment variable, `.env`,
`portable_paths.toml`, then a default inside the repository); the app resolves its data root once, in
`app/package.py`.

## Running it

The application needs two things: Python dependencies, and a data package to point at.

```bash
pip install -r app/requirements.txt
ERWIN_WEB_PKG=/path/to/Erwin_Web_v1.0.0 \
  python -m uvicorn app.main:app --port 8000
# → http://localhost:8000
```

Or with Docker Compose — copy `.env.example` to `.env`, set `ERWIN_DATA_DIR` to the
directory holding your unpacked data package, then:

```bash
docker compose up --build
```

`ERWIN_DATA_DIR` has deliberately **no default**: an unset value fails the `up`
loudly rather than quietly mounting nothing, which would leave the site returning
HTTP 200 with an empty catalogue.

Python 3.12 is what the image pins and what the app is tested against.

### One dependency is missing, on purpose

`app/telemetry.py` imports **`carson-telemetry`**, a small first-party
usage-counting package that is not published to PyPI and is **not included in this
repository**. Consequently:

- `docker build` stops at the `COPY vendor` / `pip install` step;
- `import app.main` raises `ModuleNotFoundError` without it;
- `tests/test_telemetry_counts.py` cannot run (the rest of `pytest tests`
  still does — `tests/conftest.py` excludes that one file from collection).

Everything else — routes, templates, styling, the data API, the container
definition — is complete and readable here. If you want to run the site, the
smallest change is to remove the `from app import telemetry` import and the
`erwin_telemetry.install(app)` call in `app/main.py`; the site does not otherwise
depend on it.

What that package does, in full: it writes one row per HTTP request to a local
SQLite file recording the route, status, latency, response size and a daily-salted
truncated hash of the client IP. It never stores a raw IP address, user-agent,
query string, referrer or cookie, and it sets no cookies. Requests from the
container's own healthcheck and from uptime monitors are recorded under a separate
service label so they cannot inflate the real usage count.

---

## Routes

| Route | What it serves |
|---|---|
| `/` | Landing page |
| `/explore` | Series explorer, bounded by the real catalogue |
| `/data` | What the data package contains and how it is licensed |
| `/code` | The construction pipeline, described |
| `/methodology` | Sources, construction notes, exclusions |
| `/about` | What the site is and what is out of scope |
| `/healthz` | Liveness probe — status only |
| `/readyz` | Readiness probe that asserts **counts**: it fails if the package is not mounted or holds no series |
| `/llms.txt` | Agent-readable site map |
| `/api/series-list` | JSON catalogue, grouped by category, with each series' chartability |
| `/api/series/{sid}` | Chart-ready traces for one series; `?measure=<column>` picks a column in a wide file |
| `/downloads/series/{sid}.csv` | One series as CSV |
| `/downloads/series/{sid}.parquet` | One series as Parquet |
| `/downloads/data.zip` | The whole dataset, one file |
| `/downloads/BUNDLE_MANIFEST.csv` | Per-member bytes + SHA-256, and the bundle `TOTAL` |
| `/downloads/data_dictionary.csv` | All 328 published series |
| `/downloads/PROVENANCE.csv`, `/downloads/TERMS.md`, `/downloads/CITATION.cff` | Provenance, terms, citation |
| `/metadata/series_registry.json`, `/metadata/WEB_MANIFEST.json` | Metadata, explicitly not a data offering |

Large country panels are capped to the top contributors by mean absolute value and
labelled as capped — the API never silently truncates.

**A series that cannot be charted answers HTTP 200 with a stated reason, never a
5xx.** Erwin's package holds six different column layouts, and an earlier revision
recognised three: the other 20 series returned `500 {"detail":"no x column in
D276"}` deterministically, forever, including the site's largest series. A 500 says
"the server is broken" when the truth was "this file is a single-vintage
cross-section". `app/shapes.py` now classifies each file by reading it — plain time
series, country panel, BEA API wire format, wide, cross-section, or shifted-header —
and cross-sections are drawn as ranked horizontal bar charts with the reason
displayed. Path arguments on the download routes are gated twice (identifier pattern
plus a resolved-parent check) and a rejection is an ordinary 404 that echoes
nothing.

---

## Layout

```
app/
  main.py           FastAPI app, page routes, /healthz + /readyz
  package.py        the ONE place the data root is resolved, plus traversal-safe paths
  shapes.py         reads a series file and says honestly what it is / how to chart it
  data_api.py       /api/series-list and /api/series/{sid}
  downloads.py      CSV / Parquet / bundle / dictionary / metadata serving
  chrome.py         shared header/footer context processor
  telemetry.py      usage counting (see the dependency note above)
  requirements.txt
templates/          one Jinja2 template per page + shared header/footer partials
static/_shared/     vendored design system: CSS, chrome JS, Plotly, favicon
tools/
  build_web_manifest.py  enriches WEB_MANIFEST with per-series facts; writes PROVENANCE/TERMS/llms.txt
  build_bundle.py        builds the bulk zip + BUNDLE_MANIFEST via the shared kit tool
  gate.py                deploy gate: asserts counts and bytes, never a bare HTTP 200
tests/              shape classification, download + API contracts, data-root single
                    source, traversal, and an offline count-asserting telemetry check
Dockerfile          production image (gunicorn + uvicorn workers)
docker-compose.yml  service definition, data mount, telemetry volume
```

There is no CDN dependency — Plotly and every stylesheet are vendored and served
from the application itself.

---

## Licence

- **Code**: MIT — see [LICENSE](LICENSE).
- **Data**: the published data package is for research and educational use; cite it
  per the `CITATION.cff` shipped inside the package. The underlying sources remain
  the property of their originators (SIPRI, NATO, BEA, BLS, the Federal Reserve and
  the US Department of Defense), and their own terms govern their data.

Suggested citation: Anderson, N. (2026). *Erwin — Defense Economics.*
