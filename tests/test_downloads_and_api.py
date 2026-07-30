"""Route-level contracts for the fixes of 2026-07-29.

These need the data package mounted (``ERWIN_WEB_PKG``); they skip cleanly without
it rather than pretending to pass, because a skipped test that reads as a pass is
the same class of defect as an HTTP 200 that serves nothing.
"""
from __future__ import annotations

import csv
import io
import re

import pytest
from fastapi.testclient import TestClient

from app import package
from app.main import app

pytestmark = pytest.mark.skipif(
    not package.DICTIONARY.is_file(),
    reason="data package not mounted at ERWIN_WEB_PKG")

SYN = {"x-erwin-synthetic": "1"}


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


@pytest.fixture(scope="module")
def sids(client):
    j = client.get("/api/series-list", headers=SYN).json()
    return [s["sid"] for c in j["by_category"].values() for s in c]


# ------------------------------------------------- the site must serve DATA -

def test_data_page_links_a_download_for_every_series_that_has_one(client):
    """The site used to serve ZERO csv/xlsx/parquet/zip links anywhere."""
    html = client.get("/data", headers=SYN).text
    n_csv = len(set(re.findall(r'href="(/downloads/series/[A-Za-z0-9]+\.csv)"', html)))
    expected = package.meta()["counts"]["chopped_csv"]
    assert n_csv == expected, "%d links for %d files" % (n_csv, expected)
    assert '/downloads/data.zip' in html
    assert '/downloads/data_dictionary.csv' in html


@pytest.mark.parametrize("sid", ["D001", "D028", "D276"])
def test_per_series_downloads_stream_real_bytes(client, sid):
    for ext, floor in ((".csv", 100), (".parquet", 500)):
        r = client.get("/downloads/series/%s%s" % (sid, ext), headers=SYN)
        assert r.status_code == 200
        assert len(r.content) > floor, "%s%s only %d bytes" % (sid, ext, len(r.content))
        assert "attachment" in r.headers.get("content-disposition", "")


def test_bundle_byte_count_equals_manifest_total_and_page_label(client):
    """A size label that drifts is the methodex defect. Three sources, one number."""
    z = client.get("/downloads/data.zip", headers=SYN)
    assert z.status_code == 200 and z.content[:2] == b"PK"
    m = client.get("/downloads/BUNDLE_MANIFEST.csv", headers=SYN)
    total = next(int(row["bytes"]) for row in csv.DictReader(io.StringIO(m.text))
                 if row["arcname"].strip().upper() == "TOTAL")
    labels = set(re.findall(r'data-cdf-size="([^"]+)"',
                            client.get("/data", headers=SYN).text))
    assert len(z.content) == total, "served %d, manifest %d" % (len(z.content), total)
    assert labels == {str(total)}, labels


def test_no_json_is_offered_as_a_data_download(client):
    assert client.get("/downloads/series_registry.json", headers=SYN).status_code == 404
    assert client.get("/metadata/series_registry.json", headers=SYN).status_code == 200
    html = client.get("/data", headers=SYN).text
    assert not re.findall(r'href="/downloads/[^"]*\.json"', html)


# ------------------------------------------------------------- traversal -

@pytest.mark.parametrize("probe", [
    "../../etc/passwd", "..%2f..%2fetc%2fpasswd", "....//D001", "D001%00", "*",
    "D001/../../llms",
])
def test_traversal_is_a_plain_404_with_no_echo(client, probe):
    r = client.get("/downloads/series/%s.csv" % probe, headers=SYN)
    assert r.status_code == 404, "%s -> %d" % (probe, r.status_code)
    assert probe.split("/")[-1] not in r.text
    assert "Arcanum" not in r.text and "passwd" not in r.text


# ------------------------------------------- no 5xx for a data-shape reason -

def test_no_series_endpoint_returns_5xx(client, sids):
    """20 of 330 returned ``500 {"detail":"no x column in D276"}`` forever."""
    bad = []
    for sid in sids:
        r = client.get("/api/series/%s" % sid, headers=SYN)
        if r.status_code != 200:
            bad.append("%s->%d" % (sid, r.status_code))
    assert bad == [], "non-200 series endpoints: %s" % bad


def test_every_not_chartable_answer_states_a_reason(client, sids):
    for sid in sids:
        d = client.get("/api/series/%s" % sid, headers=SYN).json()
        if not d["chartable"]:
            assert d.get("reason"), "%s is not chartable and gives no reason" % sid
            assert d["traces"] == []


def test_the_series_with_no_file_answers_200_not_404(client):
    """XS035 is a published series with no chopped CSV. A 404 read as a broken catalog."""
    no_file = [s["sid"] for s in package.meta()["series"] if s["kind"] == "no_file"]
    for sid in no_file:
        r = client.get("/api/series/%s" % sid, headers=SYN)
        assert r.status_code == 200
        d = r.json()
        assert d["chartable"] is False and "cross-sectional" in d["reason"].lower()


def test_an_unknown_sid_is_the_only_404(client):
    assert client.get("/api/series/D99999", headers=SYN).status_code == 404
    assert client.get("/api/series/nonsense", headers=SYN).status_code == 404


def test_previously_failing_series_now_chart(client):
    """The 20 that returned 500: D276-D280, D288-D296, XS010-XS015."""
    failing = (["D%d" % n for n in range(276, 281)]
               + ["D%d" % n for n in range(288, 297)]
               + ["XS0%d" % n for n in range(10, 16)])
    for sid in failing:
        d = client.get("/api/series/%s" % sid, headers=SYN).json()
        assert d["chartable"], "%s still not chartable: %s" % (sid, d.get("reason"))
        assert d["traces"], sid
        assert any(v is not None for t in d["traces"] for v in t["y"]), sid


# ---------------------------------------------------------------- /explore -

def test_explore_has_a_default_series_that_really_draws(client):
    """/explore rendered a blank 520px void at every width, plots=0."""
    sid = package.default_series()
    assert sid, "no chartable default series"
    assert ('"%s"' % sid) in client.get("/explore", headers=SYN).text
    d = client.get("/api/series/%s" % sid, headers=SYN).json()
    assert d["chartable"] and d["traces"]
    assert sum(1 for t in d["traces"] for v in t["y"] if v is not None) >= 10


# -------------------------------------------------------------- readiness -

def test_readyz_asserts_counts_not_just_a_status_code(client):
    r = client.get("/readyz", headers=SYN)
    assert r.status_code == 200
    n = package.meta()["counts"]["series_published"]
    assert str(n) in r.text


def test_llms_txt_urls_all_resolve(client):
    txt = client.get("/llms.txt", headers=SYN).text
    urls = dict.fromkeys(re.findall(r"https://erwin\.heterodata\.org(/[^)\s]*)", txt))
    assert len(urls) >= 10, "llms.txt should point at the real artifacts"
    broken = [u for u in urls if client.get(u, headers=SYN).status_code != 200]
    assert broken == [], broken
