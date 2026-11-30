from __future__ import annotations

import json
import math
import re

import geopandas as gpd
import pandas as pd
from shapely.ops import unary_union

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, PROCESSED_DIR
from ttsd_forecast.spatial.boundaries import (
    METRO_DISTRICT_PATH,
    NCES_SCHOOL_NAME_MAP,
    NCES_SCHOOLS_PATH,
    SQFT_TO_SQKM,
    SQFT_TO_SQM,
)
from ttsd_forecast.spatial.proposed_boundaries import (
    DEFAULT_QC_OVERLAY_PATH,
    ELEMENTARY_SHIFT_NUMS,
    build_proposed_boundaries_and_audit,
)

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def test_georef_qc_and_png_overlay() -> None:
    qc_path = PROCESSED_DIR / "proposed_boundary_georef_qc.json"
    assert qc_path.exists()
    qc = json.loads(qc_path.read_text(encoding="utf-8"))

    assert qc["elementary_shift_numbers"] == list(ELEMENTARY_SHIFT_NUMS)
    assert qc["shift_5_non_elementary_metadata"]["boundary_change_num"] == 5
    assert "Twality" in qc["shift_5_non_elementary_metadata"]["sending_school"]
    assert "Hazelbrook" in qc["shift_5_non_elementary_metadata"]["receiving_school"]

    for view_name in ("north", "west", "southeast"):
        v = qc["views"][view_name]
        assert v["n_gcps"] >= 6
        assert v["n_icon_gcps"] >= 2
        assert v["n_corner_gcps"] >= 4
        assert v["rmse_m"] < 60.0, f"{view_name} RMSE {v['rmse_m']} m >= 60 m target"
        assert v["rmse_m"] < 100.0
        assert len(v["gcps"]) == v["n_gcps"]
        gcp_types = {g["gcp_type"] for g in v["gcps"]}
        assert "nces_school_icon" in gcp_types
        assert "attendance_boundary_corner" in gcp_types

    assert qc["parcel_audit"]["n_primary_ttsd_taxlots"] == 31_375
    assert qc["parcel_audit"]["n_classified_res_parcels"] == 26_881
    assert qc["parcel_audit"]["n_sfr_parcels"] == 24_562
    assert qc["parcel_audit"]["n_mfr_parcels"] == 2_319
    assert qc["parcel_audit"]["n_king_city_55_plus"] == 924

    assert DEFAULT_QC_OVERLAY_PATH.exists(), f"Missing QC overlay PNG: {DEFAULT_QC_OVERLAY_PATH}"
    raw_png = DEFAULT_QC_OVERLAY_PATH.read_bytes()
    assert raw_png.startswith(PNG_MAGIC)
    assert len(raw_png) > 100_000


def test_shift_polygons_and_exact_partitions() -> None:
    ab_2913 = gpd.read_file(PROCESSED_DIR / "attendance_boundaries_2026_27.geojson").to_crs(epsg=2913)
    ab_polys = ab_2913.set_index("canonical_school_name")["geometry"].to_dict()
    metro_2913 = gpd.read_file(METRO_DISTRICT_PATH).to_crs(epsg=2913).geometry.union_all()
    nces_2913 = gpd.read_file(NCES_SCHOOLS_PATH).to_crs(epsg=2913)

    # 1. All 8 elementary shift polygons
    shifts_path = PROCESSED_DIR / "proposed_shift_polygons_2028_29.geojson"
    assert shifts_path.exists()
    shifts_4326 = gpd.read_file(shifts_path)
    assert sorted(shifts_4326["shift_change_num"].tolist()) == list(ELEMENTARY_SHIFT_NUMS)
    assert shifts_4326.geometry.is_valid.all()
    assert (~shifts_4326.geometry.is_empty).all()

    shifts_2913 = shifts_4326.to_crs(epsg=2913)
    assert shifts_2913.geometry.is_valid.all()
    shift_map = shifts_2913.set_index("shift_change_num")["geometry"].to_dict()

    sum_shift_sqft = sum(g.area for g in shift_map.values())
    union_shift_sqft = unary_union(list(shift_map.values())).area
    assert abs(sum_shift_sqft - union_shift_sqft) * SQFT_TO_SQM < 1.0

    # #1 == Metzger
    assert abs(shift_map[1].area - ab_polys["Metzger"].area) * SQFT_TO_SQKM < 1e-4
    # #3 U #4 == Alberta Rider
    ar_union = unary_union([shift_map[3], shift_map[4]])
    assert shift_map[3].intersection(shift_map[4]).area * SQFT_TO_SQM < 1.0
    assert abs(ar_union.area - ab_polys["Alberta Rider"].area) * SQFT_TO_SQKM < 1e-4
    assert ar_union.symmetric_difference(ab_polys["Alberta Rider"]).area * SQFT_TO_SQKM < 1e-4
    # #7 U #8 == Bridgeport
    bp_union = unary_union([shift_map[7], shift_map[8]])
    assert shift_map[7].intersection(shift_map[8]).area * SQFT_TO_SQM < 1.0
    assert abs(bp_union.area - ab_polys["Bridgeport"].area) * SQFT_TO_SQKM < 1e-4
    assert bp_union.symmetric_difference(ab_polys["Bridgeport"]).area * SQFT_TO_SQKM < 1e-4

    # 2. Option 0 exact partition + TWI-only flags
    opt0_path = PROCESSED_DIR / "proposed_boundaries_option0_2028_29.geojson"
    assert opt0_path.exists()
    opt0_raw = json.loads(opt0_path.read_text(encoding="utf-8"))
    opt0_4326 = gpd.read_file(opt0_path)
    assert opt0_4326.geometry.is_valid.all()
    assert (~opt0_4326.geometry.is_empty).all()
    twi_rows = opt0_4326[opt0_4326["zone_role"] == "twi_only_districtwide"]
    assert sorted(twi_rows["canonical_school_name"].tolist()) == ["Bridgeport", "Metzger"]
    assert twi_rows["twi_only_districtwide"].all()
    assert "Metzger" in opt0_raw["metadata"]["twi_only_districtwide_schools"]
    assert "Bridgeport" in opt0_raw["metadata"]["twi_only_districtwide_schools"]

    opt0_2913 = opt0_4326.to_crs(epsg=2913)
    assert opt0_2913.geometry.is_valid.all()
    opt0_geo = opt0_2913[opt0_2913["is_geographic_partition"]]
    assert len(opt0_geo) == 8
    assert "Alberta Rider" not in opt0_geo["canonical_school_name"].tolist()
    opt0_union = unary_union(opt0_geo.geometry.tolist())
    assert abs(opt0_geo.geometry.area.sum() - opt0_union.area) * SQFT_TO_SQM < 1.0
    assert metro_2913.difference(opt0_union).area * SQFT_TO_SQM < 1.0

    # 3. Option 1 West Redraw exact partition across all 11 schools + scenario_boundary_concept tag
    opt1_path = PROCESSED_DIR / "proposed_boundaries_option1_west_redraw.geojson"
    assert opt1_path.exists()
    opt1_raw = json.loads(opt1_path.read_text(encoding="utf-8"))
    assert opt1_raw["metadata"]["data_status"] == "scenario_boundary_concept"
    opt1_4326 = gpd.read_file(opt1_path)
    assert sorted(opt1_4326["canonical_school_name"].tolist()) == sorted(CANONICAL_11_SCHOOLS)
    assert (opt1_4326["data_status"] == "scenario_boundary_concept").all()
    assert opt1_4326.geometry.is_valid.all()

    opt1_2913 = opt1_4326.to_crs(epsg=2913)
    assert opt1_2913.geometry.is_valid.all()
    opt1_union = unary_union(opt1_2913.geometry.tolist())
    assert abs(opt1_2913.geometry.area.sum() - opt1_union.area) * SQFT_TO_SQM < 1.0
    assert metro_2913.difference(opt1_union).area * SQFT_TO_SQM < 1.0

    opt1_polys = opt1_2913.set_index("canonical_school_name")["geometry"].to_dict()
    for school, nces_name in NCES_SCHOOL_NAME_MAP.items():
        pt = nces_2913.loc[nces_2913["NAME"] == nces_name, "geometry"].iloc[0]
        assert opt1_polys[school].contains(pt), f"{school} point outside Option 1 polygon"


def test_parcel_audit_privacy_and_shifts_summary() -> None:
    # 1. Parcel assignments
    pa_path = PROCESSED_DIR / "v4_parcel_assignments.parquet"
    assert pa_path.exists()
    pa = pd.read_parquet(pa_path)
    expected_cols = [
        "TLID",
        "X_COORD",
        "Y_COORD",
        "parcel_type",
        "JURIS_CITY",
        "is_king_city_55_plus",
        "current_school_2026_27",
        "shift_change_num",
        "option0_school_2028_29",
        "option1_school_2028_29",
    ]
    assert list(pa.columns) == expected_cols
    assert len(pa) == 26_881
    assert int((pa["parcel_type"] == "SFR").sum()) == 24_562
    assert int((pa["parcel_type"] == "MFR").sum()) == 2_319
    assert int(pa["is_king_city_55_plus"].sum()) == 924
    # All 924 King City 55+ core parcels lie in Shift #4 -> Deer Creek in Option 0
    assert (pa.loc[pa["is_king_city_55_plus"], "shift_change_num"] == 4).all()
    assert (pa.loc[pa["is_king_city_55_plus"], "option0_school_2028_29"] == "Deer Creek").all()
    assert pa["option0_school_2028_29"].nunique() == 8
    assert pa["option1_school_2028_29"].nunique() == 11
    # Deer Creek -> AR west redraw moved parcels in Option 1, and AR -> MW moved north strip
    assert int(((pa["current_school_2026_27"] == "Deer Creek") & (pa["option1_school_2028_29"] == "Alberta Rider")).sum()) > 100
    assert int(((pa["current_school_2026_27"] == "Alberta Rider") & (pa["option1_school_2028_29"] == "Mary Woodward")).sum()) > 200

    # 2. Privacy-clean street lookup
    sl_pq_path = PROCESSED_DIR / "v4_street_lookup.parquet"
    sl_csv_path = PROCESSED_DIR / "v4_street_lookup.csv"
    assert sl_pq_path.exists() and sl_csv_path.exists()
    sl_pq = pd.read_parquet(sl_pq_path)
    sl_csv = pd.read_csv(sl_csv_path)
    assert len(sl_pq) == len(sl_csv) > 1000
    assert list(sl_pq.columns) == list(sl_csv.columns)
    assert sl_pq.isna().sum().sum() == 0
    assert int(sl_pq["n_res_parcels"].sum()) == 26_881
    for forbidden in ("SITEADDR", "OWNER1", "OWNER", "TLID", "PRIMACCNUM"):
        assert forbidden not in sl_pq.columns
    assert not sl_pq["normalized_street"].str.match(r"^\s*\d").any()
    assert not sl_pq["normalized_street"].str.contains(r"#|\bAPT\b|\bUNIT\b", regex=True).any()
    assert (sl_pq["centroid_lat"].between(45.30, 45.50)).all()
    assert (sl_pq["centroid_lon"].between(-122.90, -122.65)).all()

    # 3. Shifts summary & DHC conservation
    ss_pq_path = PROCESSED_DIR / "v4_proposed_shifts_summary.parquet"
    ss_csv_path = PROCESSED_DIR / "v4_proposed_shifts_summary.csv"
    assert ss_pq_path.exists() and ss_csv_path.exists()
    ss_pq = pd.read_parquet(ss_pq_path)
    ss_csv = pd.read_csv(ss_csv_path)
    assert len(ss_pq) == len(ss_csv) == 8
    assert list(ss_pq.columns) == list(ss_csv.columns)
    assert ss_pq.isna().sum().sum() == 0
    assert ss_pq["shift_change_num"].tolist() == list(ELEMENTARY_SHIFT_NUMS)

    for _, row in ss_pq.iterrows():
        assert row["n_sfr"] + row["n_mfr"] == row["n_res_parcels"]
        assert row["n_king_city_55_plus"] + row["n_family_eligible_res"] == row["n_res_parcels"]
        assert math.isclose(row["dhc_2020_age_0_9"], row["dhc_2020_age_0_4"] + row["dhc_2020_age_5_9"], abs_tol=0.02)
        assert not re.search(r"^\d", str(row["top_streets"]))

    # Verify DHC conservation against 2026-27 census_school_profiles
    prof = pd.read_parquet(PROCESSED_DIR / "census_school_profiles.parquet").set_index("canonical_school_name")
    ss_idx = ss_pq.set_index("shift_change_num")
    assert math.isclose(ss_idx.loc[1, "dhc_2020_age_0_4"], prof.loc["Metzger", "dhc_2020_age_0_4"], abs_tol=0.1)
    assert math.isclose(
        ss_idx.loc[3, "dhc_2020_age_0_4"] + ss_idx.loc[4, "dhc_2020_age_0_4"],
        prof.loc["Alberta Rider", "dhc_2020_age_0_4"],
        abs_tol=0.1,
    )
    assert math.isclose(
        ss_idx.loc[3, "dhc_2020_age_5_9"] + ss_idx.loc[4, "dhc_2020_age_5_9"],
        prof.loc["Alberta Rider", "dhc_2020_age_5_9"],
        abs_tol=0.1,
    )
    assert math.isclose(
        ss_idx.loc[7, "dhc_2020_age_0_9"] + ss_idx.loc[8, "dhc_2020_age_0_9"],
        prof.loc["Bridgeport", "dhc_2020_age_0_4"] + prof.loc["Bridgeport", "dhc_2020_age_5_9"],
        abs_tol=0.1,
    )


def test_proposed_boundaries_idempotent_in_memory() -> None:
    rebuilt = build_proposed_boundaries_and_audit(write_outputs=False)
    saved_qc = json.loads((PROCESSED_DIR / "proposed_boundary_georef_qc.json").read_text(encoding="utf-8"))
    assert rebuilt.qc == saved_qc
    pd.testing.assert_frame_equal(
        rebuilt.shifts_summary_df,
        pd.read_parquet(PROCESSED_DIR / "v4_proposed_shifts_summary.parquet"),
    )
    disk_sl = pd.read_parquet(PROCESSED_DIR / "v4_street_lookup.parquet")
    base_sl_cols = list(rebuilt.street_lookup_df.columns)
    assert set(base_sl_cols).issubset(disk_sl.columns)
    key_cols = [
        "normalized_street",
        "site_city",
        "current_school_2026_27",
        "shift_change_num",
        "option0_school_2028_29",
        "option1_school_2028_29",
    ]
    pd.testing.assert_frame_equal(
        rebuilt.street_lookup_df.sort_values(key_cols).reset_index(drop=True),
        disk_sl[base_sl_cols].sort_values(key_cols).reset_index(drop=True),
    )
    pd.testing.assert_frame_equal(
        rebuilt.parcel_assignments_df,
        pd.read_parquet(PROCESSED_DIR / "v4_parcel_assignments.parquet"),
    )
