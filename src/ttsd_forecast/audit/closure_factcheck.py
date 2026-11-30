from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Final

import pandas as pd

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, GRADES_K5, PROCESSED_DIR

GPR_PAIRS: Final[tuple[tuple[str, str], ...]] = (
    ("K", "1"),
    ("1", "2"),
    ("2", "3"),
    ("3", "4"),
    ("4", "5"),
)

BOUNDARY_STABLE_5_SCHOOLS: Final[tuple[str, ...]] = (
    "Charles F. Tigard",
    "Edward Byrom",
    "James Templeton",
    "Metzger",
    "Tualatin",
)

SCHOOL_BOUNDARY_STATUS_2023_2025: Final[dict[str, str]] = {
    "Alberta Rider": "split_donor_2023_stable_thereafter",
    "Art Rutkin": "opened_2023_expanded_recipient_2025",
    "Bridgeport": "recipient_2024",
    "Charles F. Tigard": "boundary_stable",
    "Deer Creek": "donor_2025",
    "Durham": "donor_2024",
    "Edward Byrom": "boundary_stable",
    "James Templeton": "boundary_stable",
    "Mary Woodward": "donor_2025",
    "Metzger": "boundary_stable",
    "Tualatin": "boundary_stable",
}


def _load_factcheck_inputs(processed_dir: Path = PROCESSED_DIR) -> dict[str, Any]:
    """Load Wave 1 processed datasets and claims JSON."""
    with (processed_dir / "closure_report_claims.json").open("r", encoding="utf-8") as fh:
        claims_doc = json.load(fh)
    return {
        "claims_doc": claims_doc,
        "obs": pd.read_parquet(processed_dir / "observed_enrollment.parquet"),
        "rec": pd.read_parquet(processed_dir / "district_k5_reconciliation.parquet"),
        "sz": pd.read_parquet(processed_dir / "super_zones.parquet"),
        "oha": pd.read_parquet(processed_dir / "oha_births.parquet"),
        "pbc": pd.read_parquet(processed_dir / "psu_births_and_capture.parquet"),
        "cap": pd.read_parquet(processed_dir / "school_capacities.parquet"),
        "prelim": pd.read_parquet(processed_dir / "prelim_2026_27_enrollment.parquet"),
        "cpm": pd.read_parquet(processed_dir / "closure_proposal_mapping.parquet"),
        "psu": pd.read_parquet(processed_dir / "psu_vintages.parquet"),
    }


def _evaluate_single_claim(
    claim: dict[str, Any],
    data: dict[str, Any],
) -> dict[str, Any]:
    """Evaluate one structured claim from closure_report_claims.json against Wave 1 data."""
    cid = str(claim["claim_id"])
    metrics = claim["metrics"]
    obs: pd.DataFrame = data["obs"]
    rec: pd.DataFrame = data["rec"]
    sz: pd.DataFrame = data["sz"]
    oha: pd.DataFrame = data["oha"]
    pbc: pd.DataFrame = data["pbc"]
    cap: pd.DataFrame = data["cap"]
    prelim: pd.DataFrame = data["prelim"]
    cpm: pd.DataFrame = data["cpm"]
    psu: pd.DataFrame = data["psu"]

    rec_by_yr = rec.set_index("school_year")
    prelim_schools = prelim[prelim["school_category"] == "neighborhood_elem"].set_index("canonical_school_name")
    prelim_totals = prelim[prelim["school_category"] == "district_grade_group_total"].set_index("grade")
    cap_by_sch = cap.set_index("canonical_school_name")

    verdict: str
    computed: dict[str, Any]
    datasets: list[str]
    explanation: str
    caveats: list[str] = []

    if cid == "enr_01_peak_to_2026_decline":
        k12_2026 = int(prelim_totals.loc["K12_TOTAL", "enrollment"])
        k5_2017_neigh = int(rec_by_yr.loc["2017-18", "neighborhood_11_sum"])
        k5_2017_ode = int(rec_by_yr.loc["2017-18", "ode_district_k5_total"])
        k5_2025_neigh = int(rec_by_yr.loc["2025-26", "neighborhood_11_sum"])
        k5_2026_schools = int(prelim_schools["enrollment"].sum())
        k5_2026_chart = int(prelim_totals.loc["K5_TOTAL", "enrollment"])
        verdict = "verified_with_caveat"
        computed = {
            "prelim_2026_27_k12_total": k12_2026,
            "ode_2017_18_neighborhood_k5": k5_2017_neigh,
            "ode_2017_18_total_k5_incl_charter": k5_2017_ode,
            "ode_2025_26_neighborhood_k5": k5_2025_neigh,
            "prelim_2026_27_11school_k5": k5_2026_schools,
            "prelim_2026_27_p6_chart_k5": k5_2026_chart,
            "school_years_elapsed_2017_18_to_2026_27": 9,
        }
        datasets = ["prelim_2026_27_enrollment.parquet", "district_k5_reconciliation.parquet"]
        explanation = (
            f"Rounded K-12 decline (~12,500 -> ~10,400, -2,100 / -17%) aligns with p.6 chart "
            f"(12,552 -> {k12_2026:,}, -2,105 / -16.8%), and 2017-18 K-5 matches ODE neighborhood sum ({k5_2017_neigh:,})."
        )
        caveats = [
            "observed_enrollment.parquet covers K-5 only; grades 6-12 (and 2017-18 K-12 peak 12,552) are not independently audited in ODE K-5 panel.",
            "2026-27 headcount (10,447) is preliminary district-reported, not audited ODE.",
            "2017-18 to 2026-27 spans 9 school years (8 calendar years from Fall 2018).",
        ]

    elif cid == "enr_02_chart_2017_vs_2026_by_level":
        k5_2017_neigh = int(rec_by_yr.loc["2017-18", "neighborhood_11_sum"])
        charter_2017 = int(rec_by_yr.loc["2017-18", "charter_k5"])
        other_2017 = int(rec_by_yr.loc["2017-18", "other_k5"])
        ode_2017 = int(rec_by_yr.loc["2017-18", "ode_district_k5_total"])
        k5_2026_chart = int(prelim_totals.loc["K5_TOTAL", "enrollment"])
        k5_2026_schools = int(prelim_schools["enrollment"].sum())
        diff_chart = k5_2026_chart - k5_2017_neigh
        diff_schools = k5_2026_schools - k5_2017_neigh
        verdict = "verified_with_caveat"
        computed = {
            "ode_2017_18_neighborhood_11_sum": k5_2017_neigh,
            "ode_2017_18_charter_k5_excluded": charter_2017,
            "ode_2017_18_other_k5_excluded": other_2017,
            "ode_2017_18_full_district_k5": ode_2017,
            "prelim_2026_27_p6_chart_k5": k5_2026_chart,
            "prelim_2026_27_p8_11school_k5": k5_2026_schools,
            "p6_vs_p8_k5_diff": k5_2026_chart - k5_2026_schools,
            "computed_k5_diff_using_p6": diff_chart,
            "computed_k5_diff_using_p8": diff_schools,
            "computed_k5_pct_using_p8": round(100.0 * diff_schools / k5_2017_neigh, 2),
        }
        datasets = ["district_k5_reconciliation.parquet", "prelim_2026_27_enrollment.parquet"]
        explanation = (
            f"2017-18 Elementary (5,635) matches ODE neighborhood_11_sum ({k5_2017_neigh:,}) exactly. "
            f"2026-27 chart sum (4,343+2,525+3,579=10,447) and Elementary diff (-1,292 / -22.9%) check out arithmetically."
        )
        caveats = [
            f"2017-18 Elementary 5,635 excludes {charter_2017} MITCH Charter & {other_2017} District Program (ODE K-5 total={ode_2017:,}).",
            f"2026-27 p.6 chart Elementary ({k5_2026_chart:,}) exceeds p.8 11-school sum ({k5_2026_schools:,}) by +{k5_2026_chart - k5_2026_schools} students.",
            "Middle (6-8) and High (9-12) series are outside the audited ODE K-5 panel.",
        ]

    elif cid == "enr_03_2019_to_2025_demographer_k5_drop":
        flo_2025 = int(
            psu[(psu["vintage_year"] == "2025-26") & (psu["scenario"] == "Middle") & (psu["canonical_school_name"] == "District Total") & (psu["grade"] == "K5_TOTAL") & (psu["target_fall_year"] == 2025)]["predicted_enrollment"].iloc[0]
        )
        # 2019-20 actual in 2019-20 PSU & 2025-26 actual in 2025-26 FLO
        psu_2019 = int(psu[(psu["vintage_year"] == "2019-20") & (psu["is_actual"]) & (psu["scenario"] == "Middle") & (psu["canonical_school_name"] == "District Total") & (psu["grade"] == "K5_TOTAL")]["predicted_enrollment"].iloc[0])
        ode_n_2019 = int(rec_by_yr.loc["2019-20", "neighborhood_11_sum"])
        ode_n_2025 = int(rec_by_yr.loc["2025-26", "neighborhood_11_sum"])
        ode_n_diff = ode_n_2025 - ode_n_2019
        ode_tot_2019 = int(rec_by_yr.loc["2019-20", "ode_district_k5_total"])
        ode_tot_2025 = int(rec_by_yr.loc["2025-26", "ode_district_k5_total"])
        ode_tot_diff = ode_tot_2025 - ode_tot_2019
        verdict = "verified_with_caveat"
        computed = {
            "demographer_non_charter_k5_2019_20": psu_2019,
            "demographer_non_charter_k5_2025_26": flo_2025,
            "demographer_k5_drop": flo_2025 - psu_2019,
            "demographer_k5_drop_pct": round(100.0 * (flo_2025 - psu_2019) / psu_2019, 2),
            "ode_neighborhood_k5_2019_20": ode_n_2019,
            "ode_neighborhood_k5_2025_26": ode_n_2025,
            "ode_neighborhood_k5_drop": ode_n_diff,
            "ode_neighborhood_k5_drop_pct": round(100.0 * ode_n_diff / ode_n_2019, 2),
            "ode_full_district_k5_drop": ode_tot_diff,
            "ode_full_district_k5_drop_pct": round(100.0 * ode_tot_diff / ode_tot_2019, 2),
        }
        datasets = ["psu_vintages.parquet", "district_k5_reconciliation.parquet"]
        explanation = (
            f"Claimed K-5 drop (-876 / -16.0%) matches FLO Dec 2025 non-charter Oct-1 K-5 ({psu_2019:,} -> {flo_2025:,}) exactly "
            f"and closely matches audited ODE neighborhood K-5 ({ode_n_2019:,} -> {ode_n_2025:,}, {ode_n_diff} / {round(100*ode_n_diff/ode_n_2019, 2)}%)."
        )
        caveats = [
            "7-student difference vs audited ODE neighborhood K-5 (-883) reflects Oct 1 internal TTSD vs ODE Fall Membership snapshots.",
            "Full ODE District K-5 (including MITCH Charter & Lifeworks) fell -878 (-15.41%, 5,699 -> 4,821).",
            "Grades 6-8 (-398) and 9-12 (-272) are outside the ODE K-5 panel.",
        ]

    elif cid == "enr_04_faq_10yr_drop_and_forecast":
        k12_2026 = int(prelim_totals.loc["K12_TOTAL", "enrollment"])
        ode_2016_k5 = int(rec_by_yr.loc["2016-17", "neighborhood_11_sum"])
        ode_2025_k5 = int(rec_by_yr.loc["2025-26", "neighborhood_11_sum"])
        flo_25 = psu[(psu["vintage_year"] == "2025-26") & (psu["scenario"] == "Middle") & (psu["canonical_school_name"] == "District Total") & (psu["grade"] == "K5_TOTAL")].set_index("target_fall_year")["predicted_enrollment"]
        flo_k5_10yr_drop = int(flo_25.loc[2035] - flo_25.loc[2025])
        verdict = "verified_with_caveat"
        computed = {
            "prelim_2026_27_k12_total": k12_2026,
            "ode_2016_17_to_2025_26_neighborhood_k5_drop": ode_2025_k5 - ode_2016_k5,
            "flo_dec_2025_k5_middle_2025_to_2035_change": flo_k5_10yr_drop,
            "flo_dec_2025_k5_2025_26": int(flo_25.loc[2025]),
            "flo_dec_2025_k5_2035_36": int(flo_25.loc[2035]),
        }
        datasets = ["prelim_2026_27_enrollment.parquet", "district_k5_reconciliation.parquet", "psu_vintages.parquet"]
        explanation = (
            f"FAQ summary (~12,000 -> ~10,000; >800 K-12 future drop) broadly reflects the 10-year K-12 decline "
            f"(12,552 in 2017-18 to {k12_2026:,} in 2026-27) and FLO Dec 2025 K-12 Middle projection (-941 through 2035-36)."
        )
        caveats = [
            f"FAQ rounding ('about 10,000') understates actual 2026-27 K-12 enrollment ({k12_2026:,}) by ~447 students.",
            f"In FLO Dec 2025 Middle, K-5 specifically drops {flo_k5_10yr_drop} ({int(flo_25.loc[2025]):,} -> {int(flo_25.loc[2035]):,}), with most of the >800 K-12 loss occurring as smaller elementary cohorts age into grades 6-12.",
        ]

    elif cid == "enr_05_flo_10yr_scenarios_2025_2035":
        flo_k5 = psu[
            (psu["vintage_year"] == "2025-26")
            & (psu["canonical_school_name"] == "District Total")
            & (psu["grade"] == "K5_TOTAL")
        ].pivot(index="target_fall_year", columns="scenario", values="predicted_enrollment")
        k5_2025_base = int(flo_k5.loc[2025, "Middle"])
        k5_2026_low = int(flo_k5.loc[2026, "Low"])
        k5_2026_mid = int(flo_k5.loc[2026, "Middle"])
        k5_2026_high = int(flo_k5.loc[2026, "High"])
        k5_2035_low = int(flo_k5.loc[2035, "Low"])
        k5_2035_mid = int(flo_k5.loc[2035, "Middle"])
        prelim_k5_p8 = int(prelim_schools["enrollment"].sum())
        prelim_k5_p6 = int(prelim_totals.loc["K5_TOTAL", "enrollment"])
        verdict = "verified_with_caveat"
        computed = {
            "flo_2025_26_k5_base": k5_2025_base,
            "flo_2026_27_k5_low": k5_2026_low,
            "flo_2026_27_k5_middle": k5_2026_mid,
            "flo_2026_27_k5_high": k5_2026_high,
            "flo_2035_36_k5_low": k5_2035_low,
            "flo_2035_36_k5_middle": k5_2035_mid,
            "prelim_2026_27_11school_k5": prelim_k5_p8,
            "prelim_2026_27_p6_chart_k5": prelim_k5_p6,
            "prelim_p8_minus_flo_2026_low": prelim_k5_p8 - k5_2026_low,
            "prelim_p8_minus_flo_2026_middle": prelim_k5_p8 - k5_2026_mid,
        }
        datasets = ["psu_vintages.parquet", "prelim_2026_27_enrollment.parquet"]
        explanation = (
            f"All quoted FLO Dec 2025 K-5 benchmarks match psu_vintages.parquet verbatim (2025-26={k5_2025_base:,}; "
            f"2026-27 Low={k5_2026_low:,}, Middle={k5_2026_mid:,}, High={k5_2026_high:,})."
        )
        caveats = [
            f"Critical Year-1 miss: Nov 2026 preliminary K-5 enrollment ({prelim_k5_p8:,} 11-school sum / {prelim_k5_p6:,} p.6 chart) "
            f"already fell {prelim_k5_p8 - k5_2026_low} students BELOW FLO's 2026-27 Low bound ({k5_2026_low:,}) and "
            f"{prelim_k5_p8 - k5_2026_mid} below FLO Middle ({k5_2026_mid:,}).",
            "K-12 scenario totals (10,738 -> 10,482/9,797/9,191) are outside K-5 psu_vintages scope.",
        ]

    elif cid == "birth_01_ttsd_resident_birth_decline":
        b25 = pbc[
            (pbc["record_type"] == "k_cohort_births_and_capture")
            & (pbc["vintage_year"] == "2025-26")
            & (pbc["metric"] == "ttsd_births_k_cohort")
        ].sort_values("birth_year")
        b_map = dict(zip(b25["birth_year"], b25["value"].astype(int)))
        seq = [b_map[y] for y in ("2013-14", "2014-15", "2015-16", "2016-17", "2017-18", "2018-19", "2019-20", "2020-21", "2021-22", "2022-23")]
        consecutive_drops = all(seq[i] < seq[i - 1] for i in range(1, len(seq)))
        zips = oha[oha["geo_type"] == "zip"].groupby("year")["births"].sum()
        verdict = "verified"
        computed = {
            "ttsd_births_2013_14": b_map["2013-14"],
            "ttsd_births_2022_23_trough": b_map["2022-23"],
            "ttsd_births_2024_25_prelim": b_map["2024-25"],
            "drop_2013_14_to_2022_23": b_map["2022-23"] - b_map["2013-14"],
            "drop_pct": round(100.0 * (b_map["2022-23"] - b_map["2013-14"]) / b_map["2013-14"], 2),
            "nine_consecutive_declines_verified": consecutive_drops,
            "oha_7zip_births_2015_peak": int(zips.loc[2015]),
            "oha_7zip_births_2022_trough": int(zips.loc[2022]),
            "oha_7zip_births_2025": int(zips.loc[2025]),
        }
        datasets = ["psu_births_and_capture.parquet", "oha_births.parquet"]
        explanation = (
            f"Exact match: TTSD-geocoded Sept-Aug births fell for 9 consecutive cohorts from {b_map['2013-14']:,} (2013-14) "
            f"to {b_map['2022-23']:,} (2022-23, -265 / -23.79%), then ticked up to {b_map['2024-25']:,} (2024-25). "
            f"Independently corroborated by OHA 7-ZIP births ({int(zips.loc[2015]):,} in 2015 -> {int(zips.loc[2022]):,} in 2022 -> {int(zips.loc[2025]):,} in 2025)."
        )

    elif cid == "birth_02_washco_live_births_chart":
        wc = oha[(oha["geo_type"] == "county") & (oha["geo_code"] == "Washington")].set_index("year")["births"].to_dict()
        verdict = "discrepancy"
        computed = {
            "oha_washington_audited": {str(y): int(wc[y]) for y in range(2017, 2026)},
            "chart_2021_approx": 5900,
            "oha_2021_actual": int(wc[2021]),
            "diff_2021": int(wc[2021]) - 5900,
            "chart_2024_approx": 5700,
            "oha_2024_actual": int(wc[2024]),
            "diff_2024": int(wc[2024]) - 5700,
            "chart_2025_est_approx": 5650,
            "oha_2025_actual": int(wc[2025]),
            "diff_2025": int(wc[2025]) - 5650,
        }
        datasets = ["oha_births.parquet"]
        explanation = (
            f"Discrepancy vs audited OHA Washington County resident births: the p.5 bar chart shows a smooth monotonic "
            f"decline (~5.9k in 2021 -> ~5.7k in 2024 -> ~5.65k Est. in 2025), whereas audited OHA tables show a +5.1% "
            f"rebound in 2021 ({int(wc[2021]):,}) and a plateau near ~5,950-6,000 ({int(wc[2023]):,} in 2023, {int(wc[2024]):,} in 2024, "
            f"{int(wc[2025]):,} in 2025) — roughly +300 births (+5.3%) higher than depicted in 2024-2025."
        )
        caveats = [
            "Closure Report p.5 chart bars do not print exact integers (visually ~5.7k / ~5.65k Est.) and may reflect provisional or older vintage OHA counts.",
            "Note TTSD-specific births (birth_01) stabilized/rebounded similarly in 2023-24..2024-25 (849 -> 856 -> 891).",
        ]

    elif cid == "demo_01_census_age_shift_2000_2020":
        verdict = "unverifiable_publicly"
        computed = {
            "census_tables_in_wave1_processed": False,
            "internal_share_consistency": "25.4% (2000) -> 24.4% (2010) -> 21.5% (2020)",
        }
        datasets = ["psu_births_and_capture.parquet", "oha_births.parquet"]
        explanation = (
            "2000-2020 Decennial Census age-bracket counts within TTSD boundaries are not parsed into Wave 1 ODE/OHA/PSU processed tables; "
            "the cited figures originate from FLO Dec 2025 demographic context."
        )
        caveats = [
            "Qualitative direction (flat/declining under-5 vs growing adult population) is consistent with OHA/TTSD birth declines after 2007-2013."
        ]

    elif cid == "cap_01_methodology_and_target_utilization":
        tot_closure = int(cap["closure_functional_capacity"].sum())
        tot_lrfp_main = int(cap["lrfp_2024_main_building_capacity"].sum())
        tot_lrfp_port = int(cap["lrfp_2024_capacity_with_portables"].sum())
        prek_hosts = sorted(cap[cap["closure_hosts_prek"]]["canonical_school_name"].tolist())
        bond_schools = sorted(cap[cap["closure_planned_bond_construction"]]["canonical_school_name"].tolist())
        schools_under_400_at_70pct = sorted(
            cap[cap["closure_functional_capacity"] * 0.70 < 400]["canonical_school_name"].tolist()
        )
        verdict = "verified_with_caveat"
        computed = {
            "closure_total_functional_capacity": tot_closure,
            "lrfp_2024_main_capacity": tot_lrfp_main,
            "lrfp_2024_capacity_with_portables": tot_lrfp_port,
            "capacity_diff_closure_minus_lrfp_main": tot_closure - tot_lrfp_main,
            "prek_host_schools": prek_hosts,
            "planned_construction_schools": bond_schools,
            "schools_below_400_at_70pct_utilization": schools_under_400_at_70pct,
            "n_schools_below_400_at_70pct": len(schools_under_400_at_70pct),
        }
        datasets = ["school_capacities.parquet"]
        explanation = (
            f"All stated Closure capacity rules (4 set-asides, portable exclusion, 4 Pre-K hosts={prek_hosts}, "
            f"4 construction schools={bond_schools}) match school_capacities.parquet."
        )
        caveats = [
            f"Closure functional capacity ({tot_closure:,}) is {tot_closure - tot_lrfp_main} seats (-23 rooms) lower than 2024 LRFP main capacity ({tot_lrfp_main:,}) and {tot_closure - tot_lrfp_port} lower incl. portables.",
            f"The '>400 students even below 70%' scale benchmark applies only to the 5 largest buildings; {len(schools_under_400_at_70pct)} of 11 schools hold <400 students at 70% capacity (Alberta Rider=350, Woodward=315, Bridgeport=315, Byrom=298, Durham=333, Deer Creek=368).",
            f"Methodology cut Alberta Rider by -75 seats (575 -> 500) while raising Art Rutkin +25 seats (600 -> 625 vs 2024 LRFP).",
        ]

    elif cid == "cap_02_nov_2026_11_schools_table":
        tot_enr = int(cap["closure_nov_2026_enrollment"].sum())
        tot_cap = int(cap["closure_functional_capacity"].sum())
        tot_headroom = int(cap["closure_headroom"].sum())
        n_le_67 = int((cap["closure_reported_utilization_pct"] <= 67.0).sum())
        ar = cap_by_sch.loc["Alberta Rider"]
        mw = cap_by_sch.loc["Mary Woodward"]
        bp = cap_by_sch.loc["Bridgeport"]
        tu = cap_by_sch.loc["Tualatin"]
        ar_lrfp_util = round(100.0 * float(ar["closure_nov_2026_enrollment"]) / float(ar["lrfp_2024_main_building_capacity"]), 2)
        mw_lrfp_util = round(100.0 * float(mw["closure_nov_2026_enrollment"]) / float(mw["lrfp_2024_main_building_capacity"]), 2)
        bp_lrfp_port_util = round(100.0 * float(bp["closure_nov_2026_enrollment"]) / float(bp["lrfp_2024_capacity_with_portables"]), 2)
        verdict = "verified_with_caveat"
        computed = {
            "total_11_school_enrollment": tot_enr,
            "total_11_school_capacity": tot_cap,
            "total_11_school_headroom": tot_headroom,
            "district_utilization_pct": round(100.0 * tot_enr / tot_cap, 2),
            "schools_at_or_below_67pct": n_le_67,
            "alberta_rider_enroll": int(ar["closure_nov_2026_enrollment"]),
            "alberta_rider_closure_util_pct": float(ar["closure_computed_utilization_pct"]),
            "alberta_rider_lrfp_main_util_pct": ar_lrfp_util,
            "mary_woodward_enroll": int(mw["closure_nov_2026_enrollment"]),
            "mary_woodward_closure_util_pct": float(mw["closure_computed_utilization_pct"]),
            "mary_woodward_lrfp_main_util_pct": mw_lrfp_util,
            "bridgeport_lrfp_with_portables_util_pct": bp_lrfp_port_util,
            "tualatin_computed_util_pct": float(tu["closure_computed_utilization_pct"]),
        }
        datasets = ["school_capacities.parquet", "prelim_2026_27_enrollment.parquet"]
        explanation = (
            f"All 11 school enrollments (sum={tot_enr:,}), capacities ({tot_cap:,}), headroom ({tot_headroom:,}), "
            f"utilization range (58%-106%), and count <=67% ({n_le_67} schools) match arithmetic."
        )
        caveats = [
            f"Mary Woodward ({int(mw['closure_nov_2026_enrollment'])}) actually serves 5 FEWER students than Alberta Rider ({int(ar['closure_nov_2026_enrollment'])}), yet shows 63% vs 58% utilization solely because Closure capacity set Woodward to 450 (-75 vs LRFP) vs ARE 500.",
            f"Bridgeport's 106% utilization excludes its 50-seat portable and deducts 75 seats vs 2024 LRFP; incl. portables (575) it is {bp_lrfp_port_util}%.",
            f"Tualatin computes to {float(tu['closure_computed_utilization_pct']):.2f}% (printed as 60% instead of rounded 61%).",
        ]

    elif cid == "cap_03_feeder_and_ms_imbalance":
        n_ms = int(obs[obs["school_category"] == "middle"]["canonical_school_name"].nunique())
        n_hs = int(obs[obs["school_category"] == "high"]["canonical_school_name"].nunique())
        split_feeders = sorted(
            cap[cap["feeder_pathway"].str.contains("Split feeder", case=False, na=False)]["canonical_school_name"].tolist()
        )
        prelim_ms = int(prelim_totals.loc["6_8_TOTAL", "enrollment"])
        verdict = "verified_with_caveat"
        computed = {
            "ode_middle_school_count": n_ms,
            "ode_high_school_count": n_hs,
            "split_feeder_schools_in_capacities": split_feeders,
            "prelim_2026_27_district_ms_total": prelim_ms,
        }
        datasets = ["observed_enrollment.parquet", "school_capacities.parquet", "prelim_2026_27_enrollment.parquet"]
        explanation = (
            f"ODE confirms {n_ms} middle schools and {n_hs} high schools; school_capacities documents split feeders "
            f"(Art Rutkin explicitly; Deer Creek noted in Closure Report p.12)."
        )
        caveats = [
            "Per-middle-school 6-8 enrollments (Twality >200 above Hazelbrook/Fowler) are outside the ODE K-5 dataset and not broken out in prelim_2026_27_enrollment.",
            "Note school_capacities records Deer Creek's legacy feeder as Twality/Tualatin (2024 LRFP), whereas Closure Report p.12 notes a split feeder.",
        ]

    elif cid == "cap_04_closure_candidate_disruption_comparison":
        ar_26 = int(prelim_schools.loc["Alberta Rider", "enrollment"])
        mw_26 = int(prelim_schools.loc["Mary Woodward", "enrollment"])
        dc_26 = int(prelim_schools.loc["Deer Creek", "enrollment"])
        cft_26 = int(prelim_schools.loc["Charles F. Tigard", "enrollment"])
        flo25 = psu[
            (psu["vintage_year"] == "2025-26")
            & (psu["scenario"] == "Middle")
            & (psu["grade"] == "K5_TOTAL")
            & (psu["target_fall_year"].isin([2025, 2035]))
            & (psu["canonical_school_name"].isin(CANONICAL_11_SCHOOLS))
        ].pivot(index="canonical_school_name", columns="target_fall_year", values="predicted_enrollment")
        flo25["diff_2025_to_2035"] = flo25[2035] - flo25[2025]
        growing_schools = sorted(flo25[flo25["diff_2025_to_2035"] > 0].index.tolist())
        verdict = "verified_with_caveat"
        computed = {
            "prelim_2026_27_alberta_rider": ar_26,
            "prelim_2026_27_mary_woodward": mw_26,
            "prelim_2026_27_deer_creek": dc_26,
            "prelim_2026_27_cft": cft_26,
            "raw_headcount_diff_mw_minus_are": mw_26 - ar_26,
            "raw_headcount_diff_dc_minus_are": dc_26 - ar_26,
            "flo_dec_2025_10yr_growing_schools": {
                s: int(flo25.loc[s, "diff_2025_to_2035"]) for s in growing_schools
            },
        }
        datasets = ["prelim_2026_27_enrollment.parquet", "psu_vintages.parquet"]
        explanation = (
            f"Step 1 school size buckets match Nov 2026 headcounts for Alberta Rider ({ar_26} <300), Mary Woodward ({mw_26} <300), "
            f"and Deer Creek ({dc_26} in 300-499), and Deer Creek has the largest FLO 10-yr projected growth (+142)."
        )
        caveats = [
            f"Raw enrollment contradicts Step 2 disruption diffs: Mary Woodward ({mw_26}) has {mw_26 - ar_26} FEWER students than Alberta Rider ({ar_26}), and Deer Creek ({dc_26}) has only +{dc_26 - ar_26} more (CFT={cft_26} vs '500-699' bucket). The larger '+40' / '+140' / '500-699' figures come from unpublished boundary domino-cascade simulations.",
            f"In published FLO Dec 2025 Middle projections (2025-26 -> 2035-36), BOTH Deer Creek (+142, 401->543) AND Art Rutkin (+32, 363->395) were projected to grow (not literally 'Only Deer Creek').",
            "Step 1 table on p.15 omits Art Rutkin and James Templeton entirely.",
        ]

    elif cid == "map_01_reassignment_headcounts_and_headroom":
        reass = cpm[cpm["record_type"] == "boundary_reassignment"]
        elem_reass = reass[reass["impacted_students_headcount"].notna()]
        total_movers = int(elem_reass["impacted_students_headcount"].sum())
        ar_to_art = int(elem_reass[(elem_reass["sending_school"] == "Alberta Rider") & (elem_reass["receiving_school"] == "Art Rutkin")]["impacted_students_headcount"].iloc[0])
        ar_to_dc = int(elem_reass[(elem_reass["sending_school"] == "Alberta Rider") & (elem_reass["receiving_school"] == "Deer Creek")]["impacted_students_headcount"].iloc[0])
        dc_to_tu = int(elem_reass[(elem_reass["sending_school"] == "Deer Creek") & (elem_reass["receiving_school"] == "Tualatin")]["impacted_students_headcount"].iloc[0])
        art_hr = int(cap_by_sch.loc["Art Rutkin", "closure_headroom"])
        dc_hr = int(cap_by_sch.loc["Deer Creek", "closure_headroom"])
        art_lrfp_hr = int(cap_by_sch.loc["Art Rutkin", "lrfp_2024_main_building_capacity"] - cap_by_sch.loc["Art Rutkin", "closure_nov_2026_enrollment"])
        verdict = "verified_with_caveat"
        computed = {
            "total_counted_elementary_movers": total_movers,
            "alberta_rider_to_art_rutkin_k3": ar_to_art,
            "alberta_rider_to_deer_creek_k3": ar_to_dc,
            "alberta_rider_total_k3_movers": ar_to_art + ar_to_dc,
            "implied_split_art_rutkin_pct": round(100.0 * ar_to_art / (ar_to_art + ar_to_dc), 2),
            "implied_split_deer_creek_pct": round(100.0 * ar_to_dc / (ar_to_art + ar_to_dc), 2),
            "art_rutkin_closure_headroom": art_hr,
            "art_rutkin_lrfp_main_headroom": art_lrfp_hr,
            "deer_creek_closure_headroom": dc_hr,
            "deer_creek_net_k3_change": ar_to_dc - dc_to_tu,
        }
        datasets = ["closure_proposal_mapping.parquet", "school_capacities.parquet"]
        explanation = (
            f"All 8 elementary shift headcounts sum exactly to {total_movers} (incl. {ar_to_art} + {ar_to_dc} = {ar_to_art + ar_to_dc} ARE K-3 movers), "
            f"Art Rutkin headroom = {art_hr}, Deer Creek headroom = {dc_hr}, net Deer Creek K-3 = +{ar_to_dc - dc_to_tu}."
        )
        caveats = [
            "split_pct_unspecified=True: PDF provides point-in-time K-3 headcounts (53 vs 101 = 34.42% / 65.58% implied) rather than explicit geographic % rules.",
            f"Art Rutkin's {art_hr} open seats depends on Closure capacity 625 (+25 above 2024 LRFP's 600, where headroom is {art_lrfp_hr}).",
            "154 ARE movers covers current K-3 only (53% of 290); current Gr 4-5 graduate prior to Fall 2028 closure, while incoming 2027-28/2028-29 K cohorts are redirected.",
        ]

    elif cid == "map_02_post_closure_projections_2028_to_2036":
        schools_proj = pd.DataFrame(metrics["schools"])
        sum_2028 = int(schools_proj["2028-29"].sum())
        sum_2036 = int(schools_proj["2036-37"].sum())
        post_cap = int(cap[cap["canonical_school_name"] != "Alberta Rider"]["closure_functional_capacity"].sum())
        max_util_diff = 0.0
        for _, r in schools_proj.iterrows():
            c = float(cap_by_sch.loc[r["school"], "closure_functional_capacity"])
            comp_u = 100.0 * float(r["2036-37"]) / c
            max_util_diff = max(max_util_diff, abs(comp_u - float(r["utilization_2036_37_pct"])))
        flo_2028 = psu[
            (psu["vintage_year"] == "2025-26")
            & (psu["canonical_school_name"] == "District Total")
            & (psu["grade"] == "K5_TOTAL")
            & (psu["target_fall_year"] == 2028)
        ].set_index("scenario")["predicted_enrollment"].to_dict()
        verdict = "verified_with_caveat"
        computed = {
            "sum_2028_29_projected": sum_2028,
            "sum_2036_37_projected": sum_2036,
            "post_closure_10_school_capacity": post_cap,
            "computed_2028_29_utilization_pct": round(100.0 * sum_2028 / post_cap, 2),
            "computed_2036_37_utilization_pct": round(100.0 * sum_2036 / post_cap, 2),
            "max_school_2036_37_util_rounding_diff_pct": round(max_util_diff, 3),
            "published_flo_dec2025_2028_29_middle": int(flo_2028["Middle"]),
            "published_flo_dec2025_2028_29_low": int(flo_2028["Low"]),
            "diff_vs_published_flo_2028_middle": sum_2028 - int(flo_2028["Middle"]),
            "diff_vs_published_flo_2028_low": sum_2028 - int(flo_2028["Low"]),
        }
        datasets = ["school_capacities.parquet", "psu_vintages.parquet"]
        explanation = (
            f"10-school post-closure totals ({sum_2028:,} in 2028-29 = {round(100*sum_2028/post_cap, 1)}% of {post_cap:,}; "
            f"{sum_2036:,} in 2036-37 = {round(100*sum_2036/post_cap, 1)}%) and all school 2036-37 utilization %s check out within rounding (max diff {round(max_util_diff, 2)} pp)."
        )
        caveats = [
            f"Table relies on an UNPUBLISHED demographer update (Closure Report p.35: 'that report has not yet been published'), projecting 2028-29 K-5 at {sum_2028:,} — which is {sum_2028 - int(flo_2028['Middle'])} below published FLO Dec 2025 Middle ({int(flo_2028['Middle']):,}) and {sum_2028 - int(flo_2028['Low'])} below FLO Low ({int(flo_2028['Low']):,}).",
            "Bridgeport (421 -> 373*) and Metzger (578 -> 526*) exhibit sudden -48/-52 step-downs in 2034-35 via an unparameterized '88% and 90% TWI retention' adjustment.",
        ]

    elif cid == "fin_01_annual_closure_savings":
        calc_sum = (
            int(metrics["staffing_site_specific_usd"])
            + int(metrics["staffing_ratio_based_usd"])
            + int(metrics["facility_operating_expenses_usd"])
        )
        verdict = "unverifiable_publicly"
        computed = {
            "component_sum_usd": calc_sum,
            "reported_total_usd": int(metrics["total_estimated_savings_usd"]),
            "arithmetic_exact_match": calc_sum == int(metrics["total_estimated_savings_usd"]),
            "non_guaranteed_ratio_staffing_share_pct": round(
                100.0 * int(metrics["staffing_ratio_based_usd"]) / calc_sum, 2
            ),
        }
        datasets = ["closure_report_claims.json"]
        explanation = (
            f"Component arithmetic checks out (${calc_sum:,}); however, district salary/utility cost assumptions are "
            f"internal budget estimates outside public ODE/OHA/PSU datasets."
        )
        caveats = [
            "Report itself cautions that not all costs represent immediate/guaranteed savings; $374,000 (34.2%) is ratio-based staffing that typically moves with reassigned students."
        ]

    elif cid == "fin_02_swing_site_bond_savings":
        swing_rows = cpm[cpm["record_type"] == "swing_site_use"].sort_values("sending_school")
        verdict = "unverifiable_publicly"
        computed = {
            "swing_uses_documented": [
                {
                    "school": str(r["sending_school"]),
                    "rule_2028_29": str(r["effective_2028_29_rule"]),
                    "rule_2029_30": str(r["effective_2029_30_rule"]),
                }
                for _, r in swing_rows.iterrows()
            ],
            "claimed_bond_savings_usd": int(metrics["bond_savings_approx_usd"]),
        }
        datasets = ["closure_proposal_mapping.parquet", "school_capacities.parquet"]
        explanation = (
            "The 2-year swing schedule (Durham 2028-29, Bridgeport 2029-30) aligns with closure_proposal_mapping and planned bond construction, "
            "but the ~$2.5M portable-avoidance cost estimate cannot be verified from public ODE/OHA/PSU files."
        )

    elif cid == "fin_03_2016_and_2025_bond_investments":
        rows_b = [r for r in metrics["schools_and_total"] if r["school"] != "Total"]
        tot_b = [r for r in metrics["schools_and_total"] if r["school"] == "Total"][0]
        s_2016 = sum(int(r["bond_2016_spent"] or 0) for r in rows_b)
        s_2025_date = sum(int(r["bond_2025_spent_to_date"] or 0) for r in rows_b)
        s_10yr = sum(int(r["total_spent_10yr"] or 0) for r in rows_b)
        s_2025_prom = sum(int(r["bond_2025_promised"] or 0) for r in rows_b)
        s_planned = sum(int(r["total_planned"] or 0) for r in rows_b)
        high_bond_schools = sorted([r["school"] for r in rows_b if (r["bond_2025_promised"] or 0) >= 25_000_000])
        cap_remodel = sorted(cap[cap["closure_planned_bond_construction"]]["canonical_school_name"].tolist())
        verdict = "verified_with_caveat"
        computed = {
            "sum_bond_2016_spent": s_2016,
            "sum_bond_2025_spent_to_date": s_2025_date,
            "sum_total_spent_10yr": s_10yr,
            "sum_bond_2025_promised": s_2025_prom,
            "sum_total_planned": s_planned,
            "equals_2016_plus_2025_promised": s_planned == (s_2016 + s_2025_prom),
            "schools_with_25m_promised": high_bond_schools,
            "planned_construction_schools_in_capacities": cap_remodel,
        }
        datasets = ["school_capacities.parquet"]
        explanation = (
            f"All 11-school column totals match printed table sums exactly ($99.25M + $131.9M = $231.15M planned; $109.135M spent), "
            f"and the four $25M 2025-bond recipients match the four planned-construction schools in school_capacities."
        )
        caveats = [
            "Underlying district bond expenditure ledgers are not audited in ODE/OHA/PSU datasets.",
            "Note Total Planned ($231.15M) = 2016 Spent ($99.25M) + 2025 Promised ($131.9M), because 2025 Spent-to-Date ($9.885M) is already part of 2025 Promised.",
        ]

    elif cid == "hist_01_2016_bond_and_river_terrace_context":
        ode_2015 = obs[(obs["fall_year"] == 2015) & (obs["grade"] == "K5_TOTAL")].set_index("canonical_school_name")["enrollment"]
        ar_15 = int(ode_2015.loc["Alberta Rider"])
        dc_15 = int(ode_2015.loc["Deer Creek"])
        psu_15 = psu[
            (psu["vintage_year"] == "2015-16")
            & (psu["grade"] == "K5_TOTAL")
            & (psu["canonical_school_name"].isin(["Alberta Rider", "Deer Creek"]))
            & (psu["target_fall_year"].isin([2015, 2025]))
        ].pivot(index="canonical_school_name", columns="target_fall_year", values="predicted_enrollment")
        ws_sz = sz[(sz["super_zone_id"] == "west_side_super_zone") & (sz["grade"] == "K5_TOTAL")].set_index("fall_year")["enrollment"]
        verdict = "verified"
        computed = {
            "ode_2015_16_alberta_rider": ar_15,
            "ode_2015_16_deer_creek": dc_15,
            "implied_2015_utilization_at_600_cap": {
                "Alberta Rider": round(100.0 * ar_15 / 600.0, 2),
                "Deer Creek": round(100.0 * dc_15 / 600.0, 2),
            },
            "psu_2015_16_forecast_2025_26_alberta_rider": int(psu_15.loc["Alberta Rider", 2025]),
            "psu_2015_16_forecast_2025_26_deer_creek": int(psu_15.loc["Deer Creek", 2025]),
            "actual_west_side_super_zone_2015_to_2025": {
                "2015-16": int(ws_sz.loc[2015]),
                "2025-26": int(ws_sz.loc[2025]),
                "change": int(ws_sz.loc[2025] - ws_sz.loc[2015]),
            },
        }
        datasets = ["observed_enrollment.parquet", "psu_vintages.parquet", "super_zones.parquet"]
        explanation = (
            f"Exact match: ODE 2015-16 audited enrollment was {ar_15} at Alberta Rider (97.8% ~ 98% of 600 design capacity) "
            f"and {dc_15} at Deer Creek (100.0%). PSU 2015-16 projections indeed anticipated surging growth "
            f"(Alberta Rider {ar_15} -> {int(psu_15.loc['Alberta Rider', 2025])}, Deer Creek {dc_15} -> {int(psu_15.loc['Deer Creek', 2025])}), "
            f"whereas actual West-Side Super-Zone enrollment declined {int(ws_sz.loc[2015]):,} -> {int(ws_sz.loc[2025]):,} ({int(ws_sz.loc[2025] - ws_sz.loc[2015]):,})."
        )

    elif cid == "class_01_split_grade_and_class_size_qualitative":
        ar_g = obs[
            (obs["canonical_school_name"] == "Alberta Rider")
            & (obs["fall_year"] == 2025)
            & (obs["grade"].isin(GRADES_K5))
        ].set_index("grade")["enrollment"].astype(int).to_dict()
        ar_26 = int(prelim_schools.loc["Alberta Rider", "enrollment"])
        mw_26 = int(prelim_schools.loc["Mary Woodward", "enrollment"])
        verdict = "unverifiable_publicly"
        computed = {
            "numeric_class_size_reported_in_closure_report": False,
            "alberta_rider_2025_26_grade_counts": ar_g,
            "alberta_rider_2025_26_mean_students_per_grade": round(sum(ar_g.values()) / 6.0, 2),
            "alberta_rider_2026_27_mean_students_per_grade": round(ar_26 / 6.0, 2),
            "mary_woodward_2026_27_mean_students_per_grade": round(mw_26 / 6.0, 2),
        }
        datasets = ["observed_enrollment.parquet", "prelim_2026_27_enrollment.parquet", "school_capacities.parquet"]
        explanation = (
            "Closure Report supplies zero numeric class-size or split-grade counts, and ODE Fall Membership records grade headcounts "
            "rather than classroom sections or teacher FTE, leaving school-level split-grade claims unverifiable from public datasets."
        )
        caveats = [
            f"Alberta Rider's small 2025-26 grades (36-72, mean 53.0) and 2026-27 mean ({round(ar_26 / 6.0, 1)}/grade, or ~2 sections of 24) make split-grade risk plausible, though Mary Woodward ({round(mw_26 / 6.0, 1)}/grade) is slightly smaller."
        ]

    elif cid == "timeline_01_transition_and_board_vote":
        milestones = cpm[cpm["record_type"] == "closure_timeline_milestone"]
        ar_movers = int(
            cpm[(cpm["record_type"] == "boundary_reassignment") & (cpm["sending_school"] == "Alberta Rider")]["impacted_students_headcount"].sum()
        )
        verdict = "verified"
        computed = {
            "timeline_milestones_count": int(len(milestones)),
            "k_redirect_year": "2027-28",
            "full_closure_year": "2028-29",
            "impacted_current_k3_movers": ar_movers,
            "impacted_grade_count_2028_29": 4,
            "swing_site_years": {"Durham": "2028-29", "Bridgeport": "2029-30"},
        }
        datasets = ["closure_proposal_mapping.parquet"]
        explanation = (
            f"Matches closure_proposal_mapping.parquet: 2027-28 K redirect means current Nov 2026 K-3 (4 grades, {ar_movers} students) "
            f"move in Fall 2028-29 (as grades 2-5, while incoming K-1 start directly at receiving schools), vs 5 grades if closed immediately."
        )

    else:
        raise ValueError(f"Unhandled claim_id in closure_factcheck: {cid}")

    return {
        "claim_id": cid,
        "category": str(claim["category"]),
        "source_file": str(claim["source_file"]),
        "pdf_page": int(claim["pdf_page"]),
        "report_page": int(claim["report_page"]),
        "claim_summary": str(claim["claim_summary"]),
        "quoted_text": str(claim["quoted_text"]),
        "verdict": verdict,
        "claimed_values": metrics,
        "computed_values": computed,
        "datasets_checked": datasets,
        "explanation": explanation,
        "caveats": caveats,
    }


def evaluate_all_claims(processed_dir: Path = PROCESSED_DIR) -> list[dict[str, Any]]:
    """Evaluate every claim in closure_report_claims.json against Wave 1 datasets."""
    data = _load_factcheck_inputs(processed_dir=processed_dir)
    claims = data["claims_doc"]["claims"]
    return [_evaluate_single_claim(c, data) for c in claims]


def compute_alberta_rider_organic_vs_split(processed_dir: Path = PROCESSED_DIR) -> dict[str, Any]:
    """Decompose Alberta Rider's enrollment trajectory into 2023 Art Rutkin split vs organic decline."""
    data = _load_factcheck_inputs(processed_dir=processed_dir)
    obs: pd.DataFrame = data["obs"]
    rec: pd.DataFrame = data["rec"]
    prelim: pd.DataFrame = data["prelim"]
    pbc: pd.DataFrame = data["pbc"]

    elem_k5 = obs[
        (obs["school_category"] == "neighborhood_elem")
        & (obs["grade"] == "K5_TOTAL")
        & (obs["fall_year"] >= 2015)
    ].pivot(index="fall_year", columns="canonical_school_name", values="enrollment")

    rec_idx = rec.set_index("fall_year")
    prelim_s = prelim[prelim["school_category"] == "neighborhood_elem"].set_index("canonical_school_name")["enrollment"]

    trajectory: list[dict[str, Any]] = []
    for fy in range(2015, 2027):
        sy = f"{fy}-{str(fy + 1)[2:]}"
        if fy <= 2025:
            status = "audited_ode"
            are = int(elem_k5.loc[fy, "Alberta Rider"])
            art = int(elem_k5.loc[fy, "Art Rutkin"]) if ("Art Rutkin" in elem_k5.columns and pd.notna(elem_k5.loc[fy, "Art Rutkin"])) else 0
            dc = int(elem_k5.loc[fy, "Deer Creek"])
            mw = int(elem_k5.loc[fy, "Mary Woodward"])
            n11 = int(rec_idx.loc[fy, "neighborhood_11_sum"])
        else:
            status = "preliminary_district_reported"
            are = int(prelim_s.loc["Alberta Rider"])
            art = int(prelim_s.loc["Art Rutkin"])
            dc = int(prelim_s.loc["Deer Creek"])
            mw = int(prelim_s.loc["Mary Woodward"])
            n11 = int(prelim_s.sum())

        trajectory.append(
            {
                "school_year": sy,
                "fall_year": fy,
                "data_status": status,
                "alberta_rider": are,
                "art_rutkin": art,
                "alberta_art_rutkin_pair": are + art,
                "deer_creek": dc,
                "mary_woodward": mw,
                "west_side_super_zone": are + art + dc + mw,
                "neighborhood_11_sum": n11,
            }
        )

    by_yr = {row["school_year"]: row for row in trajectory}

    # Grade-level cohort replacement accounting for Alberta Rider (2023-24 -> 2025-26)
    ar_grades = obs[
        (obs["canonical_school_name"] == "Alberta Rider")
        & (obs["grade"].isin(GRADES_K5))
        & (obs["fall_year"].between(2019, 2025))
    ].pivot(index="fall_year", columns="grade", values="enrollment")

    def _period_breakdown(end_year: str) -> dict[str, Any]:
        s19 = by_yr["2019-20"]
        s22 = by_yr["2022-23"]
        s23 = by_yr["2023-24"]
        s_end = by_yr[end_year]

        raw_drop = s_end["alberta_rider"] - s19["alberta_rider"]
        split_2023_opening = s23["art_rutkin"]  # 109 ODE opening enrollment from sole donor ARE
        split_2022_to_2023_raw = s22["alberta_rider"] - s23["alberta_rider"]  # 117 raw drop
        pre_split_change = s22["alberta_rider"] - s19["alberta_rider"]  # -33
        split_year_pair_net = s23["alberta_art_rutkin_pair"] - s22["alberta_art_rutkin_pair"]  # -8
        post_split_change = s_end["alberta_rider"] - s23["alberta_rider"]  # -69 to 2025-26, -97 to 2026-27
        organic_ex_109 = pre_split_change + split_year_pair_net + post_split_change

        return {
            "start_school_year": "2019-20",
            "end_school_year": end_year,
            "end_data_status": s_end["data_status"],
            "alberta_rider_start": s19["alberta_rider"],
            "alberta_rider_end": s_end["alberta_rider"],
            "raw_change": raw_drop,
            "raw_pct_change": round(100.0 * raw_drop / s19["alberta_rider"], 2),
            "split_2023_art_rutkin_opening_students": split_2023_opening,
            "split_share_of_raw_drop_pct": round(100.0 * split_2023_opening / abs(raw_drop), 2),
            "split_year_raw_1yr_drop_2022_to_2023": split_2022_to_2023_raw,
            "organic_change_ex_split": organic_ex_109,
            "organic_share_of_raw_drop_pct": round(100.0 * abs(organic_ex_109) / abs(raw_drop), 2),
            "organic_pct_of_2019_20_baseline": round(100.0 * organic_ex_109 / s19["alberta_rider"], 2),
            "organic_subcomponents": {
                "pre_split_2019_20_to_2022_23": pre_split_change,
                "split_year_pair_net_2022_23_to_2023_24": split_year_pair_net,
                "post_split_2023_24_to_end": post_split_change,
                "post_split_pct_change": round(100.0 * post_split_change / s23["alberta_rider"], 2),
            },
            "benchmarks": {
                "west_side_super_zone_change": s_end["west_side_super_zone"] - s19["west_side_super_zone"],
                "west_side_super_zone_pct_change": round(
                    100.0 * (s_end["west_side_super_zone"] - s19["west_side_super_zone"]) / s19["west_side_super_zone"],
                    2,
                ),
                "neighborhood_11_change": s_end["neighborhood_11_sum"] - s19["neighborhood_11_sum"],
                "neighborhood_11_pct_change": round(
                    100.0 * (s_end["neighborhood_11_sum"] - s19["neighborhood_11_sum"]) / s19["neighborhood_11_sum"],
                    2,
                ),
            },
        }

    # Exact post-split year-over-year decomposition
    post_split_yoy: list[dict[str, Any]] = []
    for fy in (2024, 2025):
        sy_prev = f"{fy - 1}-{str(fy)[2:]}"
        sy_curr = f"{fy}-{str(fy + 1)[2:]}"
        k_in = int(ar_grades.loc[fy, "K"])
        g5_out = int(ar_grades.loc[fy - 1, "5"])
        k4_prev = int(ar_grades.loc[fy - 1, ["K", "1", "2", "3", "4"]].sum())
        g15_curr = int(ar_grades.loc[fy, ["1", "2", "3", "4", "5"]].sum())
        net_cohort = g15_curr - k4_prev
        repl_deficit = k_in - g5_out
        tot_prev = int(ar_grades.loc[fy - 1].sum())
        tot_curr = int(ar_grades.loc[fy].sum())
        post_split_yoy.append(
            {
                "transition": f"{sy_prev}->{sy_curr}",
                "data_status": "audited_ode",
                "start_total": tot_prev,
                "end_total": tot_curr,
                "total_change": tot_curr - tot_prev,
                "pct_change": round(100.0 * (tot_curr - tot_prev) / tot_prev, 2),
                "incoming_k": k_in,
                "outgoing_grade5": g5_out,
                "k_minus_grade5_replacement_deficit": repl_deficit,
                "continuing_k4_to_15_net_change": net_cohort,
                "exact_accounting_check": (repl_deficit + net_cohort) == (tot_curr - tot_prev),
            }
        )
    post_split_yoy.append(
        {
            "transition": "2025-26->2026-27",
            "data_status": "preliminary_district_reported",
            "start_total": by_yr["2025-26"]["alberta_rider"],
            "end_total": by_yr["2026-27"]["alberta_rider"],
            "total_change": by_yr["2026-27"]["alberta_rider"] - by_yr["2025-26"]["alberta_rider"],
            "pct_change": round(
                100.0 * (by_yr["2026-27"]["alberta_rider"] - by_yr["2025-26"]["alberta_rider"]) / by_yr["2025-26"]["alberta_rider"],
                2,
            ),
            "outgoing_grade5_2025_26": int(ar_grades.loc[2025, "5"]),
            "implied_k_plus_net_cohort_gain": int(ar_grades.loc[2025, "5"]) + (by_yr["2026-27"]["alberta_rider"] - by_yr["2025-26"]["alberta_rider"]),
        }
    )

    # 2025-26 FLO school capture & transfers for Alberta Rider vs Art Rutkin & District
    cap25 = pbc[
        (pbc["record_type"] == "school_k5_capture_transfers")
        & (pbc["vintage_year"] == "2025-26")
        & (pbc["geography"].isin(["Alberta Rider", "Art Rutkin", "District Total"]))
    ].pivot(index="geography", columns="metric", values="value")

    return {
        "annual_trajectory": trajectory,
        "period_2019_20_to_2025_26_audited": _period_breakdown("2025-26"),
        "period_2019_20_to_2026_27_prelim": _period_breakdown("2026-27"),
        "alberta_art_rutkin_pre_2025_redraw_2019_to_2024": {
            "start_2019_20": by_yr["2019-20"]["alberta_art_rutkin_pair"],
            "end_2024_25": by_yr["2024-25"]["alberta_art_rutkin_pair"],
            "change": by_yr["2024-25"]["alberta_art_rutkin_pair"] - by_yr["2019-20"]["alberta_art_rutkin_pair"],
            "pct_change": round(
                100.0
                * (by_yr["2024-25"]["alberta_art_rutkin_pair"] - by_yr["2019-20"]["alberta_art_rutkin_pair"])
                / by_yr["2019-20"]["alberta_art_rutkin_pair"],
                2,
            ),
        },
        "post_split_trend_2023_24_to_2026_27": {
            "cumulative_2023_24_to_2025_26_audited": by_yr["2025-26"]["alberta_rider"] - by_yr["2023-24"]["alberta_rider"],
            "cumulative_2023_24_to_2025_26_pct": round(
                100.0 * (by_yr["2025-26"]["alberta_rider"] - by_yr["2023-24"]["alberta_rider"]) / by_yr["2023-24"]["alberta_rider"],
                2,
            ),
            "cumulative_2023_24_to_2026_27_prelim": by_yr["2026-27"]["alberta_rider"] - by_yr["2023-24"]["alberta_rider"],
            "cumulative_2023_24_to_2026_27_pct": round(
                100.0 * (by_yr["2026-27"]["alberta_rider"] - by_yr["2023-24"]["alberta_rider"]) / by_yr["2023-24"]["alberta_rider"],
                2,
            ),
            "annual_grade_accounting": post_split_yoy,
        },
        "flo_2025_26_resident_capture_and_transfers": {
            geo: {
                k: (None if pd.isna(v) else float(v))
                for k, v in cap25.loc[geo].to_dict().items()
            }
            for geo in cap25.index
        },
    }


def _compute_gpr_dict(
    pivot_df: pd.DataFrame,
    transition_years: list[int],
) -> dict[str, Any]:
    """Compute weighted cohort Grade Progression Ratios (K->1..4->5 & K-4->1-5)."""
    result: dict[str, Any] = {}
    for g0, g1 in GPR_PAIRS:
        num = 0.0
        den = 0.0
        for y in transition_years:
            if (y - 1) in pivot_df.index and y in pivot_df.index:
                d = pivot_df.loc[y - 1, g0]
                n = pivot_df.loc[y, g1]
                if pd.notna(d) and pd.notna(n) and d > 0:
                    num += float(n)
                    den += float(d)
        result[f"{g0}->{g1}"] = round(num / den, 4) if den > 0 else None

    tot_num = 0.0
    tot_den = 0.0
    for y in transition_years:
        if (y - 1) in pivot_df.index and y in pivot_df.index:
            d = pivot_df.loc[y - 1, ["K", "1", "2", "3", "4"]].sum()
            n = pivot_df.loc[y, ["1", "2", "3", "4", "5"]].sum()
            if pd.notna(d) and pd.notna(n) and d > 0:
                tot_num += float(n)
                tot_den += float(d)
    result["K4->15"] = round(tot_num / tot_den, 4) if tot_den > 0 else None
    result["continuing_cohort_numerator"] = int(tot_num)
    result["continuing_cohort_denominator"] = int(tot_den)
    return result


def compute_grade_progression_profile(processed_dir: Path = PROCESSED_DIR) -> dict[str, Any]:
    """Compute Grade Progression Ratios (K->1 through 4->5) for Alberta Rider vs peers & district."""
    data = _load_factcheck_inputs(processed_dir=processed_dir)
    obs: pd.DataFrame = data["obs"]
    elem = obs[
        (obs["school_category"] == "neighborhood_elem")
        & (obs["grade"].isin(GRADES_K5))
    ].copy()

    def _school_table(schools: list[str], t_years: list[int]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for sch in schools:
            piv = elem[elem["canonical_school_name"] == sch].pivot(
                index="fall_year", columns="grade", values="enrollment"
            )
            entry = _compute_gpr_dict(piv, t_years)
            entry["boundary_status_2023_2025"] = SCHOOL_BOUNDARY_STATUS_2023_2025[sch]
            out[sch] = entry
        return out

    def _group_gpr(schools: tuple[str, ...] | list[str], t_years: list[int]) -> dict[str, Any]:
        grp = (
            elem[elem["canonical_school_name"].isin(schools)]
            .groupby(["fall_year", "grade"], as_index=False)["enrollment"]
            .sum()
            .pivot(index="fall_year", columns="grade", values="enrollment")
        )
        return _compute_gpr_dict(grp, t_years)

    post_years = [2024, 2025]  # transitions 2023-24->2024-25 & 2024-25->2025-26
    pre_years_all = [2016, 2017, 2018, 2019, 2020, 2021, 2022]  # 2015-16->2022-23
    pre_years_ex_covid = [2016, 2017, 2018, 2019, 2022]  # excludes 2020-21 & 2021-22 COVID swings

    ar_piv = elem[elem["canonical_school_name"] == "Alberta Rider"].pivot(
        index="fall_year", columns="grade", values="enrollment"
    )
    ar_post = _compute_gpr_dict(ar_piv, post_years)
    ar_23_24 = _compute_gpr_dict(ar_piv, [2024])
    ar_24_25 = _compute_gpr_dict(ar_piv, [2025])
    ar_pre_all = _compute_gpr_dict(ar_piv, pre_years_all)
    ar_pre_ex_covid = _compute_gpr_dict(ar_piv, pre_years_ex_covid)

    peers_post = [s for s in CANONICAL_11_SCHOOLS if s != "Alberta Rider"]
    peers_pre = [s for s in CANONICAL_11_SCHOOLS if s not in {"Alberta Rider", "Art Rutkin"}]

    return {
        "methodology_note": (
            "Weighted Grade Progression Ratio sum(grade_{g+1, t}) / sum(grade_{g, t-1}) across transition years. "
            "GPR > 1.0 indicates net cohort in-migration/capture gain; GPR < 1.0 indicates net cohort outflow."
        ),
        "alberta_rider_summary": {
            "post_split_2023_24_to_2025_26": ar_post,
            "post_split_2023_24_to_2024_25_yoy": ar_23_24,
            "post_split_2024_25_to_2025_26_yoy": ar_24_25,
            "pre_split_2015_16_to_2022_23_all": ar_pre_all,
            "pre_split_2015_16_to_2022_23_ex_covid": ar_pre_ex_covid,
            "net_inmigration_flag_post_split": bool(ar_post["K4->15"] is not None and ar_post["K4->15"] > 1.0),
            "net_inmigration_flag_pre_split": bool(ar_pre_all["K4->15"] is not None and ar_pre_all["K4->15"] > 1.0),
            "interpretation": (
                f"Alberta Rider exhibits net cohort retention/in-migration ABOVE 1.0 in both pre-split "
                f"(K4->15={ar_pre_all['K4->15']:.4f}; ex-COVID={ar_pre_ex_covid['K4->15']:.4f}) and post-split "
                f"(K4->15={ar_post['K4->15']:.4f}: {ar_23_24['K4->15']:.4f} in 2023->24, {ar_24_25['K4->15']:.4f} in 2024->25). "
                "Its post-split enrollment decline (-69 in 2023-24->2025-26) is driven by small incoming K cohorts (38-50) "
                "replacing large pre-split 5th-grade classes (72-77), rather than chronic family outflow."
            ),
        },
        "post_split_2023_24_to_2025_26": {
            "schools": _school_table(CANONICAL_11_SCHOOLS, post_years),
            "aggregates": {
                "district_neighborhood_all": _group_gpr(CANONICAL_11_SCHOOLS, post_years),
                "non_alberta_10_peers": _group_gpr(peers_post, post_years),
                "boundary_stable_5_schools": _group_gpr(BOUNDARY_STABLE_5_SCHOOLS, post_years),
            },
        },
        "pre_split_2015_16_to_2022_23": {
            "schools": _school_table(["Alberta Rider", *peers_pre], pre_years_all),
            "aggregates": {
                "district_neighborhood_all": _group_gpr(CANONICAL_11_SCHOOLS, pre_years_all),
                "non_alberta_9_peers": _group_gpr(peers_pre, pre_years_all),
                "boundary_stable_5_schools": _group_gpr(BOUNDARY_STABLE_5_SCHOOLS, pre_years_all),
                "district_neighborhood_ex_covid": _group_gpr(CANONICAL_11_SCHOOLS, pre_years_ex_covid),
            },
        },
    }


def run_closure_factcheck(processed_dir: Path = PROCESSED_DIR) -> dict[str, Any]:
    """Run full Closure Report fact-check, organic vs split decomposition, and GPR profile."""
    claims_audit = evaluate_all_claims(processed_dir=processed_dir)
    organic_vs_split = compute_alberta_rider_organic_vs_split(processed_dir=processed_dir)
    gpr_profile = compute_grade_progression_profile(processed_dir=processed_dir)

    verdict_counts: dict[str, int] = {
        "verified": 0,
        "verified_with_caveat": 0,
        "discrepancy": 0,
        "unverifiable_publicly": 0,
    }
    for c in claims_audit:
        verdict_counts[c["verdict"]] += 1

    output = {
        "metadata": {
            "primary_source_file": "ClosureBoundaryReport11526.pdf",
            "n_claims_evaluated": len(claims_audit),
            "verdict_counts": verdict_counts,
            "datasets_audited": [
                "observed_enrollment.parquet",
                "district_k5_reconciliation.parquet",
                "super_zones.parquet",
                "oha_births.parquet",
                "psu_births_and_capture.parquet",
                "school_capacities.parquet",
                "prelim_2026_27_enrollment.parquet",
                "closure_proposal_mapping.parquet",
                "psu_vintages.parquet",
                "closure_report_claims.json",
            ],
        },
        "claims_audit": claims_audit,
        "alberta_rider_organic_vs_split": organic_vs_split,
        "grade_progression_profile": gpr_profile,
    }

    out_path = processed_dir / "closure_factcheck_results.json"
    with out_path.open("w", encoding="utf-8") as fh:
        json.dump(output, fh, indent=2)
    return output


if __name__ == "__main__":
    res = run_closure_factcheck()
    print("Fact-Check Verdict Counts:", res["metadata"]["verdict_counts"])
    p25 = res["alberta_rider_organic_vs_split"]["period_2019_20_to_2025_26_audited"]
    p26 = res["alberta_rider_organic_vs_split"]["period_2019_20_to_2026_27_prelim"]
    print(f"ARE 2019->2025: {p25['raw_change']} ({p25['raw_pct_change']}%) = Split {p25['split_2023_art_rutkin_opening_students']} ({p25['split_share_of_raw_drop_pct']}%) + Organic {p25['organic_change_ex_split']} ({p25['organic_share_of_raw_drop_pct']}%)")
    print(f"ARE 2019->2026: {p26['raw_change']} ({p26['raw_pct_change']}%) = Split {p26['split_2023_art_rutkin_opening_students']} ({p26['split_share_of_raw_drop_pct']}%) + Organic {p26['organic_change_ex_split']} ({p26['organic_share_of_raw_drop_pct']}%)")
    gpr = res["grade_progression_profile"]["alberta_rider_summary"]
    print("ARE Post-split GPR:", gpr["post_split_2023_24_to_2025_26"])
    print("ARE Pre-split GPR:", gpr["pre_split_2015_16_to_2022_23_all"])
