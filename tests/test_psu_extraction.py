"""Verification tests for PSU/FLO forecast PDF extraction and OHA birth parsing."""

from __future__ import annotations

import pandas as pd
import pytest

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, GRADES_K5, PROCESSED_DIR, RAW_DIR
from ttsd_forecast.parse.oha import TTSD_AREA_ZIPS, parse_oha_births

EXPECTED_PDF_VINTAGES = {
    "ttsd_Enrollment_Forecast_2016-2017_to_2025-2026.pdf": ("2015-16", 2015, "PSU Population Research Center"),
    "ttsd_Enrollment_Forecast_2017-2018_to_2026-2027.pdf": ("2016-17", 2016, "PSU Population Research Center"),
    "ttsd_Enrollment_Forecast_2018-2019_to_2027-2028.pdf": ("2017-18", 2017, "PSU Population Research Center"),
    "ttsd_Enrollment_Forecast_2018-2019_to_2027-2028_Spring_Update.pdf": (
        "2017-18_Spring_Update",
        2017,
        "PSU Population Research Center",
    ),
    "ttsd_Enrollment_Forecast_2019-2020_to_2028-2029.pdf": ("2018-19", 2018, "PSU Population Research Center"),
    "ttsd_Enrollment_Forecast_2020-2021_to_2029-2030.pdf": ("2019-20", 2019, "PSU Population Research Center"),
    "ttsd_Enrollment_Forecast_2021-2022_to_2030-2031.pdf": ("2020-21", 2020, "PSU Population Research Center"),
    "ttsd_Enrollment_Forecast_2022-2023_to_2031-2032.pdf": ("2021-22", 2021, "PSU Population Research Center"),
    "ttsd_Enrollment_Forecast_2023-2024_to_2032-2033.pdf": ("2022-23", 2022, "FLO Analytics"),
    "ttsd_Enrollment_Forecast_2024-2025_to_2033-2034.pdf": ("2023-24", 2023, "FLO Analytics"),
    "ttsd_Enrollment_Forecast_2025-2026_to_2034-2035.pdf": ("2024-25", 2024, "FLO Analytics"),
    "ttsd_Enrollment_Forecast_2026-2027_to_2035-2036.pdf": ("2025-26", 2025, "FLO Analytics"),
}


@pytest.fixture(scope="module")
def psu_vintages_df() -> pd.DataFrame:
    return pd.read_parquet(PROCESSED_DIR / "psu_vintages.parquet")


@pytest.fixture(scope="module")
def psu_births_df() -> pd.DataFrame:
    return pd.read_parquet(PROCESSED_DIR / "psu_births_and_capture.parquet")


@pytest.fixture(scope="module")
def oha_births_df() -> pd.DataFrame:
    return pd.read_parquet(PROCESSED_DIR / "oha_births.parquet")


def test_processed_outputs_exist_and_match_csv() -> None:
    for stem in ("psu_vintages", "psu_births_and_capture", "oha_births"):
        pq_path = PROCESSED_DIR / f"{stem}.parquet"
        csv_path = PROCESSED_DIR / f"{stem}.csv"
        assert pq_path.exists(), f"Missing {pq_path}"
        assert csv_path.exists(), f"Missing {csv_path}"
        df_pq = pd.read_parquet(pq_path)
        df_csv = pd.read_csv(csv_path, keep_default_na=False)
        assert df_pq.shape == df_csv.shape


def test_psu_vintages_schema_coverage_and_authors(psu_vintages_df: pd.DataFrame) -> None:
    expected_cols = [
        "vintage_year",
        "vintage_fall_year",
        "forecast_author",
        "scenario",
        "target_school_year",
        "target_fall_year",
        "horizon_h",
        "canonical_school_name",
        "grade",
        "predicted_enrollment",
        "is_actual",
        "source_file",
        "pdf_page",
        "table_title",
        "notes",
    ]
    assert list(psu_vintages_df.columns) == expected_cols
    assert psu_vintages_df.isna().sum().sum() == 0

    raw_pdfs = {p.name for p in (RAW_DIR / "psu_forecasts").glob("*.pdf")}
    assert raw_pdfs == set(EXPECTED_PDF_VINTAGES)
    assert set(psu_vintages_df["source_file"]) == raw_pdfs

    # Zero duplicate logical keys
    assert (
        psu_vintages_df.duplicated(
            subset=["vintage_year", "scenario", "target_fall_year", "canonical_school_name", "grade"]
        ).sum()
        == 0
    )

    # Verify authorship, vintage metadata, and horizon math
    for src, (vy, vfy, author) in EXPECTED_PDF_VINTAGES.items():
        sub = psu_vintages_df[psu_vintages_df["source_file"] == src]
        assert not sub.empty
        assert set(sub["vintage_year"]) == {vy}
        assert set(sub["vintage_fall_year"]) == {vfy}
        assert set(sub["forecast_author"]) == {author}
        assert (sub["horizon_h"] == sub["target_fall_year"] - sub["vintage_fall_year"]).all()

        # Every vintage has horizons 1..10 at district K5_TOTAL for its non-buggy scenarios
        dist_k5 = sub[(sub["canonical_school_name"] == "District Total") & (sub["grade"] == "K5_TOTAL")]
        if vfy <= 2017:
            assert set(dist_k5["scenario"]) == {"Base"}
            assert set(dist_k5[dist_k5["horizon_h"] >= 1]["horizon_h"]) == set(range(1, 11))
        else:
            assert set(dist_k5["scenario"]) == {"Low", "Middle", "High"}
            for scen in ("Low", "Middle") if vy == "2020-21" else ("Low", "Middle", "High"):
                assert set(dist_k5[(dist_k5["scenario"] == scen) & (dist_k5["horizon_h"] >= 1)]["horizon_h"]) == set(
                    range(1, 11)
                )


def test_psu_grade_and_school_subtotal_fidelity(psu_vintages_df: pd.DataFrame) -> None:
    # 1. sum(K..5) == K5_TOTAL (within ±1 rounding) across every district grade table
    dist = psu_vintages_df[psu_vintages_df["canonical_school_name"] == "District Total"]
    piv = dist.pivot(index=["vintage_year", "scenario", "target_fall_year"], columns="grade", values="predicted_enrollment")
    grade_blocks = piv.dropna(subset=[*GRADES_K5, "K5_TOTAL"])
    assert len(grade_blocks) >= 240
    diffs_g = (grade_blocks[list(GRADES_K5)].sum(axis=1) - grade_blocks["K5_TOTAL"]).abs()
    assert (diffs_g <= 1).all()
    assert int(diffs_g.max()) == 0

    # 2. sum(individual schools [+ TTVA if printed]) == Elementary Total across every school table
    sch = psu_vintages_df[
        (psu_vintages_df["grade"] == "K5_TOTAL")
        & (psu_vintages_df["canonical_school_name"] != "District Total")
    ]
    spiv = sch.pivot(
        index=["vintage_year", "scenario", "target_fall_year"],
        columns="canonical_school_name",
        values="predicted_enrollment",
    )
    school_cols = [c for c in spiv.columns if c != "Elementary Total"]
    diffs_s = (spiv[school_cols].fillna(0).sum(axis=1) - spiv["Elementary Total"]).abs()
    assert (diffs_s <= 1).all()
    assert int(diffs_s.max()) == 0

    # 3. Cross-table Elementary Total == District Total K5_TOTAL
    cross = spiv[["Elementary Total"]].join(piv[["K5_TOTAL"]]).dropna()
    assert len(cross) >= 100
    assert (cross["Elementary Total"] == cross["K5_TOTAL"]).all()

    # 4. Canonical school completeness before and after Art Rutkin opening (2023-24 forecast cycle)
    pre_2023_schools = [s for s in CANONICAL_11_SCHOOLS if s != "Art Rutkin"]
    for vy in ("2015-16", "2018-19", "2021-22"):
        vy_schools = set(sch[sch["vintage_year"] == vy]["canonical_school_name"])
        assert set(pre_2023_schools).issubset(vy_schools)
    for vy in ("2022-23", "2023-24", "2024-25", "2025-26"):
        vy_schools = set(sch[sch["vintage_year"] == vy]["canonical_school_name"])
        assert set(CANONICAL_11_SCHOOLS).issubset(vy_schools)


def test_psu_spot_checks_and_known_report_quirks(psu_vintages_df: pd.DataFrame) -> None:
    def lookup(vy: str, scen: str, school: str, grade: str, target_sy: str) -> int:
        row = psu_vintages_df[
            (psu_vintages_df["vintage_year"] == vy)
            & (psu_vintages_df["scenario"] == scen)
            & (psu_vintages_df["canonical_school_name"] == school)
            & (psu_vintages_df["grade"] == grade)
            & (psu_vintages_df["target_school_year"] == target_sy)
        ]
        assert len(row) == 1, f"Expected 1 row for {(vy, scen, school, grade, target_sy)}, got {len(row)}"
        return int(row["predicted_enrollment"].iloc[0])

    # 2015-16 (2016-2017 PDF): Table 4 & Table 15
    assert lookup("2015-16", "Base", "District Total", "K5_TOTAL", "2015-16") == 5630
    assert lookup("2015-16", "Base", "District Total", "K5_TOTAL", "2025-26") == 6308
    assert lookup("2015-16", "Base", "Alberta Rider", "K5_TOTAL", "2015-16") == 587
    assert lookup("2015-16", "Base", "Alberta Rider", "K5_TOTAL", "2025-26") == 905

    # 2017-18 vs 2017-18_Spring_Update carry identical numbers
    v17 = psu_vintages_df[psu_vintages_df["vintage_year"] == "2017-18"].sort_values(
        ["canonical_school_name", "grade", "target_fall_year"]
    )
    v17s = psu_vintages_df[psu_vintages_df["vintage_year"] == "2017-18_Spring_Update"].sort_values(
        ["canonical_school_name", "grade", "target_fall_year"]
    )
    assert list(v17["predicted_enrollment"]) == list(v17s["predicted_enrollment"])

    # 2020-21 (2021-2022 PDF): Figure 15 High Series used instead of misprinted Figure 25 (Middle copy)
    assert lookup("2020-21", "High", "District Total", "K5_TOTAL", "2019-20") == 5473
    assert lookup("2020-21", "High", "District Total", "K5_TOTAL", "2021-22") == 5585
    assert lookup("2020-21", "High", "District Total", "K5_TOTAL", "2022-23") == 5623
    assert lookup("2020-21", "High", "District Total", "K5_TOTAL", "2023-24") == 5674
    assert lookup("2020-21", "High", "District Total", "K5_TOTAL", "2024-25") == 5737
    assert lookup("2020-21", "High", "District Total", "K5_TOTAL", "2025-26") == 5738
    assert lookup("2020-21", "High", "District Total", "K5_TOTAL", "2030-31") == 6198
    assert lookup("2020-21", "Middle", "District Total", "K5_TOTAL", "2021-22") == 5533

    # 2021-22 (2022-2023 PDF): TTVA K-5 included and Bridgeport merges Neighborhood + Immersion
    assert lookup("2021-22", "Middle", "Tigard-Tualatin Virtual Academy", "K5_TOTAL", "2021-22") == 313
    br_row = psu_vintages_df[
        (psu_vintages_df["vintage_year"] == "2021-22")
        & (psu_vintages_df["scenario"] == "Middle")
        & (psu_vintages_df["canonical_school_name"] == "Bridgeport")
        & (psu_vintages_df["target_school_year"] == "2021-22")
    ]
    assert int(br_row["predicted_enrollment"].iloc[0]) == 206 + 285
    assert "Neighborhood=206" in str(br_row["notes"].iloc[0]) and "TWI=285" in str(br_row["notes"].iloc[0])

    # 2025-26 (2026-2027 PDF, FLO Analytics)
    assert lookup("2025-26", "Low", "District Total", "K5_TOTAL", "2026-27") == 4469
    assert lookup("2025-26", "Middle", "District Total", "K5_TOTAL", "2025-26") == 4597
    assert lookup("2025-26", "Middle", "District Total", "K5_TOTAL", "2026-27") == 4523
    assert lookup("2025-26", "Middle", "District Total", "K5_TOTAL", "2035-36") == 4548
    assert lookup("2025-26", "High", "District Total", "K5_TOTAL", "2026-27") == 4578
    assert lookup("2025-26", "Middle", "Alberta Rider", "K5_TOTAL", "2025-26") == 318
    assert lookup("2025-26", "Middle", "Alberta Rider", "K5_TOTAL", "2026-27") == 295
    assert lookup("2025-26", "Middle", "Art Rutkin", "K5_TOTAL", "2025-26") == 363
    assert lookup("2025-26", "Middle", "Art Rutkin", "K5_TOTAL", "2026-27") == 399


def test_psu_births_capture_and_transfers(psu_births_df: pd.DataFrame) -> None:
    assert psu_births_df.isna().sum().sum() == 0
    assert (psu_births_df["data_status"] == "district_demographer_reported").all()
    assert (
        psu_births_df.duplicated(
            subset=[
                "vintage_year",
                "record_type",
                "scenario",
                "school_year",
                "birth_year",
                "period_year",
                "geography",
                "grade_group",
                "metric",
            ]
        ).sum()
        == 0
    )

    # Calendar births 2000-2020 from 2021-22 report Figure 4
    cal = psu_births_df[
        (psu_births_df["vintage_year"] == "2021-22")
        & (psu_births_df["record_type"] == "annual_births")
        & (psu_births_df["metric"] == "ttsd_births_calendar_year")
    ]
    assert set(cal["period_year"]) == set(range(2000, 2021))
    cal_map = dict(zip(cal["period_year"], cal["value"]))
    assert cal_map[2000] == 1092.0
    assert cal_map[2007] == 1206.0
    assert cal_map[2020] == 879.0

    # K-cohort births & capture ratios from 2025-26 (2026-27 PDF)
    b25 = psu_births_df[
        (psu_births_df["vintage_year"] == "2025-26")
        & (psu_births_df["record_type"] == "k_cohort_births_and_capture")
    ]
    births25 = b25[b25["metric"] == "ttsd_births_k_cohort"].set_index("period_year")["value"]
    assert births25[2013] == 1114.0
    assert births25[2022] == 849.0
    assert births25[2024] == 891.0

    # All 4 FLO vintages (2022-23..2025-26) have K-5 school capture/transfer matrices
    m_all = psu_births_df[psu_births_df["record_type"] == "school_k5_capture_transfers"]
    assert set(m_all["vintage_year"]) == {"2022-23", "2023-24", "2024-25", "2025-26"}

    m22 = m_all[m_all["vintage_year"] == "2022-23"].pivot(index="geography", columns="metric", values="value")
    assert m22.loc["Alberta Rider", "capture_rate"] == 95.7
    assert m22.loc["Charles F. Tigard", "aa_resident_k5_students"] == 500.0
    assert m22.loc["Art Rutkin", "aa_resident_k5_students"] == 115.0

    # 2025-26 K-5 Matrix school capture & District Total capture summary
    m25 = m_all[m_all["vintage_year"] == "2025-26"]
    mpiv = m25.pivot(index="geography", columns="metric", values="value")
    assert set(CANONICAL_11_SCHOOLS).issubset(mpiv.index)
    assert mpiv.loc["District Total", "capture_rate"] == 90.2
    assert mpiv.loc["District Total", "transfer_out_count"] == 444.0
    assert mpiv.loc["Art Rutkin", "capture_rate"] == 82.0
    assert mpiv.loc["Alberta Rider", "capture_rate"] == 92.5

    # 2022-23 (2023-24 PDF) Figure 19 Residing + Out-of-District == Total
    f19 = psu_births_df[
        (psu_births_df["vintage_year"] == "2022-23")
        & (psu_births_df["record_type"] == "transfer_summary")
        & (psu_births_df["grade_group"] == "K-5")
    ].pivot(index="school_year", columns="metric", values="value")
    for sy in ("2022-23", "2023-24", "2032-33"):
        assert f19.loc[sy, "resident_enrollment"] + f19.loc[sy, "out_of_district_enrollment"] == f19.loc[
            sy, "total_enrollment"
        ]
    assert f19.loc["2023-24", "resident_enrollment"] == 4794.0
    assert f19.loc["2023-24", "out_of_district_enrollment"] == 103.0


def test_oha_births_completeness_and_spot_values(oha_births_df: pd.DataFrame) -> None:
    expected_geos = {"OR", "Washington", "Clackamas", *TTSD_AREA_ZIPS}
    assert set(oha_births_df["geo_code"]) == expected_geos
    assert set(oha_births_df["year"]) == set(range(2000, 2026))
    assert len(oha_births_df) == 10 * 26

    # Re-parse raw workbooks to ensure internal county-tab assertions still pass
    fresh = parse_oha_births()
    assert len(fresh) == len(oha_births_df)

    piv = oha_births_df.pivot(index="geo_code", columns="year", values="births")
    # Spot checks directly from raw OHA county/ZIP workbooks
    assert piv.loc["OR", 2000] == 45786
    assert piv.loc["OR", 2007] == 49373
    assert piv.loc["OR", 2025] == 39175
    assert piv.loc["Washington", 2020] == 5963
    assert piv.loc["Washington", 2025] == 5949
    assert piv.loc["Clackamas", 2025] == 3764
    assert piv.loc["97223", 2025] == 520
    assert piv.loc["97224", 2025] == 309
    assert piv.loc["97062", 2025] == 298
    assert piv.loc["97140", 2025] == 202

    # Multi-county ZIPs should show county breakdown notes (e.g. 97223 spans Washington + Multnomah)
    row_97223 = oha_births_df[(oha_births_df["geo_code"] == "97223") & (oha_births_df["year"] == 2025)].iloc[0]
    assert "Washington=" in str(row_97223["county_breakdown"])
