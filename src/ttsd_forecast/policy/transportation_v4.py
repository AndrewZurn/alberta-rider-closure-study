from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import geopandas as gpd
import numpy as np
import pandas as pd
from pyproj import Transformer

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, PROCESSED_DIR, RAW_DIR
from ttsd_forecast.spatial.boundaries import NCES_SCHOOL_NAME_MAP, NCES_SCHOOLS_PATH

# Distance & ORS 327.043 / TTSD Policy EEA parameters
FEET_PER_MILE: Final[float] = 5280.0
CIRCUITY_BASE: Final[float] = 1.28
CIRCUITY_LOW: Final[float] = 1.20
CIRCUITY_HIGH: Final[float] = 1.35
WALK_ZONE_MILES: Final[float] = 1.0

# Bus capacity & ORS 327.013 cost parameters (data_status="scenario_estimate")
BUS_CAPACITY_BASE: Final[float] = 50.0
BUS_CAPACITY_LOW_STRESS: Final[float] = 55.0   # Lower route demand / cost
BUS_CAPACITY_HIGH_STRESS: Final[float] = 45.0  # Higher route demand / cost

ANNUAL_COST_PER_ROUTE_BASE: Final[float] = 95_000.0
ANNUAL_COST_PER_ROUTE_LOW: Final[float] = 80_000.0
ANNUAL_COST_PER_ROUTE_HIGH: Final[float] = 115_000.0

OREGON_SSF_REIMBURSEMENT_SHARE: Final[float] = 0.70  # ORS 327.013 (70% State School Fund)
LOCAL_TTSD_COST_SHARE: Final[float] = 0.30           # 30% net TTSD local taxpayer burden

# Cross-district TWI hub shuttle dispersion premium:
# Out-of-zone TWI riders scattered across 8-9 non-local zones require ~33.3 riders/shuttle
# instead of 50 riders/corridor route (+0.50 additional route-equivalent per 50 riders).
TWI_HUB_DISPERSION_FACTOR: Final[float] = 0.50

# English-strand mover ratios for TWI-converting schools from Nov 2026 Closure Report p. 8
METZGER_ENGLISH_SHARE: Final[float] = 257.0 / 519.0
BRIDGEPORT_ENGLISH_SHARE: Final[float] = 207.0 / 476.0

# Active operating years over the 10-year window (2027-2036) matching coordinator specification
OPTION_SPECS_V4: Final[tuple[dict[str, Any], ...]] = (
    {
        "option_id": "Status_Quo_Baseline",
        "option_group": "Status_Quo",
        "option_label": "Status Quo (No Closure / No Boundary Changes)",
        "active_operating_years": 0,
        "swing_years": 0,
        "twi_only_schools": (),
    },
    {
        "option_id": "Option_0_TTSD_Proposed_B2",
        "option_group": "Option_0",
        "option_label": "Option 0: TTSD Proposed Closure + B2 Full Cascade",
        "active_operating_years": 9,
        "swing_years": 2,
        "twi_only_schools": ("Metzger", "Bridgeport"),
    },
    {
        "option_id": "Option_1_Keep_AR_West_Redraw",
        "option_group": "Option_1",
        "option_label": "Option 1: Keep AR Open + West-Side Boundary Redraw (75% KT)",
        "active_operating_years": 8,
        "swing_years": 0,
        "twi_only_schools": (),
    },
    {
        "option_id": "Option_1b_West_Redraw_Plus_TWI",
        "option_group": "Option_1",
        "option_label": "Option 1b: Keep AR Open + West Redraw + East TWI Relief",
        "active_operating_years": 8,
        "swing_years": 0,
        "twi_only_schools": ("Metzger", "Bridgeport"),
    },
    {
        "option_id": "Option_2_Mothball_Swing_Reopen",
        "option_group": "Option_2",
        "option_label": "Option 2: Mothball AR for 2-Yr Swing, Reopen in 2030-31",
        "active_operating_years": 9,  # 2 closure/B2 swing yrs (2028-29) + 7 reopened Opt 1b yrs (2030-36)
        "swing_years": 2,
        "twi_only_schools": ("Metzger", "Bridgeport"),
    },
    {
        "option_id": "Option_3a_With_B2_Cascade",
        "option_group": "Option_3",
        "option_label": "Option 3a: Close AR, 50/50 Split + DC Portables (With B2 Cascade)",
        "active_operating_years": 9,
        "swing_years": 2,
        "twi_only_schools": ("Metzger", "Bridgeport"),
    },
    {
        "option_id": "Option_3b_Direct_West_No_Cascade",
        "option_group": "Option_3",
        "option_label": "Option 3b: Close AR, 50/50 Split + DC Portables (No B2 Cascade)",
        "active_operating_years": 9,
        "swing_years": 2,
        "twi_only_schools": (),
    },
    {
        "option_id": "Option_4_Alt_Closure_Mary_Woodward",
        "option_group": "Option_4",
        "option_label": "Option 4: Close 1979 Mary Woodward Instead of AR",
        "active_operating_years": 9,
        "swing_years": 0,
        "twi_only_schools": (),
    },
    {
        "option_id": "Option_5A_Trigger_West_Redraw",
        "option_group": "Option_5",
        "option_label": "Option 5A: Delay Vote to 2029-30 -> Trigger West Redraw (KT >=60%)",
        "active_operating_years": 8,
        "swing_years": 0,
        "twi_only_schools": (),
    },
    {
        "option_id": "Option_5B_Trigger_Closure",
        "option_group": "Option_5",
        "option_label": "Option 5B: Delay Vote to 2029-30 -> Trigger Delayed Closure (KT <40%)",
        "active_operating_years": 7,
        "swing_years": 0,
        "twi_only_schools": ("Metzger", "Bridgeport"),
    },
)

OPTION_SPEC_MAP_V4: Final[dict[str, dict[str, Any]]] = {
    spec["option_id"]: spec for spec in OPTION_SPECS_V4
}


@dataclass(frozen=True)
class TransportationBuildResult:
    """In-memory outputs of the Milestone 4 (v4) transportation and walk-zone pipeline."""

    transport_df: pd.DataFrame
    per_shift_df: pd.DataFrame
    street_transport_df: pd.DataFrame
    scorecard: dict[str, Any]


def load_nces_elementary_coords_2913(
    nces_path: Path = NCES_SCHOOLS_PATH,
) -> dict[str, tuple[float, float]]:
    """Load NCES elementary school points projected to EPSG:2913 (Oregon North ft) keyed by canonical name."""
    nces_2913 = gpd.read_file(nces_path).to_crs(epsg=2913)
    coords: dict[str, tuple[float, float]] = {}
    for canon, nces_name in NCES_SCHOOL_NAME_MAP.items():
        match = nces_2913[nces_2913["NAME"] == nces_name]
        if match.empty:
            raise KeyError(f"Missing NCES school point for {canon!r} ({nces_name!r})")
        pt = match.iloc[0].geometry
        coords[canon] = (float(pt.x), float(pt.y))
    return coords


def _weighted_median(values: np.ndarray, weights: np.ndarray) -> float:
    """Compute the weighted median of non-empty positive-weighted values."""
    if len(values) == 0:
        return 0.0
    order = np.argsort(values)
    v_sorted = values[order]
    w_sorted = weights[order]
    cum_w = np.cumsum(w_sorted)
    cutoff = 0.5 * float(cum_w[-1])
    idx = int(np.searchsorted(cum_w, cutoff))
    return float(v_sorted[min(idx, len(v_sorted) - 1)])


def _euclidean_miles_to_school(
    x_coords: np.ndarray,
    y_coords: np.ndarray,
    school_xy: tuple[float, float],
) -> np.ndarray:
    """Compute straight-line Euclidean miles in EPSG:2913 feet."""
    return np.hypot(x_coords - school_xy[0], y_coords - school_xy[1]) / FEET_PER_MILE


def _euclidean_miles_by_series(
    x_coords: np.ndarray,
    y_coords: np.ndarray,
    schools: pd.Series,
    school_coords: dict[str, tuple[float, float]],
) -> np.ndarray:
    """Compute straight-line Euclidean miles from parcels to each assigned school."""
    sx = schools.map(lambda s: school_coords[str(s)][0]).to_numpy(dtype=float)
    sy = schools.map(lambda s: school_coords[str(s)][1]).to_numpy(dtype=float)
    return np.hypot(x_coords - sx, y_coords - sy) / FEET_PER_MILE


def _build_option_parcel_routing(
    pa: pd.DataFrame,
    school_coords: dict[str, tuple[float, float]],
) -> dict[str, pd.Series]:
    """Build deterministic parcel-to-geographic-school assignments for all 10 policy options."""
    x = pa["X_COORD"].to_numpy(dtype=float)
    y = pa["Y_COORD"].to_numpy(dtype=float)
    fam_elig = ~pa["is_king_city_55_plus"].to_numpy(dtype=bool)

    d_ar = _euclidean_miles_to_school(x, y, school_coords["Alberta Rider"])
    d_art = _euclidean_miles_to_school(x, y, school_coords["Art Rutkin"])
    d_dc = _euclidean_miles_to_school(x, y, school_coords["Deer Creek"])
    d_cft = _euclidean_miles_to_school(x, y, school_coords["Charles F. Tigard"])

    # Option 3a / 3b: 50/50 split of Alberta Rider family-eligible parcels by proximity (Art Rutkin vs Deer Creek)
    ar_mask = (pa["current_school_2026_27"] == "Alberta Rider").to_numpy(dtype=bool)
    ar_score = d_art - d_dc
    ar_cutoff = float(np.median(ar_score[ar_mask & fam_elig]))
    ar_split_5050 = np.where(ar_score <= ar_cutoff, "Art Rutkin", "Deer Creek")

    # Option 4: Close Mary Woodward (50% AR / 30% CFT / 20% Art Rutkin) + 50% of Option 1 DC->AR KT corridor
    mw_mask = (pa["current_school_2026_27"] == "Mary Woodward").to_numpy(dtype=bool)
    mw_cft_score = d_cft - np.minimum(d_ar, d_art)
    q30_cft = float(np.quantile(mw_cft_score[mw_mask], 0.30))
    is_mw_cft = mw_mask & (mw_cft_score <= q30_cft)
    mw_rem_mask = mw_mask & (~is_mw_cft)
    mw_art_score = d_art - d_ar
    q_art = float(np.quantile(mw_art_score[mw_rem_mask], 2.0 / 7.0))
    is_mw_art = mw_rem_mask & (mw_art_score <= q_art)
    opt4_mw = np.where(is_mw_cft, "Charles F. Tigard", np.where(is_mw_art, "Art Rutkin", "Alberta Rider"))

    dc_ar_strip = (
        (pa["current_school_2026_27"] == "Deer Creek")
        & (pa["option1_school_2028_29"] == "Alberta Rider")
    ).to_numpy(dtype=bool)
    dc_ar_score = d_ar - d_dc
    q50_dc_ar = float(np.median(dc_ar_score[dc_ar_strip]))
    is_dc_ar_50 = dc_ar_strip & (dc_ar_score <= q50_dc_ar)

    # Option 1b / Option 2 East TWI shifts (#1, #2, #7, #8, #9; keeping #6 DC->Tualatin unassigned)
    east_twi_shifts = pa["shift_change_num"].isin([1, 2, 7, 8, 9]).to_numpy(dtype=bool)

    cur_s = pa["current_school_2026_27"].astype(str)
    opt0_s = pa["option0_school_2028_29"].astype(str)
    opt1_s = pa["option1_school_2028_29"].astype(str)

    opt1b_s = pd.Series(np.where(east_twi_shifts, opt0_s, opt1_s), index=pa.index)
    opt3a_s = pd.Series(np.where(ar_mask, ar_split_5050, opt0_s), index=pa.index)
    opt3b_s = pd.Series(np.where(ar_mask, ar_split_5050, cur_s), index=pa.index)
    opt4_s = pd.Series(
        np.where(mw_mask, opt4_mw, np.where(is_dc_ar_50, "Alberta Rider", cur_s)),
        index=pa.index,
    )

    return {
        "Status_Quo_Baseline": cur_s,
        "Option_0_TTSD_Proposed_B2": opt0_s,
        "Option_1_Keep_AR_West_Redraw": opt1_s,
        "Option_1b_West_Redraw_Plus_TWI": opt1b_s,
        "Option_2_Mothball_Swing_Reopen": opt1b_s,
        "Option_3a_With_B2_Cascade": opt3a_s,
        "Option_3b_Direct_West_No_Cascade": opt3b_s,
        "Option_4_Alt_Closure_Mary_Woodward": opt4_s,
        "Option_5A_Trigger_West_Redraw": opt1_s,
        "Option_5B_Trigger_Closure": opt0_s,
    }


def _evaluate_option_walk_zones(
    option_id: str,
    fe: pd.DataFrame,
    fe_assigned: pd.Series,
    fe_euclid_to_assigned: np.ndarray,
    fe_euclid_to_school: dict[str, np.ndarray],
    hc_2031: dict[str, float],
    closed_2031: dict[str, bool],
    twi_only_schools: tuple[str, ...],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Compute exact 4,282.9 student-conserved walk-zone & bus-eligibility stats for one option."""
    fe_school_counts = fe_assigned.value_counts().to_dict()
    fe_geo_weights = fe_assigned.map(
        lambda s: float(hc_2031[str(s)]) / float(fe_school_counts[str(s)])
    ).to_numpy(dtype=float)

    n_fe_total = float(len(fe))
    school_rows: list[dict[str, Any]] = []

    tot_hc = 0.0
    tot_walk_base = 0.0
    tot_bus_base = 0.0
    tot_walk_low = 0.0
    tot_walk_high = 0.0
    tot_weighted_mi_base = 0.0
    tot_weighted_mi_low = 0.0
    tot_weighted_mi_high = 0.0
    ooz_twi_bus_base = 0.0
    ooz_twi_bus_low = 0.0
    ooz_twi_bus_high = 0.0
    twi_students_tot = 0.0
    all_road_base_parts: list[np.ndarray] = []
    all_weight_parts: list[np.ndarray] = []

    for s in CANONICAL_11_SCHOOLS:
        hc = float(hc_2031[s])
        is_closed = bool(closed_2031[s])
        is_twi_only = s in twi_only_schools

        if is_closed or hc <= 0.0:
            school_rows.append(
                {
                    "record_type": "school_walkzone",
                    "option_id": option_id,
                    "option_group": OPTION_SPEC_MAP_V4[option_id]["option_group"],
                    "option_label": OPTION_SPEC_MAP_V4[option_id]["option_label"],
                    "canonical_school_name": s,
                    "school_status": "closed",
                    "headcount_2031_v2_base": 0.0,
                    "assigned_family_eligible_parcels": 0,
                    "mean_road_miles_base": 0.0,
                    "median_road_miles_base": 0.0,
                    "mean_road_miles_low_circ": 0.0,
                    "mean_road_miles_high_circ": 0.0,
                    "walk_zone_students_base": 0.0,
                    "bus_eligible_students_base": 0.0,
                    "walk_zone_pct_base": 0.0,
                    "walk_zone_students_low_circ": 0.0,
                    "walk_zone_students_high_circ": 0.0,
                    "walk_zone_pct_low_circ": 0.0,
                    "walk_zone_pct_high_circ": 0.0,
                    "data_status": "scenario_estimate",
                }
            )
            continue

        if is_twi_only:
            # Districtwide TWI magnet catchment across all family-eligible parcels
            euclid = fe_euclid_to_school[s]
            ooz_mask = (fe["current_school_2026_27"] != s).to_numpy(dtype=bool)
            w_arr = np.full(len(fe), hc / n_fe_total, dtype=float)
            n_parcels_eff = int(len(fe))
            status_lbl = "twi_only_districtwide"
            twi_students_tot += hc
            ooz_twi_bus_base += float(w_arr[ooz_mask & ((euclid * CIRCUITY_BASE) > WALK_ZONE_MILES)].sum())
            ooz_twi_bus_low += float(w_arr[ooz_mask & ((euclid * CIRCUITY_LOW) > WALK_ZONE_MILES)].sum())
            ooz_twi_bus_high += float(w_arr[ooz_mask & ((euclid * CIRCUITY_HIGH) > WALK_ZONE_MILES)].sum())
        else:
            mask = (fe_assigned == s).to_numpy(dtype=bool)
            euclid = fe_euclid_to_assigned[mask]
            w_arr = fe_geo_weights[mask]
            n_parcels_eff = int(mask.sum())
            status_lbl = "open_neighborhood"

        road_base = euclid * CIRCUITY_BASE
        road_low = euclid * CIRCUITY_LOW
        road_high = euclid * CIRCUITY_HIGH
        all_road_base_parts.append(road_base)
        all_weight_parts.append(w_arr)

        w_walk_base = float(w_arr[road_base <= WALK_ZONE_MILES].sum())
        w_bus_base = float(w_arr[road_base > WALK_ZONE_MILES].sum())
        w_walk_low = float(w_arr[road_low <= WALK_ZONE_MILES].sum())
        w_walk_high = float(w_arr[road_high <= WALK_ZONE_MILES].sum())

        tot_hc += float(w_arr.sum())
        tot_walk_base += w_walk_base
        tot_bus_base += w_bus_base
        tot_walk_low += w_walk_low
        tot_walk_high += w_walk_high
        tot_weighted_mi_base += float((w_arr * road_base).sum())
        tot_weighted_mi_low += float((w_arr * road_low).sum())
        tot_weighted_mi_high += float((w_arr * road_high).sum())

        school_rows.append(
            {
                "record_type": "school_walkzone",
                "option_id": option_id,
                "option_group": OPTION_SPEC_MAP_V4[option_id]["option_group"],
                "option_label": OPTION_SPEC_MAP_V4[option_id]["option_label"],
                "canonical_school_name": s,
                "school_status": status_lbl,
                "headcount_2031_v2_base": float(w_arr.sum()),
                "assigned_family_eligible_parcels": n_parcels_eff,
                "mean_road_miles_base": float(road_base.mean()),
                "median_road_miles_base": float(np.median(road_base)),
                "mean_road_miles_low_circ": float(road_low.mean()),
                "mean_road_miles_high_circ": float(road_high.mean()),
                "walk_zone_students_base": w_walk_base,
                "bus_eligible_students_base": w_bus_base,
                "walk_zone_pct_base": 100.0 * w_walk_base / hc,
                "walk_zone_students_low_circ": w_walk_low,
                "walk_zone_students_high_circ": w_walk_high,
                "walk_zone_pct_low_circ": 100.0 * w_walk_low / hc,
                "walk_zone_pct_high_circ": 100.0 * w_walk_high / hc,
                "data_status": "scenario_estimate",
            }
        )

    median_mi_base = _weighted_median(
        np.concatenate(all_road_base_parts),
        np.concatenate(all_weight_parts),
    )

    summary = {
        "total_hc": tot_hc,
        "walk_base": tot_walk_base,
        "bus_base": tot_bus_base,
        "walk_low": tot_walk_low,
        "bus_low": tot_hc - tot_walk_low,
        "walk_high": tot_walk_high,
        "bus_high": tot_hc - tot_walk_high,
        "mean_mi_base": tot_weighted_mi_base / tot_hc,
        "median_mi_base": median_mi_base,
        "mean_mi_low": tot_weighted_mi_low / tot_hc,
        "mean_mi_high": tot_weighted_mi_high / tot_hc,
        "twi_students_tot": twi_students_tot,
        "ooz_twi_bus_base": ooz_twi_bus_base,
        "ooz_twi_bus_low": ooz_twi_bus_low,
        "ooz_twi_bus_high": ooz_twi_bus_high,
    }
    return summary, school_rows


def _build_per_shift_transport(
    pa: pd.DataFrame,
    shifts_summary: pd.DataFrame,
    school_coords: dict[str, tuple[float, float]],
    sq_hc_2031: dict[str, float],
) -> pd.DataFrame:
    """Compute per-shift (#1..#9) distance, walk-zone loss, and student-weighted impacts for Option 0 vs SQ."""
    x = pa["X_COORD"].to_numpy(dtype=float)
    y = pa["Y_COORD"].to_numpy(dtype=float)
    cur_mi = _euclidean_miles_by_series(x, y, pa["current_school_2026_27"], school_coords) * CIRCUITY_BASE
    opt0_mi = _euclidean_miles_by_series(x, y, pa["option0_school_2028_29"], school_coords) * CIRCUITY_BASE

    fam_elig = (~pa["is_king_city_55_plus"]).to_numpy(dtype=bool)
    fe_counts_sq = pa[fam_elig].groupby("current_school_2026_27")["TLID"].count().to_dict()
    w_sq = np.where(
        fam_elig,
        pa["current_school_2026_27"].map(lambda s: sq_hc_2031[str(s)] / fe_counts_sq[str(s)]),
        0.0,
    )

    work = pa.copy()
    work["cur_mi"] = cur_mi
    work["opt0_mi"] = opt0_mi
    work["fam_elig"] = fam_elig
    work["w_sq"] = w_sq

    rows: list[dict[str, Any]] = []
    for _, srow in shifts_summary.sort_values("shift_change_num").iterrows():
        sid = int(srow["shift_change_num"])
        sub_all = work[work["shift_change_num"] == sid]
        sub_fe = sub_all[sub_all["fam_elig"]]

        cur_walk = sub_fe["cur_mi"] <= WALK_ZONE_MILES
        opt0_walk = sub_fe["opt0_mi"] <= WALK_ZONE_MILES
        lost_mask = cur_walk & (~opt0_walk)
        gain_mask = (~cur_walk) & opt0_walk

        all_lost = int(((sub_all["cur_mi"] <= WALK_ZONE_MILES) & (sub_all["opt0_mi"] > WALK_ZONE_MILES)).sum())

        eng_share = (
            METZGER_ENGLISH_SHARE
            if sid == 1
            else BRIDGEPORT_ENGLISH_SHARE
            if sid in (7, 8)
            else 1.0
        )
        w_lost_sq = float(sub_fe.loc[lost_mask, "w_sq"].sum())

        rows.append(
            {
                "shift_change_num": sid,
                "map_ref": str(srow["map_ref"]),
                "sending_school": str(srow["sending_school"]),
                "receiving_school": str(srow["receiving_school"]),
                "reported_movers_k3": int(srow["reported_movers_k3"]),
                "n_res_parcels": int(len(sub_all)),
                "n_king_city_55_plus": int(sub_all["is_king_city_55_plus"].sum()),
                "n_family_eligible_res": int(len(sub_fe)),
                "weighted_sq_students_2031": float(sub_fe["w_sq"].sum()),
                "mean_current_road_mi": float(sub_fe["cur_mi"].mean()),
                "mean_option0_road_mi": float(sub_fe["opt0_mi"].mean()),
                "mean_delta_road_mi": float(sub_fe["opt0_mi"].mean() - sub_fe["cur_mi"].mean()),
                "median_current_road_mi": float(sub_fe["cur_mi"].median()),
                "median_option0_road_mi": float(sub_fe["opt0_mi"].median()),
                "parcels_walk_zone_current": int(cur_walk.sum()),
                "parcels_walk_zone_option0": int(opt0_walk.sum()),
                "parcels_losing_walk_zone": int(lost_mask.sum()),
                "parcels_gaining_walk_zone": int(gain_mask.sum()),
                "net_walk_zone_parcels_delta": int(opt0_walk.sum()) - int(cur_walk.sum()),
                "all_res_parcels_losing_walk_zone": all_lost,
                "weighted_students_walk_current": float(sub_fe.loc[cur_walk, "w_sq"].sum()),
                "weighted_students_walk_option0": float(sub_fe.loc[opt0_walk, "w_sq"].sum()),
                "weighted_students_losing_walk_zone": w_lost_sq,
                "weighted_students_gaining_walk_zone": float(sub_fe.loc[gain_mask, "w_sq"].sum()),
                "net_weighted_students_walk_delta": float(sub_fe.loc[opt0_walk, "w_sq"].sum() - sub_fe.loc[cur_walk, "w_sq"].sum()),
                "english_strand_share_moved": float(eng_share),
                "weighted_english_movers_losing_walk_zone": float(w_lost_sq * eng_share),
                "data_status": "scenario_estimate",
            }
        )

    return pd.DataFrame(rows).sort_values("shift_change_num").reset_index(drop=True)


def _build_street_transport_lookup(
    street_lookup: pd.DataFrame,
    school_coords: dict[str, tuple[float, float]],
) -> pd.DataFrame:
    """Enrich v4_street_lookup rows with estimated road miles and walk-zone loss flags (zero PII)."""
    tr = Transformer.from_crs("EPSG:4326", "EPSG:2913", always_xy=True)
    sx, sy = tr.transform(
        street_lookup["centroid_lon"].to_numpy(dtype=float),
        street_lookup["centroid_lat"].to_numpy(dtype=float),
    )

    cur_mi = _euclidean_miles_by_series(sx, sy, street_lookup["current_school_2026_27"], school_coords) * CIRCUITY_BASE
    opt0_mi = _euclidean_miles_by_series(sx, sy, street_lookup["option0_school_2028_29"], school_coords) * CIRCUITY_BASE
    opt1_mi = _euclidean_miles_by_series(sx, sy, street_lookup["option1_school_2028_29"], school_coords) * CIRCUITY_BASE

    enriched = street_lookup.copy()
    enriched["current_road_mi"] = np.round(cur_mi, 4)
    enriched["option0_road_mi"] = np.round(opt0_mi, 4)
    enriched["option0_delta_mi"] = np.round(opt0_mi - cur_mi, 4)
    enriched["loses_walk_zone_opt0"] = ((cur_mi <= WALK_ZONE_MILES) & (opt0_mi > WALK_ZONE_MILES)).astype(bool)
    enriched["option1_road_mi"] = np.round(opt1_mi, 4)
    return enriched


def _swing_parcel_and_centroid_metrics(
    pa: pd.DataFrame,
    school_coords: dict[str, tuple[float, float]],
) -> dict[str, dict[str, float]]:
    """Compute exact road distances from Durham & Bridgeport to Alberta Rider swing site."""
    ar_xy = school_coords["Alberta Rider"]
    out: dict[str, dict[str, float]] = {}
    for src in ("Durham", "Bridgeport"):
        sub = pa[(pa["current_school_2026_27"] == src) & (~pa["is_king_city_55_plus"])]
        x = sub["X_COORD"].to_numpy(dtype=float)
        y = sub["Y_COORD"].to_numpy(dtype=float)
        d_own = _euclidean_miles_to_school(x, y, school_coords[src]) * CIRCUITY_BASE
        d_ar = _euclidean_miles_to_school(x, y, ar_xy) * CIRCUITY_BASE
        s2s_euclid = math.hypot(school_coords[src][0] - ar_xy[0], school_coords[src][1] - ar_xy[1]) / FEET_PER_MILE
        out[src] = {
            "school_to_school_euclid_mi": float(s2s_euclid),
            "school_to_school_road_mi": float(s2s_euclid * CIRCUITY_BASE),
            "parcel_mean_own_road_mi": float(d_own.mean()),
            "parcel_mean_to_ar_road_mi": float(d_ar.mean()),
            "parcel_delta_road_mi": float(d_ar.mean() - d_own.mean()),
            "walk_zone_to_ar_pct": float((d_ar <= WALK_ZONE_MILES).mean() * 100.0),
        }
    return out


def build_v4_transportation_and_walkzones(
    processed_dir: Path = PROCESSED_DIR,
    nces_path: Path = NCES_SCHOOLS_PATH,
    write_outputs: bool = True,
) -> TransportationBuildResult:
    """Run parcel distance, ORS 327.043 walk-zone, TWI/swing busing, and ORS 327.013 cost models."""
    pa = pd.read_parquet(processed_dir / "v4_parcel_assignments.parquet")
    street_lookup = pd.read_parquet(processed_dir / "v4_street_lookup.parquet")
    shifts_summary = pd.read_parquet(processed_dir / "v4_proposed_shifts_summary.parquet")
    po = pd.read_parquet(processed_dir / "v3_policy_options_comparison.parquet")
    sg = pd.read_parquet(processed_dir / "v3_split_grade_and_finance.parquet")

    school_coords = load_nces_elementary_coords_2913(nces_path=nces_path)
    routing_map = _build_option_parcel_routing(pa, school_coords)

    su = po[(po["record_type"] == "school_utilization") & (po["variant"] == "v2_Base")]
    su31 = su[su["fall_year"] == 2031]
    su28 = su[su["fall_year"] == 2028]
    su29 = su[su["fall_year"] == 2029]
    fin_df = sg[sg["record_type"] == "financial_10yr_tradeoff"].set_index("option_id")

    fe = pa[~pa["is_king_city_55_plus"]].copy()
    fe_x = fe["X_COORD"].to_numpy(dtype=float)
    fe_y = fe["Y_COORD"].to_numpy(dtype=float)
    fe_euclid_to_school = {
        s: _euclidean_miles_to_school(fe_x, fe_y, school_coords[s]) for s in CANONICAL_11_SCHOOLS
    }

    sq_hc_2031 = (
        su31[su31["option_id"] == "Status_Quo_Baseline"]
        .set_index("canonical_school_name")["headcount"]
        .to_dict()
    )

    # First pass: evaluate walk zones & student-weighted totals across all 10 options
    eval_summaries: dict[str, dict[str, Any]] = {}
    all_school_rows: list[dict[str, Any]] = []
    max_cons_err = 0.0

    for spec in OPTION_SPECS_V4:
        oid = spec["option_id"]
        sub31 = su31[su31["option_id"] == oid].set_index("canonical_school_name")
        hc_map = sub31["headcount"].to_dict()
        closed_map = sub31["is_school_closed"].fillna(False).to_dict()
        target_tot = float(sum(hc_map.values()))

        fe_assigned = routing_map[oid].loc[fe.index]
        fe_euclid_assigned = _euclidean_miles_by_series(fe_x, fe_y, fe_assigned, school_coords)

        summary, sch_rows = _evaluate_option_walk_zones(
            option_id=oid,
            fe=fe,
            fe_assigned=fe_assigned,
            fe_euclid_to_assigned=fe_euclid_assigned,
            fe_euclid_to_school=fe_euclid_to_school,
            hc_2031=hc_map,
            closed_2031=closed_map,
            twi_only_schools=spec["twi_only_schools"],
        )
        cons_err = abs(summary["total_hc"] - target_tot)
        if cons_err >= 1e-6:
            raise AssertionError(f"Conservation failed for {oid}: err={cons_err}")
        max_cons_err = max(max_cons_err, cons_err)

        eval_summaries[oid] = summary
        all_school_rows.extend(sch_rows)

    # Add per-school deltas vs Status Quo
    sq_school_map = {
        row["canonical_school_name"]: row
        for row in all_school_rows
        if row["option_id"] == "Status_Quo_Baseline"
    }
    for row in all_school_rows:
        sq_r = sq_school_map[row["canonical_school_name"]]
        row["delta_walk_students_vs_sq"] = float(row["walk_zone_students_base"] - sq_r["walk_zone_students_base"])
        row["delta_bus_students_vs_sq"] = float(row["bus_eligible_students_base"] - sq_r["bus_eligible_students_base"])

    sq_sum = eval_summaries["Status_Quo_Baseline"]
    swing_geo = _swing_parcel_and_centroid_metrics(pa, school_coords)

    # Second pass: compute permanent bus routes, swing shuttles, ORS 327.013 costs, & financial joins
    option_rows: list[dict[str, Any]] = []

    def _perm_routes(oid_key: str, bus_key: str, ooz_key: str, bus_cap: float) -> tuple[float, float, float]:
        s_val = eval_summaries[oid_key]
        delta_bus = float(s_val[bus_key] - sq_sum[bus_key])
        corr = max(0.0, delta_bus) / bus_cap
        twi = TWI_HUB_DISPERSION_FACTOR * float(s_val[ooz_key]) / bus_cap
        return corr, twi, corr + twi

    for spec in OPTION_SPECS_V4:
        oid = spec["option_id"]
        s_val = eval_summaries[oid]
        op_yrs = int(spec["active_operating_years"])
        sw_yrs = int(spec["swing_years"])

        corr_b, twi_b, tot_b = _perm_routes(oid, "bus_base", "ooz_twi_bus_base", BUS_CAPACITY_BASE)
        _, _, tot_low = _perm_routes(oid, "bus_base", "ooz_twi_bus_base", BUS_CAPACITY_LOW_STRESS)
        _, _, tot_high = _perm_routes(oid, "bus_base", "ooz_twi_bus_base", BUS_CAPACITY_HIGH_STRESS)

        ann_perm_gross = tot_b * ANNUAL_COST_PER_ROUTE_BASE
        ann_perm_local = ann_perm_gross * LOCAL_TTSD_COST_SHARE

        if oid == "Option_2_Mothball_Swing_Reopen":
            # Years 2028-29 & 2029-30 follow Option 0 B2 closure footprint; 2030-31..2036-37 follow Option 1b
            _, _, r0_b = _perm_routes("Option_0_TTSD_Proposed_B2", "bus_base", "ooz_twi_bus_base", BUS_CAPACITY_BASE)
            _, _, r0_l = _perm_routes("Option_0_TTSD_Proposed_B2", "bus_base", "ooz_twi_bus_base", BUS_CAPACITY_LOW_STRESS)
            _, _, r0_h = _perm_routes("Option_0_TTSD_Proposed_B2", "bus_base", "ooz_twi_bus_base", BUS_CAPACITY_HIGH_STRESS)
            perm_10yr_gross = 2.0 * r0_b * ANNUAL_COST_PER_ROUTE_BASE + 7.0 * tot_b * ANNUAL_COST_PER_ROUTE_BASE
            perm_10yr_gross_low = 2.0 * r0_l * ANNUAL_COST_PER_ROUTE_LOW + 7.0 * tot_low * ANNUAL_COST_PER_ROUTE_LOW
            perm_10yr_gross_high = 2.0 * r0_h * ANNUAL_COST_PER_ROUTE_HIGH + 7.0 * tot_high * ANNUAL_COST_PER_ROUTE_HIGH
        else:
            perm_10yr_gross = float(op_yrs) * ann_perm_gross
            perm_10yr_gross_low = float(op_yrs) * tot_low * ANNUAL_COST_PER_ROUTE_LOW
            perm_10yr_gross_high = float(op_yrs) * tot_high * ANNUAL_COST_PER_ROUTE_HIGH

        perm_10yr_local = perm_10yr_gross * LOCAL_TTSD_COST_SHARE

        if sw_yrs == 2:
            dur_hc = float(
                su28[(su28["option_id"] == oid) & (su28["canonical_school_name"] == "Durham")]["headcount"].iloc[0]
            )
            bp_hc = float(
                su29[(su29["option_id"] == oid) & (su29["canonical_school_name"] == "Bridgeport")]["headcount"].iloc[0]
            )
            dur_r_b = math.ceil(dur_hc / BUS_CAPACITY_BASE)
            bp_r_b = math.ceil(bp_hc / BUS_CAPACITY_BASE)
            sw_tot_r_b = dur_r_b + bp_r_b
            sw_tot_r_l = math.ceil(dur_hc / BUS_CAPACITY_LOW_STRESS) + math.ceil(bp_hc / BUS_CAPACITY_LOW_STRESS)
            sw_tot_r_h = math.ceil(dur_hc / BUS_CAPACITY_HIGH_STRESS) + math.ceil(bp_hc / BUS_CAPACITY_HIGH_STRESS)

            sw_10yr_gross = float(sw_tot_r_b) * ANNUAL_COST_PER_ROUTE_BASE
            sw_10yr_gross_low = float(sw_tot_r_l) * ANNUAL_COST_PER_ROUTE_LOW
            sw_10yr_gross_high = float(sw_tot_r_h) * ANNUAL_COST_PER_ROUTE_HIGH
            dur_mi = swing_geo["Durham"]["parcel_mean_to_ar_road_mi"]
            bp_mi = swing_geo["Bridgeport"]["parcel_mean_to_ar_road_mi"]
        else:
            dur_hc = 0.0
            bp_hc = 0.0
            dur_r_b = 0
            bp_r_b = 0
            sw_tot_r_b = 0
            sw_10yr_gross = 0.0
            sw_10yr_gross_low = 0.0
            sw_10yr_gross_high = 0.0
            dur_mi = 0.0
            bp_mi = 0.0

        sw_10yr_local = sw_10yr_gross * LOCAL_TTSD_COST_SHARE
        tot_10yr_gross = perm_10yr_gross + sw_10yr_gross
        tot_10yr_local = tot_10yr_gross * LOCAL_TTSD_COST_SHARE
        tot_10yr_gross_low = perm_10yr_gross_low + sw_10yr_gross_low
        tot_10yr_local_low = tot_10yr_gross_low * LOCAL_TTSD_COST_SHARE
        tot_10yr_gross_high = perm_10yr_gross_high + sw_10yr_gross_high
        tot_10yr_local_high = tot_10yr_gross_high * LOCAL_TTSD_COST_SHARE

        f_row = fin_df.loc[oid]
        v3_op = float(f_row["true_10yr_site_facility_savings_usd"])
        v3_sw_bond = float(f_row["swing_site_portable_bond_avoidance_usd"])
        v3_reopen = float(f_row["reopening_transition_friction_cost_usd"])
        v3_dc_risk = float(f_row["deer_creek_portable_addition_risk_mid_usd"])
        v3_mw_bond = float(f_row["bond_2025_stranded_exposure_usd"])
        v3_ar_risk = float(f_row["replacement_school_capital_risk_if_disposed_usd"])
        v3_ex_repl = float(f_row["net_10yr_true_savings_ex_replacement_usd"])
        v3_incl_repl = float(f_row["net_10yr_risk_adjusted_incl_replacement_usd"])

        option_rows.append(
            {
                "record_type": "option_summary",
                "option_id": oid,
                "option_group": spec["option_group"],
                "option_label": spec["option_label"],
                "canonical_school_name": "District Neighborhood K-5",
                "school_status": "district_total",
                "headcount_2031_v2_base": s_val["total_hc"],
                "assigned_family_eligible_parcels": int(len(fe)),
                "mean_road_miles_base": s_val["mean_mi_base"],
                "median_road_miles_base": s_val["median_mi_base"],
                "walk_zone_students_base": s_val["walk_base"],
                "bus_eligible_students_base": s_val["bus_base"],
                "walk_zone_pct_base": 100.0 * s_val["walk_base"] / s_val["total_hc"],
                "walk_zone_students_low_circ": s_val["walk_low"],
                "walk_zone_students_high_circ": s_val["walk_high"],
                "walk_zone_pct_low_circ": 100.0 * s_val["walk_low"] / s_val["total_hc"],
                "walk_zone_pct_high_circ": 100.0 * s_val["walk_high"] / s_val["total_hc"],
                "mean_road_miles_low_circ": s_val["mean_mi_low"],
                "mean_road_miles_high_circ": s_val["mean_mi_high"],
                "delta_walk_students_vs_sq": s_val["walk_base"] - sq_sum["walk_base"],
                "delta_bus_students_vs_sq": s_val["bus_base"] - sq_sum["bus_base"],
                "twi_only_schools_count": len(spec["twi_only_schools"]),
                "twi_only_students_total": s_val["twi_students_tot"],
                "twi_out_of_zone_bus_students": s_val["ooz_twi_bus_base"],
                "perm_corridor_delta_routes_base": corr_b,
                "perm_twi_hub_shuttle_routes_base": twi_b,
                "perm_total_routes_base": tot_b,
                "perm_total_routes_rounded_base": int(round(tot_b)),
                "perm_total_routes_low_sens": tot_low,
                "perm_total_routes_high_sens": tot_high,
                "active_operating_years": op_yrs,
                "swing_years": sw_yrs,
                "annual_perm_transport_gross_usd": ann_perm_gross,
                "annual_perm_transport_local_usd": ann_perm_local,
                "perm_10yr_transport_gross_usd": perm_10yr_gross,
                "perm_10yr_transport_local_usd": perm_10yr_local,
                "swing_durham_2028_hc": dur_hc,
                "swing_durham_road_mi": dur_mi,
                "swing_durham_routes_base": dur_r_b,
                "swing_bridgeport_2029_hc": bp_hc,
                "swing_bridgeport_road_mi": bp_mi,
                "swing_bridgeport_routes_base": bp_r_b,
                "swing_total_route_years_base": sw_tot_r_b,
                "swing_10yr_transport_gross_usd": sw_10yr_gross,
                "swing_10yr_transport_local_usd": sw_10yr_local,
                "swing_net_bond_offset_gross_usd": v3_sw_bond - sw_10yr_gross,
                "swing_net_bond_offset_local_usd": v3_sw_bond - sw_10yr_local,
                "total_10yr_transport_gross_usd": tot_10yr_gross,
                "total_10yr_transport_local_usd": tot_10yr_local,
                "total_10yr_transport_gross_low_usd": tot_10yr_gross_low,
                "total_10yr_transport_local_low_usd": tot_10yr_local_low,
                "total_10yr_transport_gross_high_usd": tot_10yr_gross_high,
                "total_10yr_transport_local_high_usd": tot_10yr_local_high,
                "v3_true_10yr_site_facility_savings_usd": v3_op,
                "v3_swing_portable_bond_avoidance_usd": v3_sw_bond,
                "v3_reopening_friction_usd": v3_reopen,
                "v3_dc_portable_risk_mid_usd": v3_dc_risk,
                "v3_mw_bond_stranded_usd": v3_mw_bond,
                "v3_ar_replacement_capital_risk_usd": v3_ar_risk,
                "v3_net_10yr_ex_replacement_usd": v3_ex_repl,
                "v3_net_10yr_incl_replacement_usd": v3_incl_repl,
                "net_10yr_after_transport_local_usd": v3_ex_repl - tot_10yr_local,
                "net_10yr_after_transport_gross_usd": v3_ex_repl - tot_10yr_gross,
                "net_10yr_after_transport_local_incl_repl_usd": v3_incl_repl - tot_10yr_local,
                "net_10yr_after_transport_gross_incl_repl_usd": v3_incl_repl - tot_10yr_gross,
                "data_status": "scenario_estimate",
            }
        )

    transport_df = pd.DataFrame(option_rows + all_school_rows)
    for col in (
        "assigned_family_eligible_parcels",
        "twi_only_schools_count",
        "perm_total_routes_rounded_base",
        "active_operating_years",
        "swing_years",
        "swing_durham_routes_base",
        "swing_bridgeport_routes_base",
        "swing_total_route_years_base",
    ):
        transport_df[col] = transport_df[col].astype("Int64")

    per_shift_df = _build_per_shift_transport(pa, shifts_summary, school_coords, sq_hc_2031)
    street_transport_df = _build_street_transport_lookup(street_lookup, school_coords)

    # Assemble clean JSON scorecard
    opt_summary_clean = (
        transport_df[transport_df["record_type"] == "option_summary"]
        .to_dict(orient="records")
    )
    scorecard: dict[str, Any] = {
        "schema_version": 1,
        "data_status": "scenario_estimate",
        "generated_by": "src/ttsd_forecast/policy/transportation_v4.py",
        "parameters": {
            "crs": "EPSG:2913",
            "circuity_base": CIRCUITY_BASE,
            "circuity_low": CIRCUITY_LOW,
            "circuity_high": CIRCUITY_HIGH,
            "ors_327_043_walk_zone_miles": WALK_ZONE_MILES,
            "bus_capacity_base": BUS_CAPACITY_BASE,
            "bus_capacity_low_stress": BUS_CAPACITY_LOW_STRESS,
            "bus_capacity_high_stress": BUS_CAPACITY_HIGH_STRESS,
            "annual_cost_per_route_base_usd": ANNUAL_COST_PER_ROUTE_BASE,
            "annual_cost_per_route_low_usd": ANNUAL_COST_PER_ROUTE_LOW,
            "annual_cost_per_route_high_usd": ANNUAL_COST_PER_ROUTE_HIGH,
            "oregon_ors_327_013_reimbursement_share": OREGON_SSF_REIMBURSEMENT_SHARE,
            "local_ttsd_cost_share": LOCAL_TTSD_COST_SHARE,
            "twi_hub_dispersion_factor": TWI_HUB_DISPERSION_FACTOR,
        },
        "conservation_max_abs_diff": float(max_cons_err),
        "status_quo_baseline": {
            "total_k5_2031_v2_base": round(sq_sum["total_hc"], 4),
            "walk_zone_students": round(sq_sum["walk_base"], 2),
            "bus_eligible_students": round(sq_sum["bus_base"], 2),
            "walk_zone_pct": round(100.0 * sq_sum["walk_base"] / sq_sum["total_hc"], 2),
            "mean_road_miles": round(sq_sum["mean_mi_base"], 4),
        },
        "swing_site_distance_geometry": swing_geo,
        "street_lookup_summary": {
            "total_street_groups": int(len(street_transport_df)),
            "total_res_parcels": int(street_transport_df["n_res_parcels"].sum()),
            "street_groups_losing_walk_zone_opt0": int(street_transport_df["loses_walk_zone_opt0"].sum()),
            "parcels_on_walk_losing_streets_opt0": int(
                street_transport_df.loc[street_transport_df["loses_walk_zone_opt0"], "n_res_parcels"].sum()
            ),
        },
        "options_summary": opt_summary_clean,
        "per_shift_summary": per_shift_df.to_dict(orient="records"),
    }

    if write_outputs:
        processed_dir.mkdir(parents=True, exist_ok=True)
        transport_df.to_parquet(processed_dir / "v4_transportation_and_walkzone.parquet", index=False)
        transport_df.to_csv(processed_dir / "v4_transportation_and_walkzone.csv", index=False)

        per_shift_df.to_parquet(processed_dir / "v4_per_shift_transport.parquet", index=False)
        per_shift_df.to_csv(processed_dir / "v4_per_shift_transport.csv", index=False)

        street_transport_df.to_parquet(processed_dir / "v4_street_transport_lookup.parquet", index=False)
        street_transport_df.to_csv(processed_dir / "v4_street_transport_lookup.csv", index=False)

        (processed_dir / "v4_spatial_transport_scorecard.json").write_text(
            json.dumps(scorecard, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )

    return TransportationBuildResult(
        transport_df=transport_df,
        per_shift_df=per_shift_df,
        street_transport_df=street_transport_df,
        scorecard=scorecard,
    )


def run_all(
    processed_dir: Path = PROCESSED_DIR,
    nces_path: Path = NCES_SCHOOLS_PATH,
) -> TransportationBuildResult:
    """Entry point orchestrating v4 transportation & walk-zone modeling."""
    return build_v4_transportation_and_walkzones(
        processed_dir=processed_dir,
        nces_path=nces_path,
        write_outputs=True,
    )


if __name__ == "__main__":
    res = run_all()
    opt_df = res.transport_df[res.transport_df["record_type"] == "option_summary"]
    print(f"Conservation max |diff|: {res.scorecard['conservation_max_abs_diff']:.2e}")
    print("\n=== Option Summary (2031-32 Walk Zone + 10-Yr Transport Costs) ===")
    cols = [
        "option_id",
        "walk_zone_pct_base",
        "delta_bus_students_vs_sq",
        "perm_total_routes_base",
        "swing_total_route_years_base",
        "total_10yr_transport_local_usd",
        "total_10yr_transport_gross_usd",
        "net_10yr_after_transport_local_usd",
        "net_10yr_after_transport_gross_usd",
    ]
    print(opt_df[cols].to_string(index=False))
    print("\n=== Per-Shift Transport (#1..#9) ===")
    print(
        res.per_shift_df[
            [
                "shift_change_num",
                "sending_school",
                "receiving_school",
                "mean_current_road_mi",
                "mean_option0_road_mi",
                "mean_delta_road_mi",
                "parcels_losing_walk_zone",
                "weighted_students_losing_walk_zone",
            ]
        ].to_string(index=False)
    )
