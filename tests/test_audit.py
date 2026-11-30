from __future__ import annotations

import json

import pandas as pd
import pytest

from ttsd_forecast.audit.closure_factcheck import (
    run_closure_factcheck,
)
from ttsd_forecast.audit.vintage_backtest import (
    DUPLICATE_VINTAGE_YEAR,
    ERROR_SIGN_CONVENTION,
    build_psu_audit_errors,
    build_psu_audit_metrics,
    run_vintage_backtest,
    verify_observed_universe_alignment,
    verify_spring_update_duplicate,
)
from ttsd_forecast.config import CANONICAL_11_SCHOOLS, PROCESSED_DIR


def test_spring_update_dedup_and_universe_alignment() -> None:
    psu = pd.read_parquet(PROCESSED_DIR / "psu_vintages.parquet")
    rec = pd.read_parquet(PROCESSED_DIR / "district_k5_reconciliation.parquet")

    dup_check = verify_spring_update_duplicate(psu)
    assert dup_check["identical"] is True
    assert dup_check["n_rows_each"] == 198

    aligned = verify_observed_universe_alignment(psu, rec)
    assert len(aligned) == 12
    assert (aligned["abs_pct_diff_aligned"] < 1.0).all()
    # 2021-22 PSU Elementary Total includes TTVA (4,999 vs aligned ODE 4,680 + 291 = 4,971)
    row_21 = aligned[aligned["vintage_year"] == "2021-22"].iloc[0]
    assert row_21["virtual_k5"] == 291.0
    assert row_21["aligned_ode_k5"] == 4971.0
    assert row_21["diff_vs_aligned_ode"] == 28.0


def test_psu_audit_errors_and_metrics_integrity() -> None:
    errors_df, metrics_df = run_vintage_backtest(PROCESSED_DIR)

    # Parquet and CSV parity
    err_csv = pd.read_csv(PROCESSED_DIR / "psu_audit_errors.csv")
    met_csv = pd.read_csv(PROCESSED_DIR / "psu_audit_metrics.csv")
    assert len(errors_df) == len(err_csv)
    assert len(metrics_df) == len(met_csv)

    # Duplicate vintage flagged and excluded from aggregates
    dup_rows = errors_df[errors_df["vintage_year"] == DUPLICATE_VINTAGE_YEAR]
    assert len(dup_rows) > 0
    assert dup_rows["is_duplicate_vintage"].all()
    assert (~dup_rows["included_in_aggregates"]).all()

    # Exact error formula & sign convention (+ = over-prediction)
    assert (errors_df["error_sign_convention"] == ERROR_SIGN_CONVENTION).all()
    assert (
        errors_df["error"]
        == errors_df["predicted_enrollment"] - errors_df["actual_enrollment"]
    ).all()
    assert (
        errors_df["pct_error"]
        - 100.0 * errors_df["error"] / errors_df["actual_enrollment"]
    ).abs().max() < 1e-9

    # District K + G1_5 exact error decomposition
    dist_aud = errors_df[
        (errors_df["level"] == "district")
        & (errors_df["actual_data_status"] == "audited_ode")
        & (errors_df["included_in_aggregates"])
    ]
    piv_err = dist_aud.pivot(
        index=["vintage_year", "target_school_year"], columns="grade", values="error"
    )
    assert ((piv_err["K"] + piv_err["G1_5"]) == piv_err["K5_TOTAL"]).all()

    # Preliminary 2026-27 strictly separated from audited ODE
    prelim_rows = errors_df[errors_df["target_fall_year"] == 2026]
    assert (prelim_rows["actual_data_status"] == "preliminary_district_reported").all()
    assert (prelim_rows["period_regime"] == "prelim_2026_27").all()

    # Spot-check District K5_TOTAL metrics (all_audited h=1..5: n=40, all positive errors)
    def _metric(
        *,
        level: str = "district",
        scope: str = "district_k5",
        grade: str = "K5_TOTAL",
        horizon: str = "overall_h1_to_5",
        author: str = "all_authors",
        period: str = "all_audited",
        boundary: str = "boundary_invariant",
    ) -> pd.Series:
        sub = metrics_df[
            (metrics_df["level"] == level)
            & (metrics_df["entity_scope"] == scope)
            & (metrics_df["grade"] == grade)
            & (metrics_df["horizon_h"] == horizon)
            & (metrics_df["author_regime"] == author)
            & (metrics_df["period_regime"] == period)
            & (metrics_df["boundary_regime"] == boundary)
        ]
        assert len(sub) == 1, f"Expected 1 row, got {len(sub)}"
        return sub.iloc[0]

    m_all = _metric()
    assert m_all["n_obs"] == 40
    assert m_all["signed_bias"] == pytest.approx(470.725, abs=1e-4)
    assert m_all["mae"] == pytest.approx(470.725, abs=1e-4)
    assert m_all["wape_pct"] == pytest.approx(9.371438, abs=1e-4)
    assert m_all["n_range_published"] == 25
    assert m_all["n_in_low_high_range"] == 4

    m_psu = _metric(author="PSU PRC")
    assert m_psu["n_obs"] == 34
    assert m_psu["n_in_low_high_range"] == 1
    assert m_psu["n_range_published"] == 19

    m_flo = _metric(author="FLO Analytics")
    assert m_flo["n_obs"] == 6
    assert m_flo["signed_bias"] == pytest.approx(123.666667, abs=1e-4)
    assert m_flo["wape_pct"] == pytest.approx(2.625248, abs=1e-4)
    assert m_flo["n_in_low_high_range"] == 3
    assert m_flo["n_range_published"] == 6

    # Check K vs G1_5 decomposition row existence and bias sum
    m_k = _metric(grade="K")
    m_g15 = _metric(grade="G1_5")
    assert m_k["signed_bias"] + m_g15["signed_bias"] == pytest.approx(m_all["signed_bias"], abs=1e-9)

    # Check preliminary 2026-27 FLO h=1 (4,523 vs 4,338 = +185)
    m_pre1 = _metric(horizon="1", author="FLO Analytics", period="prelim_2026_27")
    assert m_pre1["n_obs"] == 1
    assert m_pre1["signed_bias"] == pytest.approx(185.0, abs=1e-6)
    assert m_pre1["n_in_low_high_range"] == 0

    # Check boundary-consistent vs raw school WAPE
    m_sch_raw = _metric(level="school", scope="all_11_schools", boundary="raw")
    m_sch_bc = _metric(level="school", scope="all_11_schools", boundary="boundary_consistent")
    assert m_sch_raw["n_obs"] == 406
    assert m_sch_bc["n_obs"] == 366
    assert m_sch_bc["wape_pct"] < m_sch_raw["wape_pct"]

    # Super-zones invariant across West-Side & Durham-Bridgeport
    sz_ws = errors_df[(errors_df["level"] == "super_zone") & (errors_df["entity_id"] == "west_side_super_zone")]
    sz_db = errors_df[(errors_df["level"] == "super_zone") & (errors_df["entity_id"] == "durham_bridgeport")]
    assert not sz_ws["is_post_boundary_redraw"].any()
    assert not sz_db["is_post_boundary_redraw"].any()

    # Post-boundary-redraw school/pair flags match documented 2023-24, 2024-25, 2025-26 redraws
    ar_21_to_23 = errors_df[
        (errors_df["level"] == "school")
        & (errors_df["entity_id"] == "Alberta Rider")
        & (errors_df["vintage_fall_year"] == 2021)
        & (errors_df["target_fall_year"] == 2023)
    ].iloc[0]
    assert bool(ar_21_to_23["is_post_boundary_redraw"]) is True
    dur_23_to_24 = errors_df[
        (errors_df["level"] == "school")
        & (errors_df["entity_id"] == "Durham")
        & (errors_df["vintage_fall_year"] == 2023)
        & (errors_df["target_fall_year"] == 2024)
    ].iloc[0]
    assert bool(dur_23_to_24["is_post_boundary_redraw"]) is True
    cft_all = errors_df[(errors_df["level"] == "school") & (errors_df["entity_id"] == "Charles F. Tigard")]
    assert not cft_all["is_post_boundary_redraw"].any()

    # Period regimes cover pre_covid, covid_2020_21, post_covid, and prelim_2026_27 separately
    period_set = set(metrics_df["period_regime"].unique())
    assert {"all_audited", "ex_covid_audited", "pre_covid", "covid_2020_21", "post_covid", "prelim_2026_27"}.issubset(period_set)

    # Determinism check
    rebuilt_err = build_psu_audit_errors(PROCESSED_DIR)
    rebuilt_met = build_psu_audit_metrics(rebuilt_err)
    pd.testing.assert_frame_equal(rebuilt_err, errors_df)
    pd.testing.assert_frame_equal(rebuilt_met, metrics_df)


def test_closure_factcheck_claims_and_alberta_rider_profile() -> None:
    res = run_closure_factcheck(PROCESSED_DIR)
    with (PROCESSED_DIR / "closure_report_claims.json").open("r", encoding="utf-8") as fh:
        raw_claims = json.load(fh)["claims"]
    with (PROCESSED_DIR / "closure_factcheck_results.json").open("r", encoding="utf-8") as fh:
        saved = json.load(fh)

    assert saved == res
    assert res["metadata"]["n_claims_evaluated"] == len(raw_claims) == 20
    assert [c["claim_id"] for c in res["claims_audit"]] == [c["claim_id"] for c in raw_claims]

    valid_verdicts = {"verified", "verified_with_caveat", "discrepancy", "unverifiable_publicly"}
    by_id = {c["claim_id"]: c for c in res["claims_audit"]}
    for c in res["claims_audit"]:
        assert c["verdict"] in valid_verdicts
        assert c["explanation"]

    assert sum(res["metadata"]["verdict_counts"].values()) == 20
    assert by_id["birth_01_ttsd_resident_birth_decline"]["verdict"] == "verified"
    assert by_id["birth_02_washco_live_births_chart"]["verdict"] == "discrepancy"
    assert by_id["birth_02_washco_live_births_chart"]["computed_values"]["oha_2024_actual"] == 6000
    assert by_id["birth_02_washco_live_births_chart"]["computed_values"]["oha_2025_actual"] == 5949
    assert by_id["enr_05_flo_10yr_scenarios_2025_2035"]["computed_values"]["prelim_p8_minus_flo_2026_low"] == -131
    assert by_id["cap_02_nov_2026_11_schools_table"]["computed_values"]["mary_woodward_enroll"] == 285
    assert by_id["hist_01_2016_bond_and_river_terrace_context"]["verdict"] == "verified"

    # Alberta Rider organic vs split decomposition
    ovs = res["alberta_rider_organic_vs_split"]
    p25 = ovs["period_2019_20_to_2025_26_audited"]
    assert p25["raw_change"] == -219
    assert p25["split_2023_art_rutkin_opening_students"] == 109
    assert p25["organic_change_ex_split"] == -110
    assert p25["split_2023_art_rutkin_opening_students"] - p25["organic_change_ex_split"] == abs(p25["raw_change"])
    assert p25["organic_subcomponents"]["post_split_2023_24_to_end"] == -69

    p26 = ovs["period_2019_20_to_2026_27_prelim"]
    assert p26["raw_change"] == -247
    assert p26["split_2023_art_rutkin_opening_students"] == 109
    assert p26["organic_change_ex_split"] == -138
    assert p26["organic_subcomponents"]["post_split_2023_24_to_end"] == -97

    for rec in ovs["post_split_trend_2023_24_to_2026_27"]["annual_grade_accounting"]:
        if "exact_accounting_check" in rec:
            assert rec["exact_accounting_check"] is True

    # Grade Progression Ratios
    gpr = res["grade_progression_profile"]
    ar_sum = gpr["alberta_rider_summary"]
    assert ar_sum["net_inmigration_flag_post_split"] is True
    assert ar_sum["net_inmigration_flag_pre_split"] is True
    assert ar_sum["post_split_2023_24_to_2025_26"]["K4->15"] == pytest.approx(1.0050, abs=1e-4)
    assert ar_sum["pre_split_2015_16_to_2022_23_all"]["K4->15"] == pytest.approx(1.0111, abs=1e-4)
    assert ar_sum["pre_split_2015_16_to_2022_23_ex_covid"]["K4->15"] == pytest.approx(1.0307, abs=1e-4)

    assert set(gpr["post_split_2023_24_to_2025_26"]["schools"].keys()) == set(CANONICAL_11_SCHOOLS)
    assert len(gpr["pre_split_2015_16_to_2022_23"]["schools"]) == 10
