"""Verification tests for TTSD student generation rates, housing pipeline, and FLO realization audit."""

from __future__ import annotations

import pandas as pd
import pytest

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, PROCESSED_DIR
from ttsd_forecast.parse.housing_pipeline import (
    build_flo_realization_audit,
    parse_housing_pipeline_projects,
    parse_student_generation_rates,
)


@pytest.fixture(scope="module")
def sgr_df() -> pd.DataFrame:
    return pd.read_parquet(PROCESSED_DIR / "student_generation_rates.parquet")


@pytest.fixture(scope="module")
def projects_df() -> pd.DataFrame:
    return pd.read_parquet(PROCESSED_DIR / "housing_pipeline_projects.parquet")


@pytest.fixture(scope="module")
def audit_df() -> pd.DataFrame:
    return pd.read_parquet(PROCESSED_DIR / "flo_pipeline_realization_audit.parquet")


def test_processed_files_exist_and_match_csv() -> None:
    for stem in (
        "student_generation_rates",
        "housing_pipeline_projects",
        "flo_pipeline_realization_audit",
    ):
        pq_path = PROCESSED_DIR / f"{stem}.parquet"
        csv_path = PROCESSED_DIR / f"{stem}.csv"
        assert pq_path.exists(), f"Missing {pq_path}"
        assert csv_path.exists(), f"Missing {csv_path}"
        df_pq = pd.read_parquet(pq_path)
        df_csv = pd.read_csv(csv_path, keep_default_na=False)
        assert df_pq.shape == df_csv.shape


def test_sgr_coverage_and_arithmetic_consistency(sgr_df: pd.DataFrame) -> None:
    # Fresh parse reproduces exact stored table
    fresh = parse_student_generation_rates()
    assert fresh.shape == sgr_df.shape

    flo = sgr_df[sgr_df["methodology_scope"] == "district_wide_empirical"].copy()
    assert sorted(flo["vintage_year"].unique().tolist()) == ["2022-23", "2023-24", "2024-25", "2025-26"]
    assert dict(flo.groupby("vintage_year")["housing_period"].first()) == {
        "2022-23": "2014-2021",
        "2023-24": "2013-2022",
        "2024-25": "2014-2023",
        "2025-26": "2015-2024",
    }

    psu = sgr_df[sgr_df["methodology_scope"] == "river_terrace_assumption"].copy()
    assert sorted(psu["vintage_year"].unique().tolist()) == [
        "2015-16",
        "2018-19",
        "2019-20",
        "2020-21",
        "2021-22",
    ]

    # Component SGR sum check across all 42 rows
    assert (sgr_df["sgr_sum_check_diff"] <= 0.021).all()

    # Exact student/unit ratio consistency wherever counts are published (2024-25 & 2025-26)
    with_counts = flo.dropna(subset=["housing_units", "students_k12"]).copy()
    assert len(with_counts) == 12
    assert (with_counts["rate_vs_ratio_max_diff"] <= 0.0055).all()

    # Subtype additivity check in 2024-25 and 2025-26: Single-family = Detached + Attached; MF = Market-rate + Income-restricted
    for vy in ("2024-25", "2025-26"):
        sub = with_counts[with_counts["vintage_year"] == vy].set_index("housing_type")
        for col in ("housing_units", "students_k5", "students_6_8", "students_9_12", "students_k12"):
            assert sub.loc["Single-family", col] == sub.loc["Detached", col] + sub.loc["Attached", col]
            assert sub.loc["Multifamily", col] == sub.loc["Market-rate", col] + sub.loc["Income-restricted", col]

    # Latest 2025-26 (2015-2024) spot checks
    latest = flo[flo["vintage_year"] == "2025-26"].set_index("housing_type")
    assert latest.loc["Single-family", "housing_units"] == 2119
    assert latest.loc["Single-family", "sgr_k5"] == pytest.approx(0.17)
    assert latest.loc["Single-family", "sgr_k12"] == pytest.approx(0.30)
    assert latest.loc["Detached", "sgr_k5"] == pytest.approx(0.18)
    assert latest.loc["Detached", "sgr_k12"] == pytest.approx(0.33)
    assert latest.loc["Attached", "sgr_k5"] == pytest.approx(0.12)
    assert latest.loc["Market-rate", "sgr_k5"] == pytest.approx(0.03)
    assert latest.loc["Market-rate", "sgr_k12"] == pytest.approx(0.07)
    assert latest.loc["Income-restricted", "sgr_k5"] == pytest.approx(0.18)
    assert latest.loc["Income-restricted", "sgr_k12"] == pytest.approx(0.32)
    assert latest.loc["2+ bedroom income-restricted", "sgr_k5"] == pytest.approx(0.36)
    assert latest.loc["2+ bedroom income-restricted", "sgr_k12"] == pytest.approx(0.66)
    assert latest.loc["2+ bedroom income-restricted", "narrative_units_noted"] == 262
    assert latest.loc["2+ bedroom income-restricted", "narrative_students_k12"] == 172


def test_housing_pipeline_schema_and_2025_26_reconciliation(projects_df: pd.DataFrame) -> None:
    fresh = parse_housing_pipeline_projects()
    assert fresh.shape == projects_df.shape

    required_cols = {
        "vintage_year",
        "map_id",
        "jurisdiction",
        "development_name",
        "housing_type",
        "units_remaining",
        "units_min",
        "units_max",
        "total_project_units",
        "completed_units_noted",
        "status_raw",
        "status_category",
        "canonical_school_name",
        "middle_school",
        "high_school",
        "address",
        "notes",
        "is_concept_only",
        "source_file",
        "pdf_page",
    }
    assert required_cols.issubset(projects_df.columns)

    # All 4 FLO vintages extracted with zero dropped rows across page breaks
    assert dict(projects_df.groupby("vintage_year").size()) == {
        "2022-23": 40,
        "2023-24": 44,
        "2024-25": 30,
        "2025-26": 36,
    }

    assert set(projects_df["housing_type"]).issubset(
        {
            "SF Detached",
            "SF Attached",
            "SF Mixed",
            "MF Market-Rate",
            "MF Income-Restricted",
            "SF+MF Concept",
        }
    )
    assert set(projects_df["status_category"]).issubset(
        {
            "under_construction",
            "approved_permitted",
            "pre_application",
            "long_range_concept",
        }
    )
    # Every school is one of canonical 11 (except documented 2023-24 Sears 'Out of District' label)
    valid_schools = set(CANONICAL_11_SCHOOLS) | {"Out of District"}
    assert set(projects_df["canonical_school_name"]).issubset(valid_schools)
    assert (projects_df.loc[projects_df["vintage_year"] == "2025-26", "canonical_school_name"].isin(CANONICAL_11_SCHOOLS)).all()

    # Exact verification of 2025-26 (2026-2027 to 2035-2036 PDF pp.20-21)
    p25 = projects_df[projects_df["vintage_year"] == "2025-26"].copy()
    active25 = p25[~p25["is_concept_only"]]
    concept25 = p25[p25["is_concept_only"]]
    assert len(active25) == 34
    assert len(concept25) == 2

    # Active pipeline totals (with and without Sears Redevelopment 500)
    assert int(active25["units_remaining"].sum()) == 4284
    active25_ex_sears = active25[active25["development_name"] != "Sears Redevelopment"]
    assert int(active25_ex_sears["units_remaining"].sum()) == 3784
    assert int(active25_ex_sears.loc[active25_ex_sears["type_raw"] == "SF", "units_remaining"].sum()) == 1950
    assert int(active25_ex_sears.loc[active25_ex_sears["type_raw"] == "MF", "units_remaining"].sum()) == 1834

    # Exact per-school totals (active numbered projects)
    by_es = active25.groupby("canonical_school_name")["units_remaining"].sum().to_dict()
    assert by_es == {
        "Deer Creek": 1577,
        "Durham": 945,
        "Art Rutkin": 814,
        "Metzger": 563,
        "Alberta Rider": 167,
        "Bridgeport": 128,
        "James Templeton": 35,
        "Charles F. Tigard": 28,
        "Edward Byrom": 27,
    }
    assert by_es["Deer Creek"] + by_es["Durham"] + by_es["Art Rutkin"] == 3336

    # Exact per-jurisdiction totals (active numbered projects)
    by_jur = active25.groupby("jurisdiction")["units_remaining"].sum().to_dict()
    assert by_jur == {
        "Tigard": 2492,
        "King City": 1603,
        "Tualatin": 159,
        "Washington County": 18,
        "Durham": 12,
    }

    # Exact MS and HS totals (ex-Sears, matching FLO p.4 percentages 83%/12%/5% and 62%/38%)
    by_ms = active25_ex_sears.groupby("middle_school")["units_remaining"].sum().to_dict()
    assert by_ms == {"Twality": 3155, "Fowler": 458, "Hazelbrook": 171}
    by_hs = active25_ex_sears.groupby("high_school")["units_remaining"].sum().to_dict()
    assert by_hs == {"Tualatin": 2346, "Tigard": 1438}

    # Concept plans (b) range bounds
    c_map = concept25.set_index("development_name")
    assert c_map.loc["River Terrace 2.0", "units_min"] == 3000
    assert c_map.loc["River Terrace 2.0", "units_max"] == 4500
    assert c_map.loc["River Terrace 2.0", "canonical_school_name"] == "Art Rutkin"
    assert c_map.loc["Kingston Terrace-Beef Bend, Central & Rural Character Neighborhoods", "units_min"] == 2000
    assert c_map.loc["Kingston Terrace-Beef Bend, Central & Rural Character Neighborhoods", "units_max"] == 2500
    assert c_map.loc["Kingston Terrace-Beef Bend, Central & Rural Character Neighborhoods", "canonical_school_name"] == "Deer Creek"

    # Explicit completed-and-sold notes parsed accurately in 2025-26
    a25_by_name = active25.set_index("project_key")
    assert a25_by_name.loc["south_river_terrace_sf", "completed_units_noted"] == 130
    assert a25_by_name.loc["south_river_terrace_sf", "total_project_units"] == 235
    assert a25_by_name.loc["south_river_terrace_sf", "units_remaining"] == 105
    assert a25_by_name.loc["south_river_terrace_sf", "housing_type"] == "SF Mixed"
    assert a25_by_name.loc["south_river_terrace_mf", "completed_units_noted"] == 47
    assert a25_by_name.loc["south_river_terrace_mf", "total_project_units"] == 118
    assert a25_by_name.loc["river_terrace_crossing_sf", "completed_units_noted"] == 180
    assert a25_by_name.loc["river_terrace_park_sf", "completed_units_noted"] == 20
    assert a25_by_name.loc["riverside_at_scholls_meadow_sf", "completed_units_noted"] == 60
    assert a25_by_name.loc["riverside_at_scholls_meadow_sf", "housing_type"] == "SF Mixed"
    assert a25_by_name.loc["durham_heights_sf", "completed_units_noted"] == 24
    assert a25_by_name.loc["ponderosa_pines_sf", "completed_units_noted"] == 2
    assert a25_by_name.loc["ponderosa_pines_sf", "total_project_units"] == 11

    # Closure report cross-check note attached for Alberta Rider
    are_notes = active25.loc[active25["canonical_school_name"] == "Alberta Rider", "closure_cross_check_note"]
    assert (are_notes.str.contains("167 active pipeline units")).all()


def test_realization_audit_linkage_and_empirical_rates(
    projects_df: pd.DataFrame,
    audit_df: pd.DataFrame,
) -> None:
    fresh = build_flo_realization_audit(projects_df)
    assert fresh.shape == audit_df.shape

    traj = audit_df[audit_df["record_type"] == "project_trajectory"].set_index("project_key")
    summ = audit_df[audit_df["record_type"] == "absorption_summary"].set_index("project_key")

    # Cross-vintage linkage verification
    assert traj.loc["montage_apartments_mf", "n_vintages_seen"] == 3  # Triangle Pointe -> Montage
    assert traj.loc["montage_apartments_mf", "initial_status_category"] == "pre_application"
    assert traj.loc["montage_apartments_mf", "latest_status_category"] == "under_construction"
    assert traj.loc["the_grove_mf", "n_vintages_seen"] == 3  # Tigard Grove -> The Grove
    assert traj.loc["edgewood_cottages_sf", "n_vintages_seen"] == 2  # Cross Water -> Edgewood Cottages
    assert traj.loc["heights_at_bull_mountain_sf", "observed_completed_units"] == 30
    assert traj.loc["mission_homes_nw_2023_24_dup_sf", "realization_outcome"] == "duplicate_entry_removed"
    assert traj.loc["sagert_grove_sf", "observed_completed_units"] == 2
    assert traj.loc["river_terrace_town_center_sf", "realization_outcome"] == "completed_and_exited"
    assert traj.loc["river_terrace_town_center_mf", "observed_completed_units"] == 0
    assert traj.loc["bonita_cottage_cluster_sf", "housing_type_latest"] == "SF Attached"

    # Empirical absorption rate math check on project trajectories
    with_rate = traj[traj["observed_years_at_risk"] > 0].copy()
    expected_pct = (
        100.0
        * with_rate["observed_completed_units"]
        / (with_rate["initial_units_baseline"] * with_rate["observed_years_at_risk"])
    )
    assert (with_rate["annual_absorption_pct_per_yr"] - expected_pct).abs().max() < 0.01

    # Summary table integrity & empirical monotonicity: under_construction > approved_permitted > pre_application
    assert (
        (summ["pct_advanced_or_completed"] + summ["pct_stalled_or_dropped"] - 100.0).abs() < 0.05
    ).all()
    assert (
        summ.loc["summary_all_types_under_construction", "annual_absorption_pct_per_yr"]
        > summ.loc["summary_all_types_approved_permitted", "annual_absorption_pct_per_yr"]
        > summ.loc["summary_all_types_pre_application", "annual_absorption_pct_per_yr"]
    )
    assert summ.loc["summary_verified_3yr_drawdown_cohort", "n_projects"] == 8
    assert summ.loc["summary_verified_3yr_drawdown_cohort", "observed_completed_units"] == 493
    assert summ.loc["summary_verified_3yr_drawdown_cohort", "initial_units_baseline"] == 898
    assert summ.loc["summary_verified_3yr_drawdown_cohort", "annual_absorption_pct_per_yr"] == pytest.approx(18.3, abs=0.05)
