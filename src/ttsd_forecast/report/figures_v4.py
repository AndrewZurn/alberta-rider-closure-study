from __future__ import annotations

import json
import os
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")

import matplotlib

matplotlib.use("Agg")

import geopandas as gpd
import matplotlib.gridspec as gridspec
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from ttsd_forecast.config import FIGURES_DIR, PROCESSED_DIR, RAW_DIR
from ttsd_forecast.policy.transportation_v4 import (
    CIRCUITY_BASE,
    FEET_PER_MILE,
    WALK_ZONE_MILES,
    load_nces_elementary_coords_2913,
)

# Publication palette consistent with figures.py, figures_v2.py, and figures_v3.py
NAVY = "#1B365D"
TEAL = "#0F766E"
ORANGE = "#D95F02"
CRIMSON = "#B91C1C"
SLATE = "#475569"
GOLD = "#CA8A04"
PURPLE = "#6D28D9"
STEEL = "#2563EB"
EMERALD = "#15803D"
LIGHT_GRAY = "#E2E8F0"

SHIFT_COLORS: dict[int, str] = {
    1: "#D97706",  # Metzger -> CFT
    2: "#DB2777",  # CFT -> Mary Woodward
    3: "#0891B2",  # AR -> Art Rutkin
    4: "#2563EB",  # AR -> Deer Creek
    6: "#DC2626",  # DC -> Tualatin
    7: "#EA580C",  # Bridgeport -> Tualatin
    8: "#7C3AED",  # Bridgeport -> Byrom
    9: "#65A30D",  # Tualatin -> Byrom
}

OPTION_DISPLAY_LABELS: dict[str, str] = {
    "Status_Quo_Baseline": "Status Quo\n(11 Open)",
    "Option_0_TTSD_Proposed_B2": "Opt 0: TTSD B2\n(Close AR + TWI)",
    "Option_1_Keep_AR_West_Redraw": "Opt 1: West Redraw\n(Keep AR, 75% KT)",
    "Option_1b_West_Redraw_Plus_TWI": "Opt 1b: West Redraw\n+ East TWI",
    "Option_2_Mothball_Swing_Reopen": "Opt 2: 2-Yr Swing\n+ Reopen 2030",
    "Option_3a_With_B2_Cascade": "Opt 3a: 50/50 + Port.\n+ B2 Cascade",
    "Option_3b_Direct_West_No_Cascade": "Opt 3b: 50/50 + Port.\n(No East B2)",
    "Option_4_Alt_Closure_Mary_Woodward": "Opt 4: Close MW\n(Alt Closure)",
    "Option_5A_Trigger_West_Redraw": "Opt 5A: Delay ->\nWest Redraw",
    "Option_5B_Trigger_Closure": "Opt 5B: Delay ->\nClose AR (2030)",
}

SHORT_CODES: dict[str, str] = {
    "Alberta Rider": "AR",
    "Art Rutkin": "Art",
    "Bridgeport": "BP",
    "Charles F. Tigard": "CFT",
    "Deer Creek": "DC",
    "Durham": "Dur",
    "Edward Byrom": "Byr",
    "James Templeton": "Tmp",
    "Mary Woodward": "MW",
    "Metzger": "Mtz",
    "Tualatin": "Tua",
}


def _apply_clean_style() -> None:
    """Configure crisp typography, spines, and gridlines for Milestone 4 figures."""
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["DejaVu Sans", "Helvetica", "Arial"],
            "font.size": 9.2,
            "axes.titlesize": 11.0,
            "axes.titleweight": "bold",
            "axes.labelsize": 9.4,
            "axes.edgecolor": "#CBD5E1",
            "axes.linewidth": 0.8,
            "xtick.labelsize": 8.4,
            "ytick.labelsize": 8.5,
            "legend.fontsize": 8.0,
            "figure.titlesize": 13.5,
            "figure.titleweight": "bold",
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "axes.grid": True,
            "grid.color": LIGHT_GRAY,
            "grid.linewidth": 0.6,
            "grid.alpha": 0.85,
            "text.parse_math": False,
        }
    )


def _despine(ax: plt.Axes) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def _save_fig(fig: plt.Figure, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return out_path


def _plot_walk_circle(
    ax: plt.Axes,
    center_xy: tuple[float, float],
    radius_ft: float,
    color: str,
    linestyle: str = "--",
) -> None:
    circle = plt.Circle(
        center_xy,
        radius_ft,
        facecolor="none",
        edgecolor=color,
        linestyle=linestyle,
        linewidth=1.35,
        alpha=0.85,
        zorder=6,
    )
    ax.add_patch(circle)


def plot_proposed_boundaries_and_shifts(
    processed_dir: Path = PROCESSED_DIR,
    raw_dir: Path = RAW_DIR,
    figures_dir: Path = FIGURES_DIR,
) -> Path:
    """Figure 14: Side-by-side GIS map of Option 0 (B2) shifts (#1-#9) and Option 1 West Redraw + 1.0-mi walk zones."""
    _apply_clean_style()

    ab_2913 = gpd.read_file(processed_dir / "attendance_boundaries_2026_27.geojson").to_crs(epsg=2913)
    shifts_2913 = gpd.read_file(processed_dir / "proposed_shift_polygons_2028_29.geojson").to_crs(epsg=2913)
    opt0_2913 = gpd.read_file(processed_dir / "proposed_boundaries_option0_2028_29.geojson").to_crs(epsg=2913)
    opt1_2913 = gpd.read_file(processed_dir / "proposed_boundaries_option1_west_redraw.geojson").to_crs(epsg=2913)
    georef_qc = json.loads((processed_dir / "proposed_boundary_georef_qc.json").read_text(encoding="utf-8"))
    per_shift = pd.read_parquet(processed_dir / "v4_per_shift_transport.parquet").set_index("shift_change_num")
    school_coords = load_nces_elementary_coords_2913(raw_dir / "gis_housing" / "nces_ttsd_schools.geojson")

    opt0_geo = opt0_2913[opt0_2913["is_geographic_partition"]].copy()
    minx, miny, maxx, maxy = ab_2913.total_bounds
    pad_x = (maxx - minx) * 0.14
    pad_y = (maxy - miny) * 0.10

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(18.2, 8.8))
    fig.subplots_adjust(wspace=0.06, top=0.84, bottom=0.06, left=0.02, right=0.98)

    # --- Panel A: Option 0 Proposed 2028-29 Zones & 8 Elementary Shifts ---
    opt0_geo.plot(
        ax=ax1,
        facecolor="#F8FAFC",
        edgecolor="#0F172A",
        linewidth=1.5,
        zorder=2,
    )
    ab_2913.boundary.plot(
        ax=ax1,
        color="#64748B",
        linewidth=0.9,
        linestyle=":",
        zorder=3,
    )

    for _, row in shifts_2913.iterrows():
        sid = int(row["shift_change_num"])
        gpd.GeoSeries([row.geometry], crs="EPSG:2913").plot(
            ax=ax1,
            facecolor=SHIFT_COLORS[sid],
            alpha=0.38,
            edgecolor=SHIFT_COLORS[sid],
            linewidth=1.6,
            zorder=4,
        )

    # Label all 8 shifts cleanly using custom offsets so no badges or school pins collide
    shift_label_offsets: dict[int, tuple[float, float]] = {
        1: (1200.0, 3200.0),
        2: (-10500.0, 3600.0),
        3: (-6800.0, 4200.0),
        4: (-7200.0, -3400.0),
        6: (2200.0, -3500.0),
        7: (9200.0, 3600.0),
        8: (6800.0, -3200.0),
        9: (-6800.0, -2800.0),
    }
    for _, row in shifts_2913.iterrows():
        sid = int(row["shift_change_num"])
        pt = row.geometry.representative_point()
        dx, dy = shift_label_offsets.get(sid, (0.0, 0.0))
        sr = per_shift.loc[sid]
        src_c = SHORT_CODES[str(sr["sending_school"])]
        dst_c = SHORT_CODES[str(sr["receiving_school"])]
        lost_p = int(sr["parcels_losing_walk_zone"])
        txt = f"#{sid} {src_c}->{dst_c}\n{int(sr['n_res_parcels']):,} res ({lost_p:,} lose walk)"
        ax1.annotate(
            txt,
            xy=(pt.x, pt.y),
            xytext=(pt.x + dx, pt.y + dy),
            fontsize=7.2,
            fontweight="bold",
            color="#0F172A",
            ha="center",
            va="center",
            bbox=dict(
                boxstyle="round,pad=0.25",
                facecolor="white",
                edgecolor=SHIFT_COLORS[sid],
                linewidth=1.2,
                alpha=0.96,
            ),
            arrowprops=dict(arrowstyle="-", color=SHIFT_COLORS[sid], lw=1.0),
            zorder=9,
        )

    # School markers on Panel A
    for s, (sx, sy) in school_coords.items():
        if s == "Alberta Rider":
            ax1.scatter(sx, sy, s=95, marker="X", color=CRIMSON, edgecolor="white", linewidth=0.9, zorder=10)
            ax1.text(sx - 600, sy + 1150, "AR (Closed /\nSwing Host)", fontsize=7.3, fontweight="bold", color=CRIMSON, ha="right", zorder=11)
        elif s in ("Metzger", "Bridgeport"):
            ax1.scatter(sx, sy, s=85, marker="D", color=GOLD, edgecolor="#1E293B", linewidth=0.9, zorder=10)
            off_x = -2600 if s == "Bridgeport" else 600
            off_y = 900 if s == "Bridgeport" else -1000
            ax1.text(sx + off_x, sy + off_y, f"{SHORT_CODES[s]} (TWI-Only)", fontsize=7.3, fontweight="bold", color="#78350F", zorder=11)
        else:
            ax1.scatter(sx, sy, s=42, marker="o", color=NAVY, edgecolor="white", linewidth=0.7, zorder=10)
            off_y = -1150 if s in ("Deer Creek", "Edward Byrom", "Art Rutkin") else 750
            ax1.text(sx, sy + off_y, SHORT_CODES[s], fontsize=7.2, fontweight="bold", color=NAVY, ha="center", zorder=11)

    ax1.set_xlim(minx - pad_x, maxx + pad_x)
    ax1.set_ylim(miny - pad_y, maxy + pad_y)
    ax1.set_aspect("equal")
    ax1.set_xticks([])
    ax1.set_yticks([])
    ax1.set_xlabel("")
    ax1.set_ylabel("")
    ax1.set_title(
        "A. TTSD Option 0 (Nov 2026 B2): 8 Geo Zones, 2 TWI Hubs & Shifts #1-#9\n"
        f"(Affine RMSE: North {georef_qc['views']['north']['rmse_m']:.1f}m | West {georef_qc['views']['west']['rmse_m']:.1f}m | SE {georef_qc['views']['southeast']['rmse_m']:.1f}m)",
        pad=10,
    )

    legend_a = [
        mpatches.Patch(facecolor="#F8FAFC", edgecolor="#0F172A", lw=1.4, label="Option 0 English Zones (8)"),
        plt.Line2D([0], [0], color="#64748B", lw=1.0, ls=":", label="2026-27 Boundaries"),
        plt.Line2D([0], [0], marker="X", color="w", markerfacecolor=CRIMSON, ms=9, label="Alberta Rider (Closed / Swing)"),
        plt.Line2D([0], [0], marker="D", color="w", markerfacecolor=GOLD, markeredgecolor="#1E293B", ms=7.5, label="TWI-Only Hub (Mtz / BP)"),
    ]
    ax1.legend(handles=legend_a, loc="lower left", frameon=True, facecolor="white", framealpha=0.94, fontsize=7.5)

    # --- Panel B: Option 1 West Redraw Concept & 1.0-Mile Walk Radii ---
    ab_polys = ab_2913.set_index("canonical_school_name")["geometry"].to_dict()
    opt1_polys = opt1_2913.set_index("canonical_school_name")["geometry"].to_dict()

    dc_to_ar = opt1_polys["Alberta Rider"].intersection(ab_polys["Deer Creek"])
    ar_to_mw = opt1_polys["Mary Woodward"].intersection(ab_polys["Alberta Rider"])

    opt1_2913.plot(
        ax=ax2,
        facecolor="#F8FAFC",
        edgecolor="#0F172A",
        linewidth=1.35,
        zorder=2,
    )
    opt1_2913[opt1_2913["canonical_school_name"] == "Alberta Rider"].plot(
        ax=ax2,
        facecolor="#ECFDF5",
        edgecolor=EMERALD,
        linewidth=2.0,
        zorder=3,
    )
    gpd.GeoSeries([dc_to_ar], crs="EPSG:2913").plot(
        ax=ax2,
        facecolor=TEAL,
        alpha=0.45,
        edgecolor=TEAL,
        linewidth=1.5,
        zorder=4,
    )
    gpd.GeoSeries([ar_to_mw], crs="EPSG:2913").plot(
        ax=ax2,
        facecolor=STEEL,
        alpha=0.45,
        edgecolor=STEEL,
        linewidth=1.5,
        zorder=4,
    )
    ab_2913.boundary.plot(
        ax=ax2,
        color="#64748B",
        linewidth=0.8,
        linestyle=":",
        zorder=5,
    )

    # 1.0-mile road-equivalent walk radii (1.0 / 1.28 = 0.78125 mi Euclidean = 4,125 ft)
    walk_radius_ft = (WALK_ZONE_MILES / CIRCUITY_BASE) * FEET_PER_MILE
    for s in ("Alberta Rider", "Art Rutkin", "Deer Creek", "Mary Woodward", "Metzger", "Bridgeport", "Charles F. Tigard"):
        col = EMERALD if s == "Alberta Rider" else GOLD if s in ("Metzger", "Bridgeport") else NAVY
        _plot_walk_circle(ax2, school_coords[s], walk_radius_ft, color=col, linestyle="--")

    for s, (sx, sy) in school_coords.items():
        col = EMERALD if s == "Alberta Rider" else GOLD if s in ("Metzger", "Bridgeport") else NAVY
        ax2.scatter(sx, sy, s=55 if s == "Alberta Rider" else 40, marker="o", color=col, edgecolor="white", linewidth=0.8, zorder=10)
        off_y = -1100 if s in ("Deer Creek", "Edward Byrom") else 750
        ax2.text(sx, sy + off_y, SHORT_CODES[s], fontsize=7.4, fontweight="bold", color=col, ha="center", zorder=11)

    dc_pt = dc_to_ar.representative_point()
    ax2.annotate(
        "DC -> AR Redraw\n(135 res / ~75%+ KT)",
        xy=(dc_pt.x, dc_pt.y),
        xytext=(dc_pt.x - 4300, dc_pt.y - 3600),
        fontsize=7.6,
        fontweight="bold",
        color="#0F172A",
        ha="center",
        bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor=TEAL, lw=1.2),
        arrowprops=dict(arrowstyle="->", color=TEAL, lw=1.2),
        zorder=12,
    )
    mw_pt = ar_to_mw.representative_point()
    ax2.annotate(
        "AR -> MW North Strip\n(328 res parcels)",
        xy=(mw_pt.x, mw_pt.y),
        xytext=(mw_pt.x - 9500, mw_pt.y + 4200),
        fontsize=7.6,
        fontweight="bold",
        color="#0F172A",
        ha="center",
        bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor=STEEL, lw=1.2),
        arrowprops=dict(arrowstyle="->", color=STEEL, lw=1.2),
        zorder=12,
    )

    ax2.set_xlim(minx - pad_x, maxx + pad_x)
    ax2.set_ylim(miny - pad_y, maxy + pad_y)
    ax2.set_aspect("equal")
    ax2.set_xticks([])
    ax2.set_yticks([])
    ax2.set_xlabel("")
    ax2.set_ylabel("")
    ax2.set_title(
        "B. Option 1 West Redraw Concept (All 11 Open) & 1.0-Mi Walk Radii\n"
        "(Dashed circles = 1.0 mi ORS 327.043 road walk zone @ 1.28x circuity; 65.3% walk vs 47.8% Opt 0)",
        pad=10,
    )

    legend_b = [
        mpatches.Patch(facecolor="#ECFDF5", edgecolor=EMERALD, lw=1.8, label="Retained Alberta Rider Zone"),
        mpatches.Patch(facecolor=TEAL, alpha=0.45, edgecolor=TEAL, label="DC -> AR Carve (135 res)"),
        mpatches.Patch(facecolor=STEEL, alpha=0.45, edgecolor=STEEL, label="AR -> MW Carve (328 res)"),
        plt.Line2D([0], [0], color=NAVY, lw=1.35, ls="--", label="1.0-Mi Road Walk Radius (0.78 mi straight)"),
    ]
    ax2.legend(handles=legend_b, loc="lower left", frameon=True, facecolor="white", framealpha=0.94, fontsize=7.5)

    fig.suptitle(
        "Figure 14. Proposed 2028-29 Boundary Shifts (#1-#9), Option 1 West Redraw & 1.0-Mile Walk Zones",
        y=0.96,
    )
    fig.text(
        0.5,
        0.915,
        "Sources: ClosureBoundaryReport11526.pdf Maps A-G, NCES 2024 school points, Metro RLIS 26,881 residential taxlots (EPSG:2913, 1.28x circuity). Zero PII.",
        ha="center",
        fontsize=9.2,
        color=SLATE,
    )

    return _save_fig(fig, figures_dir / "14_proposed_2028_29_boundaries_and_shifts.png")


def plot_walk_zone_and_transportation_impact(
    processed_dir: Path = PROCESSED_DIR,
    figures_dir: Path = FIGURES_DIR,
) -> Path:
    """Figure 15: 3-panel walk-zone loss, permanent + swing bus routes, and 10-yr ORS 327.013 net finance."""
    _apply_clean_style()

    tr_df = pd.read_parquet(processed_dir / "v4_transportation_and_walkzone.parquet")
    opt_df = tr_df[tr_df["record_type"] == "option_summary"].copy()
    ps_df = pd.read_parquet(processed_dir / "v4_per_shift_transport.parquet").sort_values(
        "weighted_students_losing_walk_zone", ascending=True
    )

    fig = plt.figure(figsize=(18.2, 13.0))
    outer = gridspec.GridSpec(
        2,
        1,
        height_ratios=[1.04, 1.05],
        hspace=0.33,
        top=0.82,
        bottom=0.06,
        left=0.06,
        right=0.98,
    )
    top_gs = gridspec.GridSpecFromSubplotSpec(
        1,
        2,
        subplot_spec=outer[0],
        width_ratios=[0.95, 1.15],
        wspace=0.40,
    )
    ax_a = fig.add_subplot(top_gs[0])
    ax_b = fig.add_subplot(top_gs[1])
    ax_c = fig.add_subplot(outer[1])

    # --- Panel A: Per-Shift Walk-Zone Loss & Road Distance Shift ---
    y_a = np.arange(len(ps_df), dtype=float)
    labels_a = [
        f"#{int(r['shift_change_num'])} {SHORT_CODES[str(r['sending_school'])]} -> {SHORT_CODES[str(r['receiving_school'])]}"
        for _, r in ps_df.iterrows()
    ]
    lost_students = ps_df["weighted_students_losing_walk_zone"].to_numpy(dtype=float)
    lost_parcels = ps_df["parcels_losing_walk_zone"].to_numpy(dtype=int)
    cur_mi = ps_df["mean_current_road_mi"].to_numpy(dtype=float)
    opt0_mi = ps_df["mean_option0_road_mi"].to_numpy(dtype=float)
    colors_a = [SHIFT_COLORS[int(s)] for s in ps_df["shift_change_num"]]

    bars_a = ax_a.barh(y_a, lost_students, height=0.58, color=colors_a, alpha=0.88, edgecolor="white", zorder=3)
    for idx, bar in enumerate(bars_a):
        w = bar.get_width()
        d_mi = opt0_mi[idx] - cur_mi[idx]
        lbl = f"{w:.1f} st ({lost_parcels[idx]:,} res) | {cur_mi[idx]:.2f}->{opt0_mi[idx]:.2f} mi ({d_mi:+.2f})"
        ax_a.text(w + 5.0, bar.get_y() + bar.get_height() / 2.0, lbl, va="center", ha="left", fontsize=7.8, color="#1E293B", fontweight="bold")

    ax_a.set_yticks(y_a)
    ax_a.set_yticklabels(labels_a, fontweight="bold")
    ax_a.set_xlim(0, 565)
    ax_a.set_xlabel("Status Quo Weighted K-5 Students Losing <=1.0 Mi Walk Zone")
    ax_a.set_title("A. Option 0 Per-Shift Walk-Zone Losses & Road Distance Shifts (#1-#9)", pad=26)
    _despine(ax_a)

    # --- Panel B: Walk-Zone % & Incremental Bus Routes across All 10 Options ---
    opt_order = list(OPTION_DISPLAY_LABELS.keys())
    opt_indexed = opt_df.set_index("option_id").loc[opt_order]
    y_b = np.arange(len(opt_order), dtype=float)
    lbls_b = [OPTION_DISPLAY_LABELS[o].replace("\n", " ") for o in opt_order]

    walk_pct = opt_indexed["walk_zone_pct_base"].to_numpy(dtype=float)
    walk_low_err = np.maximum(0.0, walk_pct - opt_indexed["walk_zone_pct_high_circ"].to_numpy(dtype=float))
    walk_high_err = np.maximum(0.0, opt_indexed["walk_zone_pct_low_circ"].to_numpy(dtype=float) - walk_pct)

    corr_r = opt_indexed["perm_corridor_delta_routes_base"].to_numpy(dtype=float)
    twi_r = opt_indexed["perm_twi_hub_shuttle_routes_base"].to_numpy(dtype=float)
    sw_ry = opt_indexed["swing_total_route_years_base"].to_numpy(dtype=int)

    ax_b_twin = ax_b.twiny()
    ax_b_twin.grid(False)
    ax_b_twin.spines["top"].set_visible(True)
    ax_b_twin.spines["right"].set_visible(False)

    # Bars on bottom x-axis: Incremental routes (stacked)
    h = 0.36
    ax_b.barh(y_b - h / 2.0, corr_r, height=h, color=NAVY, alpha=0.88, label="Corridor Delta Routes (50 st/rt)", zorder=3)
    ax_b.barh(y_b - h / 2.0, twi_r, left=corr_r, height=h, color=GOLD, alpha=0.90, label="TWI Hub Shuttle Factor (+0.5x)", zorder=3)
    # Bars on top x-axis: Walk-zone %
    ax_b_twin.barh(
        y_b + h / 2.0,
        walk_pct,
        xerr=[walk_low_err, walk_high_err],
        height=h,
        color=TEAL,
        alpha=0.75,
        error_kw=dict(ecolor="#0F172A", lw=0.9, capsize=2),
        label="Walk-Zone Share <=1.0 mi (1.20x-1.35x)",
        zorder=3,
    )

    for idx in range(len(opt_order)):
        tot_r = corr_r[idx] + twi_r[idx]
        sw_tag = f" (+{sw_ry[idx]} swing rt-yrs)" if sw_ry[idx] > 0 else ""
        ax_b.text(
            tot_r + 0.35,
            y_b[idx] - h / 2.0,
            f"+{tot_r:.1f} rts{sw_tag}" if tot_r > 0 else "0.0 rts",
            va="center",
            ha="left",
            fontsize=7.3,
            color=NAVY,
            fontweight="bold",
        )
        ax_b_twin.text(
            walk_pct[idx] + walk_high_err[idx] + 0.9,
            y_b[idx] + h / 2.0,
            f"{walk_pct[idx]:.1f}%",
            va="center",
            ha="left",
            fontsize=7.3,
            color=TEAL,
            fontweight="bold",
        )

    ax_b.set_yticks(y_b)
    ax_b.set_yticklabels(lbls_b, fontsize=8.0)
    ax_b.set_ylim(len(opt_order) + 1.35, -0.65)
    ax_b.set_xlim(0, 35)
    ax_b_twin.set_xlim(0, 88)
    ax_b.set_xlabel("Incremental Permanent Bus Routes vs Status Quo (Bottom Axis)")
    ax_b_twin.set_xlabel("K-5 Students Within 1.0-Mi Walk Zone % (Top Axis)", color=TEAL, labelpad=6)
    ax_b.set_title("B. Walk-Zone Coverage & Incremental Bus Routes (All 10 Options)", pad=26)

    h1, l1 = ax_b.get_legend_handles_labels()
    h2, l2 = ax_b_twin.get_legend_handles_labels()
    ax_b.legend(h1 + h2, l1 + l2, loc="lower right", ncol=2, frameon=True, facecolor="white", framealpha=0.96, fontsize=7.2)
    ax_b.spines["right"].set_visible(False)

    # --- Panel C: 10-Yr Net Financial Value Before vs After ORS 327.013 Transport (Ex-Replacement) ---
    c_opts = [o for o in opt_order if o != "Status_Quo_Baseline"]
    c_df = opt_indexed.loc[c_opts]
    x_c = np.arange(len(c_opts), dtype=float)
    w_c = 0.25

    v3_m = c_df["v3_net_10yr_ex_replacement_usd"].to_numpy(dtype=float) / 1e6
    v4_loc_m = c_df["net_10yr_after_transport_local_usd"].to_numpy(dtype=float) / 1e6
    v4_grs_m = c_df["net_10yr_after_transport_gross_usd"].to_numpy(dtype=float) / 1e6

    b1 = ax_c.bar(x_c - w_c, v3_m, width=w_c, color=SLATE, alpha=0.88, label="v3 Pre-Transport Net Savings (Ex-$50M Repl.)", zorder=3)
    b2 = ax_c.bar(x_c, v4_loc_m, width=w_c, color=STEEL, alpha=0.92, label="v4 Net After 30% TTSD Local Transport (ORS 327.013 70% Grant)", zorder=3)
    b3 = ax_c.bar(x_c + w_c, v4_grs_m, width=w_c, color=CRIMSON, alpha=0.84, label="v4 Net After 100% Gross Taxpayer Transport (State + Local)", zorder=3)

    ax_c.axhline(0.0, color="#0F172A", linewidth=1.1, zorder=4)
    for bars, col in ((b1, "#334155"), (b2, NAVY), (b3, CRIMSON)):
        for bar in bars:
            val = bar.get_height()
            va = "bottom" if val >= 0 else "top"
            dy = 0.45 if val >= 0 else -0.45
            ax_c.text(
                bar.get_x() + bar.get_width() / 2.0,
                val + dy,
                f"{val:+.1f}M",
                ha="center",
                va=va,
                fontsize=7.3,
                fontweight="bold",
                color=col,
            )

    ax_c.set_xticks(x_c)
    ax_c.set_xticklabels([OPTION_DISPLAY_LABELS[o] for o in c_opts], fontsize=8.0)
    ax_c.set_ylim(-24.8, 15.0)
    ax_c.set_ylabel("10-Year Net Value ($ Millions, 2027-2036, Ex-$50M Replacement Risk)")
    ax_c.set_title("C. 10-Year Financial Impact Before vs. After Permanent & Swing Busing Costs (ORS 327.013 70% State / 30% Local)")
    _despine(ax_c)
    ax_c.legend(loc="lower left", frameon=True, facecolor="white", framealpha=0.95, fontsize=8.2)

    # Callout highlighting swing shuttle offset and Option 0 vs Option 1 / 3b
    opt0_row = opt_indexed.loc["Option_0_TTSD_Proposed_B2"]
    callout = (
        f"Swing Shuttles (2028-29 Durham {opt0_row['swing_durham_road_mi']:.2f} mi -> {int(opt0_row['swing_durham_routes_base'])} rts; "
        f"2029-30 BP {opt0_row['swing_bridgeport_road_mi']:.2f} mi -> {int(opt0_row['swing_bridgeport_routes_base'])} rts):\n"
        f"  Cost = ${opt0_row['swing_10yr_transport_gross_usd']/1e6:.2f}M Gross / ${opt0_row['swing_10yr_transport_local_usd']/1e6:.2f}M Local vs. $2.50M Portable Avoidance\n"
        f"Option 0 Total Transport = ${opt0_row['total_10yr_transport_local_usd']/1e6:.2f}M Local (${opt0_row['total_10yr_transport_gross_usd']/1e6:.2f}M Gross), cutting net local savings 75% (+$7.44M -> +$1.84M)\n"
        f"Options 1 & 5A (Keep AR) require just $0.17M Local ($0.55M Gross) over 8 yrs while retaining $50M building option"
    )
    ax_c.text(
        0.99,
        0.97,
        callout,
        transform=ax_c.transAxes,
        ha="right",
        va="top",
        fontsize=7.6,
        color="#0F172A",
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#FFFBEB", edgecolor=GOLD, lw=1.1, alpha=0.96),
        zorder=8,
    )

    fig.suptitle(
        "Figure 15. ORS 327.043 Walk-Zone Loss, Busing Demand & ORS 327.013 Net 10-Year Financial Impact",
        y=0.965,
    )
    fig.text(
        0.5,
        0.928,
        "Base assumptions (data_status='scenario_estimate'): 1.28x road circuity (1.20x-1.35x), 50 students/route (45-55), $95k/route-yr ($80k-$115k), 70% ODE / 30% Local.",
        ha="center",
        fontsize=9.1,
        color=SLATE,
    )

    return _save_fig(fig, figures_dir / "15_walk_zone_and_transportation_impact.png")


def generate_v4_figures(
    processed_dir: Path = PROCESSED_DIR,
    raw_dir: Path = RAW_DIR,
    figures_dir: Path = FIGURES_DIR,
) -> list[Path]:
    """Generate both Milestone 4 (v4) 300-DPI figures (14 and 15)."""
    p14 = plot_proposed_boundaries_and_shifts(
        processed_dir=processed_dir,
        raw_dir=raw_dir,
        figures_dir=figures_dir,
    )
    p15 = plot_walk_zone_and_transportation_impact(
        processed_dir=processed_dir,
        figures_dir=figures_dir,
    )
    return [p14, p15]


if __name__ == "__main__":
    paths = generate_v4_figures()
    for p in paths:
        print(f"Generated {p} ({p.stat().st_size:,} bytes)")
