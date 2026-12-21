from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd

from ttsd_forecast.capacity.stress_test import (
    _apply_transfer_matrix,
    _build_b2_transfer_matrix,
    _extract_status_quo_grades_by_variant,
)
from ttsd_forecast.config import CANONICAL_11_SCHOOLS, GRADES_K5, PROCESSED_DIR
from ttsd_forecast.model.backtest import fit_all_models_at_origin, load_model_inputs
from ttsd_forecast.model.cohort_v1 import (
    FORECAST_SCHOOL_YEARS,
    _roll_school_matrix,
    build_prelim_anchor_parameters,
)

WEST_SIDE_SCHOOLS: Final[tuple[str, ...]] = (
    "Alberta Rider",
    "Art Rutkin",
    "Deer Creek",
    "Mary Woodward",
)

POLICY_VARIANTS: Final[tuple[str, ...]] = (
    "v1_Base",
    "v2_Conservative",
    "v2_Base",
    "v2_Aggressive",
    "v2_Base_p90",
)

ALL_V3_YEARS: Final[tuple[int, ...]] = (2026, 2027, 2028, 2029, 2030, 2031)
EXTENDED_YEARS: Final[tuple[int, ...]] = (2031, 2032, 2033, 2034, 2035, 2036)
EXTENDED_SCHOOL_YEARS: Final[dict[int, str]] = {
    **FORECAST_SCHOOL_YEARS,
    2032: "2032-33",
    2033: "2033-34",
    2034: "2034-35",
    2035: "2035-36",
    2036: "2036-37",
}

# Financial parameters from ClosureBoundaryReport11526.pdf (data_status="scenario_estimate")
TTSD_SITE_SPECIFIC_ANNUAL_USD: Final[float] = 522_575.0   # p. 40 (report p. 38)
TTSD_RATIO_BASED_ANNUAL_USD: Final[float] = 374_000.0      # p. 40 (follows students)
TTSD_FACILITY_OP_ANNUAL_USD: Final[float] = 198_400.0      # p. 40 (report p. 38)
TTSD_GROSS_HEADLINE_ANNUAL_USD: Final[float] = (
    TTSD_SITE_SPECIFIC_ANNUAL_USD + TTSD_RATIO_BASED_ANNUAL_USD + TTSD_FACILITY_OP_ANNUAL_USD
)  # 1,094,975
TRUE_SITE_FACILITY_ANNUAL_USD: Final[float] = (
    TTSD_SITE_SPECIFIC_ANNUAL_USD + TTSD_FACILITY_OP_ANNUAL_USD
)  # 720,975
SWING_SITE_PORTABLE_BOND_SAVINGS_USD: Final[float] = 2_500_000.0  # p. 50 (report p. 48)
MARY_WOODWARD_2025_BOND_PROMISED_USD: Final[float] = 25_000_000.0  # p. 41 (report p. 39)
ALBERTA_RIDER_2025_BOND_PROMISED_USD: Final[float] = 5_000_000.0   # p. 41 (report p. 39)
ART_RUTKIN_2023_BUILD_BENCHMARK_USD: Final[float] = 50_000_000.0   # p. 41 (report p. 39)
DEER_CREEK_PORTABLE_RISK_LOW_USD: Final[float] = 800_000.0
DEER_CREEK_PORTABLE_RISK_HIGH_USD: Final[float] = 1_500_000.0
DEER_CREEK_PORTABLE_RISK_MID_USD: Final[float] = 1_150_000.0


@dataclass(frozen=True)
class PolicyOptionSpec:
    option_id: str
    option_group: str
    option_label: str
    description: str
    closes_ar_permanently: bool = False
    closes_mw_permanently: bool = False
    retains_dc_75_portables: bool = False
    policy_tags: str = ""


OPTION_SPECS: Final[tuple[PolicyOptionSpec, ...]] = (
    PolicyOptionSpec(
        option_id="Status_Quo_Baseline",
        option_group="Status_Quo",
        option_label="Status Quo (No Closure / No Boundary Changes)",
        description="Hold all 11 schools and 2026-27 boundaries unchanged through 2031-32.",
        policy_tags="baseline_reference;no_closure",
    ),
    PolicyOptionSpec(
        option_id="Option_0_TTSD_Proposed_B2",
        option_group="Option_0",
        option_label="Option 0: TTSD Proposed Closure + B2 Full Cascade",
        description=(
            "Exact Nov 2026 Regime_B2_Full_Cascade: 2027-28 K redirect & TWI phase-in, "
            "2028-29 AR closure (34.42% Art Rutkin / 65.58% Deer Creek) + 8 boundary shifts, "
            "KT pinned to Deer Creek, Durham (2028-29) & Bridgeport (2029-30) swing at AR."
        ),
        closes_ar_permanently=True,
        policy_tags="ttsd_proposed;swing_site_ar;dc_overload_risk",
    ),
    PolicyOptionSpec(
        option_id="Option_1_North_of_Beef_Bend",
        option_group="Option_1",
        option_label="Option 1: Keep AR Open (North of Beef Bend + Shift #6 to Tualatin)",
        description=(
            "Keep all 11 schools open. Starting 2028-29, move 49 close-in Deer Creek streets north of "
            "SW Beef Bend Rd (618 homes, ~23.85% of DC baseline) to Alberta Rider and Shift #6 East of 99W "
            "(41 Tualatin streets / 458 homes, 77 K-3 reported) to Tualatin ES, keeping Deer Creek ES, "
            "SW 130th Ter, and all 1,577 Kingston Terrace homes in Deer Creek."
        ),
        policy_tags="no_closure;north_of_beef_bend_plus_shift6;kt_stays_deer_creek",
    ),
    PolicyOptionSpec(
        option_id="Option_1_Keep_AR_West_Redraw",
        option_group="Option_1_Archive",
        option_label="Option 1 (KT Growth Test): Keep AR Open + West Redraw (75% KT)",
        description=(
            "Keep all 11 schools open. Starting 2028-29, route 75% of Deer Creek KT growth "
            "and 5% of Deer Creek baseline to Alberta Rider, plus 20% of AR north edge to Mary Woodward."
        ),
        policy_tags="no_closure;west_only_redraw;kt_75pct_primary",
    ),
    PolicyOptionSpec(
        option_id="Option_1_KT65_Sensitivity",
        option_group="Option_1_Sensitivity",
        option_label="Option 1 Sensitivity: West Redraw (65% KT to AR)",
        description="Sensitivity of Option 1 with 65% of Deer Creek KT growth routed to Alberta Rider.",
        policy_tags="no_closure;west_only_redraw;kt_65pct_sensitivity",
    ),
    PolicyOptionSpec(
        option_id="Option_1_KT100_Sensitivity",
        option_group="Option_1_Sensitivity",
        option_label="Option 1 Sensitivity: West Redraw (100% KT to AR)",
        description="Sensitivity of Option 1 with 100% of Deer Creek KT growth routed to Alberta Rider.",
        policy_tags="no_closure;west_only_redraw;kt_100pct_sensitivity",
    ),
    PolicyOptionSpec(
        option_id="Option_1b_West_Redraw_Plus_TWI",
        option_group="Option_1",
        option_label="Option 1b: Keep AR Open + West Redraw + East TWI Relief",
        description=(
            "Keep all 11 schools open. Pair 2028-29 West Redraw (75% KT -> AR) with East-side TWI "
            "capacity relief (#1 Metzger->CFT, #2 CFT->MW, #7/#8 BP->Tua/Byr, #9 Tua->Byr; no #6 DC->Tua)."
        ),
        policy_tags="no_closure;west_redraw_plus_east_twi",
    ),
    PolicyOptionSpec(
        option_id="Option_2_Mothball_Swing_Reopen",
        option_group="Option_2",
        option_label="Option 2: Mothball AR for 2-Yr Swing, Reopen in 2030-31",
        description=(
            "Execute 2027-28 K redirect + Durham (2028-29) & Bridgeport (2029-30) swing at AR "
            "($2.5M portable savings), retain building, then reopen AR in 2030-31 once DC >95%."
        ),
        policy_tags="temporary_swing_reopen_2030;swing_site_ar;recommissioning_cost",
    ),
    PolicyOptionSpec(
        option_id="Option_3a_With_B2_Cascade",
        option_group="Option_3",
        option_label="Option 3a: Close AR, 50/50 Split + DC Portables (With B2 Cascade)",
        description=(
            "Close AR in 2028-29 with 50/50 Art Rutkin/Deer Creek split, full East 99W B2 cascade, "
            "and retain Deer Creek's 75 portable seats (600 effective LRFP cap)."
        ),
        closes_ar_permanently=True,
        retains_dc_75_portables=True,
        policy_tags="close_ar;50_50_split;dc_portables_600;with_99w_cascade",
    ),
    PolicyOptionSpec(
        option_id="Option_3b_Direct_West_No_Cascade",
        option_group="Option_3",
        option_label="Option 3b: Close AR, 50/50 Split + DC Portables (No B2 Cascade)",
        description=(
            "Close AR in 2028-29 with 50/50 Art Rutkin/Deer Creek split and retained 75 DC portable "
            "seats (600 cap), WITHOUT East 99W B2 boundary shifts."
        ),
        closes_ar_permanently=True,
        retains_dc_75_portables=True,
        policy_tags="close_ar;50_50_split;dc_portables_600;no_east_cascade",
    ),
    PolicyOptionSpec(
        option_id="Option_4_Alt_Closure_Mary_Woodward",
        option_group="Option_4",
        option_label="Option 4: Close 1979 Mary Woodward Instead of AR",
        description=(
            "Close 1979 Mary Woodward in 2028-29 (50% AR / 30% CFT / 20% Art Rutkin) + route 50% KT "
            "to AR. Blocked by $25M+ 2025 bond commitment and +2 split feeders."
        ),
        closes_mw_permanently=True,
        policy_tags="$25M_2025_bond_exposure;+2_split_feeders;alt_closure_mw",
    ),
    PolicyOptionSpec(
        option_id="Option_5A_Trigger_West_Redraw",
        option_group="Option_5",
        option_label="Option 5A: Delay Vote to 2029-30 -> Trigger West Redraw (KT >=60%)",
        description=(
            "Hold Status Quo through 2028-29 pending Nov 2026 forecast, 2026-27 ODE & 2026-28 KT "
            "closings; trigger Option 1 West Redraw in 2029-30 if KT realizes >=60%."
        ),
        policy_tags="no_closure;delay_to_2029_30;kt_trigger_ge60pct",
    ),
    PolicyOptionSpec(
        option_id="Option_5B_Trigger_Closure",
        option_group="Option_5",
        option_label="Option 5B: Delay Vote to 2029-30 -> Trigger Delayed Closure (KT <40%)",
        description=(
            "Hold Status Quo through 2028-29; if KT stalls <40%, execute 2029-30 K redirect and "
            "2030-31 AR closure with B2 cascade."
        ),
        closes_ar_permanently=True,
        policy_tags="delayed_closure_2030_31;delay_to_2029_30;kt_trigger_lt40pct",
    ),
)

OPTION_SPEC_MAP: Final[dict[str, PolicyOptionSpec]] = {o.option_id: o for o in OPTION_SPECS}


def _load_status_quo_components(
    processed_dir: Path,
) -> tuple[
    dict[str, dict[int, dict[str, pd.Series]]],
    dict[str, dict[int, dict[str, pd.Series]]],
    dict[int, dict[str, pd.Series]],
    pd.DataFrame,
    pd.DataFrame,
]:
    """Reconstruct (v1_part, housing_part) grade arrays per variant/year/school from processed files."""
    by_grade_v1 = pd.read_parquet(processed_dir / "v1_forecast_by_school_grade.parquet")
    v1_sq = _extract_status_quo_grades_by_variant(by_grade_v1, anchor="prelim_2026_27_anchor")
    v1_base_grades = v1_sq["Base"]
    base_2026_grades = v1_base_grades[2026]

    v2_summary = pd.read_parquet(processed_dir / "v2_forecast_k5_summary.parquet")
    sum_idx = v2_summary[v2_summary["entity_level"] == "school"].set_index(
        ["variant", "canonical_school_name", "fall_year"]
    )
    prelim_df = pd.read_parquet(processed_dir / "prelim_2026_27_enrollment.parquet")
    sc = pd.read_parquet(processed_dir / "school_capacities.parquet").set_index(
        "canonical_school_name"
    )

    v1_part_map: dict[str, dict[int, dict[str, pd.Series]]] = {v: {} for v in POLICY_VARIANTS}
    housing_part_map: dict[str, dict[int, dict[str, pd.Series]]] = {v: {} for v in POLICY_VARIANTS}

    for yr in ALL_V3_YEARS:
        for var in POLICY_VARIANTS:
            v1_part_map[var][yr] = {}
            housing_part_map[var][yr] = {}
            for s in CANONICAL_11_SCHOOLS:
                v1_ser = v1_base_grades[yr][s].copy()
                if var == "v2_Base_p90":
                    row_b = sum_idx.loc[("v2_Base", s, yr)]
                    base_pt = float(row_b["point_forecast"])
                    p90_val = float(row_b["p90"])
                    scale = p90_val / base_pt if base_pt > 0 else 1.0
                    excess = float(row_b["incremental_housing_yield_applied"])
                    v1_part_map[var][yr][s] = v1_ser * scale
                    housing_part_map[var][yr][s] = pd.Series(
                        (excess * scale) / 6.0, index=list(GRADES_K5), dtype=float
                    )
                else:
                    row_v = sum_idx.loc[(var, s, yr)]
                    excess = float(row_v["incremental_housing_yield_applied"])
                    v1_part_map[var][yr][s] = v1_ser
                    housing_part_map[var][yr][s] = pd.Series(
                        excess / 6.0, index=list(GRADES_K5), dtype=float
                    )

    return v1_part_map, housing_part_map, base_2026_grades, prelim_df, sc


def _apply_grade_transfers_with_stats(
    v1_part: dict[str, pd.Series],
    housing_part: dict[str, pd.Series],
    v1_flows: dict[tuple[str, str], dict[str, float]],
    housing_flows: dict[tuple[str, str], dict[str, float]],
) -> tuple[dict[str, float], dict[str, float], dict[str, float], float]:
    """Apply baseline & housing transfers separately while tracking outbound/inbound moves."""
    v1_hc = _apply_transfer_matrix(v1_part, v1_flows)
    h_hc = _apply_transfer_matrix(housing_part, housing_flows)
    tot_hc = {s: v1_hc[s] + h_hc[s] for s in CANONICAL_11_SCHOOLS}

    outbound = {s: 0.0 for s in CANONICAL_11_SCHOOLS}
    inbound = {s: 0.0 for s in CANONICAL_11_SCHOOLS}
    for part, flows in ((v1_part, v1_flows), (housing_part, housing_flows)):
        for (src, dst), gmap in flows.items():
            if src == dst:
                continue
            moved = sum(float(part[src][g]) * frac for g, frac in gmap.items())
            outbound[src] += moved
            inbound[dst] += moved

    gross_moved = float(sum(outbound.values()))
    return tot_hc, outbound, inbound, gross_moved


def _east_twi_flows_without_dc_tualatin(
    fall_year: int,
    base_2026_grades: dict[str, pd.Series],
    prelim_df: pd.DataFrame,
) -> dict[tuple[str, str], dict[str, float]]:
    """Extract B2's East/Central TWI & relief shifts (#1, #2, #7, #8, #9), omitting AR & #6."""
    b2 = _build_b2_transfer_matrix(fall_year, base_2026_grades, prelim_df)
    excluded = {
        ("Alberta Rider", "Art Rutkin"),
        ("Alberta Rider", "Deer Creek"),
        ("Deer Creek", "Tualatin"),
    }
    return {k: v for k, v in b2.items() if k not in excluded}


def _rebalanced_b2_flows(
    fall_year: int,
    base_2026_grades: dict[str, pd.Series],
    prelim_df: pd.DataFrame,
    ar_art_share: float = 0.50,
) -> dict[tuple[str, str], dict[str, float]]:
    """Build B2 transfer matrix with AR split rebalanced to ar_art_share / (1 - ar_art_share)."""
    flows = _build_b2_transfer_matrix(fall_year, base_2026_grades, prelim_df)
    if fall_year == 2027:
        flows[("Alberta Rider", "Art Rutkin")] = {"K": ar_art_share}
        flows[("Alberta Rider", "Deer Creek")] = {"K": 1.0 - ar_art_share}
    elif fall_year >= 2028:
        flows[("Alberta Rider", "Art Rutkin")] = {g: ar_art_share for g in GRADES_K5}
        flows[("Alberta Rider", "Deer Creek")] = {g: 1.0 - ar_art_share for g in GRADES_K5}
    return flows


def _option_flows_for_year(
    option_id: str,
    yr: int,
    base_2026_grades: dict[str, pd.Series],
    prelim_df: pd.DataFrame,
) -> tuple[dict[tuple[str, str], dict[str, float]], dict[tuple[str, str], dict[str, float]]]:
    """Return (v1_flows, housing_flows) for an option and fall_year."""
    all_g = {g: 1.0 for g in GRADES_K5}

    if option_id == "Status_Quo_Baseline":
        return {}, {}

    if option_id == "Option_0_TTSD_Proposed_B2":
        v1_f = _build_b2_transfer_matrix(yr, base_2026_grades, prelim_df)
        h_f: dict[tuple[str, str], dict[str, float]] = {}
        if yr == 2027:
            h_f[("Alberta Rider", "Art Rutkin")] = {"K": 53.0 / 154.0}
            h_f[("Alberta Rider", "Deer Creek")] = {"K": 101.0 / 154.0}
        elif yr >= 2028:
            h_f[("Alberta Rider", "Art Rutkin")] = {g: 53.0 / 154.0 for g in GRADES_K5}
            h_f[("Alberta Rider", "Deer Creek")] = {g: 101.0 / 154.0 for g in GRADES_K5}
        return v1_f, h_f

    if option_id == "Option_1_North_of_Beef_Bend":
        if yr < 2028:
            return {}, {}
        dc_nb_share = 618.0 / 2591.0
        dc_k3 = float(base_2026_grades["Deer Creek"][["K", "1", "2", "3"]].sum())
        p_dc_tua = min(1.0, 77.0 / max(dc_k3, 1.0))
        v1_f = {
            ("Deer Creek", "Alberta Rider"): {g: dc_nb_share for g in GRADES_K5},
            ("Deer Creek", "Tualatin"): {g: p_dc_tua for g in GRADES_K5},
        }
        h_f = {}
        return v1_f, h_f

    if option_id in (
        "Option_1_Keep_AR_West_Redraw",
        "Option_1_KT65_Sensitivity",
        "Option_1_KT100_Sensitivity",
    ):
        if yr < 2028:
            return {}, {}
        kt_share = {
            "Option_1_Keep_AR_West_Redraw": 0.75,
            "Option_1_KT65_Sensitivity": 0.65,
            "Option_1_KT100_Sensitivity": 1.00,
        }[option_id]
        v1_f = {
            ("Alberta Rider", "Mary Woodward"): {g: 0.20 for g in GRADES_K5},
            ("Deer Creek", "Alberta Rider"): {g: 0.05 for g in GRADES_K5},
        }
        h_f = {
            ("Alberta Rider", "Mary Woodward"): {g: 0.20 for g in GRADES_K5},
            ("Deer Creek", "Alberta Rider"): {g: kt_share for g in GRADES_K5},
        }
        return v1_f, h_f

    if option_id == "Option_1b_West_Redraw_Plus_TWI":
        v1_f = _east_twi_flows_without_dc_tualatin(yr, base_2026_grades, prelim_df)
        h_f = {}
        if yr >= 2028:
            h_f[("Deer Creek", "Alberta Rider")] = {g: 0.75 for g in GRADES_K5}
        return v1_f, h_f

    if option_id == "Option_2_Mothball_Swing_Reopen":
        if yr <= 2029:
            return _option_flows_for_year(
                "Option_0_TTSD_Proposed_B2", yr, base_2026_grades, prelim_df
            )
        # 2030-31+: AR reopens taking full AR zone + 75% KT; East TWI shifts stay; #6 DC->Tua unwound
        v1_f = _east_twi_flows_without_dc_tualatin(yr, base_2026_grades, prelim_df)
        h_f = {("Deer Creek", "Alberta Rider"): {g: 0.75 for g in GRADES_K5}}
        return v1_f, h_f

    if option_id == "Option_3a_With_B2_Cascade":
        v1_f = _rebalanced_b2_flows(yr, base_2026_grades, prelim_df, ar_art_share=0.50)
        h_f = {}
        if yr == 2027:
            h_f[("Alberta Rider", "Art Rutkin")] = {"K": 0.50}
            h_f[("Alberta Rider", "Deer Creek")] = {"K": 0.50}
        elif yr >= 2028:
            h_f[("Alberta Rider", "Art Rutkin")] = {g: 0.50 for g in GRADES_K5}
            h_f[("Alberta Rider", "Deer Creek")] = {g: 0.50 for g in GRADES_K5}
        return v1_f, h_f

    if option_id == "Option_3b_Direct_West_No_Cascade":
        v1_f = {}
        h_f = {}
        if yr == 2027:
            v1_f = {
                ("Alberta Rider", "Art Rutkin"): {"K": 0.50},
                ("Alberta Rider", "Deer Creek"): {"K": 0.50},
            }
            h_f = {
                ("Alberta Rider", "Art Rutkin"): {"K": 0.50},
                ("Alberta Rider", "Deer Creek"): {"K": 0.50},
            }
        elif yr >= 2028:
            v1_f = {
                ("Alberta Rider", "Art Rutkin"): {g: 0.50 for g in GRADES_K5},
                ("Alberta Rider", "Deer Creek"): {g: 0.50 for g in GRADES_K5},
            }
            h_f = {
                ("Alberta Rider", "Art Rutkin"): {g: 0.50 for g in GRADES_K5},
                ("Alberta Rider", "Deer Creek"): {g: 0.50 for g in GRADES_K5},
            }
        return v1_f, h_f

    if option_id == "Option_4_Alt_Closure_Mary_Woodward":
        v1_f = {}
        h_f = {}
        if yr == 2027:
            v1_f = {
                ("Mary Woodward", "Alberta Rider"): {"K": 0.50},
                ("Mary Woodward", "Charles F. Tigard"): {"K": 0.30},
                ("Mary Woodward", "Art Rutkin"): {"K": 0.20},
            }
        elif yr >= 2028:
            v1_f = {
                ("Mary Woodward", "Alberta Rider"): {g: 0.50 for g in GRADES_K5},
                ("Mary Woodward", "Charles F. Tigard"): {g: 0.30 for g in GRADES_K5},
                ("Mary Woodward", "Art Rutkin"): {g: 0.20 for g in GRADES_K5},
            }
            h_f = {
                ("Mary Woodward", "Alberta Rider"): {g: 0.50 for g in GRADES_K5},
                ("Mary Woodward", "Charles F. Tigard"): {g: 0.30 for g in GRADES_K5},
                ("Mary Woodward", "Art Rutkin"): {g: 0.20 for g in GRADES_K5},
                ("Deer Creek", "Alberta Rider"): {g: 0.50 for g in GRADES_K5},
            }
        return v1_f, h_f

    if option_id == "Option_5A_Trigger_West_Redraw":
        if yr <= 2028:
            return {}, {}
        return _option_flows_for_year(
            "Option_1_Keep_AR_West_Redraw", yr, base_2026_grades, prelim_df
        )

    if option_id == "Option_5B_Trigger_Closure":
        if yr <= 2028:
            return {}, {}
        # Shift B2 schedule by +2 years (2029-30 K redirect, 2030-31 closure)
        return _option_flows_for_year(
            "Option_0_TTSD_Proposed_B2", yr - 2, base_2026_grades, prelim_df
        )

    _ = all_g
    raise ValueError(f"Unknown option_id: {option_id}")


def _school_closed_flag(option_id: str, school: str, yr: int) -> bool:
    if option_id == "Option_1_North_of_Beef_Bend":
        if yr < 2028:
            return {}, {}
        dc_nb_share = 618.0 / 2591.0
        dc_k3 = float(base_2026_grades["Deer Creek"][["K", "1", "2", "3"]].sum())
        p_dc_tua = min(1.0, 77.0 / max(dc_k3, 1.0))
        v1_f = {
            ("Deer Creek", "Alberta Rider"): {g: dc_nb_share for g in GRADES_K5},
            ("Deer Creek", "Tualatin"): {g: p_dc_tua for g in GRADES_K5},
        }
        h_f = {}
        return v1_f, h_f

    if option_id in (
        "Option_0_TTSD_Proposed_B2",
        "Option_3a_With_B2_Cascade",
        "Option_3b_Direct_West_No_Cascade",
    ):
        return school == "Alberta Rider" and yr >= 2028
    if option_id == "Option_2_Mothball_Swing_Reopen":
        return school == "Alberta Rider" and yr in (2028, 2029)
    if option_id == "Option_4_Alt_Closure_Mary_Woodward":
        return school == "Mary Woodward" and yr >= 2028
    if option_id == "Option_5B_Trigger_Closure":
        return school == "Alberta Rider" and yr >= 2030
    return False


def _swing_annotation(
    option_id: str,
    school: str,
    yr: int,
    headcount: float,
    ar_cap_closure: float,
) -> tuple[bool, str, float, str]:
    """Return (is_swing_host, swing_occupant_school, swing_util_pct, note)."""
    uses_ar_swing = option_id in (
        "Option_0_TTSD_Proposed_B2",
        "Option_2_Mothball_Swing_Reopen",
        "Option_3a_With_B2_Cascade",
        "Option_3b_Direct_West_No_Cascade",
    )
    if not uses_ar_swing:
        return False, "", float("nan"), ""
    if yr == 2028 and school == "Alberta Rider":
        return True, "Durham", float("nan"), "Closed as neighborhood school; hosts Durham ES 2028-29 swing space."
    if yr == 2029 and school == "Alberta Rider":
        return True, "Bridgeport", float("nan"), "Closed as neighborhood school; hosts Bridgeport ES 2029-30 swing space."
    if yr == 2028 and school == "Durham":
        u_sw = 100.0 * headcount / ar_cap_closure
        return False, "Durham_at_AR", u_sw, f"2028-29 Durham Swing Space at AR (cap=500): {headcount:.1f} ({u_sw:.1f}%)."
    if yr == 2029 and school == "Bridgeport":
        u_sw = 100.0 * headcount / ar_cap_closure
        return False, "Bridgeport_at_AR", u_sw, f"2029-30 Bridgeport Swing Space at AR (cap=500): {headcount:.1f} ({u_sw:.1f}%)."
    return False, "", float("nan"), ""


def build_policy_options_comparison(
    processed_dir: Path = PROCESSED_DIR,
) -> pd.DataFrame:
    """Task 1: Quantify all 6 concrete policy options + sensitivities across 5 forecast variants."""
    v1_part_map, housing_part_map, base_2026_grades, prelim_df, sc = _load_status_quo_components(
        processed_dir
    )
    ar_cap_closure = float(sc.loc["Alberta Rider", "closure_functional_capacity"])

    school_rows: list[dict[str, Any]] = []
    summary_rows: list[dict[str, Any]] = []

    for opt in OPTION_SPECS:
        for var in POLICY_VARIANTS:
            # First pass computes all years so we can attach exact 2028-29 reassigned headcounts
            yearly_data: dict[int, tuple[dict[str, float], dict[str, float], dict[str, float], float]] = {}
            for yr in ALL_V3_YEARS:
                v1_f, h_f = _option_flows_for_year(opt.option_id, yr, base_2026_grades, prelim_df)
                tot_hc, out_b, in_b, gross_mv = _apply_grade_transfers_with_stats(
                    v1_part_map[var][yr],
                    housing_part_map[var][yr],
                    v1_f,
                    h_f,
                )
                yearly_data[yr] = (tot_hc, out_b, in_b, gross_mv)

            out_28_by_school = yearly_data[2028][1]
            reassigned_2028_29_tot = yearly_data[2028][3]

            for yr in ALL_V3_YEARS:
                sy = FORECAST_SCHOOL_YEARS[yr]
                tot_hc, out_b, in_b, gross_mv = yearly_data[yr]
                sq_grades = {
                    s: v1_part_map[var][yr][s] + housing_part_map[var][yr][s]
                    for s in CANONICAL_11_SCHOOLS
                }
                sq_tot_dist = float(sum(sq_grades[s].sum() for s in CANONICAL_11_SCHOOLS))
                opt_tot_dist = float(sum(tot_hc.values()))
                cons_diff = opt_tot_dist - sq_tot_dist
                if abs(cons_diff) > 1e-6:
                    raise AssertionError(
                        f"Conservation violated in {opt.option_id}/{var}/{yr}: diff={cons_diff}"
                    )

                cnt = {
                    "c85": 0, "c95": 0, "c100": 0, "c65": 0,
                    "e85": 0, "e95": 0, "e100": 0, "e65": 0,
                    "lm85": 0, "lm95": 0, "lm100": 0, "lm65": 0,
                    "lp85": 0, "lp95": 0, "lp100": 0, "lp65": 0,
                }
                open_caps = {"c": 0.0, "e": 0.0, "lm": 0.0, "lp": 0.0}
                closed_names: list[str] = []

                for s in CANONICAL_11_SCHOOLS:
                    hc = float(tot_hc[s])
                    sq_hc = float(sq_grades[s].sum())
                    v1_hc = float(v1_part_map[var][yr][s].sum())
                    h_sq = float(housing_part_map[var][yr][s].sum())

                    cap_c = float(sc.loc[s, "closure_functional_capacity"])
                    cap_e = (
                        float(sc.loc[s, "lrfp_2024_capacity_with_portables"])
                        if (opt.retains_dc_75_portables and s == "Deer Creek")
                        else cap_c
                    )
                    cap_lm = float(sc.loc[s, "lrfp_2024_main_building_capacity"])
                    cap_lp = float(sc.loc[s, "lrfp_2024_capacity_with_portables"])

                    is_closed = _school_closed_flag(opt.option_id, s, yr)
                    if is_closed:
                        closed_names.append(s)
                        u_c = u_e = u_lm = u_lp = 0.0
                    else:
                        open_caps["c"] += cap_c
                        open_caps["e"] += cap_e
                        open_caps["lm"] += cap_lm
                        open_caps["lp"] += cap_lp
                        u_c = 100.0 * hc / cap_c
                        u_e = 100.0 * hc / cap_e
                        u_lm = 100.0 * hc / cap_lm
                        u_lp = 100.0 * hc / cap_lp

                        for pfx, uval in (("c", u_c), ("e", u_e), ("lm", u_lm), ("lp", u_lp)):
                            if uval >= 85.0:
                                cnt[f"{pfx}85"] += 1
                            if uval >= 95.0:
                                cnt[f"{pfx}95"] += 1
                            if uval >= 100.0:
                                cnt[f"{pfx}100"] += 1
                            if uval <= 65.0:
                                cnt[f"{pfx}65"] += 1

                    is_sw, sw_occ, sw_util, sw_note = _swing_annotation(
                        opt.option_id, s, yr, hc, ar_cap_closure
                    )
                    note = sw_note
                    if opt.option_id == "Option_2_Mothball_Swing_Reopen" and yr >= 2030 and s == "Alberta Rider":
                        note = "Reopened in 2030-31 as neighborhood school serving AR zone + 75% KT growth."
                    elif opt.option_id == "Option_4_Alt_Closure_Mary_Woodward" and is_closed:
                        note = "Closed in 2028-29; blocked by $25M 2025 bond commitment & +2 split feeders."

                    school_rows.append(
                        {
                            "record_type": "school_utilization",
                            "option_id": opt.option_id,
                            "option_group": opt.option_group,
                            "option_label": opt.option_label,
                            "variant": var,
                            "canonical_school_name": s,
                            "school_year": sy,
                            "fall_year": yr,
                            "headcount": hc,
                            "status_quo_headcount": sq_hc,
                            "v1_base_status_quo_headcount": v1_hc,
                            "incremental_housing_yield_sq": h_sq,
                            "net_transfer_headcount": hc - sq_hc,
                            "gross_outbound_reassigned_headcount": float(out_b[s]),
                            "gross_inbound_reassigned_headcount": float(in_b[s]),
                            "reassigned_students_2028_29": float(out_28_by_school[s]),
                            "reassigned_students_year": float(out_b[s]),
                            "district_total_headcount": opt_tot_dist,
                            "status_quo_district_total": sq_tot_dist,
                            "conservation_diff": cons_diff,
                            "is_school_closed": is_closed,
                            "open_schools_count": pd.NA,
                            "closed_schools_count": pd.NA,
                            "closed_school_names": s if is_closed else "",
                            "is_swing_host": is_sw,
                            "swing_occupant_school": sw_occ,
                            "swing_site_ar_facility_util_pct": sw_util,
                            "closure_functional_capacity": cap_c,
                            "utilization_closure_pct": u_c,
                            "headroom_closure": cap_c - hc if not is_closed else 0.0,
                            "breach_85_closure": (not is_closed) and (u_c >= 85.0),
                            "breach_95_closure": (not is_closed) and (u_c >= 95.0),
                            "breach_100_closure": (not is_closed) and (u_c >= 100.0),
                            "under_or_eq_65_closure": (not is_closed) and (u_c <= 65.0),
                            "effective_operating_capacity": cap_e,
                            "utilization_effective_pct": u_e,
                            "lrfp_2024_main_building_capacity": cap_lm,
                            "utilization_lrfp_main_pct": u_lm,
                            "breach_85_lrfp_main": (not is_closed) and (u_lm >= 85.0),
                            "breach_95_lrfp_main": (not is_closed) and (u_lm >= 95.0),
                            "breach_100_lrfp_main": (not is_closed) and (u_lm >= 100.0),
                            "lrfp_2024_capacity_with_portables": cap_lp,
                            "utilization_lrfp_with_portables_pct": u_lp,
                            "breach_85_lrfp_portables": (not is_closed) and (u_lp >= 85.0),
                            "breach_95_lrfp_portables": (not is_closed) and (u_lp >= 95.0),
                            "breach_100_lrfp_portables": (not is_closed) and (u_lp >= 100.0),
                            "schools_ge_85_closure": pd.NA,
                            "schools_ge_95_closure": pd.NA,
                            "schools_ge_100_closure": pd.NA,
                            "schools_le_65_closure": pd.NA,
                            "schools_ge_85_effective": pd.NA,
                            "schools_ge_95_effective": pd.NA,
                            "schools_ge_100_effective": pd.NA,
                            "schools_le_65_effective": pd.NA,
                            "schools_ge_85_lrfp_main": pd.NA,
                            "schools_ge_95_lrfp_main": pd.NA,
                            "schools_ge_100_lrfp_main": pd.NA,
                            "schools_le_65_lrfp_main": pd.NA,
                            "schools_ge_85_lrfp_portables": pd.NA,
                            "schools_ge_95_lrfp_portables": pd.NA,
                            "schools_ge_100_lrfp_portables": pd.NA,
                            "schools_le_65_lrfp_portables": pd.NA,
                            "policy_tags": opt.policy_tags,
                            "data_status": "scenario_estimate",
                            "notes": note,
                        }
                    )

                summary_rows.append(
                    {
                        "record_type": "option_summary",
                        "option_id": opt.option_id,
                        "option_group": opt.option_group,
                        "option_label": opt.option_label,
                        "variant": var,
                        "canonical_school_name": "District Neighborhood K-5",
                        "school_year": sy,
                        "fall_year": yr,
                        "headcount": opt_tot_dist,
                        "status_quo_headcount": sq_tot_dist,
                        "v1_base_status_quo_headcount": float(
                            sum(v1_part_map[var][yr][s].sum() for s in CANONICAL_11_SCHOOLS)
                        ),
                        "incremental_housing_yield_sq": float(
                            sum(housing_part_map[var][yr][s].sum() for s in CANONICAL_11_SCHOOLS)
                        ),
                        "net_transfer_headcount": 0.0,
                        "gross_outbound_reassigned_headcount": gross_mv,
                        "gross_inbound_reassigned_headcount": gross_mv,
                        "reassigned_students_2028_29": reassigned_2028_29_tot,
                        "reassigned_students_year": gross_mv,
                        "district_total_headcount": opt_tot_dist,
                        "status_quo_district_total": sq_tot_dist,
                        "conservation_diff": cons_diff,
                        "is_school_closed": len(closed_names) > 0,
                        "open_schools_count": len(CANONICAL_11_SCHOOLS) - len(closed_names),
                        "closed_schools_count": len(closed_names),
                        "closed_school_names": ", ".join(closed_names),
                        "is_swing_host": False,
                        "swing_occupant_school": "",
                        "swing_site_ar_facility_util_pct": float("nan"),
                        "closure_functional_capacity": open_caps["c"],
                        "utilization_closure_pct": 100.0 * opt_tot_dist / open_caps["c"],
                        "headroom_closure": open_caps["c"] - opt_tot_dist,
                        "breach_85_closure": pd.NA,
                        "breach_95_closure": pd.NA,
                        "breach_100_closure": pd.NA,
                        "under_or_eq_65_closure": pd.NA,
                        "effective_operating_capacity": open_caps["e"],
                        "utilization_effective_pct": 100.0 * opt_tot_dist / open_caps["e"],
                        "lrfp_2024_main_building_capacity": open_caps["lm"],
                        "utilization_lrfp_main_pct": 100.0 * opt_tot_dist / open_caps["lm"],
                        "breach_85_lrfp_main": pd.NA,
                        "breach_95_lrfp_main": pd.NA,
                        "breach_100_lrfp_main": pd.NA,
                        "lrfp_2024_capacity_with_portables": open_caps["lp"],
                        "utilization_lrfp_with_portables_pct": 100.0 * opt_tot_dist / open_caps["lp"],
                        "breach_85_lrfp_portables": pd.NA,
                        "breach_95_lrfp_portables": pd.NA,
                        "breach_100_lrfp_portables": pd.NA,
                        "schools_ge_85_closure": cnt["c85"],
                        "schools_ge_95_closure": cnt["c95"],
                        "schools_ge_100_closure": cnt["c100"],
                        "schools_le_65_closure": cnt["c65"],
                        "schools_ge_85_effective": cnt["e85"],
                        "schools_ge_95_effective": cnt["e95"],
                        "schools_ge_100_effective": cnt["e100"],
                        "schools_le_65_effective": cnt["e65"],
                        "schools_ge_85_lrfp_main": cnt["lm85"],
                        "schools_ge_95_lrfp_main": cnt["lm95"],
                        "schools_ge_100_lrfp_main": cnt["lm100"],
                        "schools_le_65_lrfp_main": cnt["lm65"],
                        "schools_ge_85_lrfp_portables": cnt["lp85"],
                        "schools_ge_95_lrfp_portables": cnt["lp95"],
                        "schools_ge_100_lrfp_portables": cnt["lp100"],
                        "schools_le_65_lrfp_portables": cnt["lp65"],
                        "policy_tags": opt.policy_tags,
                        "data_status": "scenario_estimate",
                        "notes": opt.description,
                    }
                )

    df = pd.DataFrame(school_rows + summary_rows)
    bool_cols = [
        "is_school_closed",
        "is_swing_host",
        "breach_85_closure",
        "breach_95_closure",
        "breach_100_closure",
        "under_or_eq_65_closure",
        "breach_85_lrfp_main",
        "breach_95_lrfp_main",
        "breach_100_lrfp_main",
        "breach_85_lrfp_portables",
        "breach_95_lrfp_portables",
        "breach_100_lrfp_portables",
    ]
    for col in bool_cols:
        df[col] = df[col].astype("boolean")
    int_cols = [
        "fall_year",
        "open_schools_count",
        "closed_schools_count",
        "schools_ge_85_closure",
        "schools_ge_95_closure",
        "schools_ge_100_closure",
        "schools_le_65_closure",
        "schools_ge_85_effective",
        "schools_ge_95_effective",
        "schools_ge_100_effective",
        "schools_le_65_effective",
        "schools_ge_85_lrfp_main",
        "schools_ge_95_lrfp_main",
        "schools_ge_100_lrfp_main",
        "schools_le_65_lrfp_main",
        "schools_ge_85_lrfp_portables",
        "schools_ge_95_lrfp_portables",
        "schools_ge_100_lrfp_portables",
        "schools_le_65_lrfp_portables",
    ]
    for col in int_cols:
        df[col] = df[col].astype("Int64")
    return df


def build_long_range_2036_outlook(
    processed_dir: Path = PROCESSED_DIR,
) -> pd.DataFrame:
    """Task 2: Extend K-5 outlook 2032-33..2036-37 under Low/Base/High RT 2.0 + KT concept pacing."""
    inputs = load_model_inputs(processed_dir)
    fitted_25 = fit_all_models_at_origin(inputs, origin_year=2025, max_horizon=11)
    eb = fitted_25["models"]["gpr_empirical_bayes"]
    births = fitted_25["births"].copy()
    for yr in range(2026, 2033):
        births.loc[yr] = float(births.loc[2025])

    pre_sch = (
        inputs.prelim_2026_27[inputs.prelim_2026_27["school_category"] == "neighborhood_elem"]
        .set_index("canonical_school_name")["enrollment"]
        .astype(float)
    )
    aud_base_26 = _roll_school_matrix(
        start_grades=fitted_25["obs_school_origin"],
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
        target_years=list(range(2026, 2037)),
        births=births,
        k_cap=kcap_pre,
        k_shares=ksh_pre,
        school_gprs=eb["school_gpr"],
        delta_k_cap=0.0,
        delta_gpr=0.0,
    )

    ys = pd.read_parquet(processed_dir / "v2_housing_yield_schedule.parquet")
    pr = ys[ys["record_type"] == "project_audit_detail"].copy()
    s2 = pd.read_parquet(processed_dir / "v2_forecast_k5_summary.parquet")
    s2_idx = s2[s2["entity_level"] == "school"].set_index(
        ["variant", "canonical_school_name", "fall_year"]
    )
    ys_sched = ys[
        (ys["record_type"] == "school_year_schedule") & (ys["entity_level"] == "school")
    ].set_index(["regime", "canonical_school_name", "fall_year"])
    hs = pd.read_parquet(processed_dir / "housing_stock_and_turnover.parquet")
    base_sfr = (
        hs[hs["row_type"] == "school"]
        .set_index("canonical_school_name")["sfr_avg_annual_2016_2025"]
        .to_dict()
    )
    sc = pd.read_parquet(processed_dir / "school_capacities.parquet").set_index(
        "canonical_school_name"
    )
    claims = json.loads((processed_dir / "closure_report_claims.json").read_text(encoding="utf-8"))
    map02 = next(
        c["metrics"] for c in claims["claims"] if c["claim_id"] == "map_02_post_closure_projections_2028_to_2036"
    )

    # Parse TTSD p.54 benchmark lookup by (canonical_school_name, school_year)
    ttsd_bench: dict[tuple[str, str], tuple[float, float]] = {}
    west_p54_schools = ("Art Rutkin", "Deer Creek", "Mary Woodward")
    for s_obj in map02["schools"]:
        sname = str(s_obj["school"])
        cap_s = float(sc.loc[sname, "closure_functional_capacity"]) if sname in sc.index else np.nan
        for sy in (
            "2028-29", "2029-30", "2030-31", "2031-32",
            "2032-33", "2033-34", "2034-35", "2035-36", "2036-37",
        ):
            val = float(s_obj[sy])
            util_v = 100.0 * val / cap_s if pd.notna(cap_s) and cap_s > 0 else np.nan
            ttsd_bench[(sname, sy)] = (val, util_v)
    for sy in (
        "2028-29", "2029-30", "2030-31", "2031-32",
        "2032-33", "2033-34", "2034-35", "2035-36", "2036-37",
    ):
        w_sum = sum(ttsd_bench[(s, sy)][0] for s in west_p54_schools)
        ttsd_bench[("West-Side Total", sy)] = (w_sum, 100.0 * w_sum / 1600.0)
        d_tot = float(sum(float(s_obj[sy]) for s_obj in map02["schools"]))
        ttsd_bench[("District Neighborhood K-5", sy)] = (d_tot, 100.0 * d_tot / 5350.0)

    # Scenario definitions grounded in FLO pipeline ranges (RT 2.0: 3,000-4,500; KT: 2,000-2,500)
    scenarios = (
        {
            "scenario": "Low",
            "v2_variant": "v2_Conservative",
            "regime": "Conservative",
            "rt2_total_units": 3000.0,
            "kt_total_units": 2000.0,
            "annual_concept_pace": 0.03,   # 15% over 2032-2036
            "concept_sgr": 0.1215,         # FLO active 51.5% SF / 48.5% MF blend
            "pacing_note": "Slow concept permitting: 3%/yr (15% built 2032-36), FLO 51.5% SF SGR 0.1215.",
        },
        {
            "scenario": "Base",
            "v2_variant": "v2_Base",
            "regime": "Base",
            "rt2_total_units": 3750.0,
            "kt_total_units": 2250.0,
            "annual_concept_pace": 0.06,   # 30% over 2032-2036
            "concept_sgr": 0.1350,         # 65% SF @ 0.17 + 35% MF @ 0.07
            "pacing_note": "Moderate Phase 1/2 buildout: 6%/yr (30% built 2032-36), 65% SF SGR 0.1350.",
        },
        {
            "scenario": "High",
            "v2_variant": "v2_Aggressive",
            "regime": "Aggressive",
            "rt2_total_units": 4500.0,
            "kt_total_units": 2500.0,
            "annual_concept_pace": 0.10,   # +50% over 2032-2036 on top of 2030-31 Phase 1
            "concept_sgr": 0.1450,         # 75% SF @ 0.17 + 25% MF @ 0.07
            "pacing_note": "Rapid RT 2.0/KT buildout: 2030-31 Phase 1 + 10%/yr (2032-36), 75% SF SGR 0.1450.",
        },
    )

    west_cap_with_ar = 2100.0     # 500 + 625 + 525 + 450
    west_cap_without_ar = 1600.0  # 625 + 525 + 450
    rows: list[dict[str, Any]] = []

    for spec in scenarios:
        reg = spec["regime"]
        v2_var = spec["v2_variant"]
        rt2_tot = spec["rt2_total_units"]
        kt_tot = spec["kt_total_units"]
        pace = spec["annual_concept_pace"]
        sgr_c = spec["concept_sgr"]

        cum_exc = {
            s: float(s2_idx.loc[(v2_var, s, 2031), "incremental_housing_yield_applied"])
            for s in CANONICAL_11_SCHOOLS
        }
        rem_nonc_k5 = (
            pr[(pr["regime"] == reg) & (~pr["is_concept_only"])]
            .groupby("canonical_school_name")
            .apply(
                lambda x: float((x["unbuilt_units_remaining_2031_32"] * x["sgr_k5_applied"]).sum()),
                include_groups=False,
            )
            .to_dict()
        )
        cum_rt2_units = float(
            pr[(pr["regime"] == reg) & (pr["development_name"] == "River Terrace 2.0")][
                "cum_units_completed_2027_2031"
            ].sum()
        )
        cum_kt_units = float(
            pr[(pr["regime"] == reg) & (pr["canonical_school_name"] == "Deer Creek") & (pr["is_concept_only"])][
                "cum_units_completed_2027_2031"
            ].sum()
        )
        cum_rt2_k5 = float(
            ys_sched.loc[(reg, "Art Rutkin", 2031), "cum_concept_k5_yield"]
        )
        cum_kt_k5 = float(
            ys_sched.loc[(reg, "Deer Creek", 2031), "cum_concept_k5_yield"]
        )

        for yr in EXTENDED_YEARS:
            sy = EXTENDED_SCHOOL_YEARS[yr]
            if yr >= 2032:
                add_rt2_u = min(max(0.0, rt2_tot - cum_rt2_units), rt2_tot * pace)
                add_kt_u = min(max(0.0, kt_tot - cum_kt_units), kt_tot * pace)
                cum_rt2_units += add_rt2_u
                cum_kt_units += add_kt_u
                cum_rt2_k5 += add_rt2_u * sgr_c
                cum_kt_k5 += add_kt_u * sgr_c

                for s in CANONICAL_11_SCHOOLS:
                    ann_active_k5 = rem_nonc_k5.get(s, 0.0) / 5.0
                    ann_concept_k5 = (
                        add_rt2_u * sgr_c if s == "Art Rutkin"
                        else add_kt_u * sgr_c if s == "Deer Creek"
                        else 0.0
                    )
                    ann_gross = ann_active_k5 + ann_concept_k5
                    ann_base_k5 = float(base_sfr[s]) * 0.17
                    cum_exc[s] += max(0.0, ann_gross - ann_base_k5)

            school_v1 = {s: float(v1_mat[yr][s].sum()) for s in CANONICAL_11_SCHOOLS}
            school_tot = {s: school_v1[s] + cum_exc[s] for s in CANONICAL_11_SCHOOLS}

            for entity_lvl, entity_name in (
                [("school", s) for s in WEST_SIDE_SCHOOLS]
                + [("west_side_total", "West-Side Total")]
                + [("district_neighborhood", "District Neighborhood K-5")]
            ):
                if entity_lvl == "school":
                    v1_val = school_v1[entity_name]
                    exc_val = cum_exc[entity_name]
                    tot_val = school_tot[entity_name]
                    cap_val = float(sc.loc[entity_name, "closure_functional_capacity"])
                    u_with_ar = 100.0 * tot_val / cap_val
                    hr_with_ar = cap_val - tot_val
                    u_no_ar = np.nan if entity_name == "Alberta Rider" else u_with_ar
                    hr_no_ar = np.nan if entity_name == "Alberta Rider" else hr_with_ar
                    rt2_u_b = cum_rt2_units if entity_name == "Art Rutkin" else 0.0
                    kt_u_b = cum_kt_units if entity_name == "Deer Creek" else 0.0
                    c_k5 = (
                        cum_rt2_k5 if entity_name == "Art Rutkin"
                        else cum_kt_k5 if entity_name == "Deer Creek"
                        else 0.0
                    )
                elif entity_lvl == "west_side_total":
                    v1_val = float(sum(school_v1[s] for s in WEST_SIDE_SCHOOLS))
                    exc_val = float(sum(cum_exc[s] for s in WEST_SIDE_SCHOOLS))
                    tot_val = float(sum(school_tot[s] for s in WEST_SIDE_SCHOOLS))
                    cap_val = west_cap_with_ar
                    u_with_ar = 100.0 * tot_val / west_cap_with_ar
                    hr_with_ar = west_cap_with_ar - tot_val
                    u_no_ar = 100.0 * tot_val / west_cap_without_ar
                    hr_no_ar = west_cap_without_ar - tot_val
                    rt2_u_b = cum_rt2_units
                    kt_u_b = cum_kt_units
                    c_k5 = cum_rt2_k5 + cum_kt_k5
                else:
                    v1_val = float(sum(school_v1.values()))
                    exc_val = float(sum(cum_exc.values()))
                    tot_val = float(sum(school_tot.values()))
                    cap_val = 5850.0
                    u_with_ar = 100.0 * tot_val / 5850.0
                    hr_with_ar = 5850.0 - tot_val
                    u_no_ar = 100.0 * tot_val / 5350.0
                    hr_no_ar = 5350.0 - tot_val
                    rt2_u_b = cum_rt2_units
                    kt_u_b = cum_kt_units
                    c_k5 = cum_rt2_k5 + cum_kt_k5

                ttsd_hc, ttsd_u = ttsd_bench.get((entity_name, sy), (np.nan, np.nan))
                unbuilt_c_u = (rt2_tot - cum_rt2_units) + (kt_tot - cum_kt_units)
                rows.append(
                    {
                        "record_type": "long_range_projection",
                        "scenario": spec["scenario"],
                        "entity_level": entity_lvl,
                        "canonical_school_name": entity_name,
                        "school_year": sy,
                        "fall_year": yr,
                        "is_extended_horizon": yr >= 2032,
                        "v1_demographic_baseline": v1_val,
                        "cum_incremental_housing_excess": exc_val,
                        "projected_enrollment": tot_val,
                        "capacity_with_ar": cap_val,
                        "utilization_with_ar_pct": u_with_ar,
                        "headroom_with_ar": hr_with_ar,
                        "west_capacity_without_ar": west_cap_without_ar if entity_lvl == "west_side_total" else np.nan,
                        "utilization_without_ar_pct": u_no_ar,
                        "headroom_without_ar": hr_no_ar,
                        "rt2_total_units_assumption": rt2_tot,
                        "kt_total_units_assumption": kt_tot,
                        "concept_sgr_k5_applied": sgr_c,
                        "cum_rt2_units_built": rt2_u_b,
                        "cum_kt_concept_units_built": kt_u_b,
                        "cum_concept_k5_yield": c_k5,
                        "unbuilt_concept_units_post_2036": unbuilt_c_u if entity_lvl in ("west_side_total", "district_neighborhood") else np.nan,
                        "unbuilt_concept_k5_post_2036_est": unbuilt_c_u * sgr_c if entity_lvl in ("west_side_total", "district_neighborhood") else np.nan,
                        "ttsd_p54_benchmark_headcount": ttsd_hc,
                        "ttsd_p54_benchmark_util_pct": ttsd_u,
                        "diff_vs_ttsd_p54": tot_val - ttsd_hc if pd.notna(ttsd_hc) else np.nan,
                        "data_status": "scenario_estimate",
                        "notes": spec["pacing_note"],
                    }
                )

    df = pd.DataFrame(rows)
    df["fall_year"] = df["fall_year"].astype("Int64")
    df["is_extended_horizon"] = df["is_extended_horizon"].astype("boolean")
    return df


def _split_grade_metrics_for_school(
    school_total: float,
    shares: dict[str, float],
    functional_rooms: int,
) -> dict[str, Any]:
    """Compute grade-scaled counts, classroom sections, class sizes, and split-grade risk."""
    grades = {g: float(school_total * shares[g]) for g in GRADES_K5}
    secs_per_grade = [math.ceil(grades[g] / 25.0) if grades[g] > 0 else 0 for g in GRADES_K5]
    secs_single = int(sum(secs_per_grade))
    secs_opt_split = int(math.ceil(school_total / 25.0)) if school_total > 0 else 0
    mean_cs = float(school_total / secs_single) if secs_single > 0 else 0.0
    mean_cs_opt = float(school_total / secs_opt_split) if secs_opt_split > 0 else 0.0

    small_lt38 = sum(1 for g in GRADES_K5 if grades[g] < 38.0)
    awkward_band = sum(
        1
        for g in GRADES_K5
        if (grades[g] < 19.0) or (25.0 < grades[g] < 38.0) or (50.0 < grades[g] < 63.0)
    )
    awkward_51_62 = sum(1 for g in GRADES_K5 if 50.0 < grades[g] < 63.0)
    split_gap = max(0, secs_single - secs_opt_split)
    # Transparent composite score: small cohorts (<38) + awkward staffing bands + split gap
    pressure_score = 2.0 * float(small_lt38) + 1.0 * float(awkward_51_62) + 0.5 * float(split_gap)

    return {
        "n_K": grades["K"],
        "n_1": grades["1"],
        "n_2": grades["2"],
        "n_3": grades["3"],
        "n_4": grades["4"],
        "n_5": grades["5"],
        "sections_single_grade_ceil25": secs_single,
        "sections_optimal_split": secs_opt_split,
        "closure_k5_classrooms_implied": functional_rooms,
        "sections_over_functional_rooms": max(0, secs_single - functional_rooms),
        "implied_mean_class_size": mean_cs,
        "implied_mean_class_size_optimal_split": mean_cs_opt,
        "small_grades_lt38_count": int(small_lt38),
        "awkward_remainder_grades_count": int(awkward_band),
        "split_grade_pressure_score": pressure_score,
    }


def _build_10yr_financial_tradeoffs(
    policy_df: pd.DataFrame,
) -> list[dict[str, Any]]:
    """Build 10-year (2027-2036) financial & capital tradeoff table per option."""
    u_v2b = policy_df[
        (policy_df["record_type"] == "school_utilization") & (policy_df["variant"] == "v2_Base")
    ]
    sum_v2b = policy_df[
        (policy_df["record_type"] == "option_summary") & (policy_df["variant"] == "v2_Base")
    ]

    fin_rows: list[dict[str, Any]] = []
    for opt in OPTION_SPECS:
        oid = opt.option_id
        opt_u = u_v2b[u_v2b["option_id"] == oid]
        opt_s = sum_v2b[sum_v2b["option_id"] == oid].set_index("fall_year")

        # Determine closure years in 10-yr window (2027-28..2036-37)
        if oid in ("Option_0_TTSD_Proposed_B2", "Option_3a_With_B2_Cascade", "Option_3b_Direct_West_No_Cascade", "Option_4_Alt_Closure_Mary_Woodward"):
            closure_yrs = 9  # 2028-29..2036-37
        elif oid == "Option_2_Mothball_Swing_Reopen":
            closure_yrs = 2  # 2028-29..2029-30 swing only before 2030-31 reopen
        elif oid == "Option_5B_Trigger_Closure":
            closure_yrs = 7  # 2030-31..2036-37 delayed closure
        else:
            closure_yrs = 0

        # Active building swing years keep facility operating expense (~$198.4k/yr) running
        swing_host_yrs = (
            2 if oid in (
                "Option_0_TTSD_Proposed_B2",
                "Option_2_Mothball_Swing_Reopen",
                "Option_3a_With_B2_Cascade",
                "Option_3b_Direct_West_No_Cascade",
            ) else 0
        )
        facility_saved_yrs = max(0, closure_yrs - swing_host_yrs)

        has_closure = closure_yrs > 0
        headline_ann = TTSD_GROSS_HEADLINE_ANNUAL_USD if has_closure else 0.0
        site_ann = TTSD_SITE_SPECIFIC_ANNUAL_USD if has_closure else 0.0
        fac_ann = TTSD_FACILITY_OP_ANNUAL_USD if has_closure else 0.0
        ratio_ann = TTSD_RATIO_BASED_ANNUAL_USD if has_closure else 0.0

        true_10yr_op = closure_yrs * site_ann + facility_saved_yrs * fac_ann
        headline_10yr_op = closure_yrs * headline_ann

        swing_savings = SWING_SITE_PORTABLE_BOND_SAVINGS_USD if swing_host_yrs == 2 else 0.0
        reopening_cost = 1_500_000.0 if oid == "Option_2_Mothball_Swing_Reopen" else 0.0

        # Deer Creek portable/addition risk triggered if DC exceeds 100% of effective cap during 2027-2031
        dc_sub = opt_u[(opt_u["canonical_school_name"] == "Deer Creek") & (opt_u["fall_year"] >= 2027)]
        dc_peak_eff_util = float(dc_sub["utilization_effective_pct"].max())
        dc_peak_clo_util = float(dc_sub["utilization_closure_pct"].max())
        if dc_peak_eff_util >= 100.0:
            dc_risk_low = DEER_CREEK_PORTABLE_RISK_LOW_USD
            dc_risk_high = DEER_CREEK_PORTABLE_RISK_HIGH_USD
            dc_risk_mid = DEER_CREEK_PORTABLE_RISK_MID_USD
        else:
            dc_risk_low = dc_risk_high = dc_risk_mid = 0.0

        bond_stranded = MARY_WOODWARD_2025_BOND_PROMISED_USD if oid == "Option_4_Alt_Closure_Mary_Woodward" else 0.0
        # Replacement-school capital option value ($50M+ Art Rutkin benchmark): exposed if AR permanently closed
        ar_perm_closed = opt.closes_ar_permanently
        replacement_option_retained = 0.0 if ar_perm_closed else ART_RUTKIN_2023_BUILD_BENCHMARK_USD
        replacement_risk_if_sold = ART_RUTKIN_2023_BUILD_BENCHMARK_USD if ar_perm_closed else 0.0

        net_ex_replacement = true_10yr_op + swing_savings - dc_risk_mid - reopening_cost - bond_stranded
        net_incl_option = net_ex_replacement - replacement_risk_if_sold

        feeder_impact = (
            "+2 split feeders (MW closure blocker)"
            if oid == "Option_4_Alt_Closure_Mary_Woodward"
            else "Maintains existing feeders (+Hazelbrook MS alignment in B2)"
            if oid in ("Option_0_TTSD_Proposed_B2", "Option_3a_With_B2_Cascade", "Option_5B_Trigger_Closure")
            else "Maintains existing feeders"
        )

        fin_rows.append(
            {
                "record_type": "financial_10yr_tradeoff",
                "option_id": oid,
                "option_group": opt.option_group,
                "option_label": opt.option_label,
                "variant": "v2_Base",
                "fall_year": 2031,
                "school_year": "2027-2036 (10-Yr)",
                "canonical_school_name": "District Neighborhood K-5",
                "closure_operating_years_2027_2036": closure_yrs,
                "swing_host_years": swing_host_yrs,
                "ttsd_headline_gross_annual_savings_usd": headline_ann,
                "site_specific_annual_savings_usd": site_ann,
                "facility_operating_annual_savings_usd": fac_ann,
                "ratio_based_staffing_annual_usd": ratio_ann,
                "ttsd_headline_10yr_gross_savings_usd": headline_10yr_op,
                "true_10yr_site_facility_savings_usd": true_10yr_op,
                "swing_site_portable_bond_avoidance_usd": swing_savings,
                "reopening_transition_friction_cost_usd": reopening_cost,
                "deer_creek_peak_effective_util_pct": dc_peak_eff_util,
                "deer_creek_peak_closure_util_pct": dc_peak_clo_util,
                "deer_creek_portable_addition_risk_low_usd": dc_risk_low,
                "deer_creek_portable_addition_risk_high_usd": dc_risk_high,
                "deer_creek_portable_addition_risk_mid_usd": dc_risk_mid,
                "bond_2025_stranded_exposure_usd": bond_stranded,
                "replacement_school_option_value_retained_usd": replacement_option_retained,
                "replacement_school_capital_risk_if_disposed_usd": replacement_risk_if_sold,
                "net_10yr_true_savings_ex_replacement_usd": net_ex_replacement,
                "net_10yr_risk_adjusted_incl_replacement_usd": net_incl_option,
                "reassigned_students_2028_29": float(opt_s.loc[2028, "reassigned_students_2028_29"]),
                "feeder_split_impact": feeder_impact,
                "policy_tags": opt.policy_tags,
                "source_citations": (
                    "ClosureBoundaryReport11526.pdf p. 40 ($1,094,975 breakdown), "
                    "p. 41 (2025 bond table & $50M Art Rutkin benchmark), p. 50 ($2.5M swing savings)."
                ),
                "data_status": "scenario_estimate",
                "notes": (
                    "Decomposes TTSD $1,094,975/yr into $720,975/yr true site+facility savings vs "
                    "$374,000/yr student-following ratio staffing; includes 2-yr swing facility cost offset."
                ),
            }
        )
    return fin_rows


def build_split_grade_and_finance(
    policy_df: pd.DataFrame,
    processed_dir: Path = PROCESSED_DIR,
) -> pd.DataFrame:
    """Task 3: Grade-level section/split-grade risk (2026-27 & 2031-32) + 10-yr financial tradeoffs."""
    by_grade_v1 = pd.read_parquet(processed_dir / "v1_forecast_by_school_grade.parquet")
    v1_base = by_grade_v1[
        (by_grade_v1["anchor"] == "prelim_2026_27_anchor")
        & (by_grade_v1["scenario"] == "Base")
        & (by_grade_v1["entity_level"] == "school")
        & (by_grade_v1["grade"].isin(GRADES_K5))
        & (by_grade_v1["fall_year"].isin([2026, 2031]))
    ].copy()
    sc = pd.read_parquet(processed_dir / "school_capacities.parquet").set_index(
        "canonical_school_name"
    )

    shares_lookup: dict[tuple[int, str], dict[str, float]] = {}
    for (yr, s), grp in v1_base.groupby(["fall_year", "canonical_school_name"]):
        ser = grp.set_index("grade")["point_forecast"].reindex(list(GRADES_K5)).astype(float)
        shares_lookup[(int(yr), str(s))] = (ser / ser.sum()).to_dict()

    u_v2b = policy_df[
        (policy_df["record_type"] == "school_utilization")
        & (policy_df["variant"] == "v2_Base")
        & (policy_df["fall_year"].isin([2026, 2031]))
    ].copy()

    sch_rows: list[dict[str, Any]] = []
    sum_rows: list[dict[str, Any]] = []

    for (opt_id, yr), grp in u_v2b.groupby(["option_id", "fall_year"], sort=False):
        yr_int = int(yr)
        opt = OPTION_SPEC_MAP[str(opt_id)]
        sy = FORECAST_SCHOOL_YEARS[yr_int]

        tot_hc = 0.0
        tot_sec_s = 0
        tot_sec_opt = 0
        tot_lt38 = 0
        tot_awk = 0
        tot_score = 0.0
        over_rooms_cnt = 0

        for _, r in grp.iterrows():
            s = str(r["canonical_school_name"])
            is_closed = bool(r["is_school_closed"])
            hc = float(r["headcount"])
            rooms = int(sc.loc[s, "closure_k5_classrooms_implied"])
            if opt.retains_dc_75_portables and s == "Deer Creek":
                rooms += 3  # 75 retained portable/LRFP seats = +3 rooms

            if is_closed or hc <= 0.0:
                m = {
                    "n_K": 0.0, "n_1": 0.0, "n_2": 0.0, "n_3": 0.0, "n_4": 0.0, "n_5": 0.0,
                    "sections_single_grade_ceil25": 0,
                    "sections_optimal_split": 0,
                    "closure_k5_classrooms_implied": rooms,
                    "sections_over_functional_rooms": 0,
                    "implied_mean_class_size": 0.0,
                    "implied_mean_class_size_optimal_split": 0.0,
                    "small_grades_lt38_count": 0,
                    "awkward_remainder_grades_count": 0,
                    "split_grade_pressure_score": 0.0,
                }
            else:
                m = _split_grade_metrics_for_school(hc, shares_lookup[(yr_int, s)], rooms)
                tot_hc += hc
                tot_sec_s += m["sections_single_grade_ceil25"]
                tot_sec_opt += m["sections_optimal_split"]
                tot_lt38 += m["small_grades_lt38_count"]
                tot_awk += m["awkward_remainder_grades_count"]
                tot_score += m["split_grade_pressure_score"]
                if m["sections_over_functional_rooms"] > 0:
                    over_rooms_cnt += 1

            sch_rows.append(
                {
                    "record_type": "split_grade_school_year",
                    "option_id": opt.option_id,
                    "option_group": opt.option_group,
                    "option_label": opt.option_label,
                    "variant": "v2_Base",
                    "fall_year": yr_int,
                    "school_year": sy,
                    "canonical_school_name": s,
                    "is_school_closed": is_closed,
                    "school_total": hc,
                    **m,
                    "schools_over_functional_rooms_count": pd.NA,
                    "data_status": "scenario_estimate",
                    "notes": "Scaled v1_Base grade shares (sum==school_total); max 25/section.",
                }
            )

        sum_rows.append(
            {
                "record_type": "split_grade_option_summary",
                "option_id": opt.option_id,
                "option_group": opt.option_group,
                "option_label": opt.option_label,
                "variant": "v2_Base",
                "fall_year": yr_int,
                "school_year": sy,
                "canonical_school_name": "District Neighborhood K-5",
                "is_school_closed": False,
                "school_total": tot_hc,
                "n_K": np.nan, "n_1": np.nan, "n_2": np.nan,
                "n_3": np.nan, "n_4": np.nan, "n_5": np.nan,
                "sections_single_grade_ceil25": tot_sec_s,
                "sections_optimal_split": tot_sec_opt,
                "closure_k5_classrooms_implied": pd.NA,
                "sections_over_functional_rooms": pd.NA,
                "implied_mean_class_size": tot_hc / tot_sec_s if tot_sec_s > 0 else 0.0,
                "implied_mean_class_size_optimal_split": tot_hc / tot_sec_opt if tot_sec_opt > 0 else 0.0,
                "small_grades_lt38_count": tot_lt38,
                "awkward_remainder_grades_count": tot_awk,
                "split_grade_pressure_score": tot_score,
                "schools_over_functional_rooms_count": over_rooms_cnt,
                "data_status": "scenario_estimate",
                "notes": "District sum across open schools for split-grade risk & section efficiency.",
            }
        )

    fin_rows = _build_10yr_financial_tradeoffs(policy_df)
    combined = pd.DataFrame(sch_rows + sum_rows + fin_rows)
    combined["fall_year"] = combined["fall_year"].astype("Int64")
    combined["is_school_closed"] = combined["is_school_closed"].astype("boolean")
    for col in (
        "sections_single_grade_ceil25",
        "sections_optimal_split",
        "closure_k5_classrooms_implied",
        "sections_over_functional_rooms",
        "small_grades_lt38_count",
        "awkward_remainder_grades_count",
        "schools_over_functional_rooms_count",
        "closure_operating_years_2027_2036",
        "swing_host_years",
    ):
        if col in combined.columns:
            combined[col] = combined[col].astype("Int64")
    return combined


def build_executive_scorecard(
    policy_df: pd.DataFrame,
    outlook_df: pd.DataFrame,
    sg_fin_df: pd.DataFrame,
) -> dict[str, Any]:
    """Build v3_options_executive_scorecard.json summarizing Options 0-5, 2036 outlook, & finance."""
    max_cons_diff = float(policy_df["conservation_diff"].abs().max())

    u_all = policy_df[policy_df["record_type"] == "school_utilization"]
    sum_all = policy_df[policy_df["record_type"] == "option_summary"]
    fin_df = sg_fin_df[sg_fin_df["record_type"] == "financial_10yr_tradeoff"].set_index("option_id")
    sg_sum = sg_fin_df[
        (sg_fin_df["record_type"] == "split_grade_option_summary")
        & (sg_fin_df["fall_year"] == 2031)
    ].set_index("option_id")

    options_summary: list[dict[str, Any]] = []
    for opt in OPTION_SPECS:
        oid = opt.option_id
        s2b_31 = sum_all[
            (sum_all["option_id"] == oid)
            & (sum_all["variant"] == "v2_Base")
            & (sum_all["fall_year"] == 2031)
        ].iloc[0]
        s2b_28 = sum_all[
            (sum_all["option_id"] == oid)
            & (sum_all["variant"] == "v2_Base")
            & (sum_all["fall_year"] == 2028)
        ].iloc[0]

        west_31 = u_all[
            (u_all["option_id"] == oid)
            & (u_all["variant"] == "v2_Base")
            & (u_all["fall_year"] == 2031)
            & (u_all["canonical_school_name"].isin(WEST_SIDE_SCHOOLS))
        ].set_index("canonical_school_name")

        # Key 2031-32 Deer Creek & Art Rutkin utilization across all 5 variants
        variant_peaks: dict[str, dict[str, float]] = {}
        for var in POLICY_VARIANTS:
            sub_v = u_all[
                (u_all["option_id"] == oid)
                & (u_all["variant"] == var)
                & (u_all["fall_year"] == 2031)
            ].set_index("canonical_school_name")
            sub_sum = sum_all[
                (sum_all["option_id"] == oid)
                & (sum_all["variant"] == var)
                & (sum_all["fall_year"] == 2031)
            ].iloc[0]
            variant_peaks[var] = {
                "deer_creek_hc": round(float(sub_v.loc["Deer Creek", "headcount"]), 1),
                "deer_creek_closure_util_pct": round(float(sub_v.loc["Deer Creek", "utilization_closure_pct"]), 1),
                "deer_creek_effective_util_pct": round(float(sub_v.loc["Deer Creek", "utilization_effective_pct"]), 1),
                "art_rutkin_hc": round(float(sub_v.loc["Art Rutkin", "headcount"]), 1),
                "art_rutkin_closure_util_pct": round(float(sub_v.loc["Art Rutkin", "utilization_closure_pct"]), 1),
                "alberta_rider_hc": round(float(sub_v.loc["Alberta Rider", "headcount"]), 1),
                "alberta_rider_closure_util_pct": round(float(sub_v.loc["Alberta Rider", "utilization_closure_pct"]), 1),
                "schools_ge_95_effective": int(sub_sum["schools_ge_95_effective"]),
                "schools_ge_100_effective": int(sub_sum["schools_ge_100_effective"]),
            }

        f_row = fin_df.loc[oid]
        sg_row = sg_sum.loc[oid]
        options_summary.append(
            {
                "option_id": oid,
                "option_group": opt.option_group,
                "option_label": opt.option_label,
                "description": opt.description,
                "policy_tags": opt.policy_tags,
                "open_schools_2031_32": int(s2b_31["open_schools_count"]),
                "closed_schools_2031_32": str(s2b_31["closed_school_names"]),
                "reassigned_students_2028_29_v2_base": round(float(s2b_28["reassigned_students_2028_29"]), 1),
                "v2_base_2031_32": {
                    "district_headcount": round(float(s2b_31["district_total_headcount"]), 1),
                    "district_util_closure_pct": round(float(s2b_31["utilization_closure_pct"]), 1),
                    "district_util_lrfp_main_pct": round(float(s2b_31["utilization_lrfp_main_pct"]), 1),
                    "district_util_lrfp_portables_pct": round(float(s2b_31["utilization_lrfp_with_portables_pct"]), 1),
                    "schools_ge_85_closure": int(s2b_31["schools_ge_85_closure"]),
                    "schools_ge_95_closure": int(s2b_31["schools_ge_95_closure"]),
                    "schools_ge_100_closure": int(s2b_31["schools_ge_100_closure"]),
                    "schools_le_65_closure": int(s2b_31["schools_le_65_closure"]),
                    "schools_ge_95_effective": int(s2b_31["schools_ge_95_effective"]),
                    "schools_ge_100_effective": int(s2b_31["schools_ge_100_effective"]),
                    "west_side_schools_util_closure_pct": {
                        s: round(float(west_31.loc[s, "utilization_closure_pct"]), 1)
                        for s in WEST_SIDE_SCHOOLS
                    },
                    "west_side_schools_hc": {
                        s: round(float(west_31.loc[s, "headcount"]), 1)
                        for s in WEST_SIDE_SCHOOLS
                    },
                },
                "variant_sensitivity_2031_32": variant_peaks,
                "split_grade_2031_32_v2_base": {
                    "sections_single_grade_ceil25": int(sg_row["sections_single_grade_ceil25"]),
                    "sections_optimal_split": int(sg_row["sections_optimal_split"]),
                    "implied_mean_class_size": round(float(sg_row["implied_mean_class_size"]), 2),
                    "small_grades_lt38_count": int(sg_row["small_grades_lt38_count"]),
                    "awkward_remainder_grades_count": int(sg_row["awkward_remainder_grades_count"]),
                    "split_grade_pressure_score": round(float(sg_row["split_grade_pressure_score"]), 1),
                    "schools_over_functional_rooms": int(sg_row["schools_over_functional_rooms_count"]),
                },
                "finance_10yr_2027_2036_usd": {
                    "closure_operating_years": int(f_row["closure_operating_years_2027_2036"]),
                    "ttsd_headline_10yr_gross_savings": float(f_row["ttsd_headline_10yr_gross_savings_usd"]),
                    "true_10yr_site_facility_savings": float(f_row["true_10yr_site_facility_savings_usd"]),
                    "swing_site_portable_bond_avoidance": float(f_row["swing_site_portable_bond_avoidance_usd"]),
                    "reopening_transition_friction_cost": float(f_row["reopening_transition_friction_cost_usd"]),
                    "deer_creek_portable_risk_mid": float(f_row["deer_creek_portable_addition_risk_mid_usd"]),
                    "bond_2025_stranded_exposure": float(f_row["bond_2025_stranded_exposure_usd"]),
                    "replacement_school_option_retained": float(f_row["replacement_school_option_value_retained_usd"]),
                    "replacement_school_capital_risk_if_disposed": float(f_row["replacement_school_capital_risk_if_disposed_usd"]),
                    "net_10yr_true_savings_ex_replacement": float(f_row["net_10yr_true_savings_ex_replacement_usd"]),
                    "net_10yr_risk_adjusted_incl_replacement": float(f_row["net_10yr_risk_adjusted_incl_replacement_usd"]),
                    "feeder_split_impact": str(f_row["feeder_split_impact"]),
                },
            }
        )

    # Long-range 2036 summary
    lr_36 = outlook_df[
        (outlook_df["fall_year"] == 2036)
        & (outlook_df["canonical_school_name"].isin(["West-Side Total", "District Neighborhood K-5", "Art Rutkin", "Deer Creek"]))
    ]
    lr_summary: dict[str, Any] = {}
    for scen, grp in lr_36.groupby("scenario"):
        g = grp.set_index("canonical_school_name")
        lr_summary[str(scen)] = {
            "west_side_2036_37_hc": round(float(g.loc["West-Side Total", "projected_enrollment"]), 1),
            "west_util_with_ar_2100_pct": round(float(g.loc["West-Side Total", "utilization_with_ar_pct"]), 1),
            "west_headroom_with_ar_2100": round(float(g.loc["West-Side Total", "headroom_with_ar"]), 1),
            "west_util_without_ar_1600_pct": round(float(g.loc["West-Side Total", "utilization_without_ar_pct"]), 1),
            "west_headroom_without_ar_1600": round(float(g.loc["West-Side Total", "headroom_without_ar"]), 1),
            "district_2036_37_hc": round(float(g.loc["District Neighborhood K-5", "projected_enrollment"]), 1),
            "art_rutkin_2036_37_hc": round(float(g.loc["Art Rutkin", "projected_enrollment"]), 1),
            "deer_creek_2036_37_hc": round(float(g.loc["Deer Creek", "projected_enrollment"]), 1),
            "ttsd_p54_2036_37_district_benchmark": round(float(g.loc["District Neighborhood K-5", "ttsd_p54_benchmark_headcount"]), 1),
            "ttsd_p54_2036_37_art_rutkin": round(float(g.loc["Art Rutkin", "ttsd_p54_benchmark_headcount"]), 1),
            "ttsd_p54_2036_37_deer_creek": round(float(g.loc["Deer Creek", "ttsd_p54_benchmark_headcount"]), 1),
            "unbuilt_concept_units_post_2036": round(float(g.loc["West-Side Total", "unbuilt_concept_units_post_2036"]), 1),
            "unbuilt_concept_k5_post_2036_est": round(float(g.loc["West-Side Total", "unbuilt_concept_k5_post_2036_est"]), 1),
        }

    return {
        "schema_version": 1,
        "data_status": "scenario_estimate",
        "generated_by": "src/ttsd_forecast/policy/options_v3.py",
        "variants_evaluated": list(POLICY_VARIANTS),
        "conservation_max_abs_diff": max_cons_diff,
        "capacity_reference": {
            "closure_functional_capacity_11_schools": 5850,
            "closure_functional_capacity_ex_ar_10_schools": 5350,
            "closure_functional_capacity_ex_mw_10_schools": 5400,
            "lrfp_2024_main_11_schools": 6425,
            "lrfp_2024_with_portables_11_schools": 6825,
            "west_side_4_schools_cap": 2100,
            "west_side_3_schools_ex_ar_cap": 1600,
        },
        "financial_decomposition_basis": {
            "source_file": "ClosureBoundaryReport11526.pdf",
            "annual_gross_headline_usd_p40": TTSD_GROSS_HEADLINE_ANNUAL_USD,
            "site_specific_annual_usd_p40": TTSD_SITE_SPECIFIC_ANNUAL_USD,
            "facility_operating_annual_usd_p40": TTSD_FACILITY_OP_ANNUAL_USD,
            "true_site_facility_annual_usd": TRUE_SITE_FACILITY_ANNUAL_USD,
            "ratio_based_student_following_annual_usd_p40": TTSD_RATIO_BASED_ANNUAL_USD,
            "swing_site_portable_bond_avoidance_usd_p50": SWING_SITE_PORTABLE_BOND_SAVINGS_USD,
            "mary_woodward_2025_bond_promised_usd_p41": MARY_WOODWARD_2025_BOND_PROMISED_USD,
            "alberta_rider_2025_bond_promised_usd_p41": ALBERTA_RIDER_2025_BOND_PROMISED_USD,
            "art_rutkin_2023_build_benchmark_usd_p41": ART_RUTKIN_2023_BUILD_BENCHMARK_USD,
            "deer_creek_portable_addition_risk_band_usd": [
                DEER_CREEK_PORTABLE_RISK_LOW_USD,
                DEER_CREEK_PORTABLE_RISK_HIGH_USD,
            ],
        },
        "options_0_to_5_scorecard": options_summary,
        "kingston_terrace_sensitivity_summary": {
            oid: next(item["v2_base_2031_32"]["west_side_schools_util_closure_pct"] for item in options_summary if item["option_id"] == oid)
            for oid in (
                "Option_1_KT65_Sensitivity",
                "Option_1_Keep_AR_West_Redraw",
                "Option_1_KT100_Sensitivity",
            )
        },
        "long_range_2036_summary": lr_summary,
    }


def run_all(
    processed_dir: Path = PROCESSED_DIR,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Run all v3 policy modeling, 2036 outlook, split-grade/finance, and executive scorecard."""
    policy_df = build_policy_options_comparison(processed_dir=processed_dir)
    outlook_df = build_long_range_2036_outlook(processed_dir=processed_dir)
    sg_fin_df = build_split_grade_and_finance(policy_df=policy_df, processed_dir=processed_dir)
    scorecard = build_executive_scorecard(
        policy_df=policy_df, outlook_df=outlook_df, sg_fin_df=sg_fin_df
    )

    policy_df.to_parquet(processed_dir / "v3_policy_options_comparison.parquet", index=False)
    policy_df.to_csv(processed_dir / "v3_policy_options_comparison.csv", index=False)

    outlook_df.to_parquet(processed_dir / "v3_long_range_2036_outlook.parquet", index=False)
    outlook_df.to_csv(processed_dir / "v3_long_range_2036_outlook.csv", index=False)

    sg_fin_df.to_parquet(processed_dir / "v3_split_grade_and_finance.parquet", index=False)
    sg_fin_df.to_csv(processed_dir / "v3_split_grade_and_finance.csv", index=False)

    (processed_dir / "v3_options_executive_scorecard.json").write_text(
        json.dumps(scorecard, indent=2) + "\n", encoding="utf-8"
    )
    return policy_df, outlook_df, sg_fin_df, scorecard


if __name__ == "__main__":
    p_df, o_df, sf_df, sc_json = run_all()
    print(f"Conservation max |diff|: {sc_json['conservation_max_abs_diff']:.2e}")
    print("\n=== v2_Base 2031-32 Options Summary ===")
    for item in sc_json["options_0_to_5_scorecard"]:
        v2b = item["v2_base_2031_32"]
        fin = item["finance_10yr_2027_2036_usd"]
        print(
            f"{item['option_id']:36s} | Open={item['open_schools_2031_32']:2d} "
            f"| Reass28={item['reassigned_students_2028_29_v2_base']:5.1f} "
            f"| AR={v2b['west_side_schools_util_closure_pct']['Alberta Rider']:5.1f}% "
            f"Art={v2b['west_side_schools_util_closure_pct']['Art Rutkin']:5.1f}% "
            f"DC={v2b['west_side_schools_util_closure_pct']['Deer Creek']:5.1f}% "
            f"MW={v2b['west_side_schools_util_closure_pct']['Mary Woodward']:5.1f}% "
            f"| >=95eff={v2b['schools_ge_95_effective']} <=65={v2b['schools_le_65_closure']} "
            f"| Net10yr=${fin['net_10yr_true_savings_ex_replacement']/1e6:+.2f}M"
        )
    print("\n=== 2036-37 Long-Range West-Side Outlook ===")
    for scen, vals in sc_json["long_range_2036_summary"].items():
        print(
            f"  {scen:5s}: West={vals['west_side_2036_37_hc']:6.1f} "
            f"(with AR 2100={vals['west_util_with_ar_2100_pct']:5.1f}%, "
            f"no AR 1600={vals['west_util_without_ar_1600_pct']:5.1f}%) "
            f"| Dist={vals['district_2036_37_hc']:6.1f} vs TTSD p54={vals['ttsd_p54_2036_37_district_benchmark']:.0f}"
        )
