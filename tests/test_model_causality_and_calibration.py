from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, GRADES_K5, PROCESSED_DIR
from ttsd_forecast.model.backtest import (
    MODEL_NAMES,
    build_causal_births,
    compute_empirical_residual_quantiles,
    fit_all_models_at_origin,
    forecast_from_fitted,
    load_model_inputs,
    run_rolling_backtest,
)
from ttsd_forecast.model.cohort_v1 import (
    ALL_SUPER_ZONES,
    generate_v1_forecasts,
)


def test_strict_causality_no_future_leakage() -> None:
    """Perturbing future ODE years, future births, and 2026-27 prelim data must not change origin<=2022 forecasts."""
    inputs = load_model_inputs(PROCESSED_DIR)
    origin = 2022

    # Build corrupted inputs where everything strictly after origin (and prelim_2026_27) is poisoned
    sch_poison = inputs.obs_school_grade.copy()
    mask_future_sch = sch_poison.index.get_level_values("fall_year") > origin
    sch_poison.loc[mask_future_sch, :] = 99999.0

    dist_poison = inputs.obs_district_grade.copy()
    dist_poison.loc[dist_poison.index > origin, :] = 99999.0

    ab_poison = inputs.annual_births.copy()
    # Even if annual_births only goes to 2020, check origin=2017 separately too
    oha_poison = inputs.oha_county_births.copy()
    oha_poison.loc[oha_poison.index > origin] = 999999.0

    prelim_poison = inputs.prelim_2026_27.copy()
    prelim_poison["enrollment"] = 999999.0

    inputs_poison = replace(
        inputs,
        obs_school_grade=sch_poison,
        obs_district_grade=dist_poison,
        oha_county_births=oha_poison,
        prelim_2026_27=prelim_poison,
    )

    f_clean = fit_all_models_at_origin(inputs, origin_year=origin, max_horizon=5)
    f_poison = fit_all_models_at_origin(inputs_poison, origin_year=origin, max_horizon=5)

    for m in MODEL_NAMES:
        fc_clean = forecast_from_fitted(f_clean, m, max_horizon=5)
        fc_poison = forecast_from_fitted(f_poison, m, max_horizon=5)
        for lvl in ("district_neighborhood", "super_zone", "school"):
            for key, ser_c in fc_clean[lvl].items():
                ser_p = fc_poison[lvl][key]
                np.testing.assert_allclose(ser_c.values, ser_p.values, atol=1e-12, rtol=1e-12)

    # Also test birth cutoff at origin=2017 where annual_births > 2016 must be ignored
    ab_2017_poison = inputs.annual_births.copy()
    ab_2017_poison.loc[ab_2017_poison.index >= 2017] = 50000.0
    oha_2017_poison = inputs.oha_county_births.copy()
    oha_2017_poison.loc[oha_2017_poison.index > 2017] = 500000.0
    b_clean = build_causal_births(inputs.annual_births, inputs.oha_county_births, origin_year=2017, max_birth_year_needed=2017)
    b_poison = build_causal_births(ab_2017_poison, oha_2017_poison, origin_year=2017, max_birth_year_needed=2017)
    pd.testing.assert_series_equal(b_clean, b_poison)


def test_empirical_bayes_shrinkage_and_kshare_normalization() -> None:
    """Tiny/noisy cohorts like Art Rutkin shrink toward parent cluster mean and K shares sum to 1."""
    inputs = load_model_inputs(PROCESSED_DIR)
    fitted = fit_all_models_at_origin(inputs, origin_year=2025, max_horizon=6)
    eb = fitted["models"]["gpr_empirical_bayes"]

    # K shares must form an exact probability simplex over all 11 schools
    assert abs(sum(eb["school_kshare"].values()) - 1.0) < 1e-12
    assert all(0.01 < v < 0.25 for v in eb["school_kshare"].values())

    # Art Rutkin had tiny N=16..22 cohorts in 2023-24 with raw 1.15-1.294 GPRs;
    # Empirical Bayes shrinkage must damp those cleanly toward West-Side cluster (~0.98..1.06).
    art_gprs = eb["school_gpr"]["Art Rutkin"]
    for tr, val in art_gprs.items():
        assert 0.96 <= val <= 1.07, f"Art Rutkin EB GPR {tr}={val} out of expected shrunk bounds"


def test_backtest_comparison_and_psu_flo_dominance() -> None:
    """Verify v1_backtest_comparison outputs and EB outperformance vs PSU/FLO."""
    bt_parquet = PROCESSED_DIR / "v1_backtest_comparison.parquet"
    bt_csv = PROCESSED_DIR / "v1_backtest_comparison.csv"
    assert bt_parquet.exists() and bt_csv.exists()

    summary = pd.read_parquet(bt_parquet)
    assert set(summary["evaluation_scope"].unique()) == {
        "rolling_ode_2012_2025",
        "head_to_head_vs_psu_flo_2015_2025",
        "live_2025_to_2026_prelim",
    }
    assert not summary["wape_pct"].isna().any()

    h2h = summary[
        (summary["evaluation_scope"] == "head_to_head_vs_psu_flo_2015_2025")
        & (summary["horizon_h"] == "all_h")
    ]
    for regime in ("ex_covid", "all_years"):
        for lvl in ("district_neighborhood", "super_zone", "school"):
            sub = h2h[(h2h["regime"] == regime) & (h2h["level"] == lvl)].set_index("model")
            assert sub.loc["gpr_empirical_bayes", "wape_pct"] < sub.loc["psu_flo_published", "wape_pct"]

    live = summary[summary["evaluation_scope"] == "live_2025_to_2026_prelim"]
    for lvl in ("district_neighborhood", "super_zone", "school"):
        sub = live[live["level"] == lvl].set_index("model")
        assert sub.loc["gpr_empirical_bayes", "wape_pct"] < sub.loc["naive_flat", "wape_pct"]
        assert sub.loc["gpr_empirical_bayes", "wape_pct"] <= sub.loc["flo_published_middle", "wape_pct"]


def test_empirical_interval_coverage_and_forecast_coherence() -> None:
    """Verify LOO coverage targets (~45-55% / ~75-85%), monotonic quantiles, and anchor raking."""
    fold_df, _ = run_rolling_backtest(PROCESSED_DIR)
    _, cov_df = compute_empirical_residual_quantiles(fold_df, model_name="gpr_empirical_bayes")

    for _, row in cov_df.iterrows():
        assert 45.0 <= row["realized_cov_50_pct"] <= 55.0, f"50% coverage missed: {row.to_dict()}"
        assert 75.0 <= row["realized_cov_80_pct"] <= 85.0, f"80% coverage missed: {row.to_dict()}"

    by_grade_path = PROCESSED_DIR / "v1_forecast_by_school_grade.parquet"
    k5_path = PROCESSED_DIR / "v1_forecast_k5_summary.parquet"
    assert by_grade_path.exists() and k5_path.exists()

    by_grade = pd.read_parquet(by_grade_path)
    k5 = pd.read_parquet(k5_path)
    prelim = pd.read_parquet(PROCESSED_DIR / "prelim_2026_27_enrollment.parquet")
    pre_sch = (
        prelim[prelim["school_category"] == "neighborhood_elem"]
        .set_index("canonical_school_name")["enrollment"]
        .astype(float)
    )

    # Check Base PIs monotonicity & equality p50 == point_forecast, while Low/High have NaN PIs
    base_rows = by_grade[by_grade["scenario"] == "Base"]
    assert (base_rows["p10"] <= base_rows["p25"] + 1e-9).all()
    assert (base_rows["p25"] <= base_rows["p50"] + 1e-9).all()
    assert (base_rows["p50"] <= base_rows["p75"] + 1e-9).all()
    assert (base_rows["p75"] <= base_rows["p90"] + 1e-9).all()
    np.testing.assert_allclose(base_rows["p50"], base_rows["point_forecast"], atol=1e-9)

    non_base = by_grade[by_grade["scenario"].isin(["Low", "High"])]
    assert non_base[["p10", "p25", "p50", "p75", "p90"]].isna().all().all()

    # Verify prelim_2026_27_anchor matches Fall 2026-27 school totals exactly
    pre_26 = k5[
        (k5["anchor"] == "prelim_2026_27_anchor")
        & (k5["fall_year"] == 2026)
        & (k5["entity_level"] == "school")
    ]
    for _, r in pre_26.iterrows():
        assert not r["is_forecast"]
        assert abs(r["point_forecast"] - pre_sch.loc[r["canonical_school_name"]]) < 1e-6

    # Verify exact grade & spatial additivity across all anchors, scenarios, years
    for (anchor, scen, yr), grp in by_grade.groupby(["anchor", "scenario", "fall_year"]):
        sch_g = grp[(grp["entity_level"] == "school") & (grp["grade"].isin(GRADES_K5))]
        sch_tot = grp[(grp["entity_level"] == "school") & (grp["grade"] == "K5_TOTAL")]
        dist_tot = grp[(grp["entity_level"] == "district_neighborhood") & (grp["grade"] == "K5_TOTAL")]

        assert len(sch_tot) == 11
        assert abs(sch_g["point_forecast"].sum() - sch_tot["point_forecast"].sum()) < 1e-6
        assert abs(sch_tot["point_forecast"].sum() - float(dist_tot["point_forecast"].iloc[0])) < 1e-6

        for s, gs in grp[grp["entity_level"] == "school"].groupby("canonical_school_name"):
            g_sum = gs[gs["grade"].isin(GRADES_K5)]["point_forecast"].sum()
            k5_val = float(gs[gs["grade"] == "K5_TOTAL"]["point_forecast"].iloc[0])
            assert abs(g_sum - k5_val) < 1e-6

        for zid, members in ALL_SUPER_ZONES.items():
            m_sum = sch_tot[sch_tot["canonical_school_name"].isin(members)]["point_forecast"].sum()
            z_val = float(
                grp[
                    (grp["entity_level"] == "super_zone")
                    & (grp["canonical_school_name"] == zid)
                    & (grp["grade"] == "K5_TOTAL")
                ]["point_forecast"].iloc[0]
            )
            assert abs(m_sum - z_val) < 1e-6
