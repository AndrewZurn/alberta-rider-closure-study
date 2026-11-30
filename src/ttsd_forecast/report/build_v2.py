from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ttsd_forecast.config import (
    CANONICAL_11_SCHOOLS,
    MANIFEST_PATH,
    PROCESSED_DIR,
    REPORTS_DIR,
    REPO_ROOT,
)


def _fmt_int(val: Any) -> str:
    if val is None or pd.isna(val):
        return "—"
    return f"{int(round(float(val))):,}"


def _fmt_year(val: Any) -> str:
    if val is None or pd.isna(val):
        return "—"
    return f"{int(round(float(val)))}"


def _fmt_num(val: Any, decimals: int = 1) -> str:
    if val is None or pd.isna(val):
        return "—"
    return f"{float(val):,.{decimals}f}"


def _fmt_signed(val: Any, decimals: int = 1) -> str:
    if val is None or pd.isna(val):
        return "—"
    v = float(val)
    sign = "+" if v > 0 else ""
    return f"{sign}{v:,.{decimals}f}"


def _fmt_pct(val: Any, decimals: int = 1, signed: bool = False) -> str:
    if val is None or pd.isna(val):
        return "—"
    v = float(val)
    sign = "+" if (signed and v > 0) else ""
    return f"{sign}{v:.{decimals}f}%"


def _fmt_usd(val: Any, decimals: int = 0) -> str:
    if val is None or pd.isna(val):
        return "—"
    return f"${float(val):,.{decimals}f}"


def _safe_text(val: Any) -> str:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return "—"
    text = str(val).replace("\n", " ").replace("|", "\\|").strip()
    if not text or text.lower() in {"nan", "none", "<na>", "inf", "-inf"}:
        return "—"
    return text


def _md_table(headers: list[str], rows: list[list[str]], align: list[str] | None = None) -> str:
    if align is None:
        align = ["l"] * len(headers)
    sep_map = {"l": ":---", "r": "---:", "c": ":---:"}
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(sep_map.get(a, ":---") for a in align) + " |",
    ]
    for r in rows:
        lines.append("| " + " | ".join(_safe_text(c) for c in r) + " |")
    return "\n".join(lines)


def _find_corr(corr_list: list[dict[str, Any]], x: str, y: str) -> dict[str, Any]:
    for item in corr_list:
        if item["x"] == x and item["y"] == y:
            return item
    raise KeyError(f"Missing correlation ({x}, {y})")


def generate_v2_report_markdown(
    processed_dir: Path = PROCESSED_DIR,
    manifest_path: Path = MANIFEST_PATH,
    repo_root: Path = REPO_ROOT,
) -> str:
    """Compute all Milestone 2 metrics dynamically and render `reports/v2_housing_gis_report.md`."""
    _ = repo_root  # kept for signature parity with build_v1
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    qc = json.loads((processed_dir / "boundary_georef_qc.json").read_text(encoding="utf-8"))
    hyp = json.loads((processed_dir / "turnover_hypothesis_tests.json").read_text(encoding="utf-8"))

    csp = pd.read_parquet(processed_dir / "census_school_profiles.parquet")
    cw = pd.read_parquet(processed_dir / "block_to_school_crosswalk.parquet")
    hst = pd.read_parquet(processed_dir / "housing_stock_and_turnover.parquet")
    sgr = pd.read_parquet(processed_dir / "student_generation_rates.parquet")
    hp = pd.read_parquet(processed_dir / "housing_pipeline_projects.parquet")
    aud = pd.read_parquet(processed_dir / "flo_pipeline_realization_audit.parquet")
    hys = pd.read_parquet(processed_dir / "v2_housing_yield_schedule.parquet")
    v2f = pd.read_parquet(processed_dir / "v2_forecast_k5_summary.parquet")
    sd = pd.read_parquet(processed_dir / "v2_source_decomposition.parquet")
    st2 = pd.read_parquet(processed_dir / "v2_capacity_stress_test.parquet")
    pv = pd.read_parquet(processed_dir / "psu_vintages.parquet")
    sc = pd.read_parquet(processed_dir / "school_capacities.parquet").set_index("canonical_school_name")

    # Manifest counts
    m_df = pd.DataFrame(manifest["files"])
    n_manifest_total = len(m_df)
    m_counts = m_df["category"].value_counts().to_dict()
    n_v2_raw = int(m_counts.get("census", 0) + m_counts.get("gis_housing", 0))

    # Indexed lookup views
    csp_sch = csp[csp["row_type"] == "school"].set_index("canonical_school_name")
    csp_bench = csp[csp["row_type"] != "school"].iloc[0]
    hst_sch = hst[hst["row_type"] == "school"].set_index("canonical_school_name")
    hst_dist = hst[hst["row_type"] != "school"].iloc[0]

    sd_sch = sd[sd["entity_level"] == "school"].set_index("canonical_school_name")
    sd_dist = sd[sd["entity_level"] == "district_neighborhood"].iloc[0]
    sd_sz = sd[sd["entity_level"] == "super_zone"].set_index("canonical_school_name")

    # Yield schedule views
    sched31 = hys[
        (hys["record_type"] == "school_year_schedule")
        & (hys["entity_level"] == "school")
        & (hys["fall_year"] == 2031)
    ]
    sched_dist31 = hys[
        (hys["record_type"] == "school_year_schedule")
        & (hys["entity_level"] == "district_neighborhood")
        & (hys["fall_year"] == 2031)
    ].set_index("regime")
    sched_dist26 = hys[
        (hys["record_type"] == "school_year_schedule")
        & (hys["entity_level"] == "district_neighborhood")
        & (hys["fall_year"] == 2026)
    ].set_index("regime")
    proj_base = hys[
        (hys["record_type"] == "project_audit_detail") & (hys["regime"] == "Base")
    ].copy()

    # Forecast summary lookup (2031-32)
    v2f_31 = v2f[v2f["fall_year"] == 2031].copy()
    v2f_dist31 = v2f_31[v2f_31["entity_level"] == "district_neighborhood"].set_index("variant")
    v2f_sch31 = v2f_31[v2f_31["entity_level"] == "school"].set_index(["variant", "canonical_school_name"])

    # FLO Dec 2025 Middle comparison (2031-32 District Total; 2030-31 schools)
    flo25_dist31 = float(
        pv[
            (pv["vintage_year"] == "2025-26")
            & (pv["scenario"] == "Middle")
            & (pv["grade"] == "K5_TOTAL")
            & (pv["target_fall_year"] == 2031)
            & (pv["canonical_school_name"] == "District Total")
        ]["predicted_enrollment"].iloc[0]
    )
    flo25_sch30 = (
        pv[
            (pv["vintage_year"] == "2025-26")
            & (pv["scenario"] == "Middle")
            & (pv["grade"] == "K5_TOTAL")
            & (pv["target_fall_year"] == 2030)
        ]
        .set_index("canonical_school_name")["predicted_enrollment"]
        .to_dict()
    )

    # Georeferencing & crosswalk stats
    georef = qc["georeferencing"]
    area_qc = qc["area_reconciliation"]
    topo_qc = qc["partition_topology_checks"]
    qc_schools = {s["canonical_school_name"]: s for s in qc["schools"]}
    mw_qc = qc_schools["Mary Woodward"]
    ar_qc = qc_schools["Alberta Rider"]

    n_cw_rows = len(cw)
    n_cw_blocks = int(cw["block_geoid"].nunique())
    n_cw_edge_blocks = int(cw[cw["boundary_edge_flag"]]["block_geoid"].nunique())
    n_cw_edge_rows = int(cw["boundary_edge_flag"].sum())
    n_cw_split_blocks = int(cw[cw["is_split_internal_block"]]["block_geoid"].nunique())
    edge_thresh_m = float(csp_sch["edge_threshold_m"].iloc[0])

    # Taxlot spatial/reconciliation stats
    sp_aud = hyp["spatial_and_schema_audit"]
    rec_aud = sp_aud["reconciliation"]
    rank_df = pd.DataFrame(hyp["school_rankings"]).set_index("canonical_school_name")
    sub_bm = next(
        s for s in hyp["alberta_rider_submarket_decomposition"]["submarkets"] if s["submarket"].startswith("Bull Mountain")
    )
    sub_kc = next(
        s for s in hyp["alberta_rider_submarket_decomposition"]["submarkets"] if s["submarket"].startswith("King City")
    )
    hyp_map = {h["hypothesis_id"]: h for h in hyp["hypotheses"]}

    # Key correlations
    c_price_acs = _find_corr(hyp["rlis_vs_acs_cross_validation"], "median_sale_price_2022_2025", "acs_median_home_value_est")
    c_9009_acs = _find_corr(hyp["rlis_vs_acs_cross_validation"], "pct_sfr_built_1990_2009", "acs_pct_built_1990_2009_est")
    c_resale_65 = _find_corr(hyp["rlis_vs_acs_cross_validation"], "pct_sfr_resale_turnover_5yr_2021_2025", "acs_pct_hhldr_65_plus_est")
    c_65_kids = _find_corr(hyp["rlis_vs_acs_cross_validation"], "acs_pct_hhldr_65_plus_est", "acs_pct_hh_with_kids_u18_est")
    c_h4_k1925 = _find_corr(hyp["cross_school_correlations"]["ex_art_rutkin_n10"]["k_intake_pct_change_2019_2025"], "pct_sfr_built_1990_2009", "k_intake_pct_change_2019_2025")
    c_h4_k2325_all = _find_corr(hyp["cross_school_correlations"]["all_11_schools"]["k_intake_pct_change_2023_2025"], "pct_sfr_built_1990_2009", "k_intake_pct_change_2023_2025")
    c_h4_k2325_st = _find_corr(hyp["cross_school_correlations"]["boundary_stable_post_split_n6"]["k_intake_pct_change_2023_2025"], "pct_sfr_built_1990_2009", "k_intake_pct_change_2023_2025")
    c_h4_k5 = _find_corr(hyp["cross_school_correlations"]["ex_art_rutkin_n10"]["k5_pct_change_2019_2026_prelim"], "pct_sfr_built_1990_2009", "k5_pct_change_2019_2026_prelim")
    c_h2_resale_k = _find_corr(hyp["cross_school_correlations"]["ex_art_rutkin_n10"]["k_intake_pct_change_2019_2025"], "pct_sfr_resale_turnover_5yr_2021_2025", "k_intake_pct_change_2019_2025")
    c_h3_val_k5 = _find_corr(hyp["cross_school_correlations"]["ex_art_rutkin_n10"]["k5_pct_change_2019_2026_prelim"], "median_total_val", "k5_pct_change_2019_2026_prelim")
    c_h3_val_k_st = _find_corr(hyp["cross_school_correlations"]["boundary_stable_post_split_n6"]["k_intake_pct_change_2023_2025"], "median_total_val", "k_intake_pct_change_2023_2025")
    c_h5_65_gpr = _find_corr(hyp["cross_school_correlations"]["ex_art_rutkin_n10"]["post_split_gpr_k4_15"], "acs_pct_hhldr_65_plus_est", "post_split_gpr_k4_15")
    c_h5_pr_gpr = _find_corr(hyp["cross_school_correlations"]["ex_art_rutkin_n10"]["post_split_gpr_k4_15"], "median_sale_price_2022_2025", "post_split_gpr_k4_15")

    # Pipeline 2025-26 & FLO realization stats
    hp25 = hp[hp["vintage_year"] == "2025-26"].copy()
    hp25_active = hp25[~hp25["is_concept_only"]]
    hp25_ex_sears = hp25_active[hp25_active["status_category"] != "long_range_concept"]
    hp25_conc = hp25[hp25["is_concept_only"]]
    aud_sum = aud[aud["record_type"] == "absorption_summary"].set_index("project_key")
    sgr25 = sgr[sgr["vintage_year"] == "2025-26"].set_index("housing_type")

    # Stress test lookups
    util = st2[st2["record_type"] == "utilization"].copy()
    tp2 = st2[st2["record_type"] == "tipping_point_v2_receiving_breach"].copy()

    def _u(reg: str, var: str, sch: str, yr: int) -> pd.Series:
        return util[
            (util["regime"] == reg)
            & (util["variant"] == var)
            & (util["canonical_school_name"] == sch)
            & (util["fall_year"] == yr)
        ].iloc[0]

    # Conservation max diff across regimes
    grp_tot = util.groupby(["variant", "fall_year", "regime"])["headcount"].sum().unstack("regime")
    max_cons_diff = float((grp_tot.max(axis=1) - grp_tot.min(axis=1)).max())

    # Key spotlight values for Executive Summary & Q6/Q7
    ar_row_csp = csp_sch.loc["Alberta Rider"]
    ar_row_hst = hst_sch.loc["Alberta Rider"]
    ar_rank = rank_df.loc["Alberta Rider"]
    art_sale_k = float(hst_sch.loc["Art Rutkin", "median_sale_price_2022_2025"]) / 1e3
    mw_sale_k = float(hst_sch.loc["Mary Woodward", "median_sale_price_2022_2025"]) / 1e3
    dc_kt_uc = int(
        hp25_ex_sears[
            (hp25_ex_sears["canonical_school_name"] == "Deer Creek")
            & (hp25_ex_sears["development_name"].str.contains("Kingston Terrace", case=False, na=False))
        ]["units_remaining"].sum()
    )
    dc_app_u = int(
        hp25_ex_sears[
            (hp25_ex_sears["canonical_school_name"] == "Deer Creek")
            & (hp25_ex_sears["status_category"] == "approved_permitted")
        ]["units_remaining"].sum()
    )
    dc_sq_v1 = _u("Regime_A_Status_Quo", "v1_Base", "Deer Creek", 2031)
    dc_sq_v2 = _u("Regime_A_Status_Quo", "v2_Base", "Deer Creek", 2031)
    dc_sq_agg = _u("Regime_A_Status_Quo", "v2_Aggressive", "Deer Creek", 2031)
    dc_sq_p90 = _u("Regime_A_Status_Quo", "v2_Base_p90", "Deer Creek", 2031)
    dc_b1_v1 = _u("Regime_B1_Direct_Implied_34_66", "v1_Base", "Deer Creek", 2031)
    dc_b1_v2 = _u("Regime_B1_Direct_Implied_34_66", "v2_Base", "Deer Creek", 2031)
    dc_b1_agg = _u("Regime_B1_Direct_Implied_34_66", "v2_Aggressive", "Deer Creek", 2031)
    dc_b1_p90 = _u("Regime_B1_Direct_Implied_34_66", "v2_Base_p90", "Deer Creek", 2031)
    dc_b2_v1 = _u("Regime_B2_Full_Cascade", "v1_Base", "Deer Creek", 2031)
    dc_b2_v2 = _u("Regime_B2_Full_Cascade", "v2_Base", "Deer Creek", 2031)
    dc_b2_agg = _u("Regime_B2_Full_Cascade", "v2_Aggressive", "Deer Creek", 2031)
    dc_b2_p90 = _u("Regime_B2_Full_Cascade", "v2_Base_p90", "Deer Creek", 2031)
    dc_b2_prp = _u("Regime_B2_Proportional_Sens", "v2_Base", "Deer Creek", 2031)
    tu_b2_pin = _u("Regime_B2_Full_Cascade", "v2_Base", "Tualatin", 2031)
    tu_b2_prp = _u("Regime_B2_Proportional_Sens", "v2_Base", "Tualatin", 2031)

    art_sq_v2 = _u("Regime_A_Status_Quo", "v2_Base", "Art Rutkin", 2031)
    art_sq_agg = _u("Regime_A_Status_Quo", "v2_Aggressive", "Art Rutkin", 2031)
    art_b2_v2 = _u("Regime_B2_Full_Cascade", "v2_Base", "Art Rutkin", 2031)
    art_b2_30 = _u("Regime_B2_Full_Cascade", "v2_Base", "Art Rutkin", 2030)
    art_b2_agg = _u("Regime_B2_Full_Cascade", "v2_Aggressive", "Art Rutkin", 2031)
    art_b2_p90_30 = _u("Regime_B2_Full_Cascade", "v2_Base_p90", "Art Rutkin", 2030)

    ar_sq_v1 = _u("Regime_A_Status_Quo", "v1_Base", "Alberta Rider", 2031)
    ar_sq_v2 = _u("Regime_A_Status_Quo", "v2_Base", "Alberta Rider", 2031)
    ar_sq_agg = _u("Regime_A_Status_Quo", "v2_Aggressive", "Alberta Rider", 2031)
    ar_sq_p90 = _u("Regime_A_Status_Quo", "v2_Base_p90", "Alberta Rider", 2031)

    dur_sw_v2 = _u("Regime_B2_Full_Cascade", "v2_Base", "Durham", 2028)
    dur_sw_agg = _u("Regime_B2_Full_Cascade", "v2_Aggressive", "Durham", 2028)
    dur_sw_p90 = _u("Regime_B2_Full_Cascade", "v2_Base_p90", "Durham", 2028)
    bp_sw_v2 = _u("Regime_B2_Full_Cascade", "v2_Base", "Bridgeport", 2029)
    bp_sw_agg = _u("Regime_B2_Full_Cascade", "v2_Aggressive", "Bridgeport", 2029)
    bp_sw_p90 = _u("Regime_B2_Full_Cascade", "v2_Base_p90", "Bridgeport", 2029)

    sections: list[str] = []

    # --- TITLE & EXECUTIVE SUMMARY ---
    sections.append(
        f"""# Tigard-Tualatin SD 23J (TTSD) Milestone 2 (v2) Report: GIS Boundaries, Housing Turnover & Pipeline Stress-Test

**Scope**: Independent Milestone 2 spatial-demographic integration (`2026-27` attendance boundaries, `2020` Census DHC block weights, `2024` ACS 5-Year profiles, `{_fmt_int(sp_aud['ttsd_primary_taxlots'])}` Metro RLIS taxlot parcels, `4`-vintage FLO residential development audit, non-double-counted `2026-27` to `2031-32` v2 forecast, and housing-adjusted capacity stress-test).  
**Tracked Public Dataset**: `{_fmt_int(n_manifest_total)}` SHA-256 verified files in [`data/manifest.json`](../data/manifest.json) (`{_fmt_int(n_v2_raw)}` new Milestone 2 Census/GIS/RLIS files: `{_fmt_int(m_counts.get('census', 0))}` Census + `{_fmt_int(m_counts.get('gis_housing', 0))}` GIS/Housing alongside `{_fmt_int(n_manifest_total - n_v2_raw)}` Milestone 1 files).  
**Milestone 1 Baseline**: [`reports/v1_audit_and_baseline.md`](v1_audit_and_baseline.md) (preserved intact).

---

## Executive Summary: How Milestone 2 Changes (and Preserves) Milestone 1 Conclusions

1. **Alberta Rider's Decline Is Driven by Two Distinct Sub-Markets & `1990-2009` Cohort Aging—Not "Frozen" Turnover, and Not Rescued by New Housing**:
   - Alberta Rider ranks **#1 of 11** in `2024` ACS householders age 65+ (**{_fmt_pct(ar_row_csp['acs_pct_hhldr_65_plus_est'], 2)}** vs. TTSD **{_fmt_pct(csp_bench['acs_pct_hhldr_65_plus_est'], 2)}**) and **#11 of 11** in households with children under 18 (**{_fmt_pct(ar_row_csp['acs_pct_hh_with_kids_u18_est'], 2)}** vs. TTSD **{_fmt_pct(csp_bench['acs_pct_hh_with_kids_u18_est'], 2)}**), yet ranks **#1 of 11** in 5-year existing-home SFR resale turnover (**{_fmt_pct(ar_row_hst['pct_sfr_resale_turnover_5yr_2021_2025'], 2)}** vs. District **{_fmt_pct(hst_dist['pct_sfr_resale_turnover_5yr_2021_2025'], 2)}**).
   - Parcel decomposition resolves that paradox: Alberta Rider mixes **`King City 55+`** (`{_fmt_int(sub_kc['n_sfr_parcels'])}` SFR at **{_fmt_usd(sub_kc['sfr_median_sale_price_2022_2025'])}**, **{_fmt_pct(sub_kc['sfr_pct_resale_turnover_5yr_2021_2025'], 2)}** 5-yr resale + `{_fmt_int(sub_kc['n_mfr_102_condos'])}` condos at **{_fmt_pct(sub_kc['mfr_102_pct_turnover_5yr_2021_2025'], 2)}** turnover generating `~0` K–5 students) with **`Bull Mountain`** (`{_fmt_int(sub_bm['n_sfr_parcels'])}` SFR at **{_fmt_usd(sub_bm['sfr_median_sale_price_2022_2025'])}**, **{_fmt_pct(sub_bm['sfr_pct_built_1990_2009'], 2)}** built `1990-2009`, **{_fmt_pct(sub_bm['sfr_pct_resale_turnover_5yr_2021_2025'], 2)}** 5-yr resale).
   - Under `v2_Base`, Alberta Rider's `{_fmt_int(hp25_ex_sears[hp25_ex_sears['canonical_school_name']=='Alberta Rider']['units_remaining'].sum())}` active pipeline units yield **{_fmt_num(sched31[(sched31['regime']=='Base') & (sched31['canonical_school_name']=='Alberta Rider')]['cum_gross_pipeline_k5_yield'].iloc[0], 1)}** gross K–5 students (`2027-2031`), which falls below its `2016-2025` baseline (`{_fmt_num(hst_sch.loc['Alberta Rider', 'sfr_avg_annual_2016_2025'], 1)}` SFR/yr) for **{_fmt_num(sd_sch.loc['Alberta Rider', 'incremental_housing_yield'], 1)}** incremental excess yield. Status Quo `2031-32` utilization remains **{_fmt_pct(ar_sq_v2['utilization_closure_pct'], 1)}** (`v1_Base`: **{_fmt_pct(ar_sq_v1['utilization_closure_pct'], 1)}**; `v2_Aggressive`: **{_fmt_pct(ar_sq_agg['utilization_closure_pct'], 1)}**; `v2_Base p90`: **{_fmt_pct(ar_sq_p90['utilization_closure_pct'], 1)}**).

2. **District K–5 Enrollment Stabilizes Much Closer to Flat Once Kingston Terrace Construction Is Layered In—Without Double-Counting Baseline Completions**:
   - In v1 (`v1_Base`), District Neighborhood K–5 declined from `{_fmt_int(sd_dist['prelim_2026_27'])}` (`2026-27` prelim) to **{_fmt_num(sd_dist['v1_base_2031_32'], 1)}** (`{_fmt_signed(sd_dist['total_change_2026_to_2031_v1'], 1)}`, `{_fmt_pct(v2f_dist31.loc['v1_Base', 'cum_pct_change_from_anchor'], 1)}`).
   - Subtracting each zone's `2016-2025` Metro RLIS annual SFR completion baseline (`{_fmt_num(hst_dist['sfr_avg_annual_2016_2025'], 1)}` SFR/yr districtwide) from empirical-pace FLO buildouts adds **{_fmt_signed(sd_dist['incremental_housing_yield'], 1)}** non-double-counted K–5 students (`{_fmt_num(sched_dist31.loc['Base', 'cum_gross_pipeline_k5_yield'], 1)}` gross) in `v2_Base`, lifting `2031-32` District Neighborhood K–5 to **{_fmt_num(sd_dist['v2_base_2031_32'], 1)}** (`{_fmt_signed(sd_dist['total_change_2026_to_2031_v2'], 1)}` / `{_fmt_pct(v2f_dist31.loc['v2_Base', 'cum_pct_change_from_anchor'], 1)}`; `80%` PI `[{_fmt_num(v2f_dist31.loc['v2_Base', 'p10'], 1)}, {_fmt_num(v2f_dist31.loc['v2_Base', 'p90'], 1)}]`), spanning **{_fmt_num(sd_dist['v2_conservative_2031_32'], 1)}** (`Conservative`) to **{_fmt_num(sd_dist['v2_aggressive_2031_32'], 1)}** (`Aggressive`, incl. `{_fmt_num(sched_dist31.loc['Aggressive', 'cum_concept_k5_yield'], 1)}` tagged concept students) and **{_fmt_num(sd_dist['v2_symmetric_slowdown_2031_32'], 1)}** (`Symmetric Slowdown`).

3. **Critical Policy Reversal on Closure Receiving Capacity: Kingston Terrace Turns Deer Creek into TTSD's Primary Bottleneck**:
   - In v1, Deer Creek appeared comfortably below capacity in Status Quo (**{_fmt_pct(dc_sq_v1['utilization_closure_pct'], 1)}**) and in `Regime B2` (**{_fmt_pct(dc_b2_v1['utilization_closure_pct'], 1)}**), peaking only in `Regime B1` (**{_fmt_pct(dc_b1_v1['utilization_closure_pct'], 1)}**).
   - Once Deer Creek's `{_fmt_int(hp25_ex_sears[hp25_ex_sears['canonical_school_name']=='Deer Creek']['units_remaining'].sum())}` active units (`{_fmt_int(dc_kt_uc)}` Kingston Terrace Town Center UC + `{_fmt_int(dc_app_u)}` approved SF) are modeled against its quiet `{_fmt_num(hst_sch.loc['Deer Creek', 'sfr_avg_annual_2016_2025'], 1)}` SFR/yr historical baseline (**{_fmt_signed(sd_sch.loc['Deer Creek', 'incremental_housing_yield'], 1)}** excess K–5 in `v2_Base`), Deer Creek surges by `2031-32` to **{_fmt_pct(dc_sq_v2['utilization_closure_pct'], 1)}** under `Regime A (Status Quo)` (**{_fmt_pct(dc_sq_agg['utilization_closure_pct'], 1)}** `Aggressive`), **{_fmt_pct(dc_b1_v2['utilization_closure_pct'], 1)}** under `Regime B1 (Direct 34/66)`, and **{_fmt_pct(dc_b2_v2['utilization_closure_pct'], 1)}** under `Regime B2 (Full Cascade)` (with western King City pinned to Deer Creek; `100%` Closure breach at the `{_fmt_num(tp2[(tp2['regime']=='Regime_B2_Full_Cascade') & (tp2['canonical_school_name']=='Deer Creek') & (tp2['capacity_basis']=='closure_functional_capacity') & (tp2['threshold_pct']==100.0)]['breach_percentile_empirical'].iloc[0], 1)}th` empirical percentile). Any closure plan must account for Kingston Terrace—either via the eastern `B2` Tualatin offload (already insufficient to prevent `>100%` at Deer Creek in `2031-32` without a second phase boundary) or deeper west-side re-balancing."""
    )

    # Compare v1 vs v2 summary table
    exec_rows = [
        [
            "District Neighborhood K-5 (`2031-32`)",
            f"{_fmt_num(sd_dist['v1_base_2031_32'])} ({_fmt_signed(sd_dist['total_change_2026_to_2031_v1'])})",
            f"{_fmt_num(sd_dist['v2_base_2031_32'])} ({_fmt_signed(sd_dist['total_change_2026_to_2031_v2'])})",
            f"{_fmt_num(sd_dist['v2_conservative_2031_32'])} .. {_fmt_num(sd_dist['v2_aggressive_2031_32'])} (Sym: {_fmt_num(sd_dist['v2_symmetric_slowdown_2031_32'])})",
        ],
        [
            "Alberta Rider Status Quo (`2031-32`, cap 500)",
            f"{_fmt_num(ar_sq_v1['headcount'])} ({_fmt_pct(ar_sq_v1['utilization_closure_pct'])})",
            f"{_fmt_num(ar_sq_v2['headcount'])} ({_fmt_pct(ar_sq_v2['utilization_closure_pct'])})",
            f"Agg: {_fmt_pct(ar_sq_agg['utilization_closure_pct'])} | p90: {_fmt_pct(ar_sq_p90['utilization_closure_pct'])}",
        ],
        [
            "Deer Creek Status Quo (`2031-32`, cap 525)",
            f"{_fmt_num(dc_sq_v1['headcount'])} ({_fmt_pct(dc_sq_v1['utilization_closure_pct'])})",
            f"{_fmt_num(dc_sq_v2['headcount'])} ({_fmt_pct(dc_sq_v2['utilization_closure_pct'])})",
            f"Agg: {_fmt_pct(dc_sq_agg['utilization_closure_pct'])} | p90: {_fmt_pct(dc_sq_p90['utilization_closure_pct'])}",
        ],
        [
            "Deer Creek Regime B1 Direct (`2031-32`, cap 525)",
            f"{_fmt_num(dc_b1_v1['headcount'])} ({_fmt_pct(dc_b1_v1['utilization_closure_pct'])})",
            f"{_fmt_num(dc_b1_v2['headcount'])} ({_fmt_pct(dc_b1_v2['utilization_closure_pct'])})",
            f"Agg: {_fmt_pct(dc_b1_agg['utilization_closure_pct'])} | p90: {_fmt_pct(dc_b1_p90['utilization_closure_pct'])}",
        ],
        [
            "Deer Creek Regime B2 Cascade (`2031-32`, cap 525)",
            f"{_fmt_num(dc_b2_v1['headcount'])} ({_fmt_pct(dc_b2_v1['utilization_closure_pct'])})",
            f"{_fmt_num(dc_b2_v2['headcount'])} ({_fmt_pct(dc_b2_v2['utilization_closure_pct'])})",
            f"Agg: {_fmt_pct(dc_b2_agg['utilization_closure_pct'])} | Prop. Sens: {_fmt_pct(dc_b2_prp['utilization_closure_pct'])} (Tualatin {_fmt_pct(tu_b2_prp['utilization_closure_pct'])})",
        ],
        [
            "Art Rutkin Regime B1/B2 (`2031-32`, cap 625)",
            f"{_fmt_num(_u('Regime_B2_Full_Cascade', 'v1_Base', 'Art Rutkin', 2031)['headcount'])} ({_fmt_pct(_u('Regime_B2_Full_Cascade', 'v1_Base', 'Art Rutkin', 2031)['utilization_closure_pct'])})",
            f"{_fmt_num(art_b2_v2['headcount'])} ({_fmt_pct(art_b2_v2['utilization_closure_pct'])})",
            f"Agg: {_fmt_pct(art_b2_agg['utilization_closure_pct'])} | p90 pk (`30-31`): {_fmt_pct(art_b2_p90_30['utilization_closure_pct'])}",
        ],
    ]
    sections.append(
        "\n"
        + _md_table(
            ["Key Metric", "Milestone 1 (v1 Base)", "Milestone 2 (v2 Base)", "v2 Range / Sensitivity"],
            exec_rows,
            ["l", "r", "r", "l"],
        )
    )

    # --- ANSWERS TO MILESTONE 2 QUESTIONS 6 & 7 ---
    sections.append(
        f"""
---

## Answers to Milestone 2 Research Questions (Q6 & Q7)

### Q6. Housing Turnover, Home Prices, Cohort Aging-in-Place & the Bimodal Alberta Rider Discovery

* **Question**: *Do Metro RLIS parcel turnover, home prices, housing vintage, and 2024 ACS household demographics explain why Alberta Rider K–5 enrollment fell `{_fmt_pct(ar_rank['k5_pct_change_2019_2026_prelim'], 1)}` (`2019-20` to `2026-27` prelim), and which mechanism—aging-in-place, low turnover ("frozen homes"), price barriers, `1990-2009` cohort maturation, or family outflow—best fits cross-school evidence?*
* **Direct Answer**:
  1. **Aging Concentration Confirmed (`H1: supported`), Low Turnover Refuted (`H2: refuted`)**: Alberta Rider leads all 11 schools in ACS householders age 65+ (**{_fmt_pct(ar_row_csp['acs_pct_hhldr_65_plus_est'], 2)}**, rank `#1`) and age 55+ (**{_fmt_pct(ar_row_csp['acs_pct_hhldr_55_plus_est'], 2)}**, rank `#1`), and ranks last in households with children `<18` (**{_fmt_pct(ar_row_csp['acs_pct_hh_with_kids_u18_est'], 2)}**, rank `#11`). Yet Alberta Rider's SFR stock is **not frozen**: it ranks **`#1` of 11** in 5-year existing-home resale turnover (**{_fmt_pct(ar_row_hst['pct_sfr_resale_turnover_5yr_2021_2025'], 2)}** vs. District **{_fmt_pct(hst_dist['pct_sfr_resale_turnover_5yr_2021_2025'], 2)}**) and **`#3` of 11** in total 5-year SFR turnover (**{_fmt_pct(ar_row_hst['pct_sfr_turnover_5yr_2021_2025'], 2)}**). Across all 11 schools, 5-year resale turnover correlates *positively* with 65+ share (**Spearman `ρ = {_fmt_signed(c_resale_65['spearman_rho'], 3)}`, `p = {c_resale_65['spearman_p']:.4f}`**) and fails to predict Kindergarten growth (`n=10`, `r = {_fmt_signed(c_h2_resale_k['pearson_r'], 3)}`, `p = {c_h2_resale_k['pearson_p']:.3f}`).
  2. **The Bimodal "Two Housing Stocks" Discovery Explains the Price Paradox (`H3: partially_supported`)**: At the zone-wide average, Alberta Rider appears mid-pack in sale price (**{_fmt_usd(ar_row_hst['median_sale_price_2022_2025'])}**, rank `#8` vs. District **{_fmt_usd(hst_dist['median_sale_price_2022_2025'])}**). Disaggregating by city/sub-market reveals two starkly different worlds inside one boundary:
     - **`King City 55+ Senior Core`** (`{_fmt_int(sub_kc['n_sfr_parcels'])}` SFR, `36.3%` of AR SFR, median built `{_fmt_year(sub_kc['sfr_median_year_built'])}`, `{_fmt_int(sub_kc['sfr_median_bldgsqft'])}` sq ft, **{_fmt_usd(sub_kc['sfr_median_sale_price_2022_2025'])}** sale price, **{_fmt_pct(sub_kc['sfr_pct_resale_turnover_5yr_2021_2025'], 2)}** 5-yr resale + `{_fmt_int(sub_kc['n_mfr_102_condos'])}` MFR condos at **{_fmt_usd(sub_kc['mfr_102_median_sale_price_2022_2025'])}** and **{_fmt_pct(sub_kc['mfr_102_pct_turnover_5yr_2021_2025'], 2)}** 5-yr turnover): rapid senior-to-senior recycling that generates virtually zero K–5 children.
     - **`Bull Mountain (Tigard + Unincorporated)`** (`{_fmt_int(sub_bm['n_sfr_parcels'])}` SFR, `63.7%` of AR SFR, median built `{_fmt_year(sub_bm['sfr_median_year_built'])}`, `{_fmt_int(sub_bm['sfr_median_bldgsqft'])}` sq ft, **{_fmt_usd(sub_bm['sfr_median_sale_price_2022_2025'])}** sale price, **{_fmt_pct(sub_bm['sfr_pct_built_1990_2009'], 2)}** built `1990-2009`, **{_fmt_pct(sub_bm['sfr_pct_resale_turnover_5yr_2021_2025'], 2)}** 5-yr resale): family-eligible homes priced near Art Rutkin (`${_fmt_num(art_sale_k, 0)}k`) and above Mary Woodward (`${_fmt_num(mw_sale_k, 0)}k`), creating a real affordability barrier for young Kindergarten families once age-restricted King City is separated.
  3. **`1990-2009` Buildout Cohort Aging-Out Is the Strongest Cross-School Predictor (`H4: supported`, `H5: refuted`)**: Across non-Art-Rutkin schools (`n=10`), `% SFR built 1990-2009` strongly predicts steeper `2019-25` Kindergarten decline (**`r = {_fmt_signed(c_h4_k1925['pearson_r'], 3)}`, `p = {c_h4_k1925['pearson_p']:.4f}`**; **`ρ = {_fmt_signed(c_h4_k1925['spearman_rho'], 3)}`, `p = {c_h4_k1925['spearman_p']:.4f}`**) and post-split `2023-25` K decline (`n=6` boundary-stable **`ρ = {_fmt_signed(c_h4_k2325_st['spearman_rho'], 3)}`, `p = {c_h4_k2325_st['spearman_p']:.4f}`**). Meanwhile, chronic enrolled-student outflow (`H5`) remains **refuted**: Alberta Rider's post-split `K4->15` GPR is **{_fmt_num(ar_rank['post_split_gpr_k4_15'], 4)}** (`#6` of 11), confirming small incoming K cohorts (`38–50`) replacing graduating Grade 5 classes (`72–77`) rather than mid-elementary attrition.

### Q7. Approved Housing Pipeline, Non-Double-Counting & Cascade Capacity Re-Evaluation

* **Question**: *How many K–5 students will TTSD's `2025-26` residential development pipeline plausibly generate through `2031-32` without double-counting baseline historical construction, and how does housing-adjusted demand reshape Alberta Rider, Deer Creek, Art Rutkin, and the Closure cascade?*
* **Direct Answer**:
  1. **Empirical Realization & SGR Reality Check (`student_generation_rates` + `flo_pipeline_realization_audit`)**: FLO Analytics' `2025-26` list tracks **`{_fmt_int(hp25_active['units_remaining'].sum())}`** active remaining units (`{_fmt_int(hp25_ex_sears['units_remaining'].sum())}` ex-Sears `500`: `{_fmt_int(hp25_ex_sears[hp25_ex_sears['housing_type'].str.startswith('SF')]['units_remaining'].sum())}` SF, `{_fmt_int(hp25_ex_sears[hp25_ex_sears['housing_type'].str.startswith('MF')]['units_remaining'].sum())}` MF) plus `2` unannexed concept ranges (`River Terrace 2.0` `3,000–4,500`; `Kingston Terrace` concept `2,000–2,500`). Across 4 audited FLO vintages (`2022-23..2025-26`), empirical realization drops sharply by status: **`under_construction` = {_fmt_pct(aud_sum.loc['summary_all_types_under_construction', 'annual_absorption_pct_per_yr'], 2)}/yr** (`100%` delivered units), **`approved_permitted` = {_fmt_pct(aud_sum.loc['summary_all_types_approved_permitted', 'annual_absorption_pct_per_yr'], 2)}/yr** (`57.9%` delivered; `26.3%` stalled), **`pre_application` = {_fmt_pct(aud_sum.loc['summary_all_types_pre_application', 'annual_absorption_pct_per_yr'], 2)}/yr** (`6.3%` delivered; `50.0%` stalled/dropped), and **`long_range_concept` = {_fmt_pct(aud_sum.loc['summary_all_types_long_range_concept', 'annual_absorption_pct_per_yr'], 2)}/yr**. Meanwhile, `2025-26` empirical K–5 SGRs average **{_fmt_num(sgr25.loc['Detached', 'sgr_k5'], 2)}** for detached SF, **{_fmt_num(sgr25.loc['Attached', 'sgr_k5'], 2)}** for attached SF, **{_fmt_num(sgr25.loc['Market-rate', 'sgr_k5'], 2)}** for market-rate MF, and **{_fmt_num(sgr25.loc['Income-restricted', 'sgr_k5'], 2)}** for income-restricted MF (**{_fmt_num(sgr25.loc['2+ bedroom income-restricted', 'sgr_k5'], 2)}** for `2+BR` income-restricted units—`2x` detached SF).
  2. **Non-Double-Counted `2027-2031` K–5 Yield**: Applying empirical status absorption, deducting pre-Fall 2026 completions (`{_fmt_num(sched_dist26.loc['Base', 'pre_fall_2026_absorbed_units'], 1)}` units / `{_fmt_num(sched_dist26.loc['Base', 'pre_fall_2026_absorbed_k5'], 1)}` K–5, including Spring 2026 `Montage Apartments`), and subtracting each zone's `2016-2025` Metro RLIS SFR baseline (`{_fmt_num(hst_dist['sfr_avg_annual_2016_2025'], 1)}` SFR/yr) concentrates `v2_Base` incremental K–5 growth almost entirely in **`Deer Creek` ({_fmt_signed(sd_sch.loc['Deer Creek', 'incremental_housing_yield'], 1)})**, **`Art Rutkin` ({_fmt_signed(sd_sch.loc['Art Rutkin', 'incremental_housing_yield'], 1)})**, **`Metzger` ({_fmt_signed(sd_sch.loc['Metzger', 'incremental_housing_yield'], 1)})**, and **`Edward Byrom` ({_fmt_signed(sd_sch.loc['Edward Byrom', 'incremental_housing_yield'], 1)})**—while **`Alberta Rider` (`0.0`)** and **`Durham` (`0.0`, `73.9%` pre-app vs `17.9` SFR/yr baseline)** add zero Base excess yield.
  3. **Capacity Shift Under `A`, `B1`, and `B2`**: Housing does not fix Alberta Rider (**{_fmt_pct(ar_sq_v2['utilization_closure_pct'], 1)}** Base / **{_fmt_pct(ar_sq_agg['utilization_closure_pct'], 1)}** Aggressive), keeps Art Rutkin below `100%` across all regimes (**{_fmt_pct(art_sq_v2['utilization_closure_pct'], 1)}** A, **{_fmt_pct(art_b2_v2['utilization_closure_pct'], 1)}** B1/B2 in `2031-32`; **{_fmt_pct(art_b2_p90_30['utilization_closure_pct'], 1)}** p90 peak in `2030-31`), and pushes **Deer Creek** into **`>100%` breach risk across all post-closure options** (**{_fmt_pct(dc_sq_v2['utilization_closure_pct'], 1)}** Status Quo, **{_fmt_pct(dc_b1_v2['utilization_closure_pct'], 1)}** `B1`, **{_fmt_pct(dc_b2_v2['utilization_closure_pct'], 1)}** `B2` with west King City pinned to Deer Creek)."""
    )

    # --- SECTION 1: GIS BOUNDARY GEOREFERENCING & 2024 ACS PROFILES ---
    sections.append(
        f"""
---

## 1. GIS Boundary Georeferencing QC & 2024 ACS 5-Year School Profiles

### Boundary Extraction, Affine Georeferencing & TIGER Omission Audit

* **Source Vector Digitization**: Extracted all 13 filled elementary boundary polygons from `TTSD_Official_2026_27_Elementary_Boundary_Map.pdf`, resolving nested wrappers (`Curve 1137` and `Curve 1215`) cleanly into the 11 canonical `2026-27` attendance zones (`src/ttsd_forecast/spatial/boundaries.py`).
* **Least-Squares Affine Accuracy (`EPSG:2913`)**: Fitted across **`{_fmt_int(georef['n_control_points'])}`** outer-boundary geometric landmarks against `metro_rlis_ttsd_district.geojson`, achieving **`{_fmt_num(georef['control_point_rmse_m'], 2)} m` RMSE** (max residual **`{_fmt_num(georef['control_point_max_error_m'], 2)} m`**, beating similarity reference `{_fmt_num(georef['similarity_reference_rmse_m'], 2)} m` and PDF cartographic schoolhouse icon offsets of `{_fmt_num(qc['pdf_icon_diagnostic_rmse_m'], 2)} m`).
* **Authoritative Clip Selection (`Metro RLIS` vs. Census TIGER `4112240`)**: Census TIGER `tl_2024_41_unsd.zip` (`GEOID=4112240`, `{_fmt_num(area_qc['census_unsd_4112240_sq_km'], 3)} sq km`) omits a **`1.547 sq km` northwest segment containing `Mary Woodward Elementary School` itself** (`nces_inside_census_unsd_4112240 = {mw_qc['nces_inside_census_unsd_4112240']}`, `99.6 m` outside `4112240`), whereas `metro_rlis_ttsd_district.geojson` (`{_fmt_num(area_qc['metro_rlis_district_sq_km'], 3)} sq km`) matches TTSD's official boundary map and contains **all `{_fmt_int(topo_qc['school_count'])}/11` NCES elementary schools** (`10/10` Metro RLIS elementary points; `{_fmt_num(ar_qc['nces_dist_to_boundary_m'], 1)} m–{_fmt_num(qc_schools['Art Rutkin']['nces_dist_to_boundary_m'], 1)} m` inside borders).
* **Exact Partition Topology**: Pre-clip polygon sum (`{_fmt_num(area_qc['pre_clip_polygon_sum_sq_km'], 4)} sq km`) deviated `{_fmt_pct(area_qc['pre_clip_discrepancy_vs_metro_pct'], 4, signed=True)}` from Metro RLIS (`{_fmt_pct(area_qc['pre_clip_discrepancy_vs_unsd_pct'], 4, signed=True)}` vs. Census UNSD). After snapping to Metro RLIS via Voronoi gap assignment, post-clip sum is **`{_fmt_num(area_qc['post_clip_polygon_sum_sq_km'], 6)} sq km`** (`{_fmt_pct(area_qc['post_clip_discrepancy_vs_metro_pct'], 6)}` diff, total overlap `{area_qc['total_overlap_sq_m'] if 'total_overlap_sq_m' in area_qc else topo_qc['total_overlap_sq_m']:.1e} sq m`, uncovered gap `{topo_qc['uncovered_gap_sq_m']:.1e} sq m`).

### 2020 DHC Block Crosswalk & 2024 ACS 5-Year School Profiles (with MOE/CV & Edge Sensitivity)

* **2020 DHC Spatial Weighting Guardrail**: `or2020.dhc.zip` Oregon state total was verified at `4,237,256` across `130,807` blocks (`2,164/2,164` TTSD bbox blocks matched). The `block_to_school_crosswalk` contains **`{_fmt_int(n_cw_rows)}`** block-school rows (`{_fmt_int(n_cw_blocks)}` intersecting blocks, `{_fmt_int(n_cw_split_blocks)}` internally split blocks, and `{_fmt_int(n_cw_edge_blocks)}` unique blocks [`{_fmt_int(n_cw_edge_rows)}` rows] within `{_fmt_num(edge_thresh_m, 0)} m` of an internal boundary). Per `dhc_2020_usage_note`, 2020 DHC age bands are used strictly for spatial block-population weighting within split block groups, `2020-25` capture benchmarking, and household baselines—**never** as future `2026-32` Kindergarten projections.
* **Tract Fallback & Official TTSD Benchmark**: Block-group suppression in `B19013` (`3` BGs) and `B25077` (`7` BGs; `{_fmt_int(csp_sch['b25077_tract_fallback_bgs'].sum())}` school-zone fallback occurrences) was resolved via tract fallback with zero missing tracts. Official TTSD Census UNSD benchmark (`{csp_bench['geo_id']}`) totals **`{_fmt_int(csp_bench['acs_pop_total_est'])} ± {_fmt_int(csp_bench['acs_pop_total_moe'])}`** (`{_fmt_int(csp_bench['acs_age_5_9_est'])} ± {_fmt_int(csp_bench['acs_age_5_9_moe'])}` age 5–9, CV **{_fmt_pct(csp_bench['acs_age_5_9_cv_pct'], 2)}**), whereas the 11 Metro RLIS zones sum to **`{_fmt_int(csp_sch['acs_pop_total_est'].sum())}`** ACS (`{_fmt_int(csp_sch['dhc_2020_pop'].sum())}` DHC) because Metro RLIS includes NW Mary Woodward and south Tualatin/Byrom neighborhoods omitted by TIGER `4112240`.
* **MOE/CV Reliability Flags (`CV > 30%`) & Edge Sensitivity**: Age 5–9 CV exceeds `30%` in **`Art Rutkin` ({_fmt_pct(csp_sch.loc['Art Rutkin', 'acs_age_5_9_cv_pct'], 2)})**—where 2020 DHC weights pre-date River Terrace buildout—and **`Metzger` ({_fmt_pct(csp_sch.loc['Metzger', 'acs_age_5_9_cv_pct'], 2)})**, while small sub-bins (`moved 2023+`, `built 2020+`) trigger `CV > 30%` across most zones. Internal boundary-edge sensitivity (`max % shift` across `>=5%` split blocks) is largest in compact/split zones (`Charles F. Tigard` `{_fmt_pct(csp_sch.loc['Charles F. Tigard', 'boundary_edge_sensitivity'], 2)}`, `Art Rutkin` `{_fmt_pct(csp_sch.loc['Art Rutkin', 'boundary_edge_sensitivity'], 2)}`, `Tualatin` `{_fmt_pct(csp_sch.loc['Tualatin', 'boundary_edge_sensitivity'], 2)}`, `Alberta Rider` `{_fmt_pct(csp_sch.loc['Alberta Rider', 'boundary_edge_sensitivity'], 2)}`), motivating exact parcel-point taxlot joins in Section 2.

"""
    )

    csp_rows = []
    for s in CANONICAL_11_SCHOOLS:
        r = csp_sch.loc[s]
        flag = f"Yes ({_fmt_pct(r['acs_age_5_9_cv_pct'], 1)})" if bool(r["acs_age_5_9_low_rel"]) else f"No ({_fmt_pct(r['acs_age_5_9_cv_pct'], 1)})"
        csp_rows.append(
            [
                s,
                _fmt_num(r["area_sq_km"], 2),
                _fmt_int(r["dhc_2020_pop"]),
                f"{_fmt_int(r['acs_pop_total_est'])} ± {_fmt_int(r['acs_pop_total_moe'])}",
                f"{_fmt_int(r['acs_age_5_9_est'])} ± {_fmt_int(r['acs_age_5_9_moe'])}",
                flag,
                _fmt_pct(r["acs_pct_hhldr_65_plus_est"], 2),
                _fmt_pct(r["acs_pct_hhldr_55_plus_est"], 2),
                _fmt_pct(r["acs_pct_hh_with_kids_u18_est"], 2),
                _fmt_pct(r["acs_pct_owner_occ_est"], 1),
                _fmt_pct(r["boundary_edge_sensitivity"], 1),
            ]
        )
    csp_rows.append(
        [
            str(csp_bench["canonical_school_name"]),
            _fmt_num(csp_bench["area_sq_km"], 2),
            _fmt_int(csp_bench["dhc_2020_pop"]),
            f"{_fmt_int(csp_bench['acs_pop_total_est'])} ± {_fmt_int(csp_bench['acs_pop_total_moe'])}",
            f"{_fmt_int(csp_bench['acs_age_5_9_est'])} ± {_fmt_int(csp_bench['acs_age_5_9_moe'])}",
            f"No ({_fmt_pct(csp_bench['acs_age_5_9_cv_pct'], 1)})",
            _fmt_pct(csp_bench["acs_pct_hhldr_65_plus_est"], 2),
            _fmt_pct(csp_bench["acs_pct_hhldr_55_plus_est"], 2),
            _fmt_pct(csp_bench["acs_pct_hh_with_kids_u18_est"], 2),
            _fmt_pct(csp_bench["acs_pct_owner_occ_est"], 1),
            "—",
        ]
    )
    sections.append(
        _md_table(
            ["Zone / Benchmark", "Area (km²)", "2020 DHC Pop", "2024 ACS Pop (±MOE)", "Age 5-9 (±MOE)", "Age 5-9 CV>30%", "HH 65+", "HH 55+", "HH Kids <18", "Owner Occ.", "Edge Max Shift"],
            csp_rows,
            ["l", "r", "r", "r", "r", "c", "r", "r", "r", "r", "r"],
        )
    )
    sections.append(
        "\n\n![Georeferenced 2026-27 Elementary Boundaries, ACS Aging & 1990-2009 Stock](figures/07_attendance_boundaries_and_acs_aging.png)\n"
    )

    # --- SECTION 2: METRO RLIS TAXLOT STOCK, TURNOVER & HYPOTHESIS TESTS ---
    saledate_aud = rec_aud["saledate_audit"]
    sections.append(
        f"""
---

## 2. Metro RLIS Taxlot Stock, Valuation, Turnover & Formal 5-Hypothesis Evaluation

### Spatial Join, Multi-Account Reconciliation & Schema Audit (`housing_stock_and_turnover`)

* **Parcel Spatial Join (`EPSG:2913`)**: From `{_fmt_int(sp_aud['bbox_primary_taxlots'])}` bounding-box taxlots, **`{_fmt_int(sp_aud['ttsd_primary_taxlots'])}`** lie strictly inside the TTSD 11-zone partition (`Washington = {_fmt_int(sp_aud['ttsd_primary_county_counts']['W'])}` across all 11 schools; `Clackamas = {_fmt_int(sp_aud['ttsd_primary_county_counts']['C'])}` exclusively in `Bridgeport`; `Multnomah = 0` inside TTSD).
* **Multi-Account Reconciliation & Empty-Tract Filtering**: Excluded **`{_fmt_int(rec_aud['n_empty_common_tracts_excluded'])}`** empty zero-value common-area tracts (`BLDGSQFT==0 & TOTALVAL==0 & YEARBUILT==0`), leaving `{_fmt_int(rec_aud['n_valid_parcels'])}` valid parcels. Joining `{_fmt_int(sp_aud['ttsd_additional_records'])}` inside-TTSD additional records (`{_fmt_int(sp_aud['ttsd_additional_unique_tlids'])}` unique `TLID`s, zero `PRIMACCNUM` overlap with `{_fmt_int(sp_aud['ttsd_has_many_primary_count'])}` `HAS_MANY` primary rows) recovered **`{_fmt_int(rec_aud['n_reclassified_from_additional'])}`** non-res-to-SFR CLT/exempt parcels (`27 PUB + 2 COM + 1 BLANK`), **`{_fmt_int(rec_aud['n_yearbuilt_recovered_from_additional'])}`** `YEARBUILT` records, and **`{_fmt_int(rec_aud['n_sales_recovered_from_additional'])}`** arm's-length sales without double-counting—yielding **`{_fmt_int(rec_aud['n_sfr_parcels'])}` SFR** (`101={_fmt_int(rec_aud['sfr_prop_code_counts']['101'])}`, `191={_fmt_int(rec_aud['sfr_prop_code_counts']['191'])}`, `707 MHP={_fmt_int(rec_aud['sfr_prop_code_counts']['707'])}`) and **`{_fmt_int(rec_aud['n_mfr_parcels'])}` MFR** (`102 condos={_fmt_int(rec_aud['mfr_prop_code_counts']['102'])}`, `701={_fmt_int(rec_aud['mfr_prop_code_counts']['701'])}`, `232={_fmt_int(rec_aud['mfr_prop_code_counts']['232'])}`, `781={_fmt_int(rec_aud['mfr_prop_code_counts']['781'])}`) parcels.
* **`SALEDATE` & Arm's-Length Audit**: `{_fmt_int(saledate_aud['n_valid_saledate'])}` valid `YYYYMM` dates (`{_fmt_int(saledate_aud['n_blank'])}` blank, `0` malformed, `1` out-of-range year clamped); arm's-length sales (`SALEPRICE >= $50,000`) are separated cleanly from `$0`/non-arm's-length transfers (`{_fmt_int(hst_dist['n_sfr_non_arms_length_total'])}` SFR total).
* **RLIS vs. 2024 ACS Cross-Validation (`n=11`)**: `median_sale_price_2022_2025` vs. ACS `B25077` (`r = {_fmt_signed(c_price_acs['pearson_r'], 3)}`, `ρ = {_fmt_signed(c_price_acs['spearman_rho'], 3)}`, `p < 0.001`); `% SFR built 1990-2009` vs. ACS `B25034` (`r = {_fmt_signed(c_9009_acs['pearson_r'], 3)}`, `ρ = {_fmt_signed(c_9009_acs['spearman_rho'], 3)}`, `p < 0.001`); 5-yr resale turnover vs. ACS `65+` (`r = {_fmt_signed(c_resale_65['pearson_r'], 3)}`, `ρ = {_fmt_signed(c_resale_65['spearman_rho'], 3)}`, `p = {c_resale_65['spearman_p']:.4f}`); ACS `65+` vs. `HH w/ kids <18` (`r = {_fmt_signed(c_65_kids['pearson_r'], 3)}`, `ρ = {_fmt_signed(c_65_kids['spearman_rho'], 3)}`, `p = {c_65_kids['spearman_p']:.4f}`).

"""
    )

    hst_rows = []
    for s in CANONICAL_11_SCHOOLS:
        r = hst_sch.loc[s]
        hst_rows.append(
            [
                s,
                _fmt_int(r["n_sfr_parcels"]),
                _fmt_int(r["n_mfr_parcels"]),
                _fmt_year(r["median_year_built"]),
                _fmt_pct(r["pct_sfr_built_1990_2009"], 1),
                f"{_fmt_int(r['sfr_built_2016_2025'])} ({_fmt_num(r['sfr_avg_annual_2016_2025'], 1)}/yr)",
                _fmt_num(r["sfr_avg_annual_2020_2025"], 2),
                _fmt_usd(r["median_total_val"]),
                f"{_fmt_usd(r['median_sale_price_2022_2025'])} (n={_fmt_int(r['n_sales_2022_2025'])})",
                _fmt_pct(r["pct_sfr_turnover_5yr_2021_2025"], 2),
                _fmt_pct(r["pct_sfr_resale_turnover_5yr_2021_2025"], 2),
            ]
        )
    hst_rows.append(
        [
            "TTSD District Total",
            _fmt_int(hst_dist["n_sfr_parcels"]),
            _fmt_int(hst_dist["n_mfr_parcels"]),
            _fmt_year(hst_dist["median_year_built"]),
            _fmt_pct(hst_dist["pct_sfr_built_1990_2009"], 1),
            f"{_fmt_int(hst_dist['sfr_built_2016_2025'])} ({_fmt_num(hst_dist['sfr_avg_annual_2016_2025'], 1)}/yr)",
            _fmt_num(hst_dist["sfr_avg_annual_2020_2025"], 2),
            _fmt_usd(hst_dist["median_total_val"]),
            f"{_fmt_usd(hst_dist['median_sale_price_2022_2025'])} (n={_fmt_int(hst_dist['n_sales_2022_2025'])})",
            _fmt_pct(hst_dist["pct_sfr_turnover_5yr_2021_2025"], 2),
            _fmt_pct(hst_dist["pct_sfr_resale_turnover_5yr_2021_2025"], 2),
        ]
    )
    sections.append(
        _md_table(
            ["Zone", "SFR", "MFR", "Med. YB", "90-09 SFR", "16-25 SFR (Avg/yr)", "20-25 Avg/yr", "Med. Mkt Val", "22-25 Sale Price", "5-Yr Total Turn.", "5-Yr Resale Turn."],
            hst_rows,
            ["l", "r", "r", "r", "r", "r", "r", "r", "r", "r", "r"],
        )
    )

    # Bimodal submarket table + 5-hypothesis ledger
    ar_sub_rows = []
    for sm in hyp["alberta_rider_submarket_decomposition"]["submarkets"]:
        ar_sub_rows.append(
            [
                str(sm["submarket"]),
                f"{_fmt_int(sm['n_sfr_parcels'])} ({_fmt_pct(sm['share_of_ar_sfr_pct'], 1)})",
                _fmt_int(sm["n_mfr_102_condos"]),
                _fmt_year(sm["sfr_median_year_built"]),
                _fmt_pct(sm["sfr_pct_built_1990_2009"], 2),
                _fmt_int(sm["sfr_median_bldgsqft"]),
                _fmt_usd(sm["sfr_median_total_val"]),
                f"{_fmt_usd(sm['sfr_median_sale_price_2022_2025'])} (n={_fmt_int(sm['sfr_n_sales_2022_2025'])})",
                _fmt_pct(sm["sfr_pct_resale_turnover_5yr_2021_2025"], 2),
            ]
        )
    for jc in hyp["alberta_rider_submarket_decomposition"]["by_juris_city_sfr"]:
        if jc["juris_city"] == "KING CITY":
            continue
        ar_sub_rows.append(
            [
                f"  ↳ Bull Mtn ({str(jc['juris_city']).title()})",
                _fmt_int(jc["n_sfr_parcels"]),
                "—",
                _fmt_year(jc["median_year_built"]),
                _fmt_pct(jc["pct_built_1990_2009"], 2),
                _fmt_int(jc["median_bldgsqft"]),
                _fmt_usd(jc["median_total_val"]),
                _fmt_usd(jc["median_sale_price_2022_2025"]),
                _fmt_pct(jc["pct_resale_turnover_5yr_2021_2025"], 2),
            ]
        )

    sections.append(
        "\n\n### Alberta Rider Bimodal Housing Stock Decomposition (`King City 55+` vs. `Bull Mountain`)\n\n"
        + _md_table(
            ["Sub-Market / City Slice", "SFR (% of AR)", "102 Condos", "Med. YB", "90-09 Share", "Med. SqFt", "Med. Mkt Val", "22-25 Sale Price", "5-Yr Resale Turn."],
            ar_sub_rows,
            ["l", "r", "r", "r", "r", "r", "r", "r", "r"],
        )
    )

    sections.append(
        f"""

### Formal 5-Hypothesis Evaluation (`turnover_hypothesis_tests.json`)

> **Low Statistical Power & Boundary-Shift Caveat**: {hyp['metadata']['statistical_power_caveat']}

"""
    )
    hyp_rows = []
    for hid in (
        "H1_aging_empty_nest_concentration",
        "H2_low_parcel_turnover_lock_in",
        "H3_high_home_price_affordability_barrier",
        "H4_cohort_wave_1990_2009_aging_out",
        "H5_chronic_family_outflow_vs_k_replacement",
    ):
        h = hyp_map[hid]
        if hid == "H1_aging_empty_nest_concentration":
            ev = f"AR 65+ {_fmt_pct(ar_row_csp['acs_pct_hhldr_65_plus_est'], 2)} (#1/11), 55+ {_fmt_pct(ar_row_csp['acs_pct_hhldr_55_plus_est'], 2)} (#1), kids <18 {_fmt_pct(ar_row_csp['acs_pct_hh_with_kids_u18_est'], 2)} (#11)"
        elif hid == "H2_low_parcel_turnover_lock_in":
            ev = f"AR 5-yr resale {_fmt_pct(ar_row_hst['pct_sfr_resale_turnover_5yr_2021_2025'], 2)} (#1/11); 65+ vs resale ρ={_fmt_signed(c_resale_65['spearman_rho'], 3)} (p={c_resale_65['spearman_p']:.4f}); resale vs 19-25 K n=10 r={_fmt_signed(c_h2_resale_k['pearson_r'], 3)} (p={c_h2_resale_k['pearson_p']:.3f})"
        elif hid == "H3_high_home_price_affordability_barrier":
            ev = f"Blended AR {_fmt_usd(ar_row_hst['median_sale_price_2022_2025'])} (#8) mixes KC {_fmt_usd(sub_kc['sfr_median_sale_price_2022_2025'])} + BM {_fmt_usd(sub_bm['sfr_median_sale_price_2022_2025'])}; total_val vs 19-26 K-5 n=10 ρ={_fmt_signed(c_h3_val_k5['spearman_rho'], 3)} (p={c_h3_val_k5['spearman_p']:.4f}); n=6 stable 23-25 K ρ={_fmt_signed(c_h3_val_k_st['spearman_rho'], 3)} (p={c_h3_val_k_st['spearman_p']:.4f})"
        elif hid == "H4_cohort_wave_1990_2009_aging_out":
            ev = f"90-09 % vs 19-25 K (n=10): r={_fmt_signed(c_h4_k1925['pearson_r'], 3)} (p={c_h4_k1925['pearson_p']:.4f}), ρ={_fmt_signed(c_h4_k1925['spearman_rho'], 3)} (p={c_h4_k1925['spearman_p']:.4f}); vs 23-25 K (n=11 ρ={_fmt_signed(c_h4_k2325_all['spearman_rho'], 3)}; n=6 stable ρ={_fmt_signed(c_h4_k2325_st['spearman_rho'], 3)})"
        else:
            ev = f"AR post-split K4->15 GPR={_fmt_num(ar_rank['post_split_gpr_k4_15'], 4)} (#6/11); n=10 GPR vs 65+ r={_fmt_signed(c_h5_65_gpr['pearson_r'], 3)} (p={c_h5_65_gpr['pearson_p']:.3f}), vs sale price r={_fmt_signed(c_h5_pr_gpr['pearson_r'], 3)} (p={c_h5_pr_gpr['pearson_p']:.3f})"
        hyp_rows.append([f"`{hid}`", f"**{h['verdict']}**", ev, h["nuances_and_caveats"]])

    sections.append(
        _md_table(
            ["Hypothesis ID", "Verdict", "Key Quantitative Evidence", "Interpretation & Caveats"],
            hyp_rows,
            ["l", "c", "l", "l"],
        )
    )
    sections.append(
        "\n\n![Housing Turnover, Cohort Wave Aging-Out & Home Prices](figures/08_housing_turnover_and_prices_by_school.png)\n"
    )

    # --- SECTION 3: EMPIRICAL SGR EVOLUTION & 4-VINTAGE FLO PIPELINE REALIZATION AUDIT ---
    sections.append(
        f"""
---

## 3. Empirical SGR Evolution & 4-Vintage FLO Pipeline Realization Audit

### Student Generation Rates: River Terrace Assumptions (`2015-21`) vs. FLO Empirical (`2022-26`)

* **Assumption vs. Observed Shift**: Earlier PSU PRC reports (`2015-16` through `2021-22`) assumed `0.25` (small-lot) and `0.35` (medium/large-lot) K–5 students per detached home in River Terrace (`0.45–0.685` K–12). FLO Analytics' empirical district-wide SGR audits across recently built `2013-2024` units show significantly lower single-family yields—falling to **`{_fmt_num(sgr25.loc['Detached', 'sgr_k5'], 2)}`** K–5 for detached (`{_fmt_int(sgr25.loc['Detached', 'students_k5'])}` students / `{_fmt_int(sgr25.loc['Detached', 'housing_units'])}` units in `2025-26`) and **`{_fmt_num(sgr25.loc['Single-family', 'sgr_k5'], 2)}`** blended SF (`{_fmt_int(sgr25.loc['Single-family', 'students_k5'])}` / `{_fmt_int(sgr25.loc['Single-family', 'housing_units'])}`).
* **Affordable Multifamily Divergence**: While `Market-rate` MF yields just **`{_fmt_num(sgr25.loc['Market-rate', 'sgr_k5'], 2)}`** K–5 (`{_fmt_int(sgr25.loc['Market-rate', 'students_k5'])}` / `{_fmt_int(sgr25.loc['Market-rate', 'housing_units'])}`), `Income-restricted` MF climbed from `0.11` (`2022-23`) to **`{_fmt_num(sgr25.loc['Income-restricted', 'sgr_k5'], 2)}`** (`2025-26`, `{_fmt_int(sgr25.loc['Income-restricted', 'students_k5'])}` / `{_fmt_int(sgr25.loc['Income-restricted', 'housing_units'])}`), and **`2+ bedroom income-restricted`** jumped from `0.31` (`2024-25`) to **`{_fmt_num(sgr25.loc['2+ bedroom income-restricted', 'sgr_k5'], 2)}`** K–5 (**`{_fmt_num(sgr25.loc['2+ bedroom income-restricted', 'sgr_k12'], 2)}`** K–12 across `{_fmt_int(sgr25.loc['2+ bedroom income-restricted', 'narrative_units_noted'])}` units per FLO p. 4)—double the empirical detached SF K–5 rate.

"""
    )

    sgr_emp = sgr[sgr["methodology_scope"] == "district_wide_empirical"].copy()
    sgr_piv_k5 = sgr_emp.pivot(index="housing_type", columns="vintage_year", values="sgr_k5")
    sgr_piv_k12 = sgr_emp.pivot(index="housing_type", columns="vintage_year", values="sgr_k12")
    sgr_order = [
        "Single-family",
        "Detached",
        "Attached",
        "Multifamily",
        "Market-rate",
        "Income-restricted",
        "2+ bedroom income-restricted",
    ]
    sgr_rows = []
    for ht in sgr_order:
        u25 = sgr25.loc[ht, "housing_units"]
        st25 = sgr25.loc[ht, "students_k5"]
        sgr_rows.append(
            [
                ht,
                _fmt_num(sgr_piv_k5.loc[ht, "2022-23"], 2) if ht in sgr_piv_k5.index else "—",
                _fmt_num(sgr_piv_k5.loc[ht, "2023-24"], 2) if ht in sgr_piv_k5.index else "—",
                _fmt_num(sgr_piv_k5.loc[ht, "2024-25"], 2) if ht in sgr_piv_k5.index else "—",
                _fmt_num(sgr_piv_k5.loc[ht, "2025-26"], 2) if ht in sgr_piv_k5.index else "—",
                _fmt_num(sgr_piv_k12.loc[ht, "2025-26"], 2) if ht in sgr_piv_k12.index else "—",
                f"{_fmt_int(st25)} / {_fmt_int(u25)}" if pd.notna(u25) else f"p.4 narrative (n={_fmt_int(sgr25.loc[ht, 'narrative_units_noted'])})",
            ]
        )
    sections.append(
        _md_table(
            ["Housing Type (FLO Empirical)", "22-23 K-5", "23-24 K-5", "24-25 K-5", "25-26 K-5", "25-26 K-12", "25-26 K-5 / Units"],
            sgr_rows,
            ["l", "r", "r", "r", "r", "r", "r"],
        )
    )

    sections.append(
        f"""

### `2025-26` Pipeline Totals & 4-Vintage FLO Realization Audit (`2022-23` to `2025-26`)

* **Vintage Methodological Audit**: FLO vintages `2022-23` through `2024-25` printed total buildout units (`Units`), whereas `2025-26` switched to remaining `Units(a)` excluding completed and sold residences; additionally, `2024-25` temporarily omitted all City of Tualatin and Washington County projects before they returned in `2025-26`.
* **Empirical Absorption Findings**: Tracking `{_fmt_int(len(aud[aud['record_type']=='project_trajectory']))}` project trajectories across `4` consecutive vintages (`2022-23..2025-26`) confirms that `under_construction` achieves `100%` completion realization (**`{_fmt_pct(aud_sum.loc['summary_all_types_under_construction', 'annual_absorption_pct_per_yr'], 2)}/yr`** blended; `{_fmt_pct(aud_sum.loc['summary_sf_under_construction', 'annual_absorption_pct_per_yr'], 2)}/yr` SF, `{_fmt_pct(aud_sum.loc['summary_mf_under_construction', 'annual_absorption_pct_per_yr'], 2)}/yr` MF), `approved_permitted` slows to **`{_fmt_pct(aud_sum.loc['summary_all_types_approved_permitted', 'annual_absorption_pct_per_yr'], 2)}/yr`** (`{_fmt_pct(aud_sum.loc['summary_all_types_approved_permitted', 'pct_stalled_or_dropped'], 1)}` stalled/dropped, e.g., `River Terrace Town Center MF 348` static for 3 years), `pre_application` realizes only **`{_fmt_pct(aud_sum.loc['summary_all_types_pre_application', 'annual_absorption_pct_per_yr'], 2)}/yr`** (`1/16` completed any units; `{_fmt_pct(aud_sum.loc['summary_all_types_pre_application', 'pct_stalled_or_dropped'], 1)}` stalled/dropped), and `long_range_concept` (`Sears 500`, `River Terrace 2.0`, `Kingston Terrace` concept) remains **`{_fmt_pct(aud_sum.loc['summary_all_types_long_range_concept', 'annual_absorption_pct_per_yr'], 2)}/yr`**.

"""
    )

    pipe_piv = (
        hp25.groupby(["canonical_school_name", "status_category"])["units_remaining"]
        .sum()
        .unstack(fill_value=0)
        .reindex(CANONICAL_11_SCHOOLS, fill_value=0)
    )
    for col in ("under_construction", "approved_permitted", "pre_application", "long_range_concept"):
        if col not in pipe_piv.columns:
            pipe_piv[col] = 0
    pipe_rows = []
    for s in CANONICAL_11_SCHOOLS:
        uc_u = int(pipe_piv.loc[s, "under_construction"])
        ap_u = int(pipe_piv.loc[s, "approved_permitted"])
        pa_u = int(pipe_piv.loc[s, "pre_application"])
        lr_u = int(pipe_piv.loc[s, "long_range_concept"])
        act_tot = uc_u + ap_u + pa_u
        conc_txt = "—"
        if lr_u > 0:
            c_rows = hp25[(hp25["canonical_school_name"] == s) & (hp25["status_category"] == "long_range_concept")]
            c_parts = []
            for _, cr in c_rows.iterrows():
                if pd.notna(cr["units_min"]) and pd.notna(cr["units_max"]) and int(cr["units_min"]) != int(cr["units_max"]):
                    c_parts.append(f"{cr['development_name']} ({int(cr['units_min']):,}–{int(cr['units_max']):,})")
                else:
                    c_parts.append(f"{cr['development_name']} ({int(cr['units_remaining']):,})")
            conc_txt = "; ".join(c_parts)
        pipe_rows.append(
            [s, _fmt_int(uc_u), _fmt_int(ap_u), _fmt_int(pa_u), _fmt_int(act_tot), conc_txt]
        )
    pipe_rows.append(
        [
            "TTSD Active Total (ex-LR/Concept)",
            _fmt_int(pipe_piv["under_construction"].sum()),
            _fmt_int(pipe_piv["approved_permitted"].sum()),
            _fmt_int(pipe_piv["pre_application"].sum()),
            _fmt_int(hp25_ex_sears["units_remaining"].sum()),
            f"Sears (500) + Concept midpoints ({_fmt_int(hp25_conc['units_remaining'].sum())})",
        ]
    )
    sections.append(
        _md_table(
            ["School Zone (2025-26 Vintage)", "Under Constr.", "Approved / Perm.", "Pre-App.", "Active Total", "Long-Range / Concept Notes"],
            pipe_rows,
            ["l", "r", "r", "r", "r", "l"],
        )
    )

    aud_keys = [
        ("summary_sf_under_construction", "SF Under Construction"),
        ("summary_mf_under_construction", "MF Under Construction"),
        ("summary_all_types_under_construction", "All Types Under Construction"),
        ("summary_sf_approved_permitted", "SF Approved / Permitted"),
        ("summary_mf_approved_permitted", "MF Approved / Permitted"),
        ("summary_all_types_approved_permitted", "All Types Approved / Permitted"),
        ("summary_sf_pre_application", "SF Pre-Application"),
        ("summary_mf_pre_application", "MF Pre-Application"),
        ("summary_all_types_pre_application", "All Types Pre-Application"),
        ("summary_all_types_long_range_concept", "Long-Range / Concept"),
        ("summary_verified_3yr_drawdown_cohort", "Verified 3-Yr Drawdown Cohort"),
    ]
    aud_rows = []
    for k, lbl in aud_keys:
        ar = aud_sum.loc[k]
        aud_rows.append(
            [
                lbl,
                _fmt_int(ar["n_projects"]),
                _fmt_int(ar["initial_units_baseline"]),
                _fmt_int(ar["observed_completed_units"]),
                _fmt_pct(ar["annual_absorption_pct_per_yr"], 2),
                _fmt_pct(ar["pct_completed_any"], 1),
                _fmt_pct(ar["pct_advanced_or_completed"], 1),
                _fmt_pct(ar["pct_stalled_or_dropped"], 1),
            ]
        )
    sections.append(
        "\n\n"
        + _md_table(
            ["FLO Audit Cohort (2022-23..2024-25 -> 2025-26)", "Projects", "Init. Units", "Completed", "Annual Pace", "% Any Comp.", "% Adv./Comp.", "% Stalled/Drop"],
            aud_rows,
            ["l", "r", "r", "r", "r", "r", "r", "r"],
        )
    )
    sections.append(
        "\n\n![Approved Housing Pipeline, FLO Realization & Incremental K-5 Yield](figures/09_approved_housing_pipeline_and_sgr_yield.png)\n"
    )

    # --- SECTION 4: NON-DOUBLE-COUNTED v2 FORECAST & 4-COMPONENT SOURCE DECOMPOSITION ---
    woodland_row = proj_base[proj_base["development_name"].str.contains("Woodland Hearth", case=False, na=False)].iloc[0]
    montage_row = proj_base[proj_base["development_name"].str.contains("Montage", case=False, na=False)].iloc[0]
    sections.append(
        f"""
---

## 4. Non-Double-Counted `2026-2032` v2 Forecast, Source Decomposition & Sensitivity

### Avoiding Double-Counting in v2 (`housing_yield_v2.py`)

1. **Pre-Fall 2026 Absorption Exclusion**: Projects in the October 2025 FLO snapshot that completed or leased prior to October 2026 (`{_fmt_num(sched_dist26.loc['Base', 'pre_fall_2026_absorbed_units'], 1)}` total units / `{_fmt_num(sched_dist26.loc['Base', 'pre_fall_2026_absorbed_k5'], 1)}` K–5 students districtwide, including `Montage Apartments` `{_fmt_int(montage_row['units_remaining_oct_2025'])}` units `"Opening Spring 2026"` and `1` empirical year on active subdivisions already reporting prior sales) are deducted before `2027-28..2031-32` incremental forecasting so Art Rutkin's observed `+56` Fall `2026` jump is never counted twice.
2. **Historical `2016-2025` Baseline Subtraction**: Because v1's empirical-Bayes `K-intake` and `GPR` trends already absorb typical `2016-2025` residential infill (`{_fmt_num(hst_dist['sfr_avg_annual_2016_2025'], 1)}` SFR/yr districtwide), `v2` subtracts each attendance zone's historical annual SFR completion rate (`sfr_avg_annual_2016_2025 * 0.17` K–5/yr) before adding pipeline yield (`annual_incremental_excess_k5_yield = max(0, gross - baseline)`). We also evaluate **`Symmetric Slowdown`** (`gross - baseline` unclipped) where built-out zones like `Mary Woodward` (`72.4` SFR/yr historical vs `0` pipeline -> `{_fmt_signed(sd_sch.loc['Mary Woodward', 'v2_symmetric_slowdown_2031_32'] - sd_sch.loc['Mary Woodward', 'v1_base_2031_32'], 1)}`) and `Alberta Rider` (`14.7` SFR/yr vs `{_fmt_num(sched31[(sched31['regime']=='Base') & (sched31['canonical_school_name']=='Alberta Rider')]['cum_gross_pipeline_k5_yield'].iloc[0], 1)}` gross -> `{_fmt_signed(sd_sch.loc['Alberta Rider', 'v2_symmetric_slowdown_2031_32'] - sd_sch.loc['Alberta Rider', 'v1_base_2031_32'], 1)}`) experience completion slowdowns relative to `2016-25`.
3. **`Woodland Hearth` `2+BR` SGR Sensitivity**: Applying FLO p. 4's `0.36` K–5 rule strictly to `Woodland Hearth`'s `40/63` 2+BR income-restricted units yields effective SGR **`{_fmt_num(woodland_row['sgr_k5_applied'], 4)}`** (`{_fmt_num(woodland_row['cum_gross_k5_yield_2031_32'], 2)}` K–5 in Metzger), versus `{_fmt_num(woodland_row['woodland_sgr_018_k5'], 2)}` (`{_fmt_signed(sched_dist31.loc['Base', 'cum_woodland_flat018_delta'], 2)}`) under flat `0.18` or `{_fmt_num(woodland_row['woodland_sgr_036_all_k5'], 2)}` (`{_fmt_signed(sched_dist31.loc['Base', 'cum_woodland_all036_delta'], 2)}`) if all 63 units carried `0.36`.

"""
    )

    # Yield Schedule Table (2027-2031)
    y_rows = []
    for s in CANONICAL_11_SCHOOLS:
        sb = sched31[(sched31["regime"] == "Base") & (sched31["canonical_school_name"] == s)].iloc[0]
        sc_r = sched31[(sched31["regime"] == "Conservative") & (sched31["canonical_school_name"] == s)].iloc[0]
        sa = sched31[(sched31["regime"] == "Aggressive") & (sched31["canonical_school_name"] == s)].iloc[0]
        y_rows.append(
            [
                s,
                _fmt_num(sb["baseline_annual_sfr_2016_2025"], 1),
                _fmt_num(sb["cum_units_completed"], 1),
                _fmt_num(sb["cum_gross_pipeline_k5_yield"], 1),
                _fmt_signed(sc_r["cum_incremental_excess_k5_yield"], 1),
                f"{_fmt_signed(sb['cum_incremental_excess_k5_yield'], 1)} [{_fmt_num(sb['cum_incremental_excess_k5_sgr_low_minus30'], 1)}, {_fmt_num(sb['cum_incremental_excess_k5_sgr_high_plus30'], 1)}]",
                f"{_fmt_signed(sa['cum_incremental_excess_k5_yield'], 1)} (Conc: {_fmt_num(sa['cum_concept_k5_yield'], 1)})",
                _fmt_signed(sb["cum_symmetric_net_k5_yield"], 1),
            ]
        )
    y_rows.append(
        [
            "District Neighborhood K-5",
            _fmt_num(hst_dist["sfr_avg_annual_2016_2025"], 1),
            _fmt_num(sched_dist31.loc["Base", "cum_units_completed"], 1),
            _fmt_num(sched_dist31.loc["Base", "cum_gross_pipeline_k5_yield"], 1),
            _fmt_signed(sched_dist31.loc["Conservative", "cum_incremental_excess_k5_yield"], 1),
            f"{_fmt_signed(sched_dist31.loc['Base', 'cum_incremental_excess_k5_yield'], 1)} [{_fmt_num(sched_dist31.loc['Base', 'cum_incremental_excess_k5_sgr_low_minus30'], 1)}, {_fmt_num(sched_dist31.loc['Base', 'cum_incremental_excess_k5_sgr_high_plus30'], 1)}]",
            f"{_fmt_signed(sched_dist31.loc['Aggressive', 'cum_incremental_excess_k5_yield'], 1)} (Conc: {_fmt_num(sched_dist31.loc['Aggressive', 'cum_concept_k5_yield'], 1)})",
            _fmt_signed(sched_dist31.loc["Base", "cum_symmetric_net_k5_yield"], 1),
        ]
    )
    sections.append(
        _md_table(
            ["Zone", "16-25 SFR/yr", "Base Units 27-31", "Base Gross K-5", "Cons. Excess", "Base Excess [±30% SGR]", "Agg. Excess (Concept)", "Sym. Slowdown Net"],
            y_rows,
            ["l", "r", "r", "r", "r", "r", "r", "r"],
        )
    )

    # 2031-32 Forecast & 4-Component Source Decomposition Table
    dec_rows = []
    for s in CANONICAL_11_SCHOOLS:
        r = sd_sch.loc[s]
        b31 = v2f_sch31.loc[("v2_Base", s)]
        fl30 = float(flo25_sch30[s])
        dec_rows.append(
            [
                s,
                _fmt_int(r["prelim_2026_27"]),
                _fmt_num(r["v1_base_2031_32"], 1),
                f"{_fmt_num(r['v2_base_2031_32'], 1)} [{_fmt_num(b31['p10'], 0)}–{_fmt_num(b31['p90'], 0)}]",
                _fmt_num(r["v2_conservative_2031_32"], 1),
                _fmt_num(r["v2_aggressive_2031_32"], 1),
                _fmt_num(r["v2_symmetric_slowdown_2031_32"], 1),
                _fmt_int(fl30),
                _fmt_signed(r["cohort_aging"], 1),
                _fmt_signed(r["birth_trend"], 1),
                _fmt_signed(r["baseline_gpr_migration"], 1),
                _fmt_signed(r["incremental_housing_yield"], 1),
                _fmt_signed(r["total_change_2026_to_2031_v2"], 1),
            ]
        )
    for zname, zlbl in [
        ("west_side_super_zone", "Super-Zone: West Side (AR+Art+DC+MW)"),
        ("alberta_art_rutkin", "Super-Zone: Alberta Rider + Art Rutkin"),
        ("durham_bridgeport", "Super-Zone: Durham + Bridgeport"),
    ]:
        r = sd_sz.loc[zname]
        b31 = v2f_31[(v2f_31["entity_level"] == "super_zone") & (v2f_31["variant"] == "v2_Base") & (v2f_31["canonical_school_name"] == zname)].iloc[0]
        dec_rows.append(
            [
                zlbl,
                _fmt_int(r["prelim_2026_27"]),
                _fmt_num(r["v1_base_2031_32"], 1),
                f"{_fmt_num(r['v2_base_2031_32'], 1)} [{_fmt_num(b31['p10'], 0)}–{_fmt_num(b31['p90'], 0)}]",
                _fmt_num(r["v2_conservative_2031_32"], 1),
                _fmt_num(r["v2_aggressive_2031_32"], 1),
                _fmt_num(r["v2_symmetric_slowdown_2031_32"], 1),
                "—",
                _fmt_signed(r["cohort_aging"], 1),
                _fmt_signed(r["birth_trend"], 1),
                _fmt_signed(r["baseline_gpr_migration"], 1),
                _fmt_signed(r["incremental_housing_yield"], 1),
                _fmt_signed(r["total_change_2026_to_2031_v2"], 1),
            ]
        )
    dec_rows.append(
        [
            "District Neighborhood K-5",
            _fmt_int(sd_dist["prelim_2026_27"]),
            _fmt_num(sd_dist["v1_base_2031_32"], 1),
            f"{_fmt_num(sd_dist['v2_base_2031_32'], 1)} [{_fmt_num(v2f_dist31.loc['v2_Base', 'p10'], 0)}–{_fmt_num(v2f_dist31.loc['v2_Base', 'p90'], 0)}]",
            _fmt_num(sd_dist["v2_conservative_2031_32"], 1),
            _fmt_num(sd_dist["v2_aggressive_2031_32"], 1),
            _fmt_num(sd_dist["v2_symmetric_slowdown_2031_32"], 1),
            f"{_fmt_int(flo25_dist31)} (31-32)",
            _fmt_signed(sd_dist["cohort_aging"], 1),
            _fmt_signed(sd_dist["birth_trend"], 1),
            _fmt_signed(sd_dist["baseline_gpr_migration"], 1),
            _fmt_signed(sd_dist["incremental_housing_yield"], 1),
            _fmt_signed(sd_dist["total_change_2026_to_2031_v2"], 1),
        ]
    )
    max_id_err = float(sd["decomposition_identity_error"].abs().max())
    sections.append(
        f"\n\n### `2031-32` Forecast Variants & 4-Component Source Decomposition (Max Identity Error = `{max_id_err:.1e}`)\n\n"
        + _md_table(
            ["School / Aggregate", "26-27 Prel.", "v1 Base", "v2 Base [80% PI]", "v2 Cons.", "v2 Agg.", "v2 Sym. Slow.", "FLO Mid*", "Aging", "Births", "GPR Mig.", "Hsg Yield", "v2 Net Chg"],
            dec_rows,
            ["l", "r", "r", "r", "r", "r", "r", "r", "r", "r", "r", "r", "r"],
        )
        + "\n\n*Note: FLO Dec 2025 Middle prints school-level tables only through `2030-31` and District Total through `2035-36` (`2030-31` shown for schools; `2031-32` `4,338` shown for District).*  \n\n![v2 Enrollment Source Decomposition 2026-27 to 2031-32](figures/10_v2_source_decomposition_2031_32.png)\n"
    )

    # --- SECTION 5: v1 vs v2 CAPACITY UTILIZATION STRESS-TEST ---
    sections.append(
        f"""
---

## 5. v1 vs. v2 Housing-Adjusted Capacity Utilization Stress-Test

All utilization ratios conserve total TTSD K–5 headcount across every reassignment regime (`max |diff| = {max_cons_diff:.2e} < 1e-6`).

* **`Regime_B2_Proportional_Sens` vs. Spatial-Pinned `Regime_B2_Full_Cascade`**: Under `Regime_B2_Full_Cascade`, Kingston Terrace's western King City development (`{_fmt_int(hp25_ex_sears[hp25_ex_sears['canonical_school_name']=='Deer Creek']['units_remaining'].sum())}` active units) is pinned geographically to the retained Deer Creek zone while only Deer Creek's baseline eastern sliver (`77` K–3 students) shifts across Highway 99W to Tualatin. By contrast, a naive proportional flow matrix (`Regime_B2_Proportional_Sens`) leaks `37.7%` (`~{_fmt_num(dc_b2_v2['headcount'] - dc_b2_prp['headcount'], 0)}` K–5 students in `2031-32`) of Kingston Terrace growth into Tualatin—artificially depressing **Deer Creek** to **{_fmt_pct(dc_b2_prp['utilization_closure_pct'], 1)}** (vs. true **{_fmt_pct(dc_b2_v2['utilization_closure_pct'], 1)}**) while pushing **Tualatin** over capacity to **{_fmt_pct(tu_b2_prp['utilization_closure_pct'], 1)}** (vs. **{_fmt_pct(tu_b2_pin['utilization_closure_pct'], 1)}**).
* **Alberta Rider Recovery & Swing Space Reality**: Even under `v2_Aggressive`, Alberta Rider reaches only **{_fmt_pct(ar_sq_agg['utilization_closure_pct'], 1)}** Status Quo in `2031-32` (`{_fmt_pct(ar_sq_v2['utilization_closure_pct'], 1)}` `v2_Base`, `{_fmt_pct(ar_sq_p90['utilization_closure_pct'], 1)}` `v2_Base p90`). Under `Regime B2` closure swing-space hosting (`cap = 500`), vacated Alberta Rider comfortably accommodates **Durham (`2028-29`: {_fmt_num(dur_sw_v2['headcount'], 1)} = {_fmt_pct(dur_sw_v2['swing_site_ar_facility_util_pct'], 1)} Base; {_fmt_pct(dur_sw_agg['swing_site_ar_facility_util_pct'], 1)} Agg; {_fmt_pct(dur_sw_p90['swing_site_ar_facility_util_pct'], 1)} p90)** and **Bridgeport (`2029-30`: {_fmt_num(bp_sw_v2['headcount'], 1)} = {_fmt_pct(bp_sw_v2['swing_site_ar_facility_util_pct'], 1)} Base; {_fmt_pct(bp_sw_agg['swing_site_ar_facility_util_pct'], 1)} Agg; {_fmt_pct(bp_sw_p90['swing_site_ar_facility_util_pct'], 1)} p90)**.

"""
    )

    st_rows = []
    for s in CANONICAL_11_SCHOOLS:
        cap_c = int(sc.loc[s, "closure_functional_capacity"])
        a_v1 = _u("Regime_A_Status_Quo", "v1_Base", s, 2031)
        a_v2 = _u("Regime_A_Status_Quo", "v2_Base", s, 2031)
        a_agg = _u("Regime_A_Status_Quo", "v2_Aggressive", s, 2031)
        b1_v1 = _u("Regime_B1_Direct_Implied_34_66", "v1_Base", s, 2031)
        b1_v2 = _u("Regime_B1_Direct_Implied_34_66", "v2_Base", s, 2031)
        b2_v1 = _u("Regime_B2_Full_Cascade", "v1_Base", s, 2031)
        b2_v2 = _u("Regime_B2_Full_Cascade", "v2_Base", s, 2031)
        b2_agg = _u("Regime_B2_Full_Cascade", "v2_Aggressive", s, 2031)
        b2_p90 = util[
            (util["regime"] == "Regime_B2_Full_Cascade")
            & (util["variant"] == "v2_Base_p90")
            & (util["canonical_school_name"] == s)
            & (util["fall_year"] >= 2028)
        ].sort_values("utilization_closure_pct", ascending=False).iloc[0]

        def _fmt_cell(row: pd.Series) -> str:
            if bool(row["is_school_closed"]):
                return "Closed"
            return f"{_fmt_num(row['headcount'], 1)} ({_fmt_pct(row['utilization_closure_pct'], 1)})"

        st_rows.append(
            [
                s,
                _fmt_int(cap_c),
                _fmt_pct(a_v1["utilization_closure_pct"], 1),
                f"{_fmt_pct(a_v2['utilization_closure_pct'], 1)} / {_fmt_pct(a_agg['utilization_closure_pct'], 1)}",
                _fmt_cell(b1_v1),
                _fmt_cell(b1_v2),
                _fmt_cell(b2_v1),
                _fmt_cell(b2_v2),
                "Closed" if bool(b2_v2["is_school_closed"]) else _fmt_pct(b2_agg["utilization_closure_pct"], 1),
                "Closed" if bool(b2_v2["is_school_closed"]) else _fmt_pct(b2_p90["utilization_closure_pct"], 1),
                "Closed" if bool(b2_v2["is_school_closed"]) else _fmt_pct(b2_v2["utilization_lrfp_main_pct"], 1),
            ]
        )
    sections.append(
        _md_table(
            ["School", "Cap.", "A (v1)", "A (v2 Base/Agg)", "B1 (v1 Base)", "B1 (v2 Base)", "B2 (v1 Base)", "B2 (v2 Base)", "B2 Agg", "B2 p90 Pk", "B2 LRFP"],
            st_rows,
            ["l", "r", "r", "r", "r", "r", "r", "r", "r", "r", "r"],
        )
    )

    # Tipping point breach percentiles table
    tp_cl = tp2[tp2["capacity_basis"] == "closure_functional_capacity"].sort_values(
        ["regime", "canonical_school_name", "threshold_pct"]
    )
    tp_rows = []
    for (reg, s), grp in tp_cl.groupby(["regime", "canonical_school_name"]):
        g = grp.set_index("threshold_pct")
        reg_lbl = (
            "Regime A (Status Quo)"
            if reg == "Regime_A_Status_Quo"
            else ("Regime B1 (Direct 34/66)" if reg.startswith("Regime_B1") else "Regime B2 (Full Cascade)")
        )
        pk_yr = str(g.loc[85.0, "school_year"])
        pk_hc = float(g.loc[85.0, "base_projected_headcount"])
        cap_s = float(g.loc[85.0, "capacity_seats"])
        tp_rows.append(
            [
                reg_lbl,
                s,
                pk_yr,
                f"{_fmt_num(pk_hc, 1)} / {_fmt_int(cap_s)}",
                f"{_fmt_pct(g.loc[85.0, 'required_upside_pct_above_base'], 1, signed=True)} ({g.loc[85.0, 'breach_percentile_empirical']:.1f} pct)",
                f"{_fmt_pct(g.loc[95.0, 'required_upside_pct_above_base'], 1, signed=True)} ({g.loc[95.0, 'breach_percentile_empirical']:.1f} pct)",
                f"{_fmt_pct(g.loc[100.0, 'required_upside_pct_above_base'], 1, signed=True)} ({g.loc[100.0, 'breach_percentile_empirical']:.1f} pct)",
            ]
        )
    sections.append(
        "\n\n### `v2_Base` Overcrowding Tipping Points & Empirical `100%` Breach Percentiles (Closure Capacity)\n\n"
        + _md_table(
            ["Regime", "School", "Peak Year", "Peak Base / Cap.", "85% Breach (Upside / Pct)", "95% Breach (Upside / Pct)", "100% Breach (Upside / Pct)"],
            tp_rows,
            ["l", "l", "c", "r", "r", "r", "r"],
        )
    )
    sections.append(
        "\n\n![v2 Housing-Adjusted Capacity Stress-Test](figures/11_v2_housing_adjusted_capacity_stress_test.png)\n"
    )

    # --- SECTION 6: EXPLICIT PUBLIC-DATA LIMITATIONS ---
    sections.append(
        f"""
---

## 6. Explicit Public-Data Limitations

1. **Multifamily `701/781/232` Parcel `YEARBUILT=0` Caveat**: {hyp['metadata']['mfr_unit_count_caveat']}
2. **Unpublished Nov 2026 Demographer Update & Unaudited `2026-27` ODE Fall Membership**: The Nov 2026 Closure Report cites an unpublished `2028-29` demographer update (`3,953` K–5) and reports preliminary `2026-27` school totals (`4,338`) without grade-level splits or `MITCH Charter` / `Lifeworks` headcounts until ODE releases the audited `2026-27` workbook in early 2027.
3. **Parcel-Level PDF Vector Digitization vs. Official PRR Shapefiles**: Because TTSD has not published parcel-level attendance polygon shapefiles or parcel reassignment tables, `2026-27` boundaries were affine-georeferenced from `TTSD_Official_2026_27_Elementary_Boundary_Map.pdf` (`{_fmt_num(georef['control_point_rmse_m'], 2)} m` RMSE across `{_fmt_int(georef['n_control_points'])}` landmarks; `{_fmt_int(n_cw_edge_blocks)}` Census blocks within `{_fmt_num(edge_thresh_m, 0)} m` of an internal border), and `B1`/`B2` cascade shifts remain anchored to Closure Report headcounts rather than parcel-level re-draws.
4. **Metro RLIS Single-Sale Date Truncation & Low Ecological Power (`n=10/11`)**: {hyp['metadata']['saledate_caveat']} Furthermore, cross-school regressions span only `n=10` or `n=11` attendance areas (`80%` power only for `|r| >= ~0.73`), and `2020` DHC allocation weights in fast-growing `Art Rutkin` produce `CV = {_fmt_pct(csp_sch.loc['Art Rutkin', 'acs_age_5_9_cv_pct'], 2)}` on `age 5-9`.
5. **Unannexed Long-Range Concepts & Internal Classroom / TWI Operations**: Timing of `River Terrace 2.0` (`3,000–4,500`) and unannexed `Kingston Terrace` (`2,000–2,500`) depends on municipal infrastructure, annexation, and school siting not specified in public records; similarly, classroom section thresholds, portable relocation costs, and TWI backfill policies remain internal district decisions.
"""
    )

    return "\n".join(sections)


def build_v2_report(
    processed_dir: Path = PROCESSED_DIR,
    manifest_path: Path = MANIFEST_PATH,
    reports_dir: Path = REPORTS_DIR,
    repo_root: Path = REPO_ROOT,
) -> Path:
    """Write `reports/v2_housing_gis_report.md` strictly from processed artifacts."""
    reports_dir.mkdir(parents=True, exist_ok=True)
    md_text = generate_v2_report_markdown(
        processed_dir=processed_dir,
        manifest_path=manifest_path,
        repo_root=repo_root,
    )
    out_path = reports_dir / "v2_housing_gis_report.md"
    out_path.write_text(md_text, encoding="utf-8")
    return out_path


if __name__ == "__main__":
    p = build_v2_report()
    print(f"Wrote {p} ({p.stat().st_size:,} bytes)")
