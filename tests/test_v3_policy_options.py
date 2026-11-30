from __future__ import annotations

import json

import numpy as np
import pandas as pd

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, PROCESSED_DIR
from ttsd_forecast.policy.options_v3 import (
    ALL_V3_YEARS,
    EXTENDED_YEARS,
    OPTION_SPECS,
    POLICY_VARIANTS,
    WEST_SIDE_SCHOOLS,
    run_all,
)


def test_v3_policy_options_conservation_and_option_dynamics() -> None:
    """Verify exact headcount conservation, Option 0 B2 parity, and Options 1-5 mechanics."""
    policy_df, outlook_df, sg_fin_df, scorecard = run_all(PROCESSED_DIR)

    for stem in (
        "v3_policy_options_comparison",
        "v3_long_range_2036_outlook",
        "v3_split_grade_and_finance",
    ):
        assert (PROCESSED_DIR / f"{stem}.parquet").exists()
        assert (PROCESSED_DIR / f"{stem}.csv").exists()
    assert (PROCESSED_DIR / "v3_options_executive_scorecard.json").exists()

    # 1. Exact districtwide K-5 headcount conservation across all options, variants, years
    u = policy_df[policy_df["record_type"] == "school_utilization"].copy()
    assert set(u["option_id"].unique()) == {o.option_id for o in OPTION_SPECS}
    assert set(u["variant"].unique()) == set(POLICY_VARIANTS)
    assert sorted(u["fall_year"].unique().tolist()) == list(ALL_V3_YEARS)
    assert set(u["canonical_school_name"].unique()) == set(CANONICAL_11_SCHOOLS)

    assert u["conservation_diff"].abs().max() < 1e-6
    totals = u.groupby(["variant", "fall_year", "option_id"])["headcount"].sum().unstack("option_id")
    for oid in totals.columns:
        np.testing.assert_allclose(
            totals["Status_Quo_Baseline"],
            totals[oid],
            atol=1e-6,
            err_msg=f"Headcount conservation failed for {oid}",
        )

    # 2. Exact match between Option_0_TTSD_Proposed_B2 and v2_capacity_stress_test Regime_B2_Full_Cascade
    st2 = pd.read_parquet(PROCESSED_DIR / "v2_capacity_stress_test.parquet")
    u0 = u[u["option_id"] == "Option_0_TTSD_Proposed_B2"].sort_values(
        ["variant", "fall_year", "canonical_school_name"]
    )
    ub2 = st2[
        (st2["record_type"] == "utilization")
        & (st2["regime"] == "Regime_B2_Full_Cascade")
        & (st2["variant"].isin(POLICY_VARIANTS))
    ].sort_values(["variant", "fall_year", "canonical_school_name"])
    np.testing.assert_allclose(u0["headcount"].to_numpy(), ub2["headcount"].to_numpy(), atol=1e-9)

    # 3. Option 1 & Option 1b keep all 11 schools open and balance West Side cleanly
    u_2b_31 = u[(u["variant"] == "v2_Base") & (u["fall_year"] == 2031)].set_index(
        ["option_id", "canonical_school_name"]
    )
    s_2b_31 = policy_df[
        (policy_df["record_type"] == "option_summary")
        & (policy_df["variant"] == "v2_Base")
        & (policy_df["fall_year"] == 2031)
    ].set_index("option_id")

    assert int(s_2b_31.loc["Option_1_Keep_AR_West_Redraw", "open_schools_count"]) == 11
    for s in WEST_SIDE_SCHOOLS:
        util_s = float(u_2b_31.loc[("Option_1_Keep_AR_West_Redraw", s), "utilization_closure_pct"])
        assert 65.0 < util_s < 75.0

    # KT sensitivity monotonicity (65% < 75% < 100% on AR; inverse on DC)
    ar_65 = float(u_2b_31.loc[("Option_1_KT65_Sensitivity", "Alberta Rider"), "headcount"])
    ar_75 = float(u_2b_31.loc[("Option_1_Keep_AR_West_Redraw", "Alberta Rider"), "headcount"])
    ar_100 = float(u_2b_31.loc[("Option_1_KT100_Sensitivity", "Alberta Rider"), "headcount"])
    assert ar_65 < ar_75 < ar_100
    assert int(s_2b_31.loc["Option_1b_West_Redraw_Plus_TWI", "schools_ge_95_effective"]) == 0

    # 4. Option 2: swings in 2028 & 2029, DC >95% in 2029, reopens AR in 2030 at 350-400 keeping DC <85%
    opt2 = u[(u["option_id"] == "Option_2_Mothball_Swing_Reopen") & (u["variant"] == "v2_Base")].set_index(
        ["fall_year", "canonical_school_name"]
    )
    assert bool(opt2.loc[(2028, "Alberta Rider"), "is_school_closed"])
    assert bool(opt2.loc[(2029, "Alberta Rider"), "is_school_closed"])
    assert float(opt2.loc[(2029, "Deer Creek"), "utilization_closure_pct"]) >= 95.0
    assert not bool(opt2.loc[(2030, "Alberta Rider"), "is_school_closed"])
    assert 350.0 <= float(opt2.loc[(2030, "Alberta Rider"), "headcount"]) <= 400.0
    assert 350.0 <= float(opt2.loc[(2031, "Alberta Rider"), "headcount"]) <= 400.0
    assert float(opt2.loc[(2030, "Deer Creek"), "utilization_closure_pct"]) < 85.0
    assert float(opt2.loc[(2031, "Deer Creek"), "utilization_closure_pct"]) < 85.0

    # 5. Option 3a vs 3b: 50/50 split + DC 600 portable cap
    assert float(u_2b_31.loc[("Option_3a_With_B2_Cascade", "Deer Creek"), "utilization_effective_pct"]) < 85.0
    assert float(u_2b_31.loc[("Option_3a_With_B2_Cascade", "Deer Creek"), "utilization_closure_pct"]) > 95.0
    assert float(u_2b_31.loc[("Option_3b_Direct_West_No_Cascade", "Deer Creek"), "utilization_effective_pct"]) > 100.0

    # 6. Option 4 closes Mary Woodward and carries bond/feeder blocker tags
    assert bool(u_2b_31.loc[("Option_4_Alt_Closure_Mary_Woodward", "Mary Woodward"), "is_school_closed"])
    assert float(u_2b_31.loc[("Option_4_Alt_Closure_Mary_Woodward", "Mary Woodward"), "headcount"]) == 0.0
    assert "$25M_2025_bond_exposure" in str(s_2b_31.loc["Option_4_Alt_Closure_Mary_Woodward", "policy_tags"])

    # 7. Option 5A & 5B hold Status Quo through 2028-29 (zero 2028-29 reassignments)
    s_2b_28 = policy_df[
        (policy_df["record_type"] == "option_summary")
        & (policy_df["variant"] == "v2_Base")
        & (policy_df["fall_year"] == 2028)
    ].set_index("option_id")
    assert float(s_2b_28.loc["Option_5A_Trigger_West_Redraw", "reassigned_students_2028_29"]) == 0.0
    assert float(s_2b_28.loc["Option_5B_Trigger_Closure", "reassigned_students_2028_29"]) == 0.0
    assert not bool(u_2b_31.loc[("Option_5A_Trigger_West_Redraw", "Alberta Rider"), "is_school_closed"])
    assert bool(u_2b_31.loc[("Option_5B_Trigger_Closure", "Alberta Rider"), "is_school_closed"])

    assert scorecard["conservation_max_abs_diff"] < 1e-6


def test_v3_long_range_2036_outlook_and_ttsd_benchmarks() -> None:
    """Verify 2031 continuity, spatial additivity, Low/Base/High monotonicity, and 2036 headroom."""
    outlook_df = pd.read_parquet(PROCESSED_DIR / "v3_long_range_2036_outlook.parquet")
    v2_sum = pd.read_parquet(PROCESSED_DIR / "v2_forecast_k5_summary.parquet")

    assert sorted(outlook_df["fall_year"].unique().tolist()) == list(EXTENDED_YEARS)
    assert set(outlook_df["scenario"].unique()) == {"Low", "Base", "High"}

    # Continuity with v2_forecast_k5_summary at 2031-32
    v2_idx = v2_sum[v2_sum["fall_year"] == 2031].set_index(["variant", "canonical_school_name"])
    o31 = outlook_df[outlook_df["fall_year"] == 2031].set_index(["scenario", "canonical_school_name"])
    for scen, var in (("Low", "v2_Conservative"), ("Base", "v2_Base"), ("High", "v2_Aggressive")):
        for s in WEST_SIDE_SCHOOLS + ("District Neighborhood K-5",):
            assert abs(
                float(o31.loc[(scen, s), "projected_enrollment"])
                - float(v2_idx.loc[(var, s), "point_forecast"])
            ) < 1e-6

    # Spatial additivity: West-Side Total == sum of 4 West-Side schools
    for (scen, yr), grp in outlook_df.groupby(["scenario", "fall_year"]):
        g = grp.set_index("canonical_school_name")
        west_sum = float(g.loc[list(WEST_SIDE_SCHOOLS), "projected_enrollment"].sum())
        assert abs(west_sum - float(g.loc["West-Side Total", "projected_enrollment"])) < 1e-6

    # 2036-37 monotonicity and West-Side capacity headroom WITH (2,100) vs WITHOUT AR (1,600)
    w36 = outlook_df[
        (outlook_df["fall_year"] == 2036) & (outlook_df["canonical_school_name"] == "West-Side Total")
    ].set_index("scenario")
    assert float(w36.loc["Low", "projected_enrollment"]) < float(w36.loc["Base", "projected_enrollment"])
    assert float(w36.loc["Base", "projected_enrollment"]) < float(w36.loc["High", "projected_enrollment"])
    assert float(w36.loc["Base", "utilization_without_ar_pct"]) > 100.0
    assert float(w36.loc["High", "utilization_without_ar_pct"]) > 120.0
    assert float(w36.loc["Base", "utilization_with_ar_pct"]) < 85.0
    assert float(w36.loc["High", "utilization_with_ar_pct"]) < 100.0

    # TTSD p.54 benchmark consistency
    d36 = outlook_df[
        (outlook_df["fall_year"] == 2036) & (outlook_df["canonical_school_name"] == "District Neighborhood K-5")
    ].iloc[0]
    assert abs(float(d36["ttsd_p54_benchmark_headcount"]) - 4198.0) < 1e-6


def test_v3_split_grade_and_10yr_finance_integrity() -> None:
    """Verify exact grade conservation, section bounds, financial decomposition, and scorecard JSON."""
    sg_fin = pd.read_parquet(PROCESSED_DIR / "v3_split_grade_and_finance.parquet")
    scorecard = json.loads((PROCESSED_DIR / "v3_options_executive_scorecard.json").read_text(encoding="utf-8"))

    sch = sg_fin[sg_fin["record_type"] == "split_grade_school_year"].copy()
    open_sch = sch[~sch["is_school_closed"].astype(bool)]
    grade_sum = (
        open_sch["n_K"] + open_sch["n_1"] + open_sch["n_2"] + open_sch["n_3"] + open_sch["n_4"] + open_sch["n_5"]
    )
    np.testing.assert_allclose(grade_sum.to_numpy(), open_sch["school_total"].to_numpy(), atol=1e-6)
    assert (open_sch["sections_optimal_split"] <= open_sch["sections_single_grade_ceil25"]).all()
    assert (open_sch["split_grade_pressure_score"] >= 0.0).all()

    fin = sg_fin[sg_fin["record_type"] == "financial_10yr_tradeoff"].set_index("option_id")
    assert (fin["data_status"] == "scenario_estimate").all()
    # Exact Closure Report p. 40 decomposition check
    op0 = fin.loc["Option_0_TTSD_Proposed_B2"]
    assert abs(
        float(op0["site_specific_annual_savings_usd"])
        + float(op0["facility_operating_annual_savings_usd"])
        + float(op0["ratio_based_staffing_annual_usd"])
        - 1_094_975.0
    ) < 1e-6
    # Option 0: 9 closure yrs * $522,575 + 7 non-swing yrs * $198,400 = $6,091,975 + $2.5M swing - $1.15M DC risk
    assert abs(float(op0["true_10yr_site_facility_savings_usd"]) - (9 * 522_575.0 + 7 * 198_400.0)) < 1e-6
    assert abs(float(op0["swing_site_portable_bond_avoidance_usd"]) - 2_500_000.0) < 1e-6
    assert abs(float(fin.loc["Option_4_Alt_Closure_Mary_Woodward", "bond_2025_stranded_exposure_usd"]) - 25_000_000.0) < 1e-6
    assert abs(float(fin.loc["Option_1_Keep_AR_West_Redraw", "replacement_school_option_value_retained_usd"]) - 50_000_000.0) < 1e-6

    assert scorecard["data_status"] == "scenario_estimate"
    assert len(scorecard["options_0_to_5_scorecard"]) == len(OPTION_SPECS)
