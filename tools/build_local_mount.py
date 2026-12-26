"""Build a complete local Erwin mount from validated Anu outputs. Requires a new directory.
Run python tools/build_local_mount.py /path/to/new-directory after P01, P02 and V01.
The zip writer includes the same source tables and dictionary as this mount.
"""
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile

import pandas as pd

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from tools.build_web_manifest import build

CITATION = """cff-version: 1.2.0
message: "Cite Erwin and the original publishers named in PROVENANCE.csv. This is a local reconstruction."
title: "Erwin — Defense Economics (local rebuild)"
type: dataset
authors:
  - family-names: Anderson
    given-names: N.
url: "https://github.com/andenick/erwin-web"
"""
TERMS = """# Terms for this local reconstruction

Research and educational use. Cite Anderson, N. (2026), Erwin — Defense Economics,
and the original source for each table. This local copy is a reconstruction
from the public replication package. Source releases can differ from the
historical website. This bundle does not grant any additional rights.

The underlying sources retain their own terms, including BEA, BLS, the Federal
Reserve Bank of St. Louis and original FRED providers, SIPRI, NATO, World Bank,
and the US Department of Defense. Consult each publisher before redistributing.
SIPRI requires attribution and restricts commercial redistribution.

See PROVENANCE.csv for individual sources. D276 to D280 use BEA workbook
values in millions of current dollars. D298 and D299 use the GDP-by-industry
workbook rounded to tenths of a billion dollars. D300 divides those components.
The latter industry includes civilian activity. It does not measure defense
contractors alone. See the repository registry for the original research design.
"""
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def create(pkg):
    source = BASE / "anu"
    raw = json.loads((source / "series_registry.json").read_text(encoding="utf-8"))
    records = {s["series_id"]: s for s in raw["series"]}
    eligible = {k: s for k,s in records.items() if s.get("publish",True) and s.get("status")!="data_unavailable"}
    excluded = sorted(set(records)-set(eligible))
    if len(eligible)!=325 or len(records)!=len(raw["series"]):
        raise ValueError("Review registry changes before rebuilding the pinned edition")
    final = source / "data/final"
    tab, pq = pkg / "chopped", pkg / "chopped_parquet"
    tab.mkdir()
    pq.mkdir()
    rows=[]
    with (final/"D298.csv").open(encoding="utf-8") as f:
        origin=next(csv.DictReader(f))["source"]
    for sid,meta in eligible.items():
        f=final/(sid+".csv")
        df=pd.read_csv(f,dtype=str,na_filter=False)
        if df.empty:
            raise ValueError(f"Missing data in {sid}")
        shutil.copyfile(f,tab/f.name)
        parquet=pq/(sid+".parquet")
        df.to_parquet(parquet,index=False)
        if not df.equals(pd.read_parquet(parquet)):
            raise ValueError(f"Parquet round-trip mismatch for {sid}")
        years=[]
        for k in ["date","year","Year","TimePeriod"]:
            if k in df:
                years=[int(v[:4]) for v in df[k] if len(v)>=4 and v[:4].isdigit()]
                if years:break
        provider=meta["source"].get("name")
        units=meta.get("units")
        method=meta["construction"].get("method")
        if sid in {"D276","D277","D278","D279","D280"}:
            if set(df["UNIT_MULT"])!={"6"}:
                raise ValueError(f"{sid} unit change")
            units="millions_usd"
            provider="BEA NIPA, "+str(df["TableName"].iloc[0])
            method="Published table lines, current USD millions. Q data at seasonally adjusted annual rates."
        if sid in {"D298","D299","D300"}:
            provider=origin
            method="Industry 3364OT, USD billions" if sid!="D300" else "D298 / D299, rounded to four decimals"
        rows.append(dict(sid=sid,display_name=meta["title"],category=meta.get("category") or "Other",
                         subcategory=meta.get("subcategory") or "Other",units=units,frequency=meta.get("frequency"),
                         source=provider,source_series_id=meta.get("family_source_id"),
                         content_type=meta.get("content_type"),construction=method,observations=len(df),
                         start_year=min(years) if years else None,end_year=max(years) if years else None))
    df=pd.DataFrame(rows)
    for col in ["start_year","end_year"]:
        df[col]=df[col].astype("Int64")
    df.to_csv(pkg/"data_dictionary.csv",index=False)
    # Preserve the original research metadata separately from the current run's provenance.
    shutil.copyfile(source/"series_registry.json",pkg/"series_registry.json")
    save_json(pkg/"WEB_MANIFEST.json",{"counts":{"series_total":len(records),"excluded_sids":excluded}})
    manifest=build(pkg,False)
    (pkg/"CITATION.cff").write_text(CITATION,encoding="utf-8")
    (pkg/"TERMS.md").write_text(TERMS,encoding="utf-8")
    (pkg/"llms.txt").write_text(
        f"Erwin local reconstruction. {len(rows)} available series. See /data and /api/series-list. "
        "Original registry dates may differ from this rebuild. Consult PROVENANCE.csv.\n"
        "D294–D296 are quarantined because the cached filters were incorrect. D297 is a retired 2000 extract. "
        "XS012 and XS013 lack usable source columns.\n"
        "Canonical route names only. Use these paths on the local server for the rebuilt values. "
        "Online contents may differ.\n" +
        "".join(f"https://erwin.heterodata.org{p}\n" for p in (
            "/", "/explore", "/data", "/about", "/code", "/methodology",
            "/api/series-list", "/api/series/D298", "/api/series/D300",
            "/downloads/data.zip", "/downloads/data_dictionary.csv", "/metadata/WEB_MANIFEST.json")),
        encoding="utf-8")
    target=pkg/"bundles/data"
    target.mkdir(parents=True)
    bundle=target/"erwin_data_v1.zip"
    members=[(f,"csv/"+f.name) for f in sorted(tab.glob("*.csv"))]+[(f,"parquet/"+f.name) for f in sorted(pq.glob("*.parquet"))]
    members += [(pkg/k,k) for k in ("TERMS.md","CITATION.cff","PROVENANCE.csv","data_dictionary.csv","llms.txt")]
    members.append((pkg/"series_registry.json","metadata/series_registry.json"))
    with zipfile.ZipFile(bundle,"w",zipfile.ZIP_DEFLATED) as z:
        for f,arc in members:z.write(f,arc)
    with zipfile.ZipFile(bundle) as z:
        if z.testzip() or any(z.read(arc)!=f.read_bytes() for f,arc in members):
            raise ValueError("Bundle verification failed")
    with (target/"BUNDLE_MANIFEST.csv").open("w",encoding="utf-8",newline="") as f:
        w=csv.writer(f)
        w.writerow(["arcname","bytes","sha256"])
        for path,arc in members:w.writerow([arc,path.stat().st_size,digest(path)])
        w.writerow(["TOTAL",bundle.stat().st_size,digest(bundle)])
    companions=["TERMS.md","llms.txt","PROVENANCE.csv"]
    saved={key:(pkg/key).read_bytes() for key in companions}
    manifest=build(pkg,True)
    for key,value in saved.items():(pkg/key).write_bytes(value)
    manifest["excluded_note"]=f"Local rebuild. Unpublished or unavailable IDs excluded: {', '.join(excluded)}."
    manifest["available"]=True
    manifest["counts"]["by_category"] = {k: int(v) for k,v in df.groupby("category").size().items()}
    save_json(pkg/"WEB_MANIFEST.json",manifest)
    print(manifest["counts"])
    print(manifest["bundles"])


def main(destination):
    pkg=Path(destination).resolve()
    if pkg.exists():raise FileExistsError(pkg)
    pkg.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=pkg.parent) as td:
        candidate=Path(td)/"mount"
        candidate.mkdir()
        create(candidate)
        candidate.rename(pkg)


if __name__=="__main__":
    main(sys.argv[1])
