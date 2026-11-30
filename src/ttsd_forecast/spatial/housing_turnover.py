from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any, Final

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy import stats

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, PROCESSED_DIR, RAW_DIR

TAXLOTS_PATH: Final[Path] = RAW_DIR / "gis_housing" / "metro_rlis_taxlots_ttsd_bbox.json"
TAXLOTS_ADDL_PATH: Final[Path] = (
    RAW_DIR / "gis_housing" / "metro_rlis_taxlot_additional_ttsd_bbox.json"
)
BOUNDARIES_PATH: Final[Path] = PROCESSED_DIR / "attendance_boundaries_2026_27.geojson"
CENSUS_PROFILES_PATH: Final[Path] = PROCESSED_DIR / "census_school_profiles.parquet"
OBSERVED_ENROLLMENT_PATH: Final[Path] = PROCESSED_DIR / "observed_enrollment.parquet"
PRELIM_ENROLLMENT_PATH: Final[Path] = PROCESSED_DIR / "prelim_2026_27_enrollment.parquet"
CLOSURE_FACTCHECK_PATH: Final[Path] = PROCESSED_DIR / "closure_factcheck_results.json"

DISTRICT_TOTAL_LABEL: Final[str] = "TTSD District Total"
TTSD_BENCHMARK_LABEL: Final[str] = "Tigard-Tualatin SD 23J (ACS Benchmark)"

ARMS_LENGTH_MIN_PRICE: Final[int] = 50_000
MIN_VALID_SALE_YEAR: Final[int] = 1950
MAX_VALID_SALE_YEAR: Final[int] = 2026
SALEDATE_PATTERN: Final[re.Pattern[str]] = re.compile(r"^(\d{4})(\d{2})$")

MFR_UNIT_COUNT_CAVEAT: Final[str] = (
    "Metro RLIS taxlots count parcels/accounts rather than rental apartment units: "
    "mfr_parcels_built_2016_2025 captures individually platted condo/townhome taxlots "
    "(PROP_CODE=102, n=163 districtwide), while multi-unit apartment parcels "
    "(PROP_CODE=701/781/232, n=217) largely lack YEARBUILT (214/217 have YEARBUILT=0) "
    "and carry one parcel per complex."
)

SALEDATE_RECENCY_CAVEAT: Final[str] = (
    "Metro RLIS stores only each parcel's single most recent recorded sale (SALEDATE/SALEPRICE). "
    "Parcels that sold in 2023-2025 and resold in 2026 roll into 2026, slightly truncating "
    "2023-2025 counts; partial-2026 sensitivity (pct_sfr_turnover_2023_2026) is also reported."
)

HYPOTHESIS_BENCHMARK_SCHOOLS: Final[tuple[str, ...]] = (
    "Alberta Rider",
    "Art Rutkin",
    "Mary Woodward",
    "Deer Creek",
)

BOUNDARY_STABLE_POST_SPLIT_SCHOOLS: Final[tuple[str, ...]] = (
    "Alberta Rider",
    "Charles F. Tigard",
    "Edward Byrom",
    "James Templeton",
    "Metzger",
    "Tualatin",
)


def _round_or_none(val: Any, digits: int = 2) -> float | None:
    if val is None or pd.isna(val):
        return None
    fval = float(val)
    if math.isnan(fval) or math.isinf(fval):
        return None
    return round(fval, digits)


def _parse_sale_year_series(saledate_series: pd.Series) -> tuple[pd.Series, dict[str, int]]:
    """Parse YYYYMM SALEDATE strings cleanly, clamping invalid months and out-of-range years."""
    cleaned = saledate_series.fillna("").astype(str).str.strip()
    years = pd.Series(np.nan, index=saledate_series.index, dtype=float)
    n_blank = int((cleaned == "").sum())
    n_malformed = 0
    n_bad_month = 0
    n_out_of_range_year = 0

    for idx, val in cleaned.items():
        if not val:
            continue
        match = SALEDATE_PATTERN.match(val)
        if not match:
            n_malformed += 1
            continue
        yr = int(match.group(1))
        mo = int(match.group(2))
        if mo < 1 or mo > 12:
            n_bad_month += 1
            continue
        if yr < MIN_VALID_SALE_YEAR or yr > MAX_VALID_SALE_YEAR:
            n_out_of_range_year += 1
            continue
        years.at[idx] = float(yr)

    audit = {
        "n_blank": n_blank,
        "n_malformed": n_malformed,
        "n_bad_month": n_bad_month,
        "n_out_of_range_year": n_out_of_range_year,
        "n_valid_saledate": int(years.notna().sum()),
    }
    return years, audit


def load_and_spatial_join_taxlots(
    boundaries_path: Path = BOUNDARIES_PATH,
    taxlots_path: Path = TAXLOTS_PATH,
    taxlots_addl_path: Path = TAXLOTS_ADDL_PATH,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Spatially join Metro RLIS taxlot centroids (EPSG:2913) strictly inside the 11 school boundaries."""
    boundaries = gpd.read_file(boundaries_path).to_crs(epsg=2913)
    boundaries_subset = boundaries[["canonical_school_name", "geometry"]]

    raw_primary = json.loads(taxlots_path.read_text(encoding="utf-8"))
    primary_df = pd.DataFrame(raw_primary["records"])
    primary_gdf = gpd.GeoDataFrame(
        primary_df,
        geometry=gpd.points_from_xy(primary_df["X_COORD"], primary_df["Y_COORD"]),
        crs="EPSG:2913",
    )
    joined_primary = gpd.sjoin(
        primary_gdf, boundaries_subset, how="inner", predicate="within"
    ).drop(columns=["geometry", "index_right"])

    if joined_primary["TLID"].duplicated().any():
        n_dup = int(joined_primary["TLID"].duplicated().sum())
        raise ValueError(f"Expected unique TLID inside TTSD primary taxlots, found {n_dup} duplicates")

    raw_addl = json.loads(taxlots_addl_path.read_text(encoding="utf-8"))
    addl_df = pd.DataFrame(raw_addl["records"])
    addl_gdf = gpd.GeoDataFrame(
        addl_df,
        geometry=gpd.points_from_xy(addl_df["X_COORD"], addl_df["Y_COORD"]),
        crs="EPSG:2913",
    )
    joined_addl = gpd.sjoin(
        addl_gdf, boundaries_subset, how="inner", predicate="within"
    ).drop(columns=["geometry", "index_right"])

    prim_acc_overlap = int(
        joined_addl["PRIMACCNUM"].astype(str).isin(joined_primary["PRIMACCNUM"].astype(str)).sum()
    )
    bbox_counties = primary_df["COUNTY"].value_counts().to_dict()
    ttsd_counties = joined_primary["COUNTY"].value_counts().to_dict()
    addl_counties = joined_addl["COUNTY"].value_counts().to_dict()

    audit = {
        "bbox_primary_taxlots": int(len(primary_df)),
        "ttsd_primary_taxlots": int(len(joined_primary)),
        "bbox_additional_records": int(len(addl_df)),
        "ttsd_additional_records": int(len(joined_addl)),
        "ttsd_additional_unique_tlids": int(joined_addl["TLID"].nunique()),
        "ttsd_has_many_primary_count": int((joined_primary["HAS_MANY"] == 1).sum()),
        "ttsd_additional_primaccnum_overlap_with_primary": prim_acc_overlap,
        "bbox_county_counts": {str(k): int(v) for k, v in bbox_counties.items()},
        "ttsd_primary_county_counts": {str(k): int(v) for k, v in ttsd_counties.items()},
        "ttsd_additional_county_counts": {str(k): int(v) for k, v in addl_counties.items()},
        "county_schema_notes": {
            "W": "Washington County covers 97.57% of TTSD parcels (all 11 schools); includes PROP_CODE 101/191/707 SFR and 102 condos with YEARBUILT + 701/781/232 apartments (mostly YEARBUILT=0).",
            "C": "Clackamas County covers 2.43% of TTSD parcels (exclusively in Bridgeport zone, 761 parcels); clean YEARBUILT/SALEDATE coverage on SFR (674/677 with YEARBUILT>0), 2 MFR (701) parcels, 0 PROP_CODE=102 condos.",
            "M": "Multnomah County appears in the TTSD bounding box outside district boundaries (0 parcels strictly inside TTSD).",
        },
    }
    return joined_primary.reset_index(drop=True), joined_addl.reset_index(drop=True), audit


def _summarize_additional_residential(addl_df: pd.DataFrame) -> dict[str, dict[str, Any]]:
    """Aggregate residential (SFR/MFR) additional accounts by TLID without double-counting."""
    res_addl = addl_df[addl_df["LANDUSE"].isin(["SFR", "MFR"])].copy()
    res_addl["sale_year_tmp"], _ = _parse_sale_year_series(res_addl["SALEDATE"])
    summary: dict[str, dict[str, Any]] = {}

    for tid, grp in res_addl.groupby("TLID"):
        yb_pos = grp[grp["YEARBUILT"] > 0]
        best = yb_pos.iloc[0] if not yb_pos.empty else grp.iloc[0]
        valid_sales = grp[
            (grp["SALEPRICE"] >= ARMS_LENGTH_MIN_PRICE) & grp["sale_year_tmp"].notna()
        ].sort_values("SALEDATE", ascending=False)
        best_sale = valid_sales.iloc[0] if not valid_sales.empty else None
        summary[str(tid)] = {
            "landuse": str(best["LANDUSE"]).strip(),
            "prop_code": str(best["PROP_CODE"]).strip(),
            "yearbuilt": int(best["YEARBUILT"]),
            "bldgsqft": int(best["BLDGSQFT"]),
            "totalval_sum": int(grp["TOTALVAL"].sum()),
            "assessval_sum": int(grp["ASSESSVAL"].sum()),
            "saledate": str(best_sale["SALEDATE"]).strip() if best_sale is not None else "",
            "saleprice": int(best_sale["SALEPRICE"]) if best_sale is not None else 0,
            "n_addl_res_accounts": int(len(grp)),
        }
    return summary


def reconcile_and_classify_parcels(
    primary_df: pd.DataFrame,
    addl_df: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Reconcile HAS_MANY additional accounts onto primary TLIDs, drop empty tracts, parse sales."""
    df = primary_df.copy()
    df["LANDUSE"] = df["LANDUSE"].fillna("").astype(str).str.strip()
    df["PROP_CODE"] = df["PROP_CODE"].fillna("").astype(str).str.strip()
    df["SALEDATE"] = df["SALEDATE"].fillna("").astype(str).str.strip()
    df["JURIS_CITY"] = df["JURIS_CITY"].fillna("").astype(str).str.strip()
    df["COUNTY"] = df["COUNTY"].fillna("").astype(str).str.strip()

    df["reclassified_from_addl"] = False
    df["yearbuilt_recovered_from_addl"] = False
    df["sale_recovered_from_addl"] = False

    addl_res_map = _summarize_additional_residential(addl_df)
    pri_sale_year_init, _ = _parse_sale_year_series(df["SALEDATE"])

    reclass_breakdown: dict[str, int] = {}
    for idx, row in df.iterrows():
        tid = str(row["TLID"])
        info = addl_res_map.get(tid)
        if info is None:
            continue

        orig_lu = row["LANDUSE"]
        if orig_lu not in ("SFR", "MFR") and info["landuse"] in ("SFR", "MFR"):
            key = f"{orig_lu or 'BLANK'}->{info['landuse']}"
            reclass_breakdown[key] = reclass_breakdown.get(key, 0) + 1
            df.at[idx, "LANDUSE"] = info["landuse"]
            df.at[idx, "PROP_CODE"] = info["prop_code"]
            df.at[idx, "reclassified_from_addl"] = True

        # Recover split-account improvement yearbuilt/bldgsqft & combine land + improvement values
        if int(row["YEARBUILT"]) == 0 and info["yearbuilt"] > 0:
            df.at[idx, "YEARBUILT"] = info["yearbuilt"]
            df.at[idx, "TOTALVAL"] = int(row["TOTALVAL"]) + info["totalval_sum"]
            df.at[idx, "ASSESSVAL"] = int(row["ASSESSVAL"]) + info["assessval_sum"]
            df.at[idx, "yearbuilt_recovered_from_addl"] = True

        if int(row["BLDGSQFT"]) == 0 and info["bldgsqft"] > 0:
            df.at[idx, "BLDGSQFT"] = info["bldgsqft"]

        has_valid_pri_sale = (
            pd.notna(pri_sale_year_init.at[idx])
            and int(row["SALEPRICE"]) >= ARMS_LENGTH_MIN_PRICE
        )
        if not has_valid_pri_sale and info["saleprice"] >= ARMS_LENGTH_MIN_PRICE:
            df.at[idx, "SALEDATE"] = info["saledate"]
            df.at[idx, "SALEPRICE"] = info["saleprice"]
            df.at[idx, "sale_recovered_from_addl"] = True

    empty_mask = (df["BLDGSQFT"] == 0) & (df["TOTALVAL"] == 0) & (df["YEARBUILT"] == 0)
    empty_by_landuse = df.loc[empty_mask, "LANDUSE"].replace("", "BLANK").value_counts().to_dict()
    df["is_empty_common_tract"] = empty_mask

    df["sale_year"], saledate_audit = _parse_sale_year_series(df["SALEDATE"])
    df["is_arms_length_sale"] = (
        df["sale_year"].notna() & (df["SALEPRICE"] >= ARMS_LENGTH_MIN_PRICE)
    )
    df["is_non_arms_length_transfer"] = (
        df["sale_year"].notna() & (df["SALEPRICE"] < ARMS_LENGTH_MIN_PRICE)
    )
    df["is_sfr"] = (~df["is_empty_common_tract"]) & (df["LANDUSE"] == "SFR")
    df["is_mfr"] = (~df["is_empty_common_tract"]) & (df["LANDUSE"] == "MFR")
    df["is_existing_resale"] = (
        df["is_arms_length_sale"]
        & (df["YEARBUILT"] > 0)
        & (df["sale_year"] > (df["YEARBUILT"] + 1))
    )

    valid_df = df[~df["is_empty_common_tract"]].copy()
    recon_audit = {
        "n_primary_before_exclusion": int(len(df)),
        "n_empty_common_tracts_excluded": int(empty_mask.sum()),
        "empty_tracts_by_landuse": {str(k): int(v) for k, v in empty_by_landuse.items()},
        "n_valid_parcels": int(len(valid_df)),
        "n_reclassified_from_additional": int(df["reclassified_from_addl"].sum()),
        "reclassified_breakdown": reclass_breakdown,
        "n_yearbuilt_recovered_from_additional": int(df["yearbuilt_recovered_from_addl"].sum()),
        "n_sales_recovered_from_additional": int(df["sale_recovered_from_addl"].sum()),
        "n_sfr_parcels": int(valid_df["is_sfr"].sum()),
        "sfr_prop_code_counts": {
            str(k): int(v) for k, v in valid_df.loc[valid_df["is_sfr"], "PROP_CODE"].value_counts().items()
        },
        "n_mfr_parcels": int(valid_df["is_mfr"].sum()),
        "mfr_prop_code_counts": {
            str(k): int(v) for k, v in valid_df.loc[valid_df["is_mfr"], "PROP_CODE"].value_counts().items()
        },
        "saledate_audit": saledate_audit,
    }
    return df, recon_audit


def _compute_zone_metrics(
    all_parcels: pd.DataFrame,
    census_row: pd.Series,
    zone_name: str,
    row_type: str,
) -> dict[str, Any]:
    """Compute parcel stock, completions, affordability, and turnover metrics for one zone."""
    n_total = int(len(all_parcels))
    n_empty = int(all_parcels["is_empty_common_tract"].sum())
    valid = all_parcels[~all_parcels["is_empty_common_tract"]]
    n_valid = int(len(valid))

    sfr = valid[valid["is_sfr"]]
    mfr = valid[valid["is_mfr"]]
    n_sfr = int(len(sfr))
    n_mfr = int(len(mfr))
    if n_sfr == 0:
        raise ValueError(f"Zone {zone_name} has 0 SFR parcels")

    yb_sfr = sfr.loc[sfr["YEARBUILT"] > 0, "YEARBUILT"]
    n_yb_sfr = int(len(yb_sfr))
    yb_mfr = mfr.loc[mfr["YEARBUILT"] > 0, "YEARBUILT"]

    sfr_16_25 = int(((yb_sfr >= 2016) & (yb_sfr <= 2025)).sum())
    sfr_20_25 = int(((yb_sfr >= 2020) & (yb_sfr <= 2025)).sum())
    mfr_16_25 = int(((yb_mfr >= 2016) & (yb_mfr <= 2025)).sum())
    mfr_20_25 = int(((yb_mfr >= 2020) & (yb_mfr <= 2025)).sum())

    al = sfr[sfr["is_arms_length_sale"]]
    resale = sfr[sfr["is_existing_resale"]]
    s22_25 = al[(al["sale_year"] >= 2022) & (al["sale_year"] <= 2025)]
    s22_26 = al[(al["sale_year"] >= 2022) & (al["sale_year"] <= 2026)]

    sales_3yr = int(((al["sale_year"] >= 2023) & (al["sale_year"] <= 2025)).sum())
    sales_5yr = int(((al["sale_year"] >= 2021) & (al["sale_year"] <= 2025)).sum())
    sales_10yr = int(((al["sale_year"] >= 2016) & (al["sale_year"] <= 2025)).sum())
    sales_11yr = int(((al["sale_year"] >= 2015) & (al["sale_year"] <= 2025)).sum())
    sales_2026 = int((al["sale_year"] == 2026).sum())
    sales_23_26 = int(((al["sale_year"] >= 2023) & (al["sale_year"] <= 2026)).sum())

    resale_5yr = int(((resale["sale_year"] >= 2021) & (resale["sale_year"] <= 2025)).sum())
    resale_10yr = int(((resale["sale_year"] >= 2016) & (resale["sale_year"] <= 2025)).sum())
    resale_11yr = int(((resale["sale_year"] >= 2015) & (resale["sale_year"] <= 2025)).sum())

    non_al = sfr[sfr["is_non_arms_length_transfer"]]
    non_al_16_25 = int(((non_al["sale_year"] >= 2016) & (non_al["sale_year"] <= 2025)).sum())

    med_tv = float(sfr["TOTALVAL"].median())
    med_av = float(sfr["ASSESSVAL"].median())
    med_sp_22_25 = float(s22_25["SALEPRICE"].median()) if not s22_25.empty else np.nan
    med_sp_22_26 = float(s22_26["SALEPRICE"].median()) if not s22_26.empty else np.nan

    acs_home_val = float(census_row["acs_median_home_value_est"])
    acs_hh_inc = float(census_row["acs_median_hh_income_est"])

    return {
        "canonical_school_name": zone_name,
        "row_type": row_type,
        "n_total_parcels": n_total,
        "n_empty_common_tracts_excluded": n_empty,
        "n_valid_parcels": n_valid,
        "n_sfr_parcels": n_sfr,
        "n_sfr_101_191_parcels": int(sfr["PROP_CODE"].isin(["101", "191"]).sum()),
        "n_sfr_707_mhp_parcels": int((sfr["PROP_CODE"] == "707").sum()),
        "n_sfr_valid_yearbuilt": n_yb_sfr,
        "n_mfr_parcels": n_mfr,
        "n_mfr_102_condo_parcels": int((mfr["PROP_CODE"] == "102").sum()),
        "n_mfr_701_232_781_apt_parcels": int(mfr["PROP_CODE"].isin(["701", "232", "781"]).sum()),
        "n_residential_parcels": n_sfr + n_mfr,
        "n_has_many_primary": int((all_parcels["HAS_MANY"] == 1).sum()),
        "n_reclassified_from_additional": int(all_parcels["reclassified_from_addl"].sum()),
        "n_yearbuilt_recovered_from_additional": int(
            all_parcels["yearbuilt_recovered_from_addl"].sum()
        ),
        "n_sales_recovered_from_additional": int(all_parcels["sale_recovered_from_addl"].sum()),
        "pct_washington_county": round(100.0 * float((all_parcels["COUNTY"] == "W").mean()), 2),
        "pct_clackamas_county": round(100.0 * float((all_parcels["COUNTY"] == "C").mean()), 2),
        "median_year_built": int(round(float(yb_sfr.median()))) if n_yb_sfr > 0 else None,
        "pct_sfr_built_pre_1990": round(100.0 * float((yb_sfr < 1990).mean()), 2),
        "pct_sfr_built_1990_2009": round(
            100.0 * float(((yb_sfr >= 1990) & (yb_sfr <= 2009)).mean()), 2
        ),
        "pct_sfr_built_2010_2014": round(
            100.0 * float(((yb_sfr >= 2010) & (yb_sfr <= 2014)).mean()), 2
        ),
        "pct_sfr_built_2015_2025": round(
            100.0 * float(((yb_sfr >= 2015) & (yb_sfr <= 2025)).mean()), 2
        ),
        "sfr_built_2016_2025": sfr_16_25,
        "sfr_avg_annual_2016_2025": round(sfr_16_25 / 10.0, 2),
        "mfr_parcels_built_2016_2025": mfr_16_25,
        "mfr_parcels_avg_annual_2016_2025": round(mfr_16_25 / 10.0, 2),
        "res_parcels_built_2016_2025": sfr_16_25 + mfr_16_25,
        "res_parcels_avg_annual_2016_2025": round((sfr_16_25 + mfr_16_25) / 10.0, 2),
        "sfr_built_2020_2025": sfr_20_25,
        "sfr_avg_annual_2020_2025": round(sfr_20_25 / 6.0, 2),
        "mfr_parcels_built_2020_2025": mfr_20_25,
        "mfr_parcels_avg_annual_2020_2025": round(mfr_20_25 / 6.0, 2),
        "median_total_val": round(med_tv, 2),
        "median_assess_val": round(med_av, 2),
        "median_sale_price_2022_2025": _round_or_none(med_sp_22_25, 2),
        "n_sales_2022_2025": int(len(s22_25)),
        "median_sale_price_2022_2026": _round_or_none(med_sp_22_26, 2),
        "n_sales_2022_2026": int(len(s22_26)),
        "acs_median_home_value_est": round(acs_home_val, 2),
        "acs_median_hh_income_est": round(acs_hh_inc, 2),
        "rlis_to_acs_value_ratio": round(med_tv / acs_home_val, 3) if acs_home_val > 0 else None,
        "price_to_income_ratio": (
            round(med_sp_22_25 / acs_hh_inc, 2)
            if (pd.notna(med_sp_22_25) and acs_hh_inc > 0)
            else None
        ),
        "sfr_sales_3yr_2023_2025": sales_3yr,
        "pct_sfr_turnover_3yr_2023_2025": round(100.0 * sales_3yr / n_sfr, 2),
        "sfr_sales_5yr_2021_2025": sales_5yr,
        "pct_sfr_turnover_5yr_2021_2025": round(100.0 * sales_5yr / n_sfr, 2),
        "sfr_sales_10yr_2016_2025": sales_10yr,
        "pct_sfr_turnover_10yr_2016_2025": round(100.0 * sales_10yr / n_sfr, 2),
        "sfr_sales_11yr_2015_2025": sales_11yr,
        "pct_sfr_turnover_annual_2015_2025": round((100.0 * sales_11yr / n_sfr) / 11.0, 2),
        "sfr_resale_5yr_2021_2025": resale_5yr,
        "pct_sfr_resale_turnover_5yr_2021_2025": round(100.0 * resale_5yr / n_sfr, 2),
        "sfr_resale_10yr_2016_2025": resale_10yr,
        "pct_sfr_resale_turnover_10yr_2016_2025": round(100.0 * resale_10yr / n_sfr, 2),
        "pct_sfr_resale_turnover_annual_2015_2025": round(
            (100.0 * resale_11yr / n_sfr) / 11.0, 2
        ),
        "sfr_sales_2026": sales_2026,
        "pct_sfr_turnover_2023_2026": round(100.0 * sales_23_26 / n_sfr, 2),
        "n_sfr_non_arms_length_2016_2025": non_al_16_25,
        "n_sfr_non_arms_length_total": int(len(non_al)),
        "acs_pct_hhldr_55_plus_est": round(float(census_row["acs_pct_hhldr_55_plus_est"]), 2),
        "acs_pct_hhldr_65_plus_est": round(float(census_row["acs_pct_hhldr_65_plus_est"]), 2),
        "acs_pct_owner_65_plus_est": round(float(census_row["acs_pct_owner_65_plus_est"]), 2),
        "acs_pct_moved_2023_plus_est": round(float(census_row["acs_pct_moved_2023_plus_est"]), 2),
        "acs_pct_moved_2020_plus_est": round(float(census_row["acs_pct_moved_2020_plus_est"]), 2),
        "acs_pct_moved_pre_2010_est": round(float(census_row["acs_pct_moved_pre_2010_est"]), 2),
        "acs_pct_owner_occ_est": round(float(census_row["acs_pct_owner_occ_est"]), 2),
        "acs_pct_hh_with_kids_u18_est": round(float(census_row["acs_pct_hh_with_kids_u18_est"]), 2),
        "acs_pct_built_1990_2009_est": round(float(census_row["acs_pct_built_1990_2009_est"]), 2),
        "acs_pct_built_pre_1990_est": round(float(census_row["acs_pct_built_pre_1990_est"]), 2),
        "acs_pct_built_2020_plus_est": round(float(census_row["acs_pct_built_2020_plus_est"]), 2),
        "mfr_unit_count_caveat": MFR_UNIT_COUNT_CAVEAT,
        "notes": f"{SALEDATE_RECENCY_CAVEAT} {MFR_UNIT_COUNT_CAVEAT}",
    }


def _corr_entry(df: pd.DataFrame, x_col: str, y_col: str) -> dict[str, Any]:
    """Compute Pearson r and Spearman rho with exact sample count and p-values."""
    sub = df[[x_col, y_col]].dropna()
    n = int(len(sub))
    if n < 3:
        return {"x": x_col, "y": y_col, "n": n, "pearson_r": None, "pearson_p": None, "spearman_rho": None, "spearman_p": None}
    r, rp = stats.pearsonr(sub[x_col], sub[y_col])
    rho, sp = stats.spearmanr(sub[x_col], sub[y_col])
    return {
        "x": x_col,
        "y": y_col,
        "n": n,
        "pearson_r": round(float(r), 4),
        "pearson_p": round(float(rp), 4),
        "spearman_rho": round(float(rho), 4),
        "spearman_p": round(float(sp), 4),
    }


def _compute_alberta_rider_submarket_decomposition(all_parcels: pd.DataFrame) -> dict[str, Any]:
    """Split Alberta Rider residential parcels into King City vs Bull Mountain (Tigard/Unincorp)."""
    ar_res = all_parcels[
        (all_parcels["canonical_school_name"] == "Alberta Rider")
        & (~all_parcels["is_empty_common_tract"])
        & (all_parcels["is_sfr"] | all_parcels["is_mfr"])
    ].copy()
    ar_res["submarket"] = np.where(
        ar_res["JURIS_CITY"] == "KING CITY",
        "King City (55+ Senior Core)",
        "Bull Mountain (Tigard + Unincorporated)",
    )
    rows: list[dict[str, Any]] = []
    for sub_name, grp in ar_res.groupby("submarket"):
        sfr = grp[grp["is_sfr"]]
        mfr = grp[grp["is_mfr"]]
        yb = sfr.loc[sfr["YEARBUILT"] > 0, "YEARBUILT"]
        sqft = sfr.loc[sfr["BLDGSQFT"] > 0, "BLDGSQFT"]
        al = sfr[sfr["is_arms_length_sale"]]
        resale = sfr[sfr["is_existing_resale"]]
        s22_25 = al[(al["sale_year"] >= 2022) & (al["sale_year"] <= 2025)]
        t5 = int(((al["sale_year"] >= 2021) & (al["sale_year"] <= 2025)).sum())
        r5 = int(((resale["sale_year"] >= 2021) & (resale["sale_year"] <= 2025)).sum())
        mfr_102 = mfr[mfr["PROP_CODE"] == "102"]
        mfr_al = mfr_102[mfr_102["is_arms_length_sale"]]
        mfr_t5 = int(((mfr_al["sale_year"] >= 2021) & (mfr_al["sale_year"] <= 2025)).sum())
        mfr_22_25 = mfr_al[(mfr_al["sale_year"] >= 2022) & (mfr_al["sale_year"] <= 2025)]

        rows.append(
            {
                "submarket": sub_name,
                "n_sfr_parcels": int(len(sfr)),
                "share_of_ar_sfr_pct": round(100.0 * len(sfr) / int(ar_res["is_sfr"].sum()), 2),
                "n_mfr_parcels": int(len(mfr)),
                "n_mfr_102_condos": int(len(mfr_102)),
                "sfr_median_year_built": int(round(float(yb.median()))) if not yb.empty else None,
                "sfr_pct_built_1990_2009": round(
                    100.0 * float(((yb >= 1990) & (yb <= 2009)).mean()), 2
                ),
                "sfr_median_bldgsqft": int(round(float(sqft.median()))) if not sqft.empty else None,
                "sfr_median_total_val": round(float(sfr["TOTALVAL"].median()), 2),
                "sfr_median_sale_price_2022_2025": _round_or_none(s22_25["SALEPRICE"].median(), 2),
                "sfr_n_sales_2022_2025": int(len(s22_25)),
                "sfr_pct_turnover_5yr_2021_2025": round(100.0 * t5 / len(sfr), 2),
                "sfr_pct_resale_turnover_5yr_2021_2025": round(100.0 * r5 / len(sfr), 2),
                "mfr_102_median_total_val": _round_or_none(mfr_102["TOTALVAL"].median(), 2),
                "mfr_102_median_sale_price_2022_2025": _round_or_none(
                    mfr_22_25["SALEPRICE"].median(), 2
                ),
                "mfr_102_pct_turnover_5yr_2021_2025": (
                    round(100.0 * mfr_t5 / len(mfr_102), 2) if len(mfr_102) > 0 else None
                ),
            }
        )

    by_juris_detail: list[dict[str, Any]] = []
    for jc in ("KING CITY", "TIGARD", "UNINCORPORATED"):
        sfr = ar_res[(ar_res["is_sfr"]) & (ar_res["JURIS_CITY"] == jc)]
        yb = sfr.loc[sfr["YEARBUILT"] > 0, "YEARBUILT"]
        sqft = sfr.loc[sfr["BLDGSQFT"] > 0, "BLDGSQFT"]
        al = sfr[sfr["is_arms_length_sale"]]
        resale = sfr[sfr["is_existing_resale"]]
        s22_25 = al[(al["sale_year"] >= 2022) & (al["sale_year"] <= 2025)]
        by_juris_detail.append(
            {
                "juris_city": jc,
                "n_sfr_parcels": int(len(sfr)),
                "median_year_built": int(round(float(yb.median()))) if not yb.empty else None,
                "pct_built_1990_2009": round(
                    100.0 * float(((yb >= 1990) & (yb <= 2009)).mean()), 2
                ),
                "median_bldgsqft": int(round(float(sqft.median()))) if not sqft.empty else None,
                "median_total_val": round(float(sfr["TOTALVAL"].median()), 2),
                "median_sale_price_2022_2025": _round_or_none(s22_25["SALEPRICE"].median(), 2),
                "pct_turnover_5yr_2021_2025": round(
                    100.0 * float(((al["sale_year"] >= 2021) & (al["sale_year"] <= 2025)).sum()) / len(sfr),
                    2,
                ),
                "pct_resale_turnover_5yr_2021_2025": round(
                    100.0 * float(((resale["sale_year"] >= 2021) & (resale["sale_year"] <= 2025)).sum()) / len(sfr),
                    2,
                ),
            }
        )

    return {
        "note": (
            "Alberta Rider combines two sharply distinct housing sub-markets: (1) King City "
            "(707 SFR median built 1967, 1,144 sqft, $405k + 214 MFR condos median built 1977, "
            "$204k) dominated by 55+ age-restricted retirement communities with high within-senior "
            "resale churn (~30% SFR / 39% MFR 5-yr) and ~0 K-5 children, and (2) Bull Mountain "
            "(Tigard + Unincorporated: 1,240 SFR median built 1992-2005, 2,834-3,165 sqft, "
            "$734k market value, $770k median 2022-25 resale) with high 1990-2009 buildout and "
            "lower resale turnover (~20% 5-yr)."
        ),
        "submarkets": rows,
        "by_juris_city_sfr": by_juris_detail,
    }


def _build_hypothesis_tests(
    stock_df: pd.DataFrame,
    all_parcels: pd.DataFrame,
    spatial_audit: dict[str, Any],
    recon_audit: dict[str, Any],
    observed_path: Path = OBSERVED_ENROLLMENT_PATH,
    prelim_path: Path = PRELIM_ENROLLMENT_PATH,
    closure_factcheck_path: Path = CLOSURE_FACTCHECK_PATH,
) -> dict[str, Any]:
    """Rank all 11 schools, compute correlations, and adjudicate the Alberta Rider hypotheses."""
    schools_df = stock_df[stock_df["row_type"] == "school"].copy()
    dist_row = stock_df[stock_df["row_type"] == "district_total"].iloc[0]

    obs = pd.read_parquet(observed_path)
    prelim = pd.read_parquet(prelim_path)
    closure_fc = json.loads(closure_factcheck_path.read_text(encoding="utf-8"))

    k_piv = obs[
        (obs["school_category"] == "neighborhood_elem") & (obs["grade"] == "K")
    ].pivot(index="canonical_school_name", columns="fall_year", values="enrollment")
    k5_piv = obs[
        (obs["school_category"] == "neighborhood_elem") & (obs["grade"] == "K5_TOTAL")
    ].pivot(index="canonical_school_name", columns="fall_year", values="enrollment")
    prelim_k5 = (
        prelim[prelim["school_category"] == "neighborhood_elem"]
        .set_index("canonical_school_name")["enrollment"]
        .to_dict()
    )
    gpr_post = {
        k: float(v["K4->15"])
        for k, v in closure_fc["grade_progression_profile"]["post_split_2023_24_to_2025_26"][
            "schools"
        ].items()
    }

    # Merge enrollment & GPR outcomes onto schools_df
    k_19_25_pct: list[float | None] = []
    k_23_25_pct: list[float] = []
    k5_19_26_pct: list[float | None] = []
    gpr_vals: list[float] = []
    for s in schools_df["canonical_school_name"]:
        k19 = k_piv.loc[s, 2019] if 2019 in k_piv.columns else np.nan
        k23 = float(k_piv.loc[s, 2023])
        k25 = float(k_piv.loc[s, 2025])
        k5_19 = k5_piv.loc[s, 2019] if 2019 in k5_piv.columns else np.nan
        k5_26 = float(prelim_k5[s])

        k_19_25_pct.append(round(100.0 * (k25 - float(k19)) / float(k19), 2) if pd.notna(k19) else None)
        k_23_25_pct.append(round(100.0 * (k25 - k23) / k23, 2))
        k5_19_26_pct.append(
            round(100.0 * (k5_26 - float(k5_19)) / float(k5_19), 2) if pd.notna(k5_19) else None
        )
        gpr_vals.append(gpr_post[s])

    schools_df["k_intake_pct_change_2019_2025"] = k_19_25_pct
    schools_df["k_intake_pct_change_2023_2025"] = k_23_25_pct
    schools_df["k5_pct_change_2019_2026_prelim"] = k5_19_26_pct
    schools_df["post_split_gpr_k4_15"] = gpr_vals

    # Rank all 11 schools (1 = highest) across core housing/demographic dimensions
    rank_metrics = [
        "median_total_val",
        "median_sale_price_2022_2025",
        "acs_median_home_value_est",
        "pct_sfr_turnover_3yr_2023_2025",
        "pct_sfr_turnover_5yr_2021_2025",
        "pct_sfr_turnover_10yr_2016_2025",
        "pct_sfr_turnover_annual_2015_2025",
        "pct_sfr_resale_turnover_5yr_2021_2025",
        "pct_sfr_built_1990_2009",
        "acs_pct_hhldr_65_plus_est",
        "acs_pct_hhldr_55_plus_est",
        "acs_pct_hh_with_kids_u18_est",
    ]
    ranked_table = schools_df[
        [
            "canonical_school_name",
            *rank_metrics,
            "k_intake_pct_change_2019_2025",
            "k_intake_pct_change_2023_2025",
            "k5_pct_change_2019_2026_prelim",
            "post_split_gpr_k4_15",
        ]
    ].copy()
    for m in rank_metrics:
        ranked_table[f"rank_{m}"] = (
            ranked_table[m].rank(ascending=False, method="min").astype(int)
        )

    ar_row = ranked_table.loc[ranked_table["canonical_school_name"] == "Alberta Rider"].iloc[0]
    ar_full = schools_df.loc[schools_df["canonical_school_name"] == "Alberta Rider"].iloc[0]

    # Benchmark comparison: Alberta Rider vs District, Art Rutkin, Mary Woodward, Deer Creek
    bench_cols = [
        "canonical_school_name",
        "n_sfr_parcels",
        "n_mfr_parcels",
        "median_year_built",
        "pct_sfr_built_1990_2009",
        "pct_sfr_built_2015_2025",
        "pct_sfr_built_pre_1990",
        "sfr_built_2016_2025",
        "sfr_avg_annual_2016_2025",
        "median_total_val",
        "median_assess_val",
        "median_sale_price_2022_2025",
        "n_sales_2022_2025",
        "acs_median_home_value_est",
        "acs_median_hh_income_est",
        "pct_sfr_turnover_3yr_2023_2025",
        "pct_sfr_turnover_5yr_2021_2025",
        "pct_sfr_turnover_10yr_2016_2025",
        "pct_sfr_turnover_annual_2015_2025",
        "pct_sfr_resale_turnover_5yr_2021_2025",
        "acs_pct_hhldr_55_plus_est",
        "acs_pct_hhldr_65_plus_est",
        "acs_pct_moved_2020_plus_est",
        "acs_pct_hh_with_kids_u18_est",
    ]
    benchmark_records = [
        {c: (None if pd.isna(r[c]) else r[c]) for c in bench_cols}
        for _, r in stock_df[
            stock_df["canonical_school_name"].isin([*HYPOTHESIS_BENCHMARK_SCHOOLS, DISTRICT_TOTAL_LABEL])
        ].iterrows()
    ]

    # Cross-validation correlations: RLIS vs ACS (n=11)
    rlis_acs_pairs = [
        ("median_total_val", "acs_median_home_value_est"),
        ("median_sale_price_2022_2025", "acs_median_home_value_est"),
        ("median_total_val", "acs_median_hh_income_est"),
        ("pct_sfr_built_1990_2009", "acs_pct_built_1990_2009_est"),
        ("pct_sfr_turnover_5yr_2021_2025", "acs_pct_moved_2020_plus_est"),
        ("pct_sfr_resale_turnover_5yr_2021_2025", "acs_pct_hhldr_65_plus_est"),
        ("pct_sfr_resale_turnover_5yr_2021_2025", "acs_pct_hh_with_kids_u18_est"),
        ("acs_pct_hhldr_65_plus_est", "acs_pct_hh_with_kids_u18_est"),
    ]
    rlis_vs_acs_corr = [_corr_entry(schools_df, x, y) for x, y in rlis_acs_pairs]

    # Hypothesis correlation battery across n=11, n=10 (ex-Art Rutkin), and n=6 (post-split stable)
    predictors = [
        "pct_sfr_turnover_3yr_2023_2025",
        "pct_sfr_turnover_5yr_2021_2025",
        "pct_sfr_turnover_10yr_2016_2025",
        "pct_sfr_turnover_annual_2015_2025",
        "pct_sfr_resale_turnover_5yr_2021_2025",
        "acs_pct_hhldr_65_plus_est",
        "acs_pct_hhldr_55_plus_est",
        "acs_pct_hh_with_kids_u18_est",
        "acs_pct_moved_2020_plus_est",
        "median_total_val",
        "median_sale_price_2022_2025",
        "acs_median_home_value_est",
        "pct_sfr_built_1990_2009",
    ]
    outcomes = [
        "k_intake_pct_change_2019_2025",
        "k_intake_pct_change_2023_2025",
        "k5_pct_change_2019_2026_prelim",
        "post_split_gpr_k4_15",
    ]

    ex_ar_df = schools_df[schools_df["canonical_school_name"] != "Art Rutkin"].copy()
    stable_df = schools_df[
        schools_df["canonical_school_name"].isin(BOUNDARY_STABLE_POST_SPLIT_SCHOOLS)
    ].copy()

    corr_all_11: dict[str, list[dict[str, Any]]] = {}
    corr_ex_art_rutkin_10: dict[str, list[dict[str, Any]]] = {}
    corr_boundary_stable_6: dict[str, list[dict[str, Any]]] = {}
    for y in outcomes:
        corr_all_11[y] = [_corr_entry(schools_df, x, y) for x in predictors]
        corr_ex_art_rutkin_10[y] = [_corr_entry(ex_ar_df, x, y) for x in predictors]
        if y in ("k_intake_pct_change_2023_2025", "post_split_gpr_k4_15"):
            corr_boundary_stable_6[y] = [_corr_entry(stable_df, x, y) for x in predictors]

    def _get_corr(table: dict[str, list[dict[str, Any]]], y: str, x: str) -> dict[str, Any]:
        return next(item for item in table[y] if item["x"] == x)

    submarket_decomp = _compute_alberta_rider_submarket_decomposition(all_parcels)
    bull_mtn = next(
        s for s in submarket_decomp["submarkets"] if s["submarket"].startswith("Bull Mountain")
    )
    king_city = next(
        s for s in submarket_decomp["submarkets"] if s["submarket"].startswith("King City")
    )

    rank_gpr_ar = int(
        ranked_table["post_split_gpr_k4_15"]
        .rank(ascending=False, method="min")
        .loc[ranked_table["canonical_school_name"] == "Alberta Rider"]
        .iloc[0]
    )

    hypotheses = [
        {
            "hypothesis_id": "H1_aging_empty_nest_concentration",
            "title": "Alberta Rider Aging & Low-Family-Share Concentration",
            "claim": (
                "Alberta Rider has an exceptionally high concentration of 55+/65+ households and "
                "the lowest share of households with children under 18 across TTSD."
            ),
            "verdict": "supported",
            "alberta_rider_metrics": {
                "acs_pct_hhldr_65_plus_est": float(ar_row["acs_pct_hhldr_65_plus_est"]),
                "rank_65_plus_of_11": int(ar_row["rank_acs_pct_hhldr_65_plus_est"]),
                "district_pct_65_plus": float(dist_row["acs_pct_hhldr_65_plus_est"]),
                "acs_pct_hhldr_55_plus_est": float(ar_row["acs_pct_hhldr_55_plus_est"]),
                "rank_55_plus_of_11": int(ar_row["rank_acs_pct_hhldr_55_plus_est"]),
                "district_pct_55_plus": float(dist_row["acs_pct_hhldr_55_plus_est"]),
                "acs_pct_owner_65_plus_est": float(ar_full["acs_pct_owner_65_plus_est"]),
                "acs_pct_hh_with_kids_u18_est": float(ar_row["acs_pct_hh_with_kids_u18_est"]),
                "rank_hh_with_kids_of_11": int(ar_row["rank_acs_pct_hh_with_kids_u18_est"]),
                "district_pct_hh_with_kids_u18": float(dist_row["acs_pct_hh_with_kids_u18_est"]),
            },
            "nuances_and_caveats": (
                f"Sub-market spatial decomposition shows this concentration is driven by two compounding "
                f"factors: {king_city['share_of_ar_sfr_pct']}% of AR SFR parcels ({king_city['n_sfr_parcels']}) "
                f"and 97% of AR MFR condos ({king_city['n_mfr_102_condos']}) lie in King City 55+ senior housing "
                f"(block groups 410670319141/142/143 are 76%-91% 65+ with 0% HH w/ kids <18), alongside aging "
                f"Bull Mountain empty-nesters (e.g., BG 410670319162 at 58.3% 55+)."
            ),
        },
        {
            "hypothesis_id": "H2_low_parcel_turnover_lock_in",
            "title": "Low Parcel Turnover ('Frozen Homes') Mechanism",
            "claim": (
                "Alberta Rider's K-5 enrollment decline is caused by unusually low single-family parcel "
                "turnover ('stuck/frozen' housing stock with depressed sales rates)."
            ),
            "verdict": "refuted",
            "alberta_rider_metrics": {
                "pct_sfr_turnover_3yr_2023_2025": float(ar_row["pct_sfr_turnover_3yr_2023_2025"]),
                "rank_3yr_turnover_of_11": int(ar_row["rank_pct_sfr_turnover_3yr_2023_2025"]),
                "pct_sfr_turnover_5yr_2021_2025": float(ar_row["pct_sfr_turnover_5yr_2021_2025"]),
                "rank_5yr_turnover_of_11": int(ar_row["rank_pct_sfr_turnover_5yr_2021_2025"]),
                "pct_sfr_turnover_10yr_2016_2025": float(ar_row["pct_sfr_turnover_10yr_2016_2025"]),
                "rank_10yr_turnover_of_11": int(ar_row["rank_pct_sfr_turnover_10yr_2016_2025"]),
                "pct_sfr_turnover_annual_2015_2025": float(
                    ar_row["pct_sfr_turnover_annual_2015_2025"]
                ),
                "pct_sfr_resale_turnover_5yr_2021_2025": float(
                    ar_row["pct_sfr_resale_turnover_5yr_2021_2025"]
                ),
                "rank_5yr_resale_turnover_of_11": int(
                    ar_row["rank_pct_sfr_resale_turnover_5yr_2021_2025"]
                ),
                "district_5yr_turnover": float(dist_row["pct_sfr_turnover_5yr_2021_2025"]),
                "district_5yr_resale_turnover": float(
                    dist_row["pct_sfr_resale_turnover_5yr_2021_2025"]
                ),
            },
            "cross_school_correlations": {
                "resale_5yr_vs_65_plus_n11": _get_corr(
                    {"acs_pct_hhldr_65_plus_est": rlis_vs_acs_corr},
                    "acs_pct_hhldr_65_plus_est",
                    "pct_sfr_resale_turnover_5yr_2021_2025",
                ),
                "turnover_5yr_vs_k_19_25_ex_ar_n10": _get_corr(
                    corr_ex_art_rutkin_10,
                    "k_intake_pct_change_2019_2025",
                    "pct_sfr_turnover_5yr_2021_2025",
                ),
                "resale_5yr_vs_k_19_25_ex_ar_n10": _get_corr(
                    corr_ex_art_rutkin_10,
                    "k_intake_pct_change_2019_2025",
                    "pct_sfr_resale_turnover_5yr_2021_2025",
                ),
            },
            "nuances_and_caveats": (
                f"Far from being frozen, Alberta Rider ranks #3 of 11 in total 5-yr SFR sales "
                f"({ar_row['pct_sfr_turnover_5yr_2021_2025']}%) and #1 of 11 in existing-home 5-yr resale "
                f"turnover ({ar_row['pct_sfr_resale_turnover_5yr_2021_2025']}% vs District "
                f"{dist_row['pct_sfr_resale_turnover_5yr_2021_2025']}%). Across TTSD, 5-yr resale turnover "
                f"correlates positively with 65+ share (rho=+0.855, p<0.001) because King City 55+ units "
                f"({king_city['sfr_pct_resale_turnover_5yr_2021_2025']}% SFR / "
                f"{king_city['mfr_102_pct_turnover_5yr_2021_2025']}% condo 5-yr turnover) recycle within "
                f"retiree buyers without generating K-5 students, while Bull Mountain resales run near "
                f"{bull_mtn['sfr_pct_resale_turnover_5yr_2021_2025']}% / 5 yr."
            ),
        },
        {
            "hypothesis_id": "H3_high_home_price_affordability_barrier",
            "title": "High Home Price Affordability Barrier",
            "claim": (
                "Elevated home values and sale prices in Alberta Rider price out young families with "
                "Kindergarten-age children."
            ),
            "verdict": "partially_supported",
            "alberta_rider_metrics": {
                "median_total_val": float(ar_row["median_total_val"]),
                "rank_total_val_of_11": int(ar_row["rank_median_total_val"]),
                "median_sale_price_2022_2025": float(ar_row["median_sale_price_2022_2025"]),
                "rank_sale_price_of_11": int(ar_row["rank_median_sale_price_2022_2025"]),
                "acs_median_home_value_est": float(ar_row["acs_median_home_value_est"]),
                "rank_acs_home_value_of_11": int(ar_row["rank_acs_median_home_value_est"]),
                "district_median_total_val": float(dist_row["median_total_val"]),
                "district_median_sale_price_2022_2025": float(
                    dist_row["median_sale_price_2022_2025"]
                ),
                "bull_mountain_submarket_median_total_val": bull_mtn["sfr_median_total_val"],
                "bull_mountain_submarket_median_sale_price_2022_2025": bull_mtn[
                    "sfr_median_sale_price_2022_2025"
                ],
                "king_city_submarket_median_sale_price_2022_2025": king_city[
                    "sfr_median_sale_price_2022_2025"
                ],
            },
            "cross_school_correlations": {
                "total_val_vs_k_19_25_ex_ar_n10": _get_corr(
                    corr_ex_art_rutkin_10,
                    "k_intake_pct_change_2019_2025",
                    "median_total_val",
                ),
                "total_val_vs_k5_19_26_ex_ar_n10": _get_corr(
                    corr_ex_art_rutkin_10,
                    "k5_pct_change_2019_2026_prelim",
                    "median_total_val",
                ),
                "total_val_vs_k_23_25_stable_n6": _get_corr(
                    corr_boundary_stable_6,
                    "k_intake_pct_change_2023_2025",
                    "median_total_val",
                ),
            },
            "nuances_and_caveats": (
                f"At the blended zone level, Alberta Rider ranks only #{int(ar_row['rank_median_sale_price_2022_2025'])} "
                f"on 2022-25 SFR sale price (${ar_row['median_sale_price_2022_2025']:,.0f} vs District "
                f"${dist_row['median_sale_price_2022_2025']:,.0f}) and #{int(ar_row['rank_acs_median_home_value_est'])} "
                f"on ACS home value. However, that blend mixes age-restricted King City "
                f"(${king_city['sfr_median_sale_price_2022_2025']:,.0f}) with family-eligible Bull Mountain "
                f"(${bull_mtn['sfr_median_sale_price_2022_2025']:,.0f} median sale price / "
                f"${bull_mtn['sfr_median_total_val']:,.0f} market value), which IS near Art Rutkin ($800k) and "
                f"above Mary Woodward ($675k). Thus affordable stock in AR is largely age-restricted, leaving "
                f"family-eligible homes in the top price tier."
            ),
        },
        {
            "hypothesis_id": "H4_cohort_wave_1990_2009_aging_out",
            "title": "1990-2009 Buildout Cohort Maturation ('Aging Out')",
            "claim": (
                "Schools with high shares of 1990-2009 suburban SFR stock experienced synchronous family "
                "cohort maturation and steeper 2019-2025 Kindergarten declines than pre-1990 zones."
            ),
            "verdict": "supported",
            "alberta_rider_metrics": {
                "pct_sfr_built_1990_2009": float(ar_row["pct_sfr_built_1990_2009"]),
                "rank_1990_2009_of_11": int(ar_row["rank_pct_sfr_built_1990_2009"]),
                "district_pct_built_1990_2009": float(dist_row["pct_sfr_built_1990_2009"]),
                "bull_mountain_submarket_pct_built_1990_2009": bull_mtn["sfr_pct_built_1990_2009"],
                "k_intake_pct_change_2019_2025": float(ar_row["k_intake_pct_change_2019_2025"]),
            },
            "cross_school_correlations": {
                "pct_90_09_vs_k_19_25_ex_ar_n10": _get_corr(
                    corr_ex_art_rutkin_10,
                    "k_intake_pct_change_2019_2025",
                    "pct_sfr_built_1990_2009",
                ),
                "pct_90_09_vs_k_23_25_all_n11": _get_corr(
                    corr_all_11,
                    "k_intake_pct_change_2023_2025",
                    "pct_sfr_built_1990_2009",
                ),
                "pct_90_09_vs_k5_19_26_ex_ar_n10": _get_corr(
                    corr_ex_art_rutkin_10,
                    "k5_pct_change_2019_2026_prelim",
                    "pct_sfr_built_1990_2009",
                ),
                "pct_90_09_vs_k_23_25_stable_n6": _get_corr(
                    corr_boundary_stable_6,
                    "k_intake_pct_change_2023_2025",
                    "pct_sfr_built_1990_2009",
                ),
            },
            "nuances_and_caveats": (
                f"Strongest cross-sectional predictor across all 11 schools: % SFR built 1990-2009 correlates "
                f"strongly and negatively with 2019-25 K change (r=-0.806, rho=-0.794, p<0.01) and post-split "
                f"2023-25 K change (n=11 rho=-0.809, p=0.003; n=6 boundary-stable rho=-0.943, p=0.005). "
                f"The four 1990-2009-heavy zones (Deer Creek 58.9%, Tualatin 49.8%, Mary Woodward 49.3%, "
                f"Alberta Rider 41.4% overall / {bull_mtn['sfr_pct_built_1990_2009']:.1f}% Bull Mountain) "
                f"all lost 44%-51% of K intake since 2019, versus +2.4% at pre-1990 James Templeton (only 18.5% built 1990-2009)."
            ),
        },
        {
            "hypothesis_id": "H5_chronic_family_outflow_vs_k_replacement",
            "title": "Chronic K-5 Outflow vs. K-to-Grade-5 Replacement Deficit",
            "claim": (
                "Alberta Rider's post-split decline is driven by chronic out-migration of already-enrolled "
                "K-5 families (low Grade Progression Ratios < 1.0) rather than small incoming K cohorts."
            ),
            "verdict": "refuted",
            "alberta_rider_metrics": {
                "post_split_gpr_k4_15": float(ar_row["post_split_gpr_k4_15"]),
                "pre_split_gpr_k4_15_all": float(
                    closure_fc["grade_progression_profile"]["alberta_rider_summary"][
                        "pre_split_2015_16_to_2022_23_all"
                    ]["K4->15"]
                ),
                "pre_split_gpr_k4_15_ex_covid": float(
                    closure_fc["grade_progression_profile"]["alberta_rider_summary"][
                        "pre_split_2015_16_to_2022_23_ex_covid"
                    ]["K4->15"]
                ),
                "rank_post_split_gpr_of_11": rank_gpr_ar,
                "k_2023": int(k_piv.loc["Alberta Rider", 2023]),
                "k_2024": int(k_piv.loc["Alberta Rider", 2024]),
                "k_2025": int(k_piv.loc["Alberta Rider", 2025]),
            },
            "cross_school_correlations": {
                "acs_65_plus_vs_gpr_ex_ar_n10": _get_corr(
                    corr_ex_art_rutkin_10,
                    "post_split_gpr_k4_15",
                    "acs_pct_hhldr_65_plus_est",
                ),
                "sale_price_vs_gpr_ex_ar_n10": _get_corr(
                    corr_ex_art_rutkin_10,
                    "post_split_gpr_k4_15",
                    "median_sale_price_2022_2025",
                ),
                "resale_5yr_vs_gpr_ex_ar_n10": _get_corr(
                    corr_ex_art_rutkin_10,
                    "post_split_gpr_k4_15",
                    "pct_sfr_resale_turnover_5yr_2021_2025",
                ),
            },
            "nuances_and_caveats": (
                f"Alberta Rider retains slightly above 100% of enrolled continuing cohorts (post-split K4->15 "
                f"GPR=1.0050, pre-split 1.0111 / 1.0307 ex-COVID), ranking #{rank_gpr_ar} of 11 and outperforming "
                f"Edward Byrom (0.9918), James Templeton (0.9934), Durham (0.9550), Deer Creek (0.8955), and "
                f"Mary Woodward (0.8898). Across non-Art-Rutkin schools (n=10), post-split GPR has near-zero "
                f"correlation with 65+ share (r=-0.005, p=0.989) and home sale price (r=+0.074, p=0.838). "
                f"Decline stems from small incoming K classes (38-50) replacing large outgoing Grade 5 cohorts (72-77)."
            ),
        },
    ]

    school_ranking_records = [
        {k: (None if pd.isna(v) else v) for k, v in rec.items()}
        for rec in ranked_table.to_dict(orient="records")
    ]

    return {
        "metadata": {
            "primary_sources": [
                "data/raw/gis_housing/metro_rlis_taxlots_ttsd_bbox.json",
                "data/raw/gis_housing/metro_rlis_taxlot_additional_ttsd_bbox.json",
                "data/processed/attendance_boundaries_2026_27.geojson",
                "data/processed/census_school_profiles.parquet",
                "data/processed/observed_enrollment.parquet",
                "data/processed/prelim_2026_27_enrollment.parquet",
                "data/processed/closure_factcheck_results.json",
            ],
            "statistical_power_caveat": (
                "Cross-school ecological correlations use n=11 attendance boundaries (or n=10 excluding "
                "2023-opened Art Rutkin; n=6 excluding 2023-25 boundary-shifted zones). With n=10..11, "
                "80% statistical power at alpha=0.05 requires |r| >= ~0.73, so modest correlations "
                "(|r| < 0.60) have low power and null p-values do not prove zero effect. Furthermore, "
                "Art Rutkin (+306% K change, GPR=1.97) and donors/recipients (Deer Creek, Mary Woodward, "
                "Durham, Bridgeport) reflect 2024-25 boundary reassignments in addition to organic housing dynamics."
            ),
            "saledate_caveat": SALEDATE_RECENCY_CAVEAT,
            "mfr_unit_count_caveat": MFR_UNIT_COUNT_CAVEAT,
        },
        "spatial_and_schema_audit": {
            **spatial_audit,
            "reconciliation": recon_audit,
        },
        "school_rankings": school_ranking_records,
        "alberta_rider_vs_benchmarks": benchmark_records,
        "alberta_rider_submarket_decomposition": submarket_decomp,
        "rlis_vs_acs_cross_validation": rlis_vs_acs_corr,
        "cross_school_correlations": {
            "all_11_schools": corr_all_11,
            "ex_art_rutkin_n10": corr_ex_art_rutkin_10,
            "boundary_stable_post_split_n6": corr_boundary_stable_6,
        },
        "hypotheses": hypotheses,
    }


def build_housing_stock_and_turnover(
    boundaries_path: Path = BOUNDARIES_PATH,
    taxlots_path: Path = TAXLOTS_PATH,
    taxlots_addl_path: Path = TAXLOTS_ADDL_PATH,
    census_profiles_path: Path = CENSUS_PROFILES_PATH,
    observed_path: Path = OBSERVED_ENROLLMENT_PATH,
    prelim_path: Path = PRELIM_ENROLLMENT_PATH,
    closure_factcheck_path: Path = CLOSURE_FACTCHECK_PATH,
    output_dir: Path = PROCESSED_DIR,
    write_outputs: bool = True,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Build per-school housing stock, completions, affordability, turnover, and hypothesis outputs."""
    primary_df, addl_df, spatial_audit = load_and_spatial_join_taxlots(
        boundaries_path=boundaries_path,
        taxlots_path=taxlots_path,
        taxlots_addl_path=taxlots_addl_path,
    )
    all_parcels, recon_audit = reconcile_and_classify_parcels(primary_df, addl_df)
    census_df = pd.read_parquet(census_profiles_path).set_index("canonical_school_name")

    zone_rows: list[dict[str, Any]] = []
    for school in CANONICAL_11_SCHOOLS:
        school_parcels = all_parcels[all_parcels["canonical_school_name"] == school]
        zone_rows.append(
            _compute_zone_metrics(
                all_parcels=school_parcels,
                census_row=census_df.loc[school],
                zone_name=school,
                row_type="school",
            )
        )

    # Append TTSD District Total row (using official TTSD ACS Benchmark for ACS cross-check columns)
    dist_census_row = census_df.loc[TTSD_BENCHMARK_LABEL]
    dist_row = _compute_zone_metrics(
        all_parcels=all_parcels,
        census_row=dist_census_row,
        zone_name=DISTRICT_TOTAL_LABEL,
        row_type="district_total",
    )
    dist_row["notes"] = (
        f"Aggregate over all 31,375 Metro RLIS taxlots inside the 11 TTSD boundaries; ACS cross-check "
        f"columns use official Census 2024 ACS 5-Yr benchmark ({TTSD_BENCHMARK_LABEL}, 9700000US4112240). "
        + dist_row["notes"]
    )
    zone_rows.append(dist_row)

    stock_df = pd.DataFrame(zone_rows)
    hypothesis_tests = _build_hypothesis_tests(
        stock_df=stock_df,
        all_parcels=all_parcels,
        spatial_audit=spatial_audit,
        recon_audit=recon_audit,
        observed_path=observed_path,
        prelim_path=prelim_path,
        closure_factcheck_path=closure_factcheck_path,
    )

    if write_outputs:
        output_dir.mkdir(parents=True, exist_ok=True)
        stock_df.to_parquet(output_dir / "housing_stock_and_turnover.parquet", index=False)
        stock_df.to_csv(output_dir / "housing_stock_and_turnover.csv", index=False)
        (output_dir / "turnover_hypothesis_tests.json").write_text(
            json.dumps(hypothesis_tests, indent=2, allow_nan=False), encoding="utf-8"
        )

    return stock_df, hypothesis_tests


if __name__ == "__main__":
    df, tests = build_housing_stock_and_turnover()
    print(
        f"[housing_turnover] Wrote {len(df)} rows x {len(df.columns)} cols; "
        f"primary={tests['spatial_and_schema_audit']['ttsd_primary_taxlots']}, "
        f"addl={tests['spatial_and_schema_audit']['ttsd_additional_records']}"
    )
    cols = [
        "canonical_school_name",
        "n_sfr_parcels",
        "n_mfr_parcels",
        "sfr_built_2016_2025",
        "sfr_avg_annual_2016_2025",
        "mfr_parcels_built_2016_2025",
        "sfr_built_2020_2025",
        "sfr_avg_annual_2020_2025",
        "median_total_val",
        "median_sale_price_2022_2025",
        "pct_sfr_turnover_3yr_2023_2025",
        "pct_sfr_turnover_5yr_2021_2025",
        "pct_sfr_resale_turnover_5yr_2021_2025",
    ]
    print(df[cols].to_string(index=False))
