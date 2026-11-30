from __future__ import annotations

import json
import os
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")

import matplotlib

matplotlib.use("Agg")

import matplotlib.gridspec as gridspec
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from ttsd_forecast.config import FIGURES_DIR, PROCESSED_DIR

# Publication palette matching Milestone 1 (figures.py) & Milestone 2 (figures_v2.py)
NAVY = "#1B365D"
TEAL = "#008080"
ORANGE = "#D95F02"
CRIMSON = "#B22222"
SLATE = "#5C6B73"
GOLD = "#D49B00"
PURPLE = "#6A3D9A"
LIGHT_GRAY = "#E5E7EB"
STEEL = "#2B6CB0"
EMERALD = "#15803D"

WEST_SIDE_SCHOOLS: tuple[str, ...] = (
    "Alberta Rider",
    "Art Rutkin",
    "Deer Creek",
    "Mary Woodward",
)

SCORECARD_OPTION_ORDER: tuple[tuple[str, str], ...] = (
    ("Option_0_TTSD_Proposed_B2", "Opt 0\nTTSD B2"),
    ("Option_1_Keep_AR_West_Redraw", "Opt 1\nWest Redraw"),
    ("Option_1b_West_Redraw_Plus_TWI", "Opt 1b\nRedraw+TWI"),
    ("Option_2_Mothball_Swing_Reopen", "Opt 2\nSwing+Reopen"),
    ("Option_3a_With_B2_Cascade", "Opt 3a\n50/50+Port+B2"),
    ("Option_3b_Direct_West_No_Cascade", "Opt 3b\n50/50+NoB2"),
    ("Option_4_Alt_Closure_Mary_Woodward", "Opt 4\nClose MW"),
    ("Option_5A_Trigger_West_Redraw", "Opt 5A\nDelay→Redraw"),
    ("Option_5B_Trigger_Closure", "Opt 5B\nDelay→Close"),
)

SPLIT_GRADE_OPTION_ORDER: tuple[tuple[str, str], ...] = (
    ("Status_Quo_Baseline", "Status\nQuo"),
    ("Option_0_TTSD_Proposed_B2", "Opt 0\nTTSD B2\n(=5B)"),
    ("Option_1_Keep_AR_West_Redraw", "Opt 1\nWest Redraw\n(=5A)"),
    ("Option_1b_West_Redraw_Plus_TWI", "Opt 1b\nRedraw+\nTWI"),
    ("Option_2_Mothball_Swing_Reopen", "Opt 2\nSwing+\nReopen"),
    ("Option_3a_With_B2_Cascade", "Opt 3a\n50/50+\nPort+B2"),
    ("Option_3b_Direct_West_No_Cascade", "Opt 3b\n50/50+\nPort NoB2"),
    ("Option_4_Alt_Closure_Mary_Woodward", "Opt 4\nClose\nMW"),
)

SHORT_SCHOOL_CODES: dict[str, str] = {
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
    """Configure clean typography, spines, and grid styling for Milestone 3 figures."""
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["DejaVu Sans", "Helvetica", "Arial"],
            "font.size": 9.2,
            "axes.titlesize": 10.8,
            "axes.titleweight": "bold",
            "axes.labelsize": 9.2,
            "axes.edgecolor": "#CBD5E1",
            "axes.linewidth": 0.8,
            "xtick.labelsize": 8.2,
            "ytick.labelsize": 8.4,
            "legend.fontsize": 8.0,
            "figure.titlesize": 13.0,
            "figure.titleweight": "bold",
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "axes.grid": True,
            "grid.color": LIGHT_GRAY,
            "grid.linewidth": 0.6,
            "grid.alpha": 0.8,
            "text.parse_math": False,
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


def plot_policy_options_scorecard(
    processed_dir: Path = PROCESSED_DIR,
    figures_dir: Path = FIGURES_DIR,
) -> Path:
    """Figure 12: Options 0-5 (0, 1, 1b, 2, 3a, 3b, 4, 5A, 5B) multi-panel scorecard."""
    _apply_clean_style()

    po = pd.read_parquet(processed_dir / "v3_policy_options_comparison.parquet")
    sg = pd.read_parquet(processed_dir / "v3_split_grade_and_finance.parquet")
    lr = pd.read_parquet(processed_dir / "v3_long_range_2036_outlook.parquet")

    su31_base = po[
        (po["record_type"] == "school_utilization")
        & (po["fall_year"] == 2031)
        & (po["variant"] == "v2_Base")
    ].copy()
    su31_agg = po[
        (po["record_type"] == "school_utilization")
        & (po["fall_year"] == 2031)
        & (po["variant"] == "v2_Aggressive")
    ].copy()

    fin_df = sg[sg["record_type"] == "financial_10yr_tradeoff"].set_index("option_id")
    lr36_west = lr[
        (lr["fall_year"] == 2036) & (lr["canonical_school_name"] == "West-Side Total")
    ].set_index("scenario")

    fig = plt.figure(figsize=(17.6, 12.1))
    outer = gridspec.GridSpec(
        2,
        1,
        height_ratios=[1.18, 1.0],
        hspace=0.33,
        top=0.82,
        bottom=0.06,
        left=0.05,
        right=0.98,
    )
    ax_a = fig.add_subplot(outer[0])
    bottom_gs = gridspec.GridSpecFromSubplotSpec(
        1,
        3,
        subplot_spec=outer[1],
        width_ratios=[1.22, 0.92, 0.96],
        wspace=0.28,
    )
    ax_b1 = fig.add_subplot(bottom_gs[0])
    ax_b2 = fig.add_subplot(bottom_gs[1])
    ax_c = fig.add_subplot(bottom_gs[2])

    # --- PANEL A: 2031-32 Utilization (v2_Base + v2_Aggressive range) ---
    opt_ids = [oid for oid, _ in SCORECARD_OPTION_ORDER]
    opt_labels = [lbl for _, lbl in SCORECARD_OPTION_ORDER]
    x = np.arange(len(opt_ids), dtype=float)
    width = 0.19
    offsets = [-1.5 * width, -0.5 * width, 0.5 * width, 1.5 * width]
    series_specs = [
        ("Deer Creek", "Deer Creek (Effective Cap)", NAVY),
        ("Art Rutkin", "Art Rutkin (Cap 625)", TEAL),
        ("Alberta Rider", "Alberta Rider (Cap 500)", STEEL),
        ("Peak School", "District Peak School (Open)", ORANGE),
    ]

    for s_idx, (key, lbl, color) in enumerate(series_specs):
        bx = x + offsets[s_idx]
        base_vals: list[float] = []
        agg_vals: list[float] = []
        peak_codes: list[str] = []
        closed_flags: list[bool] = []
        dc_perm_vals: list[tuple[int, float, float]] = []

        for i, oid in enumerate(opt_ids):
            sub_b = su31_base[su31_base["option_id"] == oid]
            sub_a = su31_agg[su31_agg["option_id"] == oid]

            if key == "Peak School":
                open_b = sub_b[~sub_b["is_school_closed"].fillna(False)]
                open_a = sub_a[~sub_a["is_school_closed"].fillna(False)]
                top_b = open_b.sort_values("utilization_effective_pct", ascending=False).iloc[0]
                top_a = open_a.sort_values("utilization_effective_pct", ascending=False).iloc[0]
                base_vals.append(float(top_b["utilization_effective_pct"]))
                agg_vals.append(float(top_a["utilization_effective_pct"]))
                peak_codes.append(SHORT_SCHOOL_CODES[str(top_b["canonical_school_name"])])
                closed_flags.append(False)
            else:
                rb = sub_b[sub_b["canonical_school_name"] == key].iloc[0]
                ra = sub_a[sub_a["canonical_school_name"] == key].iloc[0]
                is_cl = bool(rb["is_school_closed"])
                base_vals.append(float(rb["utilization_effective_pct"]))
                agg_vals.append(float(ra["utilization_effective_pct"]))
                peak_codes.append("")
                closed_flags.append(is_cl)
                if (
                    key == "Deer Creek"
                    and float(rb["effective_operating_capacity"]) > float(rb["closure_functional_capacity"])
                ):
                    dc_perm_vals.append(
                        (i, float(rb["utilization_closure_pct"]), float(ra["utilization_closure_pct"]))
                    )

        base_arr = np.array(base_vals)
        agg_arr = np.array(agg_vals)
        delta_arr = np.maximum(0.0, agg_arr - base_arr)

        ax_a.bar(
            bx,
            base_arr,
            width=width * 0.90,
            color=color,
            alpha=0.90,
            edgecolor="white",
            linewidth=0.6,
            label=f"{lbl}: v2 Base",
            zorder=3,
        )
        ax_a.bar(
            bx,
            delta_arr,
            bottom=base_arr,
            width=width * 0.90,
            color=color,
            alpha=0.28,
            edgecolor=color,
            linewidth=0.8,
            hatch="///",
            label="v2 Base → v2 Aggressive Upside" if s_idx == 0 else None,
            zorder=3,
        )

        # Bar-top annotations with zero overlap
        for i in range(len(opt_ids)):
            if closed_flags[i]:
                ax_a.text(
                    bx[i],
                    3.0,
                    "Closed",
                    ha="center",
                    va="bottom",
                    rotation=90,
                    fontsize=6.9,
                    fontweight="bold",
                    color=CRIMSON,
                    zorder=5,
                )
            else:
                top_y = agg_arr[i]
                lbl_txt = (
                    f"{peak_codes[i]} {base_arr[i]:.0f}–{agg_arr[i]:.0f}%"
                    if key == "Peak School"
                    else f"{base_arr[i]:.1f}%"
                )
                is_dc_port = key == "Deer Creek" and opt_ids[i] in (
                    "Option_3a_With_B2_Cascade",
                    "Option_3b_Direct_West_No_Cascade",
                )
                if is_dc_port:
                    ax_a.text(
                        bx[i],
                        base_arr[i] * 0.50,
                        lbl_txt,
                        ha="center",
                        va="center",
                        rotation=90,
                        fontsize=7.2,
                        fontweight="bold",
                        color="white",
                        zorder=5,
                    )
                else:
                    ax_a.text(
                        bx[i],
                        top_y + 1.8,
                        lbl_txt,
                        ha="center",
                        va="bottom",
                        rotation=90,
                        fontsize=6.8,
                        fontweight="bold" if (base_arr[i] >= 95.0 or key == "Deer Creek") else "normal",
                        color=CRIMSON if base_arr[i] >= 100.0 else "#0F172A",
                        zorder=5,
                    )

        if dc_perm_vals:
            for i_dc, perm_b, perm_a in dc_perm_vals:
                ax_a.scatter(
                    [bx[i_dc]],
                    [perm_b],
                    marker="D",
                    s=42,
                    facecolor="white",
                    edgecolor=CRIMSON,
                    linewidth=1.6,
                    zorder=6,
                    label="Deer Creek ex-Portables (525 perm. cap)" if i_dc == dc_perm_vals[0][0] else None,
                )
                ax_a.annotate(
                    f"525 cap: {perm_b:.1f}%",
                    xy=(bx[i_dc], perm_b),
                    xytext=(bx[i_dc] - 0.16, perm_b + 17.5),
                    fontsize=6.9,
                    fontweight="bold",
                    color=CRIMSON,
                    ha="center",
                    bbox={"boxstyle": "round,pad=0.16", "facecolor": "white", "alpha": 0.92, "edgecolor": CRIMSON, "lw": 0.7},
                    arrowprops={"arrowstyle": "->", "color": CRIMSON, "lw": 0.9},
                    zorder=7,
                )

    ax_a.axhline(85, color=GOLD, linestyle="--", linewidth=1.2, label="85% Pressure", zorder=2)
    ax_a.axhline(95, color=ORANGE, linestyle=":", linewidth=1.4, label="95% Crowding", zorder=2)
    ax_a.axhline(100, color=CRIMSON, linestyle="-", linewidth=1.3, alpha=0.85, label="100% Cap", zorder=2)

    # Status Quo reference badge in Panel A
    sq_b = su31_base[su31_base["option_id"] == "Status_Quo_Baseline"].set_index("canonical_school_name")
    sq_text = (
        f"Status Quo 2031-32 Ref (No Redraw): "
        f"AR {sq_b.loc['Alberta Rider', 'utilization_effective_pct']:.1f}% | "
        f"Art {sq_b.loc['Art Rutkin', 'utilization_effective_pct']:.1f}% | "
        f"DC {sq_b.loc['Deer Creek', 'utilization_effective_pct']:.1f}% | "
        f"Peak BP {sq_b.loc['Bridgeport', 'utilization_effective_pct']:.1f}%"
    )
    ax_a.text(
        0.995,
        0.96,
        sq_text,
        transform=ax_a.transAxes,
        ha="right",
        va="top",
        fontsize=7.6,
        color="#0F172A",
        bbox={"boxstyle": "round,pad=0.28", "facecolor": "#F8FAFC", "edgecolor": "#CBD5E1"},
    )

    ax_a.set_xticks(x)
    ax_a.set_xticklabels(opt_labels, fontsize=8.2)
    ax_a.set_xlim(-0.55, len(opt_ids) - 0.45)
    ax_a.set_ylim(0, 146)
    ax_a.set_ylabel("2031-32 Effective Utilization (%)")
    ax_a.set_title(
        "A. 2031-32 Capacity Utilization Across Options 0–5 (v2 Base Solid + v2 Aggressive Upside Hatched)",
        loc="left",
        pad=46,
    )
    ax_a.legend(
        loc="lower left",
        bbox_to_anchor=(0.0, 1.02),
        ncol=5,
        fontsize=7.5,
        frameon=True,
        framealpha=0.96,
        edgecolor="#CBD5E1",
    )
    _despine(ax_a)

    # --- PANEL B1: 2028-29 Reassigned Students vs 10-Yr Net True Site+Bond Value (Ex-Replacement) ---
    scatter_offsets: dict[str, tuple[float, float, str]] = {
        "Option_0_TTSD_Proposed_B2": (-16, -2.5, "right"),
        "Option_1_Keep_AR_West_Redraw": (16, 1.8, "left"),
        "Option_1b_West_Redraw_Plus_TWI": (-14, 2.0, "right"),
        "Option_2_Mothball_Swing_Reopen": (-16, -2.0, "right"),
        "Option_3a_With_B2_Cascade": (-16, 1.8, "right"),
        "Option_3b_Direct_West_No_Cascade": (16, 1.8, "left"),
        "Option_4_Alt_Closure_Mary_Woodward": (28, 3.0, "left"),
        "Option_5A_Trigger_West_Redraw": (18, -2.5, "left"),
        "Option_5B_Trigger_Closure": (18, 2.0, "left"),
    }
    short_tag_map: dict[str, str] = {
        "Option_0_TTSD_Proposed_B2": "Opt 0 (+$7.44M)",
        "Option_1_Keep_AR_West_Redraw": "Opt 1 ($0.00M)",
        "Option_1b_West_Redraw_Plus_TWI": "Opt 1b ($0.00M)",
        "Option_2_Mothball_Swing_Reopen": "Opt 2 (+$2.05M)",
        "Option_3a_With_B2_Cascade": "Opt 3a (+$8.59M)",
        "Option_3b_Direct_West_No_Cascade": "Opt 3b (+$7.44M)",
        "Option_4_Alt_Closure_Mary_Woodward": "Opt 4 (-$18.51M)",
        "Option_5A_Trigger_West_Redraw": "Opt 5A ($0.00M; 29-30)",
        "Option_5B_Trigger_Closure": "Opt 5B (+$3.90M; 30-31)",
    }

    ax_b1.axhline(0.0, color=SLATE, linewidth=1.0, linestyle="--", alpha=0.75, zorder=1)
    used_cats: set[str] = set()
    for oid, _ in SCORECARD_OPTION_ORDER:
        r = fin_df.loc[oid]
        reass = float(r["reassigned_students_2028_29"])
        net_ex = float(r["net_10yr_true_savings_ex_replacement_usd"]) / 1e6
        rep_risk = float(r["replacement_school_capital_risk_if_disposed_usd"]) / 1e6
        bond_str = float(r["bond_2025_stranded_exposure_usd"]) / 1e6

        if bond_str > 0:
            marker, col, cat_lbl = "^", ORANGE, "MW Closed ($25M Bond Exposure)"
        elif rep_risk > 0:
            marker, col, cat_lbl = "D", CRIMSON, "AR Closed (-$50M Repl. Risk)"
        else:
            marker, col, cat_lbl = "o", TEAL, "AR Retained ($50M Option Kept)"

        ax_b1.scatter(
            [reass],
            [net_ex],
            s=82,
            marker=marker,
            color=col,
            edgecolor="white",
            linewidth=1.0,
            label=cat_lbl if cat_lbl not in used_cats else None,
            zorder=4,
        )
        used_cats.add(cat_lbl)

        dx, dy, ha = scatter_offsets[oid]
        ax_b1.annotate(
            short_tag_map[oid],
            xy=(reass, net_ex),
            xytext=(reass + dx, net_ex + dy),
            fontsize=7.3,
            fontweight="bold" if oid in ("Option_0_TTSD_Proposed_B2", "Option_1_Keep_AR_West_Redraw", "Option_2_Mothball_Swing_Reopen") else "normal",
            color=col if rep_risk > 0 or bond_str > 0 else "#0F172A",
            ha=ha,
            va="center",
            arrowprops={"arrowstyle": "-", "color": "#94A3B8", "lw": 0.75},
            zorder=5,
        )

    ax_b1.set_xlim(-65, 965)
    ax_b1.set_ylim(-24.5, 14.0)
    ax_b1.set_xlabel("2028-29 Reassigned Students (v2 Base)")
    ax_b1.set_ylabel("10-Yr Net Value Ex-Replacement ($M)")
    ax_b1.set_title("B1. Disruption vs. 10-Yr Net Site+Bond Value (Ex-Repl.)", loc="left")
    ax_b1.legend(loc="lower left", fontsize=7.2, frameon=True, framealpha=0.95, edgecolor="#CBD5E1")
    _despine(ax_b1)

    # --- PANEL B2: 10-Yr Replacement-Adjusted Value ($M, incl. $50M AR Capital Risk) ---
    rev_opts = list(reversed(SCORECARD_OPTION_ORDER))
    y_b2 = np.arange(len(rev_opts), dtype=float)
    b2_labels = [lbl.replace("\n", " ") for _, lbl in rev_opts]

    ex_vals = np.array([float(fin_df.loc[oid, "net_10yr_true_savings_ex_replacement_usd"]) / 1e6 for oid, _ in rev_opts])
    rep_vals = np.array([-float(fin_df.loc[oid, "replacement_school_capital_risk_if_disposed_usd"]) / 1e6 for oid, _ in rev_opts])
    tot_vals = ex_vals + rep_vals

    ax_b2.axvline(0.0, color=SLATE, linewidth=1.0, linestyle="--", alpha=0.8, zorder=2)
    ex_colors = [TEAL if v > 0 else (ORANGE if v < 0 else SLATE) for v in ex_vals]
    ax_b2.barh(y_b2, ex_vals, height=0.58, color=ex_colors, alpha=0.90, edgecolor="white", label="Ex-Replacement Net ($M)", zorder=3)
    ax_b2.barh(
        y_b2,
        rep_vals,
        height=0.58,
        color=CRIMSON,
        alpha=0.25,
        edgecolor=CRIMSON,
        hatch="///",
        label="-$50M AR Replacement Risk",
        zorder=3,
    )

    for idx, (tot, exv, repv) in enumerate(zip(tot_vals, ex_vals, rep_vals)):
        if repv < 0:
            ax_b2.text(
                tot - 1.2,
                y_b2[idx],
                f"{tot:+.1f}M",
                ha="right",
                va="center",
                fontsize=7.4,
                fontweight="bold",
                color=CRIMSON,
            )
        elif exv < 0:
            ax_b2.text(
                tot - 1.2,
                y_b2[idx],
                f"{tot:+.1f}M",
                ha="right",
                va="center",
                fontsize=7.4,
                fontweight="bold",
                color=ORANGE,
            )
        else:
            txt = f"{exv:+.2f}M (Retains $50M)" if exv > 0 else "$0.0M (Retains $50M)"
            ax_b2.text(
                max(exv, 0.0) + 1.2,
                y_b2[idx],
                txt,
                ha="left",
                va="center",
                fontsize=7.1,
                fontweight="bold" if exv > 0 else "normal",
                color=TEAL if exv > 0 else "#334155",
            )

    ax_b2.set_yticks(y_b2)
    ax_b2.set_yticklabels(b2_labels, fontsize=7.6)
    ax_b2.set_xlim(-60, 44)
    ax_b2.set_xlabel("10-Yr Net Value Incl. Replacement Risk ($M)")
    ax_b2.set_title("B2. Replacement-Adjusted 10-Yr Net Value", loc="left")
    ax_b2.legend(loc="lower right", fontsize=7.1, frameon=True, framealpha=0.95, edgecolor="#CBD5E1")
    _despine(ax_b2)

    # --- PANEL C: 2036-37 West-Side Headroom / Deficit With vs Without AR ---
    scens = ["Low", "Base", "High"]
    xc = np.arange(len(scens), dtype=float)
    wc = 0.34
    with_ar = np.array([float(lr36_west.loc[s, "headroom_with_ar"]) for s in scens])
    no_ar = np.array([float(lr36_west.loc[s, "headroom_without_ar"]) for s in scens])
    util_with = np.array([float(lr36_west.loc[s, "utilization_with_ar_pct"]) for s in scens])
    util_no = np.array([float(lr36_west.loc[s, "utilization_without_ar_pct"]) for s in scens])

    ax_c.axhline(0.0, color="#0F172A", linewidth=1.1, zorder=2)
    bars_w = ax_c.bar(
        xc - wc / 2,
        with_ar,
        width=wc,
        color=TEAL,
        alpha=0.90,
        edgecolor="white",
        label="Keep AR Open (West Cap = 2,100)",
        zorder=3,
    )
    no_colors = [GOLD if v >= 0 else CRIMSON for v in no_ar]
    bars_n = ax_c.bar(
        xc + wc / 2,
        no_ar,
        width=wc,
        color=no_colors,
        alpha=0.90,
        edgecolor="white",
        label="Close AR Permanently (West Cap = 1,600)",
        zorder=3,
    )

    for i in range(len(scens)):
        ax_c.text(
            xc[i] - wc / 2,
            with_ar[i] + 18,
            f"{with_ar[i]:+.0f}\n({util_with[i]:.1f}%)",
            ha="center",
            va="bottom",
            fontsize=7.6,
            fontweight="bold",
            color=NAVY,
        )
        y_pos = no_ar[i] + 18 if no_ar[i] >= 0 else no_ar[i] - 20
        va_n = "bottom" if no_ar[i] >= 0 else "top"
        ax_c.text(
            xc[i] + wc / 2,
            y_pos,
            f"{no_ar[i]:+.0f}\n({util_no[i]:.1f}%)",
            ha="center",
            va=va_n,
            fontsize=7.6,
            fontweight="bold",
            color=CRIMSON if no_ar[i] < 0 else "#92400E",
        )

    unbuilt_base_u = float(lr36_west.loc["Base", "unbuilt_concept_units_post_2036"])
    unbuilt_base_k5 = float(lr36_west.loc["Base", "unbuilt_concept_k5_post_2036_est"])
    ax_c.text(
        0.03,
        0.04,
        f"Post-2036 Unbuilt Concept Backlog (Base):\n{unbuilt_base_u:,.0f} RT 2.0 + KT units (~{unbuilt_base_k5:,.0f} add'l K-5)",
        transform=ax_c.transAxes,
        ha="left",
        va="bottom",
        fontsize=7.2,
        color="#0F172A",
        bbox={"boxstyle": "round,pad=0.25", "facecolor": "#FFF8E7", "edgecolor": "#F59E0B", "alpha": 0.95},
    )

    scen_lbls = [
        "Low Concept\n(15% built\n32-36)",
        "Base Concept\n(30% built\n32-36)",
        "High Concept\n(~59% built\n27-36)",
    ]
    ax_c.set_xticks(xc)
    ax_c.set_xticklabels(scen_lbls, fontsize=8.0)
    ax_c.set_ylim(-515, 725)
    ax_c.set_ylabel("2036-37 West-Side Seat Headroom / Deficit")
    ax_c.set_title("C. 2036-37 West-Side Balance (RT 2.0 + KT)", loc="left")
    # Custom legend handle for "Close AR" using crimson
    legend_c = [
        mpatches.Patch(color=TEAL, label="Keep AR Open (Cap 2,100)"),
        mpatches.Patch(color=CRIMSON, label="Close AR (Cap 1,600; Deficit < 0)"),
    ]
    ax_c.legend(handles=legend_c, loc="upper right", fontsize=7.3, frameon=True, framealpha=0.95, edgecolor="#CBD5E1")
    _despine(ax_c)

    fig.suptitle(
        "TTSD Policy Options 0–5 Scorecard: 2031-32 Utilization, 10-Yr Financial Tradeoffs & 2036-37 West-Side Balance",
        y=0.965,
    )
    fig.text(
        0.012,
        0.012,
        "Sources: v3_policy_options_comparison.parquet, v3_split_grade_and_finance.parquet, v3_long_range_2036_outlook.parquet (data_status='scenario_estimate'). "
        "10-yr net true savings decompose TTSD's $1.095M/yr headline into $721k/yr true site+facility savings (offset in 2 swing yrs) + $2.5M portable avoidance - DC portable/bond/reopen risks.",
        fontsize=7.6,
        color=SLATE,
    )

    return _save_fig(fig, figures_dir / "12_policy_options_scorecard_2031_36.png")


def plot_split_grade_and_long_range_2036(
    processed_dir: Path = PROCESSED_DIR,
    figures_dir: Path = FIGURES_DIR,
) -> Path:
    """Figure 13: Split-grade pressure & section efficiency (2031-32) + extended 2026-2036 West-Side trajectory."""
    _apply_clean_style()

    sg = pd.read_parquet(processed_dir / "v3_split_grade_and_finance.parquet")
    v2f = pd.read_parquet(processed_dir / "v2_forecast_k5_summary.parquet")
    lr = pd.read_parquet(processed_dir / "v3_long_range_2036_outlook.parquet")
    fc = json.loads((processed_dir / "closure_factcheck_results.json").read_text(encoding="utf-8"))

    sg_sum = sg[
        (sg["record_type"] == "split_grade_option_summary")
        & (sg["fall_year"] == 2031)
        & (sg["variant"] == "v2_Base")
    ].set_index("option_id")

    fig = plt.figure(figsize=(17.2, 8.6))
    outer = gridspec.GridSpec(
        1,
        2,
        width_ratios=[1.05, 1.15],
        wspace=0.22,
        top=0.87,
        bottom=0.11,
        left=0.05,
        right=0.98,
    )
    left_gs = gridspec.GridSpecFromSubplotSpec(
        2,
        1,
        subplot_spec=outer[0],
        height_ratios=[1.0, 1.05],
        hspace=0.18,
    )
    ax_a1 = fig.add_subplot(left_gs[0])
    ax_a2 = fig.add_subplot(left_gs[1], sharex=ax_a1)
    ax_b = fig.add_subplot(outer[1])

    # --- PANEL A (Top & Bottom): Split-Grade Pressure, Sections Required, Implied Mean Class Size ---
    opt_ids = [oid for oid, _ in SPLIT_GRADE_OPTION_ORDER]
    opt_labels = [lbl for _, lbl in SPLIT_GRADE_OPTION_ORDER]
    xa = np.arange(len(opt_ids), dtype=float)

    press = np.array([float(sg_sum.loc[oid, "split_grade_pressure_score"]) for oid in opt_ids])
    over_rms = np.array([int(sg_sum.loc[oid, "schools_over_functional_rooms_count"]) for oid in opt_ids])
    secs = np.array([int(sg_sum.loc[oid, "sections_single_grade_ceil25"]) for oid in opt_ids])
    mean_cs = np.array([float(sg_sum.loc[oid, "implied_mean_class_size"]) for oid in opt_ids])
    awk_cnt = np.array([int(sg_sum.loc[oid, "awkward_remainder_grades_count"]) for oid in opt_ids])

    bar_cols = [TEAL if r <= 1 else (ORANGE if r == 2 else CRIMSON) for r in over_rms]
    ax_a1.bar(xa, press, width=0.58, color=bar_cols, alpha=0.88, edgecolor="white", zorder=3)
    for i in range(len(opt_ids)):
        ax_a1.text(
            xa[i],
            press[i] + 1.0,
            f"{press[i]:.1f}\n({over_rms[i]} sch>rm)",
            ha="center",
            va="bottom",
            fontsize=7.2,
            fontweight="bold",
            color=CRIMSON if over_rms[i] >= 3 else ("#0F172A"),
        )
    ax_a1.set_ylim(0, 52)
    ax_a1.set_ylabel("Split-Grade Pressure Score")
    ax_a1.set_title(
        "A. 2031-32 Split-Grade Risk, Sections Required & Class Size (v2 Base, <=25/Class)",
        loc="left",
    )
    plt.setp(ax_a1.get_xticklabels(), visible=False)
    legend_a1 = [
        mpatches.Patch(color=TEAL, label="1 School > Functional Rooms"),
        mpatches.Patch(color=ORANGE, label="2 Schools > Functional Rooms"),
        mpatches.Patch(color=CRIMSON, label="3 Schools > Functional Rooms"),
    ]
    ax_a1.legend(handles=legend_a1, loc="upper right", fontsize=7.1, frameon=True, framealpha=0.95, edgecolor="#CBD5E1")
    _despine(ax_a1)

    # Bottom A2: Single-Grade Sections Required (bars) + Implied Mean Class Size (twin line)
    bars_sec = ax_a2.bar(
        xa,
        secs,
        width=0.55,
        color=STEEL,
        alpha=0.78,
        edgecolor="white",
        label="Single-Grade Sections Required (Left)",
        zorder=3,
    )
    ax_a2.set_ylim(188, 213.5)
    ax_a2.set_ylabel("Single-Grade Sections (<=25 Cap)", color=NAVY)
    ax_a2.tick_params(axis="y", colors=NAVY)

    for i in range(len(opt_ids)):
        ax_a2.text(
            xa[i],
            189.2,
            f"{secs[i]} sec\n({awk_cnt[i]} awk)",
            ha="center",
            va="bottom",
            fontsize=6.9,
            fontweight="bold",
            color="white",
            zorder=4,
        )

    ax_a2_r = ax_a2.twinx()
    ax_a2_r.grid(False)
    l_cs, = ax_a2_r.plot(
        xa,
        mean_cs,
        color=CRIMSON,
        marker="o",
        markersize=6.2,
        linewidth=2.2,
        label="Implied Mean Class Size (Right)",
        zorder=5,
    )
    ax_a2_r.set_ylim(20.1, 22.35)
    ax_a2_r.set_ylabel("Implied Mean Class Size (Students)", color=CRIMSON)
    ax_a2_r.tick_params(axis="y", colors=CRIMSON)
    ax_a2_r.spines["top"].set_visible(False)

    for i in range(len(opt_ids)):
        dy_cs = 0.08 if mean_cs[i] >= 21.3 else 0.09
        ax_a2_r.text(
            xa[i],
            mean_cs[i] + dy_cs,
            f"{mean_cs[i]:.2f}",
            ha="center",
            va="bottom",
            fontsize=7.3,
            fontweight="bold",
            color=CRIMSON,
            bbox={"boxstyle": "round,pad=0.12", "facecolor": "white", "alpha": 0.85, "edgecolor": "none"},
            zorder=6,
        )

    ax_a2.set_xticks(xa)
    ax_a2.set_xticklabels(opt_labels, fontsize=7.7)
    ax_a2.set_xlim(-0.55, len(opt_ids) - 0.45)
    _despine(ax_a2, keep_right=True)

    handles_a2 = [bars_sec, l_cs]
    labels_a2 = [h.get_label() for h in handles_a2]
    ax_a2.legend(handles_a2, labels_a2, loc="upper right", fontsize=7.2, frameon=True, framealpha=0.95, edgecolor="#CBD5E1")

    # --- PANEL B: Extended 2026-27 to 2036-37 West-Side 4-School Trajectory ---
    west_4 = ["Alberta Rider", "Art Rutkin", "Deer Creek", "Mary Woodward"]
    v2_west_sum = (
        v2f[(v2f["entity_level"] == "school") & (v2f["canonical_school_name"].isin(west_4))]
        .groupby(["variant", "fall_year"])["point_forecast"]
        .sum()
    )
    lr_west = lr[lr["canonical_school_name"] == "West-Side Total"].set_index(["scenario", "fall_year"])

    yrs_full = list(range(2026, 2037))

    def _stitch_series(v2_var: str, lr_scen: str | None = None, col_lr: str = "projected_enrollment") -> np.ndarray:
        vals = []
        for y in yrs_full:
            if y <= 2031:
                vals.append(float(v2_west_sum.loc[(v2_var, y)]))
            else:
                assert lr_scen is not None
                vals.append(float(lr_west.loc[(lr_scen, y), col_lr]))
        return np.array(vals)

    y_v1 = np.array(
        [
            float(v2_west_sum.loc[("v1_Base", y)])
            if y <= 2031
            else float(lr_west.loc[("Base", y), "v1_demographic_baseline"])
            for y in yrs_full
        ]
    )
    y_low = _stitch_series("v2_Conservative", "Low")
    y_base = _stitch_series("v2_Base", "Base")
    y_high = _stitch_series("v2_Aggressive", "High")

    # TTSD unpublished p.54 trajectory (2028-29..2036-37 across Art Rutkin + Deer Creek + Mary Woodward)
    map02 = next(
        c for c in fc["claims_audit"] if c["claim_id"] == "map_02_post_closure_projections_2028_to_2036"
    )
    west_p54_schools = {"Art Rutkin", "Deer Creek", "Mary Woodward"}
    p54_yrs = list(range(2028, 2037))
    p54_sy = [f"{y}-{str(y + 1)[-2:]}" for y in p54_yrs]
    p54_vals = np.array(
        [
            sum(
                float(s_obj[sy])
                for s_obj in map02["claimed_values"]["schools"]
                if s_obj["school"] in west_p54_schools
            )
            for sy in p54_sy
        ]
    )

    ax_b.axvspan(2031.0, 2036.4, color="#F8FAFC", alpha=0.95, zorder=0)
    ax_b.axvline(2031.0, color=SLATE, linestyle="--", linewidth=1.1, alpha=0.8, zorder=2)
    ax_b.text(
        2028.5,
        2148,
        "Active Pipeline (v2, 2026-32)",
        ha="center",
        va="top",
        fontsize=7.8,
        fontweight="bold",
        color=SLATE,
    )
    ax_b.text(
        2033.6,
        2148,
        "RT 2.0 + KT Concept\nPhasing (2032-37)",
        ha="center",
        va="top",
        fontsize=7.8,
        fontweight="bold",
        color=NAVY,
    )

    ax_b.fill_between(yrs_full, y_low, y_high, color=STEEL, alpha=0.14, label="Low–High Concept Pacing Band", zorder=2)
    ax_b.plot(yrs_full, y_v1, color=SLATE, linestyle=":", linewidth=1.8, label="v1 Demographic Baseline (Ex-Excess Housing)", zorder=3)
    ax_b.plot(yrs_full, y_low, color=TEAL, linestyle="--", linewidth=1.9, marker="s", markersize=3.8, label="Low Concept Pacing (15% built 32-36)", zorder=4)
    ax_b.plot(yrs_full, y_base, color=NAVY, linestyle="-", linewidth=2.6, marker="o", markersize=4.6, label="Base Concept Pacing (30% built 32-36)", zorder=5)
    ax_b.plot(yrs_full, y_high, color=ORANGE, linestyle="--", linewidth=2.1, marker="^", markersize=4.2, label="High Concept Pacing (~59% built 27-36)", zorder=4)
    ax_b.plot(
        p54_yrs,
        p54_vals,
        color=CRIMSON,
        linestyle="-.",
        linewidth=2.0,
        marker="D",
        markersize=4.3,
        label="TTSD Unpublished p. 54 (AR Closed)",
        zorder=5,
    )

    # Capacity thresholds
    ax_b.axhline(2100, color=EMERALD, linestyle="--", linewidth=1.5, zorder=2)
    ax_b.text(
        2026.15,
        2108,
        "4-School West Cap (AR Open = 2,100)",
        fontsize=7.7,
        fontweight="bold",
        color=EMERALD,
        va="bottom",
    )
    ax_b.axhline(1600, color=CRIMSON, linestyle="-", linewidth=1.6, alpha=0.88, zorder=2)
    ax_b.text(
        2026.15,
        1610,
        "3-School West Cap (AR Closed = 1,600)",
        fontsize=7.7,
        fontweight="bold",
        color=CRIMSON,
        va="bottom",
    )

    # End-of-horizon 2036-37 direct labels with clean spacing
    ax_b.annotate(
        f"High: {y_high[-1]:,.0f}\n(125.1% of 1,600 | 95.3% of 2,100)",
        xy=(2036, y_high[-1]),
        xytext=(2035.75, y_high[-1] + 55),
        ha="right",
        va="bottom",
        fontsize=7.3,
        fontweight="bold",
        color=ORANGE,
        arrowprops={"arrowstyle": "-", "color": ORANGE, "lw": 0.9},
        zorder=6,
    )
    ax_b.annotate(
        f"Base: {y_base[-1]:,.0f}\n(104.6% of 1,600 [-74] | 79.7% of 2,100)",
        xy=(2036, y_base[-1]),
        xytext=(2034.85, 1795),
        ha="center",
        va="bottom",
        fontsize=7.3,
        fontweight="bold",
        color=NAVY,
        bbox={"boxstyle": "round,pad=0.20", "facecolor": "white", "alpha": 0.90, "edgecolor": NAVY},
        arrowprops={"arrowstyle": "->", "color": NAVY, "lw": 0.9},
        zorder=6,
    )
    ax_b.annotate(
        f"Low: {y_low[-1]:,.0f} (95.1% of 1,600)",
        xy=(2036, y_low[-1]),
        xytext=(2034.4, 1460),
        ha="center",
        va="top",
        fontsize=7.2,
        fontweight="bold",
        color=TEAL,
        arrowprops={"arrowstyle": "-", "color": TEAL, "lw": 0.8},
        zorder=6,
    )
    ax_b.annotate(
        f"TTSD p. 54: {p54_vals[-1]:,.0f}\n(85.1% of 1,600)",
        xy=(2036, p54_vals[-1]),
        xytext=(2034.5, 1300),
        ha="center",
        va="top",
        fontsize=7.2,
        fontweight="bold",
        color=CRIMSON,
        arrowprops={"arrowstyle": "-", "color": CRIMSON, "lw": 0.8},
        zorder=6,
    )
    ax_b.text(
        2035.9,
        y_v1[-1] - 28,
        f"v1 Demo: {y_v1[-1]:,.0f}",
        ha="right",
        va="top",
        fontsize=7.1,
        color=SLATE,
    )

    ax_b.set_xticks(yrs_full)
    ax_b.set_xticklabels([f"{y}-{str(y + 1)[-2:]}" for y in yrs_full], rotation=28, ha="right", fontsize=7.9)
    ax_b.set_xlim(2025.8, 2036.45)
    ax_b.set_ylim(1120, 2190)
    ax_b.set_ylabel("West-Side 4-School K-5 Headcount")
    ax_b.set_title("B. Extended 2026-27 to 2036-37 West-Side Trajectory vs. Cap & TTSD p. 54", loc="left")
    ax_b.legend(
        loc="upper left",
        bbox_to_anchor=(0.01, 0.92),
        fontsize=7.3,
        frameon=True,
        framealpha=0.95,
        edgecolor="#CBD5E1",
    )
    _despine(ax_b)

    fig.suptitle(
        "Split-Grade Classroom Efficiency (2031-32) & Long-Range West-Side Growth Through 2036-37",
        y=0.955,
    )
    fig.text(
        0.012,
        0.012,
        "Sources: v3_split_grade_and_finance.parquet, v2_forecast_k5_summary.parquet, v3_long_range_2036_outlook.parquet, closure_factcheck_results.json (p. 54 benchmark). "
        "Note: All options have 0 grades <38 students in 2031-32 v2 Base; Panel B reflects RT 2.0 (3,000-4,500 units) + KT concept (2,000-2,500 units) at FLO SGR 0.1215-0.1450.",
        fontsize=7.6,
        color=SLATE,
    )

    return _save_fig(fig, figures_dir / "13_split_grade_and_long_range_2036.png")


def generate_v3_figures(
    processed_dir: Path = PROCESSED_DIR,
    figures_dir: Path = FIGURES_DIR,
) -> list[Path]:
    """Generate both Milestone 3 (v3) board-ready 300-DPI PNG figures."""
    return [
        plot_policy_options_scorecard(processed_dir=processed_dir, figures_dir=figures_dir),
        plot_split_grade_and_long_range_2036(processed_dir=processed_dir, figures_dir=figures_dir),
    ]


if __name__ == "__main__":
    paths = generate_v3_figures()
    for p in paths:
        print(f"Generated {p} ({p.stat().st_size:,} bytes)")
