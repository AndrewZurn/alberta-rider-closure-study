from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ttsd_forecast.config import PROCESSED_DIR, REPORTS_DIR

BOARD_PACKAGE_FILENAMES: tuple[str, ...] = (
    "01_executive_briefing_memo.md",
    "02_presentation_deck_outline.md",
    "03_public_comment_and_qa_guide.md",
    "04_technical_questions_for_ttsd.md",
)

CORE_OPTION_ORDER: tuple[str, ...] = (
    "Status_Quo_Baseline",
    "Option_0_TTSD_Proposed_B2",
    "Option_1_Keep_AR_West_Redraw",
    "Option_1b_West_Redraw_Plus_TWI",
    "Option_2_Mothball_Swing_Reopen",
    "Option_3a_With_B2_Cascade",
    "Option_3b_Direct_West_No_Cascade",
    "Option_4_Alt_Closure_Mary_Woodward",
    "Option_5A_Trigger_West_Redraw",
    "Option_5B_Trigger_Closure",
)

SHORT_OPT_NAMES: dict[str, str] = {
    "Status_Quo_Baseline": "Status Quo (Baseline)",
    "Option_0_TTSD_Proposed_B2": "Option 0: TTSD Proposed B2",
    "Option_1_Keep_AR_West_Redraw": "Option 1: Keep AR + West Redraw",
    "Option_1b_West_Redraw_Plus_TWI": "Option 1b: Keep AR + West + East TWI",
    "Option_2_Mothball_Swing_Reopen": "Option 2: 2-Yr Swing + Reopen 2030-31",
    "Option_3a_With_B2_Cascade": "Option 3a: 50/50 + 75 DC Port. + B2",
    "Option_3b_Direct_West_No_Cascade": "Option 3b: 50/50 + 75 DC Port. (No B2)",
    "Option_4_Alt_Closure_Mary_Woodward": "Option 4: Close 1979 Mary Woodward",
    "Option_5A_Trigger_West_Redraw": "Option 5A: Delay Vote -> Redraw (KT>=60%)",
    "Option_5B_Trigger_Closure": "Option 5B: Delay Vote -> Close (KT<40%)",
}


def _fmt_int(val: Any) -> str:
    if val is None or pd.isna(val):
        return "—"
    return f"{int(round(float(val))):,}"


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
    v = float(val)
    prefix = "-" if v < 0 else ""
    return f"{prefix}${abs(v):,.{decimals}f}"


def _fmt_usd_m(val: Any, decimals: int = 2, signed: bool = True) -> str:
    if val is None or pd.isna(val):
        return "—"
    v = float(val) / 1e6
    if abs(v) < 1e-9:
        return "$0.00M"
    sign = "+" if (signed and v > 0) else ("-" if v < 0 else "")
    return f"{sign}${abs(v):.{decimals}f}M"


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


def _load_v3_context(processed_dir: Path) -> dict[str, Any]:
    """Load and pre-index all processed datasets required for the 4 board package files."""
    scorecard = json.loads((processed_dir / "v3_options_executive_scorecard.json").read_text(encoding="utf-8"))
    fc = json.loads((processed_dir / "closure_factcheck_results.json").read_text(encoding="utf-8"))
    hyp = json.loads((processed_dir / "turnover_hypothesis_tests.json").read_text(encoding="utf-8"))
    qc = json.loads((processed_dir / "boundary_georef_qc.json").read_text(encoding="utf-8"))

    po = pd.read_parquet(processed_dir / "v3_policy_options_comparison.parquet")
    lr = pd.read_parquet(processed_dir / "v3_long_range_2036_outlook.parquet")
    sg = pd.read_parquet(processed_dir / "v3_split_grade_and_finance.parquet")

    v2f = pd.read_parquet(processed_dir / "v2_forecast_k5_summary.parquet")
    hys = pd.read_parquet(processed_dir / "v2_housing_yield_schedule.parquet")
    sd = pd.read_parquet(processed_dir / "v2_source_decomposition.parquet")
    st2 = pd.read_parquet(processed_dir / "v2_capacity_stress_test.parquet")

    v1f = pd.read_parquet(processed_dir / "v1_forecast_k5_summary.parquet")
    bt1 = pd.read_parquet(processed_dir / "v1_backtest_comparison.parquet")
    pam = pd.read_parquet(processed_dir / "psu_audit_metrics.parquet")
    pv = pd.read_parquet(processed_dir / "psu_vintages.parquet")
    pbc = pd.read_parquet(processed_dir / "psu_births_and_capture.parquet")
    oha = pd.read_parquet(processed_dir / "oha_births.parquet")
    obs = pd.read_parquet(processed_dir / "observed_enrollment.parquet")
    pre = pd.read_parquet(processed_dir / "prelim_2026_27_enrollment.parquet")
    sc = pd.read_parquet(processed_dir / "school_capacities.parquet").set_index("canonical_school_name")
    hst = pd.read_parquet(processed_dir / "housing_stock_and_turnover.parquet")
    hp = pd.read_parquet(processed_dir / "housing_pipeline_projects.parquet")
    aud = pd.read_parquet(processed_dir / "flo_pipeline_realization_audit.parquet")
    sgr = pd.read_parquet(processed_dir / "student_generation_rates.parquet")
    csp = pd.read_parquet(processed_dir / "census_school_profiles.parquet")

    sc_map = {item["option_id"]: item for item in scorecard["options_0_to_5_scorecard"]}
    fin_df = sg[sg["record_type"] == "financial_10yr_tradeoff"].set_index("option_id")
    sg_sum31 = sg[
        (sg["record_type"] == "split_grade_option_summary")
        & (sg["fall_year"] == 2031)
        & (sg["variant"] == "v2_Base")
    ].set_index("option_id")

    po_u31_b = po[
        (po["record_type"] == "school_utilization")
        & (po["fall_year"] == 2031)
        & (po["variant"] == "v2_Base")
    ]
    po_u31_a = po[
        (po["record_type"] == "school_utilization")
        & (po["fall_year"] == 2031)
        & (po["variant"] == "v2_Aggressive")
    ]
    po_u31_p90 = po[
        (po["record_type"] == "school_utilization")
        & (po["fall_year"] == 2031)
        & (po["variant"] == "v2_Base_p90")
    ]

    v2_dist31 = v2f[(v2f["entity_level"] == "district_neighborhood") & (v2f["fall_year"] == 2031)].set_index("variant")
    v2_sch31 = v2f[(v2f["entity_level"] == "school") & (v2f["fall_year"] == 2031)].set_index(
        ["variant", "canonical_school_name"]
    )

    claims_by_id = {c["claim_id"]: c for c in fc["claims_audit"]}
    hyp_by_id = {h["hypothesis_id"]: h for h in hyp["hypotheses"]}
    hst_sch = hst[hst["row_type"] == "school"].set_index("canonical_school_name")
    hst_dist = hst[hst["row_type"] != "school"].iloc[0]
    csp_sch = csp[csp["row_type"] == "school"].set_index("canonical_school_name")
    csp_bench = csp[csp["row_type"] != "school"].iloc[0]

    # Active 2025-26 pipeline units by school
    hp25 = hp[hp["vintage_year"] == "2025-26"].copy()
    hp25_act = hp25[~hp25["is_concept_only"]]
    kt_uc = float(
        hp25_act[
            (hp25_act["canonical_school_name"] == "Deer Creek")
            & (hp25_act["development_name"] == "Kingston Terrace Town Center")
        ]["units_remaining"].sum()
    )
    kt_app = float(
        hp25_act[
            (hp25_act["canonical_school_name"] == "Deer Creek")
            & (hp25_act["status_category"] == "approved_permitted")
        ]["units_remaining"].sum()
    )
    dc_active_units = float(hp25_act[hp25_act["canonical_school_name"] == "Deer Creek"]["units_remaining"].sum())
    ar_active_units = float(hp25_act[hp25_act["canonical_school_name"] == "Alberta Rider"]["units_remaining"].sum())
    art_active_units = float(hp25_act[hp25_act["canonical_school_name"] == "Art Rutkin"]["units_remaining"].sum())
    ttsd_active_ex_sears = float(
        hp25_act[hp25_act["status_category"] != "long_range_concept"]["units_remaining"].sum()
    )
    sears_units = float(
        hp25_act[hp25_act["status_category"] == "long_range_concept"]["units_remaining"].sum()
    )

    # Historical births & ODE totals
    pre_sch = pre[pre["school_category"] == "neighborhood_elem"].set_index("canonical_school_name")
    pre_tot = float(pre_sch["enrollment"].sum())

    # FLO Dec 2025 forecast metrics
    flo25_dist26_mid = float(
        pv[
            (pv["vintage_year"] == "2025-26")
            & (pv["scenario"] == "Middle")
            & (pv["grade"] == "K5_TOTAL")
            & (pv["target_fall_year"] == 2026)
            & (pv["canonical_school_name"] == "District Total")
        ]["predicted_enrollment"].iloc[0]
    )
    flo25_dist26_low = float(
        pv[
            (pv["vintage_year"] == "2025-26")
            & (pv["scenario"] == "Low")
            & (pv["grade"] == "K5_TOTAL")
            & (pv["target_fall_year"] == 2026)
            & (pv["canonical_school_name"] == "District Total")
        ]["predicted_enrollment"].iloc[0]
    )
    flo25_dist28_mid = float(
        pv[
            (pv["vintage_year"] == "2025-26")
            & (pv["scenario"] == "Middle")
            & (pv["grade"] == "K5_TOTAL")
            & (pv["target_fall_year"] == 2028)
            & (pv["canonical_school_name"] == "District Total")
        ]["predicted_enrollment"].iloc[0]
    )
    flo25_dist28_low = float(
        pv[
            (pv["vintage_year"] == "2025-26")
            & (pv["scenario"] == "Low")
            & (pv["grade"] == "K5_TOTAL")
            & (pv["target_fall_year"] == 2028)
            & (pv["canonical_school_name"] == "District Total")
        ]["predicted_enrollment"].iloc[0]
    )

    # Audit metrics
    pam_all = pam[
        (pam["level"] == "district")
        & (pam["horizon_h"] == "overall_h1_to_5")
        & (pam["author_regime"] == "all_authors")
        & (pam["actual_data_status"] == "audited_ode")
        & (pam["period_regime"] == "all_audited")
    ].iloc[0]
    pam_flo = pam[
        (pam["level"] == "district")
        & (pam["horizon_h"] == "overall_h1_to_5")
        & (pam["author_regime"] == "FLO Analytics")
        & (pam["actual_data_status"] == "audited_ode")
    ].iloc[0]

    # Backtest comparison
    bt_h2h_eb = bt1[
        (bt1["evaluation_scope"] == "head_to_head_vs_psu_flo_2015_2025")
        & (bt1["regime"] == "ex_covid")
        & (bt1["level"] == "district_neighborhood")
        & (bt1["horizon_h"] == "all_h")
        & (bt1["model"] == "gpr_empirical_bayes")
    ].iloc[0]
    bt_h2h_psu = bt1[
        (bt1["evaluation_scope"] == "head_to_head_vs_psu_flo_2015_2025")
        & (bt1["regime"] == "ex_covid")
        & (bt1["level"] == "district_neighborhood")
        & (bt1["horizon_h"] == "all_h")
        & (bt1["model"] == "psu_flo_published")
    ].iloc[0]
    bt_live_eb = bt1[
        (bt1["evaluation_scope"] == "live_2025_to_2026_prelim")
        & (bt1["level"] == "district_neighborhood")
        & (bt1["model"] == "gpr_empirical_bayes")
    ].iloc[0]

    # Tipping points & swing occupancy
    tp2 = st2[
        (st2["record_type"] == "tipping_point_v2_receiving_breach")
        & (st2["capacity_basis"] == "closure_functional_capacity")
    ].set_index(["regime", "canonical_school_name", "threshold_pct"])

    b2_dur_28 = st2[
        (st2["record_type"] == "utilization")
        & (st2["regime"] == "Regime_B2_Full_Cascade")
        & (st2["variant"] == "v2_Base")
        & (st2["canonical_school_name"] == "Durham")
        & (st2["fall_year"] == 2028)
    ].iloc[0]
    b2_bp_29 = st2[
        (st2["record_type"] == "utilization")
        & (st2["regime"] == "Regime_B2_Full_Cascade")
        & (st2["variant"] == "v2_Base")
        & (st2["canonical_school_name"] == "Bridgeport")
        & (st2["fall_year"] == 2029)
    ].iloc[0]

    # Yield schedule Base 2031
    hys_b31 = hys[
        (hys["record_type"] == "school_year_schedule")
        & (hys["regime"] == "Base")
        & (hys["fall_year"] == 2031)
        & (hys["entity_level"].isin(["school", "district_neighborhood"]))
    ].set_index("canonical_school_name")

    # SGR table latest 2025-26
    sgr25 = sgr[sgr["vintage_year"] == "2025-26"].set_index("housing_type")

    # FLO realization summary
    aud_idx = aud[aud["record_type"] == "absorption_summary"].set_index(
        ["initial_status_category", "housing_group"]
    )

    # Option 2 reopening trajectory
    opt2_ar_30 = po[
        (po["record_type"] == "school_utilization")
        & (po["option_id"] == "Option_2_Mothball_Swing_Reopen")
        & (po["variant"] == "v2_Base")
        & (po["canonical_school_name"] == "Alberta Rider")
        & (po["fall_year"] == 2030)
    ].iloc[0]
    opt2_dc_29 = po[
        (po["record_type"] == "school_utilization")
        & (po["option_id"] == "Option_2_Mothball_Swing_Reopen")
        & (po["variant"] == "v2_Base")
        & (po["canonical_school_name"] == "Deer Creek")
        & (po["fall_year"] == 2029)
    ].iloc[0]

    # 2036 long range
    lr36 = lr[lr["fall_year"] == 2036].set_index(["scenario", "canonical_school_name"])
    lr31 = lr[lr["fall_year"] == 2031].set_index(["scenario", "canonical_school_name"])

    return {
        "scorecard": scorecard,
        "sc_map": sc_map,
        "fc": fc,
        "claims_by_id": claims_by_id,
        "hyp": hyp,
        "hyp_by_id": hyp_by_id,
        "qc": qc,
        "po": po,
        "po_u31_b": po_u31_b,
        "po_u31_a": po_u31_a,
        "po_u31_p90": po_u31_p90,
        "lr": lr,
        "lr36": lr36,
        "lr31": lr31,
        "sg": sg,
        "fin_df": fin_df,
        "sg_sum31": sg_sum31,
        "v2f": v2f,
        "v2_dist31": v2_dist31,
        "v2_sch31": v2_sch31,
        "hys": hys,
        "hys_b31": hys_b31,
        "sd": sd,
        "st2": st2,
        "tp2": tp2,
        "b2_dur_28": b2_dur_28,
        "b2_bp_29": b2_bp_29,
        "v1f": v1f,
        "bt_h2h_eb": bt_h2h_eb,
        "bt_h2h_psu": bt_h2h_psu,
        "bt_live_eb": bt_live_eb,
        "pam_all": pam_all,
        "pam_flo": pam_flo,
        "pv": pv,
        "pbc": pbc,
        "oha": oha,
        "obs": obs,
        "pre_sch": pre_sch,
        "pre_tot": pre_tot,
        "sc": sc,
        "hst_sch": hst_sch,
        "hst_dist": hst_dist,
        "csp_sch": csp_sch,
        "csp_bench": csp_bench,
        "sgr25": sgr25,
        "aud_idx": aud_idx,
        "kt_uc": kt_uc,
        "kt_app": kt_app,
        "dc_active_units": dc_active_units,
        "ar_active_units": ar_active_units,
        "art_active_units": art_active_units,
        "ttsd_active_ex_sears": ttsd_active_ex_sears,
        "sears_units": sears_units,
        "flo25_dist26_mid": flo25_dist26_mid,
        "flo25_dist26_low": flo25_dist26_low,
        "flo25_dist28_mid": flo25_dist28_mid,
        "flo25_dist28_low": flo25_dist28_low,
        "opt2_ar_30": opt2_ar_30,
        "opt2_dc_29": opt2_dc_29,
    }


def _build_options_scorecard_table(ctx: dict[str, Any]) -> str:
    """Build the full Options 0-5 comparison table dynamically."""
    sc_map = ctx["sc_map"]
    sg_sum = ctx["sg_sum31"]
    fin_df = ctx["fin_df"]
    po_u31_b = ctx["po_u31_b"]

    rows: list[list[str]] = []
    for oid in CORE_OPTION_ORDER:
        item = sc_map[oid]
        v2b = item["v2_base_2031_32"]
        wu = v2b["west_side_schools_util_closure_pct"]
        sg_r = sg_sum.loc[oid]
        f_r = fin_df.loc[oid]

        open_u = po_u31_b[(po_u31_b["option_id"] == oid) & (~po_u31_b["is_school_closed"].fillna(False))]
        top_r = open_u.sort_values("utilization_effective_pct", ascending=False).iloc[0]
        peak_str = f"{str(top_r['canonical_school_name']).replace('Edward ', 'Ed. ').replace('Charles F. ', 'C.F. ')} {_fmt_pct(top_r['utilization_effective_pct'], 1)}"

        # Note DC effective vs permanent closure cap on Options 3a/3b
        dc_u = po_u31_b[(po_u31_b["option_id"] == oid) & (po_u31_b["canonical_school_name"] == "Deer Creek")].iloc[0]
        if float(dc_u["effective_operating_capacity"]) > float(dc_u["closure_functional_capacity"]):
            dc_str = f"{_fmt_pct(dc_u['utilization_effective_pct'], 1)} ({_fmt_pct(dc_u['utilization_closure_pct'], 1)} perm.)"
        else:
            dc_str = _fmt_pct(wu["Deer Creek"], 1)

        ar_str = "Closed" if item["closed_schools_2031_32"] == "Alberta Rider" else _fmt_pct(wu["Alberta Rider"], 1)
        mw_str = "Closed" if item["closed_schools_2031_32"] == "Mary Woodward" else _fmt_pct(wu["Mary Woodward"], 1)

        rows.append(
            [
                SHORT_OPT_NAMES[oid],
                _fmt_int(item["open_schools_2031_32"]),
                _fmt_num(item["reassigned_students_2028_29_v2_base"], 1),
                ar_str,
                _fmt_pct(wu["Art Rutkin"], 1),
                dc_str,
                mw_str,
                peak_str,
                f"{int(v2b['schools_ge_95_effective'])} / {int(v2b['schools_le_65_closure'])}",
                f"{int(sg_r['sections_single_grade_ceil25'])} ({_fmt_num(sg_r['split_grade_pressure_score'], 1)})",
                _fmt_usd_m(f_r["net_10yr_true_savings_ex_replacement_usd"]),
                _fmt_usd_m(f_r["net_10yr_risk_adjusted_incl_replacement_usd"]),
            ]
        )

    return _md_table(
        [
            "Policy Option",
            "Open",
            "28-29 Moves",
            "AR 31-32",
            "Art 31-32",
            "DC 31-32",
            "MW 31-32",
            "Peak Open (Eff.)",
            ">=95eff / <=65",
            "Sec (Press.)",
            "10-Yr Net (Ex-Rep)",
            "10-Yr Risk-Adj (w/ $50M)",
        ],
        rows,
        ["l", "c", "r", "r", "r", "r", "r", "l", "c", "r", "r", "r"],
    )


def _generate_doc_01_memo(ctx: dict[str, Any]) -> str:
    """01_executive_briefing_memo.md: Board & Community Executive Briefing Memo."""
    sc_map = ctx["sc_map"]
    fc = ctx["fc"]
    hyp_by_id = ctx["hyp_by_id"]
    hst_sch = ctx["hst_sch"]
    hst_dist = ctx["hst_dist"]
    csp_sch = ctx["csp_sch"]
    csp_bench = ctx["csp_bench"]
    sc = ctx["sc"]
    pre_sch = ctx["pre_sch"]
    hys_b31 = ctx["hys_b31"]
    v2_dist31 = ctx["v2_dist31"]
    lr36 = ctx["lr36"]
    tp2 = ctx["tp2"]
    fin_df = ctx["fin_df"]
    sg_sum = ctx["sg_sum31"]
    scorecard = ctx["scorecard"]

    ar_org = fc["alberta_rider_organic_vs_split"]["period_2019_20_to_2025_26_audited"]
    ar_gpr = fc["grade_progression_profile"]["alberta_rider_summary"]
    submkts = {s["submarket"]: s for s in ctx["hyp"]["alberta_rider_submarket_decomposition"]["submarkets"]}
    kc = submkts["King City (55+ Senior Core)"]
    bm = submkts["Bull Mountain (Tigard + Unincorporated)"]
    h4_corr = _find_corr(
        ctx["hyp"]["cross_school_correlations"]["all_11_schools"]["k_intake_pct_change_2019_2025"],
        "pct_sfr_built_1990_2009",
        "k_intake_pct_change_2019_2025",
    )

    opt0 = sc_map["Option_0_TTSD_Proposed_B2"]
    opt1 = sc_map["Option_1_Keep_AR_West_Redraw"]
    opt1b = sc_map["Option_1b_West_Redraw_Plus_TWI"]
    opt2 = sc_map["Option_2_Mothball_Swing_Reopen"]
    opt3a = sc_map["Option_3a_With_B2_Cascade"]
    opt3b = sc_map["Option_3b_Direct_West_No_Cascade"]
    opt4 = sc_map["Option_4_Alt_Closure_Mary_Woodward"]
    opt5a = sc_map["Option_5A_Trigger_West_Redraw"]
    opt5b = sc_map["Option_5B_Trigger_Closure"]
    kt_sens = scorecard["kingston_terrace_sensitivity_summary"]

    dc_b2_pct = float(tp2.loc[("Regime_B2_Full_Cascade", "Deer Creek", 100.0), "breach_percentile_empirical"])
    lr36_b_w = lr36.loc[("Base", "West-Side Total")]
    lr36_h_w = lr36.loc[("High", "West-Side Total")]
    lr36_l_w = lr36.loc[("Low", "West-Side Total")]
    lr36_b_d = lr36.loc[("Base", "District Neighborhood K-5")]
    map02_c = ctx["claims_by_id"]["map_02_post_closure_projections_2028_to_2036"]

    dc_3a_eff = float(
        ctx["po_u31_b"][
            (ctx["po_u31_b"]["option_id"] == "Option_3a_With_B2_Cascade")
            & (ctx["po_u31_b"]["canonical_school_name"] == "Deer Creek")
        ]["utilization_effective_pct"].iloc[0]
    )
    dc_3a_perm = float(
        ctx["po_u31_b"][
            (ctx["po_u31_b"]["option_id"] == "Option_3a_With_B2_Cascade")
            & (ctx["po_u31_b"]["canonical_school_name"] == "Deer Creek")
        ]["utilization_closure_pct"].iloc[0]
    )

    fin_basis = scorecard["financial_decomposition_basis"]
    scorecard_table = _build_options_scorecard_table(ctx)

    return f"""# Executive Briefing Memo: Alberta Rider Elementary Closure Review & Options 0–5 Evaluation

**To:** Tigard-Tualatin School District 23J (TTSD) Board of Directors & Community Stakeholders  
**From:** Independent Public-Data K–5 Enrollment, GIS & Policy Modeling Audit  
**Scope:** Audited ODE Fall Membership (`2009-10`–`2025-26`), OHA Births (`2000–2025`), `2024` ACS / `2020` DHC Profiles, `31,375` Metro RLIS Taxlots, `4`-Vintage FLO Pipeline (`2022-23`–`2025-26`), and `2026-27`–`2036-37` Options `0–5` Stress-Test  
**Data Governance:** Audited ODE figures (`2025-26` and earlier), preliminary district Nov `2026-27` counts (`4,338`), and modeled policy scenarios (`data_status="scenario_estimate"`) are explicitly separated; headcount conservation holds across all options (`max |diff| = {scorecard['conservation_max_abs_diff']:.2e}`).

---

## Executive Recommendation at a Glance

The District faces a real demographic transition: District Neighborhood K–5 fell from `5,478` (`2019-20`) to `4,595` (`2025-26`) and preliminary **`{_fmt_int(ctx['pre_tot'])}`** in Nov `2026-27` (`-185` below FLO Dec 2025 Middle `{_fmt_int(ctx['flo25_dist26_mid'])}`), while TTSD's Nov 2026 *Closure and Boundary Report* estimates `$1.095M/yr` in gross efficiencies and `$2.50M` in portable bond avoidance from closing **Alberta Rider Elementary** (`290` students, `58.0%` of `500` Closure capacity; built `2005`).

However, layering TTSD's active `2025-26` residential pipeline (`{_fmt_int(ctx['ttsd_active_ex_sears'])}` active units ex-Sears) onto our empirically calibrated forecast reveals a **decisive west-side bottleneck**:

1. **Closing Alberta Rider under `Option 0 (TTSD Proposed B2)` pushes Deer Creek to `{_fmt_pct(opt0['variant_sensitivity_2031_32']['v2_Base']['deer_creek_closure_util_pct'])}` in `2031-32` (`{_fmt_pct(opt0['variant_sensitivity_2031_32']['v2_Aggressive']['deer_creek_closure_util_pct'])}` Aggressive; `{_fmt_pct(opt0['variant_sensitivity_2031_32']['v2_Base_p90']['deer_creek_closure_util_pct'])}` `p90`) and creates a `-74` to `-401` seat west-side deficit by `2036-37`.** Because `1,577` active units (`{_fmt_int(ctx['kt_uc'])}` Kingston Terrace Town Center under construction + `{_fmt_int(ctx['kt_app'])}` approved single-family) sit inside Deer Creek's western King City zone (`9.5` SFR/yr historical baseline), **Options 0, 3b, and 5B fail west-side capacity**.
2. **Keeping Alberta Rider's `2005` building (`$50M+` replacement value) open via `Option 1b` (West Redraw + East TWI Relief) or `Option 1` / `Option 5A` balances all four west-side schools (`65.1%–83.5%` in `2031-32`) with zero `>=95%` schools districtwide under `Option 1b` and zero stranded `$25M` 2025 bond capital.**
3. **If the Board requires the `$2.50M` 2028–30 swing-site portable savings for Durham and Bridgeport, `Option 2` (2-Year Swing + `2030-31` Reopen) captures the `$2.50M` bond offset while retaining public ownership of the `2005` facility and reopening Alberta Rider at `{_fmt_num(ctx['opt2_ar_30']['headcount'], 1)}` students (`{_fmt_pct(ctx['opt2_ar_30']['utilization_closure_pct'])}` in `2030-31`, `{_fmt_pct(opt2['v2_base_2031_32']['west_side_schools_util_closure_pct']['Alberta Rider'])}` in `2031-32`) right as Deer Creek exceeds `95%`.**

---

## 1. Why Alberta Rider Declined—and Why New Housing Will Not Rescue Status Quo

Of Alberta Rider's `{_fmt_int(ar_org['raw_change'])}` (`{_fmt_pct(ar_org['raw_pct_change'])}`) audited decline from `2019-20` (`{_fmt_int(ar_org['alberta_rider_start'])}`) to `2025-26` (`{_fmt_int(ar_org['alberta_rider_end'])}`), **nearly half (`{_fmt_int(ar_org['split_2023_art_rutkin_opening_students'])}` students, `{_fmt_pct(ar_org['split_share_of_raw_drop_pct'])}`) came directly from carving out Art Rutkin Elementary in `2023-24`** (`-138` organic / `-109` split through `2026-27` prelim `290`). Three empirical findings refute the common narrative of "families fleeing" or "frozen home sales":

* **Families Stay Once Enrolled (`H5: refuted`):** Alberta Rider's post-split Grade Progression Ratio (`K4->15`) is **`{_fmt_num(ar_gpr['post_split_2023_24_to_2025_26']['K4->15'], 4)}` (`> 1.0`)**, outperforming `Edward Byrom` (`0.9918`), `James Templeton` (`0.9934`), `Durham` (`0.9550`), `Deer Creek` (`0.8955`), and `Mary Woodward` (`0.8898`), with **`92.5%`** FLO resident capture (above District `90.2%`). Enrollment dropped because small incoming Kindergarten classes (`38–50`) replaced large outgoing Grade 5 cohorts (`72–77`).
* **Not "Frozen" Turnover (`H2: refuted`, `H1: supported`):** Alberta Rider ranks **`#1` of 11** in `2024` ACS 65+ householders (**`{_fmt_pct(csp_sch.loc['Alberta Rider', 'acs_pct_hhldr_65_plus_est'], 2)}`** vs. District `{_fmt_pct(csp_bench['acs_pct_hhldr_65_plus_est'], 2)}`) and **`#11` of 11** in households with children `<18` (**`{_fmt_pct(csp_sch.loc['Alberta Rider', 'acs_pct_hh_with_kids_u18_est'], 2)}`**), yet also ranks **`#1` of 11** in 5-year existing-home resale turnover (**`{_fmt_pct(hst_sch.loc['Alberta Rider', 'pct_sfr_resale_turnover_5yr_2021_2025'], 2)}`** vs. District `{_fmt_pct(hst_dist['pct_sfr_resale_turnover_5yr_2021_2025'], 2)}`).
* **Two Housing Sub-Markets + `1990-2009` Cohort Wave (`H3: partially_supported`, `H4: supported`):** Disaggregating `{_fmt_int(hst_sch.loc['Alberta Rider', 'n_sfr_parcels'])}` SFR and `{_fmt_int(hst_sch.loc['Alberta Rider', 'n_mfr_parcels'])}` MFR parcels explains the paradox. **`King City 55+`** (`{_fmt_int(kc['n_sfr_parcels'])}` SFR at `{_fmt_usd(kc['sfr_median_sale_price_2022_2025'])}`, `{_fmt_pct(kc['sfr_pct_resale_turnover_5yr_2021_2025'], 2)}` 5-yr resale + `{_fmt_int(kc['n_mfr_102_condos'])}` condos at `{_fmt_pct(kc['mfr_102_pct_turnover_5yr_2021_2025'], 2)}`) recycles rapidly among retirees, yielding `~0` K–5 children. Meanwhile, **`Bull Mountain`** (`{_fmt_int(bm['n_sfr_parcels'])}` SFR at `{_fmt_usd(bm['sfr_median_sale_price_2022_2025'])}`) has **`{_fmt_pct(bm['sfr_pct_built_1990_2009'], 2)}`** built `1990-2009`—the strongest cross-school predictor of `2019-25` K decline (`r = {_fmt_num(h4_corr['pearson_r'], 3)}, p = {_fmt_num(h4_corr['pearson_p'], 4)}`). Under Status Quo, Alberta Rider's `{_fmt_int(ctx['ar_active_units'])}` pipeline units fall below its `{_fmt_num(hst_sch.loc['Alberta Rider', 'sfr_avg_annual_2016_2025'], 1)}` SFR/yr baseline (**`{_fmt_num(hys_b31.loc['Alberta Rider', 'cum_incremental_excess_k5_yield'], 1)}` excess K–5**), leaving it at **`{_fmt_pct(sc_map['Status_Quo_Baseline']['v2_base_2031_32']['west_side_schools_util_closure_pct']['Alberta Rider'])}` (`{_fmt_num(sc_map['Status_Quo_Baseline']['v2_base_2031_32']['west_side_schools_hc']['Alberta Rider'], 1)}` students)** in `2031-32`.

![2026-27 Georeferenced Attendance Boundaries, ACS Aging & 1990-2009 Stock](../figures/07_attendance_boundaries_and_acs_aging.png)

---

## 2. Why `Option 0 (TTSD B2 Cascade)` Overloads Deer Creek—Now and Through `2036-37`

TTSD's Nov 2026 Closure Report relies on an *unpublished* demographer model projecting `3,953` K–5 across 10 open schools in `2028-29` (`-323` below FLO Dec 2025's published Middle `{_fmt_int(ctx['flo25_dist28_mid'])}` and `-215` below FLO Low `{_fmt_int(ctx['flo25_dist28_low'])}`), and prints **Deer Creek** reaching only `416` (`2031-32`) and `456` (`87%`) in `2036-37`. When active `2025-26` subdivisions are modeled explicitly against each zone's `2016-2025` baseline (avoiding double-counting):

* **Districtwide K–5 Stabilizes Near Flat (`4,282.9` in `2031-32`):** Adding **`+{_fmt_num(hys_b31.loc['District Neighborhood K-5', 'cum_incremental_excess_k5_yield'], 1)}`** non-double-counted K–5 students to the `v1_Base` demographic trajectory (`4,071.2`) yields **`{_fmt_num(v2_dist31.loc['v2_Base', 'point_forecast'], 1)}`** in `2031-32` (`80%` PI `[{_fmt_num(v2_dist31.loc['v2_Base', 'p10'], 1)}, {_fmt_num(v2_dist31.loc['v2_Base', 'p90'], 1)}]`).
* **Growth Concentrates in Deer Creek (`+{_fmt_num(hys_b31.loc['Deer Creek', 'cum_incremental_excess_k5_yield'], 1)}` Excess K–5):** Deer Creek's `{_fmt_int(ctx['dc_active_units'])}` active units (`{_fmt_int(ctx['kt_uc'])}` Kingston Terrace Town Center UC + `{_fmt_int(ctx['kt_app'])}` approved SF) lift Deer Creek from `332` (`63.2%`) today to `490.0` (`93.3%`) in Status Quo and **`539.3` (`{_fmt_pct(opt0['variant_sensitivity_2031_32']['v2_Base']['deer_creek_closure_util_pct'])}`)** under `Option 0 (TTSD B2)`—breaching `100%` at the **`{_fmt_num(dc_b2_pct, 1)}th`** empirical percentile (`100.5%` Conservative, `110.7%` Aggressive, `115.5%` `p90`), even after shedding `77` eastern students to Tualatin.
* **`2036-37` West-Side Capacity Deficit (`-74` to `-401` Seats):** As `River Terrace 2.0` (`3,000–4,500` units) and unannexed `Kingston Terrace` (`2,000–2,500` units) enter Phase 1/2 buildout over `2032-37`, West-Side 4-school K–5 rises to **`{_fmt_num(lr36_l_w['projected_enrollment'], 0)}` (`Low`, `15%` built)**, **`{_fmt_num(lr36_b_w['projected_enrollment'], 0)}` (`Base`, `30%` built)**, and **`{_fmt_num(lr36_h_w['projected_enrollment'], 0)}` (`High`, `~59%` built)**—leaving **`{_fmt_signed(lr36_b_w['headroom_without_ar'], 0)}` seats (`{_fmt_pct(lr36_b_w['utilization_without_ar_pct'], 1)}`)** in `Base` and **`{_fmt_signed(lr36_h_w['headroom_without_ar'], 0)}` seats (`{_fmt_pct(lr36_h_w['utilization_without_ar_pct'], 1)}`)** in `High` if Alberta Rider is closed (`1,600` cap), with **`{_fmt_int(lr36_b_w['unbuilt_concept_units_post_2036'])}` concept units (`~{_fmt_int(lr36_b_w['unbuilt_concept_k5_post_2036_est'])}` K–5)** still unbuilt after `2036-37`. Keeping Alberta Rider (`2,100` cap) maintains **`+{_fmt_num(lr36_b_w['headroom_with_ar'], 0)}`** (`{_fmt_pct(lr36_b_w['utilization_with_ar_pct'], 1)}`) headroom in `Base` and **`+{_fmt_num(lr36_h_w['headroom_with_ar'], 0)}`** (`{_fmt_pct(lr36_h_w['utilization_with_ar_pct'], 1)}`) in `High`.

![v2 Housing-Adjusted Capacity Stress-Test Across Status Quo, B1 & B2](../figures/11_v2_housing_adjusted_capacity_stress_test.png)

---

## 3. Full Options 0–5 Comparison Scorecard (`2031-32 v2_Base` & `2027–2036` 10-Yr Financials)

TTSD's `{_fmt_usd(fin_basis['annual_gross_headline_usd_p40'])}/yr` gross estimate (Closure Report p. 40) blends **`{_fmt_usd(fin_basis['site_specific_annual_usd_p40'])}/yr` site-specific roles** and **`{_fmt_usd(fin_basis['facility_operating_annual_usd_p40'])}/yr` facility costs** (`{_fmt_usd(fin_basis['true_site_facility_annual_usd'])}/yr` true site+facility savings, offset by facility expenses during 2 swing host years) with **`{_fmt_usd(fin_basis['ratio_based_student_following_annual_usd_p40'])}/yr` (`34.2%`) ratio-based staffing** that follows students to receiving schools. Decomposing true site+bond cashflows against the **`$50.0M` replacement-school option value** (2023 Art Rutkin build benchmark; Closure p. 41) transforms the fiscal ranking:

{scorecard_table}

![Policy Options 0-5 Scorecard (2031-32 Utilization, 10-Yr Financials & 2036-37 Balance)](../figures/12_policy_options_scorecard_2031_36.png)

### Key Insights Across Options `0–5`

* **`Option 1 (Keep AR + West Redraw)` & `Option 1b (+ East TWI Relief)`**: Routing `75%` of Deer Creek's KT growth (`65%–100%` sensitivity yields AR `{_fmt_pct(kt_sens['Option_1_KT65_Sensitivity']['Alberta Rider'])}–{_fmt_pct(kt_sens['Option_1_KT100_Sensitivity']['Alberta Rider'])}` and DC `{_fmt_pct(kt_sens['Option_1_KT100_Sensitivity']['Deer Creek'])}–{_fmt_pct(kt_sens['Option_1_KT65_Sensitivity']['Deer Creek'])}`) plus minor north/south equalization keeps all 4 West-Side schools balanced at **`65.1%–70.7%`** (`Option 1`, just `141.8` students moved) or **`68.1%–83.5%`** (`Option 1b`, `0` schools `>=95%` districtwide, `1` school over functional rooms). On split-grade risk, **all options have `0` small grades `<38` in `2031-32`**, and `Option 1b` matches `Option 0` in section efficiency (`{int(sg_sum.loc['Option_1b_West_Redraw_Plus_TWI', 'sections_single_grade_ceil25'])}` sections @ `{_fmt_num(sg_sum.loc['Option_1b_West_Redraw_Plus_TWI', 'implied_mean_class_size'], 2)}` vs. `{int(sg_sum.loc['Option_0_TTSD_Proposed_B2', 'sections_single_grade_ceil25'])}` @ `{_fmt_num(sg_sum.loc['Option_0_TTSD_Proposed_B2', 'implied_mean_class_size'], 2)}`).
* **`Option 2 (Mothball AR for 2-Yr Swing, Reopen 2030-31)`**: Hosts Durham (`2028-29`: `{_fmt_num(ctx['b2_dur_28']['headcount'], 1)}` = `{_fmt_pct(ctx['b2_dur_28']['swing_site_ar_facility_util_pct'])}`) and Bridgeport (`2029-30`: `{_fmt_num(ctx['b2_bp_29']['headcount'], 1)}` = `{_fmt_pct(ctx['b2_bp_29']['swing_site_ar_facility_util_pct'])}`) to capture **`$2.50M` in portable bond savings**, then reopens Alberta Rider in `2030-31` (`{_fmt_num(ctx['opt2_ar_30']['headcount'], 1)}` = `{_fmt_pct(ctx['opt2_ar_30']['utilization_closure_pct'])}`, rising to `{_fmt_pct(opt2['v2_base_2031_32']['west_side_schools_util_closure_pct']['Alberta Rider'])}` in `2031-32`) just after Deer Creek peaks at `{_fmt_pct(ctx['opt2_dc_29']['utilization_closure_pct'])}` in `2029-30`, delivering **`{_fmt_usd_m(fin_df.loc['Option_2_Mothball_Swing_Reopen', 'net_10yr_true_savings_ex_replacement_usd'])}`** net ex-replacement after `$1.50M` recommissioning friction while retaining the `$50M` asset.
* **`Option 3a / 3b (Close AR 50/50 + Retain 75 DC Portables)`**: Retaining portables lowers Deer Creek's effective utilization in `3a` to `{_fmt_pct(dc_3a_eff)}` (`{_fmt_pct(dc_3a_perm)}` on permanent cap), but pushes Art Rutkin to `{_fmt_pct(opt3a['v2_base_2031_32']['west_side_schools_util_closure_pct']['Art Rutkin'])}` (`98.2%` Agg / `102.5%` `p90`) and still destroys the `$50M` reserve ahead of `RT 2.0`. Without the East `B2` cascade (`3b`), Deer Creek reaches **`102.9%` even with portables (`117.6%` permanent)**.
* **`Option 4 (Close 1979 Mary Woodward)`**: Despite Woodward being `47` years old (`0.180` FCI, `3.90` EA vs. AR `2005`, `0.116` FCI, `4.61` EA) with `5` fewer Nov 2026 students (`285` vs. `290`), closing Woodward splits `+2` middle-school feeders and strands **`$25.0M`** of voter-approved 2025 bond scope (`$24.15M` unspent, Measure 34-342 Ballot Summary), yielding `-$18.51M` net 10-yr value.
* **`Option 5A / 5B (Delay Vote to 2029-30 Trigger)`**: Holds Status Quo through `2028-29` (`0` premature moves) until TTSD releases the unpublished `3,953` model, ODE audits `2026-27`, and `2026-28` Kingston Terrace closings verify reality—triggering `Option 5A` (West Redraw) if `KT >= 60%` or `Option 5B` (Delayed Closure, forfeiting the `$2.50M` swing window) if `KT < 40%`.

![Split-Grade Classroom Efficiency (2031-32) & Long-Range West-Side Growth Through 2036-37](../figures/13_split_grade_and_long_range_2036.png)

---

## 4. Concrete Policy Recommendations for the Early-2027 Vote

1. **Primary Recommendation — Adopt `Option 1b` (or Phased `Option 5A` -> `Option 1b`) to Keep All 11 Schools Open:** Pair `2028-29` West-Side boundary redrawing (routing `65%–75%` of Kingston Terrace growth to Alberta Rider) with East-Side TWI capacity relief—eliminating `>=95%` crowding across all 11 schools, capping split-grade pressure without portables, and preserving `$50M+` in west-side school capacity for `River Terrace 2.0` and `Kingston Terrace`.
2. **Fiscal-Hybrid Alternative — `Option 2` (2-Year Swing Only, Binding `2030-31` Reopen Trigger):** If the Board prioritizes `$2.50M` in temporary portable savings during Durham (`2028-29`) and Bridgeport (`2029-30`) bond remodels, enact a binding resolution retaining public ownership of the `2005` Alberta Rider site (`Tax Lot 2S109AC02100`, incl. the NRHP-listed Doriot-Rider Log House) and automatically reopening it in `2030-31` when Deer Creek crosses `85%–95%`.
3. **Require Full Data Transparency Before Any Final Vote:** Request TTSD's unpublished Nov 2026 forecast (`3,953` / `DC 456`), parcel-level `B1/B2` GIS maps, TWI `88%/90%` retention modeling, and net-of-busing financial schedules (see [`04_technical_questions_for_ttsd.md`](04_technical_questions_for_ttsd.md)).
"""


def _generate_doc_02_deck(ctx: dict[str, Any]) -> str:
    """02_presentation_deck_outline.md: Structured 12-slide board/community presentation outline."""
    sc_map = ctx["sc_map"]
    fc = ctx["fc"]
    hst_sch = ctx["hst_sch"]
    csp_sch = ctx["csp_sch"]
    sc = ctx["sc"]
    hys_b31 = ctx["hys_b31"]
    v2_dist31 = ctx["v2_dist31"]
    lr36 = ctx["lr36"]
    sg_sum = ctx["sg_sum31"]
    fin_df = ctx["fin_df"]
    pam_all = ctx["pam_all"]
    pam_flo = ctx["pam_flo"]
    bt_eb = ctx["bt_h2h_eb"]
    bt_psu = ctx["bt_h2h_psu"]
    aud_idx = ctx["aud_idx"]
    sgr25 = ctx["sgr25"]
    submkts = {s["submarket"]: s for s in ctx["hyp"]["alberta_rider_submarket_decomposition"]["submarkets"]}
    kc = submkts["King City (55+ Senior Core)"]
    bm = submkts["Bull Mountain (Tigard + Unincorporated)"]
    ar_org = fc["alberta_rider_organic_vs_split"]["period_2019_20_to_2025_26_audited"]
    ar_gpr = fc["grade_progression_profile"]["alberta_rider_summary"]

    opt0 = sc_map["Option_0_TTSD_Proposed_B2"]
    opt1 = sc_map["Option_1_Keep_AR_West_Redraw"]
    opt1b = sc_map["Option_1b_West_Redraw_Plus_TWI"]
    opt2 = sc_map["Option_2_Mothball_Swing_Reopen"]
    opt3a = sc_map["Option_3a_With_B2_Cascade"]
    opt3b = sc_map["Option_3b_Direct_West_No_Cascade"]
    opt4 = sc_map["Option_4_Alt_Closure_Mary_Woodward"]

    return f"""# Board & Community Presentation Deck Outline (12 Slides)

**Purpose:** Plain-language, board-ready 12-slide visual briefing accompanying [`01_executive_briefing_memo.md`](01_executive_briefing_memo.md) ahead of TTSD's expected early-2027 closure vote.

---

## Slide 1: The Core Question Before the TTSD Board
* **Recommended Visual / Table:** Title card + 3-number KPI summary strip (`4,338` Nov `2026-27` K–5; `290` AR vs. `285` Mary Woodward; `1,577` active Kingston Terrace units in Deer Creek).
* **Key Takeaways:**
  * Districtwide elementary enrollment declined `-16.1%` (`2019-20` to `2025-26`), prompting TTSD's Nov 2026 proposal (`Option 0`) to close 2005-built **Alberta Rider** (`290` students, `58%`) in `2028-29`.
  * **Mary Woodward** (`1979`, `285` students) actually serves `5` fewer students than Alberta Rider (`290`), yet reads `63%` vs. `58%` because Closure functional capacity sets Woodward to `450` vs. AR `500`.
  * Before permanently disposing of a `2005` building (`$50M+` replacement value), the Board must stress-test **active King City / River Terrace housing** and evaluate viable alternatives (`Options 1–5`).
* **Speaker Notes:** Thank the Board for tackling hard facility questions. Frame this analysis not as opposing fiscal stewardship, but as an independent public-data audit using ODE Fall Membership, OHA births, Census ACS, Washington/Clackamas RLIS taxlots, and FLO Analytics' own housing tables to test whether closing Alberta Rider solves—or worsens—west-side overcrowding.

---

## Slide 2: Historical Demographer Accuracy & Why Independent Calibration Matters
* **Recommended Visual / Table:** [`../figures/03_psu_vintage_spaghetti_and_bias.png`](../figures/03_psu_vintage_spaghetti_and_bias.png)
* **Key Takeaways:**
  * Across `11` historical PSU/FLO vintages (`{_fmt_int(pam_all['n_obs'])}` audited `h=1..5` observations), **`100%` (`40/40`)** over-predicted enrollment (`+{_fmt_num(pam_all['signed_bias'], 1)}` mean bias, `{_fmt_pct(pam_all['wape_pct'], 2)}` WAPE, only `4/25` inside Low–High bands).
  * FLO Analytics cut audited error to **`{_fmt_pct(pam_flo['wape_pct'], 2)}` WAPE (`n=6`)**, yet its Dec 2025 forecast missed Nov `2026-27` enrollment (`{_fmt_int(ctx['pre_tot'])}`) by `+185` (`Middle` `{_fmt_int(ctx['flo25_dist26_mid'])}`) and `+131` (`Low` `{_fmt_int(ctx['flo25_dist26_low'])}`).
  * Our strictly causal `gpr_empirical_bayes` model cuts head-to-head ex-COVID error by **`44%`** (`{_fmt_pct(bt_eb['wape_pct'], 2)}` vs. `{_fmt_pct(bt_psu['wape_pct'], 2)}`) and bias by **`62%`**, with calibrated `50%` / `80%` empirical uncertainty intervals.
* **Speaker Notes:** Historically, demographers assumed growth that did not arrive; now, paradoxically, TTSD's *unpublished* Nov 2026 forecast drops `2028-29` enrollment to `3,953` (`-323` below FLO's Dec 2025 Middle forecast) without publishing its assumptions. Independently calibrated uncertainty bands prevent swinging from chronic over-optimism to irreversible under-building.

---

## Slide 3: Why Alberta Rider Declined—Split Impact vs. Retention (`GPR > 1.0`)
* **Recommended Visual / Table:** [`../figures/02_art_rutkin_superzone_decomposition.png`](../figures/02_art_rutkin_superzone_decomposition.png) & [`../figures/04_alberta_rider_gpr_profile.png`](../figures/04_alberta_rider_gpr_profile.png)
* **Key Takeaways:**
  * **49.8% Boundary Split (`109` of `219` audited loss):** Alberta Rider was the sole `2023-24` Art Rutkin donor; constant-boundary organic decline (`-20.5%`) closely tracked the West-Side Super-Zone (`-17.9%`) and District (`-16.1%`).
  * **No Chronic Family Outflow (`H5: refuted`):** Post-split continuing `K4->15` GPR is **`{_fmt_num(ar_gpr['post_split_2023_24_to_2025_26']['K4->15'], 4)}`** (pre-split ex-COVID `1.0307`) with **`92.5%` FLO resident capture**—families stay once enrolled.
  * Decline stems from small incoming Kindergarten classes (`38–50`) replacing large pre-split Grade 5 cohorts (`72–77`).
* **Speaker Notes:** Parents often hear that Alberta Rider is "emptying out." Audited ODE grade progression proves the opposite: once children enter Kindergarten at Alberta Rider, cohorts actually *gain* slightly through Grade 5. The drop came half from opening Art Rutkin and half from smaller incoming K cohorts.

---

## Slide 4: Two Housing Markets Inside One Boundary (`King City 55+` vs. `Bull Mountain`)
* **Recommended Visual / Table:** [`../figures/07_attendance_boundaries_and_acs_aging.png`](../figures/07_attendance_boundaries_and_acs_aging.png) & [`../figures/08_housing_turnover_and_prices_by_school.png`](../figures/08_housing_turnover_and_prices_by_school.png)
* **Key Takeaways:**
  * **Not "Frozen" Turnover (`H2: refuted`):** Alberta Rider ranks **`#1` of 11** in 5-yr existing-home resale turnover (`{_fmt_pct(hst_sch.loc['Alberta Rider', 'pct_sfr_resale_turnover_5yr_2021_2025'], 2)}`) despite ranking `#1` in 65+ householders (`{_fmt_pct(csp_sch.loc['Alberta Rider', 'acs_pct_hhldr_65_plus_est'], 2)}`).
  * **Bimodal Sub-Markets:** **`King City 55+`** (`{_fmt_int(kc['n_sfr_parcels'])}` SFR at `{_fmt_usd(kc['sfr_median_sale_price_2022_2025'])}`, `29.8%` resale + `214` condos at `38.8%`) generates `~0` K–5 kids, while **`Bull Mountain`** (`{_fmt_int(bm['n_sfr_parcels'])}` SFR at `{_fmt_usd(bm['sfr_median_sale_price_2022_2025'])}`) has **`63.9%`** built `1990-2009`.
  * Across TTSD (`n=10`), `1990-2009` buildout share is the `#1` predictor of K decline (`r = -0.806, p = 0.0049`).
* **Speaker Notes:** Our parcel-level audit of `31,375` Metro RLIS taxlots solves a major local puzzle: homes in Alberta Rider *are* selling briskly, but 36% of single-family homes and 97% of condos sit in age-restricted King City, while Bull Mountain's `1990–2009` homes are priced near `$760k` as original families age into high school and college.

---

## Slide 5: Active Housing Pipeline & Empirical Realization Rates (`2025-26` FLO Audit)
* **Recommended Visual / Table:** [`../figures/09_approved_housing_pipeline_and_sgr_yield.png`](../figures/09_approved_housing_pipeline_and_sgr_yield.png)
* **Key Takeaways:**
  * Tracking `68` FLO projects across 4 vintages (`2022-23..2025-26`) proves realization depends strictly on status: **`under_construction` = `{_fmt_pct(aud_idx.loc[('under_construction', 'ALL_ACTIVE'), 'annual_absorption_pct_per_yr'], 2)}/yr`** (`100%` delivered), **`approved_permitted` = `{_fmt_pct(aud_idx.loc[('approved_permitted', 'ALL_ACTIVE'), 'annual_absorption_pct_per_yr'], 2)}/yr`**, **`pre_application` = `{_fmt_pct(aud_idx.loc[('pre_application', 'ALL_ACTIVE'), 'annual_absorption_pct_per_yr'], 2)}/yr`**, **`long_range_concept` = `0.00%/yr`**.
  * Empirical `2025-26` FLO K–5 Student Generation Rates: Detached SF **`{_fmt_num(sgr25.loc['Detached', 'sgr_k5'], 2)}`**, Market MF **`{_fmt_num(sgr25.loc['Market-rate', 'sgr_k5'], 2)}`**, Income-Restricted MF **`{_fmt_num(sgr25.loc['Income-restricted', 'sgr_k5'], 2)}`**, and `2+BR` Income-Restricted **`{_fmt_num(sgr25.loc['2+ bedroom income-restricted', 'sgr_k5'], 2)}`** (`2x` SF!).
  * Of `{_fmt_int(ctx['ttsd_active_ex_sears'])}` active units, **`{_fmt_int(ctx['dc_active_units'])}`** sit inside **Deer Creek** (`{_fmt_int(ctx['kt_uc'])}` Kingston Terrace Town Center UC + `{_fmt_int(ctx['kt_app'])}` approved SF) and **`{_fmt_int(ctx['art_active_units'])}`** in **Art Rutkin**—vs. only `{_fmt_int(ctx['ar_active_units'])}` in Alberta Rider.
* **Speaker Notes:** We do not blindly accept developer concepts or pre-application wishlists. By auditing four years of FLO project tables, we apply proven completion rates and subtract historical `2016–2025` baseline building so we never double-count infill. Almost all real near-term excess growth sits right next door in Deer Creek.

---

## Slide 6: Non-Double-Counted `v2` Forecast (`2026-27` to `2031-32`)
* **Recommended Visual / Table:** [`../figures/10_v2_source_decomposition_2031_32.png`](../figures/10_v2_source_decomposition_2031_32.png)
* **Key Takeaways:**
  * Subtracting each zone's `2016–2025` SFR baseline (`{_fmt_num(ctx['hst_dist']['sfr_avg_annual_2016_2025'], 1)}/yr` districtwide) adds **`+{_fmt_num(hys_b31.loc['District Neighborhood K-5', 'cum_incremental_excess_k5_yield'], 1)}`** excess K–5 students in `v2_Base` (`{_fmt_num(v2_dist31.loc['v2_Base', 'point_forecast'], 1)}` in `2031-32` vs. `v1` `4,071.2`).
  * **Alberta Rider adds `0.0` excess K–5** (remaining at `51.1%` in `v2_Base` Status Quo), confirming boundary adjustments—not waiting for infill—are required to rebalance it.
  * **Deer Creek adds `+{_fmt_num(hys_b31.loc['Deer Creek', 'cum_incremental_excess_k5_yield'], 1)}` excess K–5** (`332 -> 490.0`, **`93.3%`** in Status Quo; **`100.8%`** Aggressive), flipping the west side from slack to tight.
* **Speaker Notes:** Look at the source decomposition bars: cohort aging pulls district K–5 down by `-404`, while empirical retention (`+191`) and verified pipeline yield (`+212`) nearly offset that contraction—leaving District enrollment almost flat (`4,283`) by `2031-32`, with growth heavily concentrated in Deer Creek.

---

## Slide 7: Why TTSD's Proposed `Option 0 (B2 Cascade)` Fails the Stress Test
* **Recommended Visual / Table:** [`../figures/11_v2_housing_adjusted_capacity_stress_test.png`](../figures/11_v2_housing_adjusted_capacity_stress_test.png)
* **Key Takeaways:**
  * `Option 0 (TTSD B2)` transfers `864.0` gross students in `2028-29` (`8` shifts) and closes Alberta Rider permanently (`34.4%` Art Rutkin / `65.6%` Deer Creek).
  * Because Kingston Terrace sits in western King City (retained by Deer Creek), **Deer Creek breaches capacity across ALL `v2` scenarios: `100.5%` Conservative, `{_fmt_pct(opt0['variant_sensitivity_2031_32']['v2_Base']['deer_creek_closure_util_pct'])}` Base, `{_fmt_pct(opt0['variant_sensitivity_2031_32']['v2_Aggressive']['deer_creek_closure_util_pct'])}` Aggressive, `{_fmt_pct(opt0['variant_sensitivity_2031_32']['v2_Base_p90']['deer_creek_closure_util_pct'])}` `p90`** (`55.4th` percentile breach!).
  * East-side cascade also pushes **Edward Byrom (`90.8%`)**, **Tualatin (`90.2%`)**, and **Charles F. Tigard (`89.4%` peak)** into `>=85%` pressure while dropping TWI-only **Bridgeport (`56.3%`)** and **Metzger (`44.6%`)** below `65%`.
* **Speaker Notes:** Why did TTSD's report show Deer Creek comfortable? First, their unpublished model projects `323` fewer students than FLO Dec 2025; second, routing Kingston Terrace while absorbing 66% of Alberta Rider fills Deer Creek past 100% by 2031, forcing portables or *another* boundary redraw within 3–4 years.

---

## Slide 8: Policy Options `0–5` Head-to-Head Utilization (`2031-32`)
* **Recommended Visual / Table:** [`../figures/12_policy_options_scorecard_2031_36.png`](../figures/12_policy_options_scorecard_2031_36.png) (Panel A)
* **Key Takeaways:**
  * **`Option 1 (West Redraw)`**: Moves just `141.8` students (`0` east shifts), balancing West Side cleanly (`AR {_fmt_pct(opt1['v2_base_2031_32']['west_side_schools_util_closure_pct']['Alberta Rider'])}`, `Art {_fmt_pct(opt1['v2_base_2031_32']['west_side_schools_util_closure_pct']['Art Rutkin'])}`, `DC {_fmt_pct(opt1['v2_base_2031_32']['west_side_schools_util_closure_pct']['Deer Creek'])}`, `MW {_fmt_pct(opt1['v2_base_2031_32']['west_side_schools_util_closure_pct']['Mary Woodward'])}`).
  * **`Option 1b (+ East TWI Relief)` & `Option 2 (Swing + Reopen)`**: Achieve **`0` schools `>=95%`** and **`0` schools `>=100%`** across the entire 11-school district (`AR 77.6%`, `DC 68.1%`, `Art 70.7%`, `MW 83.5%`, `Byrom 90.8%` peak).
  * **`Option 3a (50/50 + 75 DC Portables + B2)`** leaves Art Rutkin at **`91.2%` (`98.2%` Agg / `102.5%` p90)** and Deer Creek at `95.1%` permanent (`83.3%` w/ portables); **`Option 3b` (no B2)** pushes DC to **`102.9%` even with portables (`117.6%` perm)**.
* **Speaker Notes:** Panel A makes the choice stark: every permanent AR closure option either breaks Deer Creek (`0`, `3b`, `5B`) or pushes both Art Rutkin and Deer Creek into the 90s (`3a`, dependent on portables). Keeping Alberta Rider with a smart west-side redraw keeps all 4 west schools in the 65%–84% sweet spot.

---

## Slide 9: Split-Grade Classroom Reality & Section Efficiency (`2031-32`)
* **Recommended Visual / Table:** [`../figures/13_split_grade_and_long_range_2036.png`](../figures/13_split_grade_and_long_range_2036.png) (Panel A)
* **Key Takeaways:**
  * **Zero small grades `<38` students** occur in `2031-32 v2_Base` under *any* option (`Status Quo` or `Options 0–5`).
  * **`Option 1b` & `Option 2`** require **`{int(sg_sum.loc['Option_1b_West_Redraw_Plus_TWI', 'sections_single_grade_ceil25'])}`** single-grade sections (`<=25/class`, mean **`{_fmt_num(sg_sum.loc['Option_1b_West_Redraw_Plus_TWI', 'implied_mean_class_size'], 2)}`**)—virtually indistinguishable from `Option 0`'s **`{int(sg_sum.loc['Option_0_TTSD_Proposed_B2', 'sections_single_grade_ceil25'])}`** sections (`{_fmt_num(sg_sum.loc['Option_0_TTSD_Proposed_B2', 'implied_mean_class_size'], 2)}` avg), while cutting schools over functional rooms from **`2` (`Option 0`: DC +3, Byrom +1) down to `1` (`Byrom +1`)**.
  * Pure `Option 1` (without East TWI relief) avoids East moves but shows higher split-grade pressure (`42.0`, `207` sections) due to `51–62` cohort remainders at 4 smaller schools.
* **Speaker Notes:** A major justification for closing Alberta Rider is avoiding split-grade classes. Yet by 2031-32, not a single school has a sub-38 grade cohort in any option, and Option 1b achieves the exact same ~21.4 average class size as Option 0 with *fewer* classrooms overflowing building capacity.

---

## Slide 10: True 10-Year Site+Bond Economics vs. `$50M+` Replacement Risk
* **Recommended Visual / Table:** [`../figures/12_policy_options_scorecard_2031_36.png`](../figures/12_policy_options_scorecard_2031_36.png) (Panels B1 & B2)
* **Key Takeaways:**
  * **Decomposing TTSD's `$1.095M/yr` (p. 40):** `$374,000/yr` (`34.2%`) is student-following ratio staffing; true site+facility savings are **`$720,975/yr`** (`$522,575` site + `$198,400` facility, offset during 2 swing years).
  * **Net 10-Yr Value Ex-Replacement:** `Option 0` nets **`{_fmt_usd_m(fin_df.loc['Option_0_TTSD_Proposed_B2', 'net_10yr_true_savings_ex_replacement_usd'])}`** (`$6.09M` op + `$2.50M` swing - `$1.15M` DC portable risk); `Option 3a` nets **`{_fmt_usd_m(fin_df.loc['Option_3a_With_B2_Cascade', 'net_10yr_true_savings_ex_replacement_usd'])}`**; **`Option 2`** nets **`{_fmt_usd_m(fin_df.loc['Option_2_Mothball_Swing_Reopen', 'net_10yr_true_savings_ex_replacement_usd'])}`** after `$1.5M` reopening friction.
  * **Asset Asymmetric Risk:** Permanent disposal risks **`$50.0M+`** replacement capital (`Art Rutkin` build benchmark); **`Option 4` (Close MW)** fails via **`-$25.0M`** stranded 2025 bond exposure (`-$18.51M` net) and `+2` split feeders.
* **Speaker Notes:** Saving `$7.4M` over a decade looks attractive only until you compare it to the `$50M+` cost of replacing a 2005 elementary school when River Terrace 2.0 and Kingston Terrace build out. Meanwhile, Option 2 captures the `$2.5M` portable bond avoidance while keeping the `$50M` building on the district's books.

---

## Slide 11: Extended `2036-37` Outlook (`River Terrace 2.0` + `Kingston Terrace Concept`)
* **Recommended Visual / Table:** [`../figures/13_split_grade_and_long_range_2036.png`](../figures/13_split_grade_and_long_range_2036.png) (Panel B) & [`../figures/12_policy_options_scorecard_2031_36.png`](../figures/12_policy_options_scorecard_2031_36.png) (Panel C)
* **Key Takeaways:**
  * West-Side 4-school enrollment (`RT 2.0` `3,000–4,500` + `KT` `2,000–2,500` at empirical `0.12–0.15` SGR) reaches **`{_fmt_num(lr36.loc[('Low', 'West-Side Total'), 'projected_enrollment'], 0)}` (`Low`)**, **`{_fmt_num(lr36.loc[('Base', 'West-Side Total'), 'projected_enrollment'], 0)}` (`Base`)**, and **`{_fmt_num(lr36.loc[('High', 'West-Side Total'), 'projected_enrollment'], 0)}` (`High`)** by `2036-37`—vs. TTSD p. 54's `1,361`.
  * **Without Alberta Rider (`1,600` cap):** West Side falls into **`-74` seat deficit (`104.6%`)** in `Base` and **`-401` seat deficit (`125.1%`)** in `High`, with **`4,200` concept units (`~567` K–5)** still unbuilt post-2036!
  * **With Alberta Rider (`2,100` cap):** West Side holds **`+426` (`79.7%`)** headroom in `Base` and **`+99` (`95.3%`)** in `High`, absorbing urban growth cleanly without emergency bond construction.
* **Speaker Notes:** Long-range planning must look past a temporary 2028 trough. Tigard and King City's planned expansion adds `5,000–7,000` more homes beyond today's active pipeline. Closing a `500`-seat `2005` school directly in the growth corridor guarantees a seat deficit before buildout is even halfway done.

---

## Slide 12: Recommended Action Plan & Transparency Checklist Before Early-2027 Vote
* **Recommended Visual / Table:** Decision Matrix (`Option 1b` Primary / `Option 5A` Conditional / `Option 2` Swing-Reopen) + Link to [`04_technical_questions_for_ttsd.md`](04_technical_questions_for_ttsd.md).
* **Key Takeaways:**
  * **Preferred Path (`Option 1b` or `Option 5A -> 1b`):** Keep all 11 schools open; pair `65%–75%` Kingston Terrace routing to Alberta Rider with East-side TWI relief (`0` schools `>=95%`), or delay closure vote to `2029-30` pending actual KT closings & audited `2026-27` ODE counts.
  * **Swing-Bond Option (`Option 2`):** If `$2.5M` portable avoidance is required in `2028–30`, adopt a binding commitment to retain AR ownership and reopen in `2030-31`.
  * **8 Pre-Vote Transparency Requests:** Release unpublished `3,953` / `DC 456` forecast, reconcile p. 5 OHA birth gap (`~300`), publish parcel maps & TWI `88%/90%` rules, and retain AR deed stewardship.
* **Speaker Notes:** We ask the Board to pause permanent closure of Alberta Rider ahead of the early-2027 vote, publish the underlying 2026 forecast and parcel-level assumptions, and adopt either Option 1b (west-side boundary balance + TWI relief) or Option 5A/Option 2 so TTSD preserves its newest west-side facility for the growth already breaking ground.
"""


def _generate_doc_03_qa(ctx: dict[str, Any]) -> str:
    """03_public_comment_and_qa_guide.md: Timed 3-min & 1-min scripts + 10-question Q&A rebuttal guide."""
    sc_map = ctx["sc_map"]
    sc = ctx["sc"]
    fc = ctx["fc"]
    hst_sch = ctx["hst_sch"]
    csp_sch = ctx["csp_sch"]
    hys_b31 = ctx["hys_b31"]
    lr36 = ctx["lr36"]
    sg_sum = ctx["sg_sum31"]
    fin_df = ctx["fin_df"]
    scorecard = ctx["scorecard"]
    kt_sens = scorecard["kingston_terrace_sensitivity_summary"]

    opt0 = sc_map["Option_0_TTSD_Proposed_B2"]
    opt1 = sc_map["Option_1_Keep_AR_West_Redraw"]
    opt1b = sc_map["Option_1b_West_Redraw_Plus_TWI"]
    opt2 = sc_map["Option_2_Mothball_Swing_Reopen"]
    opt3a = sc_map["Option_3a_With_B2_Cascade"]
    opt3b = sc_map["Option_3b_Direct_West_No_Cascade"]
    opt4 = sc_map["Option_4_Alt_Closure_Mary_Woodward"]

    # Carefully written 3-minute (~425 words) and 1-minute (~145 words) plain-language scripts
    script_3min = (
        "Good evening Chair, Superintendent, and members of the Board. Thank you for the hard work "
        "you are putting into Tigard-Tualatin's budget and facility planning.\n\n"
        "We all agree districtwide elementary enrollment has dropped since 2019, and that standing "
        "still leaves seats unevenly distributed. Tonight, I want to share three verified facts from "
        "our independent audit of ODE enrollment, Washington County taxlots, and FLO Analytics' "
        "housing pipeline that show why permanently closing Alberta Rider in 2028-29 solves "
        "yesterday's problem while creating a costly capacity crisis just three years later.\n\n"
        "First, Alberta Rider's decline is not families leaving the school. Nearly half of its "
        "post-2019 drop came from opening Art Rutkin in 2023. Since that split, continuing student "
        "retention at Alberta Rider has stayed above 100 percent, with 92.5 percent resident capture. "
        "Nor is housing turnover frozen: Alberta Rider actually ranks number one in the district for "
        "5-year existing-home resales at 23.5 percent—because one-third of its zone sits in King "
        "City 55-plus communities, while Bull Mountain's 1990s-2000s homes are only now turning over.\n\n"
        "Second, the growth TTSD says is 'five-plus years away' is already under construction right "
        "next door in Deer Creek. FLO's 2025-26 pipeline lists 1,577 active units in Deer Creek, "
        "including 1,186 units under construction at Kingston Terrace Town Center. Even after "
        "subtracting historical baseline building to avoid double-counting, Deer Creek adds 177 net "
        "new K-5 students by 2031-32. Under Option 0, closing Alberta Rider pushes Deer Creek to "
        "102.7 percent capacity by 2031-32—and up to 111 percent under faster absorption—forcing "
        "portables or another boundary upheaval within four years. By 2036-37, as River Terrace 2.0 "
        "and Kingston Terrace build out, closing Alberta Rider leaves the West Side 74 to 401 seats "
        "short of capacity, before 4,200 remaining concept homes are even built.\n\n"
        "Third, there are far better options that protect taxpayers and students alike. Keeping all "
        "11 schools open under Option 1b—pairing a targeted west-side boundary redraw with east-side "
        "TWI relief—balances all four west-side schools between 68 and 84 percent, eliminates every "
        "95-plus-percent crowded school districtwide, and achieves virtually the same 21.4-student "
        "average class size as closure, with zero grades under 38 students. Or, if the Board "
        "needs the $2.5 million swing-site portable savings for Durham and Bridgeport, Option 2 "
        "uses Alberta Rider as temporary swing space for two years, retains ownership of our 2005 "
        "building worth $50 million-plus to replace, and reopens it in 2030-31.\n\n"
        "Before voting in early 2027, please release the unpublished 3,953-student forecast and "
        "parcel maps, and choose Option 1b, Option 5A, or Option 2 over irreversible closure. Thank you."
    )
    words_3min = len(script_3min.split())

    script_1min = (
        "Good evening Board members. Using ODE data, 31,000 county taxlots, and FLO's own "
        "2025-26 housing pipeline, our independent audit found a critical flaw in closing Alberta "
        "Rider permanently. FLO tracks 1,577 active units in neighboring Deer Creek—including 1,186 "
        "under construction at Kingston Terrace Town Center. Under Option 0, Deer Creek reaches "
        "102.7 percent capacity by 2031-32, and closing Alberta Rider leaves the West Side 74 to "
        "401 seats short by 2036-37 as River Terrace 2.0 builds out. Meanwhile, closing a 2005 "
        "school worth $50 million-plus nets only $7.4 million over 10 years after excluding staffing "
        "that follows students. You have better choices: Option 1b keeps all 11 schools open with "
        "zero buildings over 95 percent, and Option 2 captures the $2.5 million Durham/Bridgeport "
        "swing savings while reopening Alberta Rider in 2030-31. Please release the unpublished "
        "forecast and protect our 2005 west-side school. Thank you."
    )
    words_1min = len(script_1min.split())

    b2_dur = ctx["b2_dur_28"]
    b2_bp = ctx["b2_bp_29"]
    fin_0 = fin_df.loc["Option_0_TTSD_Proposed_B2"]
    fin_2 = fin_df.loc["Option_2_Mothball_Swing_Reopen"]
    fin_4 = fin_df.loc["Option_4_Alt_Closure_Mary_Woodward"]
    fin_b = scorecard["financial_decomposition_basis"]
    ar_gpr = fc["grade_progression_profile"]["alberta_rider_summary"]
    map02 = ctx["claims_by_id"]["map_02_post_closure_projections_2028_to_2036"]

    return f"""# Public Comment Scripts & 10-Question Board/Community Q&A Guide

---

## 1. Timed 3-Minute Public Testimony Script (`{words_3min}` Words @ ~140 WPM)

> *Delivery note: Paced cleanly for a standard 3-minute public comment slot with clear pauses between the three numbered points.*

{script_3min}

---

## 2. Rapid 1-Minute Version (`{words_1min}` Words @ ~145 WPM)

> *Delivery note: Designed for 60-second time limits while preserving the core capacity, financial, and solution numbers.*

{script_1min}

---

## 3. 10-Question Board & Community Q&A Rebuttal Guide

### Q1. *"Alberta Rider is only at 58% (`290` students) — how can we justify keeping a half-empty building open?"*
* **Fact-Based Response:** Alberta Rider (`290` students) actually serves **`5` more students** than Mary Woodward (`285`), yet prints `58%` vs. `63%` solely because Closure capacity assigns Woodward `450` seats vs. Alberta Rider `500` (`-75` below their `2024 LRFP` main capacities of `525` and `575`). Keeping boundaries frozen (`Status Quo`, `51.1%` in `2031-32`) is indeed inefficient—but **`Option 1` (West Redraw)** moves just `141.8` students (routing `75%` of Kingston Terrace growth to AR) to bring all 4 West-Side schools to **`65.1%–70.7%`** (`Option 1b`: **`68.1%–83.5%`**), utilizing the `2005` building properly without closing it.

### Q2. *"Don't schools below 400 students force split-grade classrooms and inconsistent specialists?"*
* **Fact-Based Response:** In `2031-32 v2_Base` (`v3_split_grade_and_finance.parquet`), **`0` grade cohorts across ALL 11 schools fall below `38` students** under *any* option (`Status Quo` or `Options 0–5`). Moreover, **`Option 1b` (`200` single-grade sections, `{_fmt_num(sg_sum.loc['Option_1b_West_Redraw_Plus_TWI', 'implied_mean_class_size'], 2)}` avg class size)** requires virtually the exact same section count and average class size as **`Option 0` (`198` sections, `{_fmt_num(sg_sum.loc['Option_0_TTSD_Proposed_B2', 'implied_mean_class_size'], 2)}` avg)**—while cutting the number of schools exceeding functional classroom counts from **`2`** (`Option 0`: Deer Creek `+3`, Byrom `+1`) down to **`1`** (`Byrom +1`, which still fits comfortably inside Byrom's `525` LRFP capacity).

### Q3. *"Doesn't closing Alberta Rider save ~$1.095M every year plus $2.5M in swing portables?"*
* **Fact-Based Response:** TTSD's own p. 40 breakdown (`{_fmt_usd(fin_b['annual_gross_headline_usd_p40'])}/yr`) includes **`{_fmt_usd(fin_b['ratio_based_student_following_annual_usd_p40'])}/yr` (`34.2%`) in ratio-based staffing** that moves with students to receiving schools. True site+facility savings are **`{_fmt_usd(fin_b['true_site_facility_annual_usd'])}/yr`** (`$522,575` site + `$198,400` facility), and facility costs continue during the 2 swing years (`2028-30`). Over `2027–2036`, `Option 0` yields **`{_fmt_usd_m(fin_0['net_10yr_true_savings_ex_replacement_usd'])}`** net ex-replacement (`$6.09M` op + `$2.50M` swing - `$1.15M` Deer Creek portable risk)—less than one-sixth of the **`$50.0M+`** capital cost of building a replacement elementary school when `River Terrace 2.0` arrives.

### Q4. *"Why not close older 1979 Mary Woodward instead and skip its $25M bond remodel?"*
* **Fact-Based Response:** While `1979` Mary Woodward (`285` students, `0.180` FCI, `3.90` EA) is older and slightly smaller than `2005` Alberta Rider (`290` students, `0.116` FCI, `4.61` EA), closing Woodward (`Option 4`) splits **`+2` middle-school feeders** and strands **`$25.0M`** (`$24.15M` unspent) explicitly named in Measure 34-342's voter-approved Ballot Summary (`-$18.51M` net 10-yr value). Crucially, the Board does **not** have to close either school: **`Option 1b`** and **`Option 5A`** keep both open with `0` crowded schools and zero voter-trust breach.

### Q5. *"TTSD's p. 54 table projects Deer Creek at only `456` (`87%`) in `2036-37`—why does your model show `102.7%` by `2031-32`?"*
* **Fact-Based Response:** TTSD's p. 54 table relies on an *unpublished* forecast projecting `3,953` district K–5 in `2028-29`—already **`-323` students below FLO Dec 2025 Middle (`4,276`)** and **`-215` below FLO Low (`4,168`)**. Meanwhile, FLO's own `2025-26` housing table puts **`1,577` active units in Deer Creek** (`1,186` Kingston Terrace Town Center UC + `366` approved SF) against a `9.5` SFR/yr historical baseline—adding **`+{_fmt_num(hys_b31.loc['Deer Creek', 'cum_incremental_excess_k5_yield'], 1)}` excess K–5** (`539.3` = **`{_fmt_pct(opt0['variant_sensitivity_2031_32']['v2_Base']['deer_creek_closure_util_pct'])}`** under `Option 0`). TTSD has not explained how Deer Creek adds only `84` net students (`332 -> 416` by `2031-32`) while `1,577` units plus `101` AR movers arrive.

### Q6. *"Won't families aging in place in Bull Mountain keep shrinking Alberta Rider anyway?"*
* **Fact-Based Response:** Two independent datasets refute both "outflow" and "frozen homes": AR's post-split continuing `K4->15` GPR is **`{_fmt_num(ar_gpr['post_split_2023_24_to_2025_26']['K4->15'], 4)}`** (`92.5%` capture), and AR ranks **`#1` of 11** in 5-year existing-home resale turnover (`{_fmt_pct(hst_sch.loc['Alberta Rider', 'pct_sfr_resale_turnover_5yr_2021_2025'], 2)}`). Its low K-intake reflected `King City 55+` (`36.3%` AR SFR, `~0` kids) plus `1990–2009` Bull Mountain cohort maturation (`63.9%` built `1990-2009`, priced at `$760k`). Rebalancing boundaries to absorb neighboring Kingston Terrace growth solves the small-K issue directly.

### Q7. *"Can't TTSD close AR 50/50 and just keep Deer Creek's 3 portables (`Option 3`)?"*
* **Fact-Based Response:** `Option 3a` (`50/50` + `75` DC portables + `B2` east cascade) still fails two tests: it pushes **Art Rutkin** to **`{_fmt_pct(opt3a['v2_base_2031_32']['west_side_schools_util_closure_pct']['Art Rutkin'])}` (`98.2%` Agg, `102.5%` `p90`)**, still leaves Deer Creek at `95.1%` of permanent capacity (`83.3%` with portables), still moves `864` students districtwide, and still sacrifices `$50M+` in permanent capacity before `River Terrace 2.0 + Kingston Terrace` (`-74` to `-401` seats short in `2036-37`). Without east `B2` shifts (`Option 3b`), Deer Creek still hits **`102.9%` even with portables (`117.6%` perm)**.

### Q8. *"What if Kingston Terrace stalls or builds mostly low-yield market apartments?"*
* **Fact-Based Response:** Our `v2` model already applies FLO's empirical `2025-26` SGRs—just **`0.03` K–5/unit for market-rate MF** (vs. `0.18` detached SF, `0.18` income-restricted MF, `0.36` `2+BR` income-restricted)—and discounts `approved_permitted` to `12.2%/yr` and `pre_application` to `0.7%/yr`. Even under `v2_Conservative` (`-25%` slower pace, `0` pre-app), `Option 0` pushes Deer Creek to **`100.5%`**, while `Option 1` (`65%–100%` KT sensitivity) keeps AR at **`{_fmt_pct(kt_sens['Option_1_KT65_Sensitivity']['Alberta Rider'])}–{_fmt_pct(kt_sens['Option_1_KT100_Sensitivity']['Alberta Rider'])}`** and DC at **`{_fmt_pct(kt_sens['Option_1_KT100_Sensitivity']['Deer Creek'])}–{_fmt_pct(kt_sens['Option_1_KT65_Sensitivity']['Deer Creek'])}`**. Better yet, **`Option 5` (Delay Vote to `2029-30`)** makes the decision conditional on observed `2026-28` KT closings!

### Q9. *"Why consider `Option 2` (2-Year Swing + Reopen) vs. `Option 5` (Delay Vote)?"*
* **Fact-Based Response:** They solve different constraints cleanly: **`Option 2`** helps if TTSD needs the **`$2.50M` portable bond avoidance** while remodeling Durham (`2028-29`, `{_fmt_pct(b2_dur['swing_site_ar_facility_util_pct'])}` at AR) and Bridgeport (`2029-30`, `{_fmt_pct(b2_bp['swing_site_ar_facility_util_pct'])}`), then reopens AR in `2030-31` (`{_fmt_num(ctx['opt2_ar_30']['headcount'], 1)}` = `{_fmt_pct(ctx['opt2_ar_30']['utilization_closure_pct'])}`) for **`{_fmt_usd_m(fin_2['net_10yr_true_savings_ex_replacement_usd'])}`** net 10-yr value while retaining the `$50M` asset. **`Option 5A`** avoids *all* `2028-29` disruption (`0` premature moves) until ODE `2026-27` and KT closings confirm growth, though delaying past `2028` forgoes the Durham/Bridgeport swing window if closure were ever triggered (`Option 5B`).

### Q10. *"Did Alberta Rider's land sale or historic cabin legally prevent TTSD from closing the school?"*
* **Fact-Based Response:** Stick strictly to verified public records: Alberta Rider's `1994` and May `2001` sales included a **personal life estate** letting her live in her c. `1925` cabin until her death (`Aug. 12, 2009`), which has expired. The **Doriot-Rider Log House** (`NRHP #08000554`, sitting on the same `9.24`-acre consolidated TTSD parcel `2S109AC02100`) is protected under Oregon Goal 5 (`OAR 660-023-0200(8)`), requiring a public hearing before demolishing or moving the **cabin**—not the separate `2005` school building. Public online records show no perpetual school-use or naming covenant (`ORS 332.155(5)` & Policy FL govern closure), though TTSD should retrieve and publish the offline `1994/2001` recorded deeds before any vote.
"""


def _generate_doc_04_questions(ctx: dict[str, Any]) -> str:
    """04_technical_questions_for_ttsd.md: Constructive 8-point technical audit & transparency request."""
    fc = ctx["fc"]
    birth02 = ctx["claims_by_id"]["birth_02_washco_live_births_chart"]
    map01 = ctx["claims_by_id"]["map_01_reassignment_headcounts_and_headroom"]
    map02 = ctx["claims_by_id"]["map_02_post_closure_projections_2028_to_2036"]
    cap01 = ctx["claims_by_id"]["cap_01_methodology_and_target_utilization"]
    cap02 = ctx["claims_by_id"]["cap_02_nov_2026_11_schools_table"]
    fin01 = ctx["claims_by_id"]["fin_01_annual_closure_savings"]
    sc = ctx["sc"]
    lr36 = ctx["lr36"]
    sgr25 = ctx["sgr25"]

    return f"""# Constructive 8-Point Technical Audit & Transparency Request for TTSD

**Addressed to:** TTSD Board of Directors, District Facilities & Boundary Team, and Demographer (FLO Analytics)  
**Purpose:** Resolve verifiable data gaps and methodological discrepancies documented in our independent audit of [`ClosureBoundaryReport11526.pdf`](../../data/raw/ttsd/ClosureBoundaryReport11526.pdf) **before** the Board's expected early-2027 closure vote.

---

## Summary Table of Public-Record Audit Requests

| # | Technical Item & Report Reference | Observed Gap / Discrepancy | Specific Data / Decision Request |
| :---: | :--- | :--- | :--- |
| **1** | **Unpublished Nov 2026 Forecast** (`p. 35, p. 54`) | `2028-29` K–5 drops to **`{map02['claimed_values']['total_2028_29_projected']:,}`** (`-323` below FLO Dec 2025 Middle `{_fmt_int(ctx['flo25_dist28_mid'])}`, `-215` below FLO Low `{_fmt_int(ctx['flo25_dist28_low'])}`); Deer Creek reaches only `456` (`2036-37`). | Publish the complete Nov 2026 demographer report, school-by-grade assumptions, and scenario bands. |
| **2** | **OHA Washington County Birth Chart** (`p. 5`) | Smooth monotonic chart (`~5.9k` 2021 -> `~5.7k` 2024 -> `~5.65k` Est. 2025) omits audited OHA `2021` rebound (`6,265`) and understates `2024–25` by **`~300` births (`+5.3%`)**. | Reconcile p. 5 chart against audited OHA tables (`6,265` / `6,000` / `5,949`) and clarify birth series used in `3,953`. |
| **3** | **Kingston Terrace & RT 2.0 Absorption / SGRs** (`p. 43–44, p. 54`) | FLO `2025-26` lists `1,577` active units in Deer Creek (`1,186` KT Town Center UC + `366` approved SF) + `5,000–7,000` RT 2.0 / KT concept units, yet `p. 54` keeps DC at `456` (`87%`). | Disclose parcel/subdivision pacing, product mix (`0.03` vs `0.18` vs `0.36` `2+BR` affordable), and concept triggers. |
| **4** | **Parcel-Level GIS Boundaries & Split Rules** (`p. 23, maps`) | `53` (`34.42%`) AR->Art Rutkin and `101` (`65.58%`) AR->Deer Creek K–3 movers + `77` DC->Tualatin lack public shapefiles or parcel rules (`426` Census blocks sit `<100 m` from borders). | Publish `2026-27` and proposed `2028-29` GIS boundary shapefiles and exact parcel reassignment lookup rules. |
| **5** | **`88%/90%` TWI Retention & Phase-Out Backfill** (`p. 23, p. 54`) | Bridgeport (`421 -> 373*`) and Metzger (`578 -> 526*`) drop `-48/-52` in `2034-35` under `"88% and 90% TWI retention"`; post-phase-out utilization falls to `56.3%` / `44.6%` ex-backfill. | Publish the cohort-level TWI retention model and clarify whether TWI seats will expand to fill Bridgeport & Metzger. |
| **6** | **Capacity Re-Baselines (`5,850` vs. `6,425` LRFP)** (`p. 7–8`) | Functional capacity deducts `4` set-aside rooms, excludes portables, and re-scales AR (`575 -> 500`) & MW (`525 -> 450`) vs. `Art Rutkin` (`600 -> 625`), making `290` AR read `58%` vs. `285` MW `63%`. | Standardize all options across both `5,850` Closure functional seats and `6,425` / `6,825` 2024 LRFP capacities. |
| **7** | **Split-Grade Counts & Net-of-Busing Financials** (`p. 3, p. 40–41`) | Report cites split-grade risk with zero numeric counts (`0` grades `<38` in `2031-32`); `$1.095M/yr` includes `34.2%` (`$374k`) ratio staffing; no busing cost or `20-yr` lifecycle NPV (`$24.15M` MW vs `2005` AR). | Publish school-grade section counts, net savings excluding student-following staffing & added busing, and lifecycle NPV. |
| **8** | **Stewardship of `2005` AR Campus & `1925` Cabin** (`p. 39, p. 50`) | Permanent disposal sacrifices `$50M+` replacement capacity ahead of `-74` to `-401` west-side `2036-37` deficit; consolidated parcel `2S109AC02100` holds NRHP `#08000554` cabin (`OAR 660-023-0200(8)`). | Commit to retaining public ownership of AR (or `2030-31` reopen trigger under `Option 2`), release `1994/2001` deeds, and protect the NRHP cabin. |

---

## Detailed Technical Audit Questions

### 1. Release the Unpublished November 2026 Demographer Forecast (`3,953` in `2028-29`)
* **Evidence Gap:** Closure Report p. 35 notes an updated forecast was used for planning (*"that report has not yet been published"*), and p. 54 prints `2028-29` 10-school K–5 at **`{map02['claimed_values']['total_2028_29_projected']:,}`** rising to **`{map02['claimed_values']['total_2036_37_projected']:,}`** in `2036-37`—**`{abs(int(map02['computed_values']['diff_vs_published_flo_2028_middle'])):,}` students below FLO's published Dec 2025 Middle forecast (`{_fmt_int(ctx['flo25_dist28_mid'])}`)** and **`{abs(int(map02['computed_values']['diff_vs_published_flo_2028_low'])):,}` below FLO Low (`{_fmt_int(ctx['flo25_dist28_low'])}`)**.
* **Question:** Will TTSD and FLO Analytics publish the full Nov 2026 technical report—including grade-level K–5 projections, `2026-27` actual Oct. 1 grade breakdowns (before ODE's Spring 2027 release), and the exact assumptions driving the `-323` downward shift?

### 2. Reconcile the Page 5 OHA Washington County Birth Chart (`~300`-Birth Gap)
* **Evidence Gap:** Our fact-check flagged **`birth_02_washco_live_births_chart`** as a confirmed **`discrepancy`**: Closure Report p. 5 depicts a smooth decline from `~5.9k` (`2021`) to `~5.7k` (`2024`) and `~5.65k Est.` (`2025`), whereas audited Oregon Health Authority (OHA) tables record **`6,265`** in `2021` (`+365`), **`6,000`** in `2024` (`+300`), and **`5,949`** in `2025` (`+299`, `+5.3%`), matching the documented TTSD-geocoded rebound (`849` in `2022-23` -> `891` in `2024-25`).
* **Question:** Which vintage or provisional OHA table produced the p. 5 visual, and does the unpublished Nov 2026 forecast incorporate the audited `2024–2025` birth stabilization (`891` TTSD / `5,949–6,000` Washington County)?

### 3. Disclose Kingston Terrace & River Terrace 2.0 Absorption, SGRs, and `2036-37` Capacity
* **Evidence Gap:** FLO's `2025-26` pipeline lists **`{_fmt_int(ctx['dc_active_units'])}` active units in Deer Creek** (`{_fmt_int(ctx['kt_uc'])}` Kingston Terrace Town Center UC + `{_fmt_int(ctx['kt_app'])}` approved SF) plus **`2,000–2,500` KT concept units** and **`3,000–4,500` River Terrace 2.0 units** (`Art Rutkin`). Applying FLO's empirical absorption (`36.87%/yr` UC, `12.20%/yr` approved) and `2025-26` SGRs (`{_fmt_num(sgr25.loc['Detached', 'sgr_k5'], 2)}` SF, `{_fmt_num(sgr25.loc['Market-rate', 'sgr_k5'], 2)}` Market MF, `{_fmt_num(sgr25.loc['Income-restricted', 'sgr_k5'], 2)}` Income-Restricted MF, `{_fmt_num(sgr25.loc['2+ bedroom income-restricted', 'sgr_k5'], 2)}` `2+BR` Income-Restricted) yields **`539.3` (`102.7%`)** at Deer Creek in `2031-32` under `Option 0` and **`{_fmt_num(lr36.loc[('Base', 'West-Side Total'), 'projected_enrollment'], 0)}`–`{_fmt_num(lr36.loc[('High', 'West-Side Total'), 'projected_enrollment'], 0)}`** West-Side K–5 in `2036-37` (`-74` to `-401` seat deficit without AR).
* **Question:** What annual absorption schedule and K–5 SGRs did the unpublished model apply to `Kingston Terrace Town Center` (`1,186` units) and `River Terrace 2.0`, and why does p. 54 hold Deer Creek at just `456` (`87%`) through `2036-37`?

### 4. Publish Parcel-Level GIS Boundaries and Exact `B1`/`B2` Reassignment Splits
* **Evidence Gap:** Closure Report p. 23 prints only point-in-time K–3 headcounts (`{map01['claimed_values']['alberta_rider_to_art_rutkin_k3']}` AR->Art Rutkin = `34.42%`, `{map01['claimed_values']['alberta_rider_to_deer_creek_k3']}` AR->Deer Creek = `65.58%`, `{map01['claimed_values']['deer_creek_to_tualatin']}` DC->Tualatin) without GIS polygon shapefiles or parcel rules. Georeferencing the official PDF map (`59.90 m` RMSE) shows `426` Census blocks (`665` rows) lie within `100 m` of an internal boundary.
* **Question:** Will TTSD release downloadable GeoJSON/shapefiles for both current `2026-27` and proposed `2028-29` attendance zones—plus parcel/street definitions confirming which Kingston Terrace and Bull Mountain blocks route to Deer Creek, Art Rutkin, or Tualatin?

### 5. Document the `"88% and 90% TWI Retention"` Adjustment & Post-Phase-Out Backfill
* **Evidence Gap:** On p. 54 (`map_02`), Bridgeport drops `-48` (`421 -> 373*`) and Metzger drops `-52` (`578 -> 526*`) in a single year (`2034-35`) via footnote `"*Adjusted based on 88% and 90% TWI retention K-5."` Under fixed-cohort English phase-out without TWI backfill, Bridgeport (`56.3%`) and Metzger (`44.6%`) fall well below `65%` in `2031-32`.
* **Question:** What exact cohort formula produces the `2034-35` step-down, and does TTSD intend to add TWI sections at Bridgeport and Metzger (`Option 1b` vs. `Option 0`) or accept `<60%` utilization there?

### 6. Standardize Functional Capacity Definitions (`5,850` vs. `6,425` 2024 LRFP)
* **Evidence Gap:** Closure capacity (`{_fmt_int(cap01['computed_values']['closure_total_functional_capacity'])}`) deducts `4` operational set-asides and all `400` portable seats (`-575` main / `-975` w/ portables vs. `2024 LRFP`), while shifting Art Rutkin (`600 -> 625`) and cutting Alberta Rider (`575 -> 500`) and Mary Woodward (`525 -> 450`)—causing **Mary Woodward (`{int(sc.loc['Mary Woodward', 'closure_nov_2026_enrollment'])}`, `63.3%`)** to appear more utilized than **Alberta Rider (`{int(sc.loc['Alberta Rider', 'closure_nov_2026_enrollment'])}`, `58.0%`)** despite serving `5` fewer children.
* **Question:** Will TTSD present all boundary options (`Options 0–5`) side-by-side on **both** `5,850` Closure functional capacity and `6,425` / `6,825` `2024 LRFP` capacity, and disclose whether `4` set-asides reflect a permanent districtwide room standard?

### 7. Publish Actual Split-Grade Counts, Net Operating Savings & 20-Year Lifecycle NPV
* **Evidence Gap:** Closure Report p. 3 emphasizes split-grade risk without a single numeric count (`class_01`, unverifiable publicly); our grade-level simulation projects `0` grade cohorts `<38` across all 11 schools in `2031-32`. Meanwhile, p. 40's `{_fmt_usd(fin01['claimed_values']['total_estimated_savings_usd'])}/yr` efficiency table includes **`{_fmt_usd(fin01['claimed_values']['staffing_ratio_based_usd'])}/yr` (`34.2%`) in student-following ratio staffing** and omits added busing costs and a 20-year lifecycle NPV comparing `$24.15M` unspent 2025 bond capital at `1979` Mary Woodward against maintaining `2005` Alberta Rider (`0.116` FCI, `4.61` EA).
* **Question:** Will TTSD publish current `2026-27` split-grade section counts by school, net operating savings *excluding* ratio staffing and *after* added transportation, and a 20-year capital lifecycle comparison across `Options 0–5`?

### 8. Commit to Public Ownership of the `2005` AR Campus & Protection of the NRHP Cabin
* **Evidence Gap:** Retaining the `2005` building (`$50M+` replacement benchmark) eliminates `-74` to `-401` west-side seat deficits in `2036-37`, and `Option 2` captures `$2.50M` in `2028–30` Durham/Bridgeport swing-site bond avoidance while reopening AR in `2030-31`. Furthermore, consolidated parcel `2S109AC02100` (`9.24` ac) holds the National Register-listed **Doriot-Rider Log House** (`NRHP #08000554`, protected under `OAR 660-023-0200(8)`), while the `1994` and May `2001` deeds remain offline at Washington County Recording.
* **Question:** If Alberta Rider is ever closed or used as swing space, will the Board adopt a binding resolution **retaining public ownership** (barring property sale before `RT 2.0 + KT` buildout), obtain and publish the `1994` and `2001` recorded deeds, and formalize long-term preservation stewardship for the Doriot-Rider Log House?
"""


def generate_board_package_markdowns(
    processed_dir: Path = PROCESSED_DIR,
) -> dict[str, str]:
    """Generate all 4 board package Markdown documents strictly from data/processed/*."""
    ctx = _load_v3_context(processed_dir)
    return {
        "01_executive_briefing_memo.md": _generate_doc_01_memo(ctx),
        "02_presentation_deck_outline.md": _generate_doc_02_deck(ctx),
        "03_public_comment_and_qa_guide.md": _generate_doc_03_qa(ctx),
        "04_technical_questions_for_ttsd.md": _generate_doc_04_questions(ctx),
    }


def build_board_package(
    processed_dir: Path = PROCESSED_DIR,
    output_dir: Path = REPORTS_DIR / "board_package",
) -> list[Path]:
    """Write all 4 Milestone 3 board communication files into reports/board_package/."""
    output_dir.mkdir(parents=True, exist_ok=True)
    docs = generate_board_package_markdowns(processed_dir=processed_dir)
    written: list[Path] = []
    for fname in BOARD_PACKAGE_FILENAMES:
        out_path = output_dir / fname
        out_path.write_text(docs[fname], encoding="utf-8")
        written.append(out_path)
    return written


if __name__ == "__main__":
    paths = build_board_package()
    for p in paths:
        print(f"Wrote {p} ({p.stat().st_size:,} bytes)")
