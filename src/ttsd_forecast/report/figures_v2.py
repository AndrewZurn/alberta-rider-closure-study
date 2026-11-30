from __future__ import annotations

import json
import os
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")

import matplotlib

matplotlib.use("Agg")

import geopandas as gpd
import matplotlib.colors as mcolors
import matplotlib.gridspec as gridspec
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import numpy as np
import pandas as pd

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, FIGURES_DIR, PROCESSED_DIR, RAW_DIR

# Clean publication palette (colorblind-safe, matching Milestone 1 figures.py)
NAVY = "#1B365D"
TEAL = "#008080"
ORANGE = "#D95F02"
CRIMSON = "#B22222"
SLATE = "#5C6B73"
GOLD = "#D49B00"
PURPLE = "#6A3D9A"
LIGHT_GRAY = "#E5E7EB"
PRELIM_BG = "#FFF8E7"
STEEL = "#2B6CB0"
EMERALD = "#15803D"

SHORT_NAMES: dict[str, str] = {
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


def _apply_clean_style() -> None:
    """Configure clean typography and spines for all Milestone 2 figures."""
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["DejaVu Sans", "Helvetica", "Arial"],
            "font.size": 9.5,
            "axes.titlesize": 11,
            "axes.titleweight": "bold",
            "axes.labelsize": 9.5,
            "axes.edgecolor": "#CCCCCC",
            "axes.linewidth": 0.8,
            "xtick.labelsize": 8.5,
            "ytick.labelsize": 8.5,
            "legend.fontsize": 8.2,
            "figure.titlesize": 13,
            "figure.titleweight": "bold",
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "axes.grid": True,
            "grid.color": LIGHT_GRAY,
            "grid.linewidth": 0.6,
            "grid.alpha": 0.8,
        }
    )


def _despine(ax: plt.Axes, *, keep_right: bool = False) -> None:
    ax.spines["top"].set_visible(False)
    if not keep_right:
        ax.spines["right"].set_visible(False)


def _save_fig(fig: plt.Figure, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return out_path


def _school_label_anchors(gdf_2913: gpd.GeoDataFrame) -> dict[str, tuple[float, float]]:
    """Compute representative interior label coordinates (EPSG:2913 ft) with mild nudges
    so labels sit cleanly in the main polygon lobe away from NCES markers and narrow necks."""
    anchors: dict[str, tuple[float, float]] = {}
    nudges_ft: dict[str, tuple[float, float]] = {
        "Alberta Rider": (0.0, 520.0),
        "Art Rutkin": (-350.0, -350.0),
        "Bridgeport": (400.0, -400.0),
        "Charles F. Tigard": (-200.0, -300.0),
        "Deer Creek": (-1100.0, -1250.0),
        "Durham": (400.0, 450.0),
        "Edward Byrom": (0.0, -450.0),
        "James Templeton": (250.0, 350.0),
        "Mary Woodward": (-500.0, 450.0),
        "Metzger": (0.0, 350.0),
        "Tualatin": (-750.0, 950.0),
    }
    for _, row in gdf_2913.iterrows():
        s = str(row["canonical_school_name"])
        geom = row.geometry
        if geom.geom_type == "MultiPolygon":
            geom = max(geom.geoms, key=lambda g: g.area)
        pt = geom.representative_point()
        dx, dy = nudges_ft.get(s, (0.0, 0.0))
        anchors[s] = (pt.x + dx, pt.y + dy)
    return anchors


def plot_attendance_boundaries_and_acs_aging(
    processed_dir: Path = PROCESSED_DIR,
    raw_dir: Path = RAW_DIR,
    figures_dir: Path = FIGURES_DIR,
) -> Path:
    """Figure 7: Two-panel georeferenced choropleth map of 2024 ACS aging & RLIS 1990-2009 stock."""
    _apply_clean_style()
    bounds = gpd.read_file(processed_dir / "attendance_boundaries_2026_27.geojson").to_crs(epsg=2913)
    nces = gpd.read_file(raw_dir / "gis_housing" / "nces_ttsd_schools.geojson").to_crs(epsg=2913)
    qc = json.loads((processed_dir / "boundary_georef_qc.json").read_text(encoding="utf-8"))
    csp = pd.read_parquet(processed_dir / "census_school_profiles.parquet")
    hst = pd.read_parquet(processed_dir / "housing_stock_and_turnover.parquet")

    csp_s = csp[csp["row_type"] == "school"][
        [
            "canonical_school_name",
            "acs_pct_hhldr_65_plus_est",
            "acs_pct_hh_with_kids_u18_est",
            "acs_age_5_9_cv_pct",
            "acs_age_5_9_low_rel",
        ]
    ]
    hst_s = hst[hst["row_type"] == "school"][
        [
            "canonical_school_name",
            "pct_sfr_built_1990_2009",
            "sfr_built_2016_2025",
        ]
    ]
    gdf = bounds.merge(csp_s, on="canonical_school_name").merge(hst_s, on="canonical_school_name")
    nces_elem = nces[nces["NCESSCH"].isin(gdf["nces_school_id"])].copy()
    id_to_name = dict(zip(gdf["nces_school_id"], gdf["canonical_school_name"]))
    nces_elem["canonical_school_name"] = nces_elem["NCESSCH"].map(id_to_name)

    anchors = _school_label_anchors(gdf)
    rmse_m = float(qc["georeferencing"]["control_point_rmse_m"])
    n_ctrl = int(qc["georeferencing"]["n_control_points"])
    metro_km2 = float(qc["area_reconciliation"]["metro_rlis_district_sq_km"])
    n_inside = sum(1 for s in qc["schools"] if s["nces_inside_polygon"])

    minx, miny, maxx, maxy = gdf.total_bounds
    pad_x = (maxx - minx) * 0.08
    pad_y = (maxy - miny) * 0.09

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16.0, 7.8))
    fig.subplots_adjust(wspace=0.14, top=0.84, bottom=0.08)

    # --- Panel A: 2024 ACS % Householders Age 65+ (B25007) ---
    vmin_a = float(gdf["acs_pct_hhldr_65_plus_est"].min()) - 1.5
    vmax_a = float(gdf["acs_pct_hhldr_65_plus_est"].max()) + 1.5
    gdf.plot(
        column="acs_pct_hhldr_65_plus_est",
        cmap="YlOrRd",
        vmin=vmin_a,
        vmax=vmax_a,
        linewidth=0.9,
        edgecolor="#334155",
        ax=ax1,
        zorder=2,
    )
    # Hatch reliability-flagged zones (age 5-9 CV > 30%)
    low_rel = gdf[gdf["acs_age_5_9_low_rel"].fillna(False)]
    if not low_rel.empty:
        low_rel.plot(
            ax=ax1,
            facecolor="none",
            edgecolor="#1E293B",
            hatch="///",
            linewidth=1.1,
            zorder=3,
        )
    # Highlight Alberta Rider border
    ar_row = gdf[gdf["canonical_school_name"] == "Alberta Rider"].iloc[0]
    gdf[gdf["canonical_school_name"] == "Alberta Rider"].plot(
        ax=ax1,
        facecolor="none",
        edgecolor=CRIMSON,
        linewidth=2.5,
        zorder=4,
    )

    sm_a = plt.cm.ScalarMappable(
        cmap="YlOrRd", norm=mcolors.Normalize(vmin=vmin_a, vmax=vmax_a)
    )
    sm_a.set_array([])
    cbar_a = fig.colorbar(sm_a, ax=ax1, fraction=0.036, pad=0.02, shrink=0.78)
    cbar_a.set_label("% Householders Age 65+ (2024 ACS B25007)", fontsize=8.8)
    cbar_a.ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))

    # Plot NCES school points
    ax1.scatter(
        nces_elem.geometry.x,
        nces_elem.geometry.y,
        s=32,
        facecolor="white",
        edgecolor="#0F172A",
        linewidth=1.2,
        zorder=5,
        label="NCES Elementary School (11/11 inside)",
    )

    for _, row in gdf.iterrows():
        s = str(row["canonical_school_name"])
        x, y = anchors[s]
        p65 = float(row["acs_pct_hhldr_65_plus_est"])
        pkids = float(row["acs_pct_hh_with_kids_u18_est"])
        cv59 = float(row["acs_age_5_9_cv_pct"])
        is_lr = bool(row["acs_age_5_9_low_rel"])
        if s == "Alberta Rider":
            continue  # Dedicated highlighted callout below
        flag = f"\n[5-9 CV {cv59:.0f}%*]" if is_lr else ""
        txt_col = "#FFFFFF" if p65 >= 40.0 else "#0F172A"
        bg_alpha = 0.0 if p65 >= 40.0 else 0.72
        bbox_cfg = (
            {"boxstyle": "round,pad=0.14", "facecolor": "white", "alpha": bg_alpha, "edgecolor": "none"}
            if bg_alpha > 0
            else None
        )
        ax1.text(
            x,
            y,
            f"{SHORT_NAMES[s]}\n{p65:.1f}% | {pkids:.0f}% kids{flag}",
            ha="center",
            va="center",
            fontsize=7.0,
            fontweight="bold" if s in ("James Templeton", "Art Rutkin") else "normal",
            color=txt_col,
            bbox=bbox_cfg,
            zorder=6,
        )

    # Dedicated callout for Alberta Rider (#1 65+, #11 kids <18)
    ar_pt = ar_row.geometry.representative_point()
    ax1.annotate(
        (
            f"Alberta Rider (#1 65+ / #11 kids)\n"
            f"{float(ar_row['acs_pct_hhldr_65_plus_est']):.2f}% age 65+  |  "
            f"{float(ar_row['acs_pct_hh_with_kids_u18_est']):.2f}% HH w/ kids <18"
        ),
        xy=(ar_pt.x, ar_pt.y),
        xytext=(minx - pad_x * 0.45, miny + (maxy - miny) * 0.14),
        fontsize=7.6,
        fontweight="bold",
        color=CRIMSON,
        bbox={"boxstyle": "round,pad=0.30", "facecolor": "#FFF5F5", "edgecolor": CRIMSON, "linewidth": 1.2},
        arrowprops={"arrowstyle": "->", "color": CRIMSON, "lw": 1.4, "connectionstyle": "arc3,rad=0.18"},
        zorder=8,
    )

    hatch_patch = mpatches.Patch(
        facecolor="white",
        edgecolor="#1E293B",
        hatch="///",
        label="Age 5-9 ACS CV > 30% (Art Rutkin 49.1%, Metzger 30.4%)",
    )
    ar_patch = mpatches.Patch(
        facecolor="none",
        edgecolor=CRIMSON,
        linewidth=2.0,
        label="Alberta Rider Zone (2.96 km²)",
    )
    pt_handle = plt.Line2D(
        [0], [0], marker="o", color="w", markerfacecolor="white", markeredgecolor="#0F172A",
        markersize=6.5, markeredgewidth=1.2, label="NCES School Site (11/11 inside)",
    )
    ax1.legend(
        handles=[pt_handle, hatch_patch, ar_patch],
        loc="lower right",
        fontsize=7.3,
        frameon=True,
        framealpha=0.93,
        edgecolor="#CBD5E1",
    )
    ax1.set_title("A. 2024 ACS Householders Age 65+ & Family-Child Share", fontsize=11, pad=8)

    # --- Panel B: Metro RLIS % SFR Built 1990-2009 + 2016-2025 New SFR Completions ---
    vmin_b = float(gdf["pct_sfr_built_1990_2009"].min()) - 2.0
    vmax_b = float(gdf["pct_sfr_built_1990_2009"].max()) + 2.0
    gdf.plot(
        column="pct_sfr_built_1990_2009",
        cmap="PuBu",
        vmin=vmin_b,
        vmax=vmax_b,
        linewidth=0.9,
        edgecolor="#334155",
        ax=ax2,
        zorder=2,
    )
    # Emphasize top-completion / key zones gently
    gdf[gdf["canonical_school_name"].isin(["Mary Woodward", "Art Rutkin", "Alberta Rider"])].plot(
        ax=ax2,
        facecolor="none",
        edgecolor=NAVY,
        linewidth=1.8,
        zorder=3,
    )

    sm_b = plt.cm.ScalarMappable(
        cmap="PuBu", norm=mcolors.Normalize(vmin=vmin_b, vmax=vmax_b)
    )
    sm_b.set_array([])
    cbar_b = fig.colorbar(sm_b, ax=ax2, fraction=0.036, pad=0.02, shrink=0.78)
    cbar_b.set_label("% SFR Stock Built 1990-2009 (Metro RLIS)", fontsize=8.8)
    cbar_b.ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))

    ax2.scatter(
        nces_elem.geometry.x,
        nces_elem.geometry.y,
        s=32,
        facecolor="white",
        edgecolor="#0F172A",
        linewidth=1.2,
        zorder=5,
    )

    for _, row in gdf.iterrows():
        s = str(row["canonical_school_name"])
        x, y = anchors[s]
        p90 = float(row["pct_sfr_built_1990_2009"])
        n16 = int(row["sfr_built_2016_2025"])
        if s in ("Alberta Rider", "Art Rutkin", "Mary Woodward"):
            continue  # Highlighted cleanly below / in-map without clipping
        txt_col = "#FFFFFF" if p90 >= 47.0 else "#0F172A"
        bbox_cfg = (
            {"boxstyle": "round,pad=0.14", "facecolor": "white", "alpha": 0.78, "edgecolor": "none"}
            if p90 < 47.0
            else {"boxstyle": "round,pad=0.14", "facecolor": "#0F172A", "alpha": 0.52, "edgecolor": "none"}
        )
        ax2.text(
            x,
            y,
            f"{SHORT_NAMES[s]}\n{p90:.1f}% | +{n16} SFR",
            ha="center",
            va="center",
            fontsize=7.0,
            fontweight="bold" if s == "Deer Creek" else "normal",
            color=txt_col,
            bbox=bbox_cfg,
            zorder=6,
        )

    # Clear callouts for the 3 highlighted 2016-2025 completion leaders / AR focus
    mw_row = gdf[gdf["canonical_school_name"] == "Mary Woodward"].iloc[0]
    mw_pt = mw_row.geometry.representative_point()
    ax2.annotate(
        f"Mary Woodward\n{float(mw_row['pct_sfr_built_1990_2009']):.1f}% 90-09 | +{int(mw_row['sfr_built_2016_2025'])} SFR (2016-25)",
        xy=(mw_pt.x - 1500, mw_pt.y + 800),
        xytext=(minx - pad_x * 0.45, maxy + pad_y * 0.12),
        fontsize=7.4,
        fontweight="bold",
        color=NAVY,
        bbox={"boxstyle": "round,pad=0.25", "facecolor": "#EFF6FF", "edgecolor": NAVY, "linewidth": 1.0},
        arrowprops={"arrowstyle": "->", "color": NAVY, "lw": 1.1},
        zorder=8,
    )

    art_row = gdf[gdf["canonical_school_name"] == "Art Rutkin"].iloc[0]
    art_pt = art_row.geometry.representative_point()
    ax2.annotate(
        f"Art Rutkin\n{float(art_row['pct_sfr_built_1990_2009']):.1f}% 90-09 | +{int(art_row['sfr_built_2016_2025'])} SFR (2016-25)",
        xy=(art_pt.x, art_pt.y),
        xytext=(minx - pad_x * 1.32, maxy - (maxy - miny) * 0.24),
        fontsize=7.4,
        fontweight="bold",
        color=TEAL,
        bbox={"boxstyle": "round,pad=0.25", "facecolor": "#F0FDFA", "edgecolor": TEAL, "linewidth": 1.0},
        arrowprops={"arrowstyle": "->", "color": TEAL, "lw": 1.1, "connectionstyle": "arc3,rad=-0.15"},
        zorder=8,
    )

    ax2.annotate(
        f"Alberta Rider\n{float(ar_row['pct_sfr_built_1990_2009']):.1f}% 90-09 | +{int(ar_row['sfr_built_2016_2025'])} SFR (2016-25)",
        xy=(ar_pt.x, ar_pt.y),
        xytext=(minx - pad_x * 1.32, miny + (maxy - miny) * 0.08),
        fontsize=7.4,
        fontweight="bold",
        color=CRIMSON,
        bbox={"boxstyle": "round,pad=0.25", "facecolor": "#FFF5F5", "edgecolor": CRIMSON, "linewidth": 1.0},
        arrowprops={"arrowstyle": "->", "color": CRIMSON, "lw": 1.1, "connectionstyle": "arc3,rad=0.18"},
        zorder=8,
    )

    # Georeferencing QC badge in Panel B lower-right
    ax2.text(
        0.98,
        0.02,
        (
            f"Georef QC: {rmse_m:.1f} m RMSE ({n_ctrl} ctrl pts)\n"
            f"{n_inside}/11 NCES inside | Metro RLIS clip ({metro_km2:.2f} km²)"
        ),
        transform=ax2.transAxes,
        ha="right",
        va="bottom",
        fontsize=7.4,
        fontweight="bold",
        color="#1E293B",
        bbox={"boxstyle": "round,pad=0.28", "facecolor": PRELIM_BG, "edgecolor": GOLD, "linewidth": 1.0},
        zorder=8,
    )
    ax2.set_title("B. Metro RLIS 1990-2009 Buildout Wave & 2016-25 SFR Completions", fontsize=11, pad=8)

    # Set clean shared map bounds and 2 km scale bar
    for ax in (ax1, ax2):
        ax.set_xlim(minx - pad_x * 1.45, maxx + pad_x * 0.45)
        ax.set_ylim(miny - pad_y * 0.75, maxy + pad_y * 1.15)
        ax.set_aspect("equal")
        ax.set_axis_off()

    # 2 km scale bar on Panel A lower-left (2 km = 6,561.68 ft in EPSG:2913)
    sb_x0 = minx - pad_x * 1.15
    sb_y0 = miny - pad_y * 0.45
    sb_len = 2000.0 * 3.28084
    ax1.plot([sb_x0, sb_x0 + sb_len], [sb_y0, sb_y0], color="#0F172A", linewidth=2.4, zorder=8)
    ax1.text(sb_x0 + sb_len / 2.0, sb_y0 + 380, "2 km", ha="center", va="bottom", fontsize=7.6, fontweight="bold")

    fig.suptitle(
        "Georeferenced 2026-27 TTSD Elementary Boundaries: ACS Aging Concentration & 1990-2009 Housing Cohort",
        y=0.955,
    )
    fig.text(
        0.01,
        0.015,
        (
            "Sources: TTSD 2026-27 Boundary PDF (affine fit to Metro RLIS, 59.9 m RMSE), 2024 ACS 5-Yr (B25007, B11005, B01001 via 2020 DHC block weights), "
            "and Metro RLIS taxlots. *ACS age 5-9 CV > 30% in Art Rutkin (49.1%) & Metzger (30.4%)."
        ),
        fontsize=7.9,
        color=SLATE,
    )
    return _save_fig(fig, figures_dir / "07_attendance_boundaries_and_acs_aging.png")


def _find_corr(corr_list: list[dict], x: str, y: str) -> dict:
    for item in corr_list:
        if item["x"] == x and item["y"] == y:
            return item
    raise KeyError(f"Missing correlation ({x}, {y})")


def plot_housing_turnover_and_prices_by_school(
    processed_dir: Path = PROCESSED_DIR,
    figures_dir: Path = FIGURES_DIR,
) -> Path:
    """Figure 8: Turnover vs 65+, 1990-2009 aging-out vs K change, and prices + AR bimodal split."""
    _apply_clean_style()
    hst = pd.read_parquet(processed_dir / "housing_stock_and_turnover.parquet")
    hyp = json.loads((processed_dir / "turnover_hypothesis_tests.json").read_text(encoding="utf-8"))

    sch = hst[hst["row_type"] == "school"].copy()
    dist = hst[hst["row_type"] == "district_total"].iloc[0]
    rankings = pd.DataFrame(hyp["school_rankings"])
    df = sch.merge(
        rankings[["canonical_school_name", "k_intake_pct_change_2019_2025"]],
        on="canonical_school_name",
    )

    sub_list = hyp["alberta_rider_submarket_decomposition"]["submarkets"]
    sub_bm = next(s for s in sub_list if s["submarket"].startswith("Bull Mountain"))
    sub_kc = next(s for s in sub_list if s["submarket"].startswith("King City"))

    corr_resale_65 = _find_corr(
        hyp["rlis_vs_acs_cross_validation"],
        "pct_sfr_resale_turnover_5yr_2021_2025",
        "acs_pct_hhldr_65_plus_est",
    )
    corr_9009_k = _find_corr(
        hyp["cross_school_correlations"]["ex_art_rutkin_n10"]["k_intake_pct_change_2019_2025"],
        "pct_sfr_built_1990_2009",
        "k_intake_pct_change_2019_2025",
    )

    fig = plt.figure(figsize=(16.0, 11.4))
    gs = gridspec.GridSpec(2, 2, height_ratios=[1.0, 1.08], hspace=0.34, wspace=0.22)
    ax_a = fig.add_subplot(gs[0, 0])
    ax_b = fig.add_subplot(gs[0, 1])
    ax_c = fig.add_subplot(gs[1, :])

    # --- Panel A: 5-yr Existing-Home Resale Turnover vs ACS % 65+ ---
    x_a = df["acs_pct_hhldr_65_plus_est"].to_numpy(dtype=float)
    y_a = df["pct_sfr_resale_turnover_5yr_2021_2025"].to_numpy(dtype=float)
    slope_a, int_a = np.polyfit(x_a, y_a, 1)
    xs_a = np.linspace(x_a.min() - 2, x_a.max() + 2, 100)
    ax_a.plot(xs_a, slope_a * xs_a + int_a, color=SLATE, linestyle="--", linewidth=1.4, label="OLS Trend (n=11)")

    for _, r in df.iterrows():
        s = str(r["canonical_school_name"])
        col = CRIMSON if s == "Alberta Rider" else (TEAL if s == "Art Rutkin" else NAVY)
        sz = 95 if s == "Alberta Rider" else 55
        mk = "*" if s == "Alberta Rider" else "o"
        ax_a.scatter(
            float(r["acs_pct_hhldr_65_plus_est"]),
            float(r["pct_sfr_resale_turnover_5yr_2021_2025"]),
            s=sz * (1.8 if mk == "*" else 1.0),
            color=col,
            marker=mk,
            edgecolor="white" if mk == "o" else "#7F1D1D",
            linewidth=0.9,
            zorder=5,
        )

    offsets_a: dict[str, tuple[float, float, str]] = {
        "Alberta Rider": (-0.6, 1.3, "right"),
        "James Templeton": (-0.7, -1.3, "right"),
        "Deer Creek": (0.9, 0.6, "left"),
        "Durham": (0.9, -0.7, "left"),
        "Metzger": (0.9, -0.5, "left"),
        "Bridgeport": (0.9, -0.9, "left"),
        "Edward Byrom": (0.9, 0.9, "left"),
        "Tualatin": (-0.9, 0.5, "right"),
        "Charles F. Tigard": (0.9, -0.8, "left"),
        "Mary Woodward": (-0.9, 0.9, "right"),
        "Art Rutkin": (0.9, 0.4, "left"),
    }
    for _, r in df.iterrows():
        s = str(r["canonical_school_name"])
        dx, dy, ha = offsets_a[s]
        ax_a.annotate(
            SHORT_NAMES[s],
            xy=(float(r["acs_pct_hhldr_65_plus_est"]), float(r["pct_sfr_resale_turnover_5yr_2021_2025"])),
            xytext=(float(r["acs_pct_hhldr_65_plus_est"]) + dx, float(r["pct_sfr_resale_turnover_5yr_2021_2025"]) + dy),
            ha=ha,
            va="center",
            fontsize=7.6,
            fontweight="bold" if s == "Alberta Rider" else "normal",
            color=CRIMSON if s == "Alberta Rider" else "#1E293B",
        )

    # Bimodal Alberta Rider split callout box
    ax_a.axhline(float(sub_kc["sfr_pct_resale_turnover_5yr_2021_2025"]), color=ORANGE, linestyle=":", linewidth=1.2)
    ax_a.text(
        13.2,
        float(sub_kc["sfr_pct_resale_turnover_5yr_2021_2025"]) - 0.5,
        f"King City 55+ Submarket: {int(sub_kc['n_sfr_parcels'])} SFR, {float(sub_kc['sfr_pct_resale_turnover_5yr_2021_2025']):.2f}% resale, ${float(sub_kc['sfr_median_sale_price_2022_2025'])/1e3:.0f}k",
        fontsize=7.5,
        fontweight="bold",
        color="#9A3412",
        va="top",
        bbox={"boxstyle": "round,pad=0.22", "facecolor": "#FFF7ED", "edgecolor": ORANGE, "alpha": 0.94},
    )
    ax_a.text(
        13.2,
        25.8,
        (
            f"Bull Mountain Submarket: {int(sub_bm['n_sfr_parcels']):,} SFR, "
            f"{float(sub_bm['sfr_pct_resale_turnover_5yr_2021_2025']):.2f}% resale, "
            f"${float(sub_bm['sfr_median_sale_price_2022_2025'])/1e3:.0f}k\n"
            f"Spearman ρ = {corr_resale_65['spearman_rho']:+.3f} (p = {corr_resale_65['spearman_p']:.4f}) | H2 Refuted"
        ),
        fontsize=7.6,
        fontweight="bold",
        color=NAVY,
        va="top",
        bbox={"boxstyle": "round,pad=0.25", "facecolor": "#F8FAFC", "edgecolor": "#94A3B8"},
    )
    ax_a.set_xlim(11.5, 50.5)
    ax_a.set_ylim(10.5, 31.8)
    ax_a.set_xlabel("2024 ACS Householders Age 65+ (%)")
    ax_a.set_ylabel("5-Yr Existing-Home Resale Turnover (2021-25, %)")
    ax_a.set_title("A. Existing-Home Resale Turnover vs. 65+ Share (Bimodal AR)")
    _despine(ax_a)

    # --- Panel B: % SFR Built 1990-2009 vs 2019-25 K Change (H4 Cohort Aging Out) ---
    df_b = df.dropna(subset=["k_intake_pct_change_2019_2025"]).copy()
    x_b = df_b["pct_sfr_built_1990_2009"].to_numpy(dtype=float)
    y_b = df_b["k_intake_pct_change_2019_2025"].to_numpy(dtype=float)
    slope_b, int_b = np.polyfit(x_b, y_b, 1)
    xs_b = np.linspace(15, 62, 100)
    ax_b.plot(xs_b, slope_b * xs_b + int_b, color=CRIMSON, linestyle="--", linewidth=1.5, label="OLS Trend (n=10 ex-AR)")
    ax_b.axhline(0.0, color="#94A3B8", linewidth=0.9, linestyle="-")

    for _, r in df_b.iterrows():
        s = str(r["canonical_school_name"])
        col = CRIMSON if s == "Alberta Rider" else NAVY
        sz = 160 if s == "Alberta Rider" else 55
        mk = "*" if s == "Alberta Rider" else "o"
        ax_b.scatter(
            float(r["pct_sfr_built_1990_2009"]),
            float(r["k_intake_pct_change_2019_2025"]),
            s=sz,
            color=col,
            marker=mk,
            edgecolor="white" if mk == "o" else "#7F1D1D",
            linewidth=0.9,
            zorder=5,
        )

    offsets_b: dict[str, tuple[float, float, str]] = {
        "Alberta Rider": (-0.5, -3.5, "right"),
        "Deer Creek": (-1.2, 4.2, "right"),
        "Tualatin": (1.1, 3.3, "left"),
        "Mary Woodward": (-1.1, -3.9, "right"),
        "Edward Byrom": (-1.1, 2.8, "right"),
        "Durham": (-1.1, 3.5, "right"),
        "Bridgeport": (1.1, 2.8, "left"),
        "Charles F. Tigard": (-1.1, -3.2, "right"),
        "Metzger": (1.1, -2.5, "left"),
        "James Templeton": (1.1, -2.2, "left"),
    }
    for _, r in df_b.iterrows():
        s = str(r["canonical_school_name"])
        dx, dy, ha = offsets_b[s]
        ax_b.annotate(
            SHORT_NAMES[s],
            xy=(float(r["pct_sfr_built_1990_2009"]), float(r["k_intake_pct_change_2019_2025"])),
            xytext=(float(r["pct_sfr_built_1990_2009"]) + dx, float(r["k_intake_pct_change_2019_2025"]) + dy),
            ha=ha,
            va="center",
            fontsize=7.6,
            fontweight="bold" if s in ("Alberta Rider", "Deer Creek", "James Templeton") else "normal",
            color=CRIMSON if s == "Alberta Rider" else "#1E293B",
        )

    # Mark Bull Mountain submarket share (63.86% built 1990-2009) connected horizontally from AR
    ar_b = df_b[df_b["canonical_school_name"] == "Alberta Rider"].iloc[0]
    bm_9009 = float(sub_bm["sfr_pct_built_1990_2009"])
    ar_kchg = float(ar_b["k_intake_pct_change_2019_2025"])
    ax_b.scatter([bm_9009], [ar_kchg], marker="D", s=48, color=ORANGE, edgecolor="#7C2D12", zorder=6)
    ax_b.plot([float(ar_b["pct_sfr_built_1990_2009"]), bm_9009], [ar_kchg, ar_kchg], color=ORANGE, linestyle=":", linewidth=1.3)
    ax_b.text(
        bm_9009 + 0.3,
        ar_kchg - 2.6,
        f"Bull Mtn only:\n{bm_9009:.1f}% 90-09",
        ha="right",
        va="top",
        fontsize=7.2,
        fontweight="bold",
        color="#9A3412",
    )

    ax_b.text(
        0.97,
        0.96,
        (
            f"H4 Cohort Aging-Out (n=10 ex-Art Rutkin):\n"
            f"Pearson r = {corr_9009_k['pearson_r']:+.3f} (p = {corr_9009_k['pearson_p']:.4f})\n"
            f"Spearman ρ = {corr_9009_k['spearman_rho']:+.3f} (p = {corr_9009_k['spearman_p']:.4f})"
        ),
        transform=ax_b.transAxes,
        ha="right",
        va="top",
        fontsize=7.8,
        fontweight="bold",
        color=NAVY,
        bbox={"boxstyle": "round,pad=0.28", "facecolor": "#F8FAFC", "edgecolor": "#94A3B8"},
    )
    ax_b.set_xlim(15, 67.5)
    ax_b.set_ylim(-60, 12)
    ax_b.set_xlabel("Metro RLIS SFR Stock Built 1990-2009 (%)")
    ax_b.set_ylabel("2019-20 to 2025-26 Kindergarten Change (%)")
    ax_b.set_title("B. 1990-2009 Buildout Share vs. 2019-25 K Decline (H4 Supported)")
    _despine(ax_b)

    # --- Panel C: Median Sale Price (2022-25) & Market Value Across All 11 Schools ---
    df_c = df.sort_values("median_sale_price_2022_2025", ascending=True).reset_index(drop=True)
    y_pos = np.arange(len(df_c))

    ax_c.axvline(float(dist["median_sale_price_2022_2025"]) / 1e3, color=SLATE, linestyle="--", linewidth=1.2, label=f"District Median Sale (${float(dist['median_sale_price_2022_2025'])/1e3:.0f}k)")
    for i, r in df_c.iterrows():
        s = str(r["canonical_school_name"])
        sp = float(r["median_sale_price_2022_2025"]) / 1e3
        tv = float(r["median_total_val"]) / 1e3
        acs_v = float(r["acs_median_home_value_est"]) / 1e3
        col = CRIMSON if s == "Alberta Rider" else NAVY
        ax_c.plot([min(sp, tv), max(sp, tv)], [i, i], color="#CBD5E1", linewidth=2.6, zorder=2)
        ax_c.scatter([sp], [i], color=col, s=68, marker="o", zorder=4, label="Median 2022-25 Sale Price ($k)" if i == 0 else None)
        ax_c.scatter([tv], [i], color=TEAL, s=55, marker="s", zorder=4, label="RLIS Median Market Value ($k)" if i == 0 else None)
        ax_c.scatter([acs_v], [i], color=GOLD, s=46, marker="D", edgecolor="#78350F", linewidth=0.7, zorder=4, label="2024 ACS Median Value ($k)" if i == 0 else None)
        ax_c.text(
            max(sp, tv, acs_v) + 9,
            i - (0.28 if s == "Alberta Rider" else 0.0),
            f"${sp:.0f}k sale (n={int(r['n_sales_2022_2025'])})",
            va="center",
            ha="left",
            fontsize=7.5,
            color=col,
            fontweight="bold" if s == "Alberta Rider" else "normal",
            bbox={"boxstyle": "round,pad=0.10", "facecolor": "white", "alpha": 0.90, "edgecolor": "none"},
            zorder=5,
        )

    # Add King City 55+ and Bull Mountain markers on Alberta Rider's exact y-index
    ar_idx = int(df_c[df_c["canonical_school_name"] == "Alberta Rider"].index[0])
    kc_p = float(sub_kc["sfr_median_sale_price_2022_2025"]) / 1e3
    bm_p = float(sub_bm["sfr_median_sale_price_2022_2025"]) / 1e3
    ax_c.plot([kc_p, bm_p], [ar_idx, ar_idx], color=CRIMSON, linestyle=":", linewidth=1.6, zorder=1)
    ax_c.scatter([kc_p], [ar_idx], color=ORANGE, edgecolor="#7C2D12", s=95, marker="^", zorder=6, label=f"AR Split: King City 55+ (${kc_p:.0f}k)")
    ax_c.scatter([bm_p], [ar_idx], color=PURPLE, edgecolor="#3B0764", s=95, marker="v", zorder=6, label=f"AR Split: Bull Mountain (${bm_p:.0f}k)")
    ax_c.text(kc_p - 10, ar_idx + 0.34, f"King City 55+: ${kc_p:.0f}k", ha="center", va="bottom", fontsize=7.5, fontweight="bold", color="#9A3412")
    ax_c.text(bm_p + 5, ar_idx + 0.34, f"Bull Mtn: ${bm_p:.0f}k", ha="center", va="bottom", fontsize=7.5, fontweight="bold", color=PURPLE)

    ax_c.set_yticks(y_pos)
    ax_c.set_yticklabels([str(s) for s in df_c["canonical_school_name"]])
    for lbl in ax_c.get_yticklabels():
        if lbl.get_text() == "Alberta Rider":
            lbl.set_color(CRIMSON)
            lbl.set_fontweight("bold")
    ax_c.set_xlim(350, 910)
    ax_c.set_ylim(-0.7, len(df_c) - 0.1)
    ax_c.xaxis.set_major_formatter(mtick.StrMethodFormatter("${x:,.0f}k"))
    ax_c.set_xlabel("Single-Family Home Price / Valuation ($ Thousands)")
    ax_c.set_title("C. 2022-25 Arm's-Length SFR Sale Price, RLIS Market Value & ACS Value (Alberta Rider Submarket Split)")
    ax_c.legend(loc="lower right", ncol=2, fontsize=7.8, frameon=True, framealpha=0.94, edgecolor="#CBD5E1")
    _despine(ax_c)

    fig.suptitle(
        "Housing Turnover, Cohort Wave Aging-Out & Home Prices Across TTSD Attendance Zones",
        y=0.955,
    )
    fig.text(
        0.01,
        0.012,
        (
            "Sources: Metro RLIS Taxlots (24,562 SFR parcels; arm's-length sales >= $50k) & 2024 ACS 5-Yr. "
            "Caveat: n=10/n=11 ecological sample has 80% power only for |r| >= ~0.73; Art Rutkin (+306% K) reflects 2023-24 opening."
        ),
        fontsize=7.9,
        color=SLATE,
    )
    return _save_fig(fig, figures_dir / "08_housing_turnover_and_prices_by_school.png")


def plot_approved_housing_pipeline_and_sgr_yield(
    processed_dir: Path = PROCESSED_DIR,
    figures_dir: Path = FIGURES_DIR,
) -> Path:
    """Figure 9: 2025-26 active pipeline, FLO realization & SGRs, and Gross vs Incremental K-5 Yield."""
    _apply_clean_style()
    hp = pd.read_parquet(processed_dir / "housing_pipeline_projects.parquet")
    aud = pd.read_parquet(processed_dir / "flo_pipeline_realization_audit.parquet")
    sgr = pd.read_parquet(processed_dir / "student_generation_rates.parquet")
    hys = pd.read_parquet(processed_dir / "v2_housing_yield_schedule.parquet")

    hp25 = hp[(hp["vintage_year"] == "2025-26") & (~hp["is_concept_only"]) & (hp["status_category"] != "long_range_concept")].copy()
    piv = (
        hp25.groupby(["canonical_school_name", "status_category"])["units_remaining"]
        .sum()
        .unstack(fill_value=0)
        .reindex(CANONICAL_11_SCHOOLS, fill_value=0)
    )
    for col in ("under_construction", "approved_permitted", "pre_application"):
        if col not in piv.columns:
            piv[col] = 0
    piv["total"] = piv["under_construction"] + piv["approved_permitted"] + piv["pre_application"]
    piv = piv.sort_values("total", ascending=True)

    aud_sum = aud[aud["record_type"] == "absorption_summary"].set_index("project_key")
    sgr25 = sgr[sgr["vintage_year"] == "2025-26"].set_index("housing_type")

    sched31 = hys[
        (hys["record_type"] == "school_year_schedule")
        & (hys["entity_level"] == "school")
        & (hys["fall_year"] == 2031)
    ].copy()
    dist31 = hys[
        (hys["record_type"] == "school_year_schedule")
        & (hys["entity_level"] == "district_neighborhood")
        & (hys["fall_year"] == 2031)
    ].set_index("regime")

    fig = plt.figure(figsize=(16.2, 10.6))
    gs = gridspec.GridSpec(2, 2, width_ratios=[1.05, 0.95], height_ratios=[1.05, 1.15], hspace=0.40, wspace=0.22)
    ax_a = fig.add_subplot(gs[0, 0])
    gs_sub = gridspec.GridSpecFromSubplotSpec(1, 2, subplot_spec=gs[0, 1], wspace=0.42)
    ax_abs = fig.add_subplot(gs_sub[0, 0])
    ax_sgr = fig.add_subplot(gs_sub[0, 1])
    ax_b = fig.add_subplot(gs[1, :])

    # --- Panel A (Left): Active Remaining Units by School & Status ---
    y_a = np.arange(len(piv))
    uc = piv["under_construction"].to_numpy(dtype=float)
    ap = piv["approved_permitted"].to_numpy(dtype=float)
    pa = piv["pre_application"].to_numpy(dtype=float)

    ax_a.barh(y_a, uc, color=NAVY, height=0.66, label="Under Construction")
    ax_a.barh(y_a, ap, left=uc, color=TEAL, height=0.66, label="Approved / Permitted")
    ax_a.barh(y_a, pa, left=uc + ap, color=ORANGE, height=0.66, label="Pre-Application")

    concept_notes = {
        "Deer Creek": " (+2,000–2,500 KT concept)",
        "Art Rutkin": " (+3,000–4,500 RT 2.0 concept)",
        "Metzger": " (+500 Sears long-range)",
    }
    for i, (s, row) in enumerate(piv.iterrows()):
        tot = int(row["total"])
        extra = concept_notes.get(str(s), "")
        ax_a.text(tot + 22, i, f"{tot:,}{extra}", va="center", ha="left", fontsize=7.6, fontweight="bold" if tot >= 150 else "normal", color="#1E293B")

    ax_a.set_yticks(y_a)
    ax_a.set_yticklabels(piv.index.tolist())
    ax_a.set_xlim(0, 2280)
    ax_a.xaxis.set_major_formatter(mtick.StrMethodFormatter("{x:,.0f}"))
    ax_a.set_xlabel("Remaining Active Units (FLO Oct 2025 Snapshot)")
    ax_a.set_title("A1. Active Remaining Housing Pipeline by School & Status (n=3,784 ex-Concept/Sears)")
    ax_a.legend(loc="lower right", frameon=True, framealpha=0.94, edgecolor="#CBD5E1")
    _despine(ax_a)

    # --- Panel A2 (Top-Right Left): Empirical FLO Annual Absorption ---
    abs_labels = ["Under\nConstr.", "Appr. /\nPerm.", "Pre-App\n(Blend)", "Concept\nPlans"]
    abs_vals = [
        float(aud_sum.loc["summary_all_types_under_construction", "annual_absorption_pct_per_yr"]),
        float(aud_sum.loc["summary_all_types_approved_permitted", "annual_absorption_pct_per_yr"]),
        float(aud_sum.loc["summary_all_types_pre_application", "annual_absorption_pct_per_yr"]),
        float(aud_sum.loc["summary_all_types_long_range_concept", "annual_absorption_pct_per_yr"]),
    ]
    x_abs = np.arange(len(abs_labels))
    bars_abs = ax_abs.bar(x_abs, abs_vals, color=[NAVY, TEAL, ORANGE, SLATE], width=0.58)
    for b, v in zip(bars_abs, abs_vals):
        ax_abs.text(b.get_x() + b.get_width() / 2, v + 1.1, f"{v:.2f}%" if v < 5 else f"{v:.1f}%", ha="center", va="bottom", fontsize=7.6, fontweight="bold")
    ax_abs.set_xticks(x_abs)
    ax_abs.set_xticklabels(abs_labels, fontsize=7.6)
    ax_abs.set_ylim(0, 44)
    ax_abs.set_ylabel("Empirical Absorption (%/yr)")
    ax_abs.set_title("A2. 4-Vintage FLO\nRealization Pace", fontsize=9.8)
    _despine(ax_abs)

    # --- Panel A3 (Top-Right Right): 2025-26 K-5 SGR Comparison ---
    sgr_keys = [
        ("2+BR Inc.-Restr.", "2+ bedroom income-restricted", CRIMSON),
        ("Detached SF", "Detached", NAVY),
        ("Inc.-Restr. MF", "Income-restricted", TEAL),
        ("Attached SF", "Attached", STEEL),
        ("Market-Rate MF", "Market-rate", SLATE),
    ]
    y_sgr = np.arange(len(sgr_keys))[::-1]
    for y_i, (lbl, k, col) in zip(y_sgr, sgr_keys):
        val = float(sgr25.loc[k, "sgr_k5"])
        ax_sgr.barh(y_i, val, color=col, height=0.58)
        ax_sgr.text(val + 0.01, y_i, f"{val:.2f}", va="center", ha="left", fontsize=7.6, fontweight="bold", color=col)
    ax_sgr.set_yticks(y_sgr)
    ax_sgr.set_yticklabels([k[0] for k in sgr_keys], fontsize=7.8)
    ax_sgr.set_xlim(0, 0.45)
    ax_sgr.set_xlabel("K-5 Students / Unit")
    ax_sgr.set_title("A3. 2025-26 FLO\nK-5 SGRs", fontsize=9.8)
    _despine(ax_sgr)

    # --- Panel B (Bottom Full Width): 2027-2031 Gross vs Non-Double-Counted Incremental K-5 Yield ---
    base31 = sched31[sched31["regime"] == "Base"].set_index("canonical_school_name")
    cons31 = sched31[sched31["regime"] == "Conservative"].set_index("canonical_school_name")
    agg31 = sched31[sched31["regime"] == "Aggressive"].set_index("canonical_school_name")

    order_b = base31.sort_values("cum_gross_pipeline_k5_yield", ascending=False).index.tolist()
    x_b = np.arange(len(order_b))
    w = 0.21

    gross_b = [float(base31.loc[s, "cum_gross_pipeline_k5_yield"]) for s in order_b]
    cons_exc = [float(cons31.loc[s, "cum_incremental_excess_k5_yield"]) for s in order_b]
    base_exc = [float(base31.loc[s, "cum_incremental_excess_k5_yield"]) for s in order_b]
    base_lo = [float(base31.loc[s, "cum_incremental_excess_k5_sgr_low_minus30"]) for s in order_b]
    base_hi = [float(base31.loc[s, "cum_incremental_excess_k5_sgr_high_plus30"]) for s in order_b]
    agg_tot = [float(agg31.loc[s, "cum_incremental_excess_k5_yield"]) for s in order_b]
    agg_conc = [float(agg31.loc[s, "cum_concept_k5_yield"]) for s in order_b]
    agg_active = [max(0.0, t - c) for t, c in zip(agg_tot, agg_conc)]

    ax_b.bar(x_b - 1.5 * w, gross_b, width=w, color="#CBD5E1", edgecolor=SLATE, linewidth=0.8, label="Base Gross Pipeline K-5 Yield (Before 2016-25 Baseline Offset)")
    ax_b.bar(x_b - 0.5 * w, cons_exc, width=w, color=TEAL, alpha=0.85, label="Conservative Incremental Excess K-5 Yield")
    yerr = np.array([[b - l for b, l in zip(base_exc, base_lo)], [h - b for b, h in zip(base_exc, base_hi)]])
    ax_b.bar(x_b + 0.5 * w, base_exc, width=w, color=NAVY, yerr=yerr, capsize=3, error_kw={"ecolor": "#0F172A", "lw": 1.1}, label="Base Incremental Excess K-5 Yield (±30% SGR Error Bars)")
    ax_b.bar(x_b + 1.5 * w, agg_active, width=w, color=ORANGE, label="Aggressive Incremental Excess (Active Pipeline)")
    ax_b.bar(x_b + 1.5 * w, agg_conc, bottom=agg_active, width=w, color=CRIMSON, hatch="///", edgecolor="#7F1D1D", label="Aggressive Tagged Concept Yield (KT +27.3, RT 2.0 +45.6)")

    # Key annotations on Panel B
    dc_idx = order_b.index("Deer Creek")
    ar_idx = order_b.index("Alberta Rider")
    art_idx = order_b.index("Art Rutkin")
    dur_idx = order_b.index("Durham")
    ax_b.annotate(
        f"Deer Creek Base: +{base_exc[dc_idx]:.1f}\n(Agg: +{agg_tot[dc_idx]:.1f}, ±30%: {base_lo[dc_idx]:.0f}–{base_hi[dc_idx]:.0f})",
        xy=(dc_idx + 0.5 * w, base_hi[dc_idx]),
        xytext=(dc_idx + 0.95, 250),
        fontsize=7.6,
        fontweight="bold",
        color=NAVY,
        bbox={"boxstyle": "round,pad=0.25", "facecolor": "#EFF6FF", "edgecolor": NAVY},
        arrowprops={"arrowstyle": "->", "color": NAVY, "lw": 1.1},
    )
    ax_b.annotate(
        f"Art Rutkin Base: +{base_exc[art_idx]:.1f}\n(Agg: +{agg_tot[art_idx]:.1f} incl. RT 2.0 +{agg_conc[art_idx]:.1f})",
        xy=(art_idx + 1.5 * w, agg_tot[art_idx]),
        xytext=(art_idx + 0.65, 118),
        fontsize=7.6,
        fontweight="bold",
        color=CRIMSON,
        bbox={"boxstyle": "round,pad=0.22", "facecolor": "#FFF5F5", "edgecolor": CRIMSON},
        arrowprops={"arrowstyle": "->", "color": CRIMSON, "lw": 1.1},
    )
    ax_b.annotate(
        f"Alberta Rider: +{base_exc[ar_idx]:.1f} Base excess\n(Gross {gross_b[ar_idx]:.1f} < 14.7 SF/yr baseline)",
        xy=(ar_idx + 0.5 * w, 2.0),
        xytext=(ar_idx - 0.3, 62),
        fontsize=7.5,
        fontweight="bold",
        color=CRIMSON,
        bbox={"boxstyle": "round,pad=0.22", "facecolor": "#FFF5F5", "edgecolor": CRIMSON},
        arrowprops={"arrowstyle": "->", "color": CRIMSON, "lw": 1.0},
    )
    ax_b.annotate(
        f"Durham: 945 active units (74% pre-app)\n-> {gross_b[dur_idx]:.1f} gross / {base_exc[dur_idx]:.1f} Base excess",
        xy=(dur_idx - 1.5 * w, gross_b[dur_idx] + 2),
        xytext=(dur_idx - 0.6, 130),
        fontsize=7.4,
        color="#9A3412",
        bbox={"boxstyle": "round,pad=0.22", "facecolor": "#FFF7ED", "edgecolor": ORANGE},
        arrowprops={"arrowstyle": "->", "color": ORANGE, "lw": 1.0},
    )

    # District summary callout badge cleanly on right side above zero bars
    d_base_g = float(dist31.loc["Base", "cum_gross_pipeline_k5_yield"])
    d_base_e = float(dist31.loc["Base", "cum_incremental_excess_k5_yield"])
    d_cons_e = float(dist31.loc["Conservative", "cum_incremental_excess_k5_yield"])
    d_agg_e = float(dist31.loc["Aggressive", "cum_incremental_excess_k5_yield"])
    ax_b.text(
        0.99,
        0.54,
        (
            f"District 2027-31 Incremental K-5 Totals:\n"
            f"Conservative: +{d_cons_e:.1f}  |  Base: +{d_base_e:.1f} (Gross {d_base_g:.1f})\n"
            f"Aggressive: +{d_agg_e:.1f} (incl. RT 2.0 +45.6, KT +27.3)"
        ),
        transform=ax_b.transAxes,
        ha="right",
        va="bottom",
        fontsize=7.9,
        fontweight="bold",
        color="#1E293B",
        bbox={"boxstyle": "round,pad=0.30", "facecolor": PRELIM_BG, "edgecolor": GOLD, "linewidth": 1.0},
    )

    ax_b.set_xticks(x_b)
    ax_b.set_xticklabels([SHORT_NAMES[s] for s in order_b], rotation=20, ha="right")
    ax_b.set_ylim(0, 325)
    ax_b.set_ylabel("Cumulative 2027-2031 K-5 Students")
    ax_b.set_title("B. 2027-2031 Gross vs. Non-Double-Counted Incremental K-5 Yield (After Subtracting 2016-25 RLIS Baseline)")
    ax_b.legend(loc="upper right", ncol=2, fontsize=7.5, frameon=True, framealpha=0.95, edgecolor="#CBD5E1")
    _despine(ax_b)

    fig.suptitle(
        "Approved Housing Pipeline, Empirical FLO Realization Rates & Non-Double-Counted K-5 Yield (2027-2031)",
        y=0.96,
    )
    fig.text(
        0.01,
        0.012,
        "Sources: FLO Analytics 2022-23..2025-26 pipeline & SGR tables; Metro RLIS 2016-25 SFR baseline. Woodland Hearth uses FLO p.4 2+BR rule (40/63 units @ 0.36 -> 0.229).",
        fontsize=7.9,
        color=SLATE,
    )
    return _save_fig(fig, figures_dir / "09_approved_housing_pipeline_and_sgr_yield.png")


def plot_v2_source_decomposition_2031_32(
    processed_dir: Path = PROCESSED_DIR,
    figures_dir: Path = FIGURES_DIR,
) -> Path:
    """Figure 10: Horizontal diverging stacked bar chart of 2026-27 -> 2031-32 source decomposition."""
    _apply_clean_style()
    sd = pd.read_parquet(processed_dir / "v2_source_decomposition.parquet")
    pv = pd.read_parquet(processed_dir / "psu_vintages.parquet")

    flo30 = (
        pv[
            (pv["vintage_year"] == "2025-26")
            & (pv["scenario"] == "Middle")
            & (pv["grade"] == "K5_TOTAL")
            & (pv["target_fall_year"] == 2030)
        ]
        .set_index("canonical_school_name")["predicted_enrollment"]
        .to_dict()
    )
    flo31_dist = float(
        pv[
            (pv["vintage_year"] == "2025-26")
            & (pv["scenario"] == "Middle")
            & (pv["grade"] == "K5_TOTAL")
            & (pv["target_fall_year"] == 2031)
            & (pv["canonical_school_name"] == "District Total")
        ]["predicted_enrollment"].iloc[0]
    )

    dist_row = sd[sd["entity_level"] == "district_neighborhood"].iloc[0]
    sch_df = sd[sd["entity_level"] == "school"].sort_values("total_change_2026_to_2031_v2", ascending=True).reset_index(drop=True)

    comps = [
        ("cohort_aging", "Cohort Aging (K vs. Exiting Gr 5)", NAVY),
        ("birth_trend", "Birth Trend (OHA/TTSD K Intake)", CRIMSON),
        ("baseline_gpr_migration", "Baseline GPR Migration", TEAL),
        ("incremental_housing_yield", "Incremental Housing Yield (Excess)", ORANGE),
    ]

    fig = plt.figure(figsize=(15.5, 9.6))
    gs = gridspec.GridSpec(2, 1, height_ratios=[1.35, 7.6], hspace=0.22)
    ax_d = fig.add_subplot(gs[0])
    ax_s = fig.add_subplot(gs[1])

    def _draw_diverging(ax: plt.Axes, df_sub: pd.DataFrame, is_dist: bool) -> None:
        y = np.arange(len(df_sub))
        pos_left = np.zeros(len(df_sub))
        neg_left = np.zeros(len(df_sub))
        for col, lbl, color in comps:
            vals = df_sub[col].to_numpy(dtype=float)
            pos_vals = np.where(vals >= 0, vals, 0.0)
            neg_vals = np.where(vals < 0, vals, 0.0)
            ax.barh(y, pos_vals, left=pos_left, color=color, height=0.58, alpha=0.90, label=lbl if not is_dist else None)
            ax.barh(y, neg_vals, left=neg_left, color=color, height=0.58, alpha=0.90)
            pos_left += pos_vals
            neg_left += neg_vals

        ax.axvline(0.0, color="#1E293B", linewidth=1.1)

        # Overlay markers comparing forecast variants (expressed as net change vs 2026-27 prelim)
        v1_chg = (df_sub["v1_base_2031_32"] - df_sub["prelim_2026_27"]).to_numpy(dtype=float)
        v2_chg = (df_sub["v2_base_2031_32"] - df_sub["prelim_2026_27"]).to_numpy(dtype=float)
        agg_chg = (df_sub["v2_aggressive_2031_32"] - df_sub["prelim_2026_27"]).to_numpy(dtype=float)
        sym_chg = (df_sub["v2_symmetric_slowdown_2031_32"] - df_sub["prelim_2026_27"]).to_numpy(dtype=float)
        flo_chg = np.array(
            [
                (flo31_dist if str(r["canonical_school_name"]) == "District Neighborhood K-5" else float(flo30[str(r["canonical_school_name"])]))
                - float(r["prelim_2026_27"])
                for _, r in df_sub.iterrows()
            ],
            dtype=float,
        )

        ax.scatter(v1_chg, y + 0.16, marker="s", s=44, facecolor="white", edgecolor=SLATE, linewidth=1.4, zorder=6, label="v1 Base (No Excess Housing)" if not is_dist else None)
        ax.scatter(v2_chg, y, marker="D", s=54, facecolor="#111827", edgecolor="white", linewidth=0.8, zorder=7, label="v2 Base (Net = 4-Component Sum)" if not is_dist else None)
        ax.scatter(agg_chg, y - 0.16, marker="^", s=56, facecolor=PURPLE, edgecolor="white", linewidth=0.6, zorder=6, label="v2 Aggressive (Incl. Concept)" if not is_dist else None)
        ax.scatter(sym_chg, y + 0.16, marker="v", s=46, facecolor=GOLD, edgecolor="#78350F", linewidth=0.7, zorder=6, label="v2 Symmetric Slowdown" if not is_dist else None)
        ax.scatter(flo_chg, y - 0.16, marker="X", s=54, facecolor=CRIMSON, edgecolor="white", linewidth=0.5, zorder=6, label="FLO Dec 2025 Middle (2031-32 Dist / 2030-31 Sch)" if not is_dist else None)

        ax.set_yticks(y)
        ax.set_yticklabels([str(n) for n in df_sub["canonical_school_name"]], fontweight="bold" if is_dist else "normal")
        for i, (_, r) in enumerate(df_sub.iterrows()):
            net = float(r["total_change_2026_to_2031_v2"])
            right_edge = max(float(pos_left[i]), float(v2_chg[i]), float(agg_chg[i]), float(flo_chg[i]), 0.0)
            ax.text(
                right_edge + (12 if is_dist else 5),
                i,
                f"v2 Base net: {net:+.1f} ({int(round(float(r['prelim_2026_27']))):,} → {float(r['v2_base_2031_32']):,.0f})",
                va="center",
                ha="left",
                fontsize=7.8,
                fontweight="bold" if is_dist or str(r["canonical_school_name"]) in ("Deer Creek", "Alberta Rider", "Art Rutkin") else "normal",
                color=CRIMSON if str(r["canonical_school_name"]) == "Alberta Rider" else "#0F172A",
            )
        _despine(ax)

    _draw_diverging(ax_d, pd.DataFrame([dist_row]), is_dist=True)
    ax_d.set_xlim(-500, 620)
    ax_d.set_title("A. District Neighborhood K-5 Summary (2026-27 Prelim → 2031-32 Net Change)", loc="left", fontsize=10.5)

    _draw_diverging(ax_s, sch_df, is_dist=False)
    ax_s.set_xlim(-110, 290)
    ax_s.set_xlabel("2026-27 Prelim to 2031-32 Net Enrollment Change (K-5 Students)")
    ax_s.set_title("B. Elementary School 4-Component Source Decomposition & Variant Comparison", loc="left", fontsize=10.5)
    for lbl in ax_s.get_yticklabels():
        if lbl.get_text() == "Alberta Rider":
            lbl.set_color(CRIMSON)
            lbl.set_fontweight("bold")

    ax_s.legend(
        loc="lower right",
        ncol=2,
        fontsize=7.8,
        frameon=True,
        framealpha=0.95,
        edgecolor="#CBD5E1",
    )
    fig.suptitle(
        "v2 Enrollment Source Decomposition (2026-27 to 2031-32): Aging, Births, GPR Migration & Incremental Housing",
        y=0.965,
    )
    fig.text(
        0.01,
        0.012,
        "Exact identity: Cohort Aging + Birth Trend + Baseline GPR Migration + Incremental Housing Yield = v2 Base Net Change (max error = 0.0). Note FLO Dec 2025 prints school detail only through 2030-31.",
        fontsize=7.9,
        color=SLATE,
    )
    return _save_fig(fig, figures_dir / "10_v2_source_decomposition_2031_32.png")


def plot_v2_housing_adjusted_capacity_stress_test(
    processed_dir: Path = PROCESSED_DIR,
    figures_dir: Path = FIGURES_DIR,
) -> Path:
    """Figure 11: Multi-panel v2 capacity utilization stress test across Regimes A, B1, and B2."""
    _apply_clean_style()
    st = pd.read_parquet(processed_dir / "v2_capacity_stress_test.parquet")
    u = st[st["record_type"] == "utilization"].copy()

    panels_schools = [
        "Deer Creek",
        "Art Rutkin",
        "Edward Byrom",
        "Tualatin",
        "Charles F. Tigard",
        "Mary Woodward",
        "Alberta Rider",
    ]
    yrs = list(range(2026, 2032))

    fig, axes = plt.subplots(2, 4, figsize=(17.2, 9.8), sharex=True)
    fig.subplots_adjust(hspace=0.36, wspace=0.22, top=0.81, bottom=0.08)

    legend_handles: list = []
    for idx, school in enumerate(panels_schools):
        ax = axes.flat[idx]
        s_df = u[u["canonical_school_name"] == school]
        cap = int(s_df["closure_functional_capacity"].iloc[0])

        def _series(reg: str, var: str) -> pd.DataFrame:
            return s_df[(s_df["regime"] == reg) & (s_df["variant"] == var)].sort_values("fall_year")

        a_v1 = _series("Regime_A_Status_Quo", "v1_Base")
        a_v2 = _series("Regime_A_Status_Quo", "v2_Base")
        b1_v2 = _series("Regime_B1_Direct_Implied_34_66", "v2_Base")
        b1_agg = _series("Regime_B1_Direct_Implied_34_66", "v2_Aggressive")
        b1_p90 = _series("Regime_B1_Direct_Implied_34_66", "v2_Base_p90")
        b2_v1 = _series("Regime_B2_Full_Cascade", "v1_Base")
        b2_v2 = _series("Regime_B2_Full_Cascade", "v2_Base")
        b2_agg = _series("Regime_B2_Full_Cascade", "v2_Aggressive")
        b2_p90 = _series("Regime_B2_Full_Cascade", "v2_Base_p90")

        if school == "Alberta Rider":
            a_agg = _series("Regime_A_Status_Quo", "v2_Aggressive")
            a_p90 = _series("Regime_A_Status_Quo", "v2_Base_p90")
            ax.plot(a_v1["fall_year"], a_v1["utilization_closure_pct"], color=SLATE, linestyle=":", linewidth=1.8, marker="o", markersize=3.5)
            ax.plot(a_v2["fall_year"], a_v2["utilization_closure_pct"], color=TEAL, linestyle="-", linewidth=2.2, marker="o", markersize=3.8)
            ax.plot(a_agg["fall_year"], a_agg["utilization_closure_pct"], color=PURPLE, linestyle="--", linewidth=1.8)
            ax.plot(a_p90["fall_year"], a_p90["utilization_closure_pct"], color=CRIMSON, linestyle="-.", linewidth=1.5)
            ax.fill_between(a_v2["fall_year"], a_v2["utilization_closure_pct"], a_p90["utilization_closure_pct"], color=TEAL, alpha=0.14)
            v2_31 = float(a_v2.loc[a_v2["fall_year"] == 2031, "utilization_closure_pct"].iloc[0])
            agg_31 = float(a_agg.loc[a_agg["fall_year"] == 2031, "utilization_closure_pct"].iloc[0])
            p90_31 = float(a_p90.loc[a_p90["fall_year"] == 2031, "utilization_closure_pct"].iloc[0])
            badge = f"Status Quo 31-32:\nv1/v2 Base: {v2_31:.1f}%\nv2 Agg: {agg_31:.1f}% | p90: {p90_31:.1f}%"
            ax.set_ylim(35, 115)
        else:
            l_a1, = ax.plot(a_v1["fall_year"], a_v1["utilization_closure_pct"], color="#94A3B8", linestyle=":", linewidth=1.6, label="Regime A (Status Quo): v1 Base")
            l_a2, = ax.plot(a_v2["fall_year"], a_v2["utilization_closure_pct"], color=TEAL, linestyle="--", linewidth=1.8, marker="o", markersize=3.3, label="Regime A (Status Quo): v2 Base")
            l_b1, = ax.plot(b1_v2["fall_year"], b1_v2["utilization_closure_pct"], color=ORANGE, linestyle="-", linewidth=2.0, marker="s", markersize=3.5, label="Regime B1 (Direct 34/66): v2 Base")
            l_b2_v1, = ax.plot(b2_v1["fall_year"], b2_v1["utilization_closure_pct"], color=SLATE, linestyle=":", linewidth=1.5, label="Regime B2 (Cascade): v1 Base")
            l_b2, = ax.plot(b2_v2["fall_year"], b2_v2["utilization_closure_pct"], color=NAVY, linestyle="-", linewidth=2.3, marker="^", markersize=4.0, label="Regime B2 (Cascade): v2 Base")

            if school == "Deer Creek":
                l_agg, = ax.plot(b1_agg["fall_year"], b1_agg["utilization_closure_pct"], color=PURPLE, linestyle="--", linewidth=1.8, label="v2 Aggressive (B1 at DC / B2 elsewhere)")
                l_p90, = ax.plot(b1_p90["fall_year"], b1_p90["utilization_closure_pct"], color=CRIMSON, linestyle="-.", linewidth=1.5, label="v2 Base p90 (B1 at DC / B2 elsewhere)")
                ax.plot(b2_agg["fall_year"], b2_agg["utilization_closure_pct"], color=PURPLE, linestyle="--", linewidth=1.3, alpha=0.75)
                ax.fill_between(b1_v2["fall_year"], b1_v2["utilization_closure_pct"], b1_p90["utilization_closure_pct"], color=ORANGE, alpha=0.14)
                a31 = float(a_v2.loc[a_v2["fall_year"] == 2031, "utilization_closure_pct"].iloc[0])
                b131 = float(b1_v2.loc[b1_v2["fall_year"] == 2031, "utilization_closure_pct"].iloc[0])
                b231 = float(b2_v2.loc[b2_v2["fall_year"] == 2031, "utilization_closure_pct"].iloc[0])
                badge = f"31-32 v2 Base:\nA: {a31:.1f}% | B1: {b131:.1f}%\nB2: {b231:.1f}% (B1 Agg {float(b1_agg.loc[b1_agg['fall_year']==2031, 'utilization_closure_pct'].iloc[0]):.1f}%)"
                ax.set_ylim(38, 150)
                legend_handles = [l_a1, l_a2, l_b1, l_b2_v1, l_b2, l_agg, l_p90]
            else:
                ax.plot(b2_agg["fall_year"], b2_agg["utilization_closure_pct"], color=PURPLE, linestyle="--", linewidth=1.8)
                ax.plot(b2_p90["fall_year"], b2_p90["utilization_closure_pct"], color=CRIMSON, linestyle="-.", linewidth=1.5)
                ax.fill_between(b2_v2["fall_year"], b2_v2["utilization_closure_pct"], b2_p90["utilization_closure_pct"], color=NAVY, alpha=0.12)
                b2_pk = float(b2_v2["utilization_closure_pct"].max())
                b2_31 = float(b2_v2.loc[b2_v2["fall_year"] == 2031, "utilization_closure_pct"].iloc[0])
                p90_pk = float(b2_p90["utilization_closure_pct"].max())
                agg_pk = float(b2_agg["utilization_closure_pct"].max())
                prefix = "B1=B2" if school == "Art Rutkin" else "B2"
                badge = f"{prefix} v2 Base: {b2_31:.1f}% (pk {b2_pk:.1f}%)\n{prefix} Agg pk: {agg_pk:.1f}% | p90 pk: {p90_pk:.1f}%"
                ax.set_ylim(35, 115)

        l_85 = ax.axhline(85, color=GOLD, linestyle="--", linewidth=1.0, label="85% Pressure")
        l_95 = ax.axhline(95, color=ORANGE, linestyle=":", linewidth=1.1, label="95% Crowding")
        l_100 = ax.axhline(100, color=CRIMSON, linestyle="-", linewidth=1.1, alpha=0.85, label="100% Cap")
        if idx == 0:
            legend_handles.extend([l_85, l_95, l_100])

        ax.text(
            0.03,
            0.04,
            badge,
            transform=ax.transAxes,
            fontsize=7.1,
            fontweight="bold",
            color="#0F172A",
            bbox={"boxstyle": "round,pad=0.22", "facecolor": "white", "alpha": 0.92, "edgecolor": "#CBD5E1"},
        )
        ax.set_title(f"{school} (Cap = {cap})", fontsize=10, color=CRIMSON if school == "Alberta Rider" else "#111827")
        ax.set_ylabel("Utilization (%)")
        ax.set_xticks(yrs)
        ax.set_xticklabels([f"{y}-{str(y+1)[-2:]}" for y in yrs], rotation=25, ha="right")
        _despine(ax)

    # --- Panel 8: B2 Full Cascade (Pinned KT) vs B2 Proportional Sensitivity (Deer Creek & Tualatin) ---
    ax8 = axes.flat[7]
    for school, col, ls_pin, ls_prop in [
        ("Deer Creek", NAVY, "-", "--"),
        ("Tualatin", ORANGE, "-", "--"),
    ]:
        pin = u[(u["canonical_school_name"] == school) & (u["regime"] == "Regime_B2_Full_Cascade") & (u["variant"] == "v2_Base")].sort_values("fall_year")
        prop = u[(u["canonical_school_name"] == school) & (u["regime"] == "Regime_B2_Proportional_Sens") & (u["variant"] == "v2_Base")].sort_values("fall_year")
        ax8.plot(pin["fall_year"], pin["utilization_closure_pct"], color=col, linestyle=ls_pin, linewidth=2.2, marker="^", markersize=4.0, label=f"{school}: B2 Spatial Pin")
        ax8.plot(prop["fall_year"], prop["utilization_closure_pct"], color=col, linestyle=ls_prop, linewidth=1.8, marker="o", markersize=3.5, alpha=0.85, label=f"{school}: B2 Prop. Sens")

    ax8.axhline(85, color=GOLD, linestyle="--", linewidth=1.0)
    ax8.axhline(95, color=ORANGE, linestyle=":", linewidth=1.1)
    ax8.axhline(100, color=CRIMSON, linestyle="-", linewidth=1.1, alpha=0.85)
    dc_pin31 = float(u[(u["canonical_school_name"] == "Deer Creek") & (u["regime"] == "Regime_B2_Full_Cascade") & (u["variant"] == "v2_Base") & (u["fall_year"] == 2031)]["utilization_closure_pct"].iloc[0])
    dc_prp31 = float(u[(u["canonical_school_name"] == "Deer Creek") & (u["regime"] == "Regime_B2_Proportional_Sens") & (u["variant"] == "v2_Base") & (u["fall_year"] == 2031)]["utilization_closure_pct"].iloc[0])
    tu_pin31 = float(u[(u["canonical_school_name"] == "Tualatin") & (u["regime"] == "Regime_B2_Full_Cascade") & (u["variant"] == "v2_Base") & (u["fall_year"] == 2031)]["utilization_closure_pct"].iloc[0])
    tu_prp31 = float(u[(u["canonical_school_name"] == "Tualatin") & (u["regime"] == "Regime_B2_Proportional_Sens") & (u["variant"] == "v2_Base") & (u["fall_year"] == 2031)]["utilization_closure_pct"].iloc[0])
    ax8.text(
        0.03,
        0.04,
        f"Pinned KT: DC {dc_pin31:.1f}% / Tualatin {tu_pin31:.1f}%\nNaive Prop: DC {dc_prp31:.1f}% / Tualatin {tu_prp31:.1f}%",
        transform=ax8.transAxes,
        fontsize=7.1,
        fontweight="bold",
        color="#0F172A",
        bbox={"boxstyle": "round,pad=0.22", "facecolor": "white", "alpha": 0.92, "edgecolor": "#CBD5E1"},
    )
    ax8.set_title("B2 Sensitivity: Spatial Pin vs. Proportional", fontsize=10)
    ax8.set_ylim(38, 128)
    ax8.set_ylabel("Utilization (%)")
    ax8.set_xticks(yrs)
    ax8.set_xticklabels([f"{y}-{str(y+1)[-2:]}" for y in yrs], rotation=25, ha="right")
    ax8.legend(loc="upper left", fontsize=6.9, frameon=True, framealpha=0.94, edgecolor="#CBD5E1")
    _despine(ax8)

    fig.suptitle(
        "v2 Housing-Adjusted Capacity Stress-Test (2026-27 to 2031-32): Regimes A, B1 (34/66) & B2 Cascade",
        y=0.965,
    )
    fig.legend(
        handles=legend_handles,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.932),
        ncol=5,
        fontsize=8.0,
        frameon=True,
        framealpha=0.95,
        edgecolor="#CBD5E1",
    )
    fig.text(
        0.01,
        0.012,
        "Closure Functional Capacities used throughout. In Regime B2 Spatial Pin, west King City (Kingston Terrace) pipeline stays in Deer Creek; naive proportional allocation shifts ~67 KT students to Tualatin.",
        fontsize=7.9,
        color=SLATE,
    )
    return _save_fig(fig, figures_dir / "11_v2_housing_adjusted_capacity_stress_test.png")


def generate_v2_figures(
    processed_dir: Path = PROCESSED_DIR,
    raw_dir: Path = RAW_DIR,
    figures_dir: Path = FIGURES_DIR,
) -> list[Path]:
    """Generate all 5 Milestone 2 (v2) 300-DPI PNG figures strictly from processed datasets."""
    return [
        plot_attendance_boundaries_and_acs_aging(
            processed_dir=processed_dir, raw_dir=raw_dir, figures_dir=figures_dir
        ),
        plot_housing_turnover_and_prices_by_school(
            processed_dir=processed_dir, figures_dir=figures_dir
        ),
        plot_approved_housing_pipeline_and_sgr_yield(
            processed_dir=processed_dir, figures_dir=figures_dir
        ),
        plot_v2_source_decomposition_2031_32(
            processed_dir=processed_dir, figures_dir=figures_dir
        ),
        plot_v2_housing_adjusted_capacity_stress_test(
            processed_dir=processed_dir, figures_dir=figures_dir
        ),
    ]


if __name__ == "__main__":
    paths = generate_v2_figures()
    for p in paths:
        print(f"Generated {p} ({p.stat().st_size:,} bytes)")
