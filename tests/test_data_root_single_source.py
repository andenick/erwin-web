"""The data root must be resolved in app/package.py and NOWHERE else.

The original defect: ``main.py`` and ``data_api.py`` each read ``ERWIN_WEB_PKG``
independently, with a comment in each asking the next reader to keep the two lines
identical. A comment is not a mechanism. When they drifted, every page still
returned HTTP 200 while the site served an empty catalogue and 404'd every series.

This test is the mechanism.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parent.parent / "app"
#: Any mention of the data-root variable, whether as a literal or via the constant.
#: Matching only ``os.environ.get("ERWIN_WEB_PKG")`` would miss the indirection that
#: package.py itself uses, and would therefore pass while a second module
#: reintroduced the read under a local alias.
ENV_MENTION = re.compile(r"ERWIN_WEB_PKG")
ENV_READ = re.compile(r"os\.environ(?:\.get)?\s*[\(\[]")


def _modules():
    return sorted(p for p in APP.glob("*.py") if p.name != "__init__.py")


def test_only_package_py_mentions_the_data_root_env_var():
    offenders = [p.name for p in _modules()
                 if p.name != "package.py"
                 and ENV_MENTION.search(p.read_text(encoding="utf-8"))]
    assert offenders == [], (
        "ERWIN_WEB_PKG must be named only in app/package.py; also in: %s" % offenders)


def test_no_other_module_reads_os_environ_for_a_path():
    """Only telemetry.py may read the environment, and only for its own DB paths."""
    allowed = {"package.py", "telemetry.py"}
    offenders = [p.name for p in _modules()
                 if p.name not in allowed and ENV_READ.search(p.read_text(encoding="utf-8"))]
    assert offenders == [], offenders


def test_package_py_reads_the_environment_exactly_once():
    src = (APP / "package.py").read_text(encoding="utf-8")
    assert len(ENV_READ.findall(src)) == 1, "one environment read, no more"
    assert len(ENV_MENTION.findall(src)) == 1, "the variable is named once, in ENV_VAR"


def test_no_workstation_absolute_path_is_shipped():
    """A workspace absolute path in shipped code is a P10/P11 FAIL-severity leak.

    It is also how a wrong default stays invisible: the path does not exist in the
    container, so the site serves nothing on HTTP 200.
    """
    leak = re.compile(r"[A-Z]:[\\/](?:Arcanum|Users)|/mnt/[a-z]/", re.IGNORECASE)
    for p in _modules():
        assert not leak.search(p.read_text(encoding="utf-8")), "leak in %s" % p.name


def test_default_is_the_container_mount_path():
    from app import package
    assert package.DEFAULT.startswith("/data/"), package.DEFAULT


@pytest.mark.parametrize("sid", ["D001", "XS010"])
def test_safe_file_accepts_a_real_id(tmp_path, sid, monkeypatch):
    from app import package
    (tmp_path / f"{sid}.csv").write_text("year,value\n2000,1\n", encoding="utf-8")
    assert package.safe_file(tmp_path, sid, ".csv") is not None


@pytest.mark.parametrize("probe", [
    "../secrets", "..", ".", "", "D001/../D002", "a" * 200, "D001.csv",
    "D001%00", "*", "/etc/passwd", "..\\..\\win.ini", "D-001",
])
def test_safe_file_rejects_everything_that_is_not_an_id(tmp_path, probe):
    from app import package
    (tmp_path / "D001.csv").write_text("year,value\n2000,1\n", encoding="utf-8")
    (tmp_path.parent / "secrets").write_text("nope", encoding="utf-8")
    assert package.safe_file(tmp_path, probe, ".csv") is None
