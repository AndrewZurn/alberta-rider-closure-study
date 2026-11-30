from __future__ import annotations

import csv
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import geopandas as gpd
import httpx

from ttsd_forecast.config import RAW_DIR, REPO_ROOT
from ttsd_forecast.fetch.manifest import (
    ManifestEntry,
    ManifestStore,
    compute_file_sha256,
    compute_sha256,
    download_file,
    make_http_client,
)

TIGER_UNSD_URL = "https://www2.census.gov/geo/tiger/TIGER2024/UNSD/tl_2024_41_unsd.zip"
TIGER_TRACT_URL = "https://www2.census.gov/geo/tiger/TIGER2024/TRACT/tl_2024_41_tract.zip"
TIGER_BG_URL = "https://www2.census.gov/geo/tiger/TIGER2024/BG/tl_2024_41_bg.zip"
TIGERWEB_BLOCKS_2020_URL = (
    "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/Tracts_Blocks/MapServer/2/query"
)
DHC_OR_ZIP_URL = (
    "https://www2.census.gov/programs-surveys/decennial/2020/data/"
    "demographic-and-housing-characteristics-file/Oregon/or2020.dhc.zip"
)
ACS_SF_BASE = "https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF"

TTSD_GEOID = "4112240"
COUNTIES = ["067", "005"]  # Washington (067), Clackamas (005)
ACS_TABLES = [
    "B01001",
    "B11005",
    "B25003",
    "B25007",
    "B25038",
    "B25034",
    "B25077",
    "B19013",
]
TARGET_GEO_PREFIXES = (
    "1400000US41067",
    "1400000US41005",
    "1500000US41067",
    "1500000US41005",
    "9700000US4112240",
)


def _save_bytes_manifest(
    raw_bytes: bytes,
    dest_path: Path,
    manifest: ManifestStore,
    entry_id: str,
    source_url: str,
    source_publisher: str,
    notes: str,
    http_status: int = 200,
) -> ManifestEntry:
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    dest_path.write_bytes(raw_bytes)
    sha = compute_sha256(raw_bytes)
    rel_path = dest_path.resolve().relative_to(REPO_ROOT.resolve()).as_posix()
    entry = ManifestEntry(
        id=entry_id,
        category="census",
        source_publisher=source_publisher,
        source_url=source_url,
        resolved_url=source_url,
        downloaded_at_utc=datetime.now(timezone.utc).isoformat(),
        http_status=http_status,
        local_path=rel_path,
        bytes=len(raw_bytes),
        sha256=sha,
        notes=notes,
    )
    manifest.upsert(entry)
    return entry


def _save_json_manifest(
    payload: Any,
    dest_path: Path,
    manifest: ManifestStore,
    entry_id: str,
    source_url: str,
    source_publisher: str,
    notes: str,
    http_status: int = 200,
) -> ManifestEntry:
    raw_bytes = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return _save_bytes_manifest(
        raw_bytes, dest_path, manifest, entry_id, source_url, source_publisher, notes, http_status
    )


def _already_valid(manifest: ManifestStore, entry_id: str) -> bool:
    existing = manifest.get(entry_id)
    if not existing:
        return False
    p = REPO_ROOT / existing.local_path
    return p.exists() and compute_file_sha256(p) == existing.sha256


def get_ttsd_bbox_and_tracts(
    census_dir: Path,
) -> tuple[tuple[float, float, float, float], dict[str, list[str]]]:
    unsd_zip = census_dir / "tl_2024_41_unsd.zip"
    tract_zip = census_dir / "tl_2024_41_tract.zip"
    unsd = gpd.read_file(f"zip://{unsd_zip}").to_crs(epsg=4326)
    ttsd = unsd[unsd["GEOID"] == TTSD_GEOID]
    if ttsd.empty:
        raise RuntimeError(f"GEOID {TTSD_GEOID} not found in {unsd_zip}")
    ttsd_geom = ttsd.geometry.union_all()
    minx, miny, maxx, maxy = ttsd_geom.bounds
    bbox = (minx - 0.005, miny - 0.005, maxx + 0.005, maxy + 0.005)

    tracts = gpd.read_file(f"zip://{tract_zip}").to_crs(epsg=4326)
    tracts = tracts[tracts["COUNTYFP"].isin(COUNTIES)]
    inter = tracts[tracts.geometry.intersects(ttsd_geom.buffer(0.002))]
    tracts_by_county: dict[str, list[str]] = {c: [] for c in COUNTIES}
    for _, row in inter.iterrows():
        tracts_by_county[str(row["COUNTYFP"])].append(str(row["TRACTCE"]))
    for c in tracts_by_county:
        tracts_by_county[c] = sorted(set(tracts_by_county[c]))
    return bbox, tracts_by_county


def _fetch_tigerweb_blocks(
    client: httpx.Client,
    manifest: ManifestStore,
    census_dir: Path,
    bbox: tuple[float, float, float, float],
) -> ManifestEntry:
    entry_id = "census_tigerweb_2020_blocks_ttsd"
    dest_path = census_dir / "tigerweb_2020_blocks_ttsd_bbox.geojson"
    if _already_valid(manifest, entry_id):
        return manifest.get(entry_id)  # type: ignore[return-value]

    minx, miny, maxx, maxy = bbox
    base_params = {
        "where": "STATE='41' AND COUNTY IN ('067','005')",
        "geometry": f"{minx},{miny},{maxx},{maxy}",
        "geometryType": "esriGeometryEnvelope",
        "inSR": "4326",
        "spatialRel": "esriSpatialRelIntersects",
        "outFields": "GEOID,STATE,COUNTY,TRACT,BLKGRP,BLOCK,AREALAND,AREAWATER,INTPTLAT,INTPTLON",
        "outSR": "4326",
        "returnGeometry": "true",
        "f": "geojson",
    }
    features: list[dict[str, Any]] = []
    offset = 0
    page_size = 1000
    while True:
        params = {**base_params, "resultOffset": str(offset), "resultRecordCount": str(page_size)}
        r = client.get(TIGERWEB_BLOCKS_2020_URL, params=params)
        r.raise_for_status()
        data = r.json()
        if "error" in data:
            raise RuntimeError(f"TIGERweb error: {data['error']}")
        batch = data.get("features", [])
        features.extend(batch)
        exceeded = data.get("properties", {}).get("exceededTransferLimit", False)
        if not batch or (len(batch) < page_size and not exceeded):
            break
        offset += len(batch)

    geojson = {"type": "FeatureCollection", "features": features}
    print(f"[Census] TIGERweb 2020 blocks fetched: {len(features)} features")
    return _save_json_manifest(
        payload=geojson,
        dest_path=dest_path,
        manifest=manifest,
        entry_id=entry_id,
        source_url=TIGERWEB_BLOCKS_2020_URL,
        source_publisher="U.S. Census Bureau TIGERweb",
        notes=f"2020 Census Blocks intersecting TTSD {TTSD_GEOID} bbox ({len(features)} blocks)",
    )


def _stream_filter_acs_table(
    table: str, manifest: ManifestStore, census_dir: Path
) -> ManifestEntry:
    tlow = table.lower()
    entry_id = f"census_acs_2024_{tlow}_wash_clack"
    dest_path = census_dir / f"acs_2024_{tlow}_wash_clack_ttsd.csv"
    if _already_valid(manifest, entry_id):
        return manifest.get(entry_id)  # type: ignore[return-value]

    url = f"{ACS_SF_BASE}/data/5YRData/acsdt5y2024-{tlow}.dat"
    rows_kept = 0
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest_path.with_suffix(".csv.tmp")
    with make_http_client(timeout=180.0) as c:
        with c.stream("GET", url) as resp:
            resp.raise_for_status()
            with tmp_path.open("w", newline="", encoding="utf-8") as fout:
                writer = csv.writer(fout)
                for idx, line in enumerate(resp.iter_lines()):
                    if not line:
                        continue
                    parts = line.split("|")
                    if idx == 0:
                        writer.writerow(parts)
                        continue
                    geo_id = parts[0] if parts else ""
                    if geo_id.startswith(TARGET_GEO_PREFIXES):
                        writer.writerow(parts)
                        rows_kept += 1
    raw_bytes = tmp_path.read_bytes()
    tmp_path.unlink(missing_ok=True)
    print(f"[Census] 2024 ACS {table}: kept {rows_kept} Washington/Clackamas/TTSD rows")
    return _save_bytes_manifest(
        raw_bytes=raw_bytes,
        dest_path=dest_path,
        manifest=manifest,
        entry_id=entry_id,
        source_url=url,
        source_publisher="U.S. Census Bureau 2024 ACS 5-Year Summary File",
        notes=f"2024 ACS 5-yr {table} (E+M) filtered to Washington (067), Clackamas (005) tract/BG & TTSD {TTSD_GEOID} ({rows_kept} rows)",
    )


def _stream_filter_acs_geos(
    client: httpx.Client, manifest: ManifestStore, census_dir: Path
) -> ManifestEntry:
    entry_id = "census_acs_2024_geos_or"
    dest_path = census_dir / "Geos20245YR_OR.csv"
    if _already_valid(manifest, entry_id):
        return manifest.get(entry_id)  # type: ignore[return-value]

    url = f"{ACS_SF_BASE}/documentation/Geos20245YR.txt"
    rows_kept = 0
    tmp_path = dest_path.with_suffix(".csv.tmp")
    with client.stream("GET", url) as resp:
        resp.raise_for_status()
        with tmp_path.open("w", newline="", encoding="utf-8") as fout:
            writer = csv.writer(fout)
            for idx, line in enumerate(resp.iter_lines()):
                if not line:
                    continue
                parts = line.split("|")
                if idx == 0:
                    writer.writerow(parts)
                    continue
                if len(parts) > 1 and parts[1] == "OR":
                    writer.writerow(parts)
                    rows_kept += 1
    raw_bytes = tmp_path.read_bytes()
    tmp_path.unlink(missing_ok=True)
    print(f"[Census] Geos20245YR_OR.csv: kept {rows_kept} Oregon geography rows")
    return _save_bytes_manifest(
        raw_bytes=raw_bytes,
        dest_path=dest_path,
        manifest=manifest,
        entry_id=entry_id,
        source_url=url,
        source_publisher="U.S. Census Bureau 2024 ACS 5-Year Summary File",
        notes=f"2024 ACS 5-yr Geography lookup filtered to Oregon ({rows_kept} rows)",
    )


def fetch_census_v2(client: httpx.Client, manifest: ManifestStore) -> list[ManifestEntry]:
    census_dir = RAW_DIR / "census"
    census_dir.mkdir(parents=True, exist_ok=True)
    results: list[ManifestEntry] = []

    # 1. TIGER/Line 2024 UNSD, Tract, Block Group
    for eid, url, fname, note in [
        ("census_tiger_2024_unsd", TIGER_UNSD_URL, "tl_2024_41_unsd.zip", "2024 TIGER/Line Oregon Unified School Districts"),
        ("census_tiger_2024_tract", TIGER_TRACT_URL, "tl_2024_41_tract.zip", "2024 TIGER/Line Oregon Census Tracts"),
        ("census_tiger_2024_bg", TIGER_BG_URL, "tl_2024_41_bg.zip", "2024 TIGER/Line Oregon Block Groups"),
    ]:
        e = download_file(
            client=client,
            url=url,
            dest_path=census_dir / fname,
            expected_kinds=["zip"],
            manifest=manifest,
            entry_id=eid,
            category="census",
            source_publisher="U.S. Census Bureau TIGER/Line",
            notes=note,
        )
        if e:
            results.append(e)
            print(f"[Census] {fname} ({e.bytes} bytes)")

    bbox, tracts_by_county = get_ttsd_bbox_and_tracts(census_dir)
    tract_counts = {c: len(v) for c, v in tracts_by_county.items()}
    print(f"[Census] TTSD {TTSD_GEOID} bbox={bbox}, tracts={tract_counts}")

    # 2. TIGERweb 2020 Blocks for TTSD bbox
    results.append(_fetch_tigerweb_blocks(client, manifest, census_dir, bbox))

    # 3. 2020 Decennial DHC Oregon Zip + P12/PCT12 Metadata
    dhc_entry = download_file(
        client=client,
        url=DHC_OR_ZIP_URL,
        dest_path=census_dir / "or2020.dhc.zip",
        expected_kinds=["zip"],
        manifest=manifest,
        entry_id="census_dhc_2020_oregon_zip",
        category="census",
        source_publisher="U.S. Census Bureau 2020 DHC Summary File",
        notes="2020 Decennial Demographic and Housing Characteristics Oregon complete ZIP (includes geo, P12 blocks, PCT12 tracts)",
    )
    if dhc_entry:
        results.append(dhc_entry)
        print(f"[Census] or2020.dhc.zip ({dhc_entry.bytes} bytes)")

    for eid, url, fname, note in [
        ("census_dhc_2020_p12_meta", "https://api.census.gov/data/2020/dec/dhc/groups/P12.json", "dhc_2020_P12_metadata.json", "2020 DHC P12 variable metadata"),
        ("census_dhc_2020_pct12_meta", "https://api.census.gov/data/2020/dec/dhc/groups/PCT12.json", "dhc_2020_PCT12_metadata.json", "2020 DHC PCT12 variable metadata"),
        ("census_acs_2024_table_shells", f"{ACS_SF_BASE}/documentation/ACS20245YR_Table_Shells.txt", "ACS20245YR_Table_Shells.txt", "2024 ACS 5-Year Table Shells variable labels"),
    ]:
        if not _already_valid(manifest, eid):
            r = client.get(url)
            r.raise_for_status()
            results.append(
                _save_bytes_manifest(
                    r.content,
                    census_dir / fname,
                    manifest,
                    eid,
                    url,
                    "U.S. Census Bureau",
                    note,
                    r.status_code,
                )
            )
            print(f"[Census] {fname} ({len(r.content)} bytes)")

    # 4. 2024 ACS 5-Year Geographies & 8 Tables (stream-filtered to Washington/Clackamas/TTSD)
    results.append(_stream_filter_acs_geos(client, manifest, census_dir))
    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = {
            pool.submit(_stream_filter_acs_table, tbl, manifest, census_dir): tbl
            for tbl in ACS_TABLES
        }
        for fut in as_completed(futs):
            results.append(fut.result())

    return results
