from __future__ import annotations

from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd
from scipy import optimize, stats

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, GRADES_K5, PROCESSED_DIR
from ttsd_forecast.model.backtest import (
    GRADE_PAIRS,
    fit_all_models_at_origin,
    load_model_inputs,
    run_rolling_backtest,
)
from ttsd_forecast.model.cohort_v1 import (
    FORECAST_SCHOOL_YEARS,
    build_prelim_anchor_parameters,
    generate_v1_forecasts,
)

RECEIVING_SCHOOLS_TARGET: Final[tuple[str, ...]] = (
    "Art Rutkin",
    "Deer Creek",
    "Tualatin",
    "Edward Byrom",
    "Mary Woodward",
    "Charles F. Tigard",
)

REGIME_NAMES: Final[tuple[str, ...]] = (
    "Regime_A_Status_Quo",
    "Regime_B1_Direct_Implied_34_66",
    "Regime_B1_Direct_Sens_25_75",
    "Regime_B1_Direct_Sens_50_50",
    "Regime_B2_Full_Cascade",
)

VARIANT_NAMES: Final[tuple[str, ...]] = ("Low", "Base", "High", "p10", "p90")


def _build_b1_transfer_matrix(
    fall_year: int,
    ar_share_art_rutkin: float,
) -> dict[tuple[str, str], dict[str, float]]:
    """Transfer fraction f[(src, dst)][grade] for Regime B1 Direct Reassignment Only."""
    ar_share_dc = 1.0 - ar_share_art_rutkin
    flows: dict[tuple[str, str], dict[str, float]] = {}
    if fall_year == 2027:
        flows[("Alberta Rider", "Art Rutkin")] = {"K": ar_share_art_rutkin}
        flows[("Alberta Rider", "Deer Creek")] = {"K": ar_share_dc}
    elif fall_year >= 2028:
        flows[("Alberta Rider", "Art Rutkin")] = {g: ar_share_art_rutkin for g in GRADES_K5}
        flows[("Alberta Rider", "Deer Creek")] = {g: ar_share_dc for g in GRADES_K5}
    return flows


def _build_b2_transfer_matrix(
    fall_year: int,
    base_2026_grades: dict[str, pd.Series],
    prelim_df: pd.DataFrame,
) -> dict[tuple[str, str], dict[str, float]]:
    """Transfer fraction f[(src, dst)][grade] for Regime B2 Full Proposed Nov 2026 Cascade Plan.

    Models all 8 documented elementary boundary shifts (#1-#4, #6-#9 in closure_proposal_mapping):
      #1 Metzger -> Charles F. Tigard (74 K-1 English strand; 3-yr phase-in 2027-28..2029-30)
      #2 CFT -> Mary Woodward (77 K-3; 2027-28 K redirect, 2028-29+ full)
      #3 AR -> Art Rutkin (53 K-3; 34.42%; 2027-28 K redirect, 2028-29+ full closure)
      #4 AR -> Deer Creek (101 K-3; 65.58%; 2027-28 K redirect, 2028-29+ full closure)
      #6 Deer Creek -> Tualatin (77 K-3; 2027-28 K redirect, 2028-29+ full)
      #7 Bridgeport -> Tualatin (61 K-2 English strand; 2-yr phase-in 2027-28..2028-29)
      #8 Bridgeport -> Edward Byrom (21 K-2 English strand; 2-yr phase-in 2027-28..2028-29)
      #9 Tualatin -> Edward Byrom (38 K-3; 2027-28 K redirect, 2028-29+ full)
    """
    if fall_year <= 2026:
        return {}

    pre_m = prelim_df[prelim_df["school_category"] == "neighborhood_elem"].set_index(
        "canonical_school_name"
    )
    # English strand shares from Nov 2026 Closure Report p. 8
    metz_eng_share = float(
        pre_m.loc["Metzger", "english_strand_enrollment"] / pre_m.loc["Metzger", "enrollment"]
    )  # 257 / 519 = 0.495183
    bp_eng_share = float(
        pre_m.loc["Bridgeport", "english_strand_enrollment"] / pre_m.loc["Bridgeport", "enrollment"]
    )  # 207 / 476 = 0.434874
    bp_to_tua_share = bp_eng_share * (61.0 / 82.0)
    bp_to_byr_share = bp_eng_share * (21.0 / 82.0)

    # K-3 mover ratios from 2026-27 Base K-3 cohorts
    cft_k3 = float(base_2026_grades["Charles F. Tigard"][["K", "1", "2", "3"]].sum())
    dc_k3 = float(base_2026_grades["Deer Creek"][["K", "1", "2", "3"]].sum())
    tua_k3 = float(base_2026_grades["Tualatin"][["K", "1", "2", "3"]].sum())

    p_cft_mw = min(1.0, 77.0 / max(cft_k3, 1.0))
    p_dc_tua = min(1.0, 77.0 / max(dc_k3, 1.0))
    p_tua_byr = min(1.0, 38.0 / max(tua_k3, 1.0))
    p_ar_art = 53.0 / 154.0
    p_ar_dc = 101.0 / 154.0

    flows: dict[tuple[str, str], dict[str, float]] = {}

    if fall_year == 2027:
        # #1 Metzger -> CFT: K-1 English strand
        flows[("Metzger", "Charles F. Tigard")] = {"K": metz_eng_share, "1": metz_eng_share}
        # #2 CFT -> Woodward: incoming K
        flows[("Charles F. Tigard", "Mary Woodward")] = {"K": p_cft_mw}
        # #3 & #4 AR -> Art Rutkin / Deer Creek: incoming K
        flows[("Alberta Rider", "Art Rutkin")] = {"K": p_ar_art}
        flows[("Alberta Rider", "Deer Creek")] = {"K": p_ar_dc}
        # #6 Deer Creek -> Tualatin: incoming K
        flows[("Deer Creek", "Tualatin")] = {"K": p_dc_tua}
        # #7 & #8 Bridgeport -> Tualatin / Byrom: K-1 English strand
        flows[("Bridgeport", "Tualatin")] = {"K": bp_to_tua_share, "1": bp_to_tua_share}
        flows[("Bridgeport", "Edward Byrom")] = {"K": bp_to_byr_share, "1": bp_to_byr_share}
        # #9 Tualatin -> Byrom: incoming K
        flows[("Tualatin", "Edward Byrom")] = {"K": p_tua_byr}
    else:
        # #2, #3, #4, #6, #9 take full K..5 effect in 2028-29+
        flows[("Charles F. Tigard", "Mary Woodward")] = {g: p_cft_mw for g in GRADES_K5}
        flows[("Alberta Rider", "Art Rutkin")] = {g: p_ar_art for g in GRADES_K5}
        flows[("Alberta Rider", "Deer Creek")] = {g: p_ar_dc for g in GRADES_K5}
        flows[("Deer Creek", "Tualatin")] = {g: p_dc_tua for g in GRADES_K5}
        flows[("Tualatin", "Edward Byrom")] = {g: p_tua_byr for g in GRADES_K5}

        # #1 Metzger -> CFT: 3-yr phase-in (2028-29 K-3, 2029-30+ K-5)
        metz_grades = ("K", "1", "2", "3") if fall_year == 2028 else tuple(GRADES_K5)
        flows[("Metzger", "Charles F. Tigard")] = {g: metz_eng_share for g in metz_grades}

        # #7 & #8 Bridgeport -> Tualatin / Byrom: 2-yr phase-in (2028-29 K-4, 2029-30+ K-5)
        bp_grades = ("K", "1", "2", "3", "4") if fall_year == 2028 else tuple(GRADES_K5)
        flows[("Bridgeport", "Tualatin")] = {g: bp_to_tua_share for g in bp_grades}
        flows[("Bridgeport", "Edward Byrom")] = {g: bp_to_byr_share for g in bp_grades}

    return flows


def _apply_transfer_matrix(
    status_quo_grades: dict[str, pd.Series],
    flows: dict[tuple[str, str], dict[str, float]],
) -> dict[str, float]:
    """Apply column-stochastic origin->destination transfers strictly conserving total enrollment."""
    out = {s: 0.0 for s in CANONICAL_11_SCHOOLS}
    outbound_by_src_grade: dict[tuple[str, str], float] = {}
    for (src, dst), grade_map in flows.items():
        for g, frac in grade_map.items():
            outbound_by_src_grade[(src, g)] = outbound_by_src_grade.get((src, g), 0.0) + frac
            out[dst] += float(status_quo_grades[src][g]) * frac

    for (src, g), tot_frac in outbound_by_src_grade.items():
        if tot_frac > 1.0 + 1e-9:
            raise ValueError(f"Outbound transfer fraction > 1.0 for {src} grade {g}: {tot_frac}")

    for src in CANONICAL_11_SCHOOLS:
        for g in GRADES_K5:
            stay_frac = max(0.0, 1.0 - outbound_by_src_grade.get((src, g), 0.0))
            out[src] += float(status_quo_grades[src][g]) * stay_frac

    return out


def _extract_status_quo_grades_by_variant(
    by_grade_df: pd.DataFrame,
    anchor: str,
) -> dict[str, dict[int, dict[str, pd.Series]]]:
    """Build school x grade arrays for Low, Base, High, p10, p90 conserving K5_TOTAL."""
    sub = by_grade_df[
        (by_grade_df["anchor"] == anchor) & (by_grade_df["entity_level"] == "school")
    ].copy()
    result: dict[str, dict[int, dict[str, pd.Series]]] = {v: {} for v in VARIANT_NAMES}

    # Base grade series first
    base_sub = sub[(sub["scenario"] == "Base") & (sub["grade"].isin(GRADES_K5))]
    for yr, grp_y in base_sub.groupby("fall_year"):
        yr_int = int(yr)
        result["Base"][yr_int] = {}
        for s, grp_s in grp_y.groupby("canonical_school_name"):
            ser = grp_s.set_index("grade")["point_forecast"].reindex(list(GRADES_K5)).astype(float)
            result["Base"][yr_int][str(s)] = ser

    # Low & High grade series directly from scenario point_forecast
    for scen in ("Low", "High"):
        s_sub = sub[(sub["scenario"] == scen) & (sub["grade"].isin(GRADES_K5))]
        for yr, grp_y in s_sub.groupby("fall_year"):
            yr_int = int(yr)
            result[scen][yr_int] = {}
            for s, grp_s in grp_y.groupby("canonical_school_name"):
                ser = grp_s.set_index("grade")["point_forecast"].reindex(list(GRADES_K5)).astype(float)
                result[scen][yr_int][str(s)] = ser

    # p10 & p90: scale each school's Base grade distribution to match school-level K5_TOTAL p10 / p90
    base_k5 = sub[(sub["scenario"] == "Base") & (sub["grade"] == "K5_TOTAL")]
    for pcol in ("p10", "p90"):
        for yr, grp_y in base_k5.groupby("fall_year"):
            yr_int = int(yr)
            result[pcol][yr_int] = {}
            for _, row in grp_y.iterrows():
                s = str(row["canonical_school_name"])
                base_ser = result["Base"][yr_int][s]
                base_tot = float(base_ser.sum())
                target_tot = float(row[pcol])
                scale = target_tot / base_tot if base_tot > 0 else 1.0
                result[pcol][yr_int][s] = base_ser * scale

    return result


def solve_alberta_rider_tipping_points(
    processed_dir: Path = PROCESSED_DIR,
) -> pd.DataFrame:
    """Solve exact K-intake and GPR shifts needed for Alberta Rider to reach 70% (350) and 75% (375)
    of closure functional capacity (500) by 2031-32 under Status Quo (both anchors).
    """
    inputs = load_model_inputs(processed_dir)
    sc = pd.read_parquet(processed_dir / "school_capacities.parquet").set_index(
        "canonical_school_name"
    )
    cap_closure = float(sc.loc["Alberta Rider", "closure_functional_capacity"])  # 500
    cap_lrfp = float(sc.loc["Alberta Rider", "lrfp_2024_main_building_capacity"])  # 575

    fitted_25 = fit_all_models_at_origin(inputs, origin_year=2025, max_horizon=6)
    eb = fitted_25["models"]["gpr_empirical_bayes"]
    births = fitted_25["births"]
    obs_25 = fitted_25["obs_school_origin"]
    ar_gprs = eb["school_gpr"]["Alberta Rider"]

    # Build prelim 2026 raked grades for Alberta Rider
    pre_sch = (
        inputs.prelim_2026_27[inputs.prelim_2026_27["school_category"] == "neighborhood_elem"]
        .set_index("canonical_school_name")["enrollment"]
        .astype(float)
    )
    aud_26_all = {}
    for s in CANONICAL_11_SCHOOLS:
        nxt = pd.Series(index=list(GRADES_K5), dtype=float)
        nxt["K"] = eb["dist_kcap"] * float(births.loc[2021]) * eb["school_kshare"][s]
        for a, b in GRADE_PAIRS:
            nxt[b] = float(obs_25[s][a]) * float(eb["school_gpr"][s][f"{a}->{b}"])
        aud_26_all[s] = nxt
    raked_2026 = {
        s: aud_26_all[s] * float(pre_sch.loc[s] / aud_26_all[s].sum())
        for s in CANONICAL_11_SCHOOLS
    }
    kcap_pre, ksh_pre = build_prelim_anchor_parameters(inputs, fitted_25, raked_2026)

    def _simulate_ar_2031(
        start_grades: pd.Series,
        start_yr: int,
        base_kcap: float,
        base_kshare: float,
        k_override: float | None = None,
        delta_gpr: float = 0.0,
    ) -> tuple[float, float]:
        cur = start_grades.copy()
        base_k_list = []
        for yr in range(start_yr + 1, 2032):
            base_k = base_kcap * float(births.loc[yr - 5]) * base_kshare
            base_k_list.append(base_k)
            nxt = pd.Series(index=list(GRADES_K5), dtype=float)
            nxt["K"] = k_override if (k_override is not None and yr >= 2027) else base_k
            for a, b in GRADE_PAIRS:
                eff_r = max(0.0, float(ar_gprs[f"{a}->{b}"]) + (delta_gpr if yr >= 2027 else 0.0))
                nxt[b] = float(cur[a]) * eff_r
            cur = nxt
        return float(cur.sum()), float(np.mean(base_k_list[-5:]))

    rows: list[dict[str, Any]] = []
    anchor_setup = [
        ("prelim_2026_27_anchor", 2026, raked_2026["Alberta Rider"], kcap_pre, ksh_pre["Alberta Rider"]),
        ("audited_2025_26_anchor", 2025, obs_25["Alberta Rider"], eb["dist_kcap"], eb["school_kshare"]["Alberta Rider"]),
    ]

    for anchor_name, start_yr, start_ser, bkcap, bksh in anchor_setup:
        base_2031, base_avg_k = _simulate_ar_2031(start_ser, start_yr, bkcap, bksh)
        for cap_basis, cap_val in [
            ("closure_functional_capacity", cap_closure),
            ("lrfp_2024_main_building_capacity", cap_lrfp),
        ]:
            for target_util in (0.70, 0.75):
                target_students = target_util * cap_val
                k_req = float(
                    optimize.brentq(
                        lambda k: _simulate_ar_2031(
                            start_ser, start_yr, bkcap, bksh, k_override=k
                        )[0]
                        - target_students,
                        0.0,
                        300.0,
                    )
                )
                k_mult = k_req / base_avg_k
                dgpr_req = float(
                    optimize.brentq(
                        lambda dg: _simulate_ar_2031(
                            start_ser, start_yr, bkcap, bksh, delta_gpr=dg
                        )[0]
                        - target_students,
                        -0.25,
                        0.35,
                    )
                )
                rows.append(
                    {
                        "record_type": "tipping_point_ar_recovery",
                        "anchor": anchor_name,
                        "regime": "Regime_A_Status_Quo",
                        "canonical_school_name": "Alberta Rider",
                        "fall_year": 2031,
                        "school_year": "2031-32",
                        "capacity_basis": cap_basis,
                        "capacity_seats": cap_val,
                        "threshold_pct": round(100.0 * target_util, 1),
                        "target_headcount": target_students,
                        "base_projected_headcount": base_2031,
                        "base_avg_annual_k_intake": base_avg_k,
                        "required_annual_k_intake": k_req,
                        "required_k_pct_above_base": 100.0 * (k_mult - 1.0),
                        "required_gpr_shift_per_year": dgpr_req,
                        "notes": (
                            f"To reach {100*target_util:.0f}% ({target_students:.0f} students) by 2031-32 "
                            f"from Base {base_2031:.1f}, Alberta Rider needs {k_req:.1f} K/yr "
                            f"({100*(k_mult-1):+.1f}% vs Base {base_avg_k:.1f}/yr) OR {dgpr_req:+.4f}/yr GPR shift."
                        ),
                    }
                )
    return pd.DataFrame(rows)


def _empirical_breach_percentile(
    req_rel_upside: float,
    school_resids_at_h: np.ndarray,
) -> tuple[float, float, str]:
    """Invert rolling backtest school relative residual distribution to return exact empirical
    percentile (0-100) at which `req_rel_upside` is exceeded, plus smooth Normal z-percentile.
    """
    sorted_r = np.sort(school_resids_at_h)
    n = len(sorted_r)
    # Weibull plotting positions i / (n + 1) in [0, 1]
    probs = np.arange(1, n + 1, dtype=float) / (n + 1.0)
    if req_rel_upside <= sorted_r[0]:
        emp_cdf = probs[0] * 0.5
        flag = f"<= {100.0 * probs[0]:.1f}th pct (already breaches below minimum historical fold)"
    elif req_rel_upside >= sorted_r[-1]:
        emp_cdf = 1.0 - (1.0 - probs[-1]) * 0.5
        flag = f">= {100.0 * probs[-1]:.1f}th pct (exceeds max historical fold upside)"
    else:
        emp_cdf = float(np.interp(req_rel_upside, sorted_r, probs))
        flag = "within empirical backtest support"

    mu = float(np.mean(sorted_r))
    sd = float(np.std(sorted_r, ddof=1))
    norm_cdf = float(stats.norm.cdf((req_rel_upside - mu) / max(sd, 1e-6)))
    return 100.0 * emp_cdf, 100.0 * norm_cdf, flag


def solve_receiving_school_breach_percentiles(
    util_df: pd.DataFrame,
    fold_df: pd.DataFrame,
) -> pd.DataFrame:
    """Compute exact upside % and enrollment percentile where receiving schools breach 85%, 95%, 100%."""
    school_folds = fold_df[
        (fold_df["evaluation_scope"] == "rolling_ode_2012_2025")
        & (fold_df["model"] == "gpr_empirical_bayes")
        & (fold_df["level"] == "school")
    ]
    resids_by_h: dict[int, np.ndarray] = {
        int(h): grp["rel_residual"].to_numpy(dtype=float)
        for h, grp in school_folds.groupby("horizon_h")
    }

    target_regimes = [
        "Regime_B1_Direct_Implied_34_66",
        "Regime_B1_Direct_Sens_25_75",
        "Regime_B1_Direct_Sens_50_50",
        "Regime_B2_Full_Cascade",
    ]
    base_sub = util_df[
        (util_df["variant"] == "Base")
        & (util_df["regime"].isin(target_regimes))
        & (util_df["canonical_school_name"].isin(RECEIVING_SCHOOLS_TARGET))
        & (util_df["fall_year"] >= 2027)
    ].copy()

    rows: list[dict[str, Any]] = []
    for (anchor, regime, school), grp in base_sub.groupby(
        ["anchor", "regime", "canonical_school_name"]
    ):
        if regime.startswith("Regime_B1_") and school not in ("Art Rutkin", "Deer Creek"):
            continue
        # Evaluate at peak Base projected year during 2027-28..2031-32
        peak_idx = grp["headcount"].idxmax()
        pk = grp.loc[peak_idx]
        base_hc = float(pk["headcount"])
        h_val = min(5, max(1, int(pk["fall_year"]) - (2025 if anchor == "audited_2025_26_anchor" else 2026)))
        resids = resids_by_h[h_val]
        if int(pk["fall_year"]) == 2031 and anchor == "audited_2025_26_anchor":
            resids = resids * float(np.sqrt(6.0 / 5.0))

        for cap_basis, cap_col in [
            ("closure_functional_capacity", "closure_functional_capacity"),
            ("lrfp_2024_main_building_capacity", "lrfp_2024_main_building_capacity"),
        ]:
            cap_val = float(pk[cap_col])
            for thr in (0.85, 0.95, 1.00):
                target_hc = thr * cap_val
                req_upside = (target_hc / base_hc) - 1.0 if base_hc > 0 else np.inf
                emp_pct, norm_pct, support_flag = _empirical_breach_percentile(
                    req_upside, resids
                )
                rows.append(
                    {
                        "record_type": "tipping_point_receiving_breach",
                        "anchor": anchor,
                        "regime": regime,
                        "canonical_school_name": school,
                        "fall_year": int(pk["fall_year"]),
                        "school_year": str(pk["school_year"]),
                        "capacity_basis": cap_basis,
                        "capacity_seats": cap_val,
                        "threshold_pct": round(100.0 * thr, 1),
                        "target_headcount": target_hc,
                        "base_projected_headcount": base_hc,
                        "required_upside_pct_above_base": 100.0 * req_upside,
                        "breach_percentile_empirical": emp_pct,
                        "breach_percentile_normal_approx": norm_pct,
                        "notes": (
                            f"Peak year {pk['school_year']} Base={base_hc:.1f} vs "
                            f"{100*thr:.0f}% threshold ({target_hc:.1f} of {cap_val:.0f}): "
                            f"upside needed = {100*req_upside:+.1f}% (empirical {emp_pct:.1f}th pct; {support_flag})."
                        ),
                    }
                )
    return pd.DataFrame(rows)


def run_capacity_stress_test(
    processed_dir: Path = PROCESSED_DIR,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Run Task 3 capacity & utilization stress test across Regimes A, B1 (+sens), and B2."""
    fold_df, _ = run_rolling_backtest(processed_dir=processed_dir)
    by_grade_df, _, _, _ = generate_v1_forecasts(processed_dir=processed_dir, fold_df=fold_df)

    sc = pd.read_parquet(processed_dir / "school_capacities.parquet").set_index(
        "canonical_school_name"
    )
    prelim_df = pd.read_parquet(processed_dir / "prelim_2026_27_enrollment.parquet")

    util_rows: list[dict[str, Any]] = []
    ar_cap_closure = float(sc.loc["Alberta Rider", "closure_functional_capacity"])

    for anchor in ("prelim_2026_27_anchor", "audited_2025_26_anchor"):
        sq_by_variant = _extract_status_quo_grades_by_variant(by_grade_df, anchor)
        base_2026_grades = sq_by_variant["Base"][2026]

        for variant in VARIANT_NAMES:
            for yr in range(2026, 2032):
                sy = FORECAST_SCHOOL_YEARS[yr]
                sq_grades = sq_by_variant[variant][yr]
                sq_tot_expected = float(sum(sq_grades[s].sum() for s in CANONICAL_11_SCHOOLS))

                regime_flows: dict[str, dict[tuple[str, str], dict[str, float]]] = {
                    "Regime_A_Status_Quo": {},
                    "Regime_B1_Direct_Implied_34_66": _build_b1_transfer_matrix(yr, 53.0 / 154.0),
                    "Regime_B1_Direct_Sens_25_75": _build_b1_transfer_matrix(yr, 0.25),
                    "Regime_B1_Direct_Sens_50_50": _build_b1_transfer_matrix(yr, 0.50),
                    "Regime_B2_Full_Cascade": _build_b2_transfer_matrix(
                        yr, base_2026_grades, prelim_df
                    ),
                }

                for regime_name, flows in regime_flows.items():
                    sch_hc = _apply_transfer_matrix(sq_grades, flows)
                    reg_tot = float(sum(sch_hc.values()))
                    if abs(reg_tot - sq_tot_expected) > 1e-6:
                        raise AssertionError(
                            f"Conservation violated for {anchor}/{variant}/{yr}/{regime_name}: "
                            f"{reg_tot} != {sq_tot_expected}"
                        )

                    for s in CANONICAL_11_SCHOOLS:
                        hc = float(sch_hc[s])
                        cap_c = float(sc.loc[s, "closure_functional_capacity"])
                        cap_l_main = float(sc.loc[s, "lrfp_2024_main_building_capacity"])
                        cap_l_port = float(sc.loc[s, "lrfp_2024_capacity_with_portables"])

                        is_closed = (
                            regime_name != "Regime_A_Status_Quo"
                            and yr >= 2028
                            and s == "Alberta Rider"
                        )
                        u_c = 100.0 * hc / cap_c if not is_closed else 0.0
                        u_lm = 100.0 * hc / cap_l_main if not is_closed else 0.0
                        u_lp = 100.0 * hc / cap_l_port if not is_closed else 0.0

                        swing_note = ""
                        swing_ar_util = np.nan
                        if regime_name == "Regime_B2_Full_Cascade":
                            if yr == 2028 and s == "Durham":
                                swing_ar_util = 100.0 * hc / ar_cap_closure
                                swing_note = (
                                    f"2028-29 Durham Swing Space at Alberta Rider building (cap=500): "
                                    f"{hc:.1f} students ({swing_ar_util:.1f}% of AR functional cap) during Durham bond remodel."
                                )
                            elif yr == 2029 and s == "Bridgeport":
                                swing_ar_util = 100.0 * hc / ar_cap_closure
                                swing_note = (
                                    f"2029-30 Bridgeport Swing Space at Alberta Rider building (cap=500): "
                                    f"{hc:.1f} students ({swing_ar_util:.1f}% of AR functional cap) during Bridgeport bond remodel."
                                )
                            elif yr == 2028 and s == "Alberta Rider":
                                swing_note = "Closed as neighborhood school; hosts Durham ES 2028-29 swing space."
                            elif yr == 2029 and s == "Alberta Rider":
                                swing_note = "Closed as neighborhood school; hosts Bridgeport ES 2029-30 swing space."
                            elif s in ("Metzger", "Bridgeport") and yr >= 2029:
                                swing_note = (
                                    "Fixed-cohort boundary transfer shifts 100% of existing English strand out; "
                                    "excludes speculative district-wide TWI opt-in backfill (Closure Report p.54**)."
                                )

                        util_rows.append(
                            {
                                "record_type": "utilization",
                                "anchor": anchor,
                                "regime": regime_name,
                                "variant": variant,
                                "canonical_school_name": s,
                                "school_year": sy,
                                "fall_year": yr,
                                "headcount": hc,
                                "status_quo_headcount": float(sq_grades[s].sum()),
                                "net_transfer_headcount": hc - float(sq_grades[s].sum()),
                                "district_total_headcount": reg_tot,
                                "is_school_closed": is_closed,
                                "closure_functional_capacity": cap_c,
                                "utilization_closure_pct": u_c,
                                "headroom_closure": cap_c - hc,
                                "breach_85_closure": (not is_closed) and (u_c >= 85.0),
                                "breach_95_closure": (not is_closed) and (u_c >= 95.0),
                                "breach_100_closure": (not is_closed) and (u_c >= 100.0),
                                "under_70_closure": (not is_closed) and (u_c < 70.0),
                                "lrfp_2024_main_building_capacity": cap_l_main,
                                "utilization_lrfp_main_pct": u_lm,
                                "breach_85_lrfp_main": (not is_closed) and (u_lm >= 85.0),
                                "breach_95_lrfp_main": (not is_closed) and (u_lm >= 95.0),
                                "breach_100_lrfp_main": (not is_closed) and (u_lm >= 100.0),
                                "lrfp_2024_capacity_with_portables": cap_l_port,
                                "utilization_lrfp_with_portables_pct": u_lp,
                                "swing_site_ar_facility_util_pct": swing_ar_util,
                                "notes": swing_note,
                            }
                        )

    util_df = pd.DataFrame(util_rows)
    bool_cols = [
        "is_school_closed",
        "breach_85_closure",
        "breach_95_closure",
        "breach_100_closure",
        "under_70_closure",
        "breach_85_lrfp_main",
        "breach_95_lrfp_main",
        "breach_100_lrfp_main",
    ]
    for col in bool_cols:
        util_df[col] = util_df[col].astype("boolean")

    ar_tip_df = solve_alberta_rider_tipping_points(processed_dir=processed_dir)
    rec_tip_df = solve_receiving_school_breach_percentiles(util_df=util_df, fold_df=fold_df)

    # Combine utilization grid and tipping point rows cleanly into v1_capacity_stress_test
    combined_df = pd.concat([util_df, ar_tip_df, rec_tip_df], ignore_index=True)
    for col in bool_cols:
        combined_df[col] = combined_df[col].astype("boolean")
    return combined_df, ar_tip_df, rec_tip_df


def run_all(
    processed_dir: Path = PROCESSED_DIR,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Run capacity stress test and save `v1_capacity_stress_test.{parquet,csv}`."""
    combined_df, ar_tip_df, rec_tip_df = run_capacity_stress_test(processed_dir=processed_dir)
    combined_df.to_parquet(processed_dir / "v1_capacity_stress_test.parquet", index=False)
    combined_df.to_csv(processed_dir / "v1_capacity_stress_test.csv", index=False)
    return combined_df, ar_tip_df, rec_tip_df


if __name__ == "__main__":
    combined, ar_tip, rec_tip = run_all()
    util = combined[combined["record_type"] == "utilization"]
    print("=== Prelim Anchor Base 2028-29 & 2031-32 Utilization (%) across Regimes ===")
    sub = util[
        (util["anchor"] == "prelim_2026_27_anchor")
        & (util["variant"] == "Base")
        & (util["fall_year"].isin([2028, 2031]))
    ]
    print(
        sub.pivot(
            index=["fall_year", "canonical_school_name"],
            columns="regime",
            values="utilization_closure_pct",
        )[
            [
                "Regime_A_Status_Quo",
                "Regime_B1_Direct_Implied_34_66",
                "Regime_B1_Direct_Sens_25_75",
                "Regime_B1_Direct_Sens_50_50",
                "Regime_B2_Full_Cascade",
            ]
        ]
        .round(1)
        .to_string()
    )
    print("\n=== Alberta Rider Tipping Points ===")
    print(ar_tip[["anchor", "capacity_basis", "threshold_pct", "base_projected_headcount", "required_annual_k_intake", "required_k_pct_above_base", "required_gpr_shift_per_year"]].round(3).to_string(index=False))
    print("\n=== Receiving School Breach Percentiles (Prelim Anchor, Closure Capacity) ===")
    rsub = rec_tip[
        (rec_tip["anchor"] == "prelim_2026_27_anchor")
        & (rec_tip["capacity_basis"] == "closure_functional_capacity")
        & (rec_tip["regime"].isin(["Regime_B1_Direct_Implied_34_66", "Regime_B2_Full_Cascade"]))
    ]
    print(rsub[["regime", "canonical_school_name", "school_year", "threshold_pct", "base_projected_headcount", "capacity_seats", "required_upside_pct_above_base", "breach_percentile_empirical"]].round(1).to_string(index=False))
