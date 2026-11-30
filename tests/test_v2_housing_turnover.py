from __future__ import annotations

import json
import math

import pandas as pd

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, PROCESSED_DIR
from ttsd_forecast.spatial.housing_turnover import (
    DISTRICT_TOTAL_LABEL,
    MFR_UNIT_COUNT_CAVEAT,
    build_housing_stock_and_turnover,
)


def test_housing_stock_and_turnover_schema_parity_and_additivity() -> None:
    pq_path = PROCESSED_DIR / "housing_stock_and_turnover.parquet"
    csv_path = PROCESSED_DIR / "housing_stock_and_turnover.csv"
    assert pq_path.exists()
    assert csv_path.exists()

    pq = pd.read_parquet(pq_path)
    csv = pd.read_csv(csv_path)
    assert len(pq) == len(csv) == 12
    assert list(pq.columns) == list(csv.columns)
    assert pq.isna().sum().sum() == 0

    schools = pq[pq["row_type"] == "school"]
    dist = pq[pq["row_type"] == "district_total"]
    assert len(schools) == 11
    assert len(dist) == 1
    assert sorted(schools["canonical_school_name"].tolist()) == sorted(CANONICAL_11_SCHOOLS)
    assert dist.iloc[0]["canonical_school_name"] == DISTRICT_TOTAL_LABEL

    additive_cols = [
        "n_total_parcels",
        "n_empty_common_tracts_excluded",
        "n_valid_parcels",
        "n_sfr_parcels",
        "n_sfr_101_191_parcels",
        "n_sfr_707_mhp_parcels",
        "n_sfr_valid_yearbuilt",
        "n_mfr_parcels",
        "n_mfr_102_condo_parcels",
        "n_mfr_701_232_781_apt_parcels",
        "n_residential_parcels",
        "n_has_many_primary",
        "n_reclassified_from_additional",
        "n_yearbuilt_recovered_from_additional",
        "n_sales_recovered_from_additional",
        "sfr_built_2016_2025",
        "mfr_parcels_built_2016_2025",
        "res_parcels_built_2016_2025",
        "sfr_built_2020_2025",
        "mfr_parcels_built_2020_2025",
        "n_sales_2022_2025",
        "n_sales_2022_2026",
        "sfr_sales_3yr_2023_2025",
        "sfr_sales_5yr_2021_2025",
        "sfr_sales_10yr_2016_2025",
        "sfr_sales_11yr_2015_2025",
        "sfr_resale_5yr_2021_2025",
        "sfr_resale_10yr_2016_2025",
        "sfr_sales_2026",
        "n_sfr_non_arms_length_2016_2025",
        "n_sfr_non_arms_length_total",
    ]
    d0 = dist.iloc[0]
    for col in additive_cols:
        assert int(schools[col].sum()) == int(d0[col]), f"Additivity failed for {col}"

    # Verify completion averages, county bounds, and cohort sum = 100%
    for _, row in pq.iterrows():
        assert math.isclose(
            row["sfr_avg_annual_2016_2025"], row["sfr_built_2016_2025"] / 10.0, abs_tol=0.011
        )
        assert math.isclose(
            row["sfr_avg_annual_2020_2025"], row["sfr_built_2020_2025"] / 6.0, abs_tol=0.011
        )
        assert math.isclose(
            row["pct_washington_county"] + row["pct_clackamas_county"], 100.0, abs_tol=0.05
        )
        cohort_sum = (
            row["pct_sfr_built_pre_1990"]
            + row["pct_sfr_built_1990_2009"]
            + row["pct_sfr_built_2010_2014"]
            + row["pct_sfr_built_2015_2025"]
        )
        assert math.isclose(cohort_sum, 100.0, abs_tol=0.1)
        assert 0.0 < row["pct_sfr_turnover_3yr_2023_2025"] <= row["pct_sfr_turnover_5yr_2021_2025"]
        assert row["pct_sfr_turnover_5yr_2021_2025"] <= row["pct_sfr_turnover_10yr_2016_2025"]
        assert row["pct_sfr_resale_turnover_5yr_2021_2025"] <= row["pct_sfr_turnover_5yr_2021_2025"]
        assert row["mfr_unit_count_caveat"] == MFR_UNIT_COUNT_CAVEAT

    # Bridgeport is the only zone with Clackamas County coverage
    non_bp = schools[schools["canonical_school_name"] != "Bridgeport"]
    assert (non_bp["pct_clackamas_county"] == 0.0).all()
    bp = schools.loc[schools["canonical_school_name"] == "Bridgeport"].iloc[0]
    assert bp["pct_clackamas_county"] > 30.0


def test_spatial_join_reconciliation_and_saledate_audit() -> None:
    ht_path = PROCESSED_DIR / "turnover_hypothesis_tests.json"
    assert ht_path.exists()
    ht = json.loads(ht_path.read_text(encoding="utf-8"))

    audit = ht["spatial_and_schema_audit"]
    assert audit["bbox_primary_taxlots"] == 69_123
    assert audit["ttsd_primary_taxlots"] == 31_375
    assert audit["bbox_additional_records"] == 768
    assert audit["ttsd_additional_records"] == 360
    assert audit["ttsd_additional_primaccnum_overlap_with_primary"] == 0
    assert audit["ttsd_primary_county_counts"] == {"W": 30_614, "C": 761}

    recon = audit["reconciliation"]
    assert recon["n_empty_common_tracts_excluded"] == 1_291
    assert recon["n_primary_before_exclusion"] - recon["n_empty_common_tracts_excluded"] == recon["n_valid_parcels"]
    assert recon["n_reclassified_from_additional"] == 30
    assert recon["n_yearbuilt_recovered_from_additional"] == 18
    assert recon["n_sales_recovered_from_additional"] == 5
    # Out-of-range future sale year (e.g., 202805) clamped cleanly
    assert recon["saledate_audit"]["n_malformed"] == 0
    assert recon["saledate_audit"]["n_bad_month"] == 0
    assert recon["saledate_audit"]["n_out_of_range_year"] >= 1


def test_alberta_rider_hypotheses_rankings_and_correlations() -> None:
    ht = json.loads((PROCESSED_DIR / "turnover_hypothesis_tests.json").read_text(encoding="utf-8"))

    # Statistical power caveat must note n=11 / n=10 low statistical power
    power_note = ht["metadata"]["statistical_power_caveat"].lower()
    assert "n=11" in power_note
    assert "power" in power_note

    # All 11 schools ranked cleanly
    ranks = pd.DataFrame(ht["school_rankings"])
    assert len(ranks) == 11
    assert sorted(ranks["canonical_school_name"].tolist()) == sorted(CANONICAL_11_SCHOOLS)

    # RLIS vs ACS cross-validation sanity checks
    cv = {(r["x"], r["y"]): r for r in ht["rlis_vs_acs_cross_validation"]}
    assert cv[("median_sale_price_2022_2025", "acs_median_home_value_est")]["pearson_r"] > 0.85
    assert cv[("median_sale_price_2022_2025", "acs_median_home_value_est")]["spearman_rho"] > 0.90
    assert cv[("pct_sfr_built_1990_2009", "acs_pct_built_1990_2009_est")]["spearman_rho"] > 0.85
    assert cv[("pct_sfr_resale_turnover_5yr_2021_2025", "acs_pct_hhldr_65_plus_est")]["spearman_rho"] > 0.80

    # Alberta Rider submarket decomposition conserves total AR SFR count (1,947)
    sub = ht["alberta_rider_submarket_decomposition"]["submarkets"]
    assert sum(item["n_sfr_parcels"] for item in sub) == 1_947

    # Crisp verdicts on all 5 hypotheses
    valid_verdicts = {"supported", "partially_supported", "refuted"}
    hyps = {h["hypothesis_id"]: h for h in ht["hypotheses"]}
    assert len(hyps) == 5
    for h in hyps.values():
        assert h["verdict"] in valid_verdicts
        assert len(h["nuances_and_caveats"]) > 50

    assert hyps["H1_aging_empty_nest_concentration"]["verdict"] == "supported"
    assert hyps["H2_low_parcel_turnover_lock_in"]["verdict"] == "refuted"
    assert hyps["H3_high_home_price_affordability_barrier"]["verdict"] == "partially_supported"
    assert hyps["H4_cohort_wave_1990_2009_aging_out"]["verdict"] == "supported"
    assert hyps["H5_chronic_family_outflow_vs_k_replacement"]["verdict"] == "refuted"


def test_housing_turnover_idempotent_in_memory() -> None:
    saved_df = pd.read_parquet(PROCESSED_DIR / "housing_stock_and_turnover.parquet")
    rebuilt_df, rebuilt_ht = build_housing_stock_and_turnover(write_outputs=False)
    pd.testing.assert_frame_equal(saved_df, rebuilt_df)
    saved_ht = json.loads((PROCESSED_DIR / "turnover_hypothesis_tests.json").read_text(encoding="utf-8"))
    assert saved_ht == rebuilt_ht
