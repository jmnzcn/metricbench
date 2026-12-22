"""Versioned, projected CMS Part D 2024 public-use files.

Provider and provider-drug files are filtered to DE, VT and WY at the official API.
The geography file is complete. No provider names, addresses or patient identifiers.
"""
from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb

from .data import DATA, ROOT, sha256

RAW_DIR = DATA / "cms"
RAW_DB = DATA / "cms_raw.duckdb"
SEMANTIC_DB = DATA / "cms.duckdb"
DBT_DIR = ROOT / "cms_dbt"
GOLD = ROOT / "benchmark" / "cms_gold.json"
MANIFEST = ROOT / "benchmark" / "cms_snapshot.json"
STATES = ("DE", "VT", "WY")
VERSION = {
    "provider": "2d38b6fd-f7a9-4edd-98f6-06ae3b4d1b8c",
    "provider_drug": "d5aa71a8-dcc0-4570-8bcf-bd39deac69fe",
}
GEO_URL = "https://data.cms.gov/sites/default/files/2026-05/3e80b44e-5a87-4414-959a-b6a7c8c18720/MUP_DPR_RY26_P04_V10_DY24_Geo.csv"
API = "https://data.cms.gov/data-api/v1/dataset/{}/data"
PAGE = 5000
COMMON = ("Tot_Clms", "Tot_30day_Fills", "Tot_Drug_Cst", "Tot_Benes", "GE65_Tot_Clms",
          "GE65_Tot_30day_Fills", "GE65_Tot_Drug_Cst", "GE65_Tot_Benes")
ID = ("Prscrbr_NPI", "Prscrbr_State_Abrvtn", "Prscrbr_Type")
DRUG = ("Brnd_Name", "Gnrc_Name")
GEO = ("Prscrbr_Geo_Lvl", "Prscrbr_Geo_Cd", "Prscrbr_Geo_Desc")
COLUMNS = {
    "provider": ID + COMMON + ("Tot_Day_Suply", "Brnd_Tot_Clms", "Gnrc_Tot_Clms", "Opioid_Tot_Clms"),
    "provider_drug": ID + DRUG + COMMON + ("Tot_Day_Suply",),
    "geography_drug": GEO + DRUG + COMMON + ("Tot_Prscrbrs", "LIS_Bene_Cst_Shr", "NonLIS_Bene_Cst_Shr",
                                             "Opioid_Drug_Flag", "Antbtc_Drug_Flag"),
}
KEYS = {"provider": ("Prscrbr_NPI",), "provider_drug": ("Prscrbr_NPI", *DRUG),
        "geography_drug": ("Prscrbr_Geo_Lvl", "Prscrbr_Geo_Cd", *DRUG)}


def request(url: str) -> bytes:
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=90) as response:
                return response.read()
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)
    raise AssertionError("unreachable")


def state_rows(table: str, state: str) -> list[dict]:
    rows = []
    offset = 0
    seen = set()
    while True:
        query = urllib.parse.urlencode({"filter[Prscrbr_State_Abrvtn]": state, "size": PAGE, "offset": offset})
        page = json.loads(request(API.format(VERSION[table]) + "?" + query))
        if not isinstance(page, list) or len(page) > PAGE:
            raise ValueError(f"Unexpected API response for {table}/{state}")
        if any(row["Prscrbr_State_Abrvtn"] != state for row in page):
            raise ValueError("CMS state filter not honored")
        if not page:
            break
        for row in page:
            key = tuple(row[k] or "" for k in KEYS[table])
            if key in seen:
                raise ValueError(f"Repeated CMS key while paging {table}/{state}: offset {offset}")
            seen.add(key)
            rows.append({c: row[c] for c in COLUMNS[table]})
        offset += len(page)
    if not rows:
        raise ValueError(f"No data for {table}/{state}")
    print(f"{table}/{state}: {len(rows):,} rows", flush=True)
    return rows


def write_projected(table: str, rows: list[dict], path: Path) -> dict:
    keys = KEYS[table]
    rows.sort(key=lambda r: tuple(str(r[k] or "") for k in keys))
    if len({tuple(r[k] or "" for k in keys) for r in rows}) != len(rows):
        raise ValueError(f"Duplicate grain in {table}; check source or pagination")
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS[table], extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    digest = {"rows": len(rows), "sha256": sha256(tmp)}
    tmp.replace(path)
    return digest


def fetch(*, initialize: bool = False) -> dict:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    expected = json.loads(MANIFEST.read_text()) if MANIFEST.exists() and not initialize else None
    info = {"year": 2024, "states": list(STATES), "versions": VERSION, "geography_url": GEO_URL, "tables": {}}
    missing = []
    for table in COLUMNS:
        path = RAW_DIR / (table + ".csv")
        if expected and path.exists() and sha256(path) == expected["tables"][table]["sha256"]:
            info["tables"][table] = expected["tables"][table]
        else:
            missing.append(table)
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = {(t, s): pool.submit(state_rows, t, s) for t in missing if t != "geography_drug" for s in STATES}
        if "geography_drug" in missing:
            import io
            rows = list(csv.DictReader(io.StringIO(request(GEO_URL).decode("utf-8-sig"))))
            info["tables"]["geography_drug"] = write_projected("geography_drug", rows, RAW_DIR / "geography_drug.csv")
        for t in missing:
            if t != "geography_drug":
                rows = [row for s in STATES for row in jobs[t, s].result()]
                info["tables"][t] = write_projected(t, rows, RAW_DIR / (t + ".csv"))
    if expected is not None and info != expected:
        raise ValueError(f"CMS snapshot changed; do not silently replace benchmark data: {info}")
    if initialize:
        MANIFEST.write_text(json.dumps(info, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    elif expected is None:
        raise ValueError("Missing pinned CMS snapshot manifest")
    return info


def build_raw() -> None:
    RAW_DB.unlink(missing_ok=True)
    with duckdb.connect(str(RAW_DB)) as con:
        for table, cols in COLUMNS.items():
            schema = {c: "DECIMAL(24,4)" if c.startswith(("Tot_", "GE65_Tot_", "Brnd_Tot_", "Gnrc_Tot_",
                       "Opioid_Tot_", "LIS_Bene_", "NonLIS_Bene_")) else "VARCHAR" for c in cols}
            con.execute(f"create table {table} as select * from read_csv(?, header=true, columns={schema!r})",
                        [str(RAW_DIR / (table + ".csv"))])
        # Check selected-state scope and the join grain. Unmatched published detail is an error.
        if con.sql("select count(*) from provider_drug d left join provider p using (Prscrbr_NPI) "
                   "where p.Prscrbr_NPI is null").fetchone()[0]:
            raise ValueError("Provider detail has unmatched provider IDs")


def build_semantic() -> None:
    exe = Path(sys.executable).with_name("dbt.exe" if os.name == "nt" else "dbt")
    env = {**os.environ, "METRICBENCH_CMS_RAW_DB": str(RAW_DB), "METRICBENCH_DB": str(SEMANTIC_DB)}
    for cmd in ("build", "parse"):
        subprocess.run([str(exe), cmd, "--profiles-dir", "."], cwd=DBT_DIR, env=env, check=True)


def main() -> None:
    fetch()
    build_raw()
    build_semantic()
