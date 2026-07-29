# Erwin — Defense Economics

The website source for **Erwin**, a research site on the economics of military
spending: US federal defense spending and its composition, cross-country military
expenditure, NATO burden-sharing, the arms industry, defense employment, and
defense-adjacent manufacturing profit rates.

The site treats military spending not as an exogenous policy variable but as an
endogenous feature of the economy — the military-Keynesianism and permanent-arms-economy
literature. It publishes 330 data series in 17 categories, every one of which traces
to a named published source. Nothing on the site is synthetic, estimated or interpolated
by the project.

This repository is **the website**: a FastAPI application, its Jinja2 templates, its
static assets and its container definition. It is not the data-construction pipeline.

---

## Where the data comes from

The site does not embed its data. At runtime it reads a **published data package**
(`Erwin_Web_v1.0.0/`) that is mounted read-only into the container at
`/data/Erwin_Web_v1.0.0`. The package contains:

| File | What it is |
|---|---|
| `series_registry.json` | the published series registry — provenance and construction per series |
| `data_dictionary.csv` | every series: name, units, frequency, coverage, source |
| `chopped/` | one CSV per time series (329 files) |
| `chopped_parquet/` | the same data as Parquet (329 files) |
| `WEB_MANIFEST.json` | counts and category breakdown, read by the templates |
| `CITATION.cff`, `llms.txt` | citation record and agent-readable site map |

The underlying sources are all public and are named on the site's `/methodology`
page: SIPRI (military expenditure, arms industry, arms transfers), NATO defence
expenditure tables, BEA NIPA and GDP-by-Industry, BLS defense employment, FRED,
USAspending, US Department of Defense budget documents, the World Bank WDI, and
Historical Statistics of the United States.

**Two honest caveats about downloads:**

1. The data package is **not distributed in this repository** (66 MB, 663 files).
   It is published separately as a downloadable bundle.
2. The site's bulk-download endpoint (`/downloads/data.zip`) is **not yet wired** —
   there is no such route in `app/main.py` today, and the `/data` page says so.
   Per-series data is reachable through the JSON API below once the package is
   mounted. If you want the package and cannot find it published, open an issue.

---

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
- `tests/test_telemetry_counts.py` cannot run.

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
| `/healthz` | Liveness probe |
| `/llms.txt` | Agent-readable site map |
| `/api/series-list` | JSON catalogue, grouped by category |
| `/api/series/{sid}` | Chart-ready traces for one series |

Large country panels are capped to the top contributors by mean absolute value and
labelled as capped — the API never silently truncates.

---

## Layout

```
app/
  main.py           FastAPI app, page routes
  data_api.py       /api/series-list and /api/series/{sid}
  chrome.py         shared header/footer context processor
  telemetry.py      usage counting (see the dependency note above)
  requirements.txt
templates/          one Jinja2 template per page + shared header/footer partials
static/_shared/     vendored design system: CSS, chrome JS, Plotly, favicon
tests/              offline count-asserting telemetry check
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
