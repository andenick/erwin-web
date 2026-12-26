#!/usr/bin/env python3
"""Produce the five L06 NIPA tables from pinned public BEA archive workbooks.

Default vintage is the release preceding Erwin's July 5, 2026 registry.
Use --download once to populate the cache. Replays otherwise run offline.
Run L12 separately for the quarantined historical snapshot. BEA publication
dates vary by table, even within a single vintage. Use --manifest for details.
"""
from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import re
from urllib.request import urlopen

import openpyxl

RAW = Path(__file__).resolve().parents[1] / "data" / "raw" / "bea"
BASE = "https://apps.bea.gov/histdata/files/releases/GDP_and_PI/2026/"
JUNE, DECEMBER = "2026-06-25", "2026-12-23"
BOOKS = {
    JUNE: ("Q1/Third_June-25-2026", {
        1: "ffa9e2fb44cb9d10f332f7ab180efa08115dbcdf50283735b75a10586dcdba51",
        3: "1d1d37b70c258dfc3ae13f1fa7deddf2071fde11bd83cbeb7d8cd2612ec12f22"}),
    DECEMBER: ("Q3/Third_December-23-2026", {
        1: "602da3035b2fd43c5f4ff2e7cdde9cfc698c9e55140d65a08382ea746f29f001",
        3: "f09f5ddd290e67f825d85f90060a25c2f8d97fc2d3aef151279cbeedcf13f312"}),
}
# (Erwin ID, lines, unique labels, start, June end/count, December end/count).
TABLES = {
    "T10505-Q": ("D276", 62, 54, "1947Q1", ("2026Q1", 19030), ("2026Q3", 19154)),
    "T31600-A": ("D277", 114, 43, "1959", ("2024", 7408), ("2025", 7522)),
    "T31700-A": ("D278", 159, 31, "1959", ("2024", 9623), ("2025", 9782)),
    "T31800A-A": ("D279", 51, 40, "1952", ("1967", 816), ("1967", 816)),
    "T31800B-A": ("D280", 54, 41, "1968", ("2024", 3026), ("2025", 3080)),
}
# SHA-256 of sorted line:series-code pairs, one per LF-terminated line.
# Cross-checked against https://apps.bea.gov/national/Release/TXT/SeriesRegister.txt
CODES = {
    "T10505": "d26168e9f6304ffd6b6200cb75e9264ba5e3ec920c61888a4a2c6f6f93404375",
    "T31600": "922bd84decb687618df00ce768e423d33ea8730074b31fc6d7e2b1504a03ef4d",
    "T31700": "fe30319f4a52c48feb26e2cf7546959313eb8000c2f15b753dbfc29db0354584",
    "T31800A": "1997b3a4743de7cc8288b531dfcdf6e7f3a57e9e5c3ef00fb0bc804aa4d9b542",
    "T31800B": "90c8b49fd6bcb01f910b7d110a81706b347ffc00677ac9292015741bcd8d8c2f",
}
FIELDS = ["TableName", "SeriesCode", "LineNumber", "LineDescription", "TimePeriod",
          "METRIC_NAME", "CL_UNIT", "UNIT_MULT", "DataValue", "NoteRef"]
MAX_BYTES = 8_000_000


def require(test, message):
    if not test:
        raise ValueError(message)


def read_book(cache, vintage, section, download):
    folder, hashes = BOOKS[vintage]
    filename = f"Section{section}all_xls.xlsx"
    url = BASE + folder + "/" + filename
    path = cache / f"{vintage}-{filename}"
    local = path.exists()
    if local:
        with path.open("rb") as f:
            body = f.read(MAX_BYTES + 1)
    else:
        if not download:
            raise FileNotFoundError(f"Missing {path.name}. Populate the cache with --download")
        with urlopen(url, timeout=120) as response:
            body = response.read(MAX_BYTES + 1)
    digest = sha256(body).hexdigest()
    require(len(body) <= MAX_BYTES and digest == hashes[section],
            f"{path.name}: unexpected workbook bytes. Check the release and URL")
    if not local:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as fp:
            fp.write(body)
    return body, {"url": url, "sha256": digest, "bytes": len(body), "cache": path.name}


def extract(sheet, vintage):
    name = sheet.title
    table, freq = name.split("-")
    sid, lines, labels, first, june, december = TABLES[name]
    last, count = june if vintage == JUNE else december
    rows = list(sheet.values)
    units = "[Millions of dollars]"
    if freq == "Q":
        units += " Seasonally adjusted at annual rates"
    elif table.startswith("T31800"):
        units = "[Millions of dollars; quarterly totals not seasonally adjusted]"
    require(rows[1][0] == units, f"{name}: unexpected unit or adjustment")
    require(rows[3][0] == "Bureau of Economic Analysis", f"{name}: source")
    years = range(int(first[:4]), int(last[:4]) + 1)
    periods = ([f"{year}Q{q}" for year in years for q in range(1, 5)
                if first <= f"{year}Q{q}" <= last] if freq == "Q" else list(map(str, years)))
    require(rows[7][0] == "Line" and list(rows[7][3:]) == periods, f"{name}: unexpected dates")
    codes, notes, titles = {}, {}, set()
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(FIELDS)
    n = missing = zeros = 0
    for ln, label, code, *values in rows[8:]:
        if code is None:
            require(all(v is None for v in values), f"{name}: uncoded data")
            continue
        line = int(ln)
        require(line not in codes and code and label, f"{name}: duplicate or incomplete line {ln}")
        codes[line] = code
        # The API exposes table-level note references. Preserve the workbook's
        # numbered references separately instead of inferring API-specific IDs.
        tags = re.findall(r"\\(\d+)\\", label)
        if tags:
            notes[line] = tags
        description = re.sub(r"\\\d+\\", "", label).strip()
        require(description and "\\" not in description, f"{name}: unknown annotation")
        titles.add(description)
        for period, value in zip(periods, values, strict=True):
            if value == ".....":
                missing += 1
                continue
            require(type(value) is int, f"{name} line {ln}, {period}: non-integer amount")
            if table == "T10505" and line == 1 and period == "1947Q1":
                require(value == 243164, "1947Q1 GDP scale mismatch")
            zeros += value == 0
            writer.writerow([table, code, line, description, period, "Current Dollars",
                             "Level", 6, f"{value:,}", table])
            n += 1
    pairs = "".join(f"{line}:{code}\n" for line, code in sorted(codes.items()))
    require(sha256(pairs.encode()).hexdigest() == CODES[table], f"{name}: series mapping")
    require((n, len(codes), len(titles)) == (count, lines, labels), f"{name}: coverage")
    payload = stream.getvalue().encode("utf-8")
    summary = dict(sid=sid, sheet=name, title=rows[0][0], units=units, published=rows[4][0],
                   first=first, last=last, rows=n, missing_markers=missing, zeros=zeros,
                   lines=lines, labels=labels, line_notes=notes, csv_sha256=sha256(payload).hexdigest())
    return payload, summary


def build(cache, dest, vintage=JUNE, download=False, manifest=None):
    report = {"vintage": vintage, "books": [], "tables": []}
    targets = {}
    for section in (1, 3):
        raw, source = read_book(cache, vintage, section, download)
        report["books"].append(source)
        book = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        try:
            for name in TABLES:
                if name[1] != str(section):
                    continue
                payload, info = extract(book[name], vintage)
                targets[dest / (name.replace("-", "_") + ".csv")] = payload
                report["tables"].append(info)
        finally:
            book.close()
    if manifest:
        require(manifest.resolve() not in {p.resolve() for p in targets}, "Manifest collides with CSV")
        targets[manifest] = (json.dumps(report, indent=2) + "\n").encode()
    # Validate both books and preflight all targets before writing any CSV.
    for path, data in targets.items():
        if path.exists() and path.read_bytes() != data:
            raise FileExistsError(f"{path.name} differs. Choose a separate output directory")
    for path, data in targets.items():
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as fp:
                fp.write(data)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=RAW / "nipa-cache")
    parser.add_argument("--output", type=Path, default=RAW)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--vintage", choices=BOOKS, default=JUNE)
    parser.add_argument("--download", action="store_true", help="Download missing pinned workbooks")
    args = parser.parse_args()
    try:
        report = build(args.cache, args.output, args.vintage, args.download, args.manifest)
    except (ValueError, OSError, KeyError) as exc:
        parser.exit(1, f"L06b: {exc}\n")
    for item in report["tables"]:
        print(f"{item['sid']} {item['sheet']} {item['first']}–{item['last']} {item['rows']:,} rows")


if __name__ == "__main__":
    main()
