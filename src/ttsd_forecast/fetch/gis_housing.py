from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from ttsd_forecast.config import RAW_DIR, REPO_ROOT
from ttsd_forecast.fetch.census import TTSD_GEOID, _already_valid, get_ttsd_bbox_and_tracts
from ttsd_forecast.fetch.manifest import ManifestEntry, ManifestStore, compute_sha256

METRO_TAXLOTS_URL = (
    "https://services2.arcgis.com/McQ0OlIABe29rJJy/arcgis/rest/services/Taxlots_(Public)/FeatureServer/3/query"
)
METRO_TAXLOTS_ADDL_URL = (
    "https://services2.arcgis.com/McQ0OlIABe29rJJy/arcgis/rest/services/Taxlot_additional_records_public/FeatureServer/2/query"
)
METRO_SCHOOLS_URL = (
    "https://services2.arcgis.com/McQ0OlIABe29rJJy/arcgis/rest/services/Schools/FeatureServer/0/query"
)
METRO_SCHOOL_DISTRICTS_URL = (
    "https://services2.arcgis.com/McQ0OlIABe29rJJy/arcgis/rest/services/School_Districts/FeatureServer/0/query"
)
NCES_SCHOOLS_URL = (
    "https://services1.arcgis.com/Ua5sjt3LWTPigjyD/arcgis/rest/services/Public_School_Locations_Current/FeatureServer/0/query"
)


def _save_json(
    payload: Any,
    dest_path: Path,
    manifest: ManifestStore,
    entry_id: str,
    source_url: str,
    source_publisher: str,
    notes: str,
) -> ManifestEntry:
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    dest_path.write_bytes(raw)
    sha = compute_sha256(raw)
    rel = dest_path.resolve().relative_to(REPO_ROOT.resolve()).as_posix()
    entry = ManifestEntry(
        id=entry_id,
        category="gis_housing",
        source_publisher=source_publisher,
        source_url=source_url,
        resolved_url=source_url,
        downloaded_at_utc=datetime.now(timezone.utc).isoformat(),
        http_status=200,
        local_path=rel,
        bytes=len(raw),
        sha256=sha,
        notes=notes,
    )
    manifest.upsert(entry)
    return entry


def _query_geojson_bbox(
    client: httpx.Client,
    url: str,
    where: str,
    bbox: tuple[float, float, float, float] | None = None,
    out_fields: str = "*",
    return_geometry: bool = True,
    page_size: int = 2000,
) -> dict[str, Any]:
    features: list[dict[str, Any]] = []
    offset = 0
    while True:
        params: dict[str, str] = {
            "where": where,
            "outFields": out_fields,
            "returnGeometry": "true" if return_geometry else "false",
            "outSR": "4326",
            "resultOffset": str(offset),
            "resultRecordCount": str(page_size),
            "f": "geojson" if return_geometry else "json",
        }
        if bbox is not None:
            minx, miny, maxx, maxy = bbox
            params.update(
                {
                    "geometry": f"{minx},{miny},{maxx},{maxy}",
                    "geometryType": "esriGeometryEnvelope",
                    "inSR": "4326",
                    "spatialRel": "esriSpatialRelIntersects",
                }
            )
        r = client.get(url, params=params)
        r.raise_for_status()
        data = r.json()
        if "error" in data:
            raise RuntimeError(f"ArcGIS error from {url}: {data['error']}")
        batch = data.get("features", [])
        features.extend(batch)
        exceeded = data.get("exceededTransferLimit") or data.get("properties", {}).get(
            "exceededTransferLimit", False
        )
        if not batch or (len(batch) < page_size and not exceeded):
            break
        offset += len(batch)
    return {"type": "FeatureCollection", "features": features}


def _query_arcgis_json_by_ids(
    client: httpx.Client,
    url: str,
    where: str,
    out_fields: str,
    bbox: tuple[float, float, float, float] | None = None,
    return_geometry: bool = False,
    chunk_size: int = 1500,
) -> list[dict[str, Any]]:
    id_params: dict[str, str] = {
        "where": where,
        "returnIdsOnly": "true",
        "f": "json",
    }
    if bbox is not None:
        minx, miny, maxx, maxy = bbox
        id_params.update(
            {
                "geometry": f"{minx},{miny},{maxx},{maxy}",
                "geometryType": "esriGeometryEnvelope",
                "inSR": "4326",
                "spatialRel": "esriSpatialRelIntersects",
            }
        )
    r = client.get(url, params=id_params)
    r.raise_for_status()
    id_json = r.json()
    if "error" in id_json:
        raise RuntimeError(f"ArcGIS returnIdsOnly error from {url}: {id_json['error']}")
    oid_field = id_json.get("objectIdFieldName", "FID")
    oids = sorted(id_json.get("objectIds") or [])
    print(f"[GIS] {url.split('/')[-3]} matching {len(oids)} records ({oid_field})")
    records: list[dict[str, Any]] = []
    for i in range(0, len(oids), chunk_size):
        sub = oids[i : i + chunk_size]
        q_params: dict[str, str] = {
            "objectIds": ",".join(map(str, sub)),
            "outFields": out_fields,
            "returnGeometry": "true" if return_geometry else "false",
            "f": "json",
        }
        if return_geometry:
            q_params["outSR"] = "4326"
        resp = client.post(url, data=q_params)
        resp.raise_for_status()
        payload = resp.json()
        if "error" in payload:
            raise RuntimeError(f"ArcGIS query error from {url}: {payload['error']}")
        for feat in payload.get("features", []):
            rec = dict(feat.get("attributes") or {})
            if return_geometry and "geometry" in feat:
                rec["_geometry"] = feat["geometry"]
            records.append(rec)
    return records


def fetch_gis_housing_v2(client: httpx.Client, manifest: ManifestStore) -> list[ManifestEntry]:
    gis_dir = RAW_DIR / "gis_housing"
    gis_dir.mkdir(parents=True, exist_ok=True)
    census_dir = RAW_DIR / "census"
    results: list[ManifestEntry] = []

    if (census_dir / "tl_2024_41_unsd.zip").exists():
        bbox, _ = get_ttsd_bbox_and_tracts(census_dir)
    else:
        bbox = (-122.88, 45.34, -122.68, 45.49)

    # 1. Metro RLIS & NCES School Locations + Metro RLIS TTSD District Polygon
    if not _already_valid(manifest, "gis_metro_rlis_schools"):
        schools_gj = _query_geojson_bbox(
            client,
            METRO_SCHOOLS_URL,
            where="UPPER(DISTRICT) LIKE '%TIGARD%' OR DIST_NO='23J'",
        )
        print(f"[GIS] Metro RLIS TTSD schools: {len(schools_gj['features'])}")
        results.append(
            _save_json(
                schools_gj,
                gis_dir / "metro_rlis_ttsd_schools.geojson",
                manifest,
                "gis_metro_rlis_schools",
                METRO_SCHOOLS_URL,
                "Oregon Metro RLIS",
                f"TTSD school points ({len(schools_gj['features'])} features)",
            )
        )

    if not _already_valid(manifest, "gis_nces_ttsd_schools"):
        nces_gj = _query_geojson_bbox(
            client, NCES_SCHOOLS_URL, where=f"LEAID='{TTSD_GEOID}'"
        )
        print(f"[GIS] NCES TTSD schools: {len(nces_gj['features'])}")
        results.append(
            _save_json(
                nces_gj,
                gis_dir / "nces_ttsd_schools.geojson",
                manifest,
                "gis_nces_ttsd_schools",
                NCES_SCHOOLS_URL,
                "NCES EDGE",
                f"NCES public school locations for LEAID {TTSD_GEOID} ({len(nces_gj['features'])})",
            )
        )

    if not _already_valid(manifest, "gis_metro_rlis_district"):
        sd_gj = _query_geojson_bbox(
            client,
            METRO_SCHOOL_DISTRICTS_URL,
            where="1=1",
            bbox=bbox,
        )
        sd_gj["features"] = [
            f for f in sd_gj["features"]
            if "tigard" in json.dumps(f.get("properties", {})).lower()
        ]
        print(f"[GIS] Metro RLIS school district features: {len(sd_gj['features'])}")
        results.append(
            _save_json(
                sd_gj,
                gis_dir / "metro_rlis_ttsd_district.geojson",
                manifest,
                "gis_metro_rlis_district",
                METRO_SCHOOL_DISTRICTS_URL,
                "Oregon Metro RLIS",
                "Metro RLIS Tigard-Tualatin SD 23J polygon",
            )
        )

    # 2. Metro RLIS Public Taxlots in TTSD bbox (centroids X_COORD/Y_COORD in EPSG:2913 + all assessment/sale fields)
    tl_fields = ",".join(
        [
            "TLID",
            "PRIMACCNUM",
            "ALTACCNUM",
            "SITEADDR",
            "SITECITY",
            "SITEZIP",
            "BLDGSQFT",
            "A_T_ACRES",
            "GIS_ACRES",
            "YEARBUILT",
            "PROP_CODE",
            "LANDUSE",
            "STATECLASS",
            "TAXCODE",
            "SALEDATE",
            "SALEPRICE",
            "COUNTY",
            "JURIS_CITY",
            "X_COORD",
            "Y_COORD",
            "LANDVAL",
            "BLDGVAL",
            "TOTALVAL",
            "ASSESSVAL",
            "HAS_MANY",
            "PUBLIC_OWN",
            "OWNERTYPE",
        ]
    )
    if not _already_valid(manifest, "gis_metro_rlis_taxlots"):
        records = _query_arcgis_json_by_ids(
            client,
            METRO_TAXLOTS_URL,
            where="1=1",
            out_fields=tl_fields,
            bbox=bbox,
            return_geometry=False,
            chunk_size=1500,
        )
        results.append(
            _save_json(
                {"source": METRO_TAXLOTS_URL, "bbox_4326": bbox, "count": len(records), "records": records},
                gis_dir / "metro_rlis_taxlots_ttsd_bbox.json",
                manifest,
                "gis_metro_rlis_taxlots",
                METRO_TAXLOTS_URL,
                "Oregon Metro RLIS",
                f"Metro RLIS Taxlots (Public) intersecting TTSD bbox ({len(records)} taxlots, centroids X_COORD/Y_COORD EPSG:2913)",
            )
        )
    else:
        records = json.loads((gis_dir / "metro_rlis_taxlots_ttsd_bbox.json").read_text())["records"]

    # 3. Metro RLIS Taxlot Additional Records (condos / HAS_MANY taxlots inside X_COORD/Y_COORD box)
    if not _already_valid(manifest, "gis_metro_rlis_taxlot_additional"):
        xs = [r["X_COORD"] for r in records if r.get("X_COORD") is not None]
        ys = [r["Y_COORD"] for r in records if r.get("Y_COORD") is not None]
        if xs and ys:
            xmin_f, xmax_f = min(xs), max(xs)
            ymin_f, ymax_f = min(ys), max(ys)
            where_xy = (
                f"X_COORD >= {xmin_f} AND X_COORD <= {xmax_f} "
                f"AND Y_COORD >= {ymin_f} AND Y_COORD <= {ymax_f}"
            )
            addl_fields = ",".join(
                [
                    "TLID",
                    "TLID_LONG",
                    "PRIMACCNUM",
                    "ALTACCNUM",
                    "SITEADDR",
                    "SITECITY",
                    "SITEZIP",
                    "BLDGSQFT",
                    "A_T_ACRES",
                    "YEARBUILT",
                    "PROP_CODE",
                    "LANDUSE",
                    "STATECLASS",
                    "TAXCODE",
                    "SALEDATE",
                    "SALEPRICE",
                    "COUNTY",
                    "JURIS_CITY",
                    "X_COORD",
                    "Y_COORD",
                    "LANDVAL",
                    "BLDGVAL",
                    "TOTALVAL",
                    "ASSESSVAL",
                    "PUBLIC_OWN",
                    "OWNERTYPE",
                ]
            )
            addl_records = _query_arcgis_json_by_ids(
                client,
                METRO_TAXLOTS_ADDL_URL,
                where=where_xy,
                out_fields=addl_fields,
                bbox=None,
                return_geometry=False,
                chunk_size=1500,
            )
            results.append(
                _save_json(
                    {
                        "source": METRO_TAXLOTS_ADDL_URL,
                        "where": where_xy,
                        "count": len(addl_records),
                        "records": addl_records,
                    },
                    gis_dir / "metro_rlis_taxlot_additional_ttsd_bbox.json",
                    manifest,
                    "gis_metro_rlis_taxlot_additional",
                    METRO_TAXLOTS_ADDL_URL,
                    "Oregon Metro RLIS",
                    f"Metro RLIS Taxlot Additional Records inside TTSD bbox ({len(addl_records)} records)",
                )
            )

    return results
