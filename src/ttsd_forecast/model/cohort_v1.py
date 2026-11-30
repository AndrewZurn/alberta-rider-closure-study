from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, GRADES_K5, PROCESSED_DIR
from ttsd_forecast.model.backtest import (
    GRADE_PAIRS,
    SCHOOL_BREAK_YEARS,
    SUPER_ZONE_MEMBERS,
    ModelInputs,
    compute_empirical_residual_quantiles,
    fit_all_models_at_origin,
    load_model_inputs,
    run_rolling_backtest,
)

FORECAST_SCHOOL_YEARS: Final[dict[int, str]] = {
    2026: "2026-27",
    2027: "2027-28",
    2028: "2028-29",
    2029: "2029-30",
    2030: "2030-31",
    2031: "2031-32",
}

ALL_SUPER_ZONES: Final[dict[str, tuple[str, ...]]] = {
    **SUPER_ZONE_MEMBERS,
    "alberta_art_rutkin": ("Alberta Rider", "Art Rutkin"),
}


@dataclass(frozen=True)
class ScenarioSpec:
    name: str
    delta_k_cap: float
    delta_gpr: float
    description: str


SCENARIO_SPECS: Final[tuple[ScenarioSpec, ...]] = (
    ScenarioSpec(
        name="Low",
        delta_k_cap=-0.04,
        delta_gpr=-0.008,
        description="Continued K-capture softness (-4.0 pp vs Base) and mild net out-migration drift (-0.8 pp/yr GPR).",
    ),
    ScenarioSpec(
        name="Base",
        delta_k_cap=0.0,
        delta_gpr=0.0,
        description="Empirical Bayes hierarchical GPRs with recency-weighted ex-COVID birth-lagged K capture and damped post-split K shares.",
    ),
    ScenarioSpec(
        name="High",
        delta_k_cap=0.04,
        delta_gpr=0.008,
        description="Partial K-capture rebound (+4.0 pp vs Base) and housing/infill family in-migration drift (+0.8 pp/yr GPR).",
    ),
)


def _roll_school_matrix(
    start_grades: dict[str, pd.Series],
    start_year: int,
    target_years: list[int],
    births: pd.Series,
    k_cap: float,
    k_shares: dict[str, float],
    school_gprs: dict[str, dict[str, float]],
    delta_k_cap: float,
    delta_gpr: float,
) -> dict[int, dict[str, pd.Series]]:
    cur = {s: start_grades[s].copy() for s in CANONICAL_11_SCHOOLS}
    out: dict[int, dict[str, pd.Series]] = {}
    eff_kcap = max(0.0, k_cap + delta_k_cap)
    for yr in target_years:
        if yr == start_year:
            out[yr] = {s: cur[s].copy() for s in CANONICAL_11_SCHOOLS}
            continue
        k_dist = eff_kcap * float(births.loc[yr - 5])
        yr_map: dict[str, pd.Series] = {}
        for s in CANONICAL_11_SCHOOLS:
            nxt = pd.Series(index=list(GRADES_K5), dtype=float)
            nxt["K"] = k_dist * float(k_shares[s])
            for a, b in GRADE_PAIRS:
                nxt[b] = float(cur[s][a]) * max(0.0, float(school_gprs[s][f"{a}->{b}"]) + delta_gpr)
            yr_map[s] = nxt
            cur[s] = nxt
        out[yr] = yr_map
    return out


def build_prelim_anchor_parameters(
    inputs: ModelInputs,
    fitted_2025: dict[str, Any],
    raked_2026_grades: dict[str, pd.Series],
) -> tuple[float, dict[str, float]]:
    """Update K-capture and damped post-split K-shares using raked Fall 2026-27 totals."""
    eb = fitted_2025["models"]["gpr_empirical_bayes"]
    births = fitted_2025["births"]
    obs_dist = inputs.obs_district_grade
    obs_sch = inputs.obs_school_grade

    k_raked_2026 = float(sum(raked_2026_grades[s]["K"] for s in CANONICAL_11_SCHOOLS))
    kcap_2026_imp = k_raked_2026 / float(births.loc[2021])

    exc_years = [int(y) for y in obs_dist.index if int(y) != 2020][-4:] + [2026]
    kcap_vals = [
        float(obs_dist.loc[y, "K"] / births.loc[y - 5]) for y in exc_years[:-1]
    ] + [kcap_2026_imp]
    w_kp = np.array([0.55 ** (2026 - y) for y in exc_years], dtype=float)
    w_kp /= w_kp.sum()
    kcap_pre = float(np.sum(w_kp * np.array(kcap_vals, dtype=float)))

    ksh_pre: dict[str, float] = {}
    k2_tot_26 = float(
        sum(raked_2026_grades[s][["K", "1", "2"]].sum() for s in CANONICAL_11_SCHOOLS)
    )
    for s in CANONICAL_11_SCHOOLS:
        s_df = obs_sch.xs(s, level="canonical_school_name").sort_index()
        breaks = set(SCHOOL_BREAK_YEARS.get(s, ()))
        last_brk = max([y for y in breaks if y <= 2025], default=0)
        post_yrs = [
            int(y)
            for y in s_df.index
            if int(y) >= last_brk and (int(y) != 2020 or last_brk == 2020)
        ][-3:]
        yrs_all = post_yrs + [2026]
        shs = [float(s_df.loc[y, "K"] / obs_dist.loc[y, "K"]) for y in post_yrs] + [
            float(raked_2026_grades[s]["K"] / k_raked_2026)
        ]
        ws = np.array([0.65 ** (2026 - y) for y in yrs_all], dtype=float)
        ws /= ws.sum()
        sh_raw = float(np.sum(ws * np.array(shs, dtype=float)))
        sh_k2 = float(raked_2026_grades[s][["K", "1", "2"]].sum() / k2_tot_26)
        alpha = len(yrs_all) / (len(yrs_all) + 1.5)
        ksh_pre[s] = float(alpha * sh_raw + (1.0 - alpha) * sh_k2)

    tot = sum(ksh_pre.values())
    ksh_pre = {s: v / tot for s, v in ksh_pre.items()}
    return kcap_pre, ksh_pre


def generate_v1_forecasts(
    processed_dir: Path = PROCESSED_DIR,
    fold_df: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Generate independent v1 K-5 forecasts (2026-27 to 2031-32) under both baseline anchors."""
    inputs = load_model_inputs(processed_dir)
    if fold_df is None:
        fold_df, _ = run_rolling_backtest(processed_dir=processed_dir)

    quant_df, cov_df = compute_empirical_residual_quantiles(
        fold_df, model_name="gpr_empirical_bayes"
    )
    q_lookup: dict[tuple[str, int], dict[str, float]] = {
        (str(r["level"]), int(r["horizon_h"])): {
            "q10": float(r["q10"]),
            "q25": float(r["q25"]),
            "q50": float(r["q50"]),
            "q75": float(r["q75"]),
            "q90": float(r["q90"]),
        }
        for _, r in quant_df.iterrows()
    }
    cov_lookup: dict[str, tuple[float, float]] = {
        str(r["level"]): (float(r["realized_cov_50_pct"]), float(r["realized_cov_80_pct"]))
        for _, r in cov_df.iterrows()
    }

    # Fit pure audited 2025-26 anchor (max_horizon=6 -> 2031-32)
    fitted_25 = fit_all_models_at_origin(inputs, origin_year=2025, max_horizon=6)
    eb = fitted_25["models"]["gpr_empirical_bayes"]
    births = fitted_25["births"]
    obs_25 = fitted_25["obs_school_origin"]

    # Base 2026-27 audited projection -> raked to match prelim_2026_27_enrollment
    pre_sch = (
        inputs.prelim_2026_27[inputs.prelim_2026_27["school_category"] == "neighborhood_elem"]
        .set_index("canonical_school_name")["enrollment"]
        .astype(float)
    )
    aud_base_26 = _roll_school_matrix(
        start_grades=obs_25,
        start_year=2025,
        target_years=[2026],
        births=births,
        k_cap=eb["dist_kcap"],
        k_shares=eb["school_kshare"],
        school_gprs=eb["school_gpr"],
        delta_k_cap=0.0,
        delta_gpr=0.0,
    )[2026]
    raked_2026: dict[str, pd.Series] = {}
    for s in CANONICAL_11_SCHOOLS:
        scale = float(pre_sch.loc[s] / aud_base_26[s].sum())
        raked_2026[s] = aud_base_26[s] * scale

    kcap_pre, ksh_pre = build_prelim_anchor_parameters(inputs, fitted_25, raked_2026)

    records: list[dict[str, Any]] = []

    def _append_entity_year(
        anchor_name: str,
        anchor_fall_year: int,
        scen: ScenarioSpec,
        entity_level: str,
        entity_name: str,
        yr: int,
        grades_ser: pd.Series,
        eff_kcap: float,
        is_forecast: bool,
    ) -> None:
        h = yr - anchor_fall_year
        sy = FORECAST_SCHOOL_YEARS[yr]
        b_yr = yr - 5
        b_val = float(births.loc[b_yr])
        c50, c80 = cov_lookup.get(entity_level, cov_lookup["school"])
        c50_g, c80_g = cov_lookup["school_grade"]

        for g in [*GRADES_K5, "K5_TOTAL"]:
            pt = float(grades_ser.sum()) if g == "K5_TOTAL" else float(grades_ser[g])
            if scen.name == "Base":
                if h == 0:
                    p10 = p25 = p50 = p75 = p90 = pt
                else:
                    q_key = (
                        (entity_level, h)
                        if g == "K5_TOTAL"
                        else ("school_grade", h)
                    )
                    qs = q_lookup[q_key]
                    p50 = pt
                    p10 = max(0.0, pt * (1.0 + qs["q10"]))
                    p25 = max(0.0, pt * (1.0 + qs["q25"]))
                    p75 = max(0.0, pt * (1.0 + qs["q75"]))
                    p90 = max(0.0, pt * (1.0 + qs["q90"]))
                rc50 = c50 if g == "K5_TOTAL" else c50_g
                rc80 = c80 if g == "K5_TOTAL" else c80_g
            else:
                p10 = p25 = p50 = p75 = p90 = np.nan
                rc50 = rc80 = np.nan

            records.append(
                {
                    "anchor": anchor_name,
                    "anchor_fall_year": anchor_fall_year,
                    "model": "gpr_empirical_bayes",
                    "scenario": scen.name,
                    "scenario_description": scen.description,
                    "entity_level": entity_level,
                    "canonical_school_name": entity_name,
                    "school_year": sy,
                    "fall_year": yr,
                    "horizon_h": h,
                    "is_forecast": is_forecast,
                    "grade": g,
                    "point_forecast": pt,
                    "p10": p10,
                    "p25": p25,
                    "p50": p50,
                    "p75": p75,
                    "p90": p90,
                    "birth_year_lagged": b_yr,
                    "births_ttsd_extended": b_val,
                    "implied_district_k_capture": eff_kcap,
                    "delta_k_cap": scen.delta_k_cap,
                    "delta_gpr": scen.delta_gpr,
                    "realized_backtest_cov50": rc50,
                    "realized_backtest_cov80": rc80,
                    "non_neighborhood_k5_2025_note": inputs.non_neighborhood_k5_2025,
                }
            )

    anchor_configs = [
        (
            "audited_2025_26_anchor",
            2025,
            obs_25,
            list(range(2026, 2032)),
            eb["dist_kcap"],
            eb["school_kshare"],
        ),
        (
            "prelim_2026_27_anchor",
            2026,
            raked_2026,
            list(range(2026, 2032)),
            kcap_pre,
            ksh_pre,
        ),
    ]

    for anchor_name, anchor_yr, start_grades, yrs_list, base_kcap, base_ksh in anchor_configs:
        for scen in SCENARIO_SPECS:
            eff_kcap = max(0.0, base_kcap + scen.delta_k_cap)
            sch_mat = _roll_school_matrix(
                start_grades=start_grades,
                start_year=anchor_yr,
                target_years=yrs_list,
                births=births,
                k_cap=base_kcap,
                k_shares=base_ksh,
                school_gprs=eb["school_gpr"],
                delta_k_cap=scen.delta_k_cap,
                delta_gpr=scen.delta_gpr,
            )
            for yr in yrs_list:
                is_fc = yr > anchor_yr
                # 11 individual schools
                for s in CANONICAL_11_SCHOOLS:
                    _append_entity_year(
                        anchor_name,
                        anchor_yr,
                        scen,
                        "school",
                        s,
                        yr,
                        sch_mat[yr][s],
                        eff_kcap,
                        is_fc,
                    )
                # Super-zones (exact sum of member schools)
                for zid, members in ALL_SUPER_ZONES.items():
                    sz_ser = sum((sch_mat[yr][m] for m in members), pd.Series(0.0, index=list(GRADES_K5)))
                    _append_entity_year(
                        anchor_name,
                        anchor_yr,
                        scen,
                        "super_zone",
                        zid,
                        yr,
                        sz_ser,
                        eff_kcap,
                        is_fc,
                    )
                # District Neighborhood K-5 (exact sum of 11 schools)
                dist_ser = sum(
                    (sch_mat[yr][s] for s in CANONICAL_11_SCHOOLS),
                    pd.Series(0.0, index=list(GRADES_K5)),
                )
                _append_entity_year(
                    anchor_name,
                    anchor_yr,
                    scen,
                    "district_neighborhood",
                    "District Neighborhood K-5",
                    yr,
                    dist_ser,
                    eff_kcap,
                    is_fc,
                )

    by_grade_df = pd.DataFrame(records)

    # Build K5_TOTAL summary table with YoY and cumulative changes + Charter/Other sensitivity note
    k5_df = by_grade_df[by_grade_df["grade"] == "K5_TOTAL"].copy().sort_values(
        ["anchor", "scenario", "entity_level", "canonical_school_name", "fall_year"]
    )

    obs_k5_2025 = {
        s: float(inputs.obs_school_grade.loc[(s, 2025)].sum()) for s in CANONICAL_11_SCHOOLS
    }
    obs_k5_2025["District Neighborhood K-5"] = float(sum(obs_k5_2025[s] for s in CANONICAL_11_SCHOOLS))
    for zid, members in ALL_SUPER_ZONES.items():
        obs_k5_2025[zid] = float(sum(obs_k5_2025[m] for m in members))

    pre_k5_2026 = {s: float(pre_sch.loc[s]) for s in CANONICAL_11_SCHOOLS}
    pre_k5_2026["District Neighborhood K-5"] = float(sum(pre_k5_2026[s] for s in CANONICAL_11_SCHOOLS))
    for zid, members in ALL_SUPER_ZONES.items():
        pre_k5_2026[zid] = float(sum(pre_k5_2026[m] for m in members))

    k5_df["anchor_baseline_k5"] = np.where(
        k5_df["anchor"] == "audited_2025_26_anchor",
        k5_df["canonical_school_name"].map(obs_k5_2025),
        k5_df["canonical_school_name"].map(pre_k5_2026),
    )
    k5_df["cum_change_from_anchor"] = k5_df["point_forecast"] - k5_df["anchor_baseline_k5"]
    k5_df["cum_pct_change_from_anchor"] = (
        100.0 * k5_df["cum_change_from_anchor"] / k5_df["anchor_baseline_k5"]
    )
    k5_df["prev_year_point"] = k5_df.groupby(
        ["anchor", "scenario", "entity_level", "canonical_school_name"]
    )["point_forecast"].shift(1)
    k5_df["yoy_change"] = np.where(
        k5_df["prev_year_point"].isna(),
        k5_df["point_forecast"] - k5_df["anchor_baseline_k5"],
        k5_df["point_forecast"] - k5_df["prev_year_point"],
    )
    k5_df["charter_other_sensitivity_note"] = np.where(
        k5_df["entity_level"] == "district_neighborhood",
        (
            "Excludes MITCH Charter (217 in 2025-26) and Lifeworks Northwest (9 in 2025-26); "
            "add +226 K-5 (equiv ODE District K-5 = "
            + (k5_df["point_forecast"] + inputs.non_neighborhood_k5_2025).round(1).astype(str)
            + "); note Nov 2026 p.6 Elementary chart shows 4,343 vs 11-school 4,338 (+5 diff)."
        ),
        "",
    )
    k5_df = k5_df.drop(columns=["prev_year_point"]).reset_index(drop=True)

    return by_grade_df, k5_df, quant_df, cov_df


def run_all(
    processed_dir: Path = PROCESSED_DIR,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Generate and export `v1_forecast_by_school_grade.{parquet,csv}` and `v1_forecast_k5_summary.{parquet,csv}`."""
    by_grade_df, k5_df, quant_df, cov_df = generate_v1_forecasts(processed_dir=processed_dir)
    by_grade_df.to_parquet(processed_dir / "v1_forecast_by_school_grade.parquet", index=False)
    by_grade_df.to_csv(processed_dir / "v1_forecast_by_school_grade.csv", index=False)
    k5_df.to_parquet(processed_dir / "v1_forecast_k5_summary.parquet", index=False)
    k5_df.to_csv(processed_dir / "v1_forecast_k5_summary.csv", index=False)
    return by_grade_df, k5_df, quant_df, cov_df


if __name__ == "__main__":
    _, k5, _, cov = run_all()
    print("=== LOO Coverage ===")
    print(cov.round(2).to_string(index=False))
    print("\n=== District Neighborhood K-5 Summary ===")
    sub = k5[k5["entity_level"] == "district_neighborhood"]
    print(
        sub[
            [
                "anchor",
                "scenario",
                "school_year",
                "point_forecast",
                "p10",
                "p25",
                "p75",
                "p90",
                "cum_change_from_anchor",
            ]
        ]
        .round(1)
        .to_string(index=False)
    )
