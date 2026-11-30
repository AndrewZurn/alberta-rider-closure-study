from __future__ import annotations

from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, GRADES_K5, PROCESSED_DIR
from ttsd_forecast.reconcile.art_rutkin import SUPER_ZONE_SPECS

ERROR_SIGN_CONVENTION: Final[str] = "+ = over-prediction (predicted_enrollment - actual_enrollment)"
PRIMARY_HORIZONS: Final[tuple[int, ...]] = (1, 2, 3, 4, 5)
PRIMARY_SCENARIOS: Final[tuple[str, ...]] = ("Base", "Middle")
DUPLICATE_VINTAGE_YEAR: Final[str] = "2017-18_Spring_Update"
CANONICAL_VINTAGE_FOR_DUP: Final[str] = "2017-18"

AUTHOR_SHORT_MAP: Final[dict[str, str]] = {
    "PSU Population Research Center": "PSU PRC",
    "FLO Analytics": "FLO Analytics",
}

SUPER_ZONE_MEMBERS: Final[dict[str, tuple[str, ...]]] = {
    spec.super_zone_id: spec.member_schools for spec in SUPER_ZONE_SPECS
}


def load_audit_inputs(processed_dir: Path = PROCESSED_DIR) -> dict[str, pd.DataFrame]:
    """Load Wave 1 processed datasets needed for multi-vintage forecast auditing."""
    return {
        "psu_vintages": pd.read_parquet(processed_dir / "psu_vintages.parquet"),
        "observed_enrollment": pd.read_parquet(processed_dir / "observed_enrollment.parquet"),
        "reconciliation": pd.read_parquet(processed_dir / "district_k5_reconciliation.parquet"),
        "super_zones": pd.read_parquet(processed_dir / "super_zones.parquet"),
        "prelim_2026_27": pd.read_parquet(processed_dir / "prelim_2026_27_enrollment.parquet"),
    }


def verify_spring_update_duplicate(psu_df: pd.DataFrame) -> dict[str, Any]:
    """Verify that 2017-18_Spring_Update has identical predictions to 2017-18."""
    key_cols = ["scenario", "target_school_year", "canonical_school_name", "grade"]
    base = (
        psu_df[psu_df["vintage_year"] == CANONICAL_VINTAGE_FOR_DUP]
        .sort_values(key_cols)
        .reset_index(drop=True)
    )
    dup = (
        psu_df[psu_df["vintage_year"] == DUPLICATE_VINTAGE_YEAR]
        .sort_values(key_cols)
        .reset_index(drop=True)
    )
    compare_cols = [*key_cols, "predicted_enrollment", "is_actual"]
    is_identical = bool(len(base) > 0 and base[compare_cols].equals(dup[compare_cols]))
    if not is_identical:
        raise ValueError(
            f"Expected {DUPLICATE_VINTAGE_YEAR} to match {CANONICAL_VINTAGE_FOR_DUP} exactly, "
            "but differences were found."
        )
    return {
        "duplicate_vintage": DUPLICATE_VINTAGE_YEAR,
        "canonical_vintage": CANONICAL_VINTAGE_FOR_DUP,
        "n_rows_each": int(len(base)),
        "identical": is_identical,
    }


def verify_observed_universe_alignment(
    psu_df: pd.DataFrame,
    rec_df: pd.DataFrame,
) -> pd.DataFrame:
    """Verify apples-to-apples base-year alignment between PSU/FLO and ODE K-5 sums.

    Both PSU PRC (2015-16..2021-22) and FLO Analytics (2022-23..2025-26) exclude MITCH Charter
    and Lifeworks / alternative placements from District Total and Elementary Total.
    In 2021-22 only, PSU explicitly included Tigard-Tualatin Virtual Academy (TTVA=313 vs ODE 291)
    inside Elementary Total / District Total.
    """
    actual_rows = psu_df[
        psu_df["is_actual"]
        & psu_df["scenario"].isin(PRIMARY_SCENARIOS)
        & (psu_df["grade"] == "K5_TOTAL")
        & (psu_df["canonical_school_name"] == "District Total")
    ].copy()

    merged = actual_rows.merge(
        rec_df[
            [
                "fall_year",
                "neighborhood_11_sum",
                "virtual_k5",
                "charter_k5",
                "other_k5",
                "ode_district_k5_total",
            ]
        ],
        left_on="target_fall_year",
        right_on="fall_year",
        how="left",
    )
    merged["aligned_ode_k5"] = merged["neighborhood_11_sum"] + merged["virtual_k5"]
    merged["diff_vs_aligned_ode"] = merged["predicted_enrollment"] - merged["aligned_ode_k5"]
    merged["diff_vs_full_ode_total"] = (
        merged["predicted_enrollment"] - merged["ode_district_k5_total"]
    )
    merged["abs_pct_diff_aligned"] = (
        100.0 * merged["diff_vs_aligned_ode"].abs() / merged["aligned_ode_k5"]
    )

    # Every vintage's base actual must match neighborhood_11 + virtual_k5 within <= 1%
    # (small snapshot diffs of 0-28 students reflect Oct 1 internal vs ODE Fall Membership).
    if (merged["abs_pct_diff_aligned"] > 1.0).any():
        bad = merged[merged["abs_pct_diff_aligned"] > 1.0]
        raise ValueError(f"Unexpected universe mismatch > 1%: {bad[['vintage_year', 'diff_vs_aligned_ode']]}")
    return merged[
        [
            "vintage_year",
            "forecast_author",
            "target_school_year",
            "horizon_h",
            "predicted_enrollment",
            "neighborhood_11_sum",
            "virtual_k5",
            "charter_k5",
            "other_k5",
            "aligned_ode_k5",
            "ode_district_k5_total",
            "diff_vs_aligned_ode",
            "diff_vs_full_ode_total",
            "abs_pct_diff_aligned",
        ]
    ].sort_values(["vintage_year", "horizon_h"]).reset_index(drop=True)


def classify_period_regime(target_fall_year: int) -> tuple[str, str]:
    """Return (actual_data_status, period_regime) for a target fall year."""
    if target_fall_year <= 2019:
        return ("audited_ode", "pre_covid")
    if target_fall_year == 2020:
        return ("audited_ode", "covid_2020_21")
    if target_fall_year <= 2025:
        return ("audited_ode", "post_covid")
    if target_fall_year == 2026:
        return ("preliminary_district_reported", "prelim_2026_27")
    raise ValueError(f"No observed actuals for target_fall_year={target_fall_year}")


def classify_post_boundary_redraw(
    level: str,
    entity_id: str,
    vintage_fall_year: int,
    target_fall_year: int,
) -> tuple[bool, str]:
    """Identify forecast cells invalidated by a subsequent board boundary redraw."""
    if level == "district":
        return (False, "")

    if level == "super_zone":
        if entity_id == "alberta_art_rutkin" and vintage_fall_year <= 2024 and target_fall_year >= 2025:
            return (True, "2025-26 Mary Woodward & Deer Creek -> Art Rutkin")
        return (False, "")

    if level == "school":
        reasons: list[str] = []
        if entity_id in {"Alberta Rider", "Art Rutkin"} and vintage_fall_year <= 2021 and target_fall_year >= 2023:
            reasons.append("2023-24 Alberta Rider -> Art Rutkin")
        if entity_id in {"Durham", "Bridgeport"} and vintage_fall_year <= 2023 and target_fall_year >= 2024:
            reasons.append("2024-25 Durham -> Bridgeport")
        if entity_id in {"Mary Woodward", "Deer Creek", "Art Rutkin"} and vintage_fall_year <= 2024 and target_fall_year >= 2025:
            reasons.append("2025-26 Mary Woodward & Deer Creek -> Art Rutkin")
        if reasons:
            return (True, "; ".join(reasons))
        return (False, "")

    raise ValueError(f"Unknown level: {level}")


def _build_observed_district_grade_table(
    obs_df: pd.DataFrame,
    prelim_df: pd.DataFrame,
) -> dict[tuple[int, str], tuple[float, str, str]]:
    """Build {(fall_year, grade): (actual, data_status, universe_note)} for District K-5.

    Aligned to neighborhood_elem + virtual (TTVA in 2021-22), excluding MITCH Charter
    and Lifeworks/other. Preliminary 2026-27 uses the 11-school K-5 sum (4,338).
    """
    nv = obs_df[
        obs_df["school_category"].isin(["neighborhood_elem", "virtual"])
        & obs_df["grade"].isin(GRADES_K5)
    ]
    by_yg = nv.groupby(["fall_year", "grade"], as_index=False)["enrollment"].sum()
    piv = by_yg.pivot(index="fall_year", columns="grade", values="enrollment")
    piv["G1_5"] = piv[["1", "2", "3", "4", "5"]].sum(axis=1)
    piv["K5_TOTAL"] = piv["K"] + piv["G1_5"]

    out: dict[tuple[int, str], tuple[float, str, str]] = {}
    for fy, row in piv.iterrows():
        fy_int = int(fy)
        note = (
            "neighborhood_11 + virtual_k5 (TTVA=291); excludes MITCH Charter & other"
            if fy_int == 2021
            else "neighborhood_11 + virtual_k5 (=0); excludes MITCH Charter & Lifeworks"
        )
        for grade in ("K", "G1_5", "K5_TOTAL"):
            out[(fy_int, grade)] = (float(row[grade]), "audited_ode", note)

    prelim_schools = prelim_df[prelim_df["school_category"] == "neighborhood_elem"]
    prelim_sum = float(prelim_schools["enrollment"].sum())
    prelim_chart_row = prelim_df[
        (prelim_df["school_category"] == "district_grade_group_total")
        & (prelim_df["grade"] == "K5_TOTAL")
    ]
    chart_val = int(prelim_chart_row["enrollment"].iloc[0]) if not prelim_chart_row.empty else int(prelim_sum)
    out[(2026, "K5_TOTAL")] = (
        prelim_sum,
        "preliminary_district_reported",
        f"prelim_2026_27 11-school K-5 sum ({int(prelim_sum)}; p.6 chart={chart_val}, diff={chart_val - int(prelim_sum)})",
    )
    return out


def _build_observed_school_table(
    obs_df: pd.DataFrame,
    prelim_df: pd.DataFrame,
) -> dict[tuple[int, str], tuple[float, str, str]]:
    """Build {(fall_year, school): (actual, data_status, universe_note)} for 11 schools."""
    sub = obs_df[
        obs_df["canonical_school_name"].isin(CANONICAL_11_SCHOOLS)
        & (obs_df["grade"] == "K5_TOTAL")
    ]
    out: dict[tuple[int, str], tuple[float, str, str]] = {}
    for _, row in sub.iterrows():
        out[(int(row["fall_year"]), str(row["canonical_school_name"]))] = (
            float(row["enrollment"]),
            "audited_ode",
            "audited ODE school K-5 total",
        )

    prelim_schools = prelim_df[prelim_df["school_category"] == "neighborhood_elem"]
    for _, row in prelim_schools.iterrows():
        out[(2026, str(row["canonical_school_name"]))] = (
            float(row["enrollment"]),
            "preliminary_district_reported",
            "prelim_2026_27 ClosureBoundaryReport11526.pdf p.8 K-5 total",
        )
    return out


def _build_observed_super_zone_table(
    sz_df: pd.DataFrame,
    school_actuals: dict[tuple[int, str], tuple[float, str, str]],
) -> dict[tuple[int, str], tuple[float, str, str]]:
    """Build {(fall_year, super_zone_id): (actual, data_status, universe_note)}."""
    out: dict[tuple[int, str], tuple[float, str, str]] = {}
    sz_k5 = sz_df[sz_df["grade"] == "K5_TOTAL"]
    for _, row in sz_k5.iterrows():
        out[(int(row["fall_year"]), str(row["super_zone_id"]))] = (
            float(row["enrollment"]),
            "audited_ode",
            f"super_zones sum ({row['member_schools']})",
        )
    for sz_id, members in SUPER_ZONE_MEMBERS.items():
        val = sum(school_actuals[(2026, m)][0] for m in members)
        out[(2026, sz_id)] = (
            float(val),
            "preliminary_district_reported",
            f"prelim_2026_27 sum ({'|'.join(members)})",
        )
    return out


def _extract_district_forecasts(psu_df: pd.DataFrame) -> pd.DataFrame:
    """Prepare District Total forecasts for grades K, G1_5, and K5_TOTAL with Low/High bounds."""
    dt = psu_df[
        (~psu_df["is_actual"])
        & (psu_df["horizon_h"] >= 1)
        & (psu_df["target_fall_year"] <= 2026)
        & (psu_df["canonical_school_name"] == "District Total")
    ].copy()

    meta_cols = [
        "vintage_year",
        "vintage_fall_year",
        "forecast_author",
        "scenario",
        "target_school_year",
        "target_fall_year",
        "horizon_h",
    ]
    piv = dt.pivot_table(
        index=meta_cols,
        columns="grade",
        values="predicted_enrollment",
        aggfunc="first",
    ).reset_index()
    grade_1_5_cols = ["1", "2", "3", "4", "5"]
    has_g15 = piv[grade_1_5_cols].notna().all(axis=1)
    piv["G1_5"] = np.where(has_g15, piv[grade_1_5_cols].sum(axis=1), np.nan)

    long_rows = piv.melt(
        id_vars=meta_cols,
        value_vars=["K", "G1_5", "K5_TOTAL"],
        var_name="grade",
        value_name="predicted_enrollment",
    ).dropna(subset=["predicted_enrollment"])

    primary = long_rows[long_rows["scenario"].isin(PRIMARY_SCENARIOS)].rename(
        columns={"scenario": "scenario_evaluated"}
    )
    low = (
        long_rows[long_rows["scenario"] == "Low"][
            ["vintage_year", "target_fall_year", "grade", "predicted_enrollment"]
        ]
        .rename(columns={"predicted_enrollment": "low_prediction"})
    )
    high = (
        long_rows[long_rows["scenario"] == "High"][
            ["vintage_year", "target_fall_year", "grade", "predicted_enrollment"]
        ]
        .rename(columns={"predicted_enrollment": "high_prediction"})
    )
    merged = primary.merge(low, on=["vintage_year", "target_fall_year", "grade"], how="left")
    merged = merged.merge(high, on=["vintage_year", "target_fall_year", "grade"], how="left")

    # Add TTVA component note for 2021-22 vintage K5_TOTAL
    ttva_map = (
        psu_df[
            (~psu_df["is_actual"])
            & (psu_df["vintage_year"] == "2021-22")
            & (psu_df["scenario"] == "Middle")
            & (psu_df["canonical_school_name"] == "Tigard-Tualatin Virtual Academy")
            & (psu_df["grade"] == "K5_TOTAL")
        ]
        .set_index("target_fall_year")["predicted_enrollment"]
        .to_dict()
    )
    merged["extra_note"] = merged.apply(
        lambda r: (
            f"Includes TTVA forecast={int(ttva_map[r['target_fall_year']])} vs actual=0"
            if r["vintage_year"] == "2021-22"
            and r["grade"] == "K5_TOTAL"
            and r["target_fall_year"] in ttva_map
            else ""
        ),
        axis=1,
    )
    merged["level"] = "district"
    merged["entity_id"] = "district_k5"
    return merged


def _extract_school_and_super_zone_forecasts(psu_df: pd.DataFrame) -> pd.DataFrame:
    """Prepare Base/Middle K5_TOTAL forecasts for 11 schools and 3 super-zones."""
    sch = psu_df[
        (~psu_df["is_actual"])
        & (psu_df["horizon_h"] >= 1)
        & (psu_df["target_fall_year"] <= 2026)
        & (psu_df["scenario"].isin(PRIMARY_SCENARIOS))
        & (psu_df["grade"] == "K5_TOTAL")
        & (psu_df["canonical_school_name"].isin(CANONICAL_11_SCHOOLS))
    ].copy()

    sch_df = sch[
        [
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
        ]
    ].rename(
        columns={
            "scenario": "scenario_evaluated",
            "canonical_school_name": "entity_id",
        }
    )
    sch_df["level"] = "school"
    sch_df["low_prediction"] = np.nan
    sch_df["high_prediction"] = np.nan
    sch_df["extra_note"] = ""

    # Aggregate member schools present in each (vintage, target) for each Super-Zone
    sz_frames: list[pd.DataFrame] = []
    group_cols = [
        "vintage_year",
        "vintage_fall_year",
        "forecast_author",
        "scenario_evaluated",
        "target_school_year",
        "target_fall_year",
        "horizon_h",
        "grade",
    ]
    for sz_id, members in SUPER_ZONE_MEMBERS.items():
        sub = sch_df[sch_df["entity_id"].isin(members)]
        agg = sub.groupby(group_cols, as_index=False)["predicted_enrollment"].sum()
        agg["level"] = "super_zone"
        agg["entity_id"] = sz_id
        agg["low_prediction"] = np.nan
        agg["high_prediction"] = np.nan
        agg["extra_note"] = f"Sum of available member schools in vintage ({'|'.join(members)})"
        sz_frames.append(agg)

    return pd.concat([sch_df, *sz_frames], ignore_index=True)


def build_psu_audit_errors(processed_dir: Path = PROCESSED_DIR) -> pd.DataFrame:
    """Build row-level PSU/FLO forecast error table across District, Super-Zone, and 11 Schools."""
    inputs = load_audit_inputs(processed_dir)
    psu_df = inputs["psu_vintages"]
    obs_df = inputs["observed_enrollment"]
    rec_df = inputs["reconciliation"]
    sz_df = inputs["super_zones"]
    prelim_df = inputs["prelim_2026_27"]

    verify_spring_update_duplicate(psu_df)
    verify_observed_universe_alignment(psu_df, rec_df)

    district_actuals = _build_observed_district_grade_table(obs_df, prelim_df)
    school_actuals = _build_observed_school_table(obs_df, prelim_df)
    sz_actuals = _build_observed_super_zone_table(sz_df, school_actuals)

    dist_fc = _extract_district_forecasts(psu_df)
    sch_sz_fc = _extract_school_and_super_zone_forecasts(psu_df)
    combined = pd.concat([dist_fc, sch_sz_fc], ignore_index=True)

    records: list[dict[str, Any]] = []
    for _, row in combined.iterrows():
        level = str(row["level"])
        entity_id = str(row["entity_id"])
        grade = str(row["grade"])
        target_fy = int(row["target_fall_year"])
        vintage_fy = int(row["vintage_fall_year"])
        vintage_yr = str(row["vintage_year"])

        if level == "district":
            lookup = district_actuals.get((target_fy, grade))
        elif level == "super_zone":
            lookup = sz_actuals.get((target_fy, entity_id))
        else:
            lookup = school_actuals.get((target_fy, entity_id))

        if lookup is None:
            continue

        actual_val, actual_status, universe_note = lookup
        if actual_val <= 0:
            raise ValueError(f"Non-positive actual for {(level, entity_id, grade, target_fy)}: {actual_val}")

        # Skip K / G1_5 rows for 2026-27 prelim since Closure Report has no grade breakdown
        if actual_status == "preliminary_district_reported" and grade != "K5_TOTAL":
            continue

        _, period_regime = classify_period_regime(target_fy)
        is_dup = vintage_yr == DUPLICATE_VINTAGE_YEAR
        is_redraw, redraw_note = classify_post_boundary_redraw(level, entity_id, vintage_fy, target_fy)

        pred = float(row["predicted_enrollment"])
        err = pred - actual_val
        abs_err = abs(err)
        pct_err = 100.0 * err / actual_val
        abs_pct_err = abs(pct_err)

        low_val = float(row["low_prediction"]) if pd.notna(row["low_prediction"]) else np.nan
        high_val = float(row["high_prediction"]) if pd.notna(row["high_prediction"]) else np.nan
        range_pub = bool(pd.notna(low_val) and pd.notna(high_val))
        if range_pub:
            in_range: bool | None = bool(low_val <= actual_val <= high_val)
            if actual_val < low_val:
                range_pos = "below_low"
            elif actual_val > high_val:
                range_pos = "above_high"
            else:
                range_pos = "within_range"
        else:
            in_range = None
            range_pos = "no_range_published"

        extra_note = str(row.get("extra_note", "") or "")
        full_note = f"{universe_note}; {extra_note}".strip("; ")

        records.append(
            {
                "level": level,
                "entity_id": entity_id,
                "grade": grade,
                "vintage_year": vintage_yr,
                "vintage_fall_year": vintage_fy,
                "forecast_author": str(row["forecast_author"]),
                "forecast_author_short": AUTHOR_SHORT_MAP[str(row["forecast_author"])],
                "scenario_evaluated": str(row["scenario_evaluated"]),
                "target_school_year": str(row["target_school_year"]),
                "target_fall_year": target_fy,
                "horizon_h": int(row["horizon_h"]),
                "is_h1_to_5": bool(1 <= int(row["horizon_h"]) <= 5),
                "actual_data_status": actual_status,
                "period_regime": period_regime,
                "is_duplicate_vintage": is_dup,
                "included_in_aggregates": not is_dup,
                "is_post_boundary_redraw": is_redraw,
                "boundary_redraw_note": redraw_note,
                "predicted_enrollment": pred,
                "actual_enrollment": actual_val,
                "error": err,
                "abs_error": abs_err,
                "pct_error": pct_err,
                "abs_pct_error": abs_pct_err,
                "low_prediction": low_val,
                "high_prediction": high_val,
                "range_published": range_pub,
                "actual_in_low_high_range": in_range,
                "range_position": range_pos,
                "error_sign_convention": ERROR_SIGN_CONVENTION,
                "observed_universe_note": full_note,
            }
        )

    level_rank = {"district": 0, "super_zone": 1, "school": 2}
    grade_rank = {"K5_TOTAL": 0, "K": 1, "G1_5": 2}
    df = pd.DataFrame(records)
    df["_lrank"] = df["level"].map(level_rank)
    df["_grank"] = df["grade"].map(grade_rank)
    df = (
        df.sort_values(["_lrank", "entity_id", "_grank", "vintage_fall_year", "vintage_year", "horizon_h"])
        .drop(columns=["_lrank", "_grank"])
        .reset_index(drop=True)
    )
    return df


def compute_metric_row(
    sub: pd.DataFrame,
    *,
    level: str,
    entity_scope: str,
    grade: str,
    horizon_label: str,
    author_regime: str,
    actual_data_status: str,
    period_regime: str,
    boundary_regime: str,
) -> dict[str, Any]:
    """Compute standardized accuracy metrics for a slice of psu_audit_errors."""
    n_obs = int(len(sub))
    sum_act = float(sub["actual_enrollment"].sum())
    sum_err = float(sub["error"].sum())
    sum_abs_err = float(sub["abs_error"].sum())

    ranged = sub[sub["range_published"]]
    n_range = int(len(ranged))
    n_in_range = int(ranged["actual_in_low_high_range"].sum()) if n_range > 0 else 0
    pct_in_range = (100.0 * n_in_range / n_range) if n_range > 0 else np.nan

    return {
        "level": level,
        "entity_scope": entity_scope,
        "grade": grade,
        "horizon_h": horizon_label,
        "author_regime": author_regime,
        "actual_data_status": actual_data_status,
        "period_regime": period_regime,
        "boundary_regime": boundary_regime,
        "n_obs": n_obs,
        "signed_bias": float(sub["error"].mean()),
        "mpe_pct": float(sub["pct_error"].mean()),
        "mae": float(sub["abs_error"].mean()),
        "wape_pct": 100.0 * sum_abs_err / sum_act,
        "rmse": float(np.sqrt((sub["error"] ** 2).mean())),
        "net_bias_wpe_pct": 100.0 * sum_err / sum_act,
        "mean_actual": float(sub["actual_enrollment"].mean()),
        "mean_predicted": float(sub["predicted_enrollment"].mean()),
        "min_error": float(sub["error"].min()),
        "max_error": float(sub["error"].max()),
        "n_range_published": n_range,
        "n_in_low_high_range": n_in_range,
        "pct_in_low_high_range": pct_in_range,
        "error_sign_convention": ERROR_SIGN_CONVENTION,
    }


def _emit_horizon_metrics(
    sub: pd.DataFrame,
    out_rows: list[dict[str, Any]],
    *,
    level: str,
    entity_scope: str,
    grade: str,
    author_regime: str,
    actual_data_status: str,
    period_regime: str,
    boundary_regime: str,
    include_all_h: bool = False,
) -> None:
    """Emit h=1..5, overall_h1_to_5, and optionally overall_all_h rows for a slice."""
    sub_h15 = sub[sub["horizon_h"].isin(PRIMARY_HORIZONS)]
    if not sub_h15.empty:
        for h in PRIMARY_HORIZONS:
            h_sub = sub_h15[sub_h15["horizon_h"] == h]
            if not h_sub.empty:
                out_rows.append(
                    compute_metric_row(
                        h_sub,
                        level=level,
                        entity_scope=entity_scope,
                        grade=grade,
                        horizon_label=str(h),
                        author_regime=author_regime,
                        actual_data_status=actual_data_status,
                        period_regime=period_regime,
                        boundary_regime=boundary_regime,
                    )
                )
        out_rows.append(
            compute_metric_row(
                sub_h15,
                level=level,
                entity_scope=entity_scope,
                grade=grade,
                horizon_label="overall_h1_to_5",
                author_regime=author_regime,
                actual_data_status=actual_data_status,
                period_regime=period_regime,
                boundary_regime=boundary_regime,
            )
        )
    if include_all_h and not sub.empty and (sub["horizon_h"] > 5).any():
        out_rows.append(
            compute_metric_row(
                sub,
                level=level,
                entity_scope=entity_scope,
                grade=grade,
                horizon_label="overall_all_h",
                author_regime=author_regime,
                actual_data_status=actual_data_status,
                period_regime=period_regime,
                boundary_regime=boundary_regime,
            )
        )


def build_psu_audit_metrics(errors_df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate accuracy metrics across horizons, levels, authors, periods, and boundary regimes."""
    base = errors_df[errors_df["included_in_aggregates"]].copy()
    rows: list[dict[str, Any]] = []

    period_defs: list[tuple[str, str, pd.Series]] = [
        ("audited_ode", "all_audited", base["actual_data_status"] == "audited_ode"),
        (
            "audited_ode",
            "ex_covid_audited",
            (base["actual_data_status"] == "audited_ode") & (base["period_regime"] != "covid_2020_21"),
        ),
        ("audited_ode", "pre_covid", base["period_regime"] == "pre_covid"),
        ("audited_ode", "covid_2020_21", base["period_regime"] == "covid_2020_21"),
        ("audited_ode", "post_covid", base["period_regime"] == "post_covid"),
        (
            "preliminary_district_reported",
            "prelim_2026_27",
            base["actual_data_status"] == "preliminary_district_reported",
        ),
    ]

    author_defs: list[tuple[str, pd.Series]] = [
        ("all_authors", pd.Series(True, index=base.index)),
        ("PSU PRC", base["forecast_author_short"] == "PSU PRC"),
        ("FLO Analytics", base["forecast_author_short"] == "FLO Analytics"),
    ]

    entity_configs: list[tuple[str, str, str, tuple[str, ...], str, pd.Series]] = [
        ("district", "district_k5", "boundary_invariant", ("K5_TOTAL", "K", "G1_5"), "all", base["level"] == "district"),
        ("super_zone", "all_super_zones", "super_zones", ("K5_TOTAL",), "all", base["level"] == "super_zone"),
        (
            "super_zone",
            "all_super_zones",
            "super_zones_boundary_consistent",
            ("K5_TOTAL",),
            "all",
            (base["level"] == "super_zone") & (~base["is_post_boundary_redraw"]),
        ),
        ("school", "all_11_schools", "raw", ("K5_TOTAL",), "all", base["level"] == "school"),
        (
            "school",
            "all_11_schools",
            "boundary_consistent",
            ("K5_TOTAL",),
            "all",
            (base["level"] == "school") & (~base["is_post_boundary_redraw"]),
        ),
    ]

    for sz_id in SUPER_ZONE_MEMBERS:
        entity_configs.append(
            ("super_zone", sz_id, "super_zones", ("K5_TOTAL",), "major_periods", (base["level"] == "super_zone") & (base["entity_id"] == sz_id))
        )
        if sz_id == "alberta_art_rutkin":
            entity_configs.append(
                (
                    "super_zone",
                    sz_id,
                    "super_zones_boundary_consistent",
                    ("K5_TOTAL",),
                    "major_periods",
                    (base["level"] == "super_zone") & (base["entity_id"] == sz_id) & (~base["is_post_boundary_redraw"]),
                )
            )

    for school in CANONICAL_11_SCHOOLS:
        entity_configs.append(
            ("school", school, "raw", ("K5_TOTAL",), "major_periods", (base["level"] == "school") & (base["entity_id"] == school))
        )
        entity_configs.append(
            (
                "school",
                school,
                "boundary_consistent",
                ("K5_TOTAL",),
                "major_periods",
                (base["level"] == "school") & (base["entity_id"] == school) & (~base["is_post_boundary_redraw"]),
            )
        )

    major_periods = {"all_audited", "ex_covid_audited", "prelim_2026_27"}
    for level, scope, boundary_regime, grades, period_mode, ent_mask in entity_configs:
        for grade in grades:
            grade_mask = ent_mask & (base["grade"] == grade)
            for actual_status, period_name, p_mask in period_defs:
                if period_mode == "major_periods" and period_name not in major_periods:
                    continue
                for author_name, a_mask in author_defs:
                    # For individual schools / zones in specific sub-periods, skip duplicate author cuts if same as all
                    sub = base[grade_mask & p_mask & a_mask]
                    if sub.empty:
                        continue
                    _emit_horizon_metrics(
                        sub,
                        rows,
                        level=level,
                        entity_scope=scope,
                        grade=grade,
                        author_regime=author_name,
                        actual_data_status=actual_status,
                        period_regime=period_name,
                        boundary_regime=boundary_regime,
                        include_all_h=(level == "district" and grade == "K5_TOTAL"),
                    )

    metrics_df = pd.DataFrame(rows)
    return metrics_df.reset_index(drop=True)


def run_vintage_backtest(
    processed_dir: Path = PROCESSED_DIR,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run multi-vintage PSU/FLO accuracy audit and save parquet + csv outputs."""
    errors_df = build_psu_audit_errors(processed_dir=processed_dir)
    metrics_df = build_psu_audit_metrics(errors_df)

    errors_df.to_parquet(processed_dir / "psu_audit_errors.parquet", index=False)
    errors_df.to_csv(processed_dir / "psu_audit_errors.csv", index=False)
    metrics_df.to_parquet(processed_dir / "psu_audit_metrics.parquet", index=False)
    metrics_df.to_csv(processed_dir / "psu_audit_metrics.csv", index=False)
    return errors_df, metrics_df


if __name__ == "__main__":
    err_df, met_df = run_vintage_backtest()
    print(f"Wrote psu_audit_errors ({len(err_df)} rows) and psu_audit_metrics ({len(met_df)} rows).")
    summary = met_df[
        (met_df["level"] == "district")
        & (met_df["grade"] == "K5_TOTAL")
        & (met_df["period_regime"].isin(["all_audited", "ex_covid_audited", "prelim_2026_27"]))
        & (met_df["horizon_h"].isin(["1", "2", "3", "4", "5", "overall_h1_to_5"]))
    ][
        [
            "period_regime",
            "author_regime",
            "horizon_h",
            "n_obs",
            "signed_bias",
            "mpe_pct",
            "mae",
            "wape_pct",
            "n_in_low_high_range",
            "n_range_published",
        ]
    ]
    print("\nDistrict K-5 Accuracy Summary:")
    print(summary.to_string(index=False))
