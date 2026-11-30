from __future__ import annotations

import numpy as np
import pandas as pd

from ttsd_forecast.capacity.stress_test_v2 import (
    V2_REGIME_NAMES,
    V2_STRESS_VARIANTS,
    run_all as run_stress_v2_all,
)
from ttsd_forecast.config import CANONICAL_11_SCHOOLS, PROCESSED_DIR
from ttsd_forecast.model.cohort_v1 import ALL_SUPER_ZONES
from ttsd_forecast.model.housing_yield_v2 import ALL_V2_YEARS, REGIMES_V2, run_all as run_yield_v2_all


def test_v2_housing_yield_schedule_and_non_double_counting() -> None:
    """Verify non-double-counted excess yield, concept tagging, SGR sensitivities, and Woodland check."""
    sched_all, summary_df, decomp_df = run_yield_v2_all(PROCESSED_DIR)

    for stem in (
        "v2_housing_yield_schedule",
        "v2_forecast_k5_summary",
        "v2_source_decomposition",
    ):
        assert (PROCESSED_DIR / f"{stem}.parquet").exists()
        assert (PROCESSED_DIR / f"{stem}.csv").exists()

    sched = sched_all[sched_all["record_type"] == "school_year_schedule"].copy()
    sch_sched = sched[sched["entity_level"] == "school"].copy()

    # 2026-27 baseline increment must be strictly 0
    y26 = sch_sched[sch_sched["fall_year"] == 2026]
    assert (y26["cum_incremental_excess_k5_yield"].abs() < 1e-12).all()
    assert (y26["cum_gross_pipeline_k5_yield"].abs() < 1e-12).all()

    # Non-double-counting: excess <= gross everywhere, and Conservative & Base have 0 concept units
    assert (
        sch_sched["cum_incremental_excess_k5_yield"]
        <= sch_sched["cum_gross_pipeline_k5_yield"] + 1e-9
    ).all()
    assert (
        sch_sched[sch_sched["regime"].isin(["Conservative", "Base"])][
            "cum_concept_units_completed"
        ].abs()
        < 1e-12
    ).all()

    # Aggressive tags Phase 1 concept units in 2030-31..2031-32 for Art Rutkin & Deer Creek
    agg_31 = sch_sched[
        (sch_sched["regime"] == "Aggressive") & (sch_sched["fall_year"] == 2031)
    ].set_index("canonical_school_name")
    assert agg_31.loc["Art Rutkin", "cum_concept_units_completed"] > 300.0
    assert agg_31.loc["Deer Creek", "cum_concept_units_completed"] > 200.0
    assert agg_31.loc["Art Rutkin", "cum_concept_k5_yield"] > 35.0
    assert agg_31.loc["Deer Creek", "cum_concept_k5_yield"] > 20.0

    # Regime monotonicity: Conservative <= Base <= Aggressive at 2031-32
    piv_exc = sch_sched[sch_sched["fall_year"] == 2031].pivot(
        index="canonical_school_name",
        columns="regime",
        values="cum_incremental_excess_k5_yield",
    )
    assert (piv_exc["Conservative"] <= piv_exc["Base"] + 1e-9).all()
    assert (piv_exc["Base"] <= piv_exc["Aggressive"] + 1e-9).all()

    # ±30% SGR sensitivity check
    np.testing.assert_allclose(
        sch_sched["cum_incremental_excess_k5_sgr_low_minus30"],
        0.70 * sch_sched["cum_incremental_excess_k5_yield"],
        atol=1e-9,
    )
    np.testing.assert_allclose(
        sch_sched["cum_incremental_excess_k5_sgr_high_plus30"],
        1.30 * sch_sched["cum_incremental_excess_k5_yield"],
        atol=1e-9,
    )

    # Symmetric slowdown sensitivity is negative for built-out Mary Woodward and Alberta Rider in Base
    base_31 = sch_sched[(sch_sched["regime"] == "Base") & (sch_sched["fall_year"] == 2031)].set_index(
        "canonical_school_name"
    )
    assert base_31.loc["Mary Woodward", "cum_incremental_excess_k5_yield"] == 0.0
    assert base_31.loc["Mary Woodward", "cum_symmetric_net_k5_yield"] < -50.0
    assert base_31.loc["Alberta Rider", "cum_incremental_excess_k5_yield"] == 0.0
    assert base_31.loc["Alberta Rider", "cum_symmetric_net_k5_yield"] < 0.0

    # Woodland Hearth 2+BR 0.36 vs flat 0.18 transparency on Metzger
    assert base_31.loc["Metzger", "cum_woodland_flat018_delta"] < -2.5
    assert base_31.loc["Metzger", "cum_woodland_all036_delta"] > 7.5

    # Spatial additivity & PI monotonicity in v2_forecast_k5_summary
    for (var, yr), grp in summary_df.groupby(["variant", "fall_year"]):
        sch_sum = grp[grp["entity_level"] == "school"]["point_forecast"].sum()
        dist_val = float(
            grp[grp["entity_level"] == "district_neighborhood"]["point_forecast"].iloc[0]
        )
        assert abs(sch_sum - dist_val) < 1e-6
        for zid, members in ALL_SUPER_ZONES.items():
            m_sum = grp[
                (grp["entity_level"] == "school")
                & (grp["canonical_school_name"].isin(members))
            ]["point_forecast"].sum()
            z_val = float(
                grp[
                    (grp["entity_level"] == "super_zone")
                    & (grp["canonical_school_name"] == zid)
                ]["point_forecast"].iloc[0]
            )
            assert abs(m_sum - z_val) < 1e-6

    pi_rows = summary_df[
        summary_df["variant"].isin(["v1_Base", "v2_Conservative", "v2_Base", "v2_Aggressive"])
    ]
    assert (pi_rows["p10"] <= pi_rows["p25"] + 1e-9).all()
    assert (pi_rows["p25"] <= pi_rows["p50"] + 1e-9).all()
    assert (pi_rows["p50"] <= pi_rows["p75"] + 1e-9).all()
    assert (pi_rows["p75"] <= pi_rows["p90"] + 1e-9).all()
    np.testing.assert_allclose(pi_rows["p50"], pi_rows["point_forecast"], atol=1e-9)

    # 4-component additive source decomposition exactness
    assert len(decomp_df) == 15  # 11 schools + 3 super_zones + 1 district
    assert (decomp_df["decomposition_identity_error"] < 1e-9).all()
    comp_sum = (
        decomp_df["cohort_aging"]
        + decomp_df["birth_trend"]
        + decomp_df["baseline_gpr_migration"]
        + decomp_df["incremental_housing_yield"]
    )
    np.testing.assert_allclose(
        comp_sum,
        decomp_df["v2_base_2031_32"] - decomp_df["prelim_2026_27"],
        atol=1e-9,
    )


def test_v2_capacity_stress_test_conservation_and_policy_findings() -> None:
    """Verify exact headcount conservation and key Kingston Terrace / River Terrace / AR findings."""
    combined, breaches = run_stress_v2_all(PROCESSED_DIR)

    assert (PROCESSED_DIR / "v2_capacity_stress_test.parquet").exists()
    assert (PROCESSED_DIR / "v2_capacity_stress_test.csv").exists()

    util = combined[combined["record_type"] == "utilization"].copy()
    assert set(util["variant"].unique()) == set(V2_STRESS_VARIANTS)
    assert set(util["regime"].unique()) == set(V2_REGIME_NAMES)
    assert set(util["canonical_school_name"].unique()) == set(CANONICAL_11_SCHOOLS)
    assert sorted(util["fall_year"].unique().tolist()) == list(ALL_V2_YEARS)

    # Exact total K-5 headcount conservation across all regimes for every (variant, fall_year)
    totals = (
        util.groupby(["variant", "fall_year", "regime"])["headcount"]
        .sum()
        .unstack("regime")
    )
    for reg in V2_REGIME_NAMES[1:]:
        np.testing.assert_allclose(
            totals["Regime_A_Status_Quo"],
            totals[reg],
            atol=1e-6,
            err_msg=f"Headcount conservation failed for {reg}",
        )

    # Alberta Rider 167 units do not materially alter its 51.1% baseline
    ar_31_sq = util[
        (util["fall_year"] == 2031)
        & (util["regime"] == "Regime_A_Status_Quo")
        & (util["canonical_school_name"] == "Alberta Rider")
    ].set_index("variant")["utilization_closure_pct"]
    assert abs(ar_31_sq["v1_Base"] - 51.07) < 0.2
    assert abs(ar_31_sq["v2_Base"] - ar_31_sq["v1_Base"]) < 1e-6
    assert ar_31_sq["v2_Aggressive"] < 52.5

    # Alberta Rider closes completely in 2028-29..2031-32 under B1 and B2
    ar_closed = util[
        (util["fall_year"] >= 2028)
        & (util["regime"] != "Regime_A_Status_Quo")
        & (util["canonical_school_name"] == "Alberta Rider")
    ]
    assert (ar_closed["headcount"] == 0.0).all()
    assert ar_closed["is_school_closed"].all()

    # Deer Creek Kingston Terrace wave drives >90% Status Quo, >120% B1, >100% B2
    dc_31 = util[
        (util["fall_year"] == 2031) & (util["canonical_school_name"] == "Deer Creek")
    ].set_index(["regime", "variant"])["utilization_closure_pct"]
    assert dc_31.loc[("Regime_A_Status_Quo", "v2_Base")] > 90.0
    assert dc_31.loc[("Regime_A_Status_Quo", "v2_Aggressive")] > 100.0
    assert dc_31.loc[("Regime_B1_Direct_Implied_34_66", "v2_Base")] > 120.0
    assert dc_31.loc[("Regime_B2_Full_Cascade", "v2_Conservative")] > 100.0
    assert dc_31.loc[("Regime_B2_Full_Cascade", "v2_Base")] > 100.0
    assert dc_31.loc[("Regime_B2_Full_Cascade", "v2_Aggressive")] > 105.0

    # Art Rutkin stays below 100% closure functional capacity across v2_Base and v2_Aggressive
    art_31 = util[
        (util["fall_year"] == 2031) & (util["canonical_school_name"] == "Art Rutkin")
    ].set_index(["regime", "variant"])["utilization_closure_pct"]
    assert 70.0 < art_31.loc[("Regime_A_Status_Quo", "v2_Base")] < 75.0
    assert 83.0 < art_31.loc[("Regime_B2_Full_Cascade", "v2_Base")] < 88.0
    assert 90.0 < art_31.loc[("Regime_B2_Full_Cascade", "v2_Aggressive")] < 96.0

    # Swing-space annotations present on Regime_B2_Full_Cascade
    dur_28 = util[
        (util["fall_year"] == 2028)
        & (util["regime"] == "Regime_B2_Full_Cascade")
        & (util["variant"] == "v2_Base")
        & (util["canonical_school_name"] == "Durham")
    ].iloc[0]
    assert "Durham Swing Space" in dur_28["notes"]
    assert 70.0 < dur_28["swing_site_ar_facility_util_pct"] < 90.0

    bp_29 = util[
        (util["fall_year"] == 2029)
        & (util["regime"] == "Regime_B2_Full_Cascade")
        & (util["variant"] == "v2_Base")
        & (util["canonical_school_name"] == "Bridgeport")
    ].iloc[0]
    assert "Bridgeport Swing Space" in bp_29["notes"]
    assert 40.0 < bp_29["swing_site_ar_facility_util_pct"] < 70.0

    # Breach table non-empty and monotonic across thresholds
    assert not breaches.empty
    for _, grp in breaches.groupby(["regime", "canonical_school_name", "capacity_basis"]):
        g = grp.sort_values("threshold_pct")
        pcts = g["breach_percentile_empirical"].tolist()
        assert pcts[0] <= pcts[1] + 1e-9 <= pcts[2] + 1e-9
