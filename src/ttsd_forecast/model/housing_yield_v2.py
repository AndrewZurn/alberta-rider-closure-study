from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, GRADES_K5, PROCESSED_DIR
from ttsd_forecast.model.backtest import (
    GRADE_PAIRS,
    compute_empirical_residual_quantiles,
    fit_all_models_at_origin,
    load_model_inputs,
    run_rolling_backtest,
)
from ttsd_forecast.model.cohort_v1 import (
    ALL_SUPER_ZONES,
    FORECAST_SCHOOL_YEARS,
    _roll_school_matrix,
    build_prelim_anchor_parameters,
)

REGIMES_V2: Final[tuple[str, ...]] = ("Conservative", "Base", "Aggressive")
FORECAST_YEARS_POST_BASELINE: Final[tuple[int, ...]] = (2027, 2028, 2029, 2030, 2031)
ALL_V2_YEARS: Final[tuple[int, ...]] = (2026, 2027, 2028, 2029, 2030, 2031)


@dataclass(frozen=True)
class V2HousingInputs:
    pipeline_2025_26: pd.DataFrame
    sgr_2025_26: dict[str, float]
    absorption_rates: dict[str, float]
    baseline_sfr_annual: dict[str, float]
    baseline_sfr_2020_25_annual: dict[str, float]
    active_sf_share: float


def load_v2_housing_inputs(processed_dir: Path = PROCESSED_DIR) -> V2HousingInputs:
    """Load Wave 1 pipeline/SGR/audit files and Wave 2 historical completion baselines."""
    hp = pd.read_parquet(processed_dir / "housing_pipeline_projects.parquet")
    hp25 = hp[hp["vintage_year"] == "2025-26"].copy().reset_index(drop=True)

    sgr = pd.read_parquet(processed_dir / "student_generation_rates.parquet")
    sgr25_df = sgr[sgr["vintage_year"] == "2025-26"].copy()
    sgr25 = {
        str(r["housing_type"]): float(r["sgr_k5"])
        for _, r in sgr25_df.iterrows()
        if pd.notna(r["sgr_k5"])
    }

    aud = pd.read_parquet(processed_dir / "flo_pipeline_realization_audit.parquet")
    aud_sum = aud[aud["record_type"] == "absorption_summary"].set_index("project_key")
    absorption_rates = {
        "uc_sf": float(aud_sum.loc["summary_sf_under_construction", "annual_absorption_pct_per_yr"]) / 100.0,
        "uc_mf": float(aud_sum.loc["summary_mf_under_construction", "annual_absorption_pct_per_yr"]) / 100.0,
        "app_sf": float(aud_sum.loc["summary_sf_approved_permitted", "annual_absorption_pct_per_yr"]) / 100.0,
        "app_mf": float(aud_sum.loc["summary_mf_approved_permitted", "annual_absorption_pct_per_yr"]) / 100.0,
        "pre_sf": float(aud_sum.loc["summary_sf_pre_application", "annual_absorption_pct_per_yr"]) / 100.0,
        "pre_mf": float(aud_sum.loc["summary_mf_pre_application", "annual_absorption_pct_per_yr"]) / 100.0,
        "pre_blended": float(aud_sum.loc["summary_all_types_pre_application", "annual_absorption_pct_per_yr"]) / 100.0,
        "concept": float(aud_sum.loc["summary_all_types_long_range_concept", "annual_absorption_pct_per_yr"]) / 100.0,
    }

    hs = pd.read_parquet(processed_dir / "housing_stock_and_turnover.parquet")
    hs_sch = hs[hs["row_type"] == "school"].set_index("canonical_school_name")
    baseline_sfr_annual = {
        s: float(hs_sch.loc[s, "sfr_avg_annual_2016_2025"]) for s in CANONICAL_11_SCHOOLS
    }
    baseline_sfr_2020_25_annual = {
        s: float(hs_sch.loc[s, "sfr_avg_annual_2020_2025"]) for s in CANONICAL_11_SCHOOLS
    }

    active_ex_lr = hp25[hp25["status_category"] != "long_range_concept"]
    sf_units = float(
        active_ex_lr[active_ex_lr["housing_type"].str.startswith("SF")]["units_remaining"].sum()
    )
    tot_units = float(active_ex_lr["units_remaining"].sum())
    active_sf_share = sf_units / tot_units if tot_units > 0 else 0.515

    return V2HousingInputs(
        pipeline_2025_26=hp25,
        sgr_2025_26=sgr25,
        absorption_rates=absorption_rates,
        baseline_sfr_annual=baseline_sfr_annual,
        baseline_sfr_2020_25_annual=baseline_sfr_2020_25_annual,
        active_sf_share=active_sf_share,
    )


def compute_project_sgr_k5(
    row: pd.Series,
    sgr_2025_26: dict[str, float],
    active_sf_share: float,
    woodland_mode: str = "2plus_br_036",
) -> tuple[float, str]:
    """Resolve K-5 SGR per unit from 2025-26 FLO rates and project unit-mix notes."""
    ht = str(row["housing_type"])
    notes = str(row["notes"] or "")
    units = float(row["units_remaining"])

    if ht == "SF Detached":
        return sgr_2025_26["Detached"], "FLO 2025-26 Detached SF (0.18)"
    if ht == "SF Attached":
        return sgr_2025_26["Attached"], "FLO 2025-26 Attached SF (0.12)"
    if ht == "SF Mixed":
        m_det = re.search(r"(\d+)\s+SF detached", notes, re.I)
        m_cot = re.search(r"(\d+)\s+cottage", notes, re.I)
        m_att = re.search(r"(\d+)\s+SF attached", notes, re.I)
        if m_det and (m_cot or m_att):
            n_det = float(m_det.group(1))
            n_att = (float(m_cot.group(1)) if m_cot else 0.0) + (
                float(m_att.group(1)) if m_att else 0.0
            )
            if n_det + n_att > 0:
                eff = (n_det * sgr_2025_26["Detached"] + n_att * sgr_2025_26["Attached"]) / (
                    n_det + n_att
                )
                return eff, (
                    f"Exact mix: {int(n_det)} Detached (0.18) + {int(n_att)} Cottage/Attached (0.12) "
                    f"-> {eff:.4f}"
                )
        return sgr_2025_26["Single-family"], "FLO 2025-26 Single-family blended (0.17)"
    if ht == "MF Market-Rate":
        return sgr_2025_26["Market-rate"], "FLO 2025-26 Market-rate MF (0.03)"
    if ht == "MF Income-Restricted":
        br_matches = re.findall(r"(\d+)\s+([234])\s*-\s*BR", notes, re.I)
        if br_matches:
            n_2plus = float(sum(int(cnt) for cnt, _ in br_matches))
            if woodland_mode == "flat_018":
                return sgr_2025_26["Income-restricted"], "Sensitivity flat MF Income-Restricted (0.18)"
            if woodland_mode == "all_036":
                return (
                    sgr_2025_26["2+ bedroom income-restricted"],
                    "Sensitivity upper bound 2+BR Income-Restricted (0.36) across all units",
                )
            eff = (n_2plus * sgr_2025_26["2+ bedroom income-restricted"]) / max(units, 1.0)
            return eff, (
                f"FLO p.4 2+BR rule: {int(n_2plus)}/{int(units)} 2+BR units at 0.36 + "
                f"{int(units - n_2plus)} <2BR at 0.00 -> {eff:.4f} blended"
            )
        return sgr_2025_26["Income-restricted"], "FLO 2025-26 Income-restricted MF (0.18)"
    if ht == "SF+MF Concept":
        eff = active_sf_share * sgr_2025_26["Single-family"] + (1.0 - active_sf_share) * sgr_2025_26["Multifamily"]
        return eff, (
            f"Concept SF/MF blend ({100*active_sf_share:.1f}% SF @ 0.17 + "
            f"{100*(1-active_sf_share):.1f}% MF @ 0.07 -> {eff:.4f})"
        )
    raise ValueError(f"Unsupported housing_type: {ht}")


def _is_sf_project(housing_type: str) -> bool:
    return housing_type.startswith("SF") and housing_type != "SF+MF Concept"


def _pre_fall_2026_absorbed_units(
    row: pd.Series,
    absorption_rates: dict[str, float],
) -> float:
    """Units from the Oct 2025 snapshot absorbed prior to Fall 2026 prelim enrollment.

    - Projects explicitly 'Opening Spring 2026' (Montage Apartments) complete 100% pre-Fall 2026.
    - Ongoing active under-construction subdivisions that already reported prior sales/occupancy
      as of Oct 2025 ('completed_units_noted' > 0, 'Nearing completion', or 'some occupied')
      absorb 1 empirical Base year between Oct 2025 and Fall 2026 so we do not double-count
      Art Rutkin's observed +56 Fall 2026 growth.
    - Multi-phase new starts (Kingston Terrace Town Center 5-phase, Woodland Hearth end-2026,
      Darby Ridge zero-completion stall, Heights Bull Mtn Ph 2) begin delivering post-Fall 2026.
    """
    if str(row["status_category"]) != "under_construction":
        return 0.0
    rem = float(row["units_remaining"])
    status_raw = str(row["status_raw"] or "")
    if "Opening Spring 2026" in status_raw:
        return rem
    has_prior_sales = pd.notna(row["completed_units_noted"]) and float(row["completed_units_noted"]) > 0
    if has_prior_sales or ("Nearing completion" in status_raw) or ("some occupied" in status_raw):
        rate = absorption_rates["uc_sf"] if _is_sf_project(str(row["housing_type"])) else absorption_rates["uc_mf"]
        return min(rem, rem * rate)
    return 0.0


def _annual_regime_rate(
    row: pd.Series,
    regime: str,
    fall_year: int,
    absorption_rates: dict[str, float],
) -> float:
    """Annual completion share of Oct-2025 project units entering enrollment in `fall_year` (2027..2031)."""
    if fall_year <= 2026:
        return 0.0
    if "Opening Spring 2026" in str(row["status_raw"] or ""):
        return 0.0

    sc = str(row["status_category"])
    is_sf = _is_sf_project(str(row["housing_type"]))
    is_concept = bool(row["is_concept_only"])
    pace_mult = {"Conservative": 0.75, "Base": 1.00, "Aggressive": 1.25}[regime]

    if sc == "under_construction":
        base_r = absorption_rates["uc_sf"] if is_sf else absorption_rates["uc_mf"]
        return base_r * pace_mult
    if sc == "approved_permitted":
        base_r = absorption_rates["app_sf"] if is_sf else absorption_rates["app_mf"]
        return base_r * pace_mult
    if sc == "pre_application":
        if regime == "Conservative" or fall_year < 2028:
            return 0.0
        if regime == "Base":
            return absorption_rates["pre_sf"] if is_sf else absorption_rates["pre_blended"]
        return absorption_rates["app_sf"] if is_sf else absorption_rates["app_mf"]
    if sc == "long_range_concept":
        if regime == "Aggressive" and is_concept and fall_year >= 2030:
            # Transparent Phase 1 concept occupancy (5%/yr in 2030-31 and 2031-32 = 10% total)
            return 0.05
        return 0.0
    return 0.0


def build_housing_yield_schedule(
    processed_dir: Path = PROCESSED_DIR,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Build annual & cumulative housing completion and K-5 yield schedule across 3 regimes."""
    v2_in = load_v2_housing_inputs(processed_dir)
    hp25 = v2_in.pipeline_2025_26
    sgr25 = v2_in.sgr_2025_26
    sgr_sf_ref = sgr25["Single-family"]  # 0.17 matches mixed SF taxlot completions

    project_rows: list[dict[str, Any]] = []
    # school -> regime -> fall_year -> metrics dict
    agg: dict[tuple[str, str, int], dict[str, float]] = {
        (regime, s, yr): {
            "annual_units_under_construction": 0.0,
            "annual_units_approved_permitted": 0.0,
            "annual_units_pre_application": 0.0,
            "annual_units_concept": 0.0,
            "annual_sf_units": 0.0,
            "annual_mf_units": 0.0,
            "annual_gross_pipeline_k5_yield": 0.0,
            "annual_concept_k5_yield": 0.0,
            "annual_woodland_flat018_delta": 0.0,
            "annual_woodland_all036_delta": 0.0,
            "pre_fall_2026_absorbed_units": 0.0,
            "pre_fall_2026_absorbed_k5": 0.0,
        }
        for regime in REGIMES_V2
        for s in CANONICAL_11_SCHOOLS
        for yr in ALL_V2_YEARS
    }

    for regime in REGIMES_V2:
        for _, r in hp25.iterrows():
            s = str(r["canonical_school_name"])
            ht = str(r["housing_type"])
            sc = str(r["status_category"])
            is_concept = bool(r["is_concept_only"])
            init_units = float(r["units_remaining"])
            sgr_val, sgr_note = compute_project_sgr_k5(
                r, sgr25, v2_in.active_sf_share, woodland_mode="2plus_br_036"
            )
            sgr_018, _ = compute_project_sgr_k5(
                r, sgr25, v2_in.active_sf_share, woodland_mode="flat_018"
            )
            sgr_036, _ = compute_project_sgr_k5(
                r, sgr25, v2_in.active_sf_share, woodland_mode="all_036"
            )

            pre_units = _pre_fall_2026_absorbed_units(r, v2_in.absorption_rates)
            rem = max(0.0, init_units - pre_units)
            agg[(regime, s, 2026)]["pre_fall_2026_absorbed_units"] += pre_units
            agg[(regime, s, 2026)]["pre_fall_2026_absorbed_k5"] += pre_units * sgr_val

            yr_units: dict[int, float] = {}
            for yr in FORECAST_YEARS_POST_BASELINE:
                rate = _annual_regime_rate(r, regime, yr, v2_in.absorption_rates)
                comp = min(rem, init_units * rate)
                rem -= comp
                yr_units[yr] = comp

                bucket = agg[(regime, s, yr)]
                if sc == "under_construction":
                    bucket["annual_units_under_construction"] += comp
                elif sc == "approved_permitted":
                    bucket["annual_units_approved_permitted"] += comp
                elif sc == "pre_application":
                    bucket["annual_units_pre_application"] += comp
                elif sc == "long_range_concept":
                    bucket["annual_units_concept"] += comp

                if _is_sf_project(ht):
                    bucket["annual_sf_units"] += comp
                elif ht.startswith("MF"):
                    bucket["annual_mf_units"] += comp
                else:
                    bucket["annual_sf_units"] += comp * v2_in.active_sf_share
                    bucket["annual_mf_units"] += comp * (1.0 - v2_in.active_sf_share)

                k5 = comp * sgr_val
                bucket["annual_gross_pipeline_k5_yield"] += k5
                if is_concept or sc == "long_range_concept":
                    bucket["annual_concept_k5_yield"] += k5
                bucket["annual_woodland_flat018_delta"] += comp * (sgr_018 - sgr_val)
                bucket["annual_woodland_all036_delta"] += comp * (sgr_036 - sgr_val)

            tot_comp = float(sum(yr_units.values()))
            project_rows.append(
                {
                    "record_type": "project_audit_detail",
                    "regime": regime,
                    "map_id": str(r["map_id"]),
                    "project_key": str(r["project_key"]),
                    "development_name": str(r["development_name"]),
                    "canonical_school_name": s,
                    "housing_type": ht,
                    "status_category": sc,
                    "is_concept_only": is_concept,
                    "units_remaining_oct_2025": init_units,
                    "pre_fall_2026_absorbed_units": pre_units,
                    "sgr_k5_applied": sgr_val,
                    "sgr_method_note": sgr_note,
                    "units_fall_2027_28": yr_units[2027],
                    "units_fall_2028_29": yr_units[2028],
                    "units_fall_2029_30": yr_units[2029],
                    "units_fall_2030_31": yr_units[2030],
                    "units_fall_2031_32": yr_units[2031],
                    "cum_units_completed_2027_2031": tot_comp,
                    "unbuilt_units_remaining_2031_32": rem,
                    "cum_gross_k5_yield_2031_32": tot_comp * sgr_val,
                    "woodland_sgr_018_k5": tot_comp * sgr_018,
                    "woodland_sgr_036_all_k5": tot_comp * sgr_036,
                }
            )

    sched_rows: list[dict[str, Any]] = []
    for regime in REGIMES_V2:
        for s in CANONICAL_11_SCHOOLS:
            base_sfr = v2_in.baseline_sfr_annual[s]
            base_sfr_20_25 = v2_in.baseline_sfr_2020_25_annual[s]
            base_k5_yr = base_sfr * sgr_sf_ref

            cum_units = 0.0
            cum_concept_units = 0.0
            cum_gross_k5 = 0.0
            cum_exc_k5 = 0.0
            cum_sym_k5 = 0.0
            cum_concept_k5 = 0.0
            cum_w018_diff = 0.0
            cum_w036_diff = 0.0
            pre_u = agg[(regime, s, 2026)]["pre_fall_2026_absorbed_units"]
            pre_k5 = agg[(regime, s, 2026)]["pre_fall_2026_absorbed_k5"]

            for yr in ALL_V2_YEARS:
                b = agg[(regime, s, yr)]
                ann_u = (
                    b["annual_units_under_construction"]
                    + b["annual_units_approved_permitted"]
                    + b["annual_units_pre_application"]
                    + b["annual_units_concept"]
                )
                ann_gross_k5 = b["annual_gross_pipeline_k5_yield"]
                ann_sf_eq = ann_gross_k5 / sgr_sf_ref
                ann_base_k5 = base_k5_yr if yr >= 2027 else 0.0
                ann_base_u = base_sfr if yr >= 2027 else 0.0
                ann_exc_u = max(0.0, ann_sf_eq - ann_base_u) if yr >= 2027 else 0.0
                ann_exc_k5 = max(0.0, ann_gross_k5 - ann_base_k5) if yr >= 2027 else 0.0
                ann_sym_k5 = (ann_gross_k5 - ann_base_k5) if yr >= 2027 else 0.0

                cum_units += ann_u
                cum_concept_units += b["annual_units_concept"]
                cum_gross_k5 += ann_gross_k5
                cum_exc_k5 += ann_exc_k5
                cum_sym_k5 += ann_sym_k5
                cum_concept_k5 += b["annual_concept_k5_yield"]
                cum_w018_diff += b["annual_woodland_flat018_delta"]
                cum_w036_diff += b["annual_woodland_all036_delta"]

                sched_rows.append(
                    {
                        "record_type": "school_year_schedule",
                        "regime": regime,
                        "entity_level": "school",
                        "canonical_school_name": s,
                        "school_year": FORECAST_SCHOOL_YEARS[yr],
                        "fall_year": yr,
                        "is_forecast": yr >= 2027,
                        "pre_fall_2026_absorbed_units": pre_u,
                        "pre_fall_2026_absorbed_k5": pre_k5,
                        "annual_units_under_construction": b["annual_units_under_construction"],
                        "annual_units_approved_permitted": b["annual_units_approved_permitted"],
                        "annual_units_pre_application": b["annual_units_pre_application"],
                        "annual_units_concept": b["annual_units_concept"],
                        "annual_units_total": ann_u,
                        "annual_sf_units": b["annual_sf_units"],
                        "annual_mf_units": b["annual_mf_units"],
                        "annual_sf_equiv_units": ann_sf_eq,
                        "baseline_annual_sfr_2016_2025": base_sfr,
                        "baseline_annual_sfr_2020_2025": base_sfr_20_25,
                        "annual_baseline_k5_offset": ann_base_k5,
                        "annual_excess_sf_equiv_units": ann_exc_u,
                        "annual_gross_pipeline_k5_yield": ann_gross_k5,
                        "annual_incremental_excess_k5_yield": ann_exc_k5,
                        "annual_symmetric_net_k5_yield": ann_sym_k5,
                        "annual_concept_k5_yield": b["annual_concept_k5_yield"],
                        "cum_units_completed": cum_units,
                        "cum_concept_units_completed": cum_concept_units,
                        "cum_gross_pipeline_k5_yield": cum_gross_k5,
                        "cum_incremental_excess_k5_yield": cum_exc_k5,
                        "cum_incremental_excess_k5_sgr_low_minus30": 0.70 * cum_exc_k5,
                        "cum_incremental_excess_k5_sgr_high_plus30": 1.30 * cum_exc_k5,
                        "cum_symmetric_net_k5_yield": cum_sym_k5,
                        "cum_concept_k5_yield": cum_concept_k5,
                        "cum_woodland_flat018_delta": cum_w018_diff,
                        "cum_woodland_all036_delta": cum_w036_diff,
                    }
                )

    sched_df = pd.DataFrame(sched_rows)

    # Aggregate super-zones and District Neighborhood K-5 as exact sums of member schools
    sum_cols = [
        c
        for c in sched_df.columns
        if c
        not in (
            "record_type",
            "regime",
            "entity_level",
            "canonical_school_name",
            "school_year",
            "fall_year",
            "is_forecast",
        )
    ]
    agg_rows: list[dict[str, Any]] = []
    for (regime, yr), grp in sched_df.groupby(["regime", "fall_year"]):
        sy = FORECAST_SCHOOL_YEARS[int(yr)]
        is_fc = int(yr) >= 2027
        # District sum
        d_sums = grp[sum_cols].sum().to_dict()
        agg_rows.append(
            {
                "record_type": "school_year_schedule",
                "regime": regime,
                "entity_level": "district_neighborhood",
                "canonical_school_name": "District Neighborhood K-5",
                "school_year": sy,
                "fall_year": int(yr),
                "is_forecast": is_fc,
                **d_sums,
            }
        )
        # Super-zones
        for zid, members in ALL_SUPER_ZONES.items():
            z_sums = grp[grp["canonical_school_name"].isin(members)][sum_cols].sum().to_dict()
            agg_rows.append(
                {
                    "record_type": "school_year_schedule",
                    "regime": regime,
                    "entity_level": "super_zone",
                    "canonical_school_name": zid,
                    "school_year": sy,
                    "fall_year": int(yr),
                    "is_forecast": is_fc,
                    **z_sums,
                }
            )

    full_sched_df = (
        pd.concat([sched_df, pd.DataFrame(agg_rows)], ignore_index=True)
        .sort_values(["regime", "entity_level", "canonical_school_name", "fall_year"])
        .reset_index(drop=True)
    )
    project_df = pd.DataFrame(project_rows)
    combined_df = pd.concat([full_sched_df, project_df], ignore_index=True)
    combined_df["fall_year"] = combined_df["fall_year"].astype("Int64")
    combined_df["is_forecast"] = combined_df["is_forecast"].astype("boolean")
    combined_df["is_concept_only"] = combined_df["is_concept_only"].astype("boolean")
    return full_sched_df, project_df, combined_df


def generate_v2_forecasts_and_decomposition(
    processed_dir: Path = PROCESSED_DIR,
    fold_df: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Generate v2 K-5 forecasts, yield schedule, and 4-component 2026->2031 decomposition."""
    sched_df, project_df, combined_sched_df = build_housing_yield_schedule(processed_dir=processed_dir)

    inputs = load_model_inputs(processed_dir)
    if fold_df is None:
        fold_df, _ = run_rolling_backtest(processed_dir=processed_dir)

    quant_df, cov_df = compute_empirical_residual_quantiles(
        fold_df, model_name="gpr_empirical_bayes"
    )
    q_lookup = {
        (str(r["level"]), int(r["horizon_h"])): {
            q: float(r[q]) for q in ("q10", "q25", "q50", "q75", "q90")
        }
        for _, r in quant_df.iterrows()
    }
    cov_lookup = {
        str(r["level"]): (float(r["realized_cov_50_pct"]), float(r["realized_cov_80_pct"]))
        for _, r in cov_df.iterrows()
    }

    # Reconstruct exact v1 prelim_2026_27_anchor Base components for source decomposition
    fitted_25 = fit_all_models_at_origin(inputs, origin_year=2025, max_horizon=6)
    eb = fitted_25["models"]["gpr_empirical_bayes"]
    births = fitted_25["births"]
    obs_25 = fitted_25["obs_school_origin"]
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
    raked_2026 = {
        s: aud_base_26[s] * float(pre_sch.loc[s] / aud_base_26[s].sum())
        for s in CANONICAL_11_SCHOOLS
    }
    kcap_pre, ksh_pre = build_prelim_anchor_parameters(inputs, fitted_25, raked_2026)
    v1_mat = _roll_school_matrix(
        start_grades=raked_2026,
        start_year=2026,
        target_years=list(ALL_V2_YEARS),
        births=births,
        k_cap=kcap_pre,
        k_shares=ksh_pre,
        school_gprs=eb["school_gpr"],
        delta_k_cap=0.0,
        delta_gpr=0.0,
    )

    v1_summary = pd.read_parquet(processed_dir / "v1_forecast_k5_summary.parquet")
    v1_base = v1_summary[
        (v1_summary["anchor"] == "prelim_2026_27_anchor") & (v1_summary["scenario"] == "Base")
    ].copy()
    v1_lookup = v1_base.set_index(["entity_level", "canonical_school_name", "fall_year"])

    # Index schedule lookup by (regime, entity_level, canonical_school_name, fall_year)
    sched_idx = sched_df.set_index(
        ["regime", "entity_level", "canonical_school_name", "fall_year"]
    )

    variants = [
        ("v1_Base", "Base", 0.0, "excess", "Pure v1 demographic baseline (zero incremental housing adjustment)."),
        ("v2_Conservative", "Conservative", 1.0, "excess", "v1 Base + UC & approved housing at -25% empirical pace, 0 pre-app, 0 concept, minus 2016-25 baseline (clipped >=0)."),
        ("v2_Base", "Base", 1.0, "excess", "v1 Base + empirical UC & approved + 2028-31 risk-weighted pre-app, 0 concept, minus 2016-25 baseline (clipped >=0)."),
        ("v2_Aggressive", "Aggressive", 1.0, "excess", "v1 Base + +25% faster pace + active pre-app + 2030-31 Phase 1 RT 2.0 & KT concepts, minus 2016-25 baseline (clipped >=0)."),
        ("v2_Base_SGR_minus30", "Base", 0.70, "excess", "v2 Base housing schedule with -30% Student Generation Rate sensitivity."),
        ("v2_Base_SGR_plus30", "Base", 1.30, "excess", "v2 Base housing schedule with +30% Student Generation Rate sensitivity."),
        ("v2_Base_Symmetric_Slowdown", "Base", 1.0, "symmetric", "v2 Base with unclipped (gross - 2016-25 baseline) slowdown sensitivity for built-out zones."),
    ]

    summary_rows: list[dict[str, Any]] = []
    entities = (
        [("school", s) for s in CANONICAL_11_SCHOOLS]
        + [("super_zone", z) for z in ALL_SUPER_ZONES]
        + [("district_neighborhood", "District Neighborhood K-5")]
    )

    # First build school-level variants so super-zones & district are exact sums of member schools
    school_points: dict[tuple[str, str, int], float] = {}
    for var_name, reg_name, sgr_mult, mode, desc in variants:
        for yr in ALL_V2_YEARS:
            for s in CANONICAL_11_SCHOOLS:
                v1_pt = float(v1_lookup.loc[("school", s, yr), "point_forecast"])
                sr = sched_idx.loc[(reg_name, "school", s, yr)]
                if mode == "excess":
                    adj = float(sr["cum_incremental_excess_k5_yield"]) * sgr_mult
                else:
                    adj = float(sr["cum_symmetric_net_k5_yield"])
                school_points[(var_name, s, yr)] = max(0.0, v1_pt + adj)

    for var_name, reg_name, sgr_mult, mode, desc in variants:
        for ent_lvl, ent_name in entities:
            c50, c80 = cov_lookup.get(ent_lvl, cov_lookup["school"])
            anchor_val = (
                float(pre_sch.loc[ent_name])
                if ent_lvl == "school"
                else float(sum(pre_sch.loc[m] for m in ALL_SUPER_ZONES[ent_name]))
                if ent_lvl == "super_zone"
                else float(pre_sch.sum())
            )
            prev_pt: float | None = None
            for yr in ALL_V2_YEARS:
                h = yr - 2026
                sy = FORECAST_SCHOOL_YEARS[yr]
                v1_row = v1_lookup.loc[(ent_lvl, ent_name, yr)]
                v1_pt = float(v1_row["point_forecast"])
                sr = sched_idx.loc[(reg_name, ent_lvl, ent_name, yr)]

                if ent_lvl == "school":
                    v2_pt = school_points[(var_name, ent_name, yr)]
                elif ent_lvl == "super_zone":
                    v2_pt = float(
                        sum(school_points[(var_name, m, yr)] for m in ALL_SUPER_ZONES[ent_name])
                    )
                else:
                    v2_pt = float(
                        sum(school_points[(var_name, s, yr)] for s in CANONICAL_11_SCHOOLS)
                    )

                housing_adj = v2_pt - v1_pt
                if var_name in ("v1_Base", "v2_Conservative", "v2_Base", "v2_Aggressive"):
                    if h == 0:
                        p10 = p25 = p50 = p75 = p90 = v2_pt
                    else:
                        qs = q_lookup[(ent_lvl, h)]
                        p50 = v2_pt
                        p10 = max(0.0, v2_pt * (1.0 + qs["q10"]))
                        p25 = max(0.0, v2_pt * (1.0 + qs["q25"]))
                        p75 = max(0.0, v2_pt * (1.0 + qs["q75"]))
                        p90 = max(0.0, v2_pt * (1.0 + qs["q90"]))
                else:
                    p10 = p25 = p50 = p75 = p90 = np.nan

                yoy = (v2_pt - anchor_val) if prev_pt is None else (v2_pt - prev_pt)
                prev_pt = v2_pt
                cum_chg = v2_pt - anchor_val

                # Housing sensitivity note at matching year
                cons_adj = float(
                    sched_idx.loc[("Conservative", ent_lvl, ent_name, yr), "cum_incremental_excess_k5_yield"]
                )
                agg_adj = float(
                    sched_idx.loc[("Aggressive", ent_lvl, ent_name, yr), "cum_incremental_excess_k5_yield"]
                )
                base_adj = float(
                    sched_idx.loc[("Base", ent_lvl, ent_name, yr), "cum_incremental_excess_k5_yield"]
                )

                summary_rows.append(
                    {
                        "anchor": "prelim_2026_27_anchor",
                        "anchor_fall_year": 2026,
                        "model": "gpr_empirical_bayes_plus_housing_v2",
                        "variant": var_name,
                        "housing_regime": reg_name,
                        "sgr_multiplier": sgr_mult,
                        "baseline_subtraction_mode": mode,
                        "variant_description": desc,
                        "entity_level": ent_lvl,
                        "canonical_school_name": ent_name,
                        "school_year": sy,
                        "fall_year": yr,
                        "horizon_h": h,
                        "is_forecast": yr >= 2027,
                        "v1_base_point_forecast": v1_pt,
                        "incremental_housing_yield_applied": housing_adj,
                        "cum_gross_pipeline_k5_yield": float(sr["cum_gross_pipeline_k5_yield"]) * sgr_mult if var_name != "v1_Base" else 0.0,
                        "cum_concept_k5_yield": float(sr["cum_concept_k5_yield"]) * sgr_mult if var_name != "v1_Base" else 0.0,
                        "point_forecast": v2_pt,
                        "p10": p10,
                        "p25": p25,
                        "p50": p50,
                        "p75": p75,
                        "p90": p90,
                        "anchor_baseline_k5": anchor_val,
                        "cum_change_from_anchor": cum_chg,
                        "cum_pct_change_from_anchor": 100.0 * cum_chg / anchor_val,
                        "yoy_change": yoy,
                        "realized_backtest_cov50": c50 if var_name in ("v1_Base", "v2_Conservative", "v2_Base", "v2_Aggressive") else np.nan,
                        "realized_backtest_cov80": c80 if var_name in ("v1_Base", "v2_Conservative", "v2_Base", "v2_Aggressive") else np.nan,
                        "housing_sensitivity_range": (
                            f"Conservative={v1_pt + cons_adj:.1f}, Base={v1_pt + base_adj:.1f} "
                            f"(SGR +/-30%: {v1_pt + 0.7*base_adj:.1f}..{v1_pt + 1.3*base_adj:.1f}), "
                            f"Aggressive={v1_pt + agg_adj:.1f}"
                        ),
                    }
                )

    v2_summary_df = pd.DataFrame(summary_rows)

    # 4-component additive source decomposition (2026-27 -> 2031-32)
    decomp_rows: list[dict[str, Any]] = []
    school_decomp: dict[str, dict[str, float]] = {}
    for s in CANONICAL_11_SCHOOLS:
        e0 = float(raked_2026[s].sum())
        k26 = float(raked_2026[s]["K"])
        e1 = 6.0 * k26  # Flat K=k26, unit GPR=1.0
        k_stream = [k26] + [
            float(kcap_pre * float(births.loc[y - 5]) * ksh_pre[s])
            for y in range(2027, 2032)
        ]
        e2 = float(sum(k_stream))  # Birth-indexed K stream, unit GPR=1.0
        e3 = float(v1_mat[2031][s].sum())  # Exact v1_Base_2031_32
        v2_base_31 = school_points[("v2_Base", s, 2031)]

        cohort_aging = e1 - e0
        birth_trend = e2 - e1
        baseline_gpr_migration = e3 - e2
        inc_housing = v2_base_31 - e3
        tot_chg = v2_base_31 - e0
        comp_sum = cohort_aging + birth_trend + baseline_gpr_migration + inc_housing

        row_map = {
            "prelim_2026_27": e0,
            "v1_base_2031_32": e3,
            "v2_base_2031_32": v2_base_31,
            "total_change_2026_to_2031_v1": e3 - e0,
            "total_change_2026_to_2031_v2": tot_chg,
            "cohort_aging": cohort_aging,
            "birth_trend": birth_trend,
            "baseline_gpr_migration": baseline_gpr_migration,
            "incremental_housing_yield": inc_housing,
            "sum_4_components": comp_sum,
            "decomposition_identity_error": abs(comp_sum - tot_chg),
            "v2_conservative_2031_32": school_points[("v2_Conservative", s, 2031)],
            "v2_aggressive_2031_32": school_points[("v2_Aggressive", s, 2031)],
            "v2_sgr_minus30_2031_32": school_points[("v2_Base_SGR_minus30", s, 2031)],
            "v2_sgr_plus30_2031_32": school_points[("v2_Base_SGR_plus30", s, 2031)],
            "v2_symmetric_slowdown_2031_32": school_points[("v2_Base_Symmetric_Slowdown", s, 2031)],
        }
        school_decomp[s] = row_map
        decomp_rows.append(
            {
                "entity_level": "school",
                "canonical_school_name": s,
                **row_map,
            }
        )

    agg_decomp_cols = [
        k for k in next(iter(school_decomp.values())).keys() if k != "decomposition_identity_error"
    ]
    for ent_lvl, ent_name, members in [
        *([("super_zone", z, list(m)) for z, m in ALL_SUPER_ZONES.items()]),
        ("district_neighborhood", "District Neighborhood K-5", list(CANONICAL_11_SCHOOLS)),
    ]:
        sums = {col: float(sum(school_decomp[m][col] for m in members)) for col in agg_decomp_cols}
        sums["decomposition_identity_error"] = abs(
            (
                sums["cohort_aging"]
                + sums["birth_trend"]
                + sums["baseline_gpr_migration"]
                + sums["incremental_housing_yield"]
            )
            - sums["total_change_2026_to_2031_v2"]
        )
        decomp_rows.append(
            {
                "entity_level": ent_lvl,
                "canonical_school_name": ent_name,
                **sums,
            }
        )

    decomp_df = pd.DataFrame(decomp_rows)
    return combined_sched_df, v2_summary_df, decomp_df, project_df


def run_all(
    processed_dir: Path = PROCESSED_DIR,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Run v2 housing yield model and save schedule, summary, and decomposition tables."""
    combined_sched_df, v2_summary_df, decomp_df, _ = generate_v2_forecasts_and_decomposition(
        processed_dir=processed_dir
    )
    combined_sched_df.to_parquet(processed_dir / "v2_housing_yield_schedule.parquet", index=False)
    combined_sched_df.to_csv(processed_dir / "v2_housing_yield_schedule.csv", index=False)

    v2_summary_df.to_parquet(processed_dir / "v2_forecast_k5_summary.parquet", index=False)
    v2_summary_df.to_csv(processed_dir / "v2_forecast_k5_summary.csv", index=False)

    decomp_df.to_parquet(processed_dir / "v2_source_decomposition.parquet", index=False)
    decomp_df.to_csv(processed_dir / "v2_source_decomposition.csv", index=False)
    return combined_sched_df, v2_summary_df, decomp_df


if __name__ == "__main__":
    sched, summ, dec = run_all()
    print("=== v2 Source Decomposition (2026-27 -> 2031-32) ===")
    cols = [
        "entity_level",
        "canonical_school_name",
        "prelim_2026_27",
        "cohort_aging",
        "birth_trend",
        "baseline_gpr_migration",
        "incremental_housing_yield",
        "total_change_2026_to_2031_v2",
        "v2_base_2031_32",
        "v2_aggressive_2031_32",
    ]
    print(dec[cols].round(2).to_string(index=False))
