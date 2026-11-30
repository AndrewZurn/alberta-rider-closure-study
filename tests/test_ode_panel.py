from __future__ import annotations

from pathlib import Path

import openpyxl
import pandas as pd
import pytest

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, GRADES_K5, PROCESSED_DIR
from ttsd_forecast.parse.ode import (
    OBSERVED_COLUMNS,
    infer_school_year_from_filename,
    list_ode_membership_workbooks,
    parse_all_ode_workbooks,
    parse_enrollment_cell,
)
from ttsd_forecast.reconcile.schools import (
    TTSD_DISTRICT_ID,
    VALID_SCHOOL_CATEGORIES,
    normalize_school,
    reconcile_district_k5,
)


def test_list_ode_membership_workbooks_ignores_essa_and_postsecondary() -> None:
    files = list_ode_membership_workbooks()
    names = [p.name for p in files]
    assert len(files) == 17
    assert all(n.startswith("fallmembershipreport_") for n in names)
    assert not any("ESSA_" in n or "Post-Secondary_" in n for n in names)
    years = [infer_school_year_from_filename(p)[0] for p in files]
    assert years[0] == "2009-10"
    assert years[-1] == "2025-26"


def test_parse_enrollment_cell_never_imputes_suppressed_markers() -> None:
    for marker in ("*", "<10", "< 10", "--", "-", "", None, "N/A"):
        val, supp, raw = parse_enrollment_cell(marker, dash_means_zero=False)
        assert val is None, f"Marker {marker!r} was imputed to {val}"
        assert supp is True

    val_dash, supp_dash, raw_dash = parse_enrollment_cell("-", dash_means_zero=True)
    assert val_dash == 0.0
    assert supp_dash is False
    assert raw_dash == "-"

    val_num, supp_num, raw_num = parse_enrollment_cell(42.0)
    assert val_num == 42.0
    assert supp_num is False
    assert raw_num == "42"


def test_synthetic_workbook_suppression_bounds_and_non_imputation(tmp_path: Path) -> None:
    """Verify suppressed cells (*, <10, -) are preserved as NaN and reconciled within [0, 9] bounds."""
    wb = openpyxl.Workbook()
    dsh = wb.active
    dsh.title = "District 20242025"
    dsh.append(
        [
            "County",
            "District Institution ID",
            "District Name",
            "2023-2024 Total Enrollment",
            "2024-2025 Total Enrollment",
            "2024-25 Kindergarten",
            "2024-25 Grade One",
            "2024-25 Grade Two",
            "2024-25 Grade Three",
            "2024-25 Grade Four",
            "2024-25 Grade Five",
        ]
    )
    # District K..5 sum = 100 + 105 + 100 + 100 + 100 + 100 = 605
    dsh.append(["Washington", 2242, "Tigard-Tualatin SD 23J", 600, 605, 100, 105, 100, 100, 100, 100])

    ssh = wb.create_sheet("School 20242025")
    ssh.append(
        [
            "District Institution ID",
            "District Name",
            "School Institution ID",
            "School Name",
            "2023-2024 Total Enrollment",
            "2024-2025 Total Enrollment",
            "2024-25 Kindergarten",
            "2024-25 Grade One",
            "2024-25 Grade Two",
            "2024-25 Grade Three",
            "2024-25 Grade Four",
            "2024-25 Grade Five",
        ]
    )
    # School 1 contributes 95+100+95+95+95+95 = 575 exact
    ssh.append([2242, "Tigard-Tualatin SD 23J", 4364, "Alberta Rider Elementary School", 570, 575, 95, 100, 95, 95, 95, 95])
    # School 2 has 3 suppressed cells (*=5, <10=5, -=5 -> 15 hidden) + 15 observed (5+5+5) = 30; 575 + 30 = 605.
    ssh.append([2242, "Tigard-Tualatin SD 23J", 1284, "Lifeworks Northwest", 30, 30, "*", "<10", 5, "-", 5, 5])

    fpath = tmp_path / "fallmembershipreport_20242025.xlsx"
    wb.save(fpath)

    obs = parse_all_ode_workbooks(tmp_path)
    lw = obs[obs["canonical_school_name"] == "Lifeworks Northwest"]
    assert lw.loc[lw["grade"] == "K", "suppression_flag"].iloc[0]
    assert pd.isna(lw.loc[lw["grade"] == "K", "enrollment"].iloc[0])
    assert lw.loc[lw["grade"] == "K", "raw_cell_value"].iloc[0] == "*"
    assert lw.loc[lw["grade"] == "1", "raw_cell_value"].iloc[0] == "<10"
    assert lw.loc[lw["grade"] == "3", "raw_cell_value"].iloc[0] == "-"
    # K5_TOTAL for a school with suppressed components must also remain NaN (never imputed)
    assert bool(lw.loc[lw["grade"] == "K5_TOTAL", "suppression_flag"].iloc[0]) is True
    assert pd.isna(lw.loc[lw["grade"] == "K5_TOTAL", "enrollment"].iloc[0])

    rec = reconcile_district_k5(obs)
    assert len(rec) == 1
    row = rec.iloc[0]
    assert row["suppressed_cell_count"] == 3
    assert row["school_sum_k5"] == 590.0  # 575 + (5 + 5 + 5)
    assert row["bound_min_k5"] == 590.0
    assert row["bound_max_k5"] == 590.0 + 27.0
    assert row["ode_district_k5_total"] == 605.0
    assert bool(row["within_suppression_bounds"]) is True
    assert bool(row["exact_match"]) is False

    # If district total violates a grade bound (e.g. Grade 5 = 110 instead of 100), reconciliation flags False.
    obs_bad = obs.copy()
    obs_bad.loc[
        (obs_bad["school_category"] == "district_total") & (obs_bad["grade"] == "5"),
        "enrollment",
    ] = 110.0
    rec_bad = reconcile_district_k5(obs_bad)
    assert bool(rec_bad.iloc[0]["within_suppression_bounds"]) is False


def test_normalize_school_mappings() -> None:
    assert normalize_school("Charles F Tigard Elementary School", "1136") == (
        "Charles F. Tigard",
        "neighborhood_elem",
    )
    assert normalize_school("Durham Center", "2714") == (
        "Creekside Community High",
        "alternative",
    )
    assert normalize_school("Multi-sensory Instruction Teaching Children Hands-On (MITCH)", "3579") == (
        "MITCH Charter",
        "charter",
    )
    assert normalize_school("Tigard-Tualatin Virtual Academy", "5687") == (
        "Tigard-Tualatin Virtual Academy",
        "virtual",
    )
    assert normalize_school("Tigard-Tualatin SD 23J", "2242", is_district_row=False) == (
        "Tigard-Tualatin SD 23J (District Program)",
        "other",
    )
    assert normalize_school("Tigard-Tualatin SD 23J", is_district_row=True) == (
        "Tigard-Tualatin SD 23J",
        "district_total",
    )


def test_processed_observed_enrollment_schema_and_coverage() -> None:
    parquet_path = PROCESSED_DIR / "observed_enrollment.parquet"
    csv_path = PROCESSED_DIR / "observed_enrollment.csv"
    assert parquet_path.exists()
    assert csv_path.exists()

    df_p = pd.read_parquet(parquet_path)
    df_c = pd.read_csv(
        csv_path,
        dtype={"ode_district_id": "string", "ode_school_id": "string", "raw_cell_value": "string"},
    )
    assert list(df_p.columns) == OBSERVED_COLUMNS
    assert list(df_c.columns) == OBSERVED_COLUMNS
    assert len(df_p) == len(df_c) == 2464

    expected_years = [f"{y}-{(y + 1) % 100:02d}" for y in range(2009, 2026)]
    assert sorted(df_p["school_year"].unique()) == sorted(expected_years)
    assert sorted(df_p["fall_year"].unique()) == list(range(2009, 2026))
    assert set(df_p["data_status"].unique()) == {"audited_ode"}
    assert set(df_p["ode_district_id"].unique()) == {TTSD_DISTRICT_ID}
    assert set(df_p["school_category"].unique()).issubset(set(VALID_SCHOOL_CATEGORIES))
    assert set(df_p["grade"].unique()) == {*GRADES_K5, "K5_TOTAL"}

    # All 11 neighborhood elementary schools must appear cleanly.
    elem_names = set(
        df_p.loc[df_p["school_category"] == "neighborhood_elem", "canonical_school_name"].unique()
    )
    assert elem_names == set(CANONICAL_11_SCHOOLS)

    # 2018-19 accounting dashes must be parsed as 0.0 (not imputed, not marked suppressed).
    df_2018 = df_p[df_p["fall_year"] == 2018]
    dash_rows = df_2018[df_2018["raw_cell_value"] == "-"]
    assert len(dash_rows) > 0
    assert (dash_rows["enrollment"] == 0.0).all()
    assert (~dash_rows["suppression_flag"]).all()

    # Check source lineage and K5_TOTAL arithmetic on every school-year.
    assert df_p["source_file"].str.startswith("data/raw/ode/fallmembershipreport_").all()
    assert (df_p["source_row"] >= 2).all()

    piv = df_p.pivot_table(
        index=["fall_year", "school_category", "canonical_school_name"],
        columns="grade",
        values="enrollment",
        aggfunc="first",
    )
    k5_calc = piv[GRADES_K5].sum(axis=1)
    assert (piv["K5_TOTAL"] == k5_calc).all()


def test_spot_checked_ode_values() -> None:
    df = pd.read_parquet(PROCESSED_DIR / "observed_enrollment.parquet")

    def _get(fall_year: int, school: str, grade: str = "K5_TOTAL") -> float:
        sub = df[
            (df["fall_year"] == fall_year)
            & (df["canonical_school_name"] == school)
            & (df["grade"] == grade)
        ]
        assert len(sub) == 1, f"Expected 1 row for {(fall_year, school, grade)}, got {len(sub)}"
        return float(sub["enrollment"].iloc[0])

    # Spot checks directly read from raw ODE fallmembershipreport workbooks.
    assert _get(2014, "Tigard-Tualatin SD 23J") == 5730.0
    assert _get(2021, "Tigard-Tualatin Virtual Academy") == 291.0
    assert _get(2022, "Alberta Rider") == 504.0
    assert _get(2022, "Tigard-Tualatin Virtual Academy") == 0.0
    assert _get(2023, "Alberta Rider") == 387.0
    assert _get(2023, "Art Rutkin") == 109.0
    assert _get(2023, "Tigard-Tualatin SD 23J") == 5129.0
    assert _get(2024, "Art Rutkin") == 131.0
    assert _get(2024, "Durham") == 471.0
    assert _get(2024, "Bridgeport") == 531.0
    assert _get(2024, "Tigard-Tualatin SD 23J") == 5047.0
    assert _get(2025, "Alberta Rider") == 318.0
    assert _get(2025, "Art Rutkin") == 363.0
    assert _get(2025, "Deer Creek") == 399.0
    assert _get(2025, "Mary Woodward") == 310.0
    assert _get(2025, "MITCH Charter") == 217.0
    assert _get(2025, "Lifeworks Northwest") == 9.0
    assert _get(2025, "Tigard-Tualatin SD 23J") == 4821.0


def test_district_k5_reconciliation_all_years_exact() -> None:
    rec_parquet = PROCESSED_DIR / "district_k5_reconciliation.parquet"
    rec_csv = PROCESSED_DIR / "district_k5_reconciliation.csv"
    assert rec_parquet.exists()
    assert rec_csv.exists()

    rec_p = pd.read_parquet(rec_parquet)
    rec_c = pd.read_csv(rec_csv)
    assert len(rec_p) == len(rec_c) == 17
    assert list(rec_p["fall_year"]) == list(range(2009, 2026))
    assert rec_p["within_suppression_bounds"].all()
    assert rec_p["exact_match"].all()
    assert (rec_p["suppressed_cell_count"] == 0).all()
    assert (rec_p["diff_from_district_total"] == 0.0).all()

    calc_sum = (
        rec_p["neighborhood_11_sum"]
        + rec_p["charter_k5"]
        + rec_p["virtual_k5"]
        + rec_p["other_k5"]
    )
    assert (calc_sum == rec_p["ode_district_k5_total"]).all()
    assert (
        rec_p.loc[rec_p["fall_year"] <= 2022, "n_neighborhood_schools_reporting"] == 10
    ).all()
    assert (
        rec_p.loc[rec_p["fall_year"] >= 2023, "n_neighborhood_schools_reporting"] == 11
    ).all()
