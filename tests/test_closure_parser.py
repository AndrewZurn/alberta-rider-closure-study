from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, PROCESSED_DIR
from ttsd_forecast.parse.closure_report import (
    extract_closure_report_claims,
    normalize_school_name,
    parse_closure_proposal_mapping,
    parse_prelim_2026_27_enrollment,
    parse_school_capacities,
    run_all,
)


def test_normalize_school_name_variants() -> None:
    assert normalize_school_name("Albert Rider") == "Alberta Rider"
    assert normalize_school_name("Byrom") == "Edward Byrom"
    assert normalize_school_name("C.F.Tigard ES") == "Charles F. Tigard"
    assert normalize_school_name("CFT") == "Charles F. Tigard"
    assert normalize_school_name("Templeton") == "James Templeton"
    assert normalize_school_name("Woodward") == "Mary Woodward"
    assert normalize_school_name("Tualatin Elementary") == "Tualatin"
    assert normalize_school_name("Bridgeport**") == "Bridgeport"
    with pytest.raises(ValueError, match="Unrecognized elementary school name"):
        normalize_school_name("MITCH Charter")


def test_prelim_2026_27_enrollment_schema_and_totals() -> None:
    df = parse_prelim_2026_27_enrollment()

    elem = df[df["school_category"] == "neighborhood_elem"].copy()
    assert len(elem) == 11
    assert sorted(elem["canonical_school_name"].tolist()) == sorted(CANONICAL_11_SCHOOLS)
    assert (elem["school_year"] == "2026-27").all()
    assert (elem["fall_year"] == 2026).all()
    assert (elem["data_status"] == "preliminary_district_reported").all()
    assert (elem["grade"] == "K5_TOTAL").all()
    assert (~elem["grade_level_reported"]).all()
    assert (elem["source_file"] == "ClosureBoundaryReport11526.pdf").all()
    assert (elem["pdf_page"] == 8).all()

    by_school = elem.set_index("canonical_school_name")
    assert by_school.loc["Alberta Rider", "enrollment"] == 290
    assert by_school.loc["Art Rutkin", "enrollment"] == 419
    assert by_school.loc["Bridgeport", "enrollment"] == 476
    assert by_school.loc["Bridgeport", "twi_enrollment"] == 269
    assert by_school.loc["Bridgeport", "english_strand_enrollment"] == 207
    assert by_school.loc["Edward Byrom", "enrollment"] == 318
    assert by_school.loc["Charles F. Tigard", "enrollment"] == 427
    assert by_school.loc["Deer Creek", "enrollment"] == 332
    assert by_school.loc["Durham", "enrollment"] == 424
    assert by_school.loc["Mary Woodward", "enrollment"] == 285
    assert by_school.loc["Metzger", "enrollment"] == 519
    assert by_school.loc["Metzger", "twi_enrollment"] == 262
    assert by_school.loc["Metzger", "english_strand_enrollment"] == 257
    assert by_school.loc["James Templeton", "enrollment"] == 485
    assert by_school.loc["Tualatin", "enrollment"] == 363
    assert int(elem["enrollment"].sum()) == 4338

    totals = df[df["school_category"] == "district_grade_group_total"].set_index("grade")
    assert totals.loc["K5_TOTAL", "enrollment"] == 4343
    assert totals.loc["6_8_TOTAL", "enrollment"] == 2525
    assert totals.loc["9_12_TOTAL", "enrollment"] == 3579
    assert totals.loc["K12_TOTAL", "enrollment"] == 10447


def test_school_capacities_reconciles_closure_and_lrfp() -> None:
    df = parse_school_capacities()
    assert len(df) == 11
    assert sorted(df["canonical_school_name"].tolist()) == sorted(CANONICAL_11_SCHOOLS)

    assert int(df["closure_functional_capacity"].sum()) == 5850
    assert int(df["closure_nov_2026_enrollment"].sum()) == 4338
    assert int(df["closure_headroom"].sum()) == 1512
    assert int(df["lrfp_2024_main_building_capacity"].sum()) == 6425
    assert int(df["lrfp_2024_portable_capacity"].sum()) == 400
    assert int(df["lrfp_2024_capacity_with_portables"].sum()) == 6825
    assert int(df["design_capacity_excl_portables"].sum()) == 6750

    for _, row in df.iterrows():
        room_sum = (
            row["lrfp_2024_k5_classrooms"]
            + row["lrfp_2024_sped_classrooms"]
            + row["lrfp_2024_title1_resource_classrooms"]
            + row["lrfp_2024_prek_classrooms_setaside"]
        )
        assert room_sum == row["lrfp_2024_total_building_classrooms"]
        assert row["lrfp_2024_k5_classrooms"] * 25 == row["lrfp_2024_main_building_capacity"]
        assert (
            row["capacity_diff_closure_minus_lrfp"]
            == row["closure_functional_capacity"] - row["lrfp_2024_main_building_capacity"]
        )
        assert (
            abs(row["closure_reported_utilization_pct"] - row["closure_computed_utilization_pct"])
            <= 0.55
        )
        assert row["discrepancy_explanation"]
        assert row["ed_adequacy_building_notes"]
        assert row["source_file"]
        assert row["pdf_page"]
        assert row["table_ref"]

    by_school = df.set_index("canonical_school_name")
    assert by_school.loc["Alberta Rider", "closure_functional_capacity"] == 500
    assert by_school.loc["Alberta Rider", "closure_reported_utilization_pct"] == 58.0
    assert by_school.loc["Alberta Rider", "lrfp_2024_main_building_capacity"] == 575
    assert by_school.loc["Alberta Rider", "capacity_diff_closure_minus_lrfp"] == -75
    assert by_school.loc["Art Rutkin", "closure_functional_capacity"] == 625
    assert by_school.loc["Art Rutkin", "lrfp_2024_main_building_capacity"] == 600
    assert by_school.loc["Art Rutkin", "capacity_diff_closure_minus_lrfp"] == 25
    assert by_school.loc["Bridgeport", "closure_reported_utilization_pct"] == 106.0
    assert by_school.loc["Edward Byrom", "lrfp_2024_portable_classrooms"] == 4


def test_closure_proposal_mapping_timeline_and_splits() -> None:
    df = parse_closure_proposal_mapping()

    reassignments = df[df["record_type"] == "boundary_reassignment"].copy()
    assert len(reassignments) == 9
    assert sorted(reassignments["boundary_change_num"].dropna().astype(int).tolist()) == list(
        range(1, 10)
    )
    assert int(reassignments["impacted_students_headcount"].sum()) == 502

    are_splits = reassignments[reassignments["sending_school"] == "Alberta Rider"].set_index(
        "receiving_school"
    )
    assert set(are_splits.index) == {"Art Rutkin", "Deer Creek"}
    assert are_splits.loc["Art Rutkin", "impacted_students_headcount"] == 53
    assert are_splits.loc["Deer Creek", "impacted_students_headcount"] == 101
    assert bool(are_splits["split_pct_unspecified"].all())
    assert are_splits["split_pct_reported"].isna().all()
    assert are_splits.loc["Art Rutkin", "implied_share_of_reported_movers_pct"] == pytest.approx(
        34.42, abs=0.01
    )
    assert are_splits.loc["Deer Creek", "implied_share_of_reported_movers_pct"] == pytest.approx(
        65.58, abs=0.01
    )

    milestones = df[df["record_type"] == "closure_timeline_milestone"]
    assert len(milestones) == 2
    assert milestones["effective_2027_28_rule"].str.contains("2027-28 Kindergarten Redirect").any()
    assert milestones["effective_2028_29_rule"].str.contains("2028-29 Full Closure").any()

    swings = df[df["record_type"] == "swing_site_use"].set_index("sending_school")
    assert set(swings.index) == {"Durham", "Bridgeport"}
    assert "2028-29 Durham Swing Space" in swings.loc["Durham", "effective_2028_29_rule"]
    assert "2029-30 Bridgeport Swing Space" in swings.loc["Bridgeport", "effective_2029_30_rule"]


def test_closure_report_claims_and_run_all_outputs() -> None:
    payload = extract_closure_report_claims()
    assert payload["primary_source_file"] == "ClosureBoundaryReport11526.pdf"
    assert payload["total_pdf_pages"] == 62
    claims = {c["claim_id"]: c for c in payload["claims"]}
    assert len(claims) >= 15
    assert all(c["verified_in_pdf"] for c in claims.values())
    assert all(1 <= c["pdf_page"] <= 62 for c in claims.values())

    assert claims["enr_03_2019_to_2025_demographer_k5_drop"]["metrics"]["k5_drop"] == -876
    assert claims["enr_03_2019_to_2025_demographer_k5_drop"]["metrics"]["k5_drop_pct"] == -16.0
    assert claims["birth_01_ttsd_resident_birth_decline"]["metrics"]["births_2013_14"] == 1114
    assert claims["birth_01_ttsd_resident_birth_decline"]["metrics"]["births_2022_23_low"] == 849
    assert claims["cap_02_nov_2026_11_schools_table"]["metrics"]["alberta_rider"]["nov_2026_enrollment"] == 290
    assert claims["cap_02_nov_2026_11_schools_table"]["metrics"]["alberta_rider"]["utilization_pct"] == 58.0
    assert claims["map_01_reassignment_headcounts_and_headroom"]["metrics"]["art_rutkin_nov2026_headroom"] == 206
    assert claims["map_01_reassignment_headcounts_and_headroom"]["metrics"]["deer_creek_nov2026_headroom"] == 193
    assert claims["fin_01_annual_closure_savings"]["metrics"]["total_estimated_savings_usd"] == 1094975
    assert claims["fin_02_swing_site_bond_savings"]["metrics"]["bond_savings_approx_usd"] == 2500000
    assert claims["class_01_split_grade_and_class_size_qualitative"]["metrics"][
        "numeric_class_size_reported_in_closure_report"
    ] is False

    outputs = run_all(output_dir=PROCESSED_DIR)
    for stem in ("prelim_2026_27_enrollment", "school_capacities", "closure_proposal_mapping"):
        pq_path = outputs[f"{stem}_parquet"]
        csv_path = outputs[f"{stem}_csv"]
        assert pq_path.exists()
        assert csv_path.exists()
        df_pq = pd.read_parquet(pq_path)
        df_csv = pd.read_csv(csv_path)
        assert len(df_pq) == len(df_csv)
        assert list(df_pq.columns) == list(df_csv.columns)

    claims_json_path = outputs["closure_report_claims_json"]
    assert claims_json_path.exists()
    loaded = json.loads(claims_json_path.read_text(encoding="utf-8"))
    assert len(loaded["claims"]) == len(payload["claims"])
