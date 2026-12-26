"""Checks for scale and release mismatches when computing the BEA share."""
import csv
import pytest
from anu.scripts import P02_compute_profit_rates as compute


def pair(folder, **changes):
    a = dict(year=1997, value=14.8, unit="billions_usd", source="release A", variable="gross_operating_surplus")
    b = dict(a, value=62.5, variable="value_added")
    b.update(changes)
    for sid, row in [("D298", a), ("D299", b)]:
        with (folder / (sid+".csv")).open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(a))
            writer.writeheader()
            writer.writerow(row)


def test_share(tmp_path, monkeypatch):
    monkeypatch.setattr(compute, "FINAL", tmp_path)
    pair(tmp_path)
    assert compute.main() == 0
    with (tmp_path / "D300.csv").open(encoding="utf-8") as f:
        row, = csv.DictReader(f)
        assert row["value"] == "0.2368" and "release A" in row["source"]


@pytest.mark.parametrize("change", [{"unit": "millions_usd"}, {"value": "NaN"}, {"value": "inf"},
    {"value": 0}, {"value": -1}, {"source": ""}, {"source": "release B"}, {"year": 1998}])
def test_invalid_pair(tmp_path, monkeypatch, change):
    monkeypatch.setattr(compute, "FINAL", tmp_path)
    pair(tmp_path, **change)
    with pytest.raises(ValueError):
        compute.main()
    assert not (tmp_path / "D300.csv").exists()


def test_duplicate_period(tmp_path, monkeypatch):
    monkeypatch.setattr(compute, "FINAL", tmp_path)
    pair(tmp_path)
    table = tmp_path / "D298.csv"
    data = table.read_text(encoding="utf-8")
    table.write_text(data + data.splitlines()[1] + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate year"):
        compute.main()
