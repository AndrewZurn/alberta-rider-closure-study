from __future__ import annotations

from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd

from ttsd_forecast.capacity.stress_test import (
    RECEIVING_SCHOOLS_TARGET,
    _apply_transfer_matrix,
    _build_b1_transfer_matrix,
    _build_b2_transfer_matrix,
    _empirical_breach_percentile,
    _extract_status_quo_grades_by_variant,
)
from ttsd_forecast.config import CANONICAL_11_SCHOOLS, GRADES_K5, PROCESSED_DIR
from ttsd_forecast.model.backtest import run_rolling_backtest
from ttsd_forecast.model.cohort_v1 import FORECAST_SCHOOL_YEARS
from ttsd_forecast.model.housing_yield_v2 import ALL_V2_YEARS, generate_v2_forecasts_and_decomposition

V2_STRESS_VARIANTS: Final[tuple[str, ...]] = (
    "v1_Base",
    "v2_Conservative",
    "v2_Base",
    "v2_Aggressive",
    "v2_Base_p90",
    "v2_SGR_plus30",
)

V2_REGIME_NAMES: Final[tuple[str, ...]] = (
    "Regime_A_Status_Quo",
    "Regime_B1_Direct_Implied_34_66",
    "Regime_B2_Full_Cascade",
    "Regime_B2_Proportional_Sens",
)


def _build_v2_grade_matrices(
    processed_dir: Path,
    v2_summary_df: pd.DataFrame,
) -> tuple[
    dict[str, dict[int, dict[str, pd.Series]]],
    dict[str, dict[int, dict[str, pd.Series]]],
    dict[int, dict[str, pd.Series]],
]:
    """Construct Status Quo school x grade matrices decomposed into (v1_part, housing_part)."""
    by_grade_v1 = pd.read_parquet(processed_dir / "v1_forecast_by_school_grade.parquet")
    v1_sq = _extract_status_quo_grades_by_variant(by_grade_v1, anchor="prelim_2026_27_anchor")
    v1_base_grades = v1_sq["Base"]
    base_2026_grades = v1_base_grades[2026]

    sum_idx = v2_summary_df[v2_summary_df["entity_level"] == "school"].set_index(
        ["variant", "canonical_school_name", "fall_year"]
    )

    v1_part_map: dict[str, dict[int, dict[str, pd.Series]]] = {v: {} for v in V2_STRESS_VARIANTS}
    housing_part_map: dict[str, dict[int, dict[str, pd.Series]]] = {
        v: {} for v in V2_STRESS_VARIANTS
    }

    variant_lookup = {
        "v1_Base": "v1_Base",
        "v2_Conservative": "v2_Conservative",
        "v2_Base": "v2_Base",
        "v2_Aggressive": "v2_Aggressive",
        "v2_SGR_plus30": "v2_Base_SGR_plus30",
    }

    for yr in ALL_V2_YEARS:
        for var in V2_STRESS_VARIANTS:
            v1_part_map[var][yr] = {}
            housing_part_map[var][yr] = {}
            for s in CANONICAL_11_SCHOOLS:
                v1_ser = v1_base_grades[yr][s].copy()
                if var == "v2_Base_p90":
                    row_b = sum_idx.loc[("v2_Base", s, yr)]
                    v2_base_pt = float(row_b["point_forecast"])
                    v2_p90 = float(row_b["p90"])
                    scale = v2_p90 / v2_base_pt if v2_base_pt > 0 else 1.0
                    excess = float(row_b["incremental_housing_yield_applied"])
                    v1_part_map[var][yr][s] = v1_ser * scale
                    housing_part_map[var][yr][s] = pd.Series(
                        (excess * scale) / 6.0, index=list(GRADES_K5), dtype=float
                    )
                else:
                    row_v = sum_idx.loc[(variant_lookup[var], s, yr)]
                    excess = float(row_v["incremental_housing_yield_applied"])
                    v1_part_map[var][yr][s] = v1_ser
                    housing_part_map[var][yr][s] = pd.Series(
                        excess / 6.0, index=list(GRADES_K5), dtype=float
                    )

    return v1_part_map, housing_part_map, base_2026_grades


def _apply_b2_spatial_pinned(
    v1_part: dict[str, pd.Series],
    housing_part: dict[str, pd.Series],
    yr: int,
    base_2026_grades: dict[str, pd.Series],
    prelim_df: pd.DataFrame,
) -> dict[str, float]:
    """Apply Regime B2 Cascade transfers to baseline population while pinning new housing
    growth (Kingston Terrace -> Deer Creek, River Terrace -> Art Rutkin) to true post-2028 zones.
    Alberta Rider's small Aggressive pipeline follows AR's 34.42%/65.58% closure reassignment.
    """
    b2_flows = _build_b2_transfer_matrix(yr, base_2026_grades, prelim_df)
    v1_hc = _apply_transfer_matrix(v1_part, b2_flows)
    ar_flows = _build_b1_transfer_matrix(yr, 53.0 / 154.0)
    housing_hc = _apply_transfer_matrix(housing_part, ar_flows)
    return {s: v1_hc[s] + housing_hc[s] for s in CANONICAL_11_SCHOOLS}


def _solve_v2_receiving_breaches(
    util_df: pd.DataFrame,
    fold_df: pd.DataFrame,
) -> pd.DataFrame:
    """Compute empirical breach percentiles for receiving schools under v2_Base."""
    school_folds = fold_df[
        (fold_df["evaluation_scope"] == "rolling_ode_2012_2025")
        & (fold_df["model"] == "gpr_empirical_bayes")
        & (fold_df["level"] == "school")
    ]
    resids_by_h = {
        int(h): grp["rel_residual"].to_numpy(dtype=float)
        for h, grp in school_folds.groupby("horizon_h")
    }
    target_regimes = (
        "Regime_A_Status_Quo",
        "Regime_B1_Direct_Implied_34_66",
        "Regime_B2_Full_Cascade",
    )
    sub = util_df[
        (util_df["variant"] == "v2_Base")
        & (util_df["regime"].isin(target_regimes))
        & (util_df["canonical_school_name"].isin(RECEIVING_SCHOOLS_TARGET))
        & (util_df["fall_year"] >= 2027)
    ].copy()

    rows: list[dict[str, Any]] = []
    for (regime, school), grp in sub.groupby(["regime", "canonical_school_name"]):
        if regime == "Regime_A_Status_Quo" and school not in ("Art Rutkin", "Deer Creek"):
            continue
        if regime == "Regime_B1_Direct_Implied_34_66" and school not in ("Art Rutkin", "Deer Creek"):
            continue
        pk = grp.loc[grp["headcount"].idxmax()]
        base_hc = float(pk["headcount"])
        h_val = min(5, max(1, int(pk["fall_year"]) - 2026))
        resids = resids_by_h[h_val]
        for cap_basis, cap_col in (
            ("closure_functional_capacity", "closure_functional_capacity"),
            ("lrfp_2024_main_building_capacity", "lrfp_2024_main_building_capacity"),
        ):
            cap_val = float(pk[cap_col])
            for thr in (0.85, 0.95, 1.00):
                target_hc = thr * cap_val
                req_upside = (target_hc / base_hc) - 1.0 if base_hc > 0 else np.inf
                emp_pct, norm_pct, support_flag = _empirical_breach_percentile(
                    req_upside, resids
                )
                rows.append(
                    {
                        "record_type": "tipping_point_v2_receiving_breach",
                        "anchor": "prelim_2026_27_anchor",
                        "regime": regime,
                        "variant": "v2_Base",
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
                            f"v2_Base peak {pk['school_year']}={base_hc:.1f} vs {100*thr:.0f}% "
                            f"({target_hc:.1f} of {cap_val:.0f}): upside={100*req_upside:+.1f}% "
                            f"(empirical {emp_pct:.1f}th pct; {support_flag})."
                        ),
                    }
                )
    return pd.DataFrame(rows)


def run_v2_capacity_stress_test(
    processed_dir: Path = PROCESSED_DIR,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run v2 housing-adjusted capacity stress test across A, B1 (34.42/65.58), and B2."""
    fold_df, _ = run_rolling_backtest(processed_dir=processed_dir)
    _, v2_summary_df, _, _ = generate_v2_forecasts_and_decomposition(
        processed_dir=processed_dir, fold_df=fold_df
    )

    sc = pd.read_parquet(processed_dir / "school_capacities.parquet").set_index(
        "canonical_school_name"
    )
    prelim_df = pd.read_parquet(processed_dir / "prelim_2026_27_enrollment.parquet")
    ar_cap_closure = float(sc.loc["Alberta Rider", "closure_functional_capacity"])

    v1_part_map, housing_part_map, base_2026_grades = _build_v2_grade_matrices(
        processed_dir=processed_dir, v2_summary_df=v2_summary_df
    )

    util_rows: list[dict[str, Any]] = []
    for var in V2_STRESS_VARIANTS:
        for yr in ALL_V2_YEARS:
            sy = FORECAST_SCHOOL_YEARS[yr]
            v1_part = v1_part_map[var][yr]
            housing_part = housing_part_map[var][yr]
            sq_grades = {s: v1_part[s] + housing_part[s] for s in CANONICAL_11_SCHOOLS}
            sq_tot_expected = float(sum(sq_grades[s].sum() for s in CANONICAL_11_SCHOOLS))

            regime_headcounts: dict[str, dict[str, float]] = {
                "Regime_A_Status_Quo": {s: float(sq_grades[s].sum()) for s in CANONICAL_11_SCHOOLS},
                "Regime_B1_Direct_Implied_34_66": _apply_transfer_matrix(
                    sq_grades, _build_b1_transfer_matrix(yr, 53.0 / 154.0)
                ),
                "Regime_B2_Full_Cascade": _apply_b2_spatial_pinned(
                    v1_part, housing_part, yr, base_2026_grades, prelim_df
                ),
                "Regime_B2_Proportional_Sens": _apply_transfer_matrix(
                    sq_grades, _build_b2_transfer_matrix(yr, base_2026_grades, prelim_df)
                ),
            }

            for regime_name in V2_REGIME_NAMES:
                sch_hc = regime_headcounts[regime_name]
                reg_tot = float(sum(sch_hc.values()))
                if abs(reg_tot - sq_tot_expected) > 1e-6:
                    raise AssertionError(
                        f"Conservation violated for {var}/{yr}/{regime_name}: "
                        f"{reg_tot} != {sq_tot_expected}"
                    )

                for s in CANONICAL_11_SCHOOLS:
                    hc = float(sch_hc[s])
                    sq_hc = float(sq_grades[s].sum())
                    h_hc = float(housing_part[s].sum())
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
                    if regime_name in ("Regime_B2_Full_Cascade", "Regime_B2_Proportional_Sens"):
                        if yr == 2028 and s == "Durham":
                            swing_ar_util = 100.0 * hc / ar_cap_closure
                            swing_note = (
                                f"2028-29 Durham Swing Space at Alberta Rider building (cap=500): "
                                f"{hc:.1f} students ({swing_ar_util:.1f}% of AR functional cap)."
                            )
                        elif yr == 2029 and s == "Bridgeport":
                            swing_ar_util = 100.0 * hc / ar_cap_closure
                            swing_note = (
                                f"2029-30 Bridgeport Swing Space at Alberta Rider building (cap=500): "
                                f"{hc:.1f} students ({swing_ar_util:.1f}% of AR functional cap)."
                            )
                        elif yr == 2028 and s == "Alberta Rider":
                            swing_note = "Closed as neighborhood school; hosts Durham ES 2028-29 swing space."
                        elif yr == 2029 and s == "Alberta Rider":
                            swing_note = "Closed as neighborhood school; hosts Bridgeport ES 2029-30 swing space."
                        elif s == "Deer Creek" and yr >= 2028 and regime_name == "Regime_B2_Full_Cascade":
                            swing_note = (
                                "Kingston Terrace (west King City) growth pinned to retained Deer Creek zone; "
                                "only baseline eastern sliver (77 K-3) shifts to Tualatin."
                            )
                        elif s == "Deer Creek" and yr >= 2028 and regime_name == "Regime_B2_Proportional_Sens":
                            swing_note = (
                                "Proportional B2 sensitivity: transfers 37.7% of Kingston Terrace growth "
                                "to Tualatin alongside eastern sliver."
                            )

                    util_rows.append(
                        {
                            "record_type": "utilization",
                            "anchor": "prelim_2026_27_anchor",
                            "regime": regime_name,
                            "variant": var,
                            "canonical_school_name": s,
                            "school_year": sy,
                            "fall_year": yr,
                            "headcount": hc,
                            "v1_base_status_quo_headcount": float(v1_part[s].sum()) if var != "v2_Base_p90" else float(v1_part_map["v2_Base"][yr][s].sum()),
                            "status_quo_headcount": sq_hc,
                            "incremental_housing_yield_sq": h_hc,
                            "net_transfer_headcount": hc - sq_hc,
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

    breach_df = _solve_v2_receiving_breaches(util_df=util_df, fold_df=fold_df)
    combined_df = pd.concat([util_df, breach_df], ignore_index=True)
    for col in bool_cols:
        combined_df[col] = combined_df[col].astype("boolean")
    return combined_df, breach_df


def run_all(processed_dir: Path = PROCESSED_DIR) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run v2 housing-adjusted capacity stress test and save `v2_capacity_stress_test.{parquet,csv}`."""
    combined_df, breach_df = run_v2_capacity_stress_test(processed_dir=processed_dir)
    combined_df.to_parquet(processed_dir / "v2_capacity_stress_test.parquet", index=False)
    combined_df.to_csv(processed_dir / "v2_capacity_stress_test.csv", index=False)
    return combined_df, breach_df


if __name__ == "__main__":
    combined, breaches = run_all()
    util = combined[combined["record_type"] == "utilization"]
    print("=== 2031-32 Utilization (%) for Spotlight Schools across Variants & Regimes ===")
    sub = util[
        (util["fall_year"] == 2031)
        & (util["canonical_school_name"].isin(["Alberta Rider", "Art Rutkin", "Deer Creek", "Tualatin", "Metzger", "Mary Woodward", "Edward Byrom"]))
    ]
    print(
        sub.pivot_table(
            index=["canonical_school_name", "regime"],
            columns="variant",
            values="utilization_closure_pct",
        )[list(V2_STRESS_VARIANTS)]
        .round(1)
        .to_string()
    )
    print("\n=== v2_Base Peak Receiving School Breach Percentiles ===")
    bsub = breaches[breaches["capacity_basis"] == "closure_functional_capacity"]
    print(
        bsub[
            [
                "regime",
                "canonical_school_name",
                "school_year",
                "threshold_pct",
                "base_projected_headcount",
                "capacity_seats",
                "required_upside_pct_above_base",
                "breach_percentile_empirical",
            ]
        ]
        .round(1)
        .to_string(index=False)
    )
