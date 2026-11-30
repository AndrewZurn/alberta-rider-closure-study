from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any, Final

import geopandas as gpd
import numpy as np
import pandas as pd

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, GRADES_K5, PROCESSED_DIR, REPORTS_DIR

WEST_SIDE_SCHOOLS: Final[tuple[str, ...]] = (
    "Alberta Rider",
    "Art Rutkin",
    "Deer Creek",
    "Mary Woodward",
)

SHORT_NAMES: Final[dict[str, str]] = {
    "Alberta Rider": "Alberta Rider",
    "Art Rutkin": "Art Rutkin",
    "Bridgeport": "Bridgeport",
    "Charles F. Tigard": "C.F. Tigard",
    "Deer Creek": "Deer Creek",
    "Durham": "Durham",
    "Edward Byrom": "Ed. Byrom",
    "James Templeton": "J. Templeton",
    "Mary Woodward": "M. Woodward",
    "Metzger": "Metzger",
    "Tualatin": "Tualatin",
}

PRIMARY_OPTION_IDS: Final[tuple[str, ...]] = (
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

OPTION_SHORT_LABELS: Final[dict[str, str]] = {
    "Status_Quo_Baseline": "Status Quo",
    "Option_0_TTSD_Proposed_B2": "Opt 0: TTSD B2",
    "Option_1_Keep_AR_West_Redraw": "Opt 1: West Redraw",
    "Option_1b_West_Redraw_Plus_TWI": "Opt 1b: West + TWI",
    "Option_2_Mothball_Swing_Reopen": "Opt 2: Swing/Reopen",
    "Option_3a_With_B2_Cascade": "Opt 3a: 50/50 + B2",
    "Option_3b_Direct_West_No_Cascade": "Opt 3b: 50/50 West",
    "Option_4_Alt_Closure_Mary_Woodward": "Opt 4: Close MW",
    "Option_5A_Trigger_West_Redraw": "Opt 5A: Delay->Redraw",
    "Option_5B_Trigger_Closure": "Opt 5B: Delay->Close",
}


def _clean_number(val: Any, decimals: int | None = 2) -> int | float | None:
    """Convert scalar values into strict JSON-safe finite numbers or None."""
    if val is None or pd.isna(val):
        return None
    if isinstance(val, (bool, np.bool_)):
        return bool(val)
    if isinstance(val, (int, np.integer)):
        return int(val)
    fval = float(val)
    if not math.isfinite(fval):
        return None
    return round(fval, decimals) if decimals is not None else fval


def _sanitize_json(obj: Any) -> Any:
    """Recursively normalize numpy/pandas values and non-finite floats to JSON-safe primitives."""
    if obj is None:
        return None
    if isinstance(obj, dict):
        return {str(k): _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_json(v) for v in obj]
    if isinstance(obj, (bool, np.bool_)):
        return bool(obj)
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        fval = float(obj)
        return fval if math.isfinite(fval) else None
    if pd.isna(obj):
        return None
    return obj


def _simplify_boundaries_to_svg(
    processed_dir: Path,
    tolerance_ft: float = 65.0,
    width: float = 760.0,
    height: float = 520.0,
    pad: float = 24.0,
) -> dict[str, dict[str, Any]]:
    """Project EPSG:2913 attendance boundaries into simplified SVG paths inside viewBox."""
    gdf = gpd.read_file(processed_dir / "attendance_boundaries_2026_27.geojson").to_crs("EPSG:2913")
    minx, miny, maxx, maxy = gdf.total_bounds
    scale = min((width - 2.0 * pad) / (maxx - minx), (height - 2.0 * pad) / (maxy - miny))
    x_off = (width - (maxx - minx) * scale) / 2.0
    y_off = (height - (maxy - miny) * scale) / 2.0

    def proj(x: float, y: float) -> tuple[float, float]:
        sx = x_off + (x - minx) * scale
        sy = height - (y_off + (y - miny) * scale)
        return round(sx, 1), round(sy, 1)

    def geom_to_svg_path(geom: Any) -> str:
        parts: list[str] = []
        polys = [geom] if geom.geom_type == "Polygon" else list(geom.geoms)
        for poly in polys:
            for ring in (poly.exterior, *poly.interiors):
                coords = list(ring.coords)
                if len(coords) < 3:
                    continue
                pts = [proj(float(x), float(y)) for x, y in coords[:-1]]
                cmd = f"M{pts[0][0]},{pts[0][1]}" + "".join(f"L{x},{y}" for x, y in pts[1:]) + "Z"
                parts.append(cmd)
        return "".join(parts)

    out: dict[str, dict[str, Any]] = {}
    for _, row in gdf.iterrows():
        name = str(row["canonical_school_name"])
        simp = row.geometry.simplify(tolerance_ft, preserve_topology=True)
        main_poly = simp if simp.geom_type == "Polygon" else max(simp.geoms, key=lambda g: g.area)
        rep = main_poly.representative_point()
        lx, ly = proj(float(rep.x), float(rep.y))
        out[name] = {
            "svg_path": geom_to_svg_path(simp),
            "label_x": lx,
            "label_y": ly,
            "area_sq_km": _clean_number(row.get("area_sq_km"), 2),
            "area_sq_mi": _clean_number(row.get("area_sq_mi"), 2),
        }
    return out


def _build_schools_payload(
    processed_dir: Path,
    hyp: dict[str, Any],
) -> list[dict[str, Any]]:
    """Build 11-school metrics, capacities, map geometry, and grade shares."""
    sc = pd.read_parquet(processed_dir / "school_capacities.parquet").set_index("canonical_school_name")
    pre = pd.read_parquet(processed_dir / "prelim_2026_27_enrollment.parquet")
    pre_s = pre[pre["school_category"] == "neighborhood_elem"].set_index("canonical_school_name")
    csp = pd.read_parquet(processed_dir / "census_school_profiles.parquet")
    csp_s = csp[csp["row_type"] == "school"].set_index("canonical_school_name")
    hst = pd.read_parquet(processed_dir / "housing_stock_and_turnover.parquet")
    hst_s = hst[hst["row_type"] == "school"].set_index("canonical_school_name")
    sd = pd.read_parquet(processed_dir / "v2_source_decomposition.parquet")
    sd_s = sd[sd["entity_level"] == "school"].set_index("canonical_school_name")
    by_g = pd.read_parquet(processed_dir / "v1_forecast_by_school_grade.parquet")

    g_sub = by_g[
        (by_g["anchor"] == "prelim_2026_27_anchor")
        & (by_g["scenario"] == "Base")
        & (by_g["entity_level"] == "school")
        & (by_g["grade"].isin(GRADES_K5))
        & (by_g["fall_year"] == 2031)
    ]
    shares_2031: dict[str, list[float]] = {}
    for school_name, grp in g_sub.groupby("canonical_school_name"):
        ser = grp.set_index("grade")["point_forecast"].reindex(list(GRADES_K5)).astype(float)
        shares_2031[str(school_name)] = [round(float(v), 6) for v in (ser / ser.sum()).tolist()]

    rank_by_school = {r["canonical_school_name"]: r for r in hyp.get("school_rankings", [])}
    svg_map = _simplify_boundaries_to_svg(processed_dir)

    schools: list[dict[str, Any]] = []
    for name in CANONICAL_11_SCHOOLS:
        sc_r = sc.loc[name]
        pre_n = int(round(float(pre_s.loc[name, "enrollment"])))
        cap_clo = int(round(float(sc_r["closure_functional_capacity"])))
        cap_lm = int(round(float(sc_r["lrfp_2024_main_building_capacity"])))
        cap_lp = int(round(float(sc_r["lrfp_2024_capacity_with_portables"])))
        rooms_clo = int(round(float(sc_r["closure_k5_classrooms_implied"])))

        csp_r = csp_s.loc[name]
        hst_r = hst_s.loc[name]
        sd_r = sd_s.loc[name]
        rk_r = rank_by_school.get(name, {})
        twi_enr = sc_r.get("closure_twi_enrollment")

        schools.append(
            {
                "name": name,
                "short_name": SHORT_NAMES[name],
                "west_side": name in WEST_SIDE_SCHOOLS,
                "prelim_2026_27": pre_n,
                "twi_2026_27": int(round(float(twi_enr))) if pd.notna(twi_enr) else 0,
                "capacities": {
                    "closure": cap_clo,
                    "lrfp_main": cap_lm,
                    "lrfp_portables": cap_lp,
                    "rooms_closure": rooms_clo,
                    "year_built": _clean_number(sc_r.get("building_built_year"), 0),
                    "hosts_prek": bool(sc_r.get("closure_hosts_prek")),
                    "planned_bond_construction": bool(sc_r.get("closure_planned_bond_construction")),
                    "feeder_pathway": str(sc_r.get("feeder_pathway", "")),
                },
                "map": svg_map[name],
                "metrics": {
                    "util_2026_27_pct": round(100.0 * pre_n / cap_clo, 1),
                    "acs_65_plus_pct": _clean_number(csp_r.get("acs_pct_hhldr_65_plus_est"), 1),
                    "acs_55_plus_pct": _clean_number(csp_r.get("acs_pct_hhldr_55_plus_est"), 1),
                    "acs_kids_lt18_pct": _clean_number(csp_r.get("acs_pct_hh_with_kids_u18_est"), 1),
                    "acs_median_hh_income": _clean_number(csp_r.get("acs_median_hh_income_est"), 0),
                    "acs_median_home_value": _clean_number(csp_r.get("acs_median_home_value_est"), 0),
                    "sfr_1990_2009_pct": _clean_number(hst_r.get("pct_sfr_built_1990_2009"), 1),
                    "sfr_resale_5yr_pct": _clean_number(hst_r.get("pct_sfr_resale_turnover_5yr_2021_2025"), 1),
                    "sfr_total_5yr_pct": _clean_number(hst_r.get("pct_sfr_turnover_5yr_2021_2025"), 1),
                    "sale_price_2022_25": _clean_number(hst_r.get("median_sale_price_2022_2025"), 0),
                    "n_sales_2022_25": _clean_number(hst_r.get("n_sales_2022_2025"), 0),
                    "median_total_val": _clean_number(hst_r.get("median_total_val"), 0),
                    "median_year_built": _clean_number(hst_r.get("median_year_built"), 0),
                    "n_sfr_parcels": _clean_number(hst_r.get("n_sfr_parcels"), 0),
                    "n_mfr_parcels": _clean_number(hst_r.get("n_mfr_parcels"), 0),
                    "incremental_k5_2027_31": _clean_number(sd_r.get("incremental_housing_yield"), 1),
                    "v1_base_2031_32": _clean_number(sd_r.get("v1_base_2031_32"), 1),
                    "v2_base_2031_32": _clean_number(sd_r.get("v2_base_2031_32"), 1),
                    "post_split_gpr_k4_15": _clean_number(rk_r.get("post_split_gpr_k4_15"), 3),
                    "k5_pct_change_2019_2026": _clean_number(rk_r.get("k_5_pct_change_2019_2026_prelim", rk_r.get("k5_pct_change_2019_2026_prelim")), 1),
                    "rank_resale_5yr": _clean_number(rk_r.get("rank_pct_sfr_resale_turnover_5yr_2021_2025"), 0),
                    "rank_65_plus": _clean_number(rk_r.get("rank_acs_pct_hhldr_65_plus_est"), 0),
                    "rank_kids_lt18": _clean_number(rk_r.get("rank_acs_pct_hh_with_kids_u18_est"), 0),
                },
                "grades_2031_shares": shares_2031[name],
            }
        )
    return schools


def _compute_2036_option_projection(
    option_id: str,
    lr_36_base: dict[str, dict[str, float]],
    base_2031_rows: pd.DataFrame,
    v2_base_sq_2031: dict[str, float],
) -> dict[str, Any]:
    """Project 2036-37 Base utilization per option from v3_long_range_2036_outlook + option routing."""
    # Exact 2036-37 Base baseline + housing excess from v3_long_range_2036_outlook
    ar_sq = lr_36_base["Alberta Rider"]["projected_enrollment"]
    art_sq = lr_36_base["Art Rutkin"]["projected_enrollment"]
    dc_v1 = lr_36_base["Deer Creek"]["v1_demographic_baseline"]
    dc_exc = lr_36_base["Deer Creek"]["cum_incremental_housing_excess"]
    dc_sq = lr_36_base["Deer Creek"]["projected_enrollment"]
    mw_sq = lr_36_base["Mary Woodward"]["projected_enrollment"]
    west_sq = lr_36_base["West-Side Total"]["projected_enrollment"]
    dist_sq = lr_36_base["District Neighborhood K-5"]["projected_enrollment"]

    # Net boundary transfers entering/leaving West-Side from East/Central in 2031-32 (CFT->MW and DC->Tua)
    cft_to_mw = float(
        base_2031_rows.loc["Mary Woodward", "headcount"] - v2_base_sq_2031["Mary Woodward"]
    ) if option_id in (
        "Option_0_TTSD_Proposed_B2",
        "Option_1b_West_Redraw_Plus_TWI",
        "Option_2_Mothball_Swing_Reopen",
        "Option_3a_With_B2_Cascade",
        "Option_5B_Trigger_Closure",
    ) else 0.0
    # Exact #6 baseline transfer in 2031-32 from Status Quo vs Option headcounts
    if option_id in ("Option_0_TTSD_Proposed_B2", "Option_3a_With_B2_Cascade", "Option_5B_Trigger_Closure"):
        dc_v1_31 = float(base_2031_rows.loc["Deer Creek", "v1_base_status_quo_headcount"])
        dc_exc_31 = float(base_2031_rows.loc["Deer Creek", "incremental_housing_yield_sq"])
        ar_sq_31 = v2_base_sq_2031["Alberta Rider"]
        share_dc = 0.50 if option_id == "Option_3a_With_B2_Cascade" else (101.0 / 154.0)
        dc_opt_31 = float(base_2031_rows.loc["Deer Creek", "headcount"])
        dc_to_tua_eff = max(0.0, (dc_v1_31 + dc_exc_31 + ar_sq_31 * share_dc) - dc_opt_31)
    else:
        dc_to_tua_eff = 0.0

    ar_closed = option_id in (
        "Option_0_TTSD_Proposed_B2",
        "Option_3a_With_B2_Cascade",
        "Option_3b_Direct_West_No_Cascade",
        "Option_5B_Trigger_Closure",
    )
    mw_closed = option_id == "Option_4_Alt_Closure_Mary_Woodward"

    if option_id in ("Status_Quo_Baseline",):
        ar, art, dc, mw = ar_sq, art_sq, dc_sq, mw_sq
    elif option_id in ("Option_0_TTSD_Proposed_B2", "Option_5B_Trigger_Closure"):
        ar = 0.0
        art = art_sq + ar_sq * (53.0 / 154.0)
        dc = dc_sq + ar_sq * (101.0 / 154.0) - dc_to_tua_eff
        mw = mw_sq + cft_to_mw
    elif option_id in ("Option_1_Keep_AR_West_Redraw", "Option_5A_Trigger_West_Redraw"):
        ar = ar_sq * 0.80 + dc_v1 * 0.05 + dc_exc * 0.75
        art = art_sq
        dc = dc_v1 * 0.95 + dc_exc * 0.25
        mw = mw_sq + ar_sq * 0.20
    elif option_id in ("Option_1b_West_Redraw_Plus_TWI", "Option_2_Mothball_Swing_Reopen"):
        ar = ar_sq + dc_exc * 0.75
        art = art_sq
        dc = dc_v1 + dc_exc * 0.25
        mw = mw_sq + cft_to_mw
    elif option_id in ("Option_3a_With_B2_Cascade", "Option_3b_Direct_West_No_Cascade"):
        ar = 0.0
        art = art_sq + ar_sq * 0.50
        dc = dc_sq + ar_sq * 0.50 - dc_to_tua_eff
        mw = mw_sq + cft_to_mw
    elif option_id == "Option_4_Alt_Closure_Mary_Woodward":
        ar = ar_sq + mw_sq * 0.50 + dc_exc * 0.50
        art = art_sq + mw_sq * 0.20
        dc = dc_v1 + dc_exc * 0.50
        mw = 0.0
    else:
        ar, art, dc, mw = ar_sq, art_sq, dc_sq, mw_sq

    dc_cap = 600.0 if option_id in ("Option_3a_With_B2_Cascade", "Option_3b_Direct_West_No_Cascade") else 525.0
    dist_cap = 5350.0 if ar_closed else (5400.0 if mw_closed else 5850.0)
    west_cap = 1600.0 if ar_closed else (1650.0 if mw_closed else 2100.0)
    if option_id in ("Option_3a_With_B2_Cascade", "Option_3b_Direct_West_No_Cascade"):
        west_cap_eff = 1675.0
        dist_cap_eff = 5425.0
    else:
        west_cap_eff = west_cap
        dist_cap_eff = dist_cap

    west_utils = {
        "Alberta Rider": 0.0 if ar_closed else round(100.0 * ar / 500.0, 1),
        "Art Rutkin": round(100.0 * art / 625.0, 1),
        "Deer Creek": round(100.0 * dc / dc_cap, 1),
        "Mary Woodward": 0.0 if mw_closed else round(100.0 * mw / 450.0, 1),
    }
    peak_west = max(west_utils.values())
    n_ge95 = sum(1 for v in west_utils.values() if v >= 95.0)
    n_ge100 = sum(1 for v in west_utils.values() if v >= 100.0)
    return {
        "district_headcount": round(dist_sq, 1),
        "district_util_pct": round(100.0 * dist_sq / dist_cap_eff, 1),
        "west_total_hc": round(west_sq, 1),
        "west_cap_eff": int(west_cap_eff),
        "west_util_pct": round(100.0 * (ar + art + dc + mw) / west_cap_eff, 1),
        "west_utils": west_utils,
        "west_hcs": {
            "Alberta Rider": round(ar, 1),
            "Art Rutkin": round(art, 1),
            "Deer Creek": round(dc, 1),
            "Mary Woodward": round(mw, 1),
        },
        "peak_west_util_pct": peak_west,
        "west_ge_95": n_ge95,
        "west_ge_100": n_ge100,
    }


def _build_options_payload(
    processed_dir: Path,
    scorecard: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Build Options 0-5 data across forecast variants plus simulator parameters."""
    p_df = pd.read_parquet(processed_dir / "v3_policy_options_comparison.parquet")
    sg_df = pd.read_parquet(processed_dir / "v3_split_grade_and_finance.parquet")
    lr_df = pd.read_parquet(processed_dir / "v3_long_range_2036_outlook.parquet")

    sc_map = {item["option_id"]: item for item in scorecard["options_0_to_5_scorecard"]}
    fin_map = sg_df[sg_df["record_type"] == "financial_10yr_tradeoff"].set_index("option_id")
    sg_sum = sg_df[
        (sg_df["record_type"] == "split_grade_option_summary") & (sg_df["fall_year"] == 2031)
    ].set_index("option_id")

    lr_36_base = {
        str(r["canonical_school_name"]): {
            "v1_demographic_baseline": float(r["v1_demographic_baseline"]),
            "cum_incremental_housing_excess": float(r["cum_incremental_housing_excess"]),
            "projected_enrollment": float(r["projected_enrollment"]),
        }
        for _, r in lr_df[(lr_df["scenario"] == "Base") & (lr_df["fall_year"] == 2036)].iterrows()
    }

    u_2031 = p_df[(p_df["record_type"] == "school_utilization") & (p_df["fall_year"] == 2031)]
    s_2031 = p_df[(p_df["record_type"] == "option_summary") & (p_df["fall_year"] == 2031)]

    sq_2031_v2b = (
        u_2031[(u_2031["option_id"] == "Status_Quo_Baseline") & (u_2031["variant"] == "v2_Base")]
        .set_index("canonical_school_name")["headcount"]
        .to_dict()
    )
    dc_kt_base_excess = float(
        u_2031[(u_2031["option_id"] == "Status_Quo_Baseline") & (u_2031["variant"] == "v2_Base")]
        .set_index("canonical_school_name")
        .loc["Deer Creek", "incremental_housing_yield_sq"]
    )
    ar_sq_v2b_2031 = float(sq_2031_v2b["Alberta Rider"])

    options_out: list[dict[str, Any]] = []
    for oid in PRIMARY_OPTION_IDS:
        sc_item = sc_map[oid]
        f_r = fin_map.loc[oid]
        sg_r = sg_sum.loc[oid]

        variants_data: dict[str, dict[str, Any]] = {}
        for var in ("v2_Base", "v2_Conservative", "v2_Aggressive", "v1_Base"):
            u_sub = u_2031[(u_2031["option_id"] == oid) & (u_2031["variant"] == var)].set_index(
                "canonical_school_name"
            )
            s_sub = s_2031[(s_2031["option_id"] == oid) & (s_2031["variant"] == var)].iloc[0]
            schools_hc = {s: round(float(u_sub.loc[s, "headcount"]), 2) for s in CANONICAL_11_SCHOOLS}
            schools_util = {
                s: round(float(u_sub.loc[s, "utilization_effective_pct"]), 1)
                for s in CANONICAL_11_SCHOOLS
            }
            open_utils = [
                float(u_sub.loc[s, "utilization_effective_pct"])
                for s in CANONICAL_11_SCHOOLS
                if not bool(u_sub.loc[s, "is_school_closed"])
            ]
            variants_data[var] = {
                "district_headcount": round(float(s_sub["district_total_headcount"]), 1),
                "district_util_closure_pct": round(float(s_sub["utilization_effective_pct"]), 1),
                "district_util_lrfp_main_pct": round(float(s_sub["utilization_lrfp_main_pct"]), 1),
                "district_util_lrfp_portables_pct": round(
                    float(s_sub["utilization_lrfp_with_portables_pct"]), 1
                ),
                "schools_ge_85": int(s_sub["schools_ge_85_effective"]),
                "schools_ge_95": int(s_sub["schools_ge_95_effective"]),
                "schools_ge_100": int(s_sub["schools_ge_100_effective"]),
                "schools_le_65": int(s_sub["schools_le_65_effective"]),
                "peak_school_util_pct": round(max(open_utils), 1) if open_utils else 0.0,
                "schools_hc": schools_hc,
                "schools_util_pct": schools_util,
            }

        opt_2031_v2b = u_2031[
            (u_2031["option_id"] == oid) & (u_2031["variant"] == "v2_Base")
        ].set_index("canonical_school_name")
        v2036_row = _compute_2036_option_projection(oid, lr_36_base, opt_2031_v2b, sq_2031_v2b)

        ar_closes = oid in (
            "Option_0_TTSD_Proposed_B2",
            "Option_3a_With_B2_Cascade",
            "Option_3b_Direct_West_No_Cascade",
            "Option_5B_Trigger_Closure",
        )
        mw_closes = oid == "Option_4_Alt_Closure_Mary_Woodward"
        if oid in ("Option_1_Keep_AR_West_Redraw", "Option_1b_West_Redraw_Plus_TWI", "Option_2_Mothball_Swing_Reopen", "Option_5A_Trigger_West_Redraw"):
            kt_routing = {"Alberta Rider": 0.75, "Deer Creek": 0.25}
        elif oid == "Option_4_Alt_Closure_Mary_Woodward":
            kt_routing = {"Alberta Rider": 0.50, "Deer Creek": 0.50}
        else:
            kt_routing = {"Alberta Rider": 0.0, "Deer Creek": 1.0}

        default_ar_art_share = (
            0.50
            if oid in ("Option_3a_With_B2_Cascade", "Option_3b_Direct_West_No_Cascade")
            else (53.0 / 154.0 if ar_closes else 0.3442)
        )

        options_out.append(
            {
                "option_id": oid,
                "option_group": sc_item["option_group"],
                "short_label": OPTION_SHORT_LABELS[oid],
                "option_label": sc_item["option_label"],
                "description": sc_item["description"],
                "open_schools": int(sc_item["open_schools_2031_32"]),
                "closed_school": str(sc_item["closed_schools_2031_32"]),
                "reassigned_2028_29": round(float(sc_item["reassigned_students_2028_29_v2_base"]), 1),
                "split_grade_2031_32": sc_item["split_grade_2031_32_v2_base"],
                "finance_10yr": {
                    "closure_operating_years": int(f_r["closure_operating_years_2027_2036"]),
                    "swing_host_years": int(f_r["swing_host_years"]),
                    "true_10yr_site_facility_savings": float(f_r["true_10yr_site_facility_savings_usd"]),
                    "swing_site_portable_bond_avoidance": float(f_r["swing_site_portable_bond_avoidance_usd"]),
                    "reopening_transition_friction_cost": float(f_r["reopening_transition_friction_cost_usd"]),
                    "deer_creek_portable_risk_mid": float(f_r["deer_creek_portable_addition_risk_mid_usd"]),
                    "bond_2025_stranded_exposure": float(f_r["bond_2025_stranded_exposure_usd"]),
                    "replacement_school_option_retained": float(f_r["replacement_school_option_value_retained_usd"]),
                    "replacement_school_capital_risk_if_disposed": float(
                        f_r["replacement_school_capital_risk_if_disposed_usd"]
                    ),
                    "net_10yr_true_savings_ex_replacement": float(
                        f_r["net_10yr_true_savings_ex_replacement_usd"]
                    ),
                    "net_10yr_risk_adjusted_incl_replacement": float(
                        f_r["net_10yr_risk_adjusted_incl_replacement_usd"]
                    ),
                    "feeder_split_impact": str(f_r["feeder_split_impact"]),
                },
                "variants": variants_data,
                "outlook_2036_base": v2036_row,
                "sim": {
                    "ar_closes": ar_closes,
                    "mw_closes": mw_closes,
                    "dc_portables_retained": oid in ("Option_3a_With_B2_Cascade", "Option_3b_Direct_West_No_Cascade"),
                    "default_ar_art_share": round(default_ar_art_share, 6),
                    "kt_routing": kt_routing,
                    "split_grade_pressure_base": round(float(sg_r["split_grade_pressure_score"]), 1),
                },
            }
        )

    long_range_series: dict[str, Any] = {"years": ["2031-32", "2032-33", "2033-34", "2034-35", "2035-36", "2036-37"], "scenarios": {}}
    for scen_name, grp in lr_df.groupby("scenario"):
        scen_obj: dict[str, Any] = {}
        for entity_name, egrp in grp.groupby("canonical_school_name"):
            egrp_s = egrp.sort_values("fall_year")
            scen_obj[str(entity_name)] = {
                "projected": [round(float(v), 1) for v in egrp_s["projected_enrollment"]],
                "v1_baseline": [round(float(v), 1) for v in egrp_s["v1_demographic_baseline"]],
                "housing_excess": [round(float(v), 1) for v in egrp_s["cum_incremental_housing_excess"]],
                "ttsd_p54": [_clean_number(v, 1) for v in egrp_s["ttsd_p54_benchmark_headcount"]],
            }
        scen_obj["unbuilt_concept_units_post_2036"] = _clean_number(
            grp[grp["canonical_school_name"] == "West-Side Total"]["unbuilt_concept_units_post_2036"].iloc[-1], 0
        )
        long_range_series["scenarios"][str(scen_name)] = scen_obj

    sim_globals = {
        "dc_kt_base_excess_2031": round(dc_kt_base_excess, 4),
        "ar_sq_v2b_2031": round(ar_sq_v2b_2031, 4),
        "dc_portable_risk_mid_usd": 1_150_000.0,
        "long_range_2036": long_range_series,
    }
    return options_out, sim_globals


def _build_forecast_entities_payload(processed_dir: Path) -> dict[str, Any]:
    """Build historical ODE, prelim 2026-27, v1/v2 trajectories, PI bands, vintages, and 4-part decomposition."""
    dk = pd.read_parquet(processed_dir / "district_k5_reconciliation.parquet")
    oe = pd.read_parquet(processed_dir / "observed_enrollment.parquet")
    sz = pd.read_parquet(processed_dir / "super_zones.parquet")
    pre = pd.read_parquet(processed_dir / "prelim_2026_27_enrollment.parquet")
    v1 = pd.read_parquet(processed_dir / "v1_forecast_k5_summary.parquet")
    v2 = pd.read_parquet(processed_dir / "v2_forecast_k5_summary.parquet")
    pv = pd.read_parquet(processed_dir / "psu_vintages.parquet")
    sd = pd.read_parquet(processed_dir / "v2_source_decomposition.parquet")

    pre_el = pre[pre["school_category"] == "neighborhood_elem"].set_index("canonical_school_name")
    oe_k5 = oe[(oe["school_category"] == "neighborhood_elem") & (oe["grade"] == "K5_TOTAL") & (oe["fall_year"] >= 2015)]
    wsz_ode = sz[(sz["super_zone_id"] == "west_side_super_zone") & (sz["grade"] == "K5_TOTAL") & (sz["fall_year"] >= 2015)]

    v1_base = v1[(v1["anchor"] == "prelim_2026_27_anchor") & (v1["scenario"] == "Base")]
    v2_base = v2[v2["variant"] == "v2_Base"]
    pv_k5 = pv[(pv["grade"] == "K5_TOTAL") & (pv["scenario"].isin(["Base", "Middle"]))]

    entities: list[tuple[str, str]] = [
        ("District Neighborhood K-5", "District Neighborhood K-5 (11 Schools)"),
        ("west_side_super_zone", "West-Side Super-Zone (AR + Art Rutkin + DC + MW)"),
        *[(s, s) for s in CANONICAL_11_SCHOOLS],
    ]

    result: dict[str, Any] = {}
    for eid, label in entities:
        # 1. ODE 2015..2025
        ode_pts: dict[int, float | None] = {yr: None for yr in range(2015, 2026)}
        if eid == "District Neighborhood K-5":
            for _, r in dk[dk["fall_year"] >= 2015].iterrows():
                ode_pts[int(r["fall_year"])] = round(float(r["neighborhood_11_sum"]), 1)
        elif eid == "west_side_super_zone":
            for _, r in wsz_ode.iterrows():
                ode_pts[int(r["fall_year"])] = round(float(r["enrollment"]), 1)
        else:
            for _, r in oe_k5[oe_k5["canonical_school_name"] == eid].iterrows():
                ode_pts[int(r["fall_year"])] = round(float(r["enrollment"]), 1)

        # 2. Prelim 2026-27
        if eid == "District Neighborhood K-5":
            prelim_26 = float(pre_el["enrollment"].sum())
        elif eid == "west_side_super_zone":
            prelim_26 = float(pre_el.loc[list(WEST_SIDE_SCHOOLS), "enrollment"].sum())
        else:
            prelim_26 = float(pre_el.loc[eid, "enrollment"])

        # 3. v1_Base & v2_Base (2026..2031)
        v1_sub = v1_base[v1_base["canonical_school_name"] == eid].sort_values("fall_year")
        v2_sub = v2_base[v2_base["canonical_school_name"] == eid].sort_values("fall_year")

        # 4. FLO Dec 2025 + Historical Vintages (2015..2024)
        if eid == "District Neighborhood K-5":
            pv_e = pv_k5[pv_k5["canonical_school_name"] == "Elementary Total"]
        elif eid == "west_side_super_zone":
            pv_ws = pv_k5[pv_k5["canonical_school_name"].isin(WEST_SIDE_SCHOOLS)]
            pv_e = (
                pv_ws.groupby(
                    ["vintage_year", "vintage_fall_year", "forecast_author", "target_fall_year"],
                    as_index=False,
                )["predicted_enrollment"]
                .sum()
            )
        else:
            pv_e = pv_k5[pv_k5["canonical_school_name"] == eid]

        flo_2025_rows = pv_e[pv_e["vintage_fall_year"] == 2025].sort_values("target_fall_year")
        flo_2025 = [
            {"year": int(r["target_fall_year"]), "value": round(float(r["predicted_enrollment"]), 1)}
            for _, r in flo_2025_rows.iterrows()
        ]

        hist_vintages: list[dict[str, Any]] = []
        # Deduplicate 2017-18 vs 2017-18_Spring_Update by taking Spring Update if present, keeping distinct vintages
        for v_yr, grp in pv_e[pv_e["vintage_fall_year"] < 2025].groupby("vintage_year", sort=False):
            if str(v_yr) == "2017-18":
                continue
            g_sorted = grp.sort_values("target_fall_year")
            hist_vintages.append(
                {
                    "vintage": str(v_yr).replace("_Spring_Update", " (Spr)"),
                    "vintage_fall": int(g_sorted["vintage_fall_year"].iloc[0]),
                    "author": "FLO" if "FLO" in str(g_sorted["forecast_author"].iloc[0]) else "PSU",
                    "points": [
                        {
                            "year": int(r["target_fall_year"]),
                            "value": round(float(r["predicted_enrollment"]), 1),
                        }
                        for _, r in g_sorted.iterrows()
                        if int(r["target_fall_year"]) <= 2031
                    ],
                }
            )

        # 5. Source Decomposition (2026-27 -> 2031-32)
        sd_r = sd[sd["canonical_school_name"] == eid].iloc[0]

        result[eid] = {
            "id": eid,
            "label": label,
            "ode_2015_2025": [
                {"year": yr, "value": ode_pts[yr]} for yr in range(2015, 2026)
            ],
            "prelim_2026_27": round(prelim_26, 1),
            "forecast_years": [int(y) for y in v2_sub["fall_year"]],
            "v1_base": [round(float(v), 1) for v in v1_sub["point_forecast"]],
            "v2_base": [round(float(v), 1) for v in v2_sub["point_forecast"]],
            "p10": [round(float(v), 1) for v in v2_sub["p10"]],
            "p25": [round(float(v), 1) for v in v2_sub["p25"]],
            "p75": [round(float(v), 1) for v in v2_sub["p75"]],
            "p90": [round(float(v), 1) for v in v2_sub["p90"]],
            "flo_dec_2025": flo_2025,
            "historical_vintages": hist_vintages,
            "decomposition": {
                "prelim_2026_27": round(float(sd_r["prelim_2026_27"]), 1),
                "v1_base_2031_32": round(float(sd_r["v1_base_2031_32"]), 1),
                "v2_base_2031_32": round(float(sd_r["v2_base_2031_32"]), 1),
                "cohort_aging": round(float(sd_r["cohort_aging"]), 1),
                "birth_trend": round(float(sd_r["birth_trend"]), 1),
                "baseline_gpr_migration": round(float(sd_r["baseline_gpr_migration"]), 1),
                "incremental_housing_yield": round(float(sd_r["incremental_housing_yield"]), 1),
                "net_change_v2": round(float(sd_r["total_change_2026_to_2031_v2"]), 1),
                "identity_error": _clean_number(sd_r["decomposition_identity_error"], 6),
            },
        }
    return result


def _build_claims_and_questions_payload(
    processed_dir: Path,
    scorecard: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, int], list[dict[str, str]]]:
    """Load the 20 fact-checked claims and build the 8 dynamic technical transparency questions."""
    fc = json.loads((processed_dir / "closure_factcheck_results.json").read_text(encoding="utf-8"))
    claims_out: list[dict[str, Any]] = []
    for c in fc["claims_audit"]:
        claims_out.append(
            {
                "claim_id": c["claim_id"],
                "category": c["category"],
                "pdf_page": c["pdf_page"],
                "report_page": c["report_page"],
                "verdict": c["verdict"],
                "claim_summary": c["claim_summary"],
                "explanation": c["explanation"],
                "caveats": list(c.get("caveats", [])),
                "datasets_checked": list(c.get("datasets_checked", [])),
            }
        )
    verdict_counts = {str(k): int(v) for k, v in fc["metadata"]["verdict_counts"].items()}

    # Dynamically extract exact figures for the 8 technical transparency questions
    claims_by_id = {c["claim_id"]: c for c in fc["claims_audit"]}
    enr05 = claims_by_id["enr_05_flo_10yr_scenarios_2025_2035"]["computed_values"]
    birth02 = claims_by_id["birth_02_washco_live_births_chart"]["computed_values"]
    map02 = claims_by_id["map_02_post_closure_projections_2028_to_2036"]["computed_values"]
    cap02 = claims_by_id["cap_02_nov_2026_11_schools_table"]["computed_values"]
    sc_df = pd.read_parquet(processed_dir / "school_capacities.parquet").set_index("canonical_school_name")

    opt0 = next(o for o in scorecard["options_0_to_5_scorecard"] if o["option_id"] == "Option_0_TTSD_Proposed_B2")
    opt1 = next(o for o in scorecard["options_0_to_5_scorecard"] if o["option_id"] == "Option_1_Keep_AR_West_Redraw")
    lr_base = scorecard["long_range_2036_summary"]["Base"]
    fin_basis = scorecard["financial_decomposition_basis"]

    questions: list[dict[str, str]] = [
        {
            "num": "1",
            "title": "Publish the Unpublished Nov 2026 Demographer Model (3,953 / DC 456)",
            "question": (
                f"Will TTSD release the unpublished Nov 2026 demographer update cited on Closure Report p. 35 & p. 54, "
                f"which projects 2028-29 K-5 at {map02['sum_2028_29_projected']:,} ({map02['diff_vs_published_flo_2028_middle']} below "
                f"FLO Dec 2025 Middle {map02['published_flo_dec2025_2028_29_middle']:,}; Note Nov 2026 prelim 4,338 already trailed FLO 2026-27 "
                f"Middle by {enr05['prelim_p8_minus_flo_2026_middle']}) and Deer Creek at only "
                f"{lr_base['ttsd_p54_2036_37_deer_creek']:.0f} in 2036-37—versus {opt0['v2_base_2031_32']['west_side_schools_hc']['Deer Creek']} "
                f"({opt0['v2_base_2031_32']['west_side_schools_util_closure_pct']['Deer Creek']}%) by 2031-32 in our housing-adjusted model?"
            ),
            "citation": "ClosureBoundaryReport11526.pdf pp. 35, 54; map_02 & enr_05",
        },
        {
            "num": "2",
            "title": "Reconcile the Closure Report p. 5 OHA Birth Chart (~300 Birth/Yr Gap)",
            "question": (
                f"Why does the Closure Report p. 5 Washington County birth chart display ~5,900 (2021), ~5,700 (2024), and ~5,650 Est. (2025), "
                f"understating audited OHA resident birth tables ({birth02['oha_washington_audited']['2021']:,} in 2021, "
                f"{birth02['oha_washington_audited']['2024']:,} in 2024, {birth02['oha_washington_audited']['2025']:,} in 2025—a "
                f"+{birth02['diff_2024']} to +{birth02['diff_2021']} gap/yr), and did the unpublished forecast rely on those lower bars?"
            ),
            "citation": "ClosureBoundaryReport11526.pdf p. 5; birth_02_washco_live_births_chart",
        },
        {
            "num": "3",
            "title": "Disclose Kingston Terrace & River Terrace 2.0 Absorption & SGR Assumptions",
            "question": (
                f"What unit-absorption schedules and Student Generation Rates (SGRs) were assumed for the 1,577 active Kingston Terrace "
                f"pipeline units (~176.6 excess K-5 by 2031-32) and the River Terrace 2.0 (3,000-4,500 units) + Kingston Terrace "
                f"(2,000-2,500 units) concepts—which yield {lr_base['west_side_2036_37_hc']:,.1f} West-Side K-5 in 2036-37 Base "
                f"({lr_base['west_util_without_ar_1600_pct']}% of 1,600 seats without Alberta Rider)?"
            ),
            "citation": "v2_housing_yield_schedule; v3_long_range_2036_outlook",
        },
        {
            "num": "4",
            "title": "Explain Functional Capacity Shifts (-75 AR vs +25 Art Rutkin) & >400 Benchmark",
            "question": (
                f"Why did Closure functional capacity deduct {int(abs(sc_df.loc['Alberta Rider', 'capacity_diff_closure_minus_lrfp']))} seats "
                f"at Alberta Rider ({int(sc_df.loc['Alberta Rider', 'lrfp_2024_main_building_capacity'])} LRFP -> "
                f"{int(sc_df.loc['Alberta Rider', 'closure_functional_capacity'])} Closure, yielding 58% vs 285-student Mary Woodward's 63%) "
                f"while raising Art Rutkin +{int(sc_df.loc['Art Rutkin', 'capacity_diff_closure_minus_lrfp'])} seats (600 -> 625), "
                f"and why apply a >400 scale benchmark when 6 of 11 TTSD schools sit below 400 at 70% utilization?"
            ),
            "citation": "ClosureBoundaryReport11526.pdf pp. 7-8; school_capacities; cap_01 & cap_02",
        },
        {
            "num": "5",
            "title": "Publish the 88% / 90% TWI Retention Model & East-Side Phase-In Mechanics",
            "question": (
                "Will TTSD release the unparameterized '88% and 90% TWI retention' model driving the abrupt -48 (Bridgeport 421->373) "
                "and -52 (Metzger 578->526) step-downs in 2034-35 (Closure Report p. 54), and confirm whether East-side TWI relief "
                "(Option 1b) can proceed independently without closing Alberta Rider?"
            ),
            "citation": "ClosureBoundaryReport11526.pdf p. 54; map_02_post_closure_projections_2028_to_2036",
        },
        {
            "num": "6",
            "title": "Release Parcel-Level Split Rules & Evaluate West-Side Redraw (Option 1)",
            "question": (
                f"Will TTSD release grade-level (K..5) school rosters (omitted on p. 8), parcel-level boundary shift maps, and a formal "
                f"comparison against keeping all 11 schools via West-Side boundary redraw (Option 1: {opt1['reassigned_students_2028_29_v2_base']:.0f} moves "
                f"vs {opt0['reassigned_students_2028_29_v2_base']:.0f} in B2; balancing West schools at 65%-71% in 2031-32) or a 50/50 split with portables?"
            ),
            "citation": "v3_options_executive_scorecard.json; prelim_2026_27_enrollment",
        },
        {
            "num": "7",
            "title": "Audit Net Operational Savings ($374k Ratio Staffing), Busing & DC Portable Risk",
            "question": (
                f"Since ${fin_basis['ratio_based_student_following_annual_usd_p40']:,.0f} (34.2%) of the "
                f"${fin_basis['annual_gross_headline_usd_p40']:,.0f}/yr estimate (p. 40) is ratio staffing that follows students, "
                f"what is the true net 10-year savings after ${fin_basis['facility_operating_annual_usd_p40']:,.0f}/yr swing-host operating "
                f"costs, expanded bus routes, and Deer Creek portable/addition exposure (${fin_basis['deer_creek_portable_addition_risk_band_usd'][0]/1e6:.1f}M-"
                f"${fin_basis['deer_creek_portable_addition_risk_band_usd'][1]/1e6:.1f}M at 102.7% utilization)?"
            ),
            "citation": "ClosureBoundaryReport11526.pdf p. 40, p. 50; fin_01 & v3_split_grade_and_finance",
        },
        {
            "num": "8",
            "title": "Retain Ownership of the 2005 Alberta Rider Building & Clarify Bond/Deed Governance",
            "question": (
                f"If Alberta Rider is used as 2028-30 swing space (saving ${fin_basis['swing_site_portable_bond_avoidance_usd_p50']/1e6:.1f}M in "
                f"portables), will the Board adopt a binding resolution retaining ownership of the 2005 building (preserving the "
                f"${fin_basis['art_rutkin_2023_build_benchmark_usd_p41']/1e6:.0f}M+ replacement asset for Option 2 reopening and RT 2.0/KT growth), "
                f"disclose 1994/2001 deed & NRHP cabin protections, and clarify 2025 bond flexibility?"
            ),
            "citation": "ClosureBoundaryReport11526.pdf pp. 41, 48, 50; fin_03 & nov19_legal_bond_rhetoric_analysis",
        },
    ]
    _ = cap02
    return claims_out, verdict_counts, questions


def build_dashboard_payload(processed_dir: Path = PROCESSED_DIR) -> dict[str, Any]:
    """Assemble and validate the unified JSON payload shared across offline and Generative UI modes."""
    scorecard = json.loads((processed_dir / "v3_options_executive_scorecard.json").read_text(encoding="utf-8"))
    hyp = json.loads((processed_dir / "turnover_hypothesis_tests.json").read_text(encoding="utf-8"))

    schools = _build_schools_payload(processed_dir, hyp)
    options, sim_globals = _build_options_payload(processed_dir, scorecard)
    forecast_entities = _build_forecast_entities_payload(processed_dir)
    claims, verdict_counts, tech_questions = _build_claims_and_questions_payload(processed_dir, scorecard)

    payload = {
        "meta": {
            "title": "TTSD K-5 Enrollment, Housing & Policy Options Workbench (v3)",
            "subtitle": "Independent Reproducible Audit — Tigard-Tualatin School District 23J",
            "conservation_max_abs_diff": scorecard["conservation_max_abs_diff"],
            "capacity_reference": scorecard["capacity_reference"],
            "financial_decomposition_basis": scorecard["financial_decomposition_basis"],
            "long_range_2036_summary": scorecard["long_range_2036_summary"],
            "kingston_terrace_sensitivity_summary": scorecard["kingston_terrace_sensitivity_summary"],
            "n_schools": len(schools),
            "n_options": len(options),
            "n_claims": len(claims),
            "verdict_counts": verdict_counts,
        },
        "schools": schools,
        "alberta_rider_submarkets": hyp["alberta_rider_submarket_decomposition"],
        "hypotheses": [
            {
                "id": h["hypothesis_id"],
                "title": h["title"],
                "verdict": h["verdict"],
                "nuances": h["nuances_and_caveats"],
            }
            for h in hyp["hypotheses"]
        ],
        "options": options,
        "sim_globals": sim_globals,
        "forecast_entities": forecast_entities,
        "claims": claims,
        "technical_questions": tech_questions,
    }

    clean_payload = _sanitize_json(payload)
    assert len(clean_payload["schools"]) == 11, "Expected 11 schools"
    assert len(clean_payload["claims"]) == 20, "Expected 20 claims"
    assert len(clean_payload["technical_questions"]) == 8, "Expected 8 technical questions"
    return clean_payload


def _render_offline_css() -> str:
    """Self-contained theme-aware CSS for offline file:// HTML (zero external CDNs)."""
    return r"""
<style>
  :root {
    --background: #f8fafc;
    --content: #ffffff;
    --card: #ffffff;
    --secondary: #f1f5f9;
    --secondary-foreground: #1e293b;
    --foreground: #0f172a;
    --muted-foreground: #475569;
    --border: #e2e8f0;
    --card-border: #cbd5e1;
    --primary: #2563eb;
    --primary-foreground: #ffffff;
    --accent: #0ea5e9;
    --link: #2563eb;
    --success: #16a34a;
    --warning: #d97706;
    --error: #dc2626;
    --chart-1: #2563eb;
    --chart-2: #0ea5e9;
    --chart-3: #16a34a;
    --chart-4: #d97706;
    --chart-5: #9333ea;
    --chart-6: #dc2626;
  }
  [data-theme="dark"] {
    --background: #0b1220;
    --content: #111a2e;
    --card: #111a2e;
    --secondary: #1b2740;
    --secondary-foreground: #e2e8f0;
    --foreground: #f1f5f9;
    --muted-foreground: #94a3b8;
    --border: #26344d;
    --card-border: #334155;
    --primary: #3b82f6;
    --primary-foreground: #ffffff;
    --accent: #38bdf8;
    --link: #60a5fa;
    --success: #22c55e;
    --warning: #f59e0b;
    --error: #ef4444;
    --chart-1: #3b82f6;
    --chart-2: #38bdf8;
    --chart-3: #22c55e;
    --chart-4: #f59e0b;
    --chart-5: #a855f7;
    --chart-6: #ef4444;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    padding: 20px;
    background: var(--background);
    color: var(--foreground);
    font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    font-size: 14px;
    line-height: 1.45;
  }
  .app-shell { max-width: 1320px; margin: 0 auto; display: flex; flex-direction: column; gap: 16px; }
  .card { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 16px; }
  .subcard { background: var(--secondary); border: 1px solid var(--card-border); border-radius: 8px; padding: 12px; }
  .row-between { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; }
  .grid { display: grid; }
  .grid-cols-1 { grid-template-columns: minmax(0, 1fr); }
  .grid-2, .grid-cols-2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
  @media (min-width: 640px) { .sm\:grid-cols-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  .grid-3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
  .grid-4 { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
  .grid-map { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr); gap: 16px; align-items: start; }
  .grid-sim { display: grid; grid-template-columns: minmax(0, 0.9fr) minmax(0, 1.4fr); gap: 16px; align-items: start; }
  @media (max-width: 960px) {
    .grid-2, .grid-3, .grid-4, .grid-map, .grid-sim { grid-template-columns: minmax(0, 1fr); }
  }
  .flex { display: flex; }
  .flex-wrap { flex-wrap: wrap; }
  .flex-col { flex-direction: column; }
  .items-center { align-items: center; }
  .items-start { align-items: flex-start; }
  .justify-between { justify-content: space-between; }
  .gap-1\.5 { gap: 6px; }
  .gap-2 { gap: 8px; }
  .gap-3 { gap: 12px; }
  .space-y-1\.5 > * + * { margin-top: 6px; }
  .space-y-2 > * + * { margin-top: 8px; }
  .space-y-2\.5 > * + * { margin-top: 10px; }
  .space-y-3 > * + * { margin-top: 12px; }
  .space-y-4 > * + * { margin-top: 16px; }
  .mt-0\.5 { margin-top: 2px; }
  .mt-1 { margin-top: 4px; }
  .mt-1\.5 { margin-top: 6px; }
  .mt-2 { margin-top: 8px; }
  .mt-3 { margin-top: 12px; }
  .mt-4 { margin-top: 16px; }
  .mb-1 { margin-bottom: 4px; }
  .mb-2 { margin-bottom: 8px; }
  .mb-3 { margin-bottom: 12px; }
  .pl-4 { padding-left: 16px; }
  .pt-1\.5 { padding-top: 6px; }
  .block { display: block; }
  .w-full { width: 100%; }
  .h-auto { height: auto; }
  .list-disc { list-style-type: disc; }
  .leading-relaxed { line-height: 1.55; }
  .cursor-pointer { cursor: pointer; }
  .border-t { border-top: 1px solid var(--border); }
  .btn-group { display: flex; flex-wrap: wrap; gap: 6px; }
  .btn {
    border: 1px solid var(--border);
    background: var(--secondary);
    color: var(--foreground);
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
    transition: opacity 0.15s ease;
  }
  .btn:hover { opacity: 0.88; }
  .btn-active {
    background: var(--primary);
    color: var(--primary-foreground);
    border-color: var(--primary);
  }
  .tab-bar { display: flex; flex-wrap: wrap; gap: 6px; border-bottom: 1px solid var(--border); padding-bottom: 10px; }
  .muted, .text-muted { color: var(--muted-foreground); }
  .text-ok { color: var(--success); }
  .text-warn { color: var(--warning); }
  .text-err { color: var(--error); }
  .text-primary { color: var(--primary); }
  .text-xs { font-size: 12px; }
  .text-sm { font-size: 13px; }
  .text-lg { font-size: 18px; }
  .text-xl { font-size: 22px; }
  .font-bold { font-weight: 700; }
  .font-semibold { font-weight: 600; }
  .font-normal { font-weight: 400; }
  .tabular { font-variant-numeric: tabular-nums; }
  table { width: 100%; border-collapse: collapse; font-size: 12px; }
  th, td { padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; }
  th { font-weight: 600; color: var(--muted-foreground); background: var(--secondary); }
  .num { text-align: right; font-variant-numeric: tabular-nums; }
  .scroll-x { overflow-x: auto; }
  .badge {
    display: inline-block;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 600;
    border: 1px solid var(--border);
  }
  .badge-ok { background: color-mix(in srgb, var(--success) 15%, transparent); color: var(--success); border-color: color-mix(in srgb, var(--success) 40%, transparent); }
  .badge-warn { background: color-mix(in srgb, var(--warning) 15%, transparent); color: var(--warning); border-color: color-mix(in srgb, var(--warning) 40%, transparent); }
  .badge-err { background: color-mix(in srgb, var(--error) 15%, transparent); color: var(--error); border-color: color-mix(in srgb, var(--error) 40%, transparent); }
  .badge-info { background: color-mix(in srgb, var(--primary) 14%, transparent); color: var(--primary); border-color: color-mix(in srgb, var(--primary) 35%, transparent); }
  .input-ctrl {
    background: var(--secondary);
    color: var(--foreground);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 6px 10px;
    font-size: 12px;
    width: 100%;
  }
  input[type="range"] { width: 100%; accent-color: var(--primary); cursor: pointer; }
  .hidden { display: none !important; }
  .tooltip-box {
    position: fixed;
    pointer-events: none;
    z-index: 50;
    background: var(--card);
    color: var(--foreground);
    border: 1px solid var(--card-border);
    border-radius: 8px;
    padding: 8px 10px;
    font-size: 12px;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.18);
    max-width: 280px;
  }
</style>
"""


def _render_artifact_head() -> str:
    """Antigravity Generative UI head: allowlisted Tailwind ONLY, zero :root overrides."""
    return """
  <script src="https://www.gstatic.com/antigravity/web/dev/tailwindcss.min.js"></script>
  <style>
    .tabular { font-variant-numeric: tabular-nums; }
    .btn {
      border: 1px solid var(--border);
      background-color: var(--secondary);
      color: var(--foreground);
      border-radius: 8px;
      padding: 6px 12px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
    }
    .btn:hover { opacity: 0.88; }
    .btn-active {
      background-color: var(--primary);
      color: var(--primary-foreground);
      border-color: var(--primary);
    }
    .badge {
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 600;
      border: 1px solid var(--border);
    }
    .badge-ok { background-color: color-mix(in srgb, var(--success) 15%, transparent); color: var(--success); border-color: color-mix(in srgb, var(--success) 40%, transparent); }
    .badge-warn { background-color: color-mix(in srgb, var(--warning) 15%, transparent); color: var(--warning); border-color: color-mix(in srgb, var(--warning) 40%, transparent); }
    .badge-err { background-color: color-mix(in srgb, var(--error) 15%, transparent); color: var(--error); border-color: color-mix(in srgb, var(--error) 40%, transparent); }
    .badge-info { background-color: color-mix(in srgb, var(--primary) 14%, transparent); color: var(--primary); border-color: color-mix(in srgb, var(--primary) 35%, transparent); }
    .text-ok { color: var(--success); }
    .text-warn { color: var(--warning); }
    .text-err { color: var(--error); }
    .text-primary { color: var(--primary); }
    .text-muted { color: var(--muted-foreground); }
    table { width: 100%; border-collapse: collapse; font-size: 12px; }
    th, td { padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; }
    th { font-weight: 600; color: var(--muted-foreground); background-color: var(--secondary); }
    .num { text-align: right; font-variant-numeric: tabular-nums; }
    input[type="range"] { width: 100%; accent-color: var(--primary); cursor: pointer; }
  </style>
"""


def _render_shared_body(artifact_mode: bool) -> str:
    """Render shared 5-tab dashboard HTML shell using semantic variables in artifact_mode."""
    if artifact_mode:
        body_cls = "bg-[var(--background)] text-[var(--foreground)] antialiased p-4 md:p-6 m-0"
        shell_cls = "max-w-7xl mx-auto space-y-4"
        card_cls = "bg-[var(--card)] border border-[var(--border)] rounded-xl p-4"
        sub_cls = "bg-[var(--secondary)] border border-[var(--card-border)] rounded-lg p-3"
        h_row = "flex flex-wrap items-center justify-between gap-3"
        muted_cls = "text-[var(--muted-foreground)]"
        tab_bar_cls = "flex flex-wrap gap-2 border-b border-[var(--border)] pb-3"
        grid4_cls = "grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3"
        grid2_cls = "grid grid-cols-1 lg:grid-cols-2 gap-4"
        grid_map_cls = "grid grid-cols-1 lg:grid-cols-12 gap-4 items-start"
        map_left_cls = "lg:col-span-7"
        map_right_cls = "lg:col-span-5"
        grid_sim_cls = "grid grid-cols-1 lg:grid-cols-12 gap-4 items-start"
        sim_left_cls = "lg:col-span-5 space-y-3"
        sim_right_cls = "lg:col-span-7 space-y-3"
        ctrl_cls = "w-full rounded-lg border border-[var(--border)] bg-[var(--secondary)] text-[var(--foreground)] px-2.5 py-1.5 text-xs"
        tooltip_cls = "fixed pointer-events-none z-50 bg-[var(--card)] text-[var(--foreground)] border border-[var(--card-border)] rounded-lg p-2.5 text-xs shadow-lg max-w-xs hidden"
        tbl_wrap = "overflow-x-auto"
        tbl_cls = "w-full text-xs border-collapse"
        theme_btn = ""
    else:
        body_cls = ""
        shell_cls = "app-shell"
        card_cls = "card"
        sub_cls = "subcard"
        h_row = "row-between"
        muted_cls = "muted"
        tab_bar_cls = "tab-bar"
        grid4_cls = "grid-4"
        grid2_cls = "grid-2"
        grid_map_cls = "grid-map"
        map_left_cls = ""
        map_right_cls = ""
        grid_sim_cls = "grid-sim"
        sim_left_cls = ""
        sim_right_cls = ""
        ctrl_cls = "input-ctrl"
        tooltip_cls = "tooltip-box hidden"
        tbl_wrap = "scroll-x"
        tbl_cls = ""
        theme_btn = '<button id="offline-theme-btn" class="btn" type="button">Toggle Light/Dark</button>'

    return f"""
<body class="{body_cls}" data-artifact-mode="{str(artifact_mode).lower()}">
  <div id="hover-tooltip" class="{tooltip_cls}"></div>
  <div class="{shell_cls}">
    <header class="{card_cls}">
      <div class="{h_row}">
        <div>
          <h1 class="text-lg font-bold">TTSD K-5 Enrollment, Housing &amp; Policy Options Workbench (v3)</h1>
          <p class="text-xs {muted_cls} mt-1">Independent Reproducible Audit &amp; Decision Support &mdash; Tigard-Tualatin School District 23J (11 Schools &middot; Options 0&ndash;5 &middot; 20 Fact-Checked Claims)</p>
        </div>
        <div class="flex flex-wrap items-center gap-2">
          <span class="badge badge-info text-xs">ODE 2015-25 + Prelim 26-27</span>
          <span class="badge badge-ok text-xs">Conservation &Delta; &lt; 10<sup>-12</sup></span>
          {theme_btn}
        </div>
      </div>
      <nav id="main-tabs" class="{tab_bar_cls} mt-3" role="tablist">
        <button class="btn btn-active" data-tab="tab1" type="button">1. Options 0&ndash;5 Scorecard</button>
        <button class="btn" data-tab="tab2" type="button">2. School Map &amp; Turnover</button>
        <button class="btn" data-tab="tab3" type="button">3. Forecast &amp; Demographer Audit</button>
        <button class="btn" data-tab="tab4" type="button">4. Closure &amp; Capacity Simulator</button>
        <button class="btn" data-tab="tab5" type="button">5. 20-Claim Audit &amp; Board Q&amp;A</button>
      </nav>
    </header>

    <!-- TAB 1: Options 0-5 Scorecard & KPIs -->
    <section id="tab1" class="tab-panel space-y-4">
      <div class="{card_cls}">
        <div class="{h_row}">
          <div>
            <h2 class="text-sm font-bold">Scenario Switcher &amp; Executive KPIs</h2>
            <p class="text-xs {muted_cls}">Switch forecast horizon/regime to inspect 2031-32 Options 0&ndash;5 utilization, capacity pressure, and 2036-37 buildout exposure.</p>
          </div>
          <div id="t1-scenario-btns" class="btn-group flex flex-wrap gap-1.5"></div>
        </div>
        <div id="t1-kpis" class="{grid4_cls} mt-3"></div>
      </div>

      <div class="{card_cls}">
        <h3 class="text-sm font-bold mb-2">West-Side &amp; Peak School Utilization Across Options 0&ndash;5 (<span id="t1-chart-scen-lbl">v2_Base</span>)</h3>
        <p class="text-xs {muted_cls} mb-2">Grouped bars show Alberta Rider, Art Rutkin, Deer Creek, Mary Woodward, and Peak District School with 85% / 95% / 100% functional capacity lines.</p>
        <div class="w-full overflow-x-auto">
          <svg id="t1-bar-svg" viewBox="0 0 760 345" class="w-full h-auto" role="img" aria-label="Options 0 to 5 grouped utilization bar chart"></svg>
        </div>
      </div>

      <div class="{card_cls}">
        <h3 class="text-sm font-bold mb-2">Options 0&ndash;5 Comparison Scorecard (<span id="t1-table-scen-lbl">v2_Base</span>)</h3>
        <div class="{tbl_wrap}">
          <table id="t1-scorecard-table" class="{tbl_cls}"></table>
        </div>
      </div>
    </section>

    <!-- TAB 2: Interactive School Map & Turnover -->
    <section id="tab2" class="tab-panel hidden space-y-4">
      <div class="{card_cls}">
        <div class="{h_row}">
          <div>
            <h2 class="text-sm font-bold">11-School Attendance Boundary Choropleth &amp; Housing Turnover</h2>
            <p class="text-xs {muted_cls}">Hover any boundary for metrics; click a school to inspect demographics, housing vintage, resale churn, and 2031-32 growth.</p>
          </div>
          <div style="min-width:240px;">
            <label for="t2-metric-select" class="text-xs {muted_cls} block mb-1">Choropleth Metric</label>
            <select id="t2-metric-select" class="{ctrl_cls}"></select>
          </div>
        </div>
      </div>

      <div class="{grid_map_cls}">
        <div class="{card_cls} {map_left_cls}">
          <svg id="t2-map-svg" viewBox="0 0 760 520" class="w-full h-auto" role="img" aria-label="TTSD 11 elementary school attendance boundaries map"></svg>
        </div>

        <div class="{map_right_cls} space-y-4">
          <div id="t2-school-profile" class="{card_cls}"></div>
          <div id="t2-submarket-card" class="{card_cls}"></div>
        </div>
      </div>
    </section>

    <!-- TAB 3: Forecast & Demographer Audit -->
    <section id="tab3" class="tab-panel hidden space-y-4">
      <div class="{card_cls}">
        <div class="{h_row}">
          <div style="min-width:280px;">
            <label for="t3-entity-select" class="text-xs {muted_cls} block mb-1">Entity Selector</label>
            <select id="t3-entity-select" class="{ctrl_cls}"></select>
          </div>
          <div class="flex flex-wrap items-center gap-3 text-xs">
            <label class="flex items-center gap-1.5 cursor-pointer"><input id="t3-chk-pi" type="checkbox" checked class="accent-[var(--primary)]" /> 50% / 80% Empirical PI</label>
            <label class="flex items-center gap-1.5 cursor-pointer"><input id="t3-chk-v1" type="checkbox" checked class="accent-[var(--primary)]" /> v1 Base (Demog.)</label>
            <label class="flex items-center gap-1.5 cursor-pointer"><input id="t3-chk-flo" type="checkbox" checked class="accent-[var(--primary)]" /> FLO Dec 2025</label>
            <label class="flex items-center gap-1.5 cursor-pointer"><input id="t3-chk-vint" type="checkbox" checked class="accent-[var(--primary)]" /> Historical PSU/FLO Vintages</label>
          </div>
        </div>
      </div>

      <div class="{card_cls}">
        <div class="{h_row} mb-2">
          <h3 id="t3-chart-title" class="text-sm font-bold">Enrollment Trajectory &amp; Demographer Vintage Audit</h3>
          <span id="t3-flo-2035-badge" class="badge badge-info text-xs"></span>
        </div>
        <svg id="t3-traj-svg" viewBox="0 0 760 360" class="w-full h-auto" role="img" aria-label="Historical and projected K-5 trajectory chart"></svg>
      </div>

      <div class="{card_cls}">
        <h3 class="text-sm font-bold mb-1">4-Component Source Decomposition (2026-27 Prelim &rarr; 2031-32 v2 Base)</h3>
        <p class="text-xs {muted_cls} mb-3">Exact additive identity: Prelim 2026-27 + Cohort Aging + Birth Trend + Baseline GPR Migration + Incremental Housing Yield = v2 Base 2031-32.</p>
        <div class="{grid2_cls}">
          <svg id="t3-decomp-svg" viewBox="0 0 460 210" class="w-full h-auto" role="img" aria-label="4-component source decomposition chart"></svg>
          <div id="t3-decomp-cards" class="grid grid-cols-2 gap-2 text-xs"></div>
        </div>
      </div>
    </section>

    <!-- TAB 4: Interactive Closure & Capacity Simulator -->
    <section id="tab4" class="tab-panel hidden space-y-4">
      <div class="{grid_sim_cls}">
        <div class="{card_cls} {sim_left_cls}">
          <h2 class="text-sm font-bold mb-3">Interactive Policy &amp; Sensitivity Controls</h2>

          <div class="space-y-3 text-xs">
            <div>
              <label for="t4-opt-select" class="{muted_cls} block mb-1 font-semibold">Policy Option (Options 0&ndash;5)</label>
              <select id="t4-opt-select" class="{ctrl_cls}"></select>
              <p id="t4-opt-desc" class="{muted_cls} mt-1"></p>
            </div>

            <div>
              <span class="{muted_cls} block mb-1 font-semibold">Capacity Basis</span>
              <div id="t4-cap-btns" class="btn-group flex flex-wrap gap-1.5"></div>
            </div>

            <div class="{sub_cls}">
              <div class="{h_row} mb-1">
                <label for="t4-kt-slider" class="font-semibold">Kingston Terrace Realization</label>
                <span id="t4-kt-val" class="tabular font-bold">100% of Base (+176.6 K-5)</span>
              </div>
              <input id="t4-kt-slider" type="range" min="0" max="125" step="5" value="100" />
              <div class="flex justify-between {muted_cls} mt-1"><span>0% (v1 Demog.)</span><span>100% Base</span><span>125% High</span></div>
            </div>

            <div class="{sub_cls}">
              <div class="{h_row} mb-1">
                <label for="t4-split-slider" class="font-semibold">AR &rarr; Art Rutkin / Deer Creek Split</label>
                <span id="t4-split-val" class="tabular font-bold">34% Art / 66% DC</span>
              </div>
              <input id="t4-split-slider" type="range" min="25" max="65" step="0.1" value="34.4" />
              <div class="flex justify-between {muted_cls} mt-1"><span>25/75</span><span>50/50</span><span>65/35</span></div>
              <p id="t4-split-note" class="{muted_cls} mt-1"></p>
            </div>

            <div>
              <span class="{muted_cls} block mb-1 font-semibold">2036-37 Long-Range Concept Pacing (RT 2.0 + KT)</span>
              <div id="t4-lr-btns" class="btn-group flex flex-wrap gap-1.5"></div>
            </div>
          </div>

          <div id="t4-finance-card" class="{sub_cls} mt-4 space-y-2 text-xs"></div>
        </div>

        <div class="{sim_right_cls}">
          <div class="{card_cls}">
            <div class="{h_row} mb-2">
              <div>
                <h3 class="text-sm font-bold">Live 11-School Utilization (2031-32 Simulated)</h3>
                <p class="text-xs {muted_cls}">Dashed thresholds at 85% (watch), 95% (strained), 100% (over capacity).</p>
              </div>
              <div id="t4-dist-badge" class="text-xs font-semibold tabular"></div>
            </div>
            <svg id="t4-bars-svg" viewBox="0 0 680 375" class="w-full h-auto" role="img" aria-label="Live 11-school utilization simulator bars"></svg>
          </div>

          <div class="{grid2_cls}">
            <div id="t4-split-grade-card" class="{card_cls} text-xs space-y-2"></div>
            <div id="t4-lr-2036-card" class="{card_cls} text-xs space-y-2"></div>
          </div>
        </div>
      </div>
    </section>

    <!-- TAB 5: 20-Claim Audit & Board Questions -->
    <section id="tab5" class="tab-panel hidden space-y-4">
      <div class="{card_cls}">
        <div class="{h_row}">
          <div>
            <h2 class="text-sm font-bold">20-Claim Closure Report Fact-Check Ledger</h2>
            <p class="text-xs {muted_cls}">Every numeric claim in ClosureBoundaryReport11526.pdf audited against ODE, OHA, PSU/FLO, and GIS records.</p>
          </div>
          <div style="min-width:220px;">
            <input id="t5-search" type="search" placeholder="Filter claims by keyword or page..." class="{ctrl_cls}" />
          </div>
        </div>
        <div id="t5-verdict-filters" class="btn-group flex flex-wrap gap-1.5 mt-3"></div>
        <div id="t5-claims-list" class="space-y-2.5 mt-3"></div>
      </div>

      <div class="{card_cls}">
        <div class="{h_row} mb-3">
          <div>
            <h2 class="text-sm font-bold">8 Technical Transparency Questions for the TTSD Board</h2>
            <p class="text-xs {muted_cls}">Constructive pre-vote audit requests grounded in public data discrepancies and modeled West-Side capacity risks.</p>
          </div>
          <button id="t5-copy-all-btn" class="btn btn-active" type="button">Copy All 8 Questions</button>
        </div>
        <div id="t5-questions-list" class="{grid2_cls}"></div>
      </div>
    </section>
  </div>
"""


def _render_dashboard_js() -> str:
    """Vanilla JS engine powering all 5 interactive tabs without external dependencies."""
    return r"""
<script>
(function() {
  const DATA = JSON.parse(document.getElementById('dashboard-data').textContent);

  const STATE = {
    tab: 'tab1',
    t1Scenario: 'v2_Base',
    t2Metric: 'util_2026_27_pct',
    t2SelectedSchool: 'Alberta Rider',
    t3Entity: 'District Neighborhood K-5',
    t3ShowPi: true,
    t3ShowV1: true,
    t3ShowFlo: true,
    t3ShowVintages: true,
    t4Option: 'Option_0_TTSD_Proposed_B2',
    t4CapBasis: 'closure',
    t4KtPct: 100,
    t4ArArtPct: 34.4156,
    t4LrPacing: 'Base'
  };

  const T2_METRICS = [
    { key: 'util_2026_27_pct', label: '2026-27 Util %', fmt: v => v.toFixed(1) + '%', tone: 'risk' },
    { key: 'acs_65_plus_pct', label: 'ACS 65+ %', fmt: v => v.toFixed(1) + '%', tone: 'warn' },
    { key: 'acs_kids_lt18_pct', label: 'ACS HH Kids <18 %', fmt: v => v.toFixed(1) + '%', tone: 'good' },
    { key: 'sfr_1990_2009_pct', label: '1990-2009 SFR %', fmt: v => v.toFixed(1) + '%', tone: 'warn' },
    { key: 'sfr_resale_5yr_pct', label: '5-Yr Resale %', fmt: v => v.toFixed(1) + '%', tone: 'accent' },
    { key: 'sale_price_2022_25', label: '2022-25 Sale Price', fmt: v => '$' + Math.round(v / 1000) + 'k', tone: 'accent' },
    { key: 'incremental_k5_2027_31', label: '2027-31 Incremental K-5', fmt: v => (v >= 0 ? '+' : '') + v.toFixed(1), tone: 'risk' }
  ];

  const ESC_MAP = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  function esc(str) {
    return String(str == null ? '' : str).replace(/[&<>"']/g, ch => ESC_MAP[ch]);
  }
  function fmtUsdM(v) {
    const m = v / 1e6;
    return (m > 0 ? '+$' : m < 0 ? '-$' : '$') + Math.abs(m).toFixed(2) + 'M';
  }
  function fmtUsd(v) {
    const abs = Math.abs(Math.round(v));
    const s = '$' + abs.toLocaleString('en-US');
    return v < 0 ? '-' + s : s;
  }
  function statusBadgeClass(u) {
    if (u >= 100) return 'badge badge-err';
    if (u >= 95) return 'badge badge-warn';
    if (u >= 85) return 'badge badge-info';
    return 'badge badge-ok';
  }
  function barColorVar(u) {
    if (u >= 100) return 'var(--error)';
    if (u >= 95) return 'var(--warning)';
    if (u >= 85) return 'var(--chart-4)';
    return 'var(--chart-1)';
  }

  const tooltip = document.getElementById('hover-tooltip');
  function showTip(evt, html) {
    tooltip.innerHTML = html;
    tooltip.classList.remove('hidden');
    const pad = 12;
    let x = evt.clientX + pad;
    let y = evt.clientY + pad;
    if (x + 280 > window.innerWidth) x = Math.max(8, evt.clientX - 280);
    if (y + 150 > window.innerHeight) y = Math.max(8, evt.clientY - 140);
    tooltip.style.left = x + 'px';
    tooltip.style.top = y + 'px';
  }
  function hideTip() {
    tooltip.classList.add('hidden');
  }

  // Offline theme switcher if present
  const themeBtn = document.getElementById('offline-theme-btn');
  if (themeBtn) {
    themeBtn.addEventListener('click', () => {
      const cur = document.documentElement.getAttribute('data-theme');
      document.documentElement.setAttribute('data-theme', cur === 'dark' ? 'light' : 'dark');
      window.dispatchEvent(new Event('themechange'));
    });
  }

  // Tab routing
  document.querySelectorAll('#main-tabs button').forEach(btn => {
    btn.addEventListener('click', () => {
      STATE.tab = btn.getAttribute('data-tab');
      document.querySelectorAll('#main-tabs button').forEach(b => b.classList.remove('btn-active'));
      btn.classList.add('btn-active');
      document.querySelectorAll('.tab-panel').forEach(p => p.classList.add('hidden'));
      document.getElementById(STATE.tab).classList.remove('hidden');
      renderActiveTab();
    });
  });

  // --- TAB 1: SCORECARD & KPIS ---
  const T1_SCENARIOS = [
    { id: 'v2_Base', label: '2031-32 v2_Base' },
    { id: 'v2_Conservative', label: '2031-32 v2_Conservative' },
    { id: 'v2_Aggressive', label: '2031-32 v2_Aggressive' },
    { id: 'v1_Base', label: '2031-32 v1_Base (No Housing)' },
    { id: '2036-37 Base', label: '2036-37 Base (RT 2.0 + KT)' }
  ];

  function initTab1() {
    const wrap = document.getElementById('t1-scenario-btns');
    wrap.innerHTML = T1_SCENARIOS.map(s =>
      `<button type="button" class="btn ${s.id === STATE.t1Scenario ? 'btn-active' : ''}" data-scen="${esc(s.id)}">${esc(s.label)}</button>`
    ).join('');
    wrap.querySelectorAll('button').forEach(b => {
      b.addEventListener('click', () => {
        STATE.t1Scenario = b.getAttribute('data-scen');
        wrap.querySelectorAll('button').forEach(x => x.classList.remove('btn-active'));
        b.classList.add('btn-active');
        renderTab1();
      });
    });
  }

  function renderTab1() {
    const scen = STATE.t1Scenario;
    const is2036 = scen === '2036-37 Base';
    document.getElementById('t1-chart-scen-lbl').textContent = scen;
    document.getElementById('t1-table-scen-lbl').textContent = scen;

    const sq = DATA.options[0];
    const opt0 = DATA.options.find(o => o.option_id === 'Option_0_TTSD_Proposed_B2');
    const opt1 = DATA.options.find(o => o.option_id === 'Option_1_Keep_AR_West_Redraw');
    const opt1b = DATA.options.find(o => o.option_id === 'Option_1b_West_Redraw_Plus_TWI');

    const distHc = is2036 ? sq.outlook_2036_base.district_headcount : sq.variants[scen].district_headcount;
    const opt0Dc = is2036 ? opt0.outlook_2036_base.west_utils['Deer Creek'] : opt0.variants[scen].schools_util_pct['Deer Creek'];
    const opt1PeakWest = is2036
      ? opt1.outlook_2036_base.peak_west_util_pct
      : Math.max(...['Alberta Rider', 'Art Rutkin', 'Deer Creek', 'Mary Woodward'].map(s => opt1.variants[scen].schools_util_pct[s]));
    const opt1bPeak = is2036
      ? opt1b.outlook_2036_base.peak_west_util_pct
      : opt1b.variants[scen].peak_school_util_pct;
    const lr36 = DATA.meta.long_range_2036_summary.Base;

    const kpis = [
      {
        label: '2026-27 Prelim K-5 (11 Schools)',
        val: '4,338',
        sub: '74.2% of 5,850 Closure Cap (AR 290 / 58%, MW 285 / 63%)'
      },
      {
        label: is2036 ? '2036-37 District Base K-5' : `2031-32 District K-5 (${scen})`,
        val: distHc.toLocaleString('en-US', { maximumFractionDigits: 1 }),
        sub: is2036 ? `vs TTSD p.54 benchmark 4,198 (+${(distHc - 4198).toFixed(1)})` : `vs 5,850 cap (${(100 * distHc / 5850).toFixed(1)}%) / 6,425 LRFP`
      },
      {
        label: 'Option 0 (TTSD B2) Deer Creek Peak',
        val: opt0Dc.toFixed(1) + '%',
        sub: is2036
          ? `West w/o AR: ${lr36.west_util_without_ar_1600_pct}% (${lr36.west_headroom_without_ar_1600} seats)`
          : `864.0 moves in 2028-29; ${opt0.variants[scen].schools_ge_100} school(s) >= 100%`,
        cls: opt0Dc >= 100 ? 'text-err' : (opt0Dc >= 85 ? 'text-warn' : '')
      },
      {
        label: 'Option 1 / 1b Balanced West Peak',
        val: opt1PeakWest.toFixed(1) + '%',
        sub: is2036
          ? `West w/ AR (2,100 cap): ${lr36.west_util_with_ar_2100_pct}% (+${lr36.west_headroom_with_ar_2100} seats)`
          : `Opt 1b district peak: ${opt1bPeak.toFixed(1)}% (0 closures, $50M asset kept)`,
        cls: opt1PeakWest < 90 ? 'text-ok' : ''
      }
    ];
    document.getElementById('t1-kpis').innerHTML = kpis.map(k => `
      <div class="subcard bg-[var(--secondary)] border border-[var(--card-border)] rounded-lg p-3">
        <div class="text-xs muted text-[var(--muted-foreground)]">${esc(k.label)}</div>
        <div class="text-xl font-bold tabular mt-1 ${k.cls || ''}">${esc(k.val)}</div>
        <div class="text-xs muted text-[var(--muted-foreground)] mt-1">${esc(k.sub)}</div>
      </div>
    `).join('');

    // Grouped SVG Bar Chart
    const svg = document.getElementById('t1-bar-svg');
    const padL = 46, padR = 16, padT = 28, padB = 78, W = 760, H = 345;
    const plotW = W - padL - padR, plotH = H - padT - padB;
    const maxY = is2036 ? 140 : 120;
    const yPx = v => padT + plotH - (Math.min(maxY, Math.max(0, v)) / maxY) * plotH;

    let svgHtml = '';
    for (let tick = 0; tick <= maxY; tick += 20) {
      const y = yPx(tick).toFixed(1);
      svgHtml += `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="var(--border)" stroke-width="1" />`;
      svgHtml += `<text x="${padL - 6}" y="${parseFloat(y) + 4}" text-anchor="end" fill="var(--muted-foreground)" font-size="12">${tick}%</text>`;
    }
    const thresholds = [
      { v: 85, c: 'var(--chart-4)', lbl: '85%' },
      { v: 95, c: 'var(--warning)', lbl: '95%' },
      { v: 100, c: 'var(--error)', lbl: '100%' }
    ];
    thresholds.forEach(t => {
      const y = yPx(t.v).toFixed(1);
      svgHtml += `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="${t.c}" stroke-width="1.5" stroke-dasharray="4 3" />`;
    });

    const series = [
      { key: 'Alberta Rider', color: 'var(--chart-1)', lbl: 'Alberta Rider' },
      { key: 'Art Rutkin', color: 'var(--chart-2)', lbl: 'Art Rutkin' },
      { key: 'Deer Creek', color: 'var(--chart-6)', lbl: 'Deer Creek' },
      { key: 'Mary Woodward', color: 'var(--chart-3)', lbl: 'Mary Woodward' }
    ];
    // Legend
    let lx = padL;
    series.forEach(sr => {
      svgHtml += `<rect x="${lx}" y="5" width="10" height="10" rx="2" fill="${sr.color}" />`;
      svgHtml += `<text x="${lx + 14}" y="14" fill="var(--foreground)" font-size="12">${esc(sr.lbl)}</text>`;
      lx += 126;
    });
    svgHtml += `<text x="${W - padR}" y="14" text-anchor="end" fill="var(--muted-foreground)" font-size="12">Dashed: 85% / 95% / 100%</text>`;

    const nOpts = DATA.options.length;
    const grpW = plotW / nOpts;
    const barW = Math.min(13, (grpW - 10) / series.length);

    DATA.options.forEach((opt, i) => {
      const gx = padL + i * grpW + (grpW - series.length * barW) / 2;
      const utilMap = is2036 ? opt.outlook_2036_base.west_utils : opt.variants[scen].schools_util_pct;
      series.forEach((sr, j) => {
        const val = utilMap[sr.key] || 0;
        const bx = (gx + j * barW).toFixed(1);
        const by = yPx(val).toFixed(1);
        const bh = Math.max(0, yPx(0) - yPx(val)).toFixed(1);
        svgHtml += `<rect class="t1-bar" data-opt="${esc(opt.short_label)}" data-school="${esc(sr.lbl)}" data-val="${val.toFixed(1)}" x="${bx}" y="${by}" width="${(barW - 1.5).toFixed(1)}" height="${bh}" rx="2" fill="${sr.color}" opacity="${val > 0 ? '0.92' : '0.15'}" />`;
      });
      const cx = (padL + i * grpW + grpW / 2).toFixed(1);
      const shortLbl = opt.short_label.replace('Opt ', '');
      svgHtml += `<text x="${cx}" y="${H - padB + 14}" text-anchor="end" transform="rotate(-24 ${cx} ${H - padB + 14})" fill="var(--foreground)" font-size="12">${esc(shortLbl)}</text>`;
    });
    svg.innerHTML = svgHtml;
    svg.querySelectorAll('.t1-bar').forEach(el => {
      el.addEventListener('mousemove', e => {
        showTip(e, `<strong>${esc(el.getAttribute('data-opt'))}</strong><br>${esc(el.getAttribute('data-school'))}: <strong>${esc(el.getAttribute('data-val'))}%</strong>`);
      });
      el.addEventListener('mouseleave', hideTip);
    });

    // Scorecard Table
    const head = `<thead><tr>
      <th>Policy Option</th>
      <th class="num">Open</th>
      <th class="num">2028-29 Moves</th>
      <th class="num">Alberta Rider</th>
      <th class="num">Art Rutkin</th>
      <th class="num">Deer Creek</th>
      <th class="num">M. Woodward</th>
      <th class="num">${is2036 ? 'West Util' : 'Dist Util'}</th>
      <th class="num">${is2036 ? 'West >=95%' : '>=95% / >=100%'}</th>
      <th class="num">Split Risk</th>
      <th class="num">10-Yr Net Ex-Repl</th>
    </tr></thead>`;

    const rows = DATA.options.map(opt => {
      const u = is2036 ? opt.outlook_2036_base.west_utils : opt.variants[scen].schools_util_pct;
      const distU = is2036 ? opt.outlook_2036_base.west_util_pct : opt.variants[scen].district_util_closure_pct;
      const ge95 = is2036 ? `${opt.outlook_2036_base.west_ge_95} / ${opt.outlook_2036_base.west_ge_100}` : `${opt.variants[scen].schools_ge_95} / ${opt.variants[scen].schools_ge_100}`;
      const dcVal = u['Deer Creek'];
      const arVal = u['Alberta Rider'];
      const mwVal = u['Mary Woodward'];
      const net10 = opt.finance_10yr.net_10yr_true_savings_ex_replacement;
      const netCls = net10 < 0 ? 'text-err' : (net10 > 0 ? 'text-ok' : '');
      return `<tr>
        <td><div class="font-semibold">${esc(opt.option_label)}</div></td>
        <td class="num">${opt.open_schools}</td>
        <td class="num">${opt.reassigned_2028_29.toFixed(0)}</td>
        <td class="num">${opt.sim.ar_closes ? '<span class="muted">Closed</span>' : arVal.toFixed(1) + '%'}</td>
        <td class="num"><span class="${statusBadgeClass(u['Art Rutkin'])}">${u['Art Rutkin'].toFixed(1)}%</span></td>
        <td class="num"><span class="${statusBadgeClass(dcVal)}">${dcVal.toFixed(1)}%</span></td>
        <td class="num">${opt.sim.mw_closes ? '<span class="muted">Closed</span>' : mwVal.toFixed(1) + '%'}</td>
        <td class="num font-semibold">${distU.toFixed(1)}%</td>
        <td class="num">${ge95}</td>
        <td class="num">${opt.split_grade_2031_32.split_grade_pressure_score.toFixed(1)}</td>
        <td class="num font-semibold ${netCls}">${fmtUsdM(net10)}</td>
      </tr>`;
    }).join('');
    document.getElementById('t1-scorecard-table').innerHTML = head + '<tbody>' + rows + '</tbody>';
  }

  // --- TAB 2: MAP & TURNOVER ---
  function initTab2() {
    const sel = document.getElementById('t2-metric-select');
    sel.innerHTML = T2_METRICS.map(m => `<option value="${esc(m.key)}">${esc(m.label)}</option>`).join('');
    sel.value = STATE.t2Metric;
    sel.addEventListener('change', () => {
      STATE.t2Metric = sel.value;
      renderTab2();
    });
  }

  function choroplethFill(val, minV, maxV, tone) {
    const t = maxV > minV ? Math.max(0, Math.min(1, (val - minV) / (maxV - minV))) : 0.5;
    const pct = Math.round(14 + t * 72);
    const baseVar = tone === 'risk'
      ? (t > 0.72 ? 'var(--error)' : (t > 0.45 ? 'var(--warning)' : 'var(--chart-1)'))
      : tone === 'good'
        ? 'var(--success)'
        : tone === 'warn'
          ? 'var(--chart-4)'
          : 'var(--chart-2)';
    return `color-mix(in srgb, ${baseVar} ${pct}%, var(--card))`;
  }

  function renderTab2() {
    const mDef = T2_METRICS.find(m => m.key === STATE.t2Metric);
    const vals = DATA.schools.map(s => Number(s.metrics[mDef.key] || 0));
    const minV = Math.min(...vals);
    const maxV = Math.max(...vals);

    const svg = document.getElementById('t2-map-svg');
    let html = `<rect x="0" y="0" width="760" height="520" fill="transparent" />`;

    DATA.schools.forEach(s => {
      const val = Number(s.metrics[mDef.key] || 0);
      const fill = choroplethFill(val, minV, maxV, mDef.tone);
      const isSel = s.name === STATE.t2SelectedSchool;
      const stroke = isSel ? 'var(--foreground)' : 'var(--border)';
      const sw = isSel ? '3.2' : '1.4';
      html += `<path class="t2-zone" data-school="${esc(s.name)}" d="${esc(s.map.svg_path)}" fill="${fill}" fill-rule="evenodd" stroke="${stroke}" stroke-width="${sw}" style="cursor:pointer; transition: opacity 0.15s;" />`;
    });

    DATA.schools.forEach(s => {
      const val = Number(s.metrics[mDef.key] || 0);
      const isSel = s.name === STATE.t2SelectedSchool;
      html += `<g style="pointer-events:none;">
        <text x="${s.map.label_x}" y="${s.map.label_y - 4}" text-anchor="middle" fill="var(--foreground)" font-size="12" font-weight="${isSel ? '700' : '600'}">${esc(s.short_name)}</text>
        <text x="${s.map.label_x}" y="${s.map.label_y + 11}" text-anchor="middle" fill="var(--foreground)" font-size="12" font-weight="700">${esc(mDef.fmt(val))}</text>
      </g>`;
    });

    // Clean SVG Legend box on left margin
    html += `<g transform="translate(18, 382)">
      <rect x="0" y="0" width="166" height="122" rx="8" fill="var(--card)" stroke="var(--border)" />
      <text x="12" y="21" fill="var(--foreground)" font-size="12" font-weight="700">${esc(mDef.label)}</text>
      <text x="12" y="40" fill="var(--muted-foreground)" font-size="12">Min: ${esc(mDef.fmt(minV))}</text>
      <text x="12" y="57" fill="var(--muted-foreground)" font-size="12">Max: ${esc(mDef.fmt(maxV))}</text>
      <rect x="12" y="68" width="26" height="12" rx="2" fill="${choroplethFill(minV, minV, maxV, mDef.tone)}" stroke="var(--border)" />
      <rect x="44" y="68" width="26" height="12" rx="2" fill="${choroplethFill((minV + maxV) / 2, minV, maxV, mDef.tone)}" stroke="var(--border)" />
      <rect x="76" y="68" width="26" height="12" rx="2" fill="${choroplethFill(maxV, minV, maxV, mDef.tone)}" stroke="var(--border)" />
      <text x="12" y="102" fill="var(--muted-foreground)" font-size="12">Click zone to inspect</text>
    </g>`;

    svg.innerHTML = html;
    svg.querySelectorAll('.t2-zone').forEach(el => {
      const sName = el.getAttribute('data-school');
      const s = DATA.schools.find(x => x.name === sName);
      el.addEventListener('click', () => {
        STATE.t2SelectedSchool = sName;
        renderTab2();
      });
      el.addEventListener('mousemove', e => {
        const val = Number(s.metrics[mDef.key] || 0);
        showTip(e, `<strong>${esc(s.name)}</strong><br>${esc(mDef.label)}: <strong>${esc(mDef.fmt(val))}</strong><br>2026-27: ${s.prelim_2026_27} / ${s.capacities.closure} (${s.metrics.util_2026_27_pct}%)<br>2031-32 v2_Base: ${s.metrics.v2_base_2031_32}`);
      });
      el.addEventListener('mouseleave', hideTip);
    });

    // School Profile Sidebar
    const selSchool = DATA.schools.find(x => x.name === STATE.t2SelectedSchool);
    const m = selSchool.metrics;
    const cap = selSchool.capacities;
    document.getElementById('t2-school-profile').innerHTML = `
      <div class="flex items-center justify-between gap-2 mb-2">
        <div>
          <h3 class="text-sm font-bold">${esc(selSchool.name)} Elementary</h3>
          <p class="text-xs muted text-[var(--muted-foreground)]">Built ${cap.year_built} &middot; ${selSchool.west_side ? 'West-Side Super-Zone' : 'Central / East TTSD'}</p>
        </div>
        <span class="${statusBadgeClass(m.util_2026_27_pct)}">${m.util_2026_27_pct}% Util</span>
      </div>
      <div class="grid grid-cols-2 gap-2 text-xs">
        <div class="subcard bg-[var(--secondary)] border border-[var(--card-border)] rounded-lg p-2">
          <div class="muted text-[var(--muted-foreground)]">2026-27 Prelim / Closure Cap</div>
          <div class="font-bold tabular mt-0.5">${selSchool.prelim_2026_27} / ${cap.closure} (LRFP ${cap.lrfp_main})</div>
        </div>
        <div class="subcard bg-[var(--secondary)] border border-[var(--card-border)] rounded-lg p-2">
          <div class="muted text-[var(--muted-foreground)]">2031-32 v1 &rarr; v2 Base</div>
          <div class="font-bold tabular mt-0.5">${m.v1_base_2031_32} &rarr; ${m.v2_base_2031_32} (+${m.incremental_k5_2027_31})</div>
        </div>
        <div class="subcard bg-[var(--secondary)] border border-[var(--card-border)] rounded-lg p-2">
          <div class="muted text-[var(--muted-foreground)]">ACS 65+ / HH w/ Kids &lt;18</div>
          <div class="font-bold tabular mt-0.5">${m.acs_65_plus_pct}% (#${m.rank_65_plus}) / ${m.acs_kids_lt18_pct}% (#${m.rank_kids_lt18})</div>
        </div>
        <div class="subcard bg-[var(--secondary)] border border-[var(--card-border)] rounded-lg p-2">
          <div class="muted text-[var(--muted-foreground)]">5-Yr SFR Resale / 1990-09 Cohort</div>
          <div class="font-bold tabular mt-0.5">${m.sfr_resale_5yr_pct}% (#${m.rank_resale_5yr}) / ${m.sfr_1990_2009_pct}%</div>
        </div>
        <div class="subcard bg-[var(--secondary)] border border-[var(--card-border)] rounded-lg p-2">
          <div class="muted text-[var(--muted-foreground)]">2022-25 Sale Price (${m.n_sales_2022_25} sales)</div>
          <div class="font-bold tabular mt-0.5">${fmtUsd(m.sale_price_2022_25)} (Med Built ${m.median_year_built})</div>
        </div>
        <div class="subcard bg-[var(--secondary)] border border-[var(--card-border)] rounded-lg p-2">
          <div class="muted text-[var(--muted-foreground)]">Post-Split GPR / 2019-26 K-5</div>
          <div class="font-bold tabular mt-0.5">${m.post_split_gpr_k4_15 != null ? m.post_split_gpr_k4_15.toFixed(3) : 'N/A'} / ${m.k5_pct_change_2019_2026 != null ? m.k5_pct_change_2019_2026.toFixed(1) + '%' : '2023 Opened'}</div>
        </div>
      </div>
    `;

    // Alberta Rider King City 55+ vs Bull Mountain Breakdown Card
    const sub = DATA.alberta_rider_submarkets;
    const bm = sub.submarkets[0];
    const kc = sub.submarkets[1];
    document.getElementById('t2-submarket-card').innerHTML = `
      <h3 class="text-sm font-bold mb-1">Alberta Rider Sub-Market Split: King City 55+ vs. Bull Mountain</h3>
      <p class="text-xs muted text-[var(--muted-foreground)] mb-2">Explains why AR ranks #1 in both 65+ share (47.3%) AND 5-yr SFR resale turnover (23.5%), refuting "frozen homes" lock-in.</p>
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
        <div class="subcard bg-[var(--secondary)] border border-[var(--card-border)] rounded-lg p-2.5">
          <div class="font-bold text-warn">King City (55+ Senior Core)</div>
          <div class="mt-1 tabular">${kc.n_sfr_parcels} SFR (${kc.share_of_ar_sfr_pct}%) + ${kc.n_mfr_102_condos} MFR condos</div>
          <div class="tabular">Built ${kc.sfr_median_year_built} &middot; ${kc.sfr_median_bldgsqft} sf &middot; ${fmtUsd(kc.sfr_median_sale_price_2022_2025)}</div>
          <div class="tabular font-semibold mt-0.5">5-Yr Resale: ${kc.sfr_pct_resale_turnover_5yr_2021_2025}% SFR / ${kc.mfr_102_pct_turnover_5yr_2021_2025}% Condo</div>
        </div>
        <div class="subcard bg-[var(--secondary)] border border-[var(--card-border)] rounded-lg p-2.5">
          <div class="font-bold text-primary">Bull Mountain (Tigard + Uninc.)</div>
          <div class="mt-1 tabular">${bm.n_sfr_parcels} SFR (${bm.share_of_ar_sfr_pct}%) &middot; ${bm.sfr_pct_built_1990_2009}% built 1990-09</div>
          <div class="tabular">Built ${bm.sfr_median_year_built} &middot; ${bm.sfr_median_bldgsqft} sf &middot; ${fmtUsd(bm.sfr_median_sale_price_2022_2025)}</div>
          <div class="tabular font-semibold mt-0.5">5-Yr Resale: ${bm.sfr_pct_resale_turnover_5yr_2021_2025}% (post-split GPR 1.005)</div>
        </div>
      </div>
      <div class="flex flex-wrap gap-1.5 mt-2">
        ${DATA.hypotheses.map(h => {
          const cls = h.verdict === 'supported' ? 'badge-ok' : (h.verdict === 'refuted' ? 'badge-err' : 'badge-warn');
          return `<span class="badge ${cls}">${esc(h.id.split('_')[0])}: ${esc(h.verdict)}</span>`;
        }).join('')}
      </div>
    `;
  }

  // --- TAB 3: FORECAST & DEMOGRAPHER AUDIT ---
  function initTab3() {
    const sel = document.getElementById('t3-entity-select');
    const keys = Object.keys(DATA.forecast_entities);
    sel.innerHTML = keys.map(k => `<option value="${esc(k)}">${esc(DATA.forecast_entities[k].label)}</option>`).join('');
    sel.value = STATE.t3Entity;
    sel.addEventListener('change', () => { STATE.t3Entity = sel.value; renderTab3(); });

    [['t3-chk-pi', 't3ShowPi'], ['t3-chk-v1', 't3ShowV1'], ['t3-chk-flo', 't3ShowFlo'], ['t3-chk-vint', 't3ShowVintages']].forEach(([id, prop]) => {
      document.getElementById(id).addEventListener('change', e => {
        STATE[prop] = e.target.checked;
        renderTab3();
      });
    });
  }

  function buildLinePath(pts, xPx, yPx) {
    let d = '';
    let penDown = false;
    pts.forEach(p => {
      if (p.value == null) { penDown = false; return; }
      const cmd = penDown ? 'L' : 'M';
      d += `${cmd}${xPx(p.year).toFixed(1)},${yPx(p.value).toFixed(1)}`;
      penDown = true;
    });
    return d;
  }

  function renderTab3() {
    const ent = DATA.forecast_entities[STATE.t3Entity];
    document.getElementById('t3-chart-title').textContent = `${ent.label} — Trajectory & Vintage Audit`;
    const flo35 = ent.flo_dec_2025.find(p => p.year === 2035);
    const floBadge = document.getElementById('t3-flo-2035-badge');
    floBadge.textContent = flo35 ? `FLO Dec 2025 (2035-36): ${flo35.value.toFixed(0)} vs v2_Base (2031-32): ${ent.v2_base[ent.v2_base.length - 1].toFixed(1)}` : `v2_Base 2031-32: ${ent.v2_base[ent.v2_base.length - 1].toFixed(1)}`;

    // Gather Y range across active series
    const allY = [];
    ent.ode_2015_2025.forEach(p => { if (p.value != null) allY.push(p.value); });
    allY.push(ent.prelim_2026_27);
    ent.v2_base.forEach(v => allY.push(v));
    if (STATE.t3ShowV1) ent.v1_base.forEach(v => allY.push(v));
    if (STATE.t3ShowPi) { ent.p10.forEach(v => allY.push(v)); ent.p90.forEach(v => allY.push(v)); }
    if (STATE.t3ShowFlo) ent.flo_dec_2025.filter(p => p.year <= 2031).forEach(p => allY.push(p.value));
    if (STATE.t3ShowVintages) ent.historical_vintages.forEach(hv => hv.points.forEach(p => allY.push(p.value)));

    const rawMin = Math.min(...allY), rawMax = Math.max(...allY);
    const span = Math.max(40, rawMax - rawMin);
    const yMin = Math.max(0, Math.floor((rawMin - span * 0.12) / 10) * 10);
    const yMax = Math.ceil((rawMax + span * 0.12) / 10) * 10;

    const padL = 54, padR = 36, padT = 34, padB = 42, W = 760, H = 360;
    const plotW = W - padL - padR, plotH = H - padT - padB;
    const minYr = 2015, maxYr = 2031;
    const xPx = yr => padL + ((yr - minYr) / (maxYr - minYr)) * plotW;
    const yPx = val => padT + plotH - ((val - yMin) / Math.max(1, yMax - yMin)) * plotH;

    let svgHtml = '';
    // Grid & axes
    for (let i = 0; i <= 5; i++) {
      const val = yMin + ((yMax - yMin) * i) / 5;
      const y = yPx(val).toFixed(1);
      svgHtml += `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="var(--border)" stroke-width="1" />`;
      svgHtml += `<text x="${padL - 8}" y="${parseFloat(y) + 4}" text-anchor="end" fill="var(--muted-foreground)" font-size="12">${Math.round(val).toLocaleString()}</text>`;
    }
    for (let yr = 2015; yr <= 2031; yr += 2) {
      const x = xPx(yr).toFixed(1);
      svgHtml += `<text x="${x}" y="${H - 14}" text-anchor="middle" fill="var(--muted-foreground)" font-size="12">${yr}-${String(yr + 1).slice(-2)}</text>`;
    }
    // Vertical anchor marker at 2026
    svgHtml += `<line x1="${xPx(2026).toFixed(1)}" y1="${padT}" x2="${xPx(2026).toFixed(1)}" y2="${H - padB}" stroke="var(--border)" stroke-dasharray="3 3" />`;

    // Historical Vintages
    if (STATE.t3ShowVintages) {
      ent.historical_vintages.forEach(hv => {
        const d = buildLinePath(hv.points, xPx, yPx);
        if (d) {
          svgHtml += `<path d="${d}" fill="none" stroke="var(--muted-foreground)" stroke-width="1.2" opacity="0.32" />`;
        }
      });
    }

    // 80% & 50% PI Bands
    if (STATE.t3ShowPi) {
      const yrs = ent.forecast_years;
      const poly80 = [
        ...yrs.map((y, idx) => `${xPx(y).toFixed(1)},${yPx(ent.p90[idx]).toFixed(1)}`),
        ...[...yrs].reverse().map((y, idx) => `${xPx(y).toFixed(1)},${yPx(ent.p10[yrs.length - 1 - idx]).toFixed(1)}`)
      ].join(' ');
      const poly50 = [
        ...yrs.map((y, idx) => `${xPx(y).toFixed(1)},${yPx(ent.p75[idx]).toFixed(1)}`),
        ...[...yrs].reverse().map((y, idx) => `${xPx(y).toFixed(1)},${yPx(ent.p25[yrs.length - 1 - idx]).toFixed(1)}`)
      ].join(' ');
      svgHtml += `<polygon points="${poly80}" fill="var(--chart-1)" opacity="0.14" />`;
      svgHtml += `<polygon points="${poly50}" fill="var(--chart-1)" opacity="0.24" />`;
    }

    // ODE line
    const odeD = buildLinePath(ent.ode_2015_2025, xPx, yPx);
    if (odeD) {
      svgHtml += `<path d="${odeD}" fill="none" stroke="var(--foreground)" stroke-width="2.5" />`;
    }
    // Bridge 2025 -> 2026 Prelim if 2025 exists
    const ode25 = ent.ode_2015_2025.find(p => p.year === 2025);
    if (ode25 && ode25.value != null) {
      svgHtml += `<line x1="${xPx(2025).toFixed(1)}" y1="${yPx(ode25.value).toFixed(1)}" x2="${xPx(2026).toFixed(1)}" y2="${yPx(ent.prelim_2026_27).toFixed(1)}" stroke="var(--foreground)" stroke-width="2" stroke-dasharray="3 2" />`;
    }

    // v1_Base
    if (STATE.t3ShowV1) {
      const v1Pts = ent.forecast_years.map((y, idx) => ({ year: y, value: ent.v1_base[idx] }));
      svgHtml += `<path d="${buildLinePath(v1Pts, xPx, yPx)}" fill="none" stroke="var(--chart-2)" stroke-width="2.2" stroke-dasharray="6 4" />`;
    }
    // v2_Base
    const v2Pts = ent.forecast_years.map((y, idx) => ({ year: y, value: ent.v2_base[idx] }));
    svgHtml += `<path d="${buildLinePath(v2Pts, xPx, yPx)}" fill="none" stroke="var(--chart-1)" stroke-width="2.8" />`;

    // FLO Dec 2025
    if (STATE.t3ShowFlo) {
      const floPts = ent.flo_dec_2025.filter(p => p.year <= 2031);
      if (floPts.length > 1) {
        svgHtml += `<path d="${buildLinePath(floPts, xPx, yPx)}" fill="none" stroke="var(--warning)" stroke-width="2.2" stroke-dasharray="2 3" />`;
        floPts.forEach(p => {
          svgHtml += `<circle cx="${xPx(p.year).toFixed(1)}" cy="${yPx(p.value).toFixed(1)}" r="3.2" fill="var(--warning)" />`;
        });
      }
    }

    // Prelim 2026-27 dot + v2 points for hover
    svgHtml += `<circle cx="${xPx(2026).toFixed(1)}" cy="${yPx(ent.prelim_2026_27).toFixed(1)}" r="4.5" fill="var(--foreground)" stroke="var(--card)" stroke-width="1.5" />`;
    for (let yr = 2015; yr <= 2031; yr++) {
      const x = xPx(yr).toFixed(1);
      svgHtml += `<rect class="t3-hover-col" data-yr="${yr}" x="${(parseFloat(x) - plotW / 32).toFixed(1)}" y="${padT}" width="${(plotW / 16).toFixed(1)}" height="${plotH}" fill="transparent" />`;
    }

    // Legend
    svgHtml += `<g transform="translate(${padL}, 8)" font-size="12">
      <line x1="0" y1="6" x2="16" y2="6" stroke="var(--foreground)" stroke-width="2.5" /><text x="20" y="10" fill="var(--foreground)">ODE / Prelim</text>
      <line x1="112" y1="6" x2="128" y2="6" stroke="var(--chart-1)" stroke-width="2.8" /><text x="132" y="10" fill="var(--foreground)">v2 Base</text>
      <line x1="202" y1="6" x2="218" y2="6" stroke="var(--chart-2)" stroke-width="2.2" stroke-dasharray="5 3" /><text x="222" y="10" fill="var(--foreground)">v1 Base</text>
      <line x1="292" y1="6" x2="308" y2="6" stroke="var(--warning)" stroke-width="2.2" stroke-dasharray="2 2" /><text x="312" y="10" fill="var(--foreground)">FLO Dec 2025</text>
      <line x1="418" y1="6" x2="434" y2="6" stroke="var(--muted-foreground)" stroke-width="1.4" opacity="0.6" /><text x="438" y="10" fill="var(--muted-foreground)">PSU/FLO Vintages</text>
    </g>`;

    const svg = document.getElementById('t3-traj-svg');
    svg.innerHTML = svgHtml;
    svg.querySelectorAll('.t3-hover-col').forEach(col => {
      col.addEventListener('mousemove', e => {
        const yr = parseInt(col.getAttribute('data-yr'), 10);
        const sy = `${yr}-${String(yr + 1).slice(-2)}`;
        const lines = [`<strong>${esc(sy)}</strong>`];
        const odeP = ent.ode_2015_2025.find(p => p.year === yr);
        if (odeP && odeP.value != null) lines.push(`ODE Audited: <strong>${odeP.value.toFixed(0)}</strong>`);
        if (yr === 2026) lines.push(`Prelim 26-27: <strong>${ent.prelim_2026_27.toFixed(0)}</strong>`);
        const fIdx = ent.forecast_years.indexOf(yr);
        if (fIdx >= 0) {
          lines.push(`v2 Base: <strong>${ent.v2_base[fIdx].toFixed(1)}</strong> (80% PI: ${ent.p10[fIdx].toFixed(0)}&ndash;${ent.p90[fIdx].toFixed(0)})`);
          lines.push(`v1 Base: ${ent.v1_base[fIdx].toFixed(1)}`);
        }
        const floP = ent.flo_dec_2025.find(p => p.year === yr);
        if (floP) lines.push(`FLO Dec 2025: ${floP.value.toFixed(0)}`);
        showTip(e, lines.join('<br>'));
      });
      col.addEventListener('mouseleave', hideTip);
    });

    // 4-Component Source Decomposition
    const dc = ent.decomposition;
    const comps = [
      { label: 'Cohort Aging', val: dc.cohort_aging, color: 'var(--error)' },
      { label: 'Birth Trend', val: dc.birth_trend, color: 'var(--warning)' },
      { label: 'Baseline GPR', val: dc.baseline_gpr_migration, color: 'var(--chart-2)' },
      { label: 'Housing Yield', val: dc.incremental_housing_yield, color: 'var(--success)' }
    ];
    const maxAbs = Math.max(15, ...comps.map(c => Math.abs(c.val)));
    const dSvg = document.getElementById('t3-decomp-svg');
    const lblX = 98, plotL = 160, plotR = 404, zX = (plotL + plotR) / 2, halfW = (plotR - plotL) / 2;
    let dHtml = `<line x1="${zX.toFixed(1)}" y1="14" x2="${zX.toFixed(1)}" y2="188" stroke="var(--border)" stroke-width="1.5" />`;
    comps.forEach((c, idx) => {
      const y = 26 + idx * 42;
      const bw = (Math.abs(c.val) / maxAbs) * halfW;
      const bx = c.val >= 0 ? zX : zX - bw;
      dHtml += `<text x="${lblX}" y="${y + 15}" text-anchor="end" fill="var(--foreground)" font-size="12">${esc(c.label)}</text>`;
      dHtml += `<rect x="${bx.toFixed(1)}" y="${y}" width="${Math.max(2, bw).toFixed(1)}" height="22" rx="3" fill="${c.color}" />`;
      const tx = c.val >= 0 ? zX + bw + 6 : zX - bw - 6;
      const anc = c.val >= 0 ? 'start' : 'end';
      dHtml += `<text x="${tx.toFixed(1)}" y="${y + 15}" text-anchor="${anc}" fill="var(--foreground)" font-size="12" font-weight="600">${c.val >= 0 ? '+' : ''}${c.val.toFixed(1)}</text>`;
    });
    dSvg.innerHTML = dHtml;

    document.getElementById('t3-decomp-cards').innerHTML = `
      <div class="subcard bg-[var(--secondary)] border border-[var(--card-border)] rounded-lg p-2.5">
        <div class="muted text-[var(--muted-foreground)]">2026-27 Prelim</div>
        <div class="text-lg font-bold tabular">${dc.prelim_2026_27.toFixed(0)}</div>
      </div>
      <div class="subcard bg-[var(--secondary)] border border-[var(--card-border)] rounded-lg p-2.5">
        <div class="muted text-[var(--muted-foreground)]">2031-32 v2_Base</div>
        <div class="text-lg font-bold tabular">${dc.v2_base_2031_32.toFixed(1)}</div>
      </div>
      <div class="subcard bg-[var(--secondary)] border border-[var(--card-border)] rounded-lg p-2.5">
        <div class="muted text-[var(--muted-foreground)]">Net Change (26&rarr;31)</div>
        <div class="text-lg font-bold tabular ${dc.net_change_v2 >= 0 ? 'text-ok' : 'text-warn'}">${dc.net_change_v2 >= 0 ? '+' : ''}${dc.net_change_v2.toFixed(1)}</div>
      </div>
      <div class="subcard bg-[var(--secondary)] border border-[var(--card-border)] rounded-lg p-2.5">
        <div class="muted text-[var(--muted-foreground)]">v1 Demog. Baseline</div>
        <div class="text-lg font-bold tabular">${dc.v1_base_2031_32.toFixed(1)} <span class="text-xs muted">(err ${dc.identity_error})</span></div>
      </div>
    `;
  }

  // --- TAB 4: INTERACTIVE CLOSURE & CAPACITY SIMULATOR ---
  function initTab4() {
    const optSel = document.getElementById('t4-opt-select');
    optSel.innerHTML = DATA.options.map(o => `<option value="${esc(o.option_id)}">${esc(o.option_label)}</option>`).join('');
    optSel.value = STATE.t4Option;
    optSel.addEventListener('change', () => {
      STATE.t4Option = optSel.value;
      const opt = DATA.options.find(o => o.option_id === STATE.t4Option);
      STATE.t4ArArtPct = Number((opt.sim.default_ar_art_share * 100).toFixed(4));
      document.getElementById('t4-split-slider').value = String(STATE.t4ArArtPct.toFixed(1));
      renderTab4();
    });

    const capBtns = [
      { id: 'closure', lbl: 'Closure (5,850)' },
      { id: 'lrfp_main', lbl: '2024 LRFP (6,425)' },
      { id: 'lrfp_portables', lbl: 'LRFP+Port. (6,825)' }
    ];
    const capWrap = document.getElementById('t4-cap-btns');
    capWrap.innerHTML = capBtns.map(b => `<button type="button" class="btn ${b.id === STATE.t4CapBasis ? 'btn-active' : ''}" data-cap="${b.id}">${esc(b.lbl)}</button>`).join('');
    capWrap.querySelectorAll('button').forEach(b => {
      b.addEventListener('click', () => {
        STATE.t4CapBasis = b.getAttribute('data-cap');
        capWrap.querySelectorAll('button').forEach(x => x.classList.remove('btn-active'));
        b.classList.add('btn-active');
        renderTab4();
      });
    });

    const lrBtns = ['Low', 'Base', 'High'];
    const lrWrap = document.getElementById('t4-lr-btns');
    lrWrap.innerHTML = lrBtns.map(p => `<button type="button" class="btn ${p === STATE.t4LrPacing ? 'btn-active' : ''}" data-lr="${p}">${esc(p)} Pacing</button>`).join('');
    lrWrap.querySelectorAll('button').forEach(b => {
      b.addEventListener('click', () => {
        STATE.t4LrPacing = b.getAttribute('data-lr');
        lrWrap.querySelectorAll('button').forEach(x => x.classList.remove('btn-active'));
        b.classList.add('btn-active');
        renderTab4();
      });
    });

    document.getElementById('t4-kt-slider').addEventListener('input', e => {
      STATE.t4KtPct = parseInt(e.target.value, 10);
      renderTab4();
    });
    document.getElementById('t4-split-slider').addEventListener('input', e => {
      STATE.t4ArArtPct = parseFloat(e.target.value);
      renderTab4();
    });
  }

  function schoolCapForBasis(school, opt, capBasis) {
    if (capBasis === 'lrfp_main') return school.capacities.lrfp_main;
    if (capBasis === 'lrfp_portables') return school.capacities.lrfp_portables;
    if (opt.sim.dc_portables_retained && school.name === 'Deer Creek') {
      return school.capacities.lrfp_portables; // Option 3 retains DC's 75 portable seats (600)
    }
    return school.capacities.closure;
  }

  function renderTab4() {
    const opt = DATA.options.find(o => o.option_id === STATE.t4Option);
    document.getElementById('t4-opt-desc').textContent = opt.description;

    const ktMult = STATE.t4KtPct / 100.0;
    const ktYield = ktMult * DATA.sim_globals.dc_kt_base_excess_2031;
    const deltaKt = (ktMult - 1.0) * DATA.sim_globals.dc_kt_base_excess_2031;
    document.getElementById('t4-kt-val').textContent = `${STATE.t4KtPct}% of Base (${ktYield.toFixed(1)} K-5)`;

    const arArtFrac = STATE.t4ArArtPct / 100.0;
    const arArtLabel = STATE.t4ArArtPct.toFixed(1);
    const arDcLabel = (100 - STATE.t4ArArtPct).toFixed(1);
    document.getElementById('t4-split-val').textContent = `${arArtLabel}% Art / ${arDcLabel}% DC`;
    const shiftStudents = (arArtFrac - opt.sim.default_ar_art_share) * DATA.sim_globals.ar_sq_v2b_2031;
    const shiftDisplay = Math.abs(shiftStudents) < 0.05 ? '0.0' : shiftStudents.toFixed(1);
    document.getElementById('t4-split-note').textContent = opt.sim.ar_closes
      ? `Active: shifting ${shiftDisplay} AR students vs option default.`
      : 'AR remains open in this option (split slider shifts students when AR closes in Opts 0, 3a, 3b, 5B).';

    // Simulate 2031-32 headcounts conserving exact total
    const baseHc = opt.variants.v2_Base.schools_hc;
    const simHc = {};
    DATA.schools.forEach(s => { simHc[s.name] = baseHc[s.name]; });

    // Apply KT Realization delta
    simHc['Alberta Rider'] += deltaKt * (opt.sim.kt_routing['Alberta Rider'] || 0);
    simHc['Deer Creek'] += deltaKt * (opt.sim.kt_routing['Deer Creek'] || 0);

    // Apply AR split delta if AR closes
    if (opt.sim.ar_closes) {
      const shiftArt = (arArtFrac - opt.sim.default_ar_art_share) * DATA.sim_globals.ar_sq_v2b_2031;
      simHc['Art Rutkin'] += shiftArt;
      simHc['Deer Creek'] -= shiftArt;
    }

    // Compute live utilization & split-grade metrics across open schools
    let totalHc = 0, totalCap = 0, ge85 = 0, ge95 = 0, ge100 = 0;
    let totalSections = 0, totalOptSections = 0, totalSmall = 0, totalAwk51_62 = 0, overRoomsSchools = 0;
    const rows = DATA.schools.map(s => {
      const closed = (s.name === 'Alberta Rider' && opt.sim.ar_closes) || (s.name === 'Mary Woodward' && opt.sim.mw_closes);
      const hc = closed ? 0 : Math.max(0, simHc[s.name]);
      const cap = schoolCapForBasis(s, opt, STATE.t4CapBasis);
      const util = closed ? 0 : (100.0 * hc / cap);
      if (!closed) {
        totalHc += hc;
        totalCap += cap;
        if (util >= 85) ge85++;
        if (util >= 95) ge95++;
        if (util >= 100) ge100++;

        // Exact split-grade calculation matching options_v3.py
        let secsSingle = 0, smallLt38 = 0, awk51_62 = 0;
        s.grades_2031_shares.forEach(sh => {
          const g = hc * sh;
          if (g > 0) secsSingle += Math.ceil(g / 25.0);
          if (g < 38.0) smallLt38++;
          if (g > 50.0 && g < 63.0) awk51_62++;
        });
        const secsOpt = hc > 0 ? Math.ceil(hc / 25.0) : 0;
        totalSections += secsSingle;
        totalOptSections += secsOpt;
        totalSmall += smallLt38;
        totalAwk51_62 += awk51_62;
        const rooms = Math.round(cap / 25.0);
        if (secsSingle > rooms) overRoomsSchools++;
      }
      return { school: s, closed, hc, cap, util };
    });

    const distUtil = totalCap > 0 ? (100.0 * totalHc / totalCap) : 0;
    document.getElementById('t4-dist-badge').innerHTML =
      `District: ${totalHc.toFixed(1)} / ${totalCap.toLocaleString()} (${distUtil.toFixed(1)}%) &middot; ` +
      `<span class="${ge100 > 0 ? 'text-err' : (ge95 > 0 ? 'text-warn' : 'text-ok')}">&ge;95%: ${ge95} | &ge;100%: ${ge100}</span>`;

    // Live SVG Bars
    const svg = document.getElementById('t4-bars-svg');
    const padL = 112, padR = 168, padT = 22, padB = 26, W = 680, H = 375;
    const plotW = W - padL - padR, rowH = (H - padT - padB) / 11;
    const maxPct = 130;
    const xPx = u => padL + (Math.min(maxPct, Math.max(0, u)) / maxPct) * plotW;

    let bHtml = '';
    [0, 50, 85, 95, 100, 120].forEach(t => {
      const x = xPx(t).toFixed(1);
      const isThresh = t === 85 || t === 95 || t === 100;
      const stroke = t === 100 ? 'var(--error)' : (t === 95 ? 'var(--warning)' : (t === 85 ? 'var(--chart-4)' : 'var(--border)'));
      bHtml += `<line x1="${x}" y1="${padT}" x2="${x}" y2="${H - padB}" stroke="${stroke}" stroke-width="${isThresh ? '1.4' : '1'}" ${isThresh ? 'stroke-dasharray="4 3"' : ''} />`;
      if (t === 95) {
        bHtml += `<text x="${x}" y="14" text-anchor="middle" fill="var(--warning)" font-size="12" font-weight="600">95%</text>`;
      } else {
        bHtml += `<text x="${x}" y="${H - 8}" text-anchor="middle" fill="${t === 100 ? 'var(--error)' : 'var(--muted-foreground)'}" font-size="12" font-weight="${t >= 85 ? '600' : '400'}">${t}%</text>`;
      }
    });

    rows.forEach((r, idx) => {
      const y = padT + idx * rowH;
      const bh = rowH - 8;
      bHtml += `<text x="${padL - 8}" y="${(y + bh * 0.72).toFixed(1)}" text-anchor="end" fill="${r.closed ? 'var(--muted-foreground)' : 'var(--foreground)'}" font-size="12" font-weight="${r.school.west_side ? '700' : '500'}">${esc(r.school.short_name)}</text>`;
      bHtml += `<rect x="${padL}" y="${y + 2}" width="${plotW}" height="${bh}" rx="4" fill="var(--secondary)" />`;
      if (r.closed) {
        bHtml += `<text x="${padL + 8}" y="${(y + bh * 0.72).toFixed(1)}" fill="var(--muted-foreground)" font-size="12" font-style="italic">Closed (Swing / Reassigned)</text>`;
      } else {
        const w = Math.max(2, xPx(r.util) - padL);
        const col = barColorVar(r.util);
        bHtml += `<rect x="${padL}" y="${y + 2}" width="${w.toFixed(1)}" height="${bh}" rx="4" fill="${col}" />`;
        const flag = r.util >= 100 ? ' OVER' : (r.util >= 95 ? ' HIGH' : '');
        bHtml += `<text x="${W - padR + 8}" y="${(y + bh * 0.72).toFixed(1)}" fill="${r.util >= 95 ? col : 'var(--foreground)'}" font-size="12" font-weight="600">${r.hc.toFixed(0)}/${r.cap} (${r.util.toFixed(1)}%)${flag}</text>`;
      }
    });
    svg.innerHTML = bHtml;

    // Live Split-Grade Pressure Card
    const splitGap = Math.max(0, totalSections - totalOptSections);
    const livePressure = 2.0 * totalSmall + 1.0 * totalAwk51_62 + 0.5 * splitGap;
    const meanClass = totalSections > 0 ? (totalHc / totalSections) : 0;
    document.getElementById('t4-split-grade-card').innerHTML = `
      <h3 class="text-sm font-bold">Live Split-Grade &amp; Section Risk (2031-32)</h3>
      <div class="grid grid-cols-2 gap-2">
        <div class="subcard bg-[var(--secondary)] border border-[var(--card-border)] rounded-lg p-2">
          <div class="muted text-[var(--muted-foreground)]">Single-Grade Sections</div>
          <div class="text-lg font-bold tabular">${totalSections} <span class="text-xs muted">(opt ${totalOptSections})</span></div>
        </div>
        <div class="subcard bg-[var(--secondary)] border border-[var(--card-border)] rounded-lg p-2">
          <div class="muted text-[var(--muted-foreground)]">Split Pressure Score</div>
          <div class="text-lg font-bold tabular">${livePressure.toFixed(1)}</div>
        </div>
        <div class="subcard bg-[var(--secondary)] border border-[var(--card-border)] rounded-lg p-2">
          <div class="muted text-[var(--muted-foreground)]">Implied Mean Class</div>
          <div class="text-lg font-bold tabular">${meanClass.toFixed(2)}</div>
        </div>
        <div class="subcard bg-[var(--secondary)] border border-[var(--card-border)] rounded-lg p-2">
          <div class="muted text-[var(--muted-foreground)]">Schools &gt; Functional Rooms</div>
          <div class="text-lg font-bold tabular ${overRoomsSchools > 1 ? 'text-warn' : ''}">${overRoomsSchools} (Grades &lt;38: ${totalSmall})</div>
        </div>
      </div>
    `;

    // Live 10-Year Net Financial Readout (dynamically updates DC portable risk if DC >= 100%)
    const dcRow = rows.find(r => r.school.name === 'Deer Creek');
    const dcRiskTriggered = dcRow.util >= 100.0;
    const dcRiskUsd = dcRiskTriggered ? DATA.sim_globals.dc_portable_risk_mid_usd : 0.0;
    const fin = opt.finance_10yr;
    const netExRepl = fin.true_10yr_site_facility_savings + fin.swing_site_portable_bond_avoidance - fin.reopening_transition_friction_cost - fin.bond_2025_stranded_exposure - dcRiskUsd;
    const netIncl = netExRepl - fin.replacement_school_capital_risk_if_disposed;

    document.getElementById('t4-finance-card').innerHTML = `
      <div class="font-bold text-sm">10-Year Net True Site+Bond Value (2027&ndash;2036)</div>
      <div class="flex justify-between"><span>True Site+Facility Savings (${fin.closure_operating_years} yrs, net of ${fin.swing_host_years} swing yrs):</span><span class="tabular font-semibold">${fmtUsdM(fin.true_10yr_site_facility_savings)}</span></div>
      <div class="flex justify-between"><span>Swing-Site Portable Bond Avoidance:</span><span class="tabular font-semibold">${fmtUsdM(fin.swing_site_portable_bond_avoidance)}</span></div>
      ${fin.reopening_transition_friction_cost > 0 ? `<div class="flex justify-between text-warn"><span>2030 Reopening Friction:</span><span class="tabular font-semibold">-${fmtUsdM(fin.reopening_transition_friction_cost).replace('+$', '$')}</span></div>` : ''}
      ${fin.bond_2025_stranded_exposure > 0 ? `<div class="flex justify-between text-err"><span>2025 Stranded Bond Exposure (MW):</span><span class="tabular font-semibold">-${fmtUsdM(fin.bond_2025_stranded_exposure).replace('+$', '$')}</span></div>` : ''}
      <div class="flex justify-between ${dcRiskTriggered ? 'text-err' : 'muted text-muted'}">
        <span>Deer Creek Portable/Add. Risk (${dcRow.util.toFixed(1)}%):</span>
        <span class="tabular font-semibold">${dcRiskTriggered ? '-$1.15M ($0.8M-$1.5M)' : '$0.00M (<100%)'}</span>
      </div>
      <div class="border-t border-[var(--border)] pt-1.5 flex justify-between font-bold">
        <span>Net 10-Yr Ex-Replacement Option:</span>
        <span class="tabular ${netExRepl >= 0 ? 'text-ok' : 'text-err'}">${fmtUsdM(netExRepl)}</span>
      </div>
      <div class="flex justify-between">
        <span>2005 AR Replacement Capital Asset ($50M):</span>
        <span class="tabular font-semibold ${fin.replacement_school_capital_risk_if_disposed > 0 ? 'text-err' : 'text-ok'}">
          ${fin.replacement_school_capital_risk_if_disposed > 0 ? 'Exposed (-$50.00M; Risk-Adj ' + fmtUsdM(netIncl) + ')' : 'Retained (+$50.00M)'}
        </span>
      </div>
    `;

    // Live 2036-37 Long-Range Concept Outlook Card
    const lrScen = DATA.sim_globals.long_range_2036.scenarios[STATE.t4LrPacing];
    const west36Base = lrScen['West-Side Total'].projected[5];
    const dcExc36 = lrScen['Deer Creek'].housing_excess[5];
    const ktShift36 = (ktMult - 1.0) * Math.min(dcExc36, DATA.sim_globals.dc_kt_base_excess_2031);
    const west36Sim = west36Base + ktShift36;
    const dist36Sim = lrScen['District Neighborhood K-5'].projected[5] + ktShift36;
    const westCapWithAr = 2100, westCapNoAr = opt.sim.dc_portables_retained ? 1675 : 1600;
    const activeWestCap = opt.sim.ar_closes ? westCapNoAr : (opt.sim.mw_closes ? 1650 : westCapWithAr);
    const activeWestUtil = 100.0 * west36Sim / activeWestCap;
    const headroom = activeWestCap - west36Sim;

    document.getElementById('t4-lr-2036-card').innerHTML = `
      <h3 class="text-sm font-bold">2036-37 Concept Outlook (${esc(STATE.t4LrPacing)} Pacing)</h3>
      <div class="grid grid-cols-2 gap-2">
        <div class="subcard bg-[var(--secondary)] border border-[var(--card-border)] rounded-lg p-2">
          <div class="muted text-[var(--muted-foreground)]">West-Side K-5 (4 Zones)</div>
          <div class="text-lg font-bold tabular">${west36Sim.toFixed(1)}</div>
          <div class="muted text-[var(--muted-foreground)]">TTSD p.54 ex-AR: 1,361</div>
        </div>
        <div class="subcard bg-[var(--secondary)] border border-[var(--card-border)] rounded-lg p-2">
          <div class="muted text-[var(--muted-foreground)]">Selected Option West Util</div>
          <div class="text-lg font-bold tabular ${activeWestUtil >= 100 ? 'text-err' : (activeWestUtil >= 95 ? 'text-warn' : 'text-ok')}">${activeWestUtil.toFixed(1)}%</div>
          <div class="muted text-[var(--muted-foreground)]">Cap ${activeWestCap.toLocaleString()} (${headroom >= 0 ? '+' : ''}${headroom.toFixed(0)} seats)</div>
        </div>
      </div>
      <div class="muted text-[var(--muted-foreground)]">
        District 2036-37: <strong>${dist36Sim.toFixed(1)}</strong> (vs TTSD p.54 4,198).
        With AR open (2,100): ${(100 * west36Sim / 2100).toFixed(1)}% | Without AR (1,600): <strong class="text-err">${(100 * west36Sim / 1600).toFixed(1)}%</strong>.
        ~${lrScen.unbuilt_concept_units_post_2036.toLocaleString()} RT 2.0/KT units remain unbuilt post-2036.
      </div>
    `;
  }

  // --- TAB 5: 20-CLAIM AUDIT & BOARD QUESTIONS ---
  let T5_VERDICT = 'all';
  let T5_SEARCH = '';

  function initTab5() {
    const vc = DATA.meta.verdict_counts;
    const filters = [
      { id: 'all', lbl: `All (${DATA.claims.length})` },
      { id: 'verified', lbl: `verified (${vc.verified || 0})` },
      { id: 'verified_with_caveat', lbl: `verified_with_caveat (${vc.verified_with_caveat || 0})` },
      { id: 'discrepancy', lbl: `discrepancy (${vc.discrepancy || 0})` },
      { id: 'unverifiable_publicly', lbl: `unverifiable_publicly (${vc.unverifiable_publicly || 0})` }
    ];
    const fWrap = document.getElementById('t5-verdict-filters');
    fWrap.innerHTML = filters.map(f => `<button type="button" class="btn ${f.id === T5_VERDICT ? 'btn-active' : ''}" data-v="${esc(f.id)}">${esc(f.lbl)}</button>`).join('');
    fWrap.querySelectorAll('button').forEach(b => {
      b.addEventListener('click', () => {
        T5_VERDICT = b.getAttribute('data-v');
        fWrap.querySelectorAll('button').forEach(x => x.classList.remove('btn-active'));
        b.classList.add('btn-active');
        renderTab5Claims();
      });
    });

    document.getElementById('t5-search').addEventListener('input', e => {
      T5_SEARCH = e.target.value.trim().toLowerCase();
      renderTab5Claims();
    });

    // Render 8 technical questions once + copy handlers
    const qWrap = document.getElementById('t5-questions-list');
    qWrap.innerHTML = DATA.technical_questions.map(q => `
      <div class="subcard bg-[var(--secondary)] border border-[var(--card-border)] rounded-lg p-3 flex flex-col justify-between gap-2 text-xs">
        <div>
          <div class="flex items-start justify-between gap-2">
            <div class="font-bold">Q${esc(q.num)}: ${esc(q.title)}</div>
            <button type="button" class="btn t5-copy-one" data-qnum="${esc(q.num)}" style="white-space:nowrap;">Copy</button>
          </div>
          <p class="mt-1.5 leading-relaxed">${esc(q.question)}</p>
        </div>
        <div class="muted text-[var(--muted-foreground)]">Source: ${esc(q.citation)}</div>
      </div>
    `).join('');

    qWrap.querySelectorAll('.t5-copy-one').forEach(btn => {
      btn.addEventListener('click', () => {
        const q = DATA.technical_questions.find(x => x.num === btn.getAttribute('data-qnum'));
        copyText(`Q${q.num}: ${q.title}\n${q.question} (${q.citation})`, btn, 'Copy');
      });
    });

    document.getElementById('t5-copy-all-btn').addEventListener('click', e => {
      const allTxt = DATA.technical_questions.map(q => `Q${q.num}. ${q.title}\n${q.question}\nSource: ${q.citation}`).join('\n\n');
      copyText(allTxt, e.target, 'Copy All 8 Questions');
    });
  }

  function copyText(txt, btn, origLabel) {
    const done = () => {
      btn.textContent = 'Copied!';
      setTimeout(() => { btn.textContent = origLabel; }, 1600);
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(txt).then(done).catch(() => fallbackCopy(txt, done));
    } else {
      fallbackCopy(txt, done);
    }
  }
  function fallbackCopy(txt, cb) {
    const ta = document.createElement('textarea');
    ta.value = txt;
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand('copy'); } catch (_) {}
    document.body.removeChild(ta);
    cb();
  }

  function verdictBadge(v) {
    if (v === 'verified') return 'badge-ok';
    if (v === 'discrepancy') return 'badge-err';
    if (v === 'unverifiable_publicly') return 'badge-info';
    return 'badge-warn';
  }

  function renderTab5Claims() {
    const filtered = DATA.claims.filter(c => {
      if (T5_VERDICT !== 'all' && c.verdict !== T5_VERDICT) return false;
      if (T5_SEARCH) {
        const hay = `${c.claim_id} ${c.category} p.${c.pdf_page} ${c.claim_summary} ${c.explanation} ${c.caveats.join(' ')}`.toLowerCase();
        if (!hay.includes(T5_SEARCH)) return false;
      }
      return true;
    });
    const list = document.getElementById('t5-claims-list');
    if (filtered.length === 0) {
      list.innerHTML = `<div class="subcard text-xs muted text-[var(--muted-foreground)]">No claims match the active filter.</div>`;
      return;
    }
    list.innerHTML = filtered.map(c => `
      <div class="subcard bg-[var(--secondary)] border border-[var(--card-border)] rounded-lg p-3 text-xs space-y-1.5">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div class="font-bold">${esc(c.claim_id)} <span class="muted text-[var(--muted-foreground)] font-normal">(${esc(c.category)} &middot; PDF p. ${esc(c.pdf_page)})</span></div>
          <span class="badge ${verdictBadge(c.verdict)}">${esc(c.verdict)}</span>
        </div>
        <div class="font-semibold">${esc(c.claim_summary)}</div>
        <div class="muted text-[var(--muted-foreground)]">${esc(c.explanation)}</div>
        ${c.caveats.length ? `<ul class="list-disc pl-4 muted text-[var(--muted-foreground)] space-y-0.5">${c.caveats.map(cv => `<li>${esc(cv)}</li>`).join('')}</ul>` : ''}
      </div>
    `).join('');
  }

  function renderActiveTab() {
    if (STATE.tab === 'tab1') renderTab1();
    else if (STATE.tab === 'tab2') renderTab2();
    else if (STATE.tab === 'tab3') renderTab3();
    else if (STATE.tab === 'tab4') renderTab4();
    else if (STATE.tab === 'tab5') renderTab5Claims();
  }

  initTab1();
  initTab2();
  initTab3();
  initTab4();
  initTab5();

  const initHash = (window.location.hash || '').replace('#view=', '').replace('#', '');
  if (['tab1', 'tab2', 'tab3', 'tab4', 'tab5'].includes(initHash)) {
    STATE.tab = initHash;
    document.querySelectorAll('#main-tabs button').forEach(b => {
      b.classList.toggle('btn-active', b.getAttribute('data-tab') === initHash);
    });
    document.querySelectorAll('.tab-panel').forEach(p => {
      p.classList.toggle('hidden', p.id !== initHash);
    });
  }
  renderActiveTab();

  window.addEventListener('themechange', () => {
    renderActiveTab();
  });
})();
</script>
"""


def render_dashboard_html(
    processed_dir: Path = PROCESSED_DIR,
    artifact_mode: bool = False,
) -> str:
    """Render the self-contained 5-tab interactive TTSD dashboard HTML in offline or Generative UI mode."""
    payload = build_dashboard_payload(processed_dir=processed_dir)
    json_blob = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    json_blob = json_blob.replace("</", "<\\/")

    head_assets = _render_artifact_head() if artifact_mode else _render_offline_css()
    body_html = _render_shared_body(artifact_mode=artifact_mode)
    js_html = _render_dashboard_js()

    html = (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '  <meta charset="utf-8" />\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1.0" />\n'
        "  <title>TTSD K-5 Enrollment, Housing &amp; Policy Options Workbench (v3)</title>\n"
        f"{head_assets}"
        "</head>\n"
        f"{body_html}"
        f'  <script id="dashboard-data" type="application/json">{json_blob}</script>\n'
        f"{js_html}"
        "</body>\n"
        "</html>\n"
    )
    # Guard against accidental non-finite leaks in payload or static template
    if re.search(r"\b(?:NaN|undefined|None|<NA>)\b", json_blob):
        raise ValueError("Non-finite or Python null leak detected in embedded JSON payload.")
    return html


def build_interactive_dashboard(
    processed_dir: Path = PROCESSED_DIR,
    output_path: Path = REPORTS_DIR / "ttsd_interactive_dashboard.html",
    artifact_mode: bool = False,
) -> Path:
    """Build and write the interactive 5-tab TTSD HTML dashboard to `output_path`."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    html = render_dashboard_html(processed_dir=processed_dir, artifact_mode=artifact_mode)
    output_path.write_text(html, encoding="utf-8")
    return output_path


if __name__ == "__main__":
    out_offline = build_interactive_dashboard(artifact_mode=False)
    html_art = render_dashboard_html(artifact_mode=True)
    print(f"Wrote offline dashboard: {out_offline} ({out_offline.stat().st_size:,} bytes)")
    print(f"Rendered artifact_mode=True HTML: {len(html_art.encode('utf-8')):,} bytes")
