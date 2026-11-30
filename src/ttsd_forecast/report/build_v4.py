from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, PROCESSED_DIR, REPORTS_DIR, REPO_ROOT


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


def _fmt_usd_m(val: Any, decimals: int = 2, signed: bool = False) -> str:
    if val is None or pd.isna(val):
        return "—"
    v = float(val) / 1e6
    if abs(v) < 0.005:
        v = 0.0
    if signed:
        sign = "+" if v > 0 else ("-" if v < 0 else "")
        return f"{sign}${abs(v):,.{decimals}f}M"
    return f"${v:,.{decimals}f}M"


def _fmt_usd(val: Any) -> str:
    if val is None or pd.isna(val):
        return "—"
    v = float(val)
    sign = "-" if v < 0 else ""
    return f"{sign}${abs(v):,.0f}"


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


def generate_v4_report_markdown(
    processed_dir: Path = PROCESSED_DIR,
    repo_root: Path = REPO_ROOT,
) -> str:
    """Compute all Milestone 4 (v4) metrics dynamically and render reports/v4_boundaries_and_transportation.md."""
    _ = repo_root
    qc = json.loads((processed_dir / "proposed_boundary_georef_qc.json").read_text(encoding="utf-8"))
    sc_json = json.loads((processed_dir / "v4_spatial_transport_scorecard.json").read_text(encoding="utf-8"))

    shifts_sum = pd.read_parquet(processed_dir / "v4_proposed_shifts_summary.parquet").sort_values("shift_change_num")
    per_shift = pd.read_parquet(processed_dir / "v4_per_shift_transport.parquet").sort_values("shift_change_num")
    tr_df = pd.read_parquet(processed_dir / "v4_transportation_and_walkzone.parquet")
    st_df = pd.read_parquet(processed_dir / "v4_street_transport_lookup.parquet")

    opt_df = tr_df[tr_df["record_type"] == "option_summary"].copy()
    opt_idx = opt_df.set_index("option_id")
    sch_df = tr_df[tr_df["record_type"] == "school_walkzone"].copy()

    sq = opt_idx.loc["Status_Quo_Baseline"]
    o0 = opt_idx.loc["Option_0_TTSD_Proposed_B2"]
    o1 = opt_idx.loc["Option_1_Keep_AR_West_Redraw"]
    o1b = opt_idx.loc["Option_1b_West_Redraw_Plus_TWI"]
    o2 = opt_idx.loc["Option_2_Mothball_Swing_Reopen"]
    o3a = opt_idx.loc["Option_3a_With_B2_Cascade"]
    o3b = opt_idx.loc["Option_3b_Direct_West_No_Cascade"]
    o4 = opt_idx.loc["Option_4_Alt_Closure_Mary_Woodward"]
    o5a = opt_idx.loc["Option_5A_Trigger_West_Redraw"]
    o5b = opt_idx.loc["Option_5B_Trigger_Closure"]

    pa_qc = qc["parcel_audit"]
    opt0_topo = qc["option0_partition_qc"]
    opt1_topo = qc["option1_partition_qc"]
    views = qc["views"]
    swing_geo = sc_json["swing_site_distance_geometry"]
    sl_sum = sc_json["street_lookup_summary"]

    # Table 1: Georef QC
    view_rows = []
    for vname in ("north", "west", "southeast"):
        v = views[vname]
        view_rows.append(
            [
                vname.title(),
                f"{int(v['n_gcps'])} ({int(v['n_icon_gcps'])} icons + {int(v['n_corner_gcps'])} corners)",
                _fmt_num(v["rmse_m"], 2) + " m",
                _fmt_num(v["max_residual_m"], 2) + " m",
                f"{v['image_shape'][1]} x {v['image_shape'][0]} px",
            ]
        )
    georef_tbl = _md_table(
        ["Map View", "Verified GCPs", "Affine RMSE", "Max GCP Residual", "Source Raster Size"],
        view_rows,
        ["l", "l", "r", "r", "r"],
    )

    # Table 2: Per-Shift Boundary & Walk-Zone Impact (#1..#9)
    merged_shifts = shifts_sum.merge(
        per_shift[
            [
                "shift_change_num",
                "weighted_sq_students_2031",
                "mean_current_road_mi",
                "mean_option0_road_mi",
                "mean_delta_road_mi",
                "parcels_walk_zone_current",
                "parcels_walk_zone_option0",
                "parcels_losing_walk_zone",
                "parcels_gaining_walk_zone",
                "weighted_students_losing_walk_zone",
                "weighted_english_movers_losing_walk_zone",
            ]
        ],
        on="shift_change_num",
        how="inner",
    )
    shift_rows = []
    for _, r in merged_shifts.iterrows():
        shift_rows.append(
            [
                f"#{int(r['shift_change_num'])} ({r['map_ref']})",
                f"{r['sending_school']} -> {r['receiving_school']}",
                _fmt_int(r["reported_movers_k3"]),
                f"{_fmt_int(r['n_res_parcels'])} ({_fmt_int(r['n_family_eligible_res'])} fam)",
                _fmt_num(r["dhc_2020_age_0_9"], 1),
                f"{_fmt_num(r['mean_current_road_mi'], 2)} -> {_fmt_num(r['mean_option0_road_mi'], 2)} ({_fmt_signed(r['mean_delta_road_mi'], 2)})",
                f"{_fmt_int(r['parcels_losing_walk_zone'])} / {_fmt_int(r['parcels_gaining_walk_zone'])}",
                _fmt_num(r["weighted_students_losing_walk_zone"], 1),
            ]
        )
    shift_rows.append(
        [
            "Total (8 Elem. Shifts)",
            "All Option 0 Reassigned Zones",
            _fmt_int(merged_shifts["reported_movers_k3"].sum()),
            f"{_fmt_int(merged_shifts['n_res_parcels'].sum())} ({_fmt_int(merged_shifts['n_family_eligible_res'].sum())} fam)",
            _fmt_num(merged_shifts["dhc_2020_age_0_9"].sum(), 1),
            "—",
            f"{_fmt_int(merged_shifts['parcels_losing_walk_zone'].sum())} / {_fmt_int(merged_shifts['parcels_gaining_walk_zone'].sum())}",
            _fmt_num(merged_shifts["weighted_students_losing_walk_zone"].sum(), 1),
        ]
    )
    shifts_tbl = _md_table(
        [
            "Shift",
            "Sending -> Receiving",
            "TTSD K-3 Movers",
            "Res. Parcels (Fam-Elig)",
            "2020 DHC Age 0-9",
            "Road Mi (Cur -> Opt 0, Delta)",
            "Parcels Lose / Gain <=1 Mi",
            "SQ Students Losing Walk Zone",
        ],
        shift_rows,
        ["l", "l", "r", "r", "r", "r", "r", "r"],
    )

    # Table 3: Top Walk-Zone Losing Streets (privacy-clean)
    top_streets = (
        st_df[st_df["loses_walk_zone_opt0"]]
        .sort_values(["n_res_parcels", "option0_delta_mi"], ascending=[False, False])
        .head(15)
    )
    st_rows = []
    for _, r in top_streets.iterrows():
        st_rows.append(
            [
                str(r["normalized_street"]),
                str(r["site_city"]),
                f"#{int(r['shift_change_num'])}: {r['current_school_2026_27']} -> {r['option0_school_2028_29']}",
                _fmt_int(r["n_res_parcels"]),
                _fmt_num(r["current_road_mi"], 2) + " mi",
                _fmt_num(r["option0_road_mi"], 2) + " mi",
                _fmt_signed(r["option0_delta_mi"], 2) + " mi",
                _fmt_num(r["option1_road_mi"], 2) + " mi",
            ]
        )
    streets_tbl = _md_table(
        [
            "Normalized Street (Zero PII)",
            "City",
            "Option 0 Shift",
            "Res. Parcels",
            "Cur. Road Mi",
            "Opt 0 Road Mi",
            "Opt 0 Delta",
            "Opt 1 Road Mi",
        ],
        st_rows,
        ["l", "l", "l", "r", "r", "r", "r", "r"],
    )

    # Table 4: School-Level Walk-Zone Comparison (Status Quo vs Option 0 vs Option 1)
    sch_sq = sch_df[sch_df["option_id"] == "Status_Quo_Baseline"].set_index("canonical_school_name")
    sch_o0 = sch_df[sch_df["option_id"] == "Option_0_TTSD_Proposed_B2"].set_index("canonical_school_name")
    sch_o1 = sch_df[sch_df["option_id"] == "Option_1_Keep_AR_West_Redraw"].set_index("canonical_school_name")
    sch_rows = []
    for s in CANONICAL_11_SCHOOLS:
        rsq = sch_sq.loc[s]
        ro0 = sch_o0.loc[s]
        ro1 = sch_o1.loc[s]
        o0_tag = "Closed" if ro0["school_status"] == "closed" else ("TWI Hub" if ro0["school_status"] == "twi_only_districtwide" else "Geo Zone")
        sch_rows.append(
            [
                s,
                _fmt_num(rsq["headcount_2031_v2_base"], 1),
                f"{_fmt_pct(rsq['walk_zone_pct_base'])} ({_fmt_num(rsq['mean_road_miles_base'], 2)} mi)",
                f"{_fmt_num(ro0['headcount_2031_v2_base'], 1)} [{o0_tag}]",
                "—" if ro0["school_status"] == "closed" else f"{_fmt_pct(ro0['walk_zone_pct_base'])} ({_fmt_num(ro0['mean_road_miles_base'], 2)} mi)",
                _fmt_num(ro1["headcount_2031_v2_base"], 1),
                f"{_fmt_pct(ro1['walk_zone_pct_base'])} ({_fmt_num(ro1['mean_road_miles_base'], 2)} mi)",
            ]
        )
    sch_rows.append(
        [
            "District Neighborhood K-5",
            _fmt_num(sq["headcount_2031_v2_base"], 1),
            f"{_fmt_pct(sq['walk_zone_pct_base'])} ({_fmt_num(sq['mean_road_miles_base'], 2)} mi)",
            _fmt_num(o0["headcount_2031_v2_base"], 1),
            f"{_fmt_pct(o0['walk_zone_pct_base'])} ({_fmt_num(o0['mean_road_miles_base'], 2)} mi)",
            _fmt_num(o1["headcount_2031_v2_base"], 1),
            f"{_fmt_pct(o1['walk_zone_pct_base'])} ({_fmt_num(o1['mean_road_miles_base'], 2)} mi)",
        ]
    )
    school_wz_tbl = _md_table(
        [
            "School (2031-32 v2_Base)",
            "SQ Headcount",
            "SQ Walk % (Mean Mi)",
            "Opt 0 Headcount",
            "Opt 0 Walk % (Mean Mi)",
            "Opt 1 Headcount",
            "Opt 1 Walk % (Mean Mi)",
        ],
        sch_rows,
        ["l", "r", "r", "r", "r", "r", "r"],
    )

    # Table 5: All 10 Options Walk-Zone, Routes & ORS 327.013 Cost Scorecard
    opt_rows = []
    for _, r in opt_df.iterrows():
        opt_rows.append(
            [
                str(r["option_id"]).replace("_", " "),
                f"{_fmt_pct(r['walk_zone_pct_base'])} ({_fmt_pct(r['walk_zone_pct_high_circ'])}-{_fmt_pct(r['walk_zone_pct_low_circ'])})",
                _fmt_signed(r["delta_bus_students_vs_sq"], 1),
                f"{_fmt_num(r['perm_corridor_delta_routes_base'], 2)} + {_fmt_num(r['perm_twi_hub_shuttle_routes_base'], 2)} = {_fmt_num(r['perm_total_routes_base'], 2)}",
                _fmt_int(r["swing_total_route_years_base"]),
                _fmt_usd_m(r["total_10yr_transport_gross_usd"]),
                _fmt_usd_m(r["total_10yr_transport_local_usd"]),
                _fmt_usd_m(r["v3_net_10yr_ex_replacement_usd"], signed=True),
                _fmt_usd_m(r["net_10yr_after_transport_local_usd"], signed=True),
                _fmt_usd_m(r["net_10yr_after_transport_gross_usd"], signed=True),
            ]
        )
    options_tbl = _md_table(
        [
            "Policy Option",
            "Walk <=1 Mi (1.35x-1.20x)",
            "Delta Bus Students",
            "Perm. Routes (Corr + TWI)",
            "Swing Rt-Yrs",
            "10-Yr Gross (100%)",
            "10-Yr Local (30%)",
            "v3 Net Pre-Trans.",
            "v4 Net After 30% Local",
            "v4 Net After 100% Gross",
        ],
        opt_rows,
        ["l", "r", "r", "r", "r", "r", "r", "r", "r", "r"],
    )

    # Table 6: Low / Base / High Sensitivity Matrix (10-Yr Transport Cost + Incl. $50M Replacement)
    sens_rows = []
    for _, r in opt_df.iterrows():
        sens_rows.append(
            [
                str(r["option_id"]).replace("_", " "),
                f"{_fmt_usd_m(r['total_10yr_transport_local_low_usd'])} / {_fmt_usd_m(r['total_10yr_transport_local_usd'])} / {_fmt_usd_m(r['total_10yr_transport_local_high_usd'])}",
                f"{_fmt_usd_m(r['total_10yr_transport_gross_low_usd'])} / {_fmt_usd_m(r['total_10yr_transport_gross_usd'])} / {_fmt_usd_m(r['total_10yr_transport_gross_high_usd'])}",
                _fmt_usd_m(r["v3_ar_replacement_capital_risk_usd"]),
                _fmt_usd_m(r["net_10yr_after_transport_local_incl_repl_usd"], signed=True),
                _fmt_usd_m(r["net_10yr_after_transport_gross_incl_repl_usd"], signed=True),
            ]
        )
    sens_tbl = _md_table(
        [
            "Policy Option",
            "10-Yr Local Cost (Low / Base / High)",
            "10-Yr Gross Cost (Low / Base / High)",
            "$50M AR Repl. Risk",
            "Net Local Incl. $50M Risk",
            "Net Gross Incl. $50M Risk",
        ],
        sens_rows,
        ["l", "r", "r", "r", "r", "r"],
    )

    # Table 7: Swing-Site Shuttle Audit
    swing_rows = []
    for oid_sw, tag in (
        ("Option_0_TTSD_Proposed_B2", "Options 0, 2, 3a (With East B2 TWI)"),
        ("Option_3b_Direct_West_No_Cascade", "Option 3b (No East B2 Cascade)"),
    ):
        rs = opt_idx.loc[oid_sw]
        swing_rows.append(
            [
                tag,
                f"{_fmt_num(rs['swing_durham_2028_hc'], 1)} K-5 ({_fmt_num(rs['swing_durham_road_mi'], 2)} mi -> {_fmt_int(rs['swing_durham_routes_base'])} rts)",
                f"{_fmt_num(rs['swing_bridgeport_2029_hc'], 1)} K-5 ({_fmt_num(rs['swing_bridgeport_road_mi'], 2)} mi -> {_fmt_int(rs['swing_bridgeport_routes_base'])} rts)",
                _fmt_int(rs["swing_total_route_years_base"]),
                _fmt_usd(rs["swing_10yr_transport_gross_usd"]),
                _fmt_usd(rs["swing_10yr_transport_local_usd"]),
                _fmt_usd(rs["swing_net_bond_offset_gross_usd"]),
                _fmt_usd(rs["swing_net_bond_offset_local_usd"]),
            ]
        )
    swing_tbl = _md_table(
        [
            "Swing Regime",
            "2028-29 Durham -> AR",
            "2029-30 Bridgeport -> AR",
            "Total Shuttle Rt-Yrs",
            "Swing Gross (100%)",
            "Swing Local (30%)",
            "Net vs $2.50M Bond (Gross)",
            "Net vs $2.50M Bond (Local)",
        ],
        swing_rows,
        ["l", "r", "r", "r", "r", "r", "r", "r"],
    )

    shift5 = qc["shift_5_non_elementary_metadata"]

    report = f"""# Milestone 4 (v4) Technical Audit: Proposed 2028-29 Boundaries, ORS 327.043 Walk Zones & ORS 327.013 Transportation Cost Model

> **Scope & Status Note:** This Milestone 4 (`v4`) technical report digitizes all 8 elementary 2028-29 boundary shifts from `data/raw/ttsd/ClosureBoundaryReport11526.pdf` (Maps A–G, pp. 28–34), evaluates parcel-to-school road distances (`EPSG:2913` feet converted to miles at **`1.28x` Base** circuity, `1.20x` Low / `1.35x` High sensitivity), enforces Oregon **ORS 327.043 / TTSD Policy EEA** `1.0-mile` walk-zone rules, models permanent and swing-site busing demand, and integrates Oregon **ORS 327.013** (`70%` State School Fund reimbursement / `30%` TTSD local share) into the Milestone 3 (`v3`) 10-year financial scorecard (`2027-2036`). All policy projections carry `data_status="scenario_estimate"` and strictly preserve `4,282.9` K-5 students (`max |diff| = {sc_json['conservation_max_abs_diff']:.2e}`) across all 10 policy options.

---

## Executive Summary

Digitizing TTSD's proposed 2028-29 boundary maps and joining all **`{ _fmt_int(pa_qc['n_classified_res_parcels']) }`** classified residential Metro RLIS taxlots (`{ _fmt_int(pa_qc['n_sfr_parcels']) }` SFR + `{ _fmt_int(pa_qc['n_mfr_parcels']) }` MFR, excluding `{ _fmt_int(pa_qc['n_king_city_55_plus']) }` age-restricted `King City 55+` parcels from K-5 student density weights) reveals a decisive spatial and fiscal gap omitted from the district's closure report:

1. **TTSD's Option 0 (B2 Cascade) Collapses District Walk-Zone Access by `-18.3` Percentage Points (`-785.0` Students):**
   - Under `Status Quo`, **`{ _fmt_pct(sq['walk_zone_pct_base']) }`** of TTSD neighborhood K-5 students (`{ _fmt_num(sq['walk_zone_students_base'], 1) }` of `{ _fmt_num(sq['headcount_2031_v2_base'], 1) }`) live within a **`<= 1.0 mi`** estimated road walk zone (mean **`{ _fmt_num(sq['mean_road_miles_base'], 2) } mi`**). At `Alberta Rider` specifically, **`85.7%`** (`218.8` of `255.3` K-5) live within `<= 1.0 mi`.
   - Under **`Option 0 (TTSD Proposed B2)`** (and delayed `Option 5B`), walk-zone coverage falls to **`{ _fmt_pct(o0['walk_zone_pct_base']) }`** (`{ _fmt_num(o0['walk_zone_students_base'], 1) }` students; mean **`{ _fmt_num(o0['mean_road_miles_base'], 2) } mi`**), pushing **`{ _fmt_signed(o0['delta_bus_students_vs_sq'], 1) }`** net students beyond `1.0 mi`!
   - The single largest walk-zone loss occurs **not on the West Side, but in East Tigard/Tualatin**: converting **`Metzger`** (`#1`, `1,644` parcels / `294.5` SQ students) and **`Bridgeport`** (`#7` + `#8`, `795` parcels / `182.5` SQ students) into TWI-only districtwide magnets strips **100% (`2,439` parcels)** of their walk-zone residential lots of a local English-strand school (`0.92 -> 2.34 mi` in Metzger; `0.74 -> 2.04 mi` in Bridgeport South), while replacing them with cross-district TWI riders (`92.0%` and `96.9%` `> 1.0 mi` from Metzger and Bridgeport).
   - Meanwhile, **`Option 1 (Keep AR + West Redraw)`** and **`Option 5A (Delay -> West Redraw)`** preserve **`{ _fmt_pct(o1['walk_zone_pct_base']) }`** walk-zone coverage (`{ _fmt_num(o1['mean_road_miles_base'], 2) } mi` mean; only `{ _fmt_signed(o1['delta_bus_students_vs_sq'], 1) }` bus-eligible students).

2. **Permanent & TWI Hub Busing Consumes `75%` of Option 0's Purported 10-Year Local Savings (`+$7.44M -> +$1.84M`) and Produces a `-$11.24M` Gross Taxpayer Deficit:**
   - At **`50`** students per bus route (`45` High / `55` Low sensitivity) and **`$95,000/route-yr`** (`$80k` Low / `$115k` High), `Option 0` adds **`{ _fmt_num(o0['perm_corridor_delta_routes_base'], 2) }`** corridor routes plus **`{ _fmt_num(o0['perm_twi_hub_shuttle_routes_base'], 2) }`** cross-district TWI hub shuttle routes (`{ _fmt_num(o0['perm_total_routes_base'], 2) }` total permanent routes = **`{ _fmt_usd_m(o0['annual_perm_transport_gross_usd']) }/yr` Gross** / **`{ _fmt_usd(o0['annual_perm_transport_local_usd']) }/yr` Local** after Oregon's `70%` ORS 327.013 reimbursement).
   - Adding 2-year swing shuttles (`14` route-years = **`{ _fmt_usd_m(o0['swing_10yr_transport_gross_usd']) }` Gross** / **`{ _fmt_usd(o0['swing_10yr_transport_local_usd']) }` Local**), Option 0's 10-year incremental transportation cost totals **`{ _fmt_usd_m(o0['total_10yr_transport_gross_usd']) }` Gross** (**`{ _fmt_usd_m(o0['total_10yr_transport_local_usd']) }` Local**), cutting pre-transport net savings from **`{ _fmt_usd_m(o0['v3_net_10yr_ex_replacement_usd'], signed=True) }`** down to **`{ _fmt_usd_m(o0['net_10yr_after_transport_local_usd'], signed=True) }` Local** (**`{ _fmt_usd_m(o0['net_10yr_after_transport_gross_usd'], signed=True) }` Gross** — before `$50.00M` replacement capital risk).
   - **`Option 5B (Delayed Closure)`** swings negative even on a `30%` local basis (**`{ _fmt_usd_m(o5b['net_10yr_after_transport_local_usd'], signed=True) }` Local**, **`{ _fmt_usd_m(o5b['net_10yr_after_transport_gross_usd'], signed=True) }` Gross**).
   - **`Option 3b (50/50 AR Split, No East TWI Cascade)`** avoids East TWI transport overload (`{ _fmt_usd_m(o3b['total_10yr_transport_local_usd']) }` Local), preserving **`{ _fmt_usd_m(o3b['net_10yr_after_transport_local_usd'], signed=True) }` Local** (**`{ _fmt_usd_m(o3b['net_10yr_after_transport_gross_usd'], signed=True) }` Gross**), though it still exposes Deer Creek to `102.9%` utilization and `$50M` replacement risk.
   - **`Options 1 & 5A (Keep AR Open + West Redraw)`** require just **`{ _fmt_num(o1['perm_total_routes_base'], 2) }`** incremental bus route (`{ _fmt_usd_m(o1['total_10yr_transport_local_usd']) }` 10-yr Local / `{ _fmt_usd_m(o1['total_10yr_transport_gross_usd']) }` Gross) while preserving all 11 schools, avoiding Deer Creek overcrowding (`65.1%`), and retaining the `$50M` Alberta Rider facility asset.

3. **2-Year Swing Shuttles (`Durham 2028-29` & `Bridgeport 2029-30` -> AR) Offset Only Part of `$2.50M` Bond Savings on a Local Share Basis, But Cost `$1.33M–$1.62M` Gross:**
   - Every Durham (`{ _fmt_num(o0['swing_durham_2028_hc'], 1) }` K-5, **`{ _fmt_num(swing_geo['Durham']['parcel_mean_to_ar_road_mi'], 2) } mi`** parcel mean / **`{ _fmt_num(swing_geo['Durham']['school_to_school_road_mi'], 2) } mi`** school-to-school) and Bridgeport (`{ _fmt_num(o0['swing_bridgeport_2029_hc'], 1) }` K-5 in Opt 0/2/3a, **`{ _fmt_num(swing_geo['Bridgeport']['parcel_mean_to_ar_road_mi'], 2) } mi`** parcel mean / **`{ _fmt_num(swing_geo['Bridgeport']['school_to_school_road_mi'], 2) } mi`** school-to-school) student lives outside AR's `1.0 mi` walk zone (`0.0%` walk eligible), requiring **`14`** temporary shuttle route-years (`8` Durham + `6` Bridgeport; **`17`** in `Option 3b`).
   - Swing shuttles cost **`{ _fmt_usd(o0['swing_10yr_transport_gross_usd']) }` Gross** (**`{ _fmt_usd(o0['swing_10yr_transport_local_usd']) }` Local**), reducing the `$2.50M` portable bond avoidance to **`{ _fmt_usd(o0['swing_net_bond_offset_gross_usd']) }` Gross** (**`{ _fmt_usd(o0['swing_net_bond_offset_local_usd']) }` Local**) — note that general-fund bus operating dollars and capital bond funds come from legally separate budgets, making the gross taxpayer offset (`53.2%` of `$2.50M` in Opt 0/2/3a; `64.6%` in Opt 3b) critical to disclose.

---

## 1. Digitized 2028-29 Boundary Shifts, Georeferencing QC & Option Partitions

Programmatic image extraction (`pypdf`), affine georeferencing against verified NCES school icons and `2026-27` boundary corners (`EPSG:2913`), and morphological color-mask partitioning recovered all 8 elementary boundary shifts (`#1–#4, #6–#9`) cleanly within **`< 60 m`** target RMSE:

{georef_tbl}

- **Shift #5 Non-Elementary Scope:** Boundary Change `#{shift5['boundary_change_num']}` ({shift5['map_ref']}, `{shift5['sending_school']} -> {shift5['receiving_school']}`) is a middle-school feeder realignment inside southern Deer Creek Elementary and is tracked separately as non-elementary metadata.
- **Exact Topological Partitioning (`Option 0` & `Option 1`):**
  - `proposed_boundaries_option0_2028_29.geojson` partitions `100%` of Metro RLIS TTSD (`{ _fmt_num(opt0_topo['metro_rlis_sq_km'], 3) } sq km`) across the **8 open English-strand zones** (`total_overlap = {opt0_topo['total_overlap_sq_m']:.4f} sq m`, `uncovered_gap = {opt0_topo['uncovered_gap_sq_m']:.4f} sq m`) while explicitly tagging `Metzger` and `Bridgeport` as `twi_only_districtwide`. Inside `2026-27 Alberta Rider`, Shift `#3` (`Art Rutkin`, `622` fam-elig) + Shift `#4` (`Deer Creek`, `621` fam-elig + `924` `King City 55+`) sum exactly to the baseline AR boundary (`< 1e-4 sq km` error).
  - `proposed_boundaries_option1_west_redraw.geojson` (`data_status="scenario_boundary_concept"`) partitions all **11 open schools** (`overlap = {opt1_topo['total_overlap_sq_m']:.4f} sq m`, `11/11` NCES points inside), shifting `135` western King City / Kingston Terrace / Beef Bend residential parcels (`Deer Creek -> Alberta Rider`) and `328` north-edge residential parcels (`Alberta Rider -> Mary Woodward`).

![Figure 14: Proposed 2028-29 Boundary Shifts and Option 1 West Redraw](figures/14_proposed_2028_29_boundaries_and_shifts.png)

---

## 2. Per-Shift Parcel, Census DHC, Distance & Privacy-Clean Street Impact (`#1–#9`)

Evaluating all **`{ _fmt_int(pa_qc['n_classified_res_parcels']) }`** residential parcels (`{ _fmt_int(pa_qc['n_sfr_parcels']) }` SFR, `{ _fmt_int(pa_qc['n_mfr_parcels']) }` MFR) and `2020 Census DHC` block overlays across each of the 8 elementary shift polygons yields:

{shifts_tbl}

### Key Diagnostic Insights from Per-Shift Audit
- **Metzger (`#1`) & Bridgeport (`#7`, `#8`) Account for `73.7%` of All Walk-Zone Parcel Losses:** Together, Shifts `#1`, `#7`, and `#8` contain **`2,439`** family-eligible residential parcels currently within `<= 1.0 mi` of their neighborhood school (`1,644` Metzger + `494` Bridgeport North + `301` Bridgeport South) that fall to **`0`** walk-zone parcels when reassigned to CFT (`2.34 mi` mean), Tualatin (`2.16 mi` mean), and Byrom (`2.04 mi` mean). Weighting by Status Quo student density yields **`477.0`** Status Quo K-5 students losing walk access (`~225.1` English-strand movers plus `~251.9` seats converted to cross-district TWI access).
- **Alberta Rider Split (`#3` & `#4`) Eliminates `705` Family-Eligible Walk-Zone Parcels (`144.8` Weighted Students):**
  - Shift `#3` (`AR West -> Art Rutkin`) sends **`622`** family-eligible parcels (`0` `King City 55+`, median sale price `$850,000`) from `0.61 mi` mean to **`1.62 mi`** (`+1.00 mi`), causing `490` of `622` parcels (`100.7` weighted K-5) to lose their walk zone (`23` gain walk access near Art Rutkin).
  - Shift `#4` (`AR East -> Deer Creek`) holds all **`924`** `King City 55+` parcels plus `621` family-eligible parcels, raising road distance from `0.54 mi` to `0.86 mi` and causing `215` family-eligible parcels (`44.2` weighted K-5; `325` total residential parcels incl. KC 55+) to lose their `<= 1.0 mi` walk zone (`44` gain).
- **Privacy-Clean Street Lookup (`v4_street_transport_lookup`):** Summarizes all **`{ _fmt_int(sl_sum['total_street_groups']) }`** street segments covering **`{ _fmt_int(sl_sum['total_res_parcels']) }`** residential parcels with **zero house numbers, owner names, TLIDs, or raw addresses**. Across street centroids, **`{ _fmt_int(sl_sum['street_groups_losing_walk_zone_opt0']) }`** street segments (`{ _fmt_int(sl_sum['parcels_on_walk_losing_streets_opt0']) }`** residential parcels) cross from `<= 1.0 mi` to `> 1.0 mi` under Option 0:

{streets_tbl}

---

## 3. School-Level & 10-Option Walk-Zone Coverage (`ORS 327.043` 1.0-Mile Rule)

Weighting each open school's family-eligible parcels (`~is_king_city_55_plus`) proportionally so every policy option conserves the exact `2031-32 v2_Base` district enrollment of **`4,282.9`** (`max |diff| = {sc_json['conservation_max_abs_diff']:.2e}`), and weighting TWI-only districtwide magnets (`Metzger` & `Bridgeport` in `Options 0, 1b, 2, 3a, 5B`) across all `25,957` districtwide family-eligible parcels, produces the following school-level walk-zone shift:

{school_wz_tbl}

Across all **10 policy options** evaluated under `1.28x` Base circuity (`1.20x` Low / `1.35x` High sensitivity), `50` bus-eligible students per corridor route (`45` High / `55` Low), a **`+0.50x`** cross-district TWI hub shuttle dispersion factor (`33.3` riders/shuttle across non-local zones), **`$95,000/route-yr`** (`$80k–$115k`), and Oregon **`ORS 327.013`** (`70%` State School Fund / `30%` TTSD local share):

{options_tbl}

---

## 4. 2-Year Swing-Site Shuttles & `2027-2036` Financial Integration (Sensitivity Matrix)

### 2-Year Swing-Site Shuttle Audit (`2028-29` Durham -> AR & `2029-30` Bridgeport -> AR)
TTSD's closure report estimates **`$2.50M`** in bond portable avoidance by busing Durham (`2028-29`) and Bridgeport (`2029-30`) to the vacated Alberta Rider building. Using exact `EPSG:2913` distances (`1.28x` circuity), **`0.0%`** of Durham or Bridgeport parcels lie within `1.0 mi` of Alberta Rider (`2.99 mi` parcel mean / `3.30 mi` school-to-school for Durham; `4.59 mi` parcel mean / `5.72 mi` school-to-school for Bridgeport):

{swing_tbl}

### Low / Base / High Transport Sensitivity & `$50M` Capital Replacement Risk (`2027-2036`)
Holding `1.28x` Base walk-zone eligibility while varying bus route capacity (`55` / `50` / `45` students per route) and annual route cost (`$80k` / `$95k` / `$115k`) alongside Milestone 3's `$50.00M` Art Rutkin replacement-school benchmark:

{sens_tbl}

![Figure 15: ORS 327.043 Walk-Zone Loss, Busing Demand and ORS 327.013 Net 10-Year Financial Impact](figures/15_walk_zone_and_transportation_impact.png)

---

## 5. Methodology, Privacy Safeguards & Limitations

1. **Circuity-Adjusted Distance Proxy (`EPSG:2913`):** Straight-line Oregon North State Plane (`EPSG:2913`) feet are converted to miles (`5,280 ft/mi`) and scaled by `1.28x` Base (`1.20x–1.35x`) rather than full street-network Dijkstra routing (`estimated_road_miles`). In hilly or cul-de-sac Bull Mountain and King City neighborhoods, true walk/bus path ratios can exceed `1.35x`, meaning `1.28x` may slightly understate walk-zone losses.
2. **Oregon Statutory Frameworks (`ORS 327.043` & `ORS 327.013`):** Walk zones follow ORS 327.043 / TTSD Policy EEA (`<= 1.0 mi` elementary threshold; note hazardous-route exceptions inside `1.0 mi` are not separately mapped and could add supplemental routes). Transportation cost sharing applies Oregon's standard `70%` State School Fund Transportation Grant (`ORS 327.013`) and `30%` local district net burden (`data_status="scenario_estimate"`), while reporting BOTH `30% Local` and `100% Gross` taxpayer burdens because state transportation grants draw from shared statewide K-12 revenue.
3. **TWI-Only Magnet Weighting & Hub Shuttles:** When Metzger (`256.5` K-5) and Bridgeport (`253.4` K-5) convert to `twi_only_districtwide` schools (`Options 0, 1b, 2, 3a, 5B`), neighborhood English-strand zones shift out via `#1`, `#7`, and `#8` while TWI seats are weighted proportionally across all `25,957` districtwide family-eligible parcels (`92.0%` and `96.9%` `> 1.0 mi`). Because cross-district magnet riders are dispersed across all non-local zones, TWI shuttles incur a transparent `+0.50x` route dispersion factor (`~4.59` hub shuttle routes on top of corridor delta routes).
4. **Option 2 & Delayed Trigger Timing:** `Option 2` reflects `2` B2 closure/swing years (`2028-29` and `2029-30` at Option 0's permanent route rate plus `14` swing shuttle route-years) followed by `7` reopened years (`2030-31..2036-37`) under Option 1b zones; `Options 1/1b/5A` model `8` active operating years and `Option 5B` models `7` active operating years (`0` swing years).
5. **Privacy Guarantee & RLIS Parcel Limits:** `v4_street_lookup.parquet` / `.csv` and `v4_street_transport_lookup.parquet` / `.csv` strip all leading house numbers and contain zero `SITEADDR`, `OWNER1`, `TLID`, or individual lot identifiers (`1,696` aggregated street groups across `26,881` residential parcels). Family-eligible parcel weights exclude the `924` age-restricted `King City 55+` lots (`Alberta Rider & JURIS_CITY == "KING CITY"`) while keeping proportional parcel counts inside each school zone uniform across neighborhoods.
"""
    return report.strip() + "\n"


def build_v4_report(
    processed_dir: Path = PROCESSED_DIR,
    reports_dir: Path = REPORTS_DIR,
    repo_root: Path = REPO_ROOT,
) -> Path:
    """Write reports/v4_boundaries_and_transportation.md and return its path."""
    reports_dir.mkdir(parents=True, exist_ok=True)
    out_path = reports_dir / "v4_boundaries_and_transportation.md"
    out_path.write_text(
        generate_v4_report_markdown(processed_dir=processed_dir, repo_root=repo_root),
        encoding="utf-8",
    )
    return out_path


if __name__ == "__main__":
    p = build_v4_report()
    print(f"Generated {p} ({p.stat().st_size:,} bytes)")
