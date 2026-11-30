from __future__ import annotations

import json
import math
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.ops import unary_union

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, PROCESSED_DIR, RAW_DIR

SQFT_TO_SQM: Final[float] = 0.09290304
FT_TO_M: Final[float] = 0.3048
Z_90: Final[float] = 1.645
CV_RELIABILITY_THRESHOLD_PCT: Final[float] = 30.0
OREGON_2020_DHC_POP: Final[int] = 4_237_256
DHC_USAGE_NOTE: Final[str] = (
    "2020 DHC age bands are strictly for spatial weighting, 2020-25 capture benchmarking, "
    "and household baseline; NOT future 2026-32 K cohorts."
)
ACS_MOVED_IN_NOTE: Final[str] = (
    "2024 ACS 5-Year B25038 tenure-by-year-moved-in uses 2023+, 2020-2022, 2010-2019, and <=2009 "
    "(pre-2010) breaks per ACS20245YR_Table_Shells.txt."
)

CENSUS_DIR: Final[Path] = RAW_DIR / "census"
BLOCKS_PATH: Final[Path] = CENSUS_DIR / "tigerweb_2020_blocks_ttsd_bbox.geojson"
DHC_ZIP_PATH: Final[Path] = CENSUS_DIR / "or2020.dhc.zip"
DHC_SEGMENTS_PATH: Final[Path] = CENSUS_DIR / "dhc_2020_table_segments.csv"
DHC_P12_META_PATH: Final[Path] = CENSUS_DIR / "dhc_2020_P12_metadata.json"
DHC_PCT12_META_PATH: Final[Path] = CENSUS_DIR / "dhc_2020_PCT12_metadata.json"
TIGER_BG_PATH: Final[Path] = CENSUS_DIR / "tl_2024_41_bg.zip"
TIGER_TRACT_PATH: Final[Path] = CENSUS_DIR / "tl_2024_41_tract.zip"
ACS_TABLE_SHELLS_PATH: Final[Path] = CENSUS_DIR / "ACS20245YR_Table_Shells.txt"
ACS_GEOS_OR_PATH: Final[Path] = CENSUS_DIR / "Geos20245YR_OR.csv"

TTSD_ACS_GEOID: Final[str] = "9700000US4112240"
TTSD_BENCHMARK_LABEL: Final[str] = "Tigard-Tualatin SD 23J (ACS Benchmark)"

ACS_TABLES: Final[tuple[str, ...]] = (
    "b01001",
    "b11005",
    "b19013",
    "b25003",
    "b25007",
    "b25034",
    "b25038",
    "b25077",
)


@dataclass(frozen=True)
class MetricSpec:
    """Definition of a count or share ACS metric derived from one ACS table."""

    name: str
    table: str
    num_indices: tuple[int, ...]
    den_indices: tuple[int, ...] | None = None
    is_pct: bool = False


# Exact 1-based line indices verified against ACS20245YR_Table_Shells.txt
ACS_COUNT_AND_SHARE_SPECS: Final[tuple[MetricSpec, ...]] = (
    MetricSpec("acs_pop_total", "b01001", (1,)),
    MetricSpec("acs_age_0_4", "b01001", (3, 27)),
    MetricSpec("acs_pct_age_0_4", "b01001", (3, 27), (1,), True),
    MetricSpec("acs_age_5_9", "b01001", (4, 28)),
    MetricSpec("acs_pct_age_5_9", "b01001", (4, 28), (1,), True),
    MetricSpec("acs_age_10_14", "b01001", (5, 29)),
    MetricSpec("acs_pct_age_10_14", "b01001", (5, 29), (1,), True),
    MetricSpec("acs_age_15_17", "b01001", (6, 30)),
    MetricSpec("acs_pct_age_15_17", "b01001", (6, 30), (1,), True),
    MetricSpec("acs_age_0_17", "b01001", (3, 4, 5, 6, 27, 28, 29, 30)),
    MetricSpec("acs_pct_age_0_17", "b01001", (3, 4, 5, 6, 27, 28, 29, 30), (1,), True),
    MetricSpec("acs_hh_total", "b11005", (1,)),
    MetricSpec("acs_hh_with_kids_u18", "b11005", (2,)),
    MetricSpec("acs_pct_hh_with_kids_u18", "b11005", (2,), (1,), True),
    MetricSpec("acs_occ_units_total", "b25003", (1,)),
    MetricSpec("acs_owner_occ", "b25003", (2,)),
    MetricSpec("acs_pct_owner_occ", "b25003", (2,), (1,), True),
    MetricSpec("acs_renter_occ", "b25003", (3,)),
    MetricSpec("acs_pct_renter_occ", "b25003", (3,), (1,), True),
    MetricSpec("acs_hhldr_55_64", "b25007", (7, 8, 17, 18)),
    MetricSpec("acs_pct_hhldr_55_64", "b25007", (7, 8, 17, 18), (1,), True),
    MetricSpec("acs_hhldr_65_plus", "b25007", (9, 10, 11, 19, 20, 21)),
    MetricSpec("acs_pct_hhldr_65_plus", "b25007", (9, 10, 11, 19, 20, 21), (1,), True),
    MetricSpec("acs_hhldr_55_plus", "b25007", (7, 8, 9, 10, 11, 17, 18, 19, 20, 21)),
    MetricSpec("acs_pct_hhldr_55_plus", "b25007", (7, 8, 9, 10, 11, 17, 18, 19, 20, 21), (1,), True),
    MetricSpec("acs_owner_65_plus", "b25007", (9, 10, 11)),
    MetricSpec("acs_pct_owner_65_plus", "b25007", (9, 10, 11), (1,), True),
    MetricSpec("acs_moved_2023_plus", "b25038", (3, 10)),
    MetricSpec("acs_pct_moved_2023_plus", "b25038", (3, 10), (1,), True),
    MetricSpec("acs_moved_2020_2022", "b25038", (4, 11)),
    MetricSpec("acs_pct_moved_2020_2022", "b25038", (4, 11), (1,), True),
    MetricSpec("acs_moved_2020_plus", "b25038", (3, 4, 10, 11)),
    MetricSpec("acs_pct_moved_2020_plus", "b25038", (3, 4, 10, 11), (1,), True),
    MetricSpec("acs_moved_2010_2019", "b25038", (5, 12)),
    MetricSpec("acs_pct_moved_2010_2019", "b25038", (5, 12), (1,), True),
    MetricSpec("acs_moved_pre_2010", "b25038", (6, 7, 8, 13, 14, 15)),
    MetricSpec("acs_pct_moved_pre_2010", "b25038", (6, 7, 8, 13, 14, 15), (1,), True),
    MetricSpec("acs_owner_moved_pre_2010", "b25038", (6, 7, 8)),
    MetricSpec("acs_pct_owner_moved_pre_2010", "b25038", (6, 7, 8), (1,), True),
    MetricSpec("acs_units_total", "b25034", (1,)),
    MetricSpec("acs_built_2020_plus", "b25034", (2,)),
    MetricSpec("acs_pct_built_2020_plus", "b25034", (2,), (1,), True),
    MetricSpec("acs_built_2010_2019", "b25034", (3,)),
    MetricSpec("acs_pct_built_2010_2019", "b25034", (3,), (1,), True),
    MetricSpec("acs_built_1990_2009", "b25034", (4, 5)),
    MetricSpec("acs_pct_built_1990_2009", "b25034", (4, 5), (1,), True),
    MetricSpec("acs_built_pre_1990", "b25034", (6, 7, 8, 9, 10, 11)),
    MetricSpec("acs_pct_built_pre_1990", "b25034", (6, 7, 8, 9, 10, 11), (1,), True),
)

KEY_RELIABILITY_METRICS: Final[tuple[str, ...]] = (
    "acs_pop_total",
    "acs_age_0_4",
    "acs_age_5_9",
    "acs_age_10_14",
    "acs_age_15_17",
    "acs_hh_with_kids_u18",
    "acs_owner_occ",
    "acs_renter_occ",
    "acs_hhldr_55_64",
    "acs_hhldr_65_plus",
    "acs_moved_2023_plus",
    "acs_moved_2020_2022",
    "acs_moved_2010_2019",
    "acs_moved_pre_2010",
    "acs_built_2020_plus",
    "acs_built_2010_2019",
    "acs_built_1990_2009",
    "acs_built_pre_1990",
    "acs_median_home_value",
    "acs_median_hh_income",
)


def _dhc_table_slice(table_id: str) -> tuple[int, int, int]:
    """Return (segment_number, 0-based start_col, total_records) from dhc_2020_table_segments.csv."""
    seg_df = pd.read_csv(DHC_SEGMENTS_PATH)
    row = seg_df[seg_df["TABLE_ID"] == table_id]
    if row.empty:
        raise ValueError(f"DHC table {table_id} not found in {DHC_SEGMENTS_PATH}")
    seg_num = int(row.iloc[0]["SEGMENT_NUMBER"])
    sort_order = int(row.iloc[0]["TABLE_SORT_ORDER"])
    tot_rec = int(row.iloc[0]["TOTAL_RECORDS"])
    preceding = seg_df[
        (seg_df["SEGMENT_NUMBER"] == seg_num) & (seg_df["TABLE_SORT_ORDER"] < sort_order)
    ]["TOTAL_RECORDS"].sum()
    # 5 header fields precede table records: FILEID|STUSAB|CHARITER|CIFSN|LOGRECNO
    start_col = 5 + int(preceding)
    return seg_num, start_col, tot_rec


def load_dhc_2020_data(
    block_geoids: set[str],
    bg_geoids: set[str],
    tract_geoids: set[str],
) -> dict[str, Any]:
    """Load 2020 DHC P12 (blocks, BGs, TTSD) and PCT12 (tracts, TTSD), verifying OR state sum."""
    # Verify metadata files parse cleanly
    p12_meta = json.loads(DHC_P12_META_PATH.read_text(encoding="utf-8"))["variables"]
    pct12_meta = json.loads(DHC_PCT12_META_PATH.read_text(encoding="utf-8"))["variables"]
    assert "Male:!!Under 5 years" in p12_meta["P12_003N"]["label"]
    assert "Male:!!Under 1 year" in pct12_meta["PCT12_003N"]["label"]

    p12_seg, p12_start, p12_len = _dhc_table_slice("P12")
    pct12_seg, pct12_start, pct12_len = _dhc_table_slice("PCT12")

    state_logrec: str | None = None
    ttsd_logrec: str | None = None
    or_block_logrecs: set[str] = set()
    block_logrec_to_geoid: dict[str, str] = {}
    bg_logrec_to_geoid: dict[str, str] = {}
    tract_logrec_to_geoid: dict[str, str] = {}

    with zipfile.ZipFile(DHC_ZIP_PATH) as zf:
        with zf.open("orgeo2020.dhc") as f:
            for raw in f:
                parts = raw.decode("latin1").rstrip("\r\n").split("|")
                sumlev = parts[2]
                geocomp = parts[4]
                logrec = parts[7]
                geoid = parts[8]
                geocode = parts[9]
                if sumlev == "040" and geocomp == "00":
                    state_logrec = logrec
                elif sumlev == "970" and geoid == TTSD_ACS_GEOID:
                    ttsd_logrec = logrec
                elif sumlev == "100":
                    or_block_logrecs.add(logrec)
                    if geocode in block_geoids:
                        block_logrec_to_geoid[logrec] = geocode
                elif sumlev == "150" and geocode in bg_geoids:
                    bg_logrec_to_geoid[logrec] = geocode
                elif sumlev == "140" and geocode in tract_geoids:
                    tract_logrec_to_geoid[logrec] = geocode

        if state_logrec is None or ttsd_logrec is None:
            raise RuntimeError("Missing Oregon state or TTSD geography in orgeo2020.dhc")

        seg6_file = f"or{p12_seg:05d}2020.dhc"
        or_block_pop_sum = 0
        state_p12_pop = 0
        block_p12: dict[str, dict[str, int]] = {}
        bg_p12_pop: dict[str, int] = {}
        ttsd_p12: dict[str, int] = {}

        with zf.open(seg6_file) as f:
            for raw in f:
                parts = raw.decode("latin1").rstrip("\r\n").split("|")
                lr = parts[4]
                if lr in or_block_logrecs:
                    or_block_pop_sum += int(parts[p12_start])
                if lr == state_logrec:
                    state_p12_pop = int(parts[p12_start])
                if lr in block_logrec_to_geoid:
                    vals = [int(x) for x in parts[p12_start : p12_start + p12_len]]
                    gc = block_logrec_to_geoid[lr]
                    a0_4 = vals[2] + vals[26]
                    a5_9 = vals[3] + vals[27]
                    a10_14 = vals[4] + vals[28]
                    a15_17 = vals[5] + vals[29]
                    block_p12[gc] = {
                        "dhc_2020_pop": vals[0],
                        "dhc_2020_age_0_4": a0_4,
                        "dhc_2020_age_5_9": a5_9,
                        "dhc_2020_age_10_14": a10_14,
                        "dhc_2020_age_15_17": a15_17,
                        "dhc_2020_age_0_17": a0_4 + a5_9 + a10_14 + a15_17,
                    }
                if lr in bg_logrec_to_geoid:
                    bg_p12_pop[bg_logrec_to_geoid[lr]] = int(parts[p12_start])
                if lr == ttsd_logrec:
                    vals = [int(x) for x in parts[p12_start : p12_start + p12_len]]
                    a0_4 = vals[2] + vals[26]
                    a5_9 = vals[3] + vals[27]
                    a10_14 = vals[4] + vals[28]
                    a15_17 = vals[5] + vals[29]
                    ttsd_p12 = {
                        "dhc_2020_pop": vals[0],
                        "dhc_2020_age_0_4": a0_4,
                        "dhc_2020_age_5_9": a5_9,
                        "dhc_2020_age_10_14": a10_14,
                        "dhc_2020_age_15_17": a15_17,
                        "dhc_2020_age_0_17": a0_4 + a5_9 + a10_14 + a15_17,
                    }

        if state_p12_pop != OREGON_2020_DHC_POP or or_block_pop_sum != OREGON_2020_DHC_POP:
            raise AssertionError(
                f"Oregon 2020 DHC verification failed: state={state_p12_pop}, "
                f"sum_blocks={or_block_pop_sum}, expected={OREGON_2020_DHC_POP}"
            )

        # Verify Segment 21 (PCT12) consistency at state & TTSD level
        seg21_file = f"or{pct12_seg:05d}2020.dhc"
        state_pct12_pop = 0
        ttsd_pct12_k_age5 = 0
        with zf.open(seg21_file) as f:
            for raw in f:
                parts = raw.decode("latin1").rstrip("\r\n").split("|")
                lr = parts[4]
                if lr == state_logrec:
                    state_pct12_pop = int(parts[pct12_start])
                elif lr == ttsd_logrec:
                    vals = [int(x) for x in parts[pct12_start : pct12_start + pct12_len]]
                    assert vals[0] == ttsd_p12["dhc_2020_pop"]
                    # Male 0..4 (indices 2..6) + Female 0..4 (indices 106..110) == P12 0-4
                    pct_0_4 = sum(vals[2:7]) + sum(vals[106:111])
                    pct_5_9 = sum(vals[7:12]) + sum(vals[111:116])
                    assert pct_0_4 == ttsd_p12["dhc_2020_age_0_4"]
                    assert pct_5_9 == ttsd_p12["dhc_2020_age_5_9"]
                    # Single-year age 5 in 2020 TTSD DHC
                    ttsd_pct12_k_age5 = vals[7] + vals[111]

        if state_pct12_pop != OREGON_2020_DHC_POP:
            raise AssertionError(f"State PCT12 total {state_pct12_pop} != {OREGON_2020_DHC_POP}")

    return {
        "oregon_state_pop": state_p12_pop,
        "oregon_blocks_pop_sum": or_block_pop_sum,
        "block_p12": block_p12,
        "bg_p12_pop": bg_p12_pop,
        "ttsd_p12": ttsd_p12,
        "ttsd_pct12_age5_2020": ttsd_pct12_k_age5,
    }


def _load_acs_tables_and_verify() -> dict[str, pd.DataFrame]:
    """Load the 8 filtered 2024 ACS 5-Year CSVs and verify against Table Shells & Oregon Geos."""
    # Verify documentation lookup files are readable and consistent
    shells = pd.read_csv(ACS_TABLE_SHELLS_PATH, sep="|")
    for tbl in ACS_TABLES:
        assert not shells[shells["Table ID"] == tbl.upper()].empty, f"Missing {tbl} in Table Shells"
    geos_or = pd.read_csv(ACS_GEOS_OR_PATH)
    assert TTSD_ACS_GEOID in set(geos_or["GEO_ID"].astype(str)), "TTSD GEO_ID missing in Geos20245YR_OR.csv"

    tables: dict[str, pd.DataFrame] = {}
    for tbl in ACS_TABLES:
        df = pd.read_csv(CENSUS_DIR / f"acs_2024_{tbl}_wash_clack_ttsd.csv")
        tables[tbl] = df.set_index("GEO_ID")
    return tables


def _calc_cv_pct(est: float, moe: float) -> float:
    """Compute Coefficient of Variation (%) from 90% MOE."""
    if est <= 0.0 or math.isnan(est) or math.isnan(moe):
        return float("nan")
    se = moe / Z_90
    return 100.0 * se / est


def _calc_share_moe(est_num: float, moe_num: float, est_den: float, moe_den: float) -> float:
    """Census ACS analytical proportion MOE with ratio fallback when radicand < 0."""
    if est_den <= 0.0:
        return float("nan")
    p = est_num / est_den
    rad = moe_num**2 - (p**2) * (moe_den**2)
    if rad < 0.0:
        rad = moe_num**2 + (p**2) * (moe_den**2)
    return math.sqrt(rad) / est_den


def _build_bg_weights(
    crosswalk_df: pd.DataFrame,
    blocks_df: gpd.GeoDataFrame,
    bg_dhc_pop: dict[str, int],
    bg_shp_area: dict[str, float],
    weight_col: str,
) -> dict[str, dict[str, float]]:
    """Compute {school: {bg_geoid: allocation_weight}} using 2020 DHC BG population denominators."""
    blk_pop_map = blocks_df.set_index("GEOID")["dhc_2020_pop"].to_dict()
    blk_area_map = blocks_df.set_index("GEOID")["block_area_sqft"].to_dict()

    work = crosswalk_df[["block_geoid", "bg_geoid", "canonical_school_name", weight_col]].copy()
    work["w_pop"] = work[weight_col] * work["block_geoid"].map(blk_pop_map)
    work["w_area"] = work[weight_col] * work["block_geoid"].map(blk_area_map)

    grp = work.groupby(["canonical_school_name", "bg_geoid"], as_index=False).agg(
        w_pop=("w_pop", "sum"),
        w_area=("w_area", "sum"),
    )
    out: dict[str, dict[str, float]] = {s: {} for s in CANONICAL_11_SCHOOLS}
    for row in grp.itertuples():
        bg = str(row.bg_geoid)
        pop_denom = bg_dhc_pop.get(bg, 0)
        if pop_denom > 0:
            w = float(row.w_pop) / float(pop_denom)
        else:
            area_denom = bg_shp_area.get(bg, 0.0)
            w = float(row.w_area) / float(area_denom) if area_denom > 0.0 else 0.0
        if w > 0.0:
            out[str(row.canonical_school_name)][bg] = w
    return out


def _eval_acs_metrics_for_weights(
    bg_weights: dict[str, float],
    acs: dict[str, pd.DataFrame],
) -> tuple[dict[str, dict[str, float]], dict[str, int]]:
    """Aggregate all ACS metrics and analytical MOEs for a {bg_geoid: weight} map."""
    # First aggregate counts for every MetricSpec
    results: dict[str, dict[str, float]] = {}

    def _agg_cols(tbl: str, indices: tuple[int, ...]) -> tuple[float, float]:
        df = acs[tbl]
        pfx = tbl.upper()
        e_cols = [f"{pfx}_E{i:03d}" for i in indices]
        m_cols = [f"{pfx}_M{i:03d}" for i in indices]
        est = 0.0
        var_moe = 0.0
        for bg, w in bg_weights.items():
            row = df.loc[f"1500000US{bg}"]
            est += w * float(sum(row[c] for c in e_cols))
            var_moe += (w**2) * float(sum(float(row[c]) ** 2 for c in m_cols))
        return est, math.sqrt(var_moe)

    for spec in ACS_COUNT_AND_SHARE_SPECS:
        if not spec.is_pct:
            est, moe = _agg_cols(spec.table, spec.num_indices)
            results[spec.name] = {"est": est, "moe": moe, "cv": _calc_cv_pct(est, moe)}
        else:
            assert spec.den_indices is not None
            num_e, num_m = _agg_cols(spec.table, spec.num_indices)
            den_e, den_m = _agg_cols(spec.table, spec.den_indices)
            p_est = (100.0 * num_e / den_e) if den_e > 0.0 else float("nan")
            p_moe = 100.0 * _calc_share_moe(num_e, num_m, den_e, den_m)
            results[spec.name] = {"est": p_est, "moe": p_moe, "cv": _calc_cv_pct(p_est, p_moe)}

    # Weighted medians with parent-tract fallback when suppressed (<0 or NaN)
    fallback_counts: dict[str, int] = {}
    median_specs = (
        ("acs_median_home_value", "b25077", "b25003", 2),
        ("acs_median_hh_income", "b19013", "b11005", 1),
    )
    for m_name, med_tbl, wt_tbl, wt_idx in median_specs:
        med_df = acs[med_tbl]
        wt_df = acs[wt_tbl]
        e_col = f"{med_tbl.upper()}_E001"
        m_col = f"{med_tbl.upper()}_M001"
        wt_col = f"{wt_tbl.upper()}_E{wt_idx:03d}"

        raw_wts: list[tuple[str, float, float, float, bool]] = []
        fb_bgs = 0
        for bg, w in bg_weights.items():
            bg_gid = f"1500000US{bg}"
            tr_gid = f"1400000US{bg[:11]}"
            units_w = w * float(wt_df.loc[bg_gid, wt_col])
            if units_w <= 0.0:
                continue
            val_e = float(med_df.loc[bg_gid, e_col])
            val_m = float(med_df.loc[bg_gid, m_col])
            used_fb = False
            if val_e < 0.0 or val_m < 0.0 or math.isnan(val_e) or math.isnan(val_m):
                val_e = float(med_df.loc[tr_gid, e_col])
                val_m = float(med_df.loc[tr_gid, m_col])
                used_fb = True
                fb_bgs += 1
            raw_wts.append((bg[:11], units_w, val_e, val_m, used_fb))

        fallback_counts[m_name] = fb_bgs
        tot_u = sum(r[1] for r in raw_wts)
        if tot_u > 0.0:
            est_med = sum((r[1] / tot_u) * r[2] for r in raw_wts)
            # Group fallback BGs sharing the same parent tract to avoid over-assuming independence
            ind_var = 0.0
            tract_fb_weights: dict[str, tuple[float, float]] = {}
            for tract_id, u_w, _, val_m, used_fb in raw_wts:
                norm_u = u_w / tot_u
                if used_fb:
                    prev_u, _ = tract_fb_weights.get(tract_id, (0.0, val_m))
                    tract_fb_weights[tract_id] = (prev_u + norm_u, val_m)
                else:
                    ind_var += (norm_u * val_m) ** 2
            fb_var = sum((sum_u * tr_m) ** 2 for sum_u, tr_m in tract_fb_weights.values())
            moe_med = math.sqrt(ind_var + fb_var)
        else:
            est_med, moe_med = float("nan"), float("nan")
        results[m_name] = {"est": est_med, "moe": moe_med, "cv": _calc_cv_pct(est_med, moe_med)}

    return results, fallback_counts


def _eval_district_benchmark(acs: dict[str, pd.DataFrame]) -> dict[str, dict[str, float]]:
    """Evaluate official TTSD 9700000US4112240 ACS benchmark row."""
    results: dict[str, dict[str, float]] = {}
    for spec in ACS_COUNT_AND_SHARE_SPECS:
        df = acs[spec.table]
        row = df.loc[TTSD_ACS_GEOID]
        pfx = spec.table.upper()
        num_e = float(sum(row[f"{pfx}_E{i:03d}"] for i in spec.num_indices))
        num_m = math.sqrt(sum(float(row[f"{pfx}_M{i:03d}"]) ** 2 for i in spec.num_indices))
        if not spec.is_pct:
            results[spec.name] = {"est": num_e, "moe": num_m, "cv": _calc_cv_pct(num_e, num_m)}
        else:
            assert spec.den_indices is not None
            den_e = float(sum(row[f"{pfx}_E{i:03d}"] for i in spec.den_indices))
            den_m = math.sqrt(sum(float(row[f"{pfx}_M{i:03d}"]) ** 2 for i in spec.den_indices))
            p_est = (100.0 * num_e / den_e) if den_e > 0.0 else float("nan")
            p_moe = 100.0 * _calc_share_moe(num_e, num_m, den_e, den_m)
            results[spec.name] = {"est": p_est, "moe": p_moe, "cv": _calc_cv_pct(p_est, p_moe)}

    for m_name, tbl in (("acs_median_home_value", "b25077"), ("acs_median_hh_income", "b19013")):
        row = acs[tbl].loc[TTSD_ACS_GEOID]
        est = float(row[f"{tbl.upper()}_E001"])
        moe = float(row[f"{tbl.upper()}_M001"])
        results[m_name] = {"est": est, "moe": moe, "cv": _calc_cv_pct(est, moe)}
    return results


def build_census_crosswalk_and_profiles(
    output_dir: Path = PROCESSED_DIR,
    write_outputs: bool = True,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build block-to-school 2020 DHC crosswalk and 2024 ACS school demographic profiles."""
    boundaries_path = output_dir / "attendance_boundaries_2026_27.geojson"
    qc_path = output_dir / "boundary_georef_qc.json"
    if not boundaries_path.exists() or not qc_path.exists():
        raise FileNotFoundError(
            "Attendance boundaries and QC JSON must be generated before running census_crosswalk.py"
        )

    qc = json.loads(qc_path.read_text(encoding="utf-8"))
    rmse_m = float(qc["georeferencing"]["control_point_rmse_m"])
    edge_threshold_m = max(rmse_m, 100.0)

    schools_gdf = gpd.read_file(boundaries_path).to_crs(epsg=2913)
    schools = sorted(schools_gdf["canonical_school_name"].tolist())
    school_geoms = schools_gdf.set_index("canonical_school_name")["geometry"].to_dict()

    # Build internal elementary boundary linework (pairs of schools sharing > 10m border)
    internal_borders = []
    for i, s1 in enumerate(schools):
        for s2 in schools[i + 1 :]:
            shared = school_geoms[s1].boundary.intersection(school_geoms[s2].boundary)
            if not shared.is_empty and shared.length * FT_TO_M > 10.0:
                internal_borders.append(shared)
    internal_border_net = unary_union(internal_borders)

    blocks = gpd.read_file(BLOCKS_PATH).to_crs(epsg=2913)
    blocks["block_area_sqft"] = blocks.geometry.area
    blocks["bg_geoid"] = blocks["GEOID"].str[:12]
    blocks["tract_geoid"] = blocks["GEOID"].str[:11]
    blocks["dist_to_internal_boundary_m"] = blocks.geometry.distance(internal_border_net) * FT_TO_M
    blocks["boundary_edge_flag"] = blocks["dist_to_internal_boundary_m"] <= edge_threshold_m

    dhc_data = load_dhc_2020_data(
        block_geoids=set(blocks["GEOID"].astype(str)),
        bg_geoids=set(blocks["bg_geoid"].astype(str)),
        tract_geoids=set(blocks["tract_geoid"].astype(str)),
    )
    block_p12 = dhc_data["block_p12"]
    for col in (
        "dhc_2020_pop",
        "dhc_2020_age_0_4",
        "dhc_2020_age_5_9",
        "dhc_2020_age_10_14",
        "dhc_2020_age_15_17",
        "dhc_2020_age_0_17",
    ):
        blocks[col] = blocks["GEOID"].map(lambda g, c=col: block_p12[str(g)][c])

    # Area-weighted intersection in EPSG:2913
    inter = gpd.overlay(
        blocks[
            [
                "GEOID",
                "bg_geoid",
                "tract_geoid",
                "block_area_sqft",
                "dist_to_internal_boundary_m",
                "boundary_edge_flag",
                "dhc_2020_pop",
                "dhc_2020_age_0_4",
                "dhc_2020_age_5_9",
                "dhc_2020_age_10_14",
                "dhc_2020_age_15_17",
                "dhc_2020_age_0_17",
                "geometry",
            ]
        ],
        schools_gdf[["canonical_school_name", "geometry"]],
        how="intersection",
        keep_geom_type=False,
    )
    inter["intersect_area_sqft"] = inter.geometry.area
    inter["area_weight"] = inter["intersect_area_sqft"] / inter["block_area_sqft"]
    inter = inter[inter["area_weight"] > 1e-5].copy()
    inter = inter.rename(columns={"GEOID": "block_geoid"})

    # Identify blocks split across >= 2 schools internally
    blk_school_cnt = inter.groupby("block_geoid")["canonical_school_name"].nunique()
    blk_ttsd_weight = inter.groupby("block_geoid")["area_weight"].sum()
    blk_dominant_school = (
        inter.sort_values("area_weight", ascending=False)
        .groupby("block_geoid")["canonical_school_name"]
        .first()
    )
    inter["is_split_internal_block"] = inter["block_geoid"].map(blk_school_cnt) > 1
    inter["block_ttsd_area_weight"] = inter["block_geoid"].map(blk_ttsd_weight)
    inter["dominant_school_name"] = inter["block_geoid"].map(blk_dominant_school)
    inter["split_relative_share"] = inter["area_weight"] / inter["block_ttsd_area_weight"]
    inter["block_area_sq_m"] = (inter["block_area_sqft"] * SQFT_TO_SQM).round(2)
    inter["intersect_area_sq_m"] = (inter["intersect_area_sqft"] * SQFT_TO_SQM).round(2)
    inter["dist_to_internal_boundary_m"] = inter["dist_to_internal_boundary_m"].round(2)

    for col in (
        "dhc_2020_pop",
        "dhc_2020_age_0_4",
        "dhc_2020_age_5_9",
        "dhc_2020_age_10_14",
        "dhc_2020_age_15_17",
        "dhc_2020_age_0_17",
    ):
        inter[f"weighted_{col}"] = (inter[col] * inter["area_weight"]).round(4)

    inter["dhc_2020_usage_note"] = DHC_USAGE_NOTE

    crosswalk_cols = [
        "block_geoid",
        "bg_geoid",
        "tract_geoid",
        "canonical_school_name",
        "area_weight",
        "block_ttsd_area_weight",
        "split_relative_share",
        "block_area_sq_m",
        "intersect_area_sq_m",
        "dist_to_internal_boundary_m",
        "boundary_edge_flag",
        "is_split_internal_block",
        "dominant_school_name",
        "dhc_2020_pop",
        "dhc_2020_age_0_4",
        "dhc_2020_age_5_9",
        "dhc_2020_age_10_14",
        "dhc_2020_age_15_17",
        "dhc_2020_age_0_17",
        "weighted_dhc_2020_pop",
        "weighted_dhc_2020_age_0_4",
        "weighted_dhc_2020_age_5_9",
        "weighted_dhc_2020_age_10_14",
        "weighted_dhc_2020_age_15_17",
        "weighted_dhc_2020_age_0_17",
        "dhc_2020_usage_note",
    ]
    crosswalk_df = (
        inter[crosswalk_cols]
        .sort_values(["canonical_school_name", "block_geoid"])
        .reset_index(drop=True)
    )

    # Prepare ACS + BG geometry area fallback
    bgs_shp = gpd.read_file(f"zip://{TIGER_BG_PATH}").to_crs(epsg=2913)
    bg_shp_area = bgs_shp.set_index("GEOID").geometry.area.to_dict()
    bg_dhc_pop = dhc_data["bg_p12_pop"]
    acs = _load_acs_tables_and_verify()

    # Baseline, All-In, All-Out, and Winner-Take-All crosswalk weights for sensitivity
    # Adversarial split reassignment acts on boundary_edge_flag split blocks with >= 5% overlap
    # so micro corner slivers (<5% overlap) do not teleport outside neighborhoods.
    sens_df = crosswalk_df.copy()
    is_nontrivial_split = (
        sens_df["boundary_edge_flag"]
        & sens_df["is_split_internal_block"]
        & (sens_df["split_relative_share"] >= 0.05)
    )
    sens_df["w_all_in"] = np.where(
        is_nontrivial_split, sens_df["block_ttsd_area_weight"], sens_df["area_weight"]
    )
    sens_df["w_all_out"] = np.where(is_nontrivial_split, 0.0, sens_df["area_weight"])
    sens_df["w_wta"] = np.where(
        sens_df["is_split_internal_block"],
        np.where(
            sens_df["dominant_school_name"] == sens_df["canonical_school_name"],
            sens_df["block_ttsd_area_weight"],
            0.0,
        ),
        sens_df["area_weight"],
    )

    w_base_by_school = _build_bg_weights(crosswalk_df, blocks, bg_dhc_pop, bg_shp_area, "area_weight")
    w_in_by_school = _build_bg_weights(sens_df, blocks, bg_dhc_pop, bg_shp_area, "w_all_in")
    w_out_by_school = _build_bg_weights(sens_df, blocks, bg_dhc_pop, bg_shp_area, "w_all_out")
    w_wta_by_school = _build_bg_weights(sens_df, blocks, bg_dhc_pop, bg_shp_area, "w_wta")

    all_metric_names = [s.name for s in ACS_COUNT_AND_SHARE_SPECS] + [
        "acs_median_home_value",
        "acs_median_hh_income",
    ]

    profile_rows: list[dict[str, Any]] = []
    for school in CANONICAL_11_SCHOOLS:
        cw_sub = crosswalk_df[crosswalk_df["canonical_school_name"] == school]
        base_res, fb_counts = _eval_acs_metrics_for_weights(w_base_by_school[school], acs)
        in_res, _ = _eval_acs_metrics_for_weights(w_in_by_school[school], acs)
        out_res, _ = _eval_acs_metrics_for_weights(w_out_by_school[school], acs)
        wta_res, _ = _eval_acs_metrics_for_weights(w_wta_by_school[school], acs)

        dhc_pop = float(cw_sub["weighted_dhc_2020_pop"].sum())
        dhc_0_4 = float(cw_sub["weighted_dhc_2020_age_0_4"].sum())
        dhc_5_9 = float(cw_sub["weighted_dhc_2020_age_5_9"].sum())
        dhc_10_14 = float(cw_sub["weighted_dhc_2020_age_10_14"].sum())
        dhc_15_17 = float(cw_sub["weighted_dhc_2020_age_15_17"].sum())
        dhc_0_17 = float(cw_sub["weighted_dhc_2020_age_0_17"].sum())

        row: dict[str, Any] = {
            "canonical_school_name": school,
            "row_type": "school",
            "geo_id": f"TTSD_ES_{school.upper().replace(' ', '_').replace('.', '')}",
            "area_sq_km": float(schools_gdf.loc[schools_gdf["canonical_school_name"] == school, "area_sq_km"].iloc[0]),
            "n_blocks_intersecting": int(len(cw_sub)),
            "n_boundary_edge_blocks": int(cw_sub["boundary_edge_flag"].sum()),
            "n_split_internal_blocks": int(cw_sub["is_split_internal_block"].sum()),
            "n_bg_contributing": len(w_base_by_school[school]),
            "b19013_tract_fallback_bgs": int(fb_counts["acs_median_hh_income"]),
            "b25077_tract_fallback_bgs": int(fb_counts["acs_median_home_value"]),
            "dhc_2020_pop": round(dhc_pop, 2),
            "dhc_2020_age_0_4": round(dhc_0_4, 2),
            "dhc_2020_age_5_9": round(dhc_5_9, 2),
            "dhc_2020_age_10_14": round(dhc_10_14, 2),
            "dhc_2020_age_15_17": round(dhc_15_17, 2),
            "dhc_2020_age_0_17": round(dhc_0_17, 2),
            "dhc_2020_pct_age_0_4": round(100.0 * dhc_0_4 / dhc_pop, 2) if dhc_pop > 0 else float("nan"),
            "dhc_2020_pct_age_5_9": round(100.0 * dhc_5_9 / dhc_pop, 2) if dhc_pop > 0 else float("nan"),
            "dhc_2020_pct_age_0_17": round(100.0 * dhc_0_17 / dhc_pop, 2) if dhc_pop > 0 else float("nan"),
        }

        low_rel_list: list[str] = []
        max_cv = 0.0
        max_edge_sens = 0.0
        max_edge_sens_all = 0.0
        for m in all_metric_names:
            est = base_res[m]["est"]
            moe = base_res[m]["moe"]
            cv = base_res[m]["cv"]
            is_low = bool((not math.isnan(cv) and cv > CV_RELIABILITY_THRESHOLD_PCT) or (est <= 0 and moe > 0))
            if m in KEY_RELIABILITY_METRICS and is_low:
                low_rel_list.append(m)
            if not math.isnan(cv):
                max_cv = max(max_cv, cv)

            e_in = in_res[m]["est"]
            e_out = out_res[m]["est"]
            e_wta = wta_res[m]["est"]
            if est > 0.0 and not math.isnan(est):
                edge_sens = 100.0 * max(abs(e_in - est), abs(e_out - est)) / est
                wta_shift = 100.0 * abs(e_wta - est) / est
            else:
                edge_sens = float("nan")
                wta_shift = float("nan")
            if m in KEY_RELIABILITY_METRICS and not math.isnan(edge_sens):
                max_edge_sens_all = max(max_edge_sens_all, edge_sens)
                if est >= 25.0:
                    max_edge_sens = max(max_edge_sens, edge_sens)

            row[f"{m}_est"] = round(est, 2) if not math.isnan(est) else float("nan")
            row[f"{m}_moe"] = round(moe, 2) if not math.isnan(moe) else float("nan")
            row[f"{m}_cv_pct"] = round(cv, 2) if not math.isnan(cv) else float("nan")
            row[f"{m}_low_rel"] = is_low
            row[f"{m}_edge_sens_pct"] = round(edge_sens, 2) if not math.isnan(edge_sens) else float("nan")
            row[f"{m}_wta_shift_pct"] = round(wta_shift, 2) if not math.isnan(wta_shift) else float("nan")

        row["low_reliability_cv_gt_30pct"] = len(low_rel_list) > 0
        row["low_reliability_metrics"] = ",".join(low_rel_list)
        row["max_cv_pct"] = round(max_cv, 2)
        row["boundary_edge_sensitivity"] = round(max_edge_sens, 2)
        row["boundary_edge_sensitivity_all_metrics"] = round(max_edge_sens_all, 2)
        row["edge_threshold_m"] = round(edge_threshold_m, 2)
        row["notes"] = f"{DHC_USAGE_NOTE} {ACS_MOVED_IN_NOTE}"
        profile_rows.append(row)

    # Append official TTSD 9700000US4112240 District Benchmark row
    ttsd_acs = _eval_district_benchmark(acs)
    ttsd_dhc = dhc_data["ttsd_p12"]
    d_pop = float(ttsd_dhc["dhc_2020_pop"])
    bench_row: dict[str, Any] = {
        "canonical_school_name": TTSD_BENCHMARK_LABEL,
        "row_type": "district_acs_benchmark",
        "geo_id": TTSD_ACS_GEOID,
        "area_sq_km": float(qc["area_reconciliation"]["census_unsd_4112240_sq_km"]),
        "n_blocks_intersecting": 0,
        "n_boundary_edge_blocks": 0,
        "n_split_internal_blocks": 0,
        "n_bg_contributing": 0,
        "b19013_tract_fallback_bgs": 0,
        "b25077_tract_fallback_bgs": 0,
        "dhc_2020_pop": d_pop,
        "dhc_2020_age_0_4": float(ttsd_dhc["dhc_2020_age_0_4"]),
        "dhc_2020_age_5_9": float(ttsd_dhc["dhc_2020_age_5_9"]),
        "dhc_2020_age_10_14": float(ttsd_dhc["dhc_2020_age_10_14"]),
        "dhc_2020_age_15_17": float(ttsd_dhc["dhc_2020_age_15_17"]),
        "dhc_2020_age_0_17": float(ttsd_dhc["dhc_2020_age_0_17"]),
        "dhc_2020_pct_age_0_4": round(100.0 * ttsd_dhc["dhc_2020_age_0_4"] / d_pop, 2),
        "dhc_2020_pct_age_5_9": round(100.0 * ttsd_dhc["dhc_2020_age_5_9"] / d_pop, 2),
        "dhc_2020_pct_age_0_17": round(100.0 * ttsd_dhc["dhc_2020_age_0_17"] / d_pop, 2),
    }
    b_low_rel: list[str] = []
    b_max_cv = 0.0
    for m in all_metric_names:
        est = ttsd_acs[m]["est"]
        moe = ttsd_acs[m]["moe"]
        cv = ttsd_acs[m]["cv"]
        is_low = bool(not math.isnan(cv) and cv > CV_RELIABILITY_THRESHOLD_PCT)
        if m in KEY_RELIABILITY_METRICS and is_low:
            b_low_rel.append(m)
        if not math.isnan(cv):
            b_max_cv = max(b_max_cv, cv)
        bench_row[f"{m}_est"] = round(est, 2)
        bench_row[f"{m}_moe"] = round(moe, 2)
        bench_row[f"{m}_cv_pct"] = round(cv, 2)
        bench_row[f"{m}_low_rel"] = is_low
        bench_row[f"{m}_edge_sens_pct"] = 0.0
        bench_row[f"{m}_wta_shift_pct"] = 0.0

    bench_row["low_reliability_cv_gt_30pct"] = len(b_low_rel) > 0
    bench_row["low_reliability_metrics"] = ",".join(b_low_rel)
    bench_row["max_cv_pct"] = round(b_max_cv, 2)
    bench_row["boundary_edge_sensitivity"] = 0.0
    bench_row["boundary_edge_sensitivity_all_metrics"] = 0.0
    bench_row["edge_threshold_m"] = round(edge_threshold_m, 2)
    bench_row["notes"] = (
        f"Official Census 2024 ACS 5-Year & 2020 DHC benchmark for {TTSD_ACS_GEOID} "
        f"(Census UNSD boundary=62.24 sq km, DHC pop=87,667, ACS pop=85,054). "
        f"Sum of 11 Metro RLIS school zones (64.41 sq km) is 92,830 DHC / 91,521 ACS "
        f"due to NW Mary Woodward (2,716 DHC) and S Tualatin/Byrom (3,148 DHC) Metro-vs-TIGER boundary diffs. "
        f"{DHC_USAGE_NOTE} {ACS_MOVED_IN_NOTE}"
    )
    profile_rows.append(bench_row)

    profiles_df = pd.DataFrame(profile_rows)

    if write_outputs:
        output_dir.mkdir(parents=True, exist_ok=True)
        crosswalk_df.to_parquet(output_dir / "block_to_school_crosswalk.parquet", index=False)
        crosswalk_df.to_csv(output_dir / "block_to_school_crosswalk.csv", index=False)
        profiles_df.to_parquet(output_dir / "census_school_profiles.parquet", index=False)
        profiles_df.to_csv(output_dir / "census_school_profiles.csv", index=False)

    return crosswalk_df, profiles_df


if __name__ == "__main__":
    cw, prof = build_census_crosswalk_and_profiles()
    print(
        f"[census_crosswalk] Crosswalk rows={len(cw)} ({cw['block_geoid'].nunique()} unique blocks), "
        f"profiles rows={len(prof)} ({len(prof.columns)} cols)"
    )
    cols_show = [
        "canonical_school_name",
        "dhc_2020_pop",
        "acs_pop_total_est",
        "acs_age_5_9_est",
        "acs_age_5_9_cv_pct",
        "acs_pct_hh_with_kids_u18_est",
        "acs_pct_owner_occ_est",
        "acs_pct_hhldr_65_plus_est",
        "acs_pct_moved_pre_2010_est",
        "acs_pct_built_2020_plus_est",
        "acs_median_home_value_est",
        "acs_median_hh_income_est",
        "boundary_edge_sensitivity",
    ]
    print(prof[cols_show].to_string(index=False))
