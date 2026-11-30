from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, GRADES_K5, PROCESSED_DIR

GRADE_PAIRS: Final[tuple[tuple[str, str], ...]] = (
    ("K", "1"),
    ("1", "2"),
    ("2", "3"),
    ("3", "4"),
    ("4", "5"),
)
TRANSITION_KEYS: Final[tuple[str, ...]] = tuple(f"{a}->{b}" for a, b in GRADE_PAIRS)

MODEL_NAMES: Final[tuple[str, ...]] = (
    "naive_flat",
    "naive_district_gpr",
    "gpr_recent_3yr",
    "gpr_ex_covid_5yr",
    "gpr_empirical_bayes",
)

# Fall years where each school experienced a documented boundary redraw
# (ClosureBoundaryReport11526.pdf p. 42 & FLO memos; verified by Wave 1).
SCHOOL_BREAK_YEARS: Final[dict[str, tuple[int, ...]]] = {
    "Alberta Rider": (2013, 2023),
    "Art Rutkin": (2023, 2025),
    "Bridgeport": (2024,),
    "Charles F. Tigard": (2015, 2016),
    "Deer Creek": (2025,),
    "Durham": (2024,),
    "Edward Byrom": (2013,),
    "James Templeton": (),
    "Mary Woodward": (2013, 2025),
    "Metzger": (2015, 2016),
    "Tualatin": (2013,),
}

SCHOOL_TO_CLUSTER: Final[dict[str, str]] = {
    "Alberta Rider": "west_side_super_zone",
    "Art Rutkin": "west_side_super_zone",
    "Deer Creek": "west_side_super_zone",
    "Mary Woodward": "west_side_super_zone",
    "Bridgeport": "durham_bridgeport",
    "Durham": "durham_bridgeport",
    "Charles F. Tigard": "central_east_cluster",
    "Edward Byrom": "central_east_cluster",
    "James Templeton": "central_east_cluster",
    "Metzger": "central_east_cluster",
    "Tualatin": "central_east_cluster",
}

CLUSTER_MIN_VALID_YEAR: Final[dict[str, int]] = {
    "west_side_super_zone": 2013,
    "durham_bridgeport": 2009,
    "central_east_cluster": 2016,
}

SUPER_ZONE_MEMBERS: Final[dict[str, tuple[str, ...]]] = {
    "west_side_super_zone": ("Alberta Rider", "Art Rutkin", "Deer Creek", "Mary Woodward"),
    "durham_bridgeport": ("Bridgeport", "Durham"),
}


@dataclass(frozen=True)
class ModelInputs:
    obs_school_grade: pd.DataFrame  # MultiIndex (canonical_school_name, fall_year) x K..5
    obs_district_grade: pd.DataFrame  # Index fall_year x K..5
    annual_births: pd.Series  # Index calendar birth year
    oha_county_births: pd.Series  # Index calendar birth year (Washington + Clackamas)
    psu_vintages: pd.DataFrame
    prelim_2026_27: pd.DataFrame
    non_neighborhood_k5_2025: float


def load_model_inputs(processed_dir: Path = PROCESSED_DIR) -> ModelInputs:
    """Load Wave 1 processed datasets without mixing preliminary 2026-27 into ODE panel."""
    oe = pd.read_parquet(processed_dir / "observed_enrollment.parquet")
    ne = oe[(oe["school_category"] == "neighborhood_elem") & (oe["grade"].isin(GRADES_K5))].copy()
    obs_school_grade = (
        ne.pivot_table(
            index=["canonical_school_name", "fall_year"],
            columns="grade",
            values="enrollment",
            aggfunc="sum",
        )[list(GRADES_K5)]
        .astype(float)
        .sort_index()
    )
    obs_district_grade = obs_school_grade.groupby("fall_year").sum().sort_index()

    pbc = pd.read_parquet(processed_dir / "psu_births_and_capture.parquet")
    ab_df = pbc[pbc["record_type"] == "annual_births"].drop_duplicates("period_year")
    annual_births = (
        ab_df.set_index("period_year")["value"].astype(float).sort_index()
    )

    ob = pd.read_parquet(processed_dir / "oha_births.parquet")
    oha_county_births = (
        ob[ob["geo_type"] == "county"]
        .groupby("year")["births"]
        .sum()
        .astype(float)
        .sort_index()
    )

    psu_vintages = pd.read_parquet(processed_dir / "psu_vintages.parquet")
    prelim_2026_27 = pd.read_parquet(processed_dir / "prelim_2026_27_enrollment.parquet")
    rec = pd.read_parquet(processed_dir / "district_k5_reconciliation.parquet")
    rec_25 = rec[rec["fall_year"] == 2025].iloc[0]
    non_nb_25 = float(
        (rec_25["charter_k5"] or 0.0)
        + (rec_25["virtual_k5"] or 0.0)
        + (rec_25["other_k5"] or 0.0)
    )

    return ModelInputs(
        obs_school_grade=obs_school_grade,
        obs_district_grade=obs_district_grade,
        annual_births=annual_births,
        oha_county_births=oha_county_births,
        psu_vintages=psu_vintages,
        prelim_2026_27=prelim_2026_27,
        non_neighborhood_k5_2025=non_nb_25,
    )


def build_causal_births(
    annual_births: pd.Series,
    oha_county_births: pd.Series,
    origin_year: int,
    max_birth_year_needed: int | None = None,
) -> pd.Series:
    """Construct strictly causal t-5 TTSD birth series as of `origin_year`.

    Uses TTSD calendar-year births observed strictly prior to `origin_year`
    (capped at `min(origin_year - 1, 2020)`), extended forward through
    `min(origin_year, 2025)` via OHA Washington+Clackamas county birth growth.
    Any birth year beyond available OHA data (e.g. 2026 for 2031-32 K) holds
    the latest available birth level flat.
    """
    cutoff_ttsd = min(origin_year - 1, int(annual_births.index.max()))
    s = annual_births[annual_births.index <= cutoff_ttsd].copy().astype(float)
    max_oha = min(origin_year, int(oha_county_births.index.max()))
    last_ttsd = int(s.index.max())
    for yr in range(last_ttsd + 1, max_oha + 1):
        growth = float(oha_county_births.loc[yr] / oha_county_births.loc[yr - 1])
        s.loc[yr] = float(s.loc[yr - 1]) * growth
    horizon_end = max_birth_year_needed if max_birth_year_needed is not None else origin_year + 1
    for yr in range(max_oha + 1, horizon_end + 1):
        s.loc[yr] = float(s.loc[yr - 1])
    return s.sort_index()


def is_school_boundary_stable(school: str, origin_year: int, target_year: int) -> bool:
    """Return True iff `school` existed at `origin_year` and had no boundary break in (origin, target]."""
    if school == "Art Rutkin" and origin_year < 2023:
        return False
    for brk in SCHOOL_BREAK_YEARS.get(school, ()):
        if origin_year < brk <= target_year:
            return False
    return True


def is_super_zone_boundary_stable(zone_id: str, origin_year: int, target_year: int) -> bool:
    """Return True iff `zone_id` is boundary-invariant from `origin_year` through `target_year`."""
    min_yr = CLUSTER_MIN_VALID_YEAR[zone_id]
    return origin_year >= min_yr and target_year >= origin_year


def _weighted_mean_and_var(
    years: list[int],
    values: np.ndarray,
    origin_year: int,
    decay: float,
) -> tuple[float, float | None, float]:
    ws = np.array([decay ** (origin_year - y) for y in years], dtype=float)
    ws /= ws.sum()
    r_bar = float(np.sum(ws * values))
    k_eff = float(1.0 / np.sum(ws**2))
    if len(years) > 1 and k_eff > 1.05:
        s2 = float(np.sum(ws * (values - r_bar) ** 2) * k_eff / (k_eff - 1.0))
    else:
        s2 = None
    return r_bar, s2, k_eff


def fit_all_models_at_origin(
    inputs: ModelInputs,
    origin_year: int,
    max_horizon: int = 5,
) -> dict[str, dict[str, Any]]:
    """Fit all 5 competing models using strictly `fall_year <= origin_year` data."""
    sub_sch = inputs.obs_school_grade[
        inputs.obs_school_grade.index.get_level_values("fall_year") <= origin_year
    ]
    d_train = sub_sch.groupby("fall_year").sum().sort_index()
    active_schools = sorted(sub_sch.xs(origin_year, level="fall_year").index.tolist())
    max_birth_needed = origin_year + max_horizon - 5
    births = build_causal_births(
        inputs.annual_births,
        inputs.oha_county_births,
        origin_year=origin_year,
        max_birth_year_needed=max_birth_needed,
    )

    # District historical GPRs & K-capture
    dist_gpr_hist = pd.DataFrame(
        {f"{a}->{b}": d_train[b] / d_train[a].shift(1) for a, b in GRADE_PAIRS},
        index=d_train.index,
    ).dropna()
    dist_gpr_3yr = dist_gpr_hist.tail(3).mean().to_dict()
    dist_gpr_exc5 = dist_gpr_hist[dist_gpr_hist.index != 2020].tail(5).mean().to_dict()

    kcap_series = pd.Series(
        {int(y): float(d_train.loc[y, "K"] / births.loc[int(y) - 5]) for y in d_train.index}
    )
    kcap_3yr = float(kcap_series.tail(3).mean())
    kcap_exc5 = float(kcap_series[kcap_series.index != 2020].tail(5).mean())

    # Empirical Bayes District GPRs
    dist_gpr_eb: dict[str, float] = {}
    for k_str in TRANSITION_KEYS:
        valid = [int(y) for y in dist_gpr_hist.index if int(y) != 2020]
        recent = valid[-7:] if valid else [int(y) for y in dist_gpr_hist.index][-5:]
        vals = dist_gpr_hist.loc[recent, k_str].to_numpy(dtype=float)
        r_bar, s2, k_eff = _weighted_mean_and_var(recent, vals, origin_year, decay=0.75)
        mu0 = float(np.median(dist_gpr_hist.loc[valid, k_str])) if len(valid) >= 3 else 1.005
        var_bar = max((s2 or 0.0005) / max(k_eff, 1.0), 1e-5)
        tau0_2 = 0.0004
        w_eb = tau0_2 / (tau0_2 + var_bar)
        dist_gpr_eb[k_str] = float(w_eb * r_bar + (1.0 - w_eb) * mu0)

    # Empirical Bayes District K-capture (faster adaptation decay=0.55 ex-COVID)
    kcap_exc_idx = [int(y) for y in kcap_series.index if int(y) != 2020][-5:]
    w_k = np.array([0.55 ** (origin_year - y) for y in kcap_exc_idx], dtype=float)
    w_k /= w_k.sum()
    kcap_eb = float(np.sum(w_k * kcap_series.loc[kcap_exc_idx].to_numpy(dtype=float)))

    # Cluster / Super-Zone aggregation & EB GPRs
    cluster_schools: dict[str, list[str]] = {}
    for s in active_schools:
        cluster_schools.setdefault(SCHOOL_TO_CLUSTER[s], []).append(s)

    cluster_series: dict[str, pd.DataFrame] = {}
    cluster_gpr_3yr: dict[str, dict[str, float]] = {}
    cluster_gpr_exc5: dict[str, dict[str, float]] = {}
    cluster_gpr_eb: dict[str, dict[str, float]] = {}
    cluster_kcap_3yr: dict[str, float] = {}
    cluster_kcap_exc5: dict[str, float] = {}
    cluster_kshare_eb: dict[str, float] = {}

    for cid, members in cluster_schools.items():
        c_df = (
            sub_sch[sub_sch.index.get_level_values("canonical_school_name").isin(members)]
            .groupby("fall_year")
            .sum()
            .sort_index()
        )
        cluster_series[cid] = c_df
        min_y = CLUSTER_MIN_VALID_YEAR[cid]
        c_post = c_df[c_df.index >= min_y]

        # Cluster K capture / share
        c_k_idx = [int(y) for y in c_post.index]
        if not c_k_idx:
            c_k_idx = [int(y) for y in c_df.index]
        cluster_kcap_3yr[cid] = float(
            np.mean([c_df.loc[y, "K"] / births.loc[y - 5] for y in c_k_idx[-3:]])
        )
        c_k_exc = [y for y in c_k_idx if y != 2020][-5:]
        if not c_k_exc:
            c_k_exc = c_k_idx[-3:]
        cluster_kcap_exc5[cid] = float(
            np.mean([c_df.loc[y, "K"] / births.loc[y - 5] for y in c_k_exc])
        )
        # Always compute cluster K-share over post-invariant (or fallback recent) years so all 3 clusters stay populated
        sh_yrs = [int(y) for y in c_df.index if int(y) >= min_y and int(y) != 2020][-4:]
        if not sh_yrs:
            sh_yrs = [int(y) for y in c_df.index if int(y) != 2020][-4:]
        w_ck = np.array([0.65 ** (origin_year - y) for y in sh_yrs], dtype=float)
        w_ck /= w_ck.sum()
        cluster_kshare_eb[cid] = float(
            np.sum(w_ck * np.array([c_df.loc[y, "K"] / d_train.loc[y, "K"] for y in sh_yrs]))
        )

        cluster_gpr_3yr[cid] = {}
        cluster_gpr_exc5[cid] = {}
        cluster_gpr_eb[cid] = {}
        for a, b in GRADE_PAIRS:
            k_str = f"{a}->{b}"
            all_tr = [
                int(y)
                for y in c_df.index
                if int(y) > min_y and (int(y) - 1) in c_df.index and c_df.loc[int(y) - 1, a] > 0
            ]
            exc_tr = [y for y in all_tr if y != 2020]
            cluster_gpr_3yr[cid][k_str] = (
                float(np.mean([c_df.loc[y, b] / c_df.loc[y - 1, a] for y in all_tr[-3:]]))
                if all_tr
                else dist_gpr_3yr[k_str]
            )
            cluster_gpr_exc5[cid][k_str] = (
                float(np.mean([c_df.loc[y, b] / c_df.loc[y - 1, a] for y in exc_tr[-5:]]))
                if exc_tr
                else dist_gpr_exc5[k_str]
            )
            eb_yrs = exc_tr[-6:]
            if not eb_yrs:
                cluster_gpr_eb[cid][k_str] = dist_gpr_eb[k_str]
            else:
                vs = np.array([c_df.loc[y, b] / c_df.loc[y - 1, a] for y in eb_yrs], dtype=float)
                ns = np.array([c_df.loc[y - 1, a] for y in eb_yrs], dtype=float)
                r_bar, s2, k_eff = _weighted_mean_and_var(eb_yrs, vs, origin_year, decay=0.75)
                n_eff = float(np.sum(ns))
                var_c = max((s2 or 0.0005) / max(k_eff, 1.0), 0.0) + 1.5 / max(n_eff, 1.0)
                tau_c2 = 0.0003
                w_c = tau_c2 / (tau_c2 + var_c)
                cluster_gpr_eb[cid][k_str] = float(
                    w_c * r_bar + (1.0 - w_c) * dist_gpr_eb[k_str]
                )

    # Normalize cluster_kshare_eb
    ck_sum = sum(cluster_kshare_eb.values())
    cluster_kshare_eb = {cid: v / ck_sum for cid, v in cluster_kshare_eb.items()}

    # School-level GPRs (recent_3yr, ex_covid_5yr, empirical_bayes)
    school_gpr_3yr: dict[str, dict[str, float]] = {s: {} for s in active_schools}
    school_gpr_exc5: dict[str, dict[str, float]] = {s: {} for s in active_schools}
    school_gpr_eb: dict[str, dict[str, float]] = {s: {} for s in active_schools}

    for a, b in GRADE_PAIRS:
        k_str = f"{a}->{b}"
        raw_stats: dict[str, tuple[float, float, float, float | None] | None] = {}
        all_vars: list[float] = []
        all_means: list[float] = []

        for s in active_schools:
            s_df = sub_sch.xs(s, level="canonical_school_name").sort_index()
            breaks = set(SCHOOL_BREAK_YEARS.get(s, ()))
            last_brk = max([y for y in breaks if y <= origin_year], default=0)

            non_brk = [
                int(y)
                for y in s_df.index
                if int(y) not in breaks
                and (int(y) - 1) in s_df.index
                and s_df.loc[int(y) - 1, a] > 0
            ]
            post_non_brk = [y for y in non_brk if y > last_brk]
            r3_yrs = (
                post_non_brk[-3:]
                if len(post_non_brk) >= 2
                else (post_non_brk if last_brk >= origin_year - 1 else non_brk[-3:])
            )
            school_gpr_3yr[s][k_str] = (
                float(np.mean([s_df.loc[y, b] / s_df.loc[y - 1, a] for y in r3_yrs]))
                if r3_yrs
                else dist_gpr_3yr[k_str]
            )

            exc_yrs = [y for y in non_brk if y != 2020]
            post_exc = [y for y in exc_yrs if y > last_brk]
            e5_yrs = (
                post_exc[-5:]
                if len(post_exc) >= 2
                else (post_exc if last_brk >= origin_year - 1 else exc_yrs[-5:])
            )
            school_gpr_exc5[s][k_str] = (
                float(np.mean([s_df.loc[y, b] / s_df.loc[y - 1, a] for y in e5_yrs]))
                if e5_yrs
                else dist_gpr_exc5[k_str]
            )

            eb_yrs = (
                post_exc[-6:]
                if len(post_exc) >= 2
                else (post_exc if last_brk >= origin_year - 2 else exc_yrs[-6:])
            )
            if not eb_yrs:
                raw_stats[s] = None
                continue
            vs = np.array([s_df.loc[y, b] / s_df.loc[y - 1, a] for y in eb_yrs], dtype=float)
            ns = np.array([s_df.loc[y - 1, a] for y in eb_yrs], dtype=float)
            r_bar, s2, k_eff = _weighted_mean_and_var(eb_yrs, vs, origin_year, decay=0.75)
            n_eff = float(np.sum(ns))
            if s2 is not None:
                all_vars.append(s2)
            if n_eff >= 100.0 and k_eff >= 2.0:
                all_means.append(r_bar)
            raw_stats[s] = (r_bar, n_eff, k_eff, s2)

        s2_pool = float(np.median(all_vars)) if all_vars else 0.0025
        tau_s2 = max(float(np.var(all_means)) if len(all_means) >= 3 else 0.0005, 0.00025)
        for s in active_schools:
            prior = cluster_gpr_eb[SCHOOL_TO_CLUSTER[s]][k_str]
            st = raw_stats[s]
            if st is None:
                school_gpr_eb[s][k_str] = prior
                continue
            r_bar, n_eff, k_eff, s2 = st
            s2_use = s2 if (s2 is not None and k_eff >= 2.5) else max(s2 or 0.0, s2_pool)
            var_i = (s2_use / max(k_eff, 1.0)) + (1.5 / max(n_eff, 1.0))
            w_i = tau_s2 / (tau_s2 + var_i)
            school_gpr_eb[s][k_str] = float(w_i * r_bar + (1.0 - w_i) * prior)

    # School K-shares (3yr, ex-COVID 5yr, and damped post-split EB)
    school_kshare_3yr: dict[str, float] = {}
    school_kshare_exc5: dict[str, float] = {}
    school_kshare_eb: dict[str, float] = {}
    k2_tot = float(
        sum(sub_sch.loc[(s, origin_year), ["K", "1", "2"]].sum() for s in active_schools)
    )
    for s in active_schools:
        s_df = sub_sch.xs(s, level="canonical_school_name").sort_index()
        breaks = set(SCHOOL_BREAK_YEARS.get(s, ()))
        last_brk = max([y for y in breaks if y <= origin_year], default=0)
        post_all = [int(y) for y in s_df.index if int(y) >= last_brk]
        post_exc = [y for y in post_all if y != 2020 or last_brk == 2020]

        school_kshare_3yr[s] = float(
            np.mean([s_df.loc[y, "K"] / d_train.loc[y, "K"] for y in post_all[-3:]])
        )
        school_kshare_exc5[s] = float(
            np.mean([s_df.loc[y, "K"] / d_train.loc[y, "K"] for y in post_exc[-5:]])
        )
        py = post_exc[-4:]
        ws = np.array([0.65 ** (origin_year - y) for y in py], dtype=float)
        ws /= ws.sum()
        sh_raw = float(
            np.sum(ws * np.array([s_df.loc[y, "K"] / d_train.loc[y, "K"] for y in py]))
        )
        sh_k2 = float(s_df.loc[origin_year, ["K", "1", "2"]].sum() / k2_tot)
        alpha = len(py) / (len(py) + 1.5)
        school_kshare_eb[s] = float(alpha * sh_raw + (1.0 - alpha) * sh_k2)

    for sh_map in (school_kshare_3yr, school_kshare_exc5, school_kshare_eb):
        tot = sum(sh_map.values())
        for s in sh_map:
            sh_map[s] /= tot

    flat_gpr = {k_str: 1.0 for k_str in TRANSITION_KEYS}

    return {
        "origin_year": origin_year,
        "births": births,
        "active_schools": active_schools,
        "obs_dist_origin": d_train.loc[origin_year].copy(),
        "obs_cluster_origin": {cid: df.loc[origin_year].copy() for cid, df in cluster_series.items()},
        "obs_school_origin": {s: sub_sch.loc[(s, origin_year)].copy() for s in active_schools},
        "models": {
            "naive_flat": {
                "dist_kcap": None,
                "dist_gpr": flat_gpr,
                "cluster_kcap": None,
                "cluster_kshare": None,
                "cluster_gpr": {cid: flat_gpr for cid in cluster_series},
                "school_kshare": None,
                "school_gpr": {s: flat_gpr for s in active_schools},
            },
            "naive_district_gpr": {
                "dist_kcap": None,
                "dist_gpr": dist_gpr_3yr,
                "cluster_kcap": None,
                "cluster_kshare": None,
                "cluster_gpr": {cid: dist_gpr_3yr for cid in cluster_series},
                "school_kshare": None,
                "school_gpr": {s: dist_gpr_3yr for s in active_schools},
            },
            "gpr_recent_3yr": {
                "dist_kcap": kcap_3yr,
                "dist_gpr": dist_gpr_3yr,
                "cluster_kcap": cluster_kcap_3yr,
                "cluster_kshare": None,
                "cluster_gpr": cluster_gpr_3yr,
                "school_kshare": school_kshare_3yr,
                "school_gpr": school_gpr_3yr,
            },
            "gpr_ex_covid_5yr": {
                "dist_kcap": kcap_exc5,
                "dist_gpr": dist_gpr_exc5,
                "cluster_kcap": cluster_kcap_exc5,
                "cluster_kshare": None,
                "cluster_gpr": cluster_gpr_exc5,
                "school_kshare": school_kshare_exc5,
                "school_gpr": school_gpr_exc5,
            },
            "gpr_empirical_bayes": {
                "dist_kcap": kcap_eb,
                "dist_gpr": dist_gpr_eb,
                "cluster_kcap": None,
                "cluster_kshare": cluster_kshare_eb,
                "cluster_gpr": cluster_gpr_eb,
                "school_kshare": school_kshare_eb,
                "school_gpr": school_gpr_eb,
            },
        },
    }


def _step_cohort(
    prev_grades: pd.Series,
    k_pred: float,
    gprs: dict[str, float],
    delta_gpr: float = 0.0,
) -> pd.Series:
    nxt = pd.Series(index=list(GRADES_K5), dtype=float)
    nxt["K"] = float(k_pred)
    for a, b in GRADE_PAIRS:
        nxt[b] = float(prev_grades[a]) * max(0.0, gprs[f"{a}->{b}"] + delta_gpr)
    return nxt


def forecast_from_fitted(
    fitted: dict[str, Any],
    model_name: str,
    max_horizon: int = 5,
    max_target_year: int | None = None,
    delta_k_cap: float = 0.0,
    delta_gpr: float = 0.0,
) -> dict[str, dict[tuple[str, int], pd.Series]]:
    """Roll a fitted model forward from `origin_year` up to `max_horizon`."""
    origin_year = int(fitted["origin_year"])
    births = fitted["births"]
    params = fitted["models"][model_name]
    active_schools: list[str] = fitted["active_schools"]

    dist_cur = fitted["obs_dist_origin"].copy()
    sz_cur = {
        cid: fitted["obs_cluster_origin"][cid].copy()
        for cid in SUPER_ZONE_MEMBERS
        if cid in fitted["obs_cluster_origin"]
    }
    sch_cur = {s: fitted["obs_school_origin"][s].copy() for s in active_schools}

    dist_preds: dict[tuple[str, int], pd.Series] = {}
    sz_preds: dict[tuple[str, int], pd.Series] = {}
    sch_preds: dict[tuple[str, int], pd.Series] = {}

    for h in range(1, max_horizon + 1):
        tgt = origin_year + h
        if max_target_year is not None and tgt > max_target_year:
            break

        if model_name == "naive_flat":
            dist_nxt = dist_cur.copy()
        elif model_name == "naive_district_gpr":
            dist_nxt = _step_cohort(
                dist_cur,
                float(fitted["obs_dist_origin"]["K"]),
                params["dist_gpr"],
                delta_gpr=delta_gpr,
            )
        else:
            k_dist = max(0.0, (params["dist_kcap"] + delta_k_cap)) * float(births.loc[tgt - 5])
            dist_nxt = _step_cohort(dist_cur, k_dist, params["dist_gpr"], delta_gpr=delta_gpr)
        dist_cur = dist_nxt
        dist_preds[("District Neighborhood K-5", tgt)] = dist_nxt

        for cid in SUPER_ZONE_MEMBERS:
            if cid not in sz_cur:
                continue
            if model_name == "naive_flat":
                c_nxt = sz_cur[cid].copy()
            elif model_name == "naive_district_gpr":
                c_nxt = _step_cohort(
                    sz_cur[cid],
                    float(fitted["obs_cluster_origin"][cid]["K"]),
                    params["cluster_gpr"][cid],
                    delta_gpr=delta_gpr,
                )
            elif model_name == "gpr_empirical_bayes":
                k_dist = max(0.0, (params["dist_kcap"] + delta_k_cap)) * float(births.loc[tgt - 5])
                k_c = k_dist * float(params["cluster_kshare"][cid])
                c_nxt = _step_cohort(sz_cur[cid], k_c, params["cluster_gpr"][cid], delta_gpr=delta_gpr)
            else:
                k_c = max(0.0, (params["cluster_kcap"][cid] + delta_k_cap)) * float(births.loc[tgt - 5])
                c_nxt = _step_cohort(sz_cur[cid], k_c, params["cluster_gpr"][cid], delta_gpr=delta_gpr)
            sz_cur[cid] = c_nxt
            sz_preds[(cid, tgt)] = c_nxt

        for s in active_schools:
            if model_name == "naive_flat":
                s_nxt = sch_cur[s].copy()
            elif model_name == "naive_district_gpr":
                s_nxt = _step_cohort(
                    sch_cur[s],
                    float(fitted["obs_school_origin"][s]["K"]),
                    params["school_gpr"][s],
                    delta_gpr=delta_gpr,
                )
            else:
                k_dist = max(0.0, (params["dist_kcap"] + delta_k_cap)) * float(births.loc[tgt - 5])
                k_s = k_dist * float(params["school_kshare"][s])
                s_nxt = _step_cohort(sch_cur[s], k_s, params["school_gpr"][s], delta_gpr=delta_gpr)
            sch_cur[s] = s_nxt
            sch_preds[(s, tgt)] = s_nxt

    return {
        "district_neighborhood": dist_preds,
        "super_zone": sz_preds,
        "school": sch_preds,
    }


def _compute_error_metrics(df: pd.DataFrame) -> dict[str, float]:
    if df.empty:
        return {
            "n_obs": 0,
            "signed_bias": np.nan,
            "mpe_pct": np.nan,
            "mae": np.nan,
            "rmse": np.nan,
            "wape_pct": np.nan,
        }
    err = df["pred"] - df["actual"]
    act = df["actual"]
    return {
        "n_obs": int(len(df)),
        "signed_bias": float(err.mean()),
        "mpe_pct": float(100.0 * (err / act).mean()),
        "mae": float(err.abs().mean()),
        "rmse": float(np.sqrt(np.mean(err**2))),
        "wape_pct": float(100.0 * err.abs().sum() / act.sum()),
    }


def run_rolling_backtest(
    processed_dir: Path = PROCESSED_DIR,
    min_origin: int = 2012,
    max_origin: int = 2024,
    max_horizon: int = 5,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run strictly causal rolling temporal backtests and PSU/FLO + 2026-27 prelim comparisons."""
    inputs = load_model_inputs(processed_dir)
    obs_sch = inputs.obs_school_grade
    obs_dist = inputs.obs_district_grade

    obs_sz = {
        cid: obs_sch[obs_sch.index.get_level_values("canonical_school_name").isin(members)]
        .groupby("fall_year")
        .sum()
        .sort_index()
        for cid, members in SUPER_ZONE_MEMBERS.items()
    }

    fold_records: list[dict[str, Any]] = []

    # 1. Historical rolling causal backtests (2012..2024 -> <= 2025)
    for origin_year in range(min_origin, max_origin + 1):
        fitted = fit_all_models_at_origin(inputs, origin_year, max_horizon=max_horizon)
        for model_name in MODEL_NAMES:
            fc = forecast_from_fitted(
                fitted, model_name, max_horizon=max_horizon, max_target_year=2025
            )
            for (entity, tgt), ser in fc["district_neighborhood"].items():
                h = tgt - origin_year
                act_s = obs_dist.loc[tgt]
                fold_records.append(
                    {
                        "evaluation_scope": "rolling_ode_2012_2025",
                        "level": "district_neighborhood",
                        "entity": entity,
                        "model": model_name,
                        "origin_year": origin_year,
                        "target_year": tgt,
                        "horizon_h": h,
                        "grade": "K5_TOTAL",
                        "pred": float(ser.sum()),
                        "actual": float(act_s.sum()),
                        "is_boundary_stable": True,
                        "is_ex_covid": (tgt != 2020),
                    }
                )
            for (cid, tgt), ser in fc["super_zone"].items():
                if not is_super_zone_boundary_stable(cid, origin_year, tgt):
                    continue
                h = tgt - origin_year
                act_s = obs_sz[cid].loc[tgt]
                fold_records.append(
                    {
                        "evaluation_scope": "rolling_ode_2012_2025",
                        "level": "super_zone",
                        "entity": cid,
                        "model": model_name,
                        "origin_year": origin_year,
                        "target_year": tgt,
                        "horizon_h": h,
                        "grade": "K5_TOTAL",
                        "pred": float(ser.sum()),
                        "actual": float(act_s.sum()),
                        "is_boundary_stable": True,
                        "is_ex_covid": (tgt != 2020),
                    }
                )
            for (school, tgt), ser in fc["school"].items():
                stable = is_school_boundary_stable(school, origin_year, tgt)
                if not stable:
                    continue
                h = tgt - origin_year
                act_s = obs_sch.loc[(school, tgt)]
                fold_records.append(
                    {
                        "evaluation_scope": "rolling_ode_2012_2025",
                        "level": "school",
                        "entity": school,
                        "model": model_name,
                        "origin_year": origin_year,
                        "target_year": tgt,
                        "horizon_h": h,
                        "grade": "K5_TOTAL",
                        "pred": float(ser.sum()),
                        "actual": float(act_s.sum()),
                        "is_boundary_stable": True,
                        "is_ex_covid": (tgt != 2020),
                    }
                )
                for g in GRADES_K5:
                    fold_records.append(
                        {
                            "evaluation_scope": "rolling_ode_2012_2025",
                            "level": "school_grade",
                            "entity": f"{school}|{g}",
                            "model": model_name,
                            "origin_year": origin_year,
                            "target_year": tgt,
                            "horizon_h": h,
                            "grade": g,
                            "pred": float(ser[g]),
                            "actual": float(act_s[g]),
                            "is_boundary_stable": True,
                            "is_ex_covid": (tgt != 2020),
                        }
                    )

    # 2. Live out-of-sample 2025 -> 2026 vs preliminary Nov 2026 enrollment
    fitted_25 = fit_all_models_at_origin(inputs, 2025, max_horizon=1)
    pre_sch = (
        inputs.prelim_2026_27[inputs.prelim_2026_27["school_category"] == "neighborhood_elem"]
        .set_index("canonical_school_name")["enrollment"]
        .astype(float)
    )
    pre_dist = float(pre_sch.sum())
    pre_sz = {cid: float(pre_sch.loc[list(members)].sum()) for cid, members in SUPER_ZONE_MEMBERS.items()}

    for model_name in MODEL_NAMES:
        fc25 = forecast_from_fitted(fitted_25, model_name, max_horizon=1, max_target_year=2026)
        dist_p = float(fc25["district_neighborhood"][("District Neighborhood K-5", 2026)].sum())
        fold_records.append(
            {
                "evaluation_scope": "live_2025_to_2026_prelim",
                "level": "district_neighborhood",
                "entity": "District Neighborhood K-5",
                "model": model_name,
                "origin_year": 2025,
                "target_year": 2026,
                "horizon_h": 1,
                "grade": "K5_TOTAL",
                "pred": dist_p,
                "actual": pre_dist,
                "is_boundary_stable": True,
                "is_ex_covid": True,
            }
        )
        for cid, val in pre_sz.items():
            fold_records.append(
                {
                    "evaluation_scope": "live_2025_to_2026_prelim",
                    "level": "super_zone",
                    "entity": cid,
                    "model": model_name,
                    "origin_year": 2025,
                    "target_year": 2026,
                    "horizon_h": 1,
                    "grade": "K5_TOTAL",
                    "pred": float(fc25["super_zone"][(cid, 2026)].sum()),
                    "actual": val,
                    "is_boundary_stable": True,
                    "is_ex_covid": True,
                }
            )
        for s in CANONICAL_11_SCHOOLS:
            fold_records.append(
                {
                    "evaluation_scope": "live_2025_to_2026_prelim",
                    "level": "school",
                    "entity": s,
                    "model": model_name,
                    "origin_year": 2025,
                    "target_year": 2026,
                    "horizon_h": 1,
                    "grade": "K5_TOTAL",
                    "pred": float(fc25["school"][(s, 2026)].sum()),
                    "actual": float(pre_sch.loc[s]),
                    "is_boundary_stable": True,
                    "is_ex_covid": True,
                }
            )

    # Add FLO 2025-26 Middle & Low published forecasts for 2026-27 into live_2025_to_2026_prelim
    pv = inputs.psu_vintages
    for scen, mlabel in [("Middle", "flo_published_middle"), ("Low", "flo_published_low")]:
        flo_d = pv[
            (pv["vintage_year"] == "2025-26")
            & (pv["scenario"] == scen)
            & (pv["target_fall_year"] == 2026)
            & (pv["canonical_school_name"] == "Elementary Total")
            & (pv["grade"] == "K5_TOTAL")
        ]
        if not flo_d.empty:
            fold_records.append(
                {
                    "evaluation_scope": "live_2025_to_2026_prelim",
                    "level": "district_neighborhood",
                    "entity": "District Neighborhood K-5",
                    "model": mlabel,
                    "origin_year": 2025,
                    "target_year": 2026,
                    "horizon_h": 1,
                    "grade": "K5_TOTAL",
                    "pred": float(flo_d.iloc[0]["predicted_enrollment"]),
                    "actual": pre_dist,
                    "is_boundary_stable": True,
                    "is_ex_covid": True,
                }
            )
        if scen == "Middle":
            flo_s = pv[
                (pv["vintage_year"] == "2025-26")
                & (pv["scenario"] == "Middle")
                & (pv["target_fall_year"] == 2026)
                & (pv["canonical_school_name"].isin(CANONICAL_11_SCHOOLS))
                & (pv["grade"] == "K5_TOTAL")
            ].set_index("canonical_school_name")["predicted_enrollment"]
            for cid, members in SUPER_ZONE_MEMBERS.items():
                if all(m in flo_s.index for m in members):
                    fold_records.append(
                        {
                            "evaluation_scope": "live_2025_to_2026_prelim",
                            "level": "super_zone",
                            "entity": cid,
                            "model": mlabel,
                            "origin_year": 2025,
                            "target_year": 2026,
                            "horizon_h": 1,
                            "grade": "K5_TOTAL",
                            "pred": float(flo_s.loc[list(members)].sum()),
                            "actual": pre_sz[cid],
                            "is_boundary_stable": True,
                            "is_ex_covid": True,
                        }
                    )
            for s in CANONICAL_11_SCHOOLS:
                if s in flo_s.index:
                    fold_records.append(
                        {
                            "evaluation_scope": "live_2025_to_2026_prelim",
                            "level": "school",
                            "entity": s,
                            "model": mlabel,
                            "origin_year": 2025,
                            "target_year": 2026,
                            "horizon_h": 1,
                            "grade": "K5_TOTAL",
                            "pred": float(flo_s.loc[s]),
                            "actual": float(pre_sch.loc[s]),
                            "is_boundary_stable": True,
                            "is_ex_covid": True,
                        }
                    )

    fold_df = pd.DataFrame(fold_records)
    fold_df["error"] = fold_df["pred"] - fold_df["actual"]
    fold_df["abs_error"] = fold_df["error"].abs()
    fold_df["rel_residual"] = (fold_df["actual"] - fold_df["pred"]) / fold_df["pred"]

    # 3. Build summary table:
    #    (a) Full rolling ODE 2012..2025 across ex_covid and all_years
    #    (b) Head-to-head vs PSU/FLO published Base/Middle over identical (origin, target) pairs
    #    (c) Live 2025->2026 prelim
    summary_rows: list[dict[str, Any]] = []

    ode_folds = fold_df[
        (fold_df["evaluation_scope"] == "rolling_ode_2012_2025")
        & (fold_df["grade"] == "K5_TOTAL")
    ].copy()

    for regime_name, mask in [
        ("ex_covid", ode_folds["is_ex_covid"]),
        ("all_years", pd.Series(True, index=ode_folds.index)),
    ]:
        sub_r = ode_folds[mask]
        for (lvl, mod), grp_lm in sub_r.groupby(["level", "model"]):
            for h_label, sub_h in [
                *[(str(h), grp_lm[grp_lm["horizon_h"] == h]) for h in range(1, max_horizon + 1)],
                ("all_h", grp_lm),
            ]:
                if sub_h.empty:
                    continue
                m = _compute_error_metrics(sub_h)
                summary_rows.append(
                    {
                        "evaluation_scope": "rolling_ode_2012_2025",
                        "regime": regime_name,
                        "level": lvl,
                        "horizon_h": h_label,
                        "model": mod,
                        **m,
                    }
                )

    # Head-to-head PSU/FLO comparison over exact identical (origin, target) pairs (excluding duplicate Spring_Update)
    psu_clean = pv[
        (pv["vintage_year"] != "2017-18_Spring_Update")
        & (pv["scenario"].isin(["Base", "Middle"]))
        & (pv["grade"] == "K5_TOTAL")
        & (pv["horizon_h"].between(1, max_horizon))
        & (pv["target_fall_year"].between(2016, 2025))
    ].copy()

    # District head-to-head
    psu_dist = psu_clean[psu_clean["canonical_school_name"] == "Elementary Total"].copy()
    psu_dist["actual"] = psu_dist["target_fall_year"].map(obs_dist.sum(axis=1))
    psu_dist["origin_year"] = psu_dist["vintage_fall_year"].astype(int)
    psu_dist["target_year"] = psu_dist["target_fall_year"].astype(int)
    psu_dist["pred"] = psu_dist["predicted_enrollment"].astype(float)
    psu_dist["model"] = "psu_flo_published"
    psu_dist["level"] = "district_neighborhood"
    psu_dist["entity"] = "District Neighborhood K-5"
    psu_dist["is_ex_covid"] = psu_dist["target_year"] != 2020

    matched_dist_pairs = set(zip(psu_dist["origin_year"], psu_dist["target_year"]))
    ode_dist_h2h = ode_folds[
        (ode_folds["level"] == "district_neighborhood")
        & ode_folds.apply(lambda r: (r["origin_year"], r["target_year"]) in matched_dist_pairs, axis=1)
    ].copy()
    h2h_dist = pd.concat(
        [
            ode_dist_h2h[
                ["level", "entity", "model", "origin_year", "target_year", "horizon_h", "pred", "actual", "is_ex_covid"]
            ],
            psu_dist[
                ["level", "entity", "model", "origin_year", "target_year", "horizon_h", "pred", "actual", "is_ex_covid"]
            ],
        ],
        ignore_index=True,
    )

    # School boundary-stable head-to-head
    psu_sch = psu_clean[psu_clean["canonical_school_name"].isin(CANONICAL_11_SCHOOLS)].copy()
    act_sch_k5 = obs_sch.sum(axis=1).to_dict()
    psu_sch["origin_year"] = psu_sch["vintage_fall_year"].astype(int)
    psu_sch["target_year"] = psu_sch["target_fall_year"].astype(int)
    psu_sch["entity"] = psu_sch["canonical_school_name"]
    psu_sch["actual"] = psu_sch.apply(
        lambda r: act_sch_k5.get((r["entity"], r["target_year"]), np.nan), axis=1
    )
    psu_sch["stable"] = psu_sch.apply(
        lambda r: is_school_boundary_stable(r["entity"], r["origin_year"], r["target_year"]),
        axis=1,
    )
    psu_sch = psu_sch[psu_sch["stable"] & psu_sch["actual"].notna()].copy()
    psu_sch["pred"] = psu_sch["predicted_enrollment"].astype(float)
    psu_sch["model"] = "psu_flo_published"
    psu_sch["level"] = "school"
    psu_sch["is_ex_covid"] = psu_sch["target_year"] != 2020

    matched_sch_triples = set(
        zip(psu_sch["entity"], psu_sch["origin_year"], psu_sch["target_year"])
    )
    ode_sch_h2h = ode_folds[
        (ode_folds["level"] == "school")
        & ode_folds.apply(
            lambda r: (r["entity"], r["origin_year"], r["target_year"]) in matched_sch_triples,
            axis=1,
        )
    ].copy()
    h2h_sch = pd.concat(
        [
            ode_sch_h2h[
                ["level", "entity", "model", "origin_year", "target_year", "horizon_h", "pred", "actual", "is_ex_covid"]
            ],
            psu_sch[
                ["level", "entity", "model", "origin_year", "target_year", "horizon_h", "pred", "actual", "is_ex_covid"]
            ],
        ],
        ignore_index=True,
    )

    # Super-Zone head-to-head where all member schools are published in psu_clean
    sz_h2h_rows = []
    for (vy, ty, h), grp in psu_clean.groupby(["vintage_fall_year", "target_fall_year", "horizon_h"]):
        s_map = grp.set_index("canonical_school_name")["predicted_enrollment"].to_dict()
        for cid, members in SUPER_ZONE_MEMBERS.items():
            if is_super_zone_boundary_stable(cid, int(vy), int(ty)) and all(
                m in s_map for m in members
            ):
                sz_h2h_rows.append(
                    {
                        "level": "super_zone",
                        "entity": cid,
                        "model": "psu_flo_published",
                        "origin_year": int(vy),
                        "target_year": int(ty),
                        "horizon_h": int(h),
                        "pred": float(sum(s_map[m] for m in members)),
                        "actual": float(obs_sz[cid].loc[int(ty)].sum()),
                        "is_ex_covid": int(ty) != 2020,
                    }
                )
    psu_sz_h2h = pd.DataFrame(sz_h2h_rows)
    matched_sz_triples = (
        set(zip(psu_sz_h2h["entity"], psu_sz_h2h["origin_year"], psu_sz_h2h["target_year"]))
        if not psu_sz_h2h.empty
        else set()
    )
    ode_sz_h2h = ode_folds[
        (ode_folds["level"] == "super_zone")
        & ode_folds.apply(
            lambda r: (r["entity"], r["origin_year"], r["target_year"]) in matched_sz_triples,
            axis=1,
        )
    ].copy()
    h2h_sz = pd.concat(
        [
            ode_sz_h2h[
                ["level", "entity", "model", "origin_year", "target_year", "horizon_h", "pred", "actual", "is_ex_covid"]
            ],
            psu_sz_h2h,
        ],
        ignore_index=True,
    )

    h2h_all = pd.concat([h2h_dist, h2h_sz, h2h_sch], ignore_index=True)
    for regime_name, mask in [
        ("ex_covid", h2h_all["is_ex_covid"]),
        ("all_years", pd.Series(True, index=h2h_all.index)),
    ]:
        sub_r = h2h_all[mask]
        for (lvl, mod), grp_lm in sub_r.groupby(["level", "model"]):
            for h_label, sub_h in [
                *[(str(h), grp_lm[grp_lm["horizon_h"] == h]) for h in range(1, max_horizon + 1)],
                ("all_h", grp_lm),
            ]:
                if sub_h.empty:
                    continue
                m = _compute_error_metrics(sub_h)
                summary_rows.append(
                    {
                        "evaluation_scope": "head_to_head_vs_psu_flo_2015_2025",
                        "regime": regime_name,
                        "level": lvl,
                        "horizon_h": h_label,
                        "model": mod,
                        **m,
                    }
                )

    # Live 2025 -> 2026 prelim summary
    live_folds = fold_df[fold_df["evaluation_scope"] == "live_2025_to_2026_prelim"]
    for (lvl, mod), grp_lm in live_folds.groupby(["level", "model"]):
        m = _compute_error_metrics(grp_lm)
        summary_rows.append(
            {
                "evaluation_scope": "live_2025_to_2026_prelim",
                "regime": "prelim_2026_27",
                "level": lvl,
                "horizon_h": "1",
                "model": mod,
                **m,
            }
        )

    summary_df = pd.DataFrame(summary_rows)
    return fold_df, summary_df


def compute_empirical_residual_quantiles(
    fold_df: pd.DataFrame,
    model_name: str = "gpr_empirical_bayes",
    max_horizon: int = 5,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Calibrate empirical relative residual distributions `(actual - pred)/pred` via Weibull quantiles
    and verify Leave-One-Origin-Out realized 50% and 80% coverage across rolling backtest folds.
    """
    sub = fold_df[
        (fold_df["evaluation_scope"] == "rolling_ode_2012_2025")
        & (fold_df["model"] == model_name)
    ].copy()

    q_levels = [0.10, 0.25, 0.50, 0.75, 0.90]
    quant_rows: list[dict[str, Any]] = []
    cov_rows: list[dict[str, Any]] = []

    for lvl in ["district_neighborhood", "super_zone", "school", "school_grade"]:
        lvl_df = sub[sub["level"] == lvl]
        for h in range(1, max_horizon + 1):
            vals = lvl_df[lvl_df["horizon_h"] == h]["rel_residual"].to_numpy(dtype=float)
            q10, q25, q50, q75, q90 = np.quantile(vals, q_levels, method="weibull")
            quant_rows.append(
                {
                    "level": lvl,
                    "horizon_h": h,
                    "n_residuals": int(len(vals)),
                    "q10": float(q10),
                    "q25": float(q25),
                    "q50": float(q50),
                    "q75": float(q75),
                    "q90": float(q90),
                }
            )
        # Extrapolate h = 6 conservatively via sqrt(6/5) random-walk scaling of h = 5 bounds
        h5_row = quant_rows[-1]
        scale6 = float(np.sqrt(6.0 / 5.0))
        quant_rows.append(
            {
                "level": lvl,
                "horizon_h": 6,
                "n_residuals": h5_row["n_residuals"],
                "q10": float(h5_row["q10"] * scale6),
                "q25": float(h5_row["q25"] * scale6),
                "q50": float(h5_row["q50"] * scale6),
                "q75": float(h5_row["q75"] * scale6),
                "q90": float(h5_row["q90"] * scale6),
            }
        )

        # LOO-origin coverage check
        in_50, in_80 = [], []
        for orig in sorted(lvl_df["origin_year"].unique()):
            tr = lvl_df[lvl_df["origin_year"] != orig]
            te = lvl_df[lvl_df["origin_year"] == orig]
            for _, r in te.iterrows():
                tr_h = tr[tr["horizon_h"] == r["horizon_h"]]["rel_residual"].to_numpy(dtype=float)
                if len(tr_h) < 3:
                    continue
                lq10, lq25, _, lq75, lq90 = np.quantile(tr_h, q_levels, method="weibull")
                rr = float(r["rel_residual"])
                in_50.append(lq25 <= rr <= lq75)
                in_80.append(lq10 <= rr <= lq90)
        cov_rows.append(
            {
                "level": lvl,
                "n_loo_eval": int(len(in_50)),
                "realized_cov_50_pct": float(100.0 * np.mean(in_50)),
                "realized_cov_80_pct": float(100.0 * np.mean(in_80)),
            }
        )

    return pd.DataFrame(quant_rows), pd.DataFrame(cov_rows)


def run_all(processed_dir: Path = PROCESSED_DIR) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run Task 1 rolling causal backtest and save `v1_backtest_comparison.{parquet,csv}`."""
    fold_df, summary_df = run_rolling_backtest(processed_dir=processed_dir)
    out_parquet = processed_dir / "v1_backtest_comparison.parquet"
    out_csv = processed_dir / "v1_backtest_comparison.csv"
    summary_df.to_parquet(out_parquet, index=False)
    summary_df.to_csv(out_csv, index=False)
    return fold_df, summary_df


if __name__ == "__main__":
    _, summary = run_all()
    print(summary.to_string(index=False))
