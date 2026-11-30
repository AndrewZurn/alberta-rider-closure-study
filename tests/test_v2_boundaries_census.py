from __future__ import annotations

import json
import math

import geopandas as gpd
import pandas as pd
from shapely.ops import unary_union

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, PROCESSED_DIR
from ttsd_forecast.spatial.boundaries import (
    METRO_DISTRICT_PATH,
    NCES_SCHOOL_NAME_MAP,
    NCES_SCHOOLS_PATH,
    build_attendance_boundaries,
)
from ttsd_forecast.spatial.census_crosswalk import (
    DHC_USAGE_NOTE,
    KEY_RELIABILITY_METRICS,
    OREGON_2020_DHC_POP,
    TTSD_ACS_GEOID,
    TTSD_BENCHMARK_LABEL,
    Z_90,
    build_census_crosswalk_and_profiles,
    load_dhc_2020_data,
)


def test_attendance_boundaries_georef_and_partition() -> None:
    geojson_path = PROCESSED_DIR / "attendance_boundaries_2026_27.geojson"
    parquet_path = PROCESSED_DIR / "attendance_boundaries_2026_27.parquet"
    qc_path = PROCESSED_DIR / "boundary_georef_qc.json"

    assert geojson_path.exists()
    assert parquet_path.exists()
    assert qc_path.exists()

    gdf_gj = gpd.read_file(geojson_path)
    gdf_pq = gpd.read_parquet(parquet_path)
    qc = json.loads(qc_path.read_text(encoding="utf-8"))

    assert sorted(gdf_gj["canonical_school_name"].tolist()) == sorted(CANONICAL_11_SCHOOLS)
    assert sorted(gdf_pq["canonical_school_name"].tolist()) == sorted(CANONICAL_11_SCHOOLS)
    assert gdf_gj.crs is not None and gdf_gj.crs.to_epsg() == 4326
    assert gdf_pq.crs is not None and gdf_pq.crs.to_epsg() == 4326
    assert gdf_gj.geometry.is_valid.all()
    assert not gdf_gj.geometry.is_empty.any()

    # Re-plan threshold checks: RMSE < 250m (target < 100m), area discrepancy within bounds
    rmse_m = qc["georeferencing"]["control_point_rmse_m"]
    assert rmse_m < 100.0, f"Expected RMSE < 100m target, got {rmse_m}"
    assert abs(qc["area_reconciliation"]["pre_clip_discrepancy_vs_metro_pct"]) <= 3.0
    assert abs(qc["area_reconciliation"]["post_clip_discrepancy_vs_metro_pct"]) < 1e-4

    # Partition completeness & zero overlap in EPSG:2913
    gdf_2913 = gdf_gj.to_crs(epsg=2913)
    metro_2913 = gpd.read_file(METRO_DISTRICT_PATH).to_crs(epsg=2913).geometry.union_all()
    sum_area = float(gdf_2913.geometry.area.sum())
    union_geom = unary_union(gdf_2913.geometry.tolist())
    assert abs(sum_area - metro_2913.area) / metro_2913.area < 1e-6
    assert abs(union_geom.area - sum_area) * 0.09290304 < 1.0  # < 1 sq m overlap
    assert metro_2913.difference(union_geom).area * 0.09290304 < 1.0  # < 1 sq m gap

    # All 11 NCES school points strictly inside matching polygon
    nces_2913 = gpd.read_file(NCES_SCHOOLS_PATH).to_crs(epsg=2913)
    poly_by_school = gdf_2913.set_index("canonical_school_name")["geometry"].to_dict()
    for school, nces_name in NCES_SCHOOL_NAME_MAP.items():
        pt = nces_2913.loc[nces_2913["NAME"] == nces_name, "geometry"].iloc[0]
        assert poly_by_school[school].contains(pt), f"{school} point outside its boundary"

    # Symmetric adjacency neighbor graph in QC JSON
    adj = {r["canonical_school_name"]: set(r["adjacent_schools"]) for r in qc["schools"]}
    for s, nbrs in adj.items():
        assert s not in nbrs
        for nb in nbrs:
            assert s in adj[nb], f"Asymmetric adjacency between {s} and {nb}"


def test_dhc_2020_oregon_state_sum_and_crosswalk() -> None:
    cw_pq_path = PROCESSED_DIR / "block_to_school_crosswalk.parquet"
    cw_csv_path = PROCESSED_DIR / "block_to_school_crosswalk.csv"
    assert cw_pq_path.exists()
    assert cw_csv_path.exists()

    cw_pq = pd.read_parquet(cw_pq_path)
    cw_csv = pd.read_csv(
        cw_csv_path,
        dtype={"block_geoid": str, "bg_geoid": str, "tract_geoid": str},
    )
    assert len(cw_pq) == len(cw_csv) > 1000
    assert sorted(cw_pq["canonical_school_name"].unique().tolist()) == sorted(CANONICAL_11_SCHOOLS)

    required_cols = {
        "block_geoid",
        "bg_geoid",
        "tract_geoid",
        "canonical_school_name",
        "area_weight",
        "boundary_edge_flag",
        "dhc_2020_pop",
        "dhc_2020_age_0_4",
        "dhc_2020_age_5_9",
        "dhc_2020_age_10_14",
        "dhc_2020_age_0_17",
        "dhc_2020_usage_note",
    }
    assert required_cols.issubset(cw_pq.columns)
    assert (cw_pq["area_weight"] > 0.0).all()
    assert (cw_pq["area_weight"] <= 1.0001).all()
    assert cw_pq.groupby("block_geoid")["area_weight"].sum().max() <= 1.0001
    assert cw_pq["boundary_edge_flag"].any()
    # Every internal split block must carry boundary_edge_flag == True
    assert cw_pq.loc[cw_pq["is_split_internal_block"], "boundary_edge_flag"].all()
    assert (cw_pq["dhc_2020_usage_note"] == DHC_USAGE_NOTE).all()

    # Verify exact Oregon DHC state total (4,237,256) and TTSD (87,667)
    dhc = load_dhc_2020_data(
        block_geoids=set(cw_pq["block_geoid"].astype(str)),
        bg_geoids=set(cw_pq["bg_geoid"].astype(str)),
        tract_geoids=set(cw_pq["tract_geoid"].astype(str)),
    )
    assert dhc["oregon_state_pop"] == OREGON_2020_DHC_POP
    assert dhc["oregon_blocks_pop_sum"] == OREGON_2020_DHC_POP
    assert dhc["ttsd_p12"]["dhc_2020_pop"] == 87_667


def test_census_school_profiles_acs_moe_and_benchmark() -> None:
    prof_pq_path = PROCESSED_DIR / "census_school_profiles.parquet"
    prof_csv_path = PROCESSED_DIR / "census_school_profiles.csv"
    assert prof_pq_path.exists()
    assert prof_csv_path.exists()

    prof_pq = pd.read_parquet(prof_pq_path)
    prof_csv = pd.read_csv(prof_csv_path)
    assert len(prof_pq) == len(prof_csv) == 12

    schools_only = prof_pq[prof_pq["row_type"] == "school"]
    bench = prof_pq[prof_pq["row_type"] == "district_acs_benchmark"]
    assert len(schools_only) == 11
    assert len(bench) == 1
    assert sorted(schools_only["canonical_school_name"].tolist()) == sorted(CANONICAL_11_SCHOOLS)
    assert bench.iloc[0]["canonical_school_name"] == TTSD_BENCHMARK_LABEL
    assert bench.iloc[0]["geo_id"] == TTSD_ACS_GEOID

    # Official TTSD 2024 ACS 5-Year benchmark spot checks
    assert bench.iloc[0]["acs_pop_total_est"] == 85054.0
    assert bench.iloc[0]["acs_pop_total_moe"] == 1602.0
    assert bench.iloc[0]["dhc_2020_pop"] == 87667.0

    # Tract fallback resolved all suppressed BG medians (0 NaNs, all finite positive medians)
    for col in ("acs_median_home_value_est", "acs_median_hh_income_est"):
        assert prof_pq[col].notna().all()
        assert (prof_pq[col] > 0.0).all()

    # Analytical CV = (MOE / 1.645) / Est * 100 and low-reliability flag consistency
    for _, row in prof_pq.iterrows():
        low_metrics: list[str] = []
        for m in KEY_RELIABILITY_METRICS:
            est = float(row[f"{m}_est"])
            moe = float(row[f"{m}_moe"])
            cv = float(row[f"{m}_cv_pct"])
            expected_cv = 100.0 * (moe / Z_90) / est
            assert math.isclose(cv, expected_cv, rel_tol=0.01, abs_tol=0.05), f"{row['canonical_school_name']} {m}"
            expected_low = cv > 30.0
            assert bool(row[f"{m}_low_rel"]) == expected_low
            if expected_low:
                low_metrics.append(m)
        assert bool(row["low_reliability_cv_gt_30pct"]) == (len(low_metrics) > 0)

    # Edge sensitivity computed for all 11 schools
    assert (schools_only["boundary_edge_sensitivity"] > 0.0).all()

    # Alberta Rider structural demographic checks (oldest householder profile, lowest share HH w/ kids)
    ar = schools_only.loc[schools_only["canonical_school_name"] == "Alberta Rider"].iloc[0]
    assert ar["acs_pct_hhldr_65_plus_est"] > 40.0
    assert ar["acs_pct_hh_with_kids_u18_est"] < 25.0


def test_spatial_pipeline_idempotent_in_memory() -> None:
    georef_res = build_attendance_boundaries(write_outputs=False)
    assert len(georef_res.gdf_4326) == 11
    cw_df, prof_df = build_census_crosswalk_and_profiles(write_outputs=False)
    assert len(prof_df) == 12
    assert len(cw_df) > 1000
