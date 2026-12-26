#!/usr/bin/env python3
"""L07-compatible 3364OT components from date-pinned public BEA industry archives.

The June 2026 release is the latest before Erwin's July 26 retrieval. The two
later releases extend coverage by one year. Only P02 should publish D300.
"""
from __future__ import annotations

import argparse
import csv
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import tempfile
from urllib.request import urlopen
import zipfile

import openpyxl

BASE = "https://apps.bea.gov/HistData/Files/Releases/Industry/2026/GDP_by_Industry/"
# Published ZIP path, SHA-256 of ValueAdded.xlsx, final year in TVA113-A.
RELEASES = {
    "2026-06-25": ("Q1/Quarterly_June-25-2026/GDPByInd.zip",
                   "87b7484af9f75a06930151004f7f76a84b715e2ccb7ad20162e3c338e39b3e6c", 2024),
    "2026-09-30": ("Q2/Annual_September-30-2026/GdpByInd.zip",
                   "737628be9c44bbb49c2a9ec5c9c7c8d843cf849aa6f0e46024a02f0875818b74", 2025),
    "2026-12-23": ("Q3/Quarterly_December-23-2026/GDPByInd.zip",
                   "8a903547a407fcdf892dac6f5022055d05cb65b7c399649b20fa7959b1fad343", 2025),
}
DEFAULT = Path(__file__).resolve().parents[1] / "data" / "raw" / "bea" / "bea_3364ot_components.csv"
INDUSTRY = "Other transportation equipment"
COMPONENTS = {85: INDUSTRY, 86: "Compensation of employees",
              87: "Taxes on production and imports less subsidies", 88: "Gross operating surplus"}


def workbook_bytes(vintage: str, archive: Path | None = None) -> bytes:
    path, digest, _ = RELEASES[vintage]
    if archive:
        raw = archive.read_bytes()
    else:
        with urlopen(BASE + path, timeout=90) as response:
            raw = response.read(20_000_000)
    with zipfile.ZipFile(BytesIO(raw)) as z:
        if "ValueAdded.xlsx" in z.namelist():
            if z.namelist().count("ValueAdded.xlsx") != 1 or z.getinfo("ValueAdded.xlsx").file_size > 5_000_000:
                raise ValueError("Expected a single BEA ValueAdded.xlsx")
            raw = z.read("ValueAdded.xlsx")
    if sha256(raw).hexdigest() != digest:
        raise ValueError(f"ValueAdded.xlsx does not match the pinned {vintage} release")
    return raw


def sheet(rows, title, unit, vintage, end, labels):
    """Read BEA annual headers, line codes and complete numeric columns."""
    day = date.fromisoformat(vintage)
    month = {6: "June", 9: "September", 12: "December"}[day.month]
    expected = (title, unit, f"Annual data from 1997 to {end}", "Bureau of Economic Analysis",
                f"Data published {month} {day.day}, {day.year}")
    if tuple(r[0] for r in rows[:5]) != expected:
        raise ValueError(f"Unexpected BEA heading, release or unit for {title}")
    years = range(1997, end + 1)
    if rows[7][0] != "Line" or list(rows[7][3:]) != [str(y) for y in years]:
        raise ValueError(f"Invalid annual columns for {title}")
    result = {}
    for line, name in labels.items():
        found = [r for r in rows[8:] if r[0] == str(line)]
        if len(found) != 1 or str(found[0][1]).strip() != name or len(found[0]) != len(rows[7]):
            raise ValueError(f"Missing, duplicate or mislabeled BEA line {line}")
        try:
            values = {y: Decimal(str(v)) for y, v in zip(years, found[0][3:])}
        except InvalidOperation as exc:
            raise ValueError(f"Missing or nonnumeric value on line {line}") from exc
        if not all(v.is_finite() for v in values.values()):
            raise ValueError(f"Non-finite value on line {line}")
        result[line] = values
    return result


def read_tables(raw, vintage):
    end = RELEASES[vintage][2]
    book = openpyxl.load_workbook(BytesIO(raw), read_only=True, data_only=True)
    try:
        title = "Components of Value Added by Industry"
        dollars = "[Millions of dollars]"
        components = sheet(list(book["TVA113-A"].values), title, dollars, vintage, end, COMPONENTS)
        shares = sheet(list(book["TVA112-A"].values), title + " as a Percentage of Value Added",
                       "[Percent]", vintage, end, {85: INDUSTRY, 88: COMPONENTS[88]})
        # TVA105-A already extends to 2025 in June, unlike the pair of annual component series.
        va = sheet(list(book["TVA105-A"].values), "Value Added by Industry",
                   dollars, vintage, 2025, {22: INDUSTRY})
    finally:
        book.close()
    return components, shares, va


def compute(tables, vintage, through=None):
    c, shares, va = tables
    inputs, audit = [], []
    end = RELEASES[vintage][2]
    source = f"BEA GDP by Industry TVA113-A lines 85/88, {vintage}, rounded to 0.1 billion USD"
    with localcontext() as ctx:
        ctx.prec = 40
        for year in range(1997, end + 1):
            g, v = c[88][year], c[85][year]
            residual = v - c[86][year] - c[87][year] - g
            if v <= 0 or abs(residual) > 2 or va[22][year] != v or shares[85][year] != 100:
                raise ValueError(f"Value-added reconciliation failed for {year}")
            native = g / v
            pct = shares[88][year]
            if abs(native * 100 - pct) > Decimal("0.05"):
                raise ValueError(f"Published share does not match components for {year}")
            rounded = {n: (c[n][year] / 1000).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
                       for n in (88, 85)}
            if rounded[85] <= 0:
                raise ValueError(f"Zero rounded denominator for {year}")
            if through is None or year <= through:
                for n in (88, 85):
                    inputs.append(dict(Industry="3364OT", Year=year, Indicator=COMPONENTS[n],
                                       CL_UNIT="USD", UNIT_MULT=9, DataValue=rounded[n], source=source))
            ratio = rounded[88] / rounded[85]
            audit.append(dict(vintage=vintage, year=year, gos_millions=g, va_millions=v,
                              compensation_millions=c[86][year], net_taxes_millions=c[87][year],
                              residual_millions=residual, published_percent=pct, native_ratio=native,
                              gos_bn_1dp=rounded[88], va_bn_1dp=rounded[85],
                              rounded_inputs_ratio=ratio,
                              rounded_minus_native_basis_points=(ratio - native) * 10000))
    anchors = inputs[0]["DataValue"], inputs[1]["DataValue"], audit[0]["rounded_inputs_ratio"]
    if anchors != (Decimal("14.8"), Decimal("62.5"), Decimal("0.2368")):
        raise ValueError("1997 published anchors do not match")
    return inputs, audit


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        staged = Path(folder) / path.name
        with staged.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        staged.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vintage", choices=RELEASES, default="2026-06-25")
    parser.add_argument("--archive", type=Path, help="Matching GDPByInd.zip or ValueAdded.xlsx for offline use.")
    parser.add_argument("--output", type=Path, default=DEFAULT)
    parser.add_argument("--through", type=int, choices=[2024, 2025], help="Limit L07 rows, retain all audit rows.")
    parser.add_argument("--audit", type=Path, help="Optional native observations and rounding comparison.")
    args = parser.parse_args()
    if args.through and args.through > RELEASES[args.vintage][2]:
        parser.error("Requested end year is beyond the paired component coverage.")
    paths = [p.resolve() for p in (args.archive, args.output, args.audit) if p]
    if len(set(paths)) != len(paths):
        parser.error("Input, output and audit paths must differ.")
    tables = read_tables(workbook_bytes(args.vintage, args.archive), args.vintage)
    inputs, audit = compute(tables, args.vintage, args.through)
    if args.audit:
        write_csv(args.audit, audit)
    write_csv(args.output, inputs)
    print(f"L07b: {len(inputs)} components through {inputs[-1]['Year']} from {inputs[0]['source']}")


if __name__ == "__main__":
    main()
