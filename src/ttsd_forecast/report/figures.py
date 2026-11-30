from __future__ import annotations

import json
import os
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import numpy as np
import pandas as pd

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, FIGURES_DIR, PROCESSED_DIR

# Clean publication palette (colorblind-safe)
NAVY = "#1B365D"
TEAL = "#008080"
ORANGE = "#D95F02"
CRIMSON = "#B22222"
SLATE = "#5C6B73"
GOLD = "#D49B00"
PURPLE = "#6A3D9A"
LIGHT_GRAY = "#E5E7EB"
PRELIM_BG = "#FFF8E7"


def _apply_clean_style() -> None:
    """Configure clean typography and spines for all Milestone 1 figures."""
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
            "legend.fontsize": 8.5,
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


def plot_district_k5_and_births(
    processed_dir: Path = PROCESSED_DIR,
    figures_dir: Path = FIGURES_DIR,
) -> Path:
    """Figure 1: Historical ODE K-5 vs Prelim 2026-27 & TTSD/OHA Births (2010-2025)."""
    _apply_clean_style()
    rec = pd.read_parquet(processed_dir / "district_k5_reconciliation.parquet").sort_values("fall_year")
    prelim = pd.read_parquet(processed_dir / "prelim_2026_27_enrollment.parquet")
    oha = pd.read_parquet(processed_dir / "oha_births.parquet")
    pbc = pd.read_parquet(processed_dir / "psu_births_and_capture.parquet")
    fc = json.loads((processed_dir / "closure_factcheck_results.json").read_text(encoding="utf-8"))

    prelim_11 = float(prelim.loc[prelim["school_category"] == "neighborhood_elem", "enrollment"].sum())
    prelim_p6_row = prelim[
        (prelim["school_category"] == "district_grade_group_total") & (prelim["grade"] == "K5_TOTAL")
    ]
    prelim_p6 = float(prelim_p6_row["enrollment"].iloc[0])

    rec = rec.copy()
    rec["non_neighborhood_k5"] = rec["charter_k5"] + rec["virtual_k5"] + rec["other_k5"]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(13, 8.8), gridspec_kw={"height_ratios": [1.05, 1.0]})
    fig.subplots_adjust(hspace=0.38)

    # --- Panel A: Historical ODE K-5 + Prelim 2026-27 ---
    years = rec["fall_year"].to_numpy(dtype=int)
    nb_vals = rec["neighborhood_11_sum"].to_numpy(dtype=float)
    non_nb_vals = rec["non_neighborhood_k5"].to_numpy(dtype=float)
    tot_vals = rec["ode_district_k5_total"].to_numpy(dtype=float)

    ax1.bar(years, nb_vals, width=0.68, color=NAVY, alpha=0.88, label="Neighborhood 11 Schools (Audited ODE)")
    ax1.bar(
        years,
        non_nb_vals,
        bottom=nb_vals,
        width=0.68,
        color=ORANGE,
        alpha=0.88,
        label="MITCH Charter + Virtual (TTVA) + Other (Audited ODE)",
    )
    ax1.plot(years, tot_vals, color="#111827", marker="o", markersize=4, linewidth=1.3, label="ODE District K-5 Total")

    # Visual separator & 2026-27 preliminary marker
    ax1.axvspan(2025.5, 2026.6, color=PRELIM_BG, alpha=0.9, zorder=0)
    ax1.axvline(2025.5, color=GOLD, linestyle="--", linewidth=1.3)
    ax1.bar(
        [2026],
        [prelim_11],
        width=0.68,
        facecolor="white",
        edgecolor=CRIMSON,
        hatch="///",
        linewidth=1.8,
        label=f"2026-27 Prelim 11-School Sum ({int(prelim_11):,}; non-nbhd unpub.)",
        zorder=3,
    )
    ax1.scatter([2026], [prelim_p6], marker="D", s=45, color=CRIMSON, zorder=5, label=f"2026-27 Closure p.6 Chart Elem ({int(prelim_p6):,})")

    # Key annotations on Panel A
    peak_idx = int(np.argmax(tot_vals))
    ax1.annotate(
        f"Peak: {int(tot_vals[peak_idx]):,}\n({int(nb_vals[peak_idx]):,} Nbhd)",
        xy=(years[peak_idx], tot_vals[peak_idx]),
        xytext=(years[peak_idx] + 0.55, tot_vals[peak_idx] + 620),
        arrowprops={"arrowstyle": "->", "color": SLATE, "lw": 0.9},
        fontsize=8.2,
        fontweight="bold",
        color="#111827",
    )
    idx_2021 = int(np.where(years == 2021)[0][0])
    v_2021 = float(rec.loc[rec["fall_year"] == 2021, "virtual_k5"].iloc[0])
    c_2021 = float(rec.loc[rec["fall_year"] == 2021, "charter_k5"].iloc[0])
    ax1.annotate(
        f"2021-22 TTVA Spike\n(Virtual {int(v_2021)} + Charter {int(c_2021)})",
        xy=(2021, tot_vals[idx_2021]),
        xytext=(2017.2, tot_vals[idx_2021] + 950),
        arrowprops={"arrowstyle": "->", "color": ORANGE, "lw": 0.9},
        fontsize=8.0,
        color="#8B3A00",
    )
    ax1.annotate(
        f"2025-26 ODE:\n{int(tot_vals[-1]):,} ({int(nb_vals[-1]):,} Nbhd)",
        xy=(2025, tot_vals[-1]),
        xytext=(2022.1, tot_vals[-1] + 820),
        arrowprops={"arrowstyle": "->", "color": NAVY, "lw": 0.9},
        fontsize=8.0,
        color=NAVY,
    )
    ax1.annotate(
        f"2026-27 Prelim:\n{int(prelim_11):,}",
        xy=(2026, prelim_11),
        xytext=(2025.65, prelim_11 + 650),
        arrowprops={"arrowstyle": "->", "color": CRIMSON, "lw": 0.9},
        fontsize=8.2,
        fontweight="bold",
        color=CRIMSON,
    )

    ax1.set_title("A. Tigard-Tualatin K-5 Enrollment: Audited ODE (2009-10 to 2025-26) vs. Preliminary District Report (2026-27)")
    ax1.set_ylabel("Fall Headcount (Students)")
    ax1.set_xticks(list(range(2009, 2027)))
    ax1.set_xticklabels([f"{y}-{str(y+1)[-2:]}" for y in range(2009, 2027)], rotation=35, ha="right")
    ax1.set_ylim(0, max(tot_vals) * 1.25)
    ax1.yaxis.set_major_formatter(mtick.StrMethodFormatter("{x:,.0f}"))
    ax1.legend(loc="lower left", ncol=2, frameon=True, framealpha=0.94, edgecolor="#DDDDDD")
    _despine(ax1)

    # --- Panel B: Births (OHA Washington County vs TTSD Geocoded & Closure p.5 Smoothing) ---
    wash = oha[(oha["geo_code"] == "Washington") & (oha["year"].between(2010, 2025))].sort_values("year")
    ab = pbc[(pbc["record_type"] == "annual_births") & (pbc["period_year"].between(2010, 2020))].drop_duplicates("period_year").sort_values("period_year")
    kc = pbc[(pbc["record_type"] == "k_cohort_births_and_capture") & (pbc["vintage_year"] == "2025-26") & (pbc["metric"] == "ttsd_births_k_cohort") & (~pbc["is_forecast"])].sort_values("period_year")

    # Extract Closure Report p.5 chart points from closure_factcheck_results.json
    b02 = next(c for c in fc["claims_audit"] if c["claim_id"] == "birth_02_washco_live_births_chart")
    c21 = float(b02["computed_values"]["chart_2021_approx"])
    c24 = float(b02["computed_values"]["chart_2024_approx"])
    c25 = float(b02["computed_values"]["chart_2025_est_approx"])

    l1 = ax2.plot(
        wash["year"],
        wash["births"],
        color=NAVY,
        linewidth=2.3,
        marker="o",
        markersize=5,
        label="OHA Audited Washington County Births (Left Axis)",
    )
    l2 = ax2.plot(
        [2021, 2024, 2025],
        [c21, c24, c25],
        color=CRIMSON,
        linestyle="--",
        marker="x",
        markersize=7,
        linewidth=1.7,
        label="Closure Report p.5 Visual Trend (Omitted 2021 Bounce; Left Axis)",
    )

    wash_2021 = int(wash.loc[wash["year"] == 2021, "births"].iloc[0])
    wash_2024 = int(wash.loc[wash["year"] == 2024, "births"].iloc[0])
    wash_2025 = int(wash.loc[wash["year"] == 2025, "births"].iloc[0])
    ax2.annotate(
        f"2021 OHA Bounce: {wash_2021:,}\n(+{wash_2021 - int(c21):,} vs p.5 chart)",
        xy=(2021, wash_2021),
        xytext=(2018.3, wash_2021 + 290),
        arrowprops={"arrowstyle": "->", "color": NAVY, "lw": 0.9},
        fontsize=8.2,
        fontweight="bold",
        color=NAVY,
    )
    ax2.annotate(
        f"2024-25 OHA Plateau: {wash_2024:,} / {wash_2025:,}\n(+{wash_2025 - int(c25):,} above p.5 ~{c25/1000:.2f}k Est.)",
        xy=(2025, wash_2025),
        xytext=(2021.3, 6480),
        arrowprops={"arrowstyle": "->", "color": CRIMSON, "lw": 0.9},
        fontsize=8.0,
        color=CRIMSON,
    )

    ax2_r = ax2.twinx()
    l3 = ax2_r.plot(
        ab["period_year"],
        ab["value"],
        color=TEAL,
        linewidth=2.0,
        marker="s",
        markersize=4.5,
        label="TTSD-Geocoded Calendar Births (PSU/FLO, 2010-20; Right Axis)",
    )
    l4 = ax2_r.plot(
        kc["period_year"],
        kc["value"],
        color=GOLD,
        linewidth=2.0,
        linestyle="-.",
        marker="^",
        markersize=5,
        label="TTSD Sept-Aug K-Cohort Births (FLO Dec 2025, 2013-24; Right Axis)",
    )

    peak_kc = kc.loc[kc["period_year"] == 2013, "value"].iloc[0]
    trough_kc = kc.loc[kc["period_year"] == 2022, "value"].iloc[0]
    reb_kc = kc.loc[kc["period_year"] == 2024, "value"].iloc[0]
    ax2_r.annotate(
        f"TTSD Cohort Peak {int(peak_kc):,} (2013-14)\n-> Trough {int(trough_kc)} (2022-23)",
        xy=(2022, trough_kc),
        xytext=(2015.0, 805),
        arrowprops={"arrowstyle": "->", "color": GOLD, "lw": 0.9},
        fontsize=8.0,
        color="#8C6200",
    )
    ax2_r.annotate(
        f"Prelim {int(reb_kc)} (2024-25)",
        xy=(2024, reb_kc),
        xytext=(2022.1, 955),
        arrowprops={"arrowstyle": "->", "color": GOLD, "lw": 0.9},
        fontsize=8.0,
        fontweight="bold",
        color="#8C6200",
    )

    ax2.set_title("B. Regional vs. District Births (2010-2025): OHA Washington County vs. TTSD-Geocoded & Closure p.5 Trend")
    ax2.set_ylabel("Washington County Births (OHA)", color=NAVY)
    ax2_r.set_ylabel("TTSD Resident Births (Geocoded)", color=TEAL)
    ax2.set_xticks(list(range(2010, 2026)))
    ax2.set_ylim(5300, 7650)
    ax2_r.set_ylim(770, 1250)
    ax2.yaxis.set_major_formatter(mtick.StrMethodFormatter("{x:,.0f}"))
    ax2_r.yaxis.set_major_formatter(mtick.StrMethodFormatter("{x:,.0f}"))
    ax2.spines["top"].set_visible(False)
    ax2_r.spines["top"].set_visible(False)

    lines = l1 + l2 + l3 + l4
    labels = [ln.get_label() for ln in lines]
    ax2.legend(lines, labels, loc="upper right", fontsize=7.8, frameon=True, framealpha=0.94, edgecolor="#DDDDDD")

    fig.text(
        0.01,
        0.005,
        "Sources: ODE Fall Membership (2009-10..2025-26 audited), OHA Vital Statistics, PSU PRC / FLO Analytics reports, Nov 2026 Closure Report (pp. 5, 8, 35).",
        fontsize=7.8,
        color=SLATE,
    )
    return _save_fig(fig, figures_dir / "01_district_k5_and_births.png")


def plot_art_rutkin_superzone_decomposition(
    processed_dir: Path = PROCESSED_DIR,
    figures_dir: Path = FIGURES_DIR,
) -> Path:
    """Figure 2: West-Side Super-Zone trajectories (2014-26) + Alberta Rider drop decomposition."""
    _apply_clean_style()
    oe = pd.read_parquet(processed_dir / "observed_enrollment.parquet")
    sz = pd.read_parquet(processed_dir / "super_zones.parquet")
    pre = pd.read_parquet(processed_dir / "prelim_2026_27_enrollment.parquet")
    fc = json.loads((processed_dir / "closure_factcheck_results.json").read_text(encoding="utf-8"))

    west_schools = ["Alberta Rider", "Art Rutkin", "Deer Creek", "Mary Woodward"]
    obs_west = (
        oe[(oe["canonical_school_name"].isin(west_schools)) & (oe["grade"] == "K5_TOTAL") & (oe["fall_year"] >= 2014)]
        .pivot(index="fall_year", columns="canonical_school_name", values="enrollment")
        .sort_index()
    )
    pre_west = (
        pre[(pre["canonical_school_name"].isin(west_schools)) & (pre["school_category"] == "neighborhood_elem")]
        .set_index("canonical_school_name")["enrollment"]
        .astype(float)
    )
    sz_west = (
        sz[(sz["super_zone_id"] == "west_side_super_zone") & (sz["grade"] == "K5_TOTAL") & (sz["fall_year"] >= 2014)]
        .set_index("fall_year")["enrollment"]
        .sort_index()
    )
    sz_west_2026 = float(pre_west.sum())

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 6.4), gridspec_kw={"width_ratios": [1.45, 1.05]})
    fig.subplots_adjust(wspace=0.25)

    # --- Panel A: Trajectories 2014-15 .. 2026-27 ---
    yrs_aud = sz_west.index.to_numpy(dtype=int)
    ax1.plot(
        yrs_aud,
        sz_west.to_numpy(dtype=float),
        color=NAVY,
        linewidth=2.8,
        marker="o",
        markersize=5,
        label="West-Side Super-Zone (4-School Sum, Audited ODE)",
    )
    ax1.plot(
        [2025, 2026],
        [float(sz_west.loc[2025]), sz_west_2026],
        color=NAVY,
        linewidth=2.0,
        linestyle=":",
    )
    ax1.scatter(
        [2026],
        [sz_west_2026],
        color="white",
        edgecolor=NAVY,
        marker="D",
        s=55,
        linewidth=1.8,
        zorder=5,
        label=f"West-Side Super-Zone Prelim 2026-27 ({int(sz_west_2026):,})",
    )

    school_styles = {
        "Alberta Rider": (CRIMSON, "-", "o"),
        "Art Rutkin": (TEAL, "-", "s"),
        "Deer Creek": (ORANGE, "-", "^"),
        "Mary Woodward": (PURPLE, "-", "v"),
    }
    for s, (col, ls, mk) in school_styles.items():
        ser = obs_west[s].dropna()
        ax1.plot(ser.index, ser.to_numpy(dtype=float), color=col, linestyle=ls, marker=mk, markersize=4.5, linewidth=1.9, label=s)
        p26 = float(pre_west.loc[s])
        ax1.plot([2025, 2026], [float(ser.loc[2025]), p26], color=col, linestyle=":", linewidth=1.5)
        ax1.scatter([2026], [p26], color="white", edgecolor=col, marker="D", s=45, linewidth=1.6, zorder=5)

    ax1.axvspan(2025.5, 2026.5, color=PRELIM_BG, alpha=0.9, zorder=0)
    ax1.axvline(2025.5, color=GOLD, linestyle="--", linewidth=1.1)
    ax1.axvline(2023.0, color=SLATE, linestyle="--", linewidth=1.0, alpha=0.8)
    ax1.axvline(2025.0, color=SLATE, linestyle="-.", linewidth=1.0, alpha=0.8)

    ax1.text(2023.08, 1780, "2023-24:\nArt Rutkin\nOpens (109)", fontsize=7.8, color=SLATE, va="top")
    ax1.text(2024.92, 1020, "2025-26:\nMW & DC -> AR\nRedraw", fontsize=7.8, color=SLATE, ha="right", va="bottom")

    ax1.annotate(f"1,693", xy=(2019, float(sz_west.loc[2019])), xytext=(2018.4, 1745), fontsize=8, fontweight="bold", color=NAVY)
    ax1.annotate(f"1,390", xy=(2025, float(sz_west.loc[2025])), xytext=(2024.4, 1445), fontsize=8, fontweight="bold", color=NAVY)
    ax1.annotate(f"1,326*", xy=(2026, sz_west_2026), xytext=(2025.75, sz_west_2026 + 50), fontsize=8, fontweight="bold", color=NAVY)

    ax1.set_title("A. West-Side Schools vs. Boundary-Consistent Super-Zone")
    ax1.set_ylabel("Fall K-5 Enrollment")
    ax1.set_xticks(list(range(2014, 2027)))
    ax1.set_xticklabels([f"{y}-{str(y+1)[-2:]}" for y in range(2014, 2027)], rotation=35, ha="right")
    ax1.set_ylim(0, 1920)
    ax1.yaxis.set_major_formatter(mtick.StrMethodFormatter("{x:,.0f}"))
    ax1.legend(loc="lower left", fontsize=7.8, frameon=True, framealpha=0.94, edgecolor="#DDDDDD")
    _despine(ax1)

    # --- Panel B: Alberta Rider Waterfall 2019-20 -> 2025-26 (plus 2026-27 Prelim) ---
    p25 = fc["alberta_rider_organic_vs_split"]["period_2019_20_to_2025_26_audited"]
    p26 = fc["alberta_rider_organic_vs_split"]["period_2019_20_to_2026_27_prelim"]
    sub25 = p25["organic_subcomponents"]

    start_19 = float(p25["alberta_rider_start"])
    d_pre = float(sub25["pre_split_2019_20_to_2022_23"])
    d_split = -float(p25["split_2023_art_rutkin_opening_students"])
    d_pair = float(sub25["split_year_pair_net_2022_23_to_2023_24"])
    d_post = float(sub25["post_split_2023_24_to_end"])
    end_25 = float(p25["alberta_rider_end"])
    end_26 = float(p26["alberta_rider_end"])
    d_26 = end_26 - end_25

    labels = [
        "2019-20\nAudited",
        "Pre-Split\nOrganic\n(19->22)",
        "Art Rutkin\nSplit\n(2023-24)",
        "Split-Yr\nPair Net\n(22->23)",
        "Post-Split\nOrganic\n(23->25)",
        "2025-26\nAudited",
        "2026-27\nPrelim\nDrop",
        "2026-27\nPrelim",
    ]
    x = np.arange(len(labels))

    b_pre = start_19 + d_pre
    b_split = b_pre + d_split
    b_pair = b_split + d_pair
    b_post = b_pair + d_post  # equals end_25

    bottoms = [0.0, b_pre, b_split, b_pair, b_post, 0.0, end_26, 0.0]
    heights = [start_19, abs(d_pre), abs(d_split), abs(d_pair), abs(d_post), end_25, abs(d_26), end_26]
    colors = [NAVY, ORANGE, TEAL, ORANGE, ORANGE, NAVY, CRIMSON, "white"]
    edgecolors = [NAVY, ORANGE, TEAL, ORANGE, ORANGE, NAVY, CRIMSON, CRIMSON]
    hatches = ["", "", "", "", "", "", "///", "///"]

    for i in range(len(labels)):
        ax2.bar(
            x[i],
            heights[i],
            bottom=bottoms[i],
            width=0.62,
            color=colors[i],
            edgecolor=edgecolors[i],
            hatch=hatches[i],
            linewidth=1.5,
            zorder=3,
        )

    # Connector lines
    tops_after = [start_19, b_pre, b_split, b_pair, b_post, end_25, end_26]
    for i in range(len(tops_after)):
        ax2.plot([x[i] + 0.31, x[i + 1] - 0.31], [tops_after[i], tops_after[i]], color=SLATE, linestyle=":", linewidth=1.0)

    # Value labels
    val_texts = [
        (0, start_19 + 12, f"{int(start_19)}", NAVY),
        (1, start_19 + 12, f"{int(d_pre)}", ORANGE),
        (2, b_pre + 12, f"{int(d_split)}\n({p25['split_share_of_raw_drop_pct']:.1f}%)", TEAL),
        (3, b_split + 12, f"{int(d_pair)}", ORANGE),
        (4, b_pair + 12, f"{int(d_post)}", ORANGE),
        (5, end_25 + 12, f"{int(end_25)}", NAVY),
        (6, end_25 + 12, f"{int(d_26)}", CRIMSON),
        (7, end_26 + 12, f"{int(end_26)}*", CRIMSON),
    ]
    for xi, yi, txt, col in val_texts:
        ax2.text(xi, yi, txt, ha="center", va="bottom", fontsize=8.0, fontweight="bold", color=col)

    # Callout box summarizing 2019->2025 split vs organic
    ax2.text(
        0.52,
        0.95,
        (
            f"2019-20 -> 2025-26 Drop: {int(p25['raw_change'])} ({p25['raw_pct_change']:.1f}%)\n"
            f"  • Art Rutkin Split: {int(p25['split_2023_art_rutkin_opening_students'])} ({p25['split_share_of_raw_drop_pct']:.1f}%)\n"
            f"  • Constant-Boundary Organic: {int(p25['organic_change_ex_split'])} ({p25['organic_share_of_raw_drop_pct']:.1f}%)\n"
            f"    ({p25['organic_pct_of_2019_20_baseline']:.1f}% vs. Super-Zone {p25['benchmarks']['west_side_super_zone_pct_change']:.1f}%)"
        ),
        transform=ax2.transAxes,
        va="top",
        ha="center",
        fontsize=8.0,
        bbox={"boxstyle": "round,pad=0.4", "facecolor": "#F8FAFC", "edgecolor": "#CBD5E1"},
    )

    ax2.set_title("B. Alberta Rider Drop: Split vs. Organic Decline")
    ax2.set_ylabel("K-5 Headcount")
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, fontsize=7.8)
    ax2.set_ylim(0, 695)
    _despine(ax2)

    fig.text(
        0.01,
        0.005,
        "*2026-27 values are preliminary district-reported (Closure Report p. 8). All 2014-15..2025-26 figures are audited ODE Fall Membership.",
        fontsize=7.8,
        color=SLATE,
    )
    return _save_fig(fig, figures_dir / "02_art_rutkin_superzone_decomposition.png")


def plot_psu_vintage_spaghetti_and_bias(
    processed_dir: Path = PROCESSED_DIR,
    figures_dir: Path = FIGURES_DIR,
) -> Path:
    """Figure 3: Multi-vintage spaghetti curves & horizon h=1..5 WAPE/Bias vs v1 Empirical Bayes."""
    _apply_clean_style()
    rec = pd.read_parquet(processed_dir / "district_k5_reconciliation.parquet").sort_values("fall_year")
    prelim = pd.read_parquet(processed_dir / "prelim_2026_27_enrollment.parquet")
    pv = pd.read_parquet(processed_dir / "psu_vintages.parquet")
    pam = pd.read_parquet(processed_dir / "psu_audit_metrics.parquet")
    vbc = pd.read_parquet(processed_dir / "v1_backtest_comparison.parquet")

    prelim_11 = float(prelim.loc[prelim["school_category"] == "neighborhood_elem", "enrollment"].sum())

    # District aligned actuals (neighborhood_11 + virtual_k5, excluding MITCH Charter & Lifeworks)
    rec = rec.copy()
    rec["aligned_actual"] = rec["neighborhood_11_sum"] + rec["virtual_k5"]

    fig = plt.figure(figsize=(15, 6.8))
    gs = fig.add_gridspec(2, 2, width_ratios=[1.3, 1.0], height_ratios=[1.0, 1.0], wspace=0.25, hspace=0.34)
    ax_sp = fig.add_subplot(gs[:, 0])
    ax_wape = fig.add_subplot(gs[0, 1])
    ax_bias = fig.add_subplot(gs[1, 1], sharex=ax_wape)

    # --- Panel A: Spaghetti ---
    vint_clean = pv[
        (pv["vintage_year"] != "2017-18_Spring_Update")
        & (pv["canonical_school_name"] == "District Total")
        & (pv["grade"] == "K5_TOTAL")
        & (pv["scenario"].isin(["Base", "Middle"]))
        & (pv["target_fall_year"] <= 2031)
    ].copy()

    psu_vintages = sorted(
        vint_clean[vint_clean["forecast_author"] == "PSU Population Research Center"]["vintage_year"].unique()
    )
    flo_vintages = sorted(
        vint_clean[vint_clean["forecast_author"] == "FLO Analytics"]["vintage_year"].unique()
    )

    psu_colors = plt.cm.Oranges(np.linspace(0.45, 0.88, len(psu_vintages)))
    flo_colors = plt.cm.GnBu(np.linspace(0.55, 0.92, len(flo_vintages)))

    for idx, vy in enumerate(psu_vintages):
        sub = vint_clean[vint_clean["vintage_year"] == vy].sort_values("target_fall_year")
        lbl = "PSU PRC Vintages (2015-16..2021-22)" if idx == len(psu_vintages) - 1 else None
        ax_sp.plot(
            sub["target_fall_year"],
            sub["predicted_enrollment"],
            color=psu_colors[idx],
            linewidth=1.5,
            alpha=0.85,
            label=lbl,
        )
        # Mark horizon 0 (or earliest point)
        p0 = sub.iloc[0]
        ax_sp.scatter([p0["target_fall_year"]], [p0["predicted_enrollment"]], color=psu_colors[idx], s=22, zorder=3)

    for idx, vy in enumerate(flo_vintages):
        sub = vint_clean[vint_clean["vintage_year"] == vy].sort_values("target_fall_year")
        is_latest = vy == flo_vintages[-1]
        lbl = "FLO Dec 2025 Middle (2025-26)" if is_latest else ("FLO Analytics (2022-23..2024-25)" if idx == 0 else None)
        ax_sp.plot(
            sub["target_fall_year"],
            sub["predicted_enrollment"],
            color=TEAL if is_latest else flo_colors[idx],
            linewidth=2.3 if is_latest else 1.7,
            linestyle="--" if is_latest else "-",
            alpha=0.95,
            label=lbl,
        )
        p0 = sub.iloc[0]
        ax_sp.scatter([p0["target_fall_year"]], [p0["predicted_enrollment"]], color=TEAL if is_latest else flo_colors[idx], s=26, zorder=4)

    # Actuals
    rec_sub = rec[rec["fall_year"] >= 2014]
    ax_sp.plot(
        rec_sub["fall_year"],
        rec_sub["aligned_actual"],
        color="#111827",
        linewidth=2.8,
        marker="o",
        markersize=5,
        zorder=6,
        label="Audited ODE (Nbhd 11 + TTVA)",
    )
    ax_sp.plot([2025, 2026], [float(rec_sub.loc[rec_sub["fall_year"] == 2025, "aligned_actual"].iloc[0]), prelim_11], color=CRIMSON, linestyle=":", linewidth=2.0, zorder=6)
    ax_sp.scatter(
        [2026],
        [prelim_11],
        facecolor="white",
        edgecolor=CRIMSON,
        marker="D",
        s=65,
        linewidth=2.0,
        zorder=7,
        label=f"Prelim 2026-27 ({int(prelim_11):,})",
    )

    ax_sp.axvspan(2025.5, 2031.5, color=PRELIM_BG, alpha=0.6, zorder=0)
    ax_sp.axvline(2025.5, color=GOLD, linestyle="--", linewidth=1.2)
    ax_sp.annotate(
        "40/40 audited h=1..5\nPSU/FLO errors > 0\n(strictly over-predicted)",
        xy=(2024, 5596),
        xytext=(2021.0, 6220),
        arrowprops={"arrowstyle": "->", "color": ORANGE, "lw": 0.9},
        fontsize=8.2,
        bbox={"boxstyle": "round,pad=0.35", "facecolor": "white", "edgecolor": ORANGE},
    )
    ax_sp.annotate(
        f"2026-27 Prelim: {int(prelim_11):,}\n(-185 vs FLO Middle)",
        xy=(2026, prelim_11),
        xytext=(2026.4, 4120),
        arrowprops={"arrowstyle": "->", "color": CRIMSON, "lw": 0.9},
        fontsize=8.0,
        fontweight="bold",
        color=CRIMSON,
    )

    ax_sp.set_title("A. District Neighborhood K-5 Actuals vs. All 11 Unique Demographer Vintages")
    ax_sp.set_ylabel("District K-5 Enrollment (Excl. MITCH Charter)")
    ax_sp.set_xticks(list(range(2014, 2032, 2)))
    ax_sp.set_xlim(2013.7, 2031.4)
    ax_sp.set_ylim(3950, 6650)
    ax_sp.yaxis.set_major_formatter(mtick.StrMethodFormatter("{x:,.0f}"))
    ax_sp.legend(loc="lower left", fontsize=7.8, frameon=True, framealpha=0.94, edgecolor="#DDDDDD")
    _despine(ax_sp)

    # --- Panel B: Horizon h=1..5 WAPE & Signed Bias ---
    hs = [1, 2, 3, 4, 5]
    h_strs = [str(h) for h in hs]

    psu_m = pam[
        (pam["level"] == "district")
        & (pam["entity_scope"] == "district_k5")
        & (pam["grade"] == "K5_TOTAL")
        & (pam["period_regime"] == "all_audited")
        & (pam["author_regime"] == "PSU PRC")
        & (pam["horizon_h"].isin(h_strs))
    ].set_index("horizon_h")

    flo_m = pam[
        (pam["level"] == "district")
        & (pam["entity_scope"] == "district_k5")
        & (pam["grade"] == "K5_TOTAL")
        & (pam["period_regime"] == "all_audited")
        & (pam["author_regime"] == "FLO Analytics")
        & (pam["horizon_h"].isin(h_strs))
    ].set_index("horizon_h")

    flo_pre = pam[
        (pam["level"] == "district")
        & (pam["entity_scope"] == "district_k5")
        & (pam["grade"] == "K5_TOTAL")
        & (pam["period_regime"] == "prelim_2026_27")
        & (pam["author_regime"] == "FLO Analytics")
        & (pam["horizon_h"].isin(h_strs))
    ].set_index("horizon_h")

    h2h_sub = vbc[
        (vbc["evaluation_scope"] == "head_to_head_vs_psu_flo_2015_2025")
        & (vbc["regime"] == "ex_covid")
        & (vbc["level"] == "district_neighborhood")
        & (vbc["horizon_h"].isin(h_strs))
    ]
    eb_h2h = h2h_sub[h2h_sub["model"] == "gpr_empirical_bayes"].set_index("horizon_h")
    pub_h2h = h2h_sub[h2h_sub["model"] == "psu_flo_published"].set_index("horizon_h")

    for ax, col, title, ylabel in [
        (ax_wape, "wape_pct", "B1. Horizon h=1..5 Error (WAPE %)", "WAPE (%)"),
        (ax_bias, "signed_bias", "B2. Horizon h=1..5 Signed Bias (Pred - Actual)", "Signed Bias (Students)"),
    ]:
        ax.plot(
            hs,
            [float(psu_m.loc[h, col]) for h in h_strs],
            color=ORANGE,
            marker="o",
            linewidth=2.0,
            label="PSU PRC (Audited 2015-25)",
        )
        flo_hs = [int(h) for h in flo_m.index]
        ax.plot(
            flo_hs,
            [float(flo_m.loc[str(h), col]) for h in flo_hs],
            color=TEAL,
            marker="s",
            linewidth=2.0,
            label="FLO Analytics (Audited h=1..3)",
        )
        flo_pre_hs = sorted(int(h) for h in flo_pre.index)
        ax.plot(
            flo_pre_hs,
            [float(flo_pre.loc[str(h), col]) for h in flo_pre_hs],
            color=TEAL,
            linestyle=":",
            marker="D",
            markerfacecolor="white",
            linewidth=1.5,
            label="FLO Analytics (Prelim 2026-27, h=1..4)",
        )
        ax.plot(
            hs,
            [float(pub_h2h.loc[h, col]) for h in h_strs],
            color=SLATE,
            linestyle="--",
            marker="^",
            linewidth=1.8,
            label="PSU/FLO Combined (H2H ex-COVID)",
        )
        ax.plot(
            hs,
            [float(eb_h2h.loc[h, col]) for h in h_strs],
            color=NAVY,
            linewidth=2.6,
            marker="P",
            markersize=6.5,
            label="v1 Empirical Bayes (H2H ex-COVID)",
        )
        ax.set_title(title)
        ax.set_ylabel(ylabel)
        ax.set_xticks(hs)
        _despine(ax)

    ax_wape.set_ylim(0, 23)
    ax_bias.axhline(0, color="#111827", linewidth=0.9, linestyle="-")
    ax_bias.set_ylim(-60, 1080)
    ax_bias.set_xlabel("Forecast Horizon (Years Ahead, h)")
    ax_wape.legend(loc="upper left", fontsize=7.4, frameon=True, framealpha=0.94, edgecolor="#DDDDDD")

    fig.text(
        0.01,
        0.005,
        "Note: 2017-18_Spring_Update verified identical to 2017-18 and excluded from aggregates. H2H compares identical (origin, target) pairs over 2015-2025.",
        fontsize=7.8,
        color=SLATE,
    )
    return _save_fig(fig, figures_dir / "03_psu_vintage_spaghetti_and_bias.png")


def plot_alberta_rider_gpr_profile(
    processed_dir: Path = PROCESSED_DIR,
    figures_dir: Path = FIGURES_DIR,
) -> Path:
    """Figure 4: Alberta Rider GPR profile (>1.0) & K-vs-Grade-5 replacement deficit."""
    _apply_clean_style()
    fc = json.loads((processed_dir / "closure_factcheck_results.json").read_text(encoding="utf-8"))
    oe = pd.read_parquet(processed_dir / "observed_enrollment.parquet")
    pre = pd.read_parquet(processed_dir / "prelim_2026_27_enrollment.parquet")

    gpr = fc["grade_progression_profile"]
    ar_sum = gpr["alberta_rider_summary"]
    post_agg = gpr["post_split_2023_24_to_2025_26"]["aggregates"]

    keys = ["K->1", "1->2", "2->3", "3->4", "4->5", "K4->15"]
    series_defs = [
        ("Alberta Rider Post-Split (2023-25)", ar_sum["post_split_2023_24_to_2025_26"], CRIMSON, "-", "o", 2.4),
        ("Alberta Rider Pre-Split ex-COVID (2015-22)", ar_sum["pre_split_2015_16_to_2022_23_ex_covid"], ORANGE, "--", "s", 2.0),
        ("Boundary-Stable 5 Peers (2023-25)", post_agg["boundary_stable_5_schools"], TEAL, "-.", "^", 1.9),
        ("District Neighborhood Avg (2023-25)", post_agg["district_neighborhood_all"], NAVY, "-", "D", 2.1),
    ]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.0, 6.4), gridspec_kw={"width_ratios": [1.15, 1.05]})
    fig.subplots_adjust(wspace=0.28)

    # --- Panel A: GPR Profile ---
    x = np.arange(len(keys))
    for lbl, d, col, ls, mk, lw in series_defs:
        vals = [float(d[k]) for k in keys]
        ax1.plot(x, vals, color=col, linestyle=ls, marker=mk, markersize=6, linewidth=lw, label=f"{lbl} [K4->15={d['K4->15']:.3f}]")

    ax1.axhline(1.0, color="#111827", linestyle=":", linewidth=1.2)
    ax1.axvline(4.5, color=SLATE, linestyle="--", linewidth=0.9, alpha=0.7)
    ax1.text(4.55, 1.125, "Aggregate\nK-4 -> 1-5", fontsize=7.8, color=SLATE, va="top")

    # Annotate exact K4->15 values without overlap
    k415_post = ar_sum["post_split_2023_24_to_2025_26"]["K4->15"]
    k415_pre = ar_sum["pre_split_2015_16_to_2022_23_ex_covid"]["K4->15"]
    ax1.annotate(
        f"Post-split ARE K4->15 = {k415_post:.3f}\n(>1.0: slight net in-migration)",
        xy=(5, k415_post),
        xytext=(2.95, 0.946),
        arrowprops={"arrowstyle": "->", "color": CRIMSON, "lw": 0.9},
        fontsize=7.9,
        fontweight="bold",
        color=CRIMSON,
        bbox={"boxstyle": "round,pad=0.28", "facecolor": "#FFF5F5", "edgecolor": CRIMSON},
    )
    ax1.annotate(
        f"Pre-split ex-COVID = {k415_pre:.3f}",
        xy=(5, k415_pre),
        xytext=(2.8, 1.095),
        arrowprops={"arrowstyle": "->", "color": ORANGE, "lw": 0.9},
        fontsize=8.0,
        color=ORANGE,
    )

    ax1.set_title("A. Grade Progression Ratios (GPR > 1.0 Refutes Outflow)")
    ax1.set_ylabel("Weighted Grade Progression Ratio")
    ax1.set_xticks(x)
    ax1.set_xticklabels(keys)
    ax1.set_ylim(0.87, 1.135)
    ax1.legend(loc="lower left", fontsize=7.4, frameon=True, framealpha=0.95, edgecolor="#DDDDDD")
    _despine(ax1)

    # --- Panel B: Post-Split Cohort Grade Structure & K-vs-Gr5 Replacement Deficit ---
    ar_obs = (
        oe[(oe["canonical_school_name"] == "Alberta Rider") & (oe["fall_year"].isin([2023, 2024, 2025])) & (oe["grade"].isin(["K", "1", "2", "3", "4", "5"]))]
        .pivot(index="grade", columns="fall_year", values="enrollment")
        .reindex(["K", "1", "2", "3", "4", "5"])
    )
    grades = ["K", "1", "2", "3", "4", "5"]
    gx = np.arange(len(grades))
    w = 0.25
    yr_cols = [(2023, "2023-24 (Total 387)", TEAL), (2024, "2024-25 (Total 367)", ORANGE), (2025, "2025-26 (Total 318)", NAVY)]
    for offset, (yr, lbl, col) in zip([-w, 0.0, w], yr_cols):
        vals = ar_obs[yr].to_numpy(dtype=float)
        bars = ax2.bar(gx + offset, vals, width=w, color=col, alpha=0.9, label=lbl)
        for idx_b, b in enumerate(bars):
            if idx_b in (0, 5):
                ax2.text(b.get_x() + b.get_width() / 2, b.get_height() + 1.3, f"{int(vals[idx_b])}", ha="center", va="bottom", fontsize=7.6, fontweight="bold", color=col)

    # Callout box with exact post-split accounting from closure_factcheck_results.json
    acct = fc["alberta_rider_organic_vs_split"]["post_split_trend_2023_24_to_2026_27"]["annual_grade_accounting"]
    a24 = acct[0]
    a25 = acct[1]
    a26 = acct[2]
    prelim_ar = int(pre.loc[pre["canonical_school_name"] == "Alberta Rider", "enrollment"].iloc[0])
    box_text = (
        "K-vs-Grade-5 Replacement Deficit:\n"
        f"• 2023->24: K {a24['incoming_k']} vs Gr5 {a24['outgoing_grade5']} = {a24['k_minus_grade5_replacement_deficit']} "
        f"(+{a24['continuing_k4_to_15_net_change']} cohort -> {a24['total_change']})\n"
        f"• 2024->25: K {a25['incoming_k']} vs Gr5 {a25['outgoing_grade5']} = {a25['k_minus_grade5_replacement_deficit']} "
        f"({a25['continuing_k4_to_15_net_change']} cohort -> {a25['total_change']})\n"
        f"• 2025->26*: Gr5 {a26['outgoing_grade5_2025_26']} out -> Prelim {prelim_ar} ({a26['total_change']})"
    )
    ax2.text(
        0.02,
        0.97,
        box_text,
        transform=ax2.transAxes,
        va="top",
        ha="left",
        fontsize=7.3,
        bbox={"boxstyle": "round,pad=0.32", "facecolor": "#F8FAFC", "edgecolor": "#CBD5E1"},
    )

    ax2.set_title("B. Post-Split Grade Profile: Small K vs. Large Grade 5")
    ax2.set_ylabel("Fall Audited ODE Headcount")
    ax2.set_xticks(gx)
    ax2.set_xticklabels([f"Grade {g}" if g != "K" else "Kindergarten" for g in grades])
    ax2.set_ylim(0, 118)
    ax2.legend(loc="upper right", fontsize=7.4, frameon=True, framealpha=0.95, edgecolor="#DDDDDD")
    _despine(ax2)

    fig.text(
        0.01,
        0.005,
        "Sources: ODE Fall Membership (2015-16..2025-26) and Closure Report p. 8 (2026-27 prelim). FLO 2025-26 resident capture at Alberta Rider = 92.5% vs District 90.2%.",
        fontsize=7.8,
        color=SLATE,
    )
    return _save_fig(fig, figures_dir / "04_alberta_rider_gpr_profile.png")


def plot_v1_forecast_11_schools(
    processed_dir: Path = PROCESSED_DIR,
    figures_dir: Path = FIGURES_DIR,
) -> Path:
    """Figure 5: 12-panel grid (District Neighborhood K-5 + 11 schools) 2019-20..2031-32."""
    _apply_clean_style()
    oe = pd.read_parquet(processed_dir / "observed_enrollment.parquet")
    rec = pd.read_parquet(processed_dir / "district_k5_reconciliation.parquet")
    pre = pd.read_parquet(processed_dir / "prelim_2026_27_enrollment.parquet")
    k5 = pd.read_parquet(processed_dir / "v1_forecast_k5_summary.parquet")
    pv = pd.read_parquet(processed_dir / "psu_vintages.parquet")

    obs_sch = (
        oe[(oe["canonical_school_name"].isin(CANONICAL_11_SCHOOLS)) & (oe["grade"] == "K5_TOTAL") & (oe["fall_year"] >= 2019)]
        .pivot(index="fall_year", columns="canonical_school_name", values="enrollment")
        .sort_index()
    )
    obs_dist = rec[rec["fall_year"] >= 2019].set_index("fall_year")["neighborhood_11_sum"].sort_index()
    pre_sch = pre[pre["school_category"] == "neighborhood_elem"].set_index("canonical_school_name")["enrollment"].astype(float)
    pre_dist = float(pre_sch.sum())

    fc_pre = k5[k5["anchor"] == "prelim_2026_27_anchor"].copy()
    flo_25 = pv[
        (pv["vintage_year"] == "2025-26")
        & (pv["scenario"] == "Middle")
        & (pv["grade"] == "K5_TOTAL")
        & (pv["target_fall_year"].between(2025, 2031))
    ].copy()

    entities = ["District Neighborhood K-5", *CANONICAL_11_SCHOOLS]
    fig, axes = plt.subplots(4, 3, figsize=(16.5, 13.5), sharex=True)
    fig.subplots_adjust(hspace=0.35, wspace=0.20, top=0.84, bottom=0.06)

    legend_handles: list = []
    for idx, ent in enumerate(entities):
        ax = axes.flat[idx]
        is_dist = ent == "District Neighborhood K-5"

        # Historical ODE (2019..2025)
        hist_ser = obs_dist if is_dist else obs_sch[ent].dropna()
        h1, = ax.plot(
            hist_ser.index,
            hist_ser.to_numpy(dtype=float),
            color=NAVY,
            linewidth=2.0,
            marker="o",
            markersize=3.6,
            label="Audited ODE (2019-25)",
        )

        # Prelim 2026-27
        p26 = pre_dist if is_dist else float(pre_sch.loc[ent])
        ax.plot([2025, 2026], [float(hist_ser.loc[2025]), p26], color=GOLD, linestyle=":", linewidth=1.3)
        h2 = ax.scatter(
            [2026],
            [p26],
            facecolor="white",
            edgecolor=ORANGE,
            marker="D",
            s=36,
            linewidth=1.5,
            zorder=5,
            label="Prelim 2026-27 (Closure Rpt)",
        )

        # v1 prelim_2026_27_anchor Base + 50%/80% PI + Low/High
        sub_b = fc_pre[(fc_pre["canonical_school_name"] == ent) & (fc_pre["scenario"] == "Base")].sort_values("fall_year")
        sub_l = fc_pre[(fc_pre["canonical_school_name"] == ent) & (fc_pre["scenario"] == "Low")].sort_values("fall_year")
        sub_h = fc_pre[(fc_pre["canonical_school_name"] == ent) & (fc_pre["scenario"] == "High")].sort_values("fall_year")

        f_yrs = sub_b["fall_year"].to_numpy(dtype=int)
        h3 = ax.fill_between(f_yrs, sub_b["p10"], sub_b["p90"], color=TEAL, alpha=0.16, label="v1 80% Empirical PI (p10-p90)")
        h4 = ax.fill_between(f_yrs, sub_b["p25"], sub_b["p75"], color=TEAL, alpha=0.30, label="v1 50% Empirical PI (p25-p75)")
        h5, = ax.plot(f_yrs, sub_b["point_forecast"], color=TEAL, linewidth=2.2, label="v1 Base (prelim_2026_27_anchor)")
        h6, = ax.plot(f_yrs, sub_l["point_forecast"], color=SLATE, linestyle=":", linewidth=1.2, label="v1 Low / High Scenarios")
        ax.plot(f_yrs, sub_h["point_forecast"], color=SLATE, linestyle=":", linewidth=1.2)

        # FLO Dec 2025 Middle overlay (District Total covers 2025..2031; schools cover 2025..2030)
        flo_key = "District Total" if is_dist else ent
        flo_sub = flo_25[flo_25["canonical_school_name"] == flo_key].sort_values("target_fall_year")
        h7, = ax.plot(
            flo_sub["target_fall_year"],
            flo_sub["predicted_enrollment"],
            color=CRIMSON,
            linestyle="--",
            marker="x",
            markersize=3.8,
            linewidth=1.5,
            label="FLO Dec 2025 Middle Forecast",
        )

        ax.axvspan(2025.5, 2031.3, color=PRELIM_BG, alpha=0.45, zorder=0)
        ax.axvline(2025.5, color=GOLD, linestyle="--", linewidth=0.9)

        # Clean end-value annotation
        v_2031 = float(sub_b.loc[sub_b["fall_year"] == 2031, "point_forecast"].iloc[0])
        badge_y = 0.86 if ent == "Art Rutkin" else 0.06
        ax.text(
            0.03,
            badge_y,
            f"2026*: {int(round(p26)):,}  ->  2031 Base: {v_2031:,.0f}",
            transform=ax.transAxes,
            fontsize=7.6,
            fontweight="bold",
            color=NAVY,
            bbox={"boxstyle": "round,pad=0.22", "facecolor": "white", "alpha": 0.88, "edgecolor": "#E2E8F0"},
        )

        ax.set_title(f"{'★ ' if is_dist else ''}{ent}", fontsize=10, fontweight="bold", color=NAVY if is_dist else "#111827")
        ax.yaxis.set_major_formatter(mtick.StrMethodFormatter("{x:,.0f}"))
        ax.set_xticks([2019, 2021, 2023, 2025, 2027, 2029, 2031])
        ax.set_xticklabels(["19", "21", "23", "25", "27", "29", "31"])
        _despine(ax)

        if idx == 0:
            legend_handles = [h1, h2, h5, h4, h3, h6, h7]

    fig.suptitle("Independent v1 K-5 Forecasts (2026-27 to 2031-32) vs. Audited ODE, Prelim 2026-27, and FLO Dec 2025", y=0.972)
    fig.legend(
        handles=legend_handles,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.942),
        ncol=4,
        fontsize=8.3,
        frameon=True,
        framealpha=0.95,
        edgecolor="#CCCCCC",
    )
    fig.text(
        0.01,
        0.015,
        "LOO Backtest Empirical PI Coverage: District 49.1% (50%) / 81.8% (80%); School 47.7% (50%) / 78.1% (80%). *2026-27 anchored to Closure Report p. 8 (4,338); MITCH + Lifeworks (+226) excluded.",
        fontsize=8.0,
        color=SLATE,
    )
    return _save_fig(fig, figures_dir / "05_v1_forecast_11_schools.png")


def plot_capacity_stress_test(
    processed_dir: Path = PROCESSED_DIR,
    figures_dir: Path = FIGURES_DIR,
) -> Path:
    """Figure 6: Status Quo vs Regime B1 vs Regime B2 utilization stress test + swing space."""
    _apply_clean_style()
    st = pd.read_parquet(processed_dir / "v1_capacity_stress_test.parquet")
    u = st[(st["record_type"] == "utilization") & (st["anchor"] == "prelim_2026_27_anchor")].copy()

    panels_schools = [
        "Deer Creek",
        "Art Rutkin",
        "Edward Byrom",
        "Tualatin",
        "Charles F. Tigard",
        "Mary Woodward",
        "Bridgeport",
        "Metzger",
    ]
    fig, axes = plt.subplots(3, 3, figsize=(16.0, 11.8), sharex=True)
    fig.subplots_adjust(hspace=0.35, wspace=0.20, top=0.835, bottom=0.07)

    yrs = list(range(2026, 2032))
    legend_handles: list = []

    for idx, school in enumerate(panels_schools):
        ax = axes.flat[idx]
        s_df = u[u["canonical_school_name"] == school]

        sq_b = s_df[(s_df["regime"] == "Regime_A_Status_Quo") & (s_df["variant"] == "Base")].sort_values("fall_year")
        b1_b = s_df[(s_df["regime"] == "Regime_B1_Direct_Implied_34_66") & (s_df["variant"] == "Base")].sort_values("fall_year")
        b1_p90 = s_df[(s_df["regime"] == "Regime_B1_Direct_Implied_34_66") & (s_df["variant"] == "p90")].sort_values("fall_year")
        b2_b = s_df[(s_df["regime"] == "Regime_B2_Full_Cascade") & (s_df["variant"] == "Base")].sort_values("fall_year")
        b2_p90 = s_df[(s_df["regime"] == "Regime_B2_Full_Cascade") & (s_df["variant"] == "p90")].sort_values("fall_year")

        l_sq, = ax.plot(sq_b["fall_year"], sq_b["utilization_closure_pct"], color=SLATE, linestyle=":", linewidth=2.0, marker="o", markersize=3.8, label="Regime A: Status Quo (Base)")
        l_b1, = ax.plot(b1_b["fall_year"], b1_b["utilization_closure_pct"], color=ORANGE, linestyle="--", linewidth=2.0, marker="s", markersize=3.8, label="Regime B1: Direct Reassign 34/66 (Base)")
        l_b2, = ax.plot(b2_b["fall_year"], b2_b["utilization_closure_pct"], color=NAVY, linestyle="-", linewidth=2.3, marker="^", markersize=4.2, label="Regime B2: Full Cascade (Base)")

        # Show relevant p90 upper band (B1 for Deer Creek, B2 for cascade schools, B1/B2 for Art Rutkin)
        if school == "Deer Creek":
            l_p90, = ax.plot(b1_p90["fall_year"], b1_p90["utilization_closure_pct"], color=CRIMSON, linestyle="-.", linewidth=1.5, label="p90 Upside (B1 at DC / B2 elsewhere)")
            ax.fill_between(b1_b["fall_year"], b1_b["utilization_closure_pct"], b1_p90["utilization_closure_pct"], color=ORANGE, alpha=0.14)
        else:
            l_p90, = ax.plot(b2_p90["fall_year"], b2_p90["utilization_closure_pct"], color=CRIMSON, linestyle="-.", linewidth=1.5, label="p90 Upside (B1 at DC / B2 elsewhere)")
            ax.fill_between(b2_b["fall_year"], b2_b["utilization_closure_pct"], b2_p90["utilization_closure_pct"], color=NAVY, alpha=0.12)

        l_85 = ax.axhline(85, color=GOLD, linestyle="--", linewidth=1.0, label="85% Pressure Threshold")
        l_95 = ax.axhline(95, color=ORANGE, linestyle=":", linewidth=1.1, label="95% Crowding Threshold")
        l_100 = ax.axhline(100, color=CRIMSON, linestyle="-", linewidth=1.1, alpha=0.85, label="100% Functional Cap")

        cap = int(sq_b["closure_functional_capacity"].iloc[0])
        # Summarize key figures in a clean corner badge
        b2_peak = float(b2_b["utilization_closure_pct"].max())
        b2_2031 = float(b2_b.loc[b2_b["fall_year"] == 2031, "utilization_closure_pct"].iloc[0])
        b1_2031 = float(b1_b.loc[b1_b["fall_year"] == 2031, "utilization_closure_pct"].iloc[0])
        b1_peak_p90 = float(b1_p90["utilization_closure_pct"].max())
        b2_peak_p90 = float(b2_p90["utilization_closure_pct"].max())

        if school == "Deer Creek":
            badge = f"B1 31-32: {b1_2031:.1f}% (p90 {b1_peak_p90:.1f}%)\nB2 31-32: {b2_2031:.1f}%"
        elif school in ("Art Rutkin",):
            badge = f"B1/B2 31-32: {b2_2031:.1f}% (peak {b2_peak:.1f}%)\np90 peak: {b2_peak_p90:.1f}%"
        elif school in ("Bridgeport", "Metzger"):
            badge = f"SQ 31-32: {float(sq_b.loc[sq_b['fall_year']==2031, 'utilization_closure_pct'].iloc[0]):.1f}%\nB2 TWI-only: {b2_2031:.1f}%"
        else:
            badge = f"B2 peak: {b2_peak:.1f}% (31-32: {b2_2031:.1f}%)\np90 peak: {b2_peak_p90:.1f}%"

        ax.text(
            0.03,
            0.05,
            badge,
            transform=ax.transAxes,
            fontsize=7.4,
            fontweight="bold",
            color="#111827",
            bbox={"boxstyle": "round,pad=0.24", "facecolor": "white", "alpha": 0.90, "edgecolor": "#CBD5E1"},
        )

        ax.set_title(f"{school} (Closure Cap = {cap})", fontsize=10, fontweight="bold")
        ax.set_ylim(30, 122)
        ax.set_ylabel("Utilization (%)")
        ax.set_xticks(yrs)
        ax.set_xticklabels([f"{y}-{str(y+1)[-2:]}" for y in yrs], rotation=25, ha="right")
        _despine(ax)

        if idx == 0:
            legend_handles = [l_sq, l_b1, l_b2, l_p90, l_85, l_95, l_100]

    # --- Panel 9: Alberta Rider Campus Utilization & Durham / Bridgeport Swing Space ---
    ax9 = axes.flat[8]
    ar_sq = u[(u["canonical_school_name"] == "Alberta Rider") & (u["regime"] == "Regime_A_Status_Quo") & (u["variant"] == "Base")].sort_values("fall_year")
    ar_b2 = u[(u["canonical_school_name"] == "Alberta Rider") & (u["regime"] == "Regime_B2_Full_Cascade") & (u["variant"] == "Base")].sort_values("fall_year")
    sw_dur_b = u[(u["canonical_school_name"] == "Durham") & (u["regime"] == "Regime_B2_Full_Cascade") & (u["variant"] == "Base") & (u["fall_year"] == 2028)].iloc[0]
    sw_dur_p90 = u[(u["canonical_school_name"] == "Durham") & (u["regime"] == "Regime_B2_Full_Cascade") & (u["variant"] == "p90") & (u["fall_year"] == 2028)].iloc[0]
    sw_bp_b = u[(u["canonical_school_name"] == "Bridgeport") & (u["regime"] == "Regime_B2_Full_Cascade") & (u["variant"] == "Base") & (u["fall_year"] == 2029)].iloc[0]
    sw_bp_p90 = u[(u["canonical_school_name"] == "Bridgeport") & (u["regime"] == "Regime_B2_Full_Cascade") & (u["variant"] == "p90") & (u["fall_year"] == 2029)].iloc[0]

    # Build campus occupancy bars for B2 (2026 AR, 2027 AR w/ K redirect, 2028 Durham swing, 2029 Bridgeport swing, 2030-31 empty)
    b2_occ = [
        float(ar_b2.loc[ar_b2["fall_year"] == 2026, "utilization_closure_pct"].iloc[0]),
        float(ar_b2.loc[ar_b2["fall_year"] == 2027, "utilization_closure_pct"].iloc[0]),
        float(sw_dur_b["swing_site_ar_facility_util_pct"]),
        float(sw_bp_b["swing_site_ar_facility_util_pct"]),
        0.0,
        0.0,
    ]
    bar_cols = [NAVY, ORANGE, TEAL, PURPLE, LIGHT_GRAY, LIGHT_GRAY]
    bars = ax9.bar(yrs, b2_occ, width=0.58, color=bar_cols, alpha=0.88, label="AR Building Occupancy under B2")
    ax9.plot(ar_sq["fall_year"], ar_sq["utilization_closure_pct"], color=SLATE, linestyle=":", linewidth=2.0, marker="o", markersize=3.8, label="Status Quo AR")
    ax9.axhline(85, color=GOLD, linestyle="--", linewidth=1.0)
    ax9.axhline(100, color=CRIMSON, linestyle="-", linewidth=1.0)

    # Error bars / markers for p90 swing space
    ax9.scatter([2028, 2029], [float(sw_dur_p90["swing_site_ar_facility_util_pct"]), float(sw_bp_p90["swing_site_ar_facility_util_pct"])], color=CRIMSON, marker="^", s=38, zorder=5)

    ax9.text(2026, b2_occ[0] + 2.5, f"AR\n{b2_occ[0]:.0f}%", ha="center", va="bottom", fontsize=7.2, fontweight="bold", color=NAVY)
    ax9.text(2027, b2_occ[1] * 0.55, f"K-red.\n{b2_occ[1]:.1f}%", ha="center", va="center", fontsize=7.2, fontweight="bold", color="white")
    ax9.annotate(
        f"Durham Swing\n{b2_occ[2]:.1f}% (p90 {float(sw_dur_p90['swing_site_ar_facility_util_pct']):.1f}%)",
        xy=(2028, float(sw_dur_p90["swing_site_ar_facility_util_pct"])),
        xytext=(2028, 102.5),
        ha="center",
        va="bottom",
        arrowprops={"arrowstyle": "->", "color": TEAL, "lw": 0.8},
        fontsize=7.0,
        fontweight="bold",
        color=TEAL,
    )
    ax9.text(2029, float(sw_bp_p90["swing_site_ar_facility_util_pct"]) + 4.0, f"BP Swing\n{b2_occ[3]:.1f}%", ha="center", va="bottom", fontsize=7.2, fontweight="bold", color=PURPLE)
    ax9.text(2030.5, 4.0, "Closed / Lease", ha="center", va="bottom", fontsize=7.4, color=SLATE)

    ax9.set_title("Alberta Rider Building (Cap = 500): Closure & Swing Space", fontsize=10, fontweight="bold")
    ax9.set_ylim(0, 122)
    ax9.set_ylabel("Building Utilization (%)")
    ax9.set_xticks(yrs)
    ax9.set_xticklabels([f"{y}-{str(y+1)[-2:]}" for y in yrs], rotation=25, ha="right")
    _despine(ax9)

    fig.suptitle("Capacity Stress-Test (2026-27 to 2031-32, Prelim Anchor): Status Quo vs. Regime B1 vs. Regime B2", y=0.972)
    fig.legend(
        handles=legend_handles,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.942),
        ncol=4,
        fontsize=8.3,
        frameon=True,
        framealpha=0.95,
        edgecolor="#CCCCCC",
    )
    fig.text(
        0.01,
        0.015,
        "Utilization = Headcount / Closure Functional Capacity. B2 Bridgeport & Metzger reflect fixed-cohort English-strand transfers out without speculative district-wide TWI backfill.",
        fontsize=8.0,
        color=SLATE,
    )
    return _save_fig(fig, figures_dir / "06_capacity_stress_test.png")


def generate_all_figures(
    processed_dir: Path = PROCESSED_DIR,
    figures_dir: Path = FIGURES_DIR,
) -> list[Path]:
    """Generate all 6 Milestone 1 PNG figures strictly from processed datasets."""
    return [
        plot_district_k5_and_births(processed_dir=processed_dir, figures_dir=figures_dir),
        plot_art_rutkin_superzone_decomposition(processed_dir=processed_dir, figures_dir=figures_dir),
        plot_psu_vintage_spaghetti_and_bias(processed_dir=processed_dir, figures_dir=figures_dir),
        plot_alberta_rider_gpr_profile(processed_dir=processed_dir, figures_dir=figures_dir),
        plot_v1_forecast_11_schools(processed_dir=processed_dir, figures_dir=figures_dir),
        plot_capacity_stress_test(processed_dir=processed_dir, figures_dir=figures_dir),
    ]


if __name__ == "__main__":
    paths = generate_all_figures()
    for p in paths:
        print(f"Generated {p} ({p.stat().st_size:,} bytes)")
