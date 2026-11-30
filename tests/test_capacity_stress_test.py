from __future__ import annotations

import numpy as np
import pandas as pd

from ttsd_forecast.capacity.stress_test import (
    RECEIVING_SCHOOLS_TARGET,
    REGIME_NAMES,
    VARIANT_NAMES,
    run_all as run_stress_all,
)
from ttsd_forecast.config import CANONICAL_11_SCHOOLS, PROCESSED_DIR


def test_capacity_stress_test_schema_and_exact_conservation() -> None:
    """Verify exact K-5 enrollment conservation across Status Quo, B1 (+sens), and B2 every year."""
    combined, ar_tip, rec_tip = run_stress_all(PROCESSED_DIR)

    assert (PROCESSED_DIR / "v1_capacity_stress_test.parquet").exists()
    assert (PROCESSED_DIR / "v1_capacity_stress_test.csv").exists()

    util = combined[combined["record_type"] == "utilization"].copy()
    assert set(util["regime"].unique()) == set(REGIME_NAMES)
    assert set(util["variant"].unique()) == set(VARIANT_NAMES)
    assert set(util["canonical_school_name"].unique()) == set(CANONICAL_11_SCHOOLS)
    assert sorted(util["fall_year"].unique().tolist()) == [2026, 2027, 2028, 2029, 2030, 2031]

    # Exact total K-5 conservation: sum(Regime A) == sum(Regime B1_*) == sum(Regime B2) every year/variant/anchor
    totals = (
        util.groupby(["anchor", "variant", "fall_year", "regime"])["headcount"]
        .sum()
        .unstack("regime")
    )
    for rname in REGIME_NAMES[1:]:
        np.testing.assert_allclose(
            totals["Regime_A_Status_Quo"],
            totals[rname],
            atol=1e-6,
            err_msg=f"Total K-5 enrollment not conserved under {rname}",
        )


def test_b1_b2_timeline_transfers_and_swing_annotations() -> None:
    """Verify 2027-28 K redirect, 2028-29 AR closure, B1 splits, and B2 swing-space annotations."""
    combined = pd.read_parquet(PROCESSED_DIR / "v1_capacity_stress_test.parquet")
    util = combined[combined["record_type"] == "utilization"].copy()

    # 2026-27 has zero transfers across all regimes
    y26 = util[(util["anchor"] == "prelim_2026_27_anchor") & (util["variant"] == "Base") & (util["fall_year"] == 2026)]
    assert (y26["net_transfer_headcount"].abs() < 1e-9).all()

    # 2027-28 K redirect reduces Alberta Rider only by incoming K (still > 200 students in Gr 1-5)
    ar_27_b1 = util[
        (util["anchor"] == "prelim_2026_27_anchor")
        & (util["variant"] == "Base")
        & (util["fall_year"] == 2027)
        & (util["regime"] == "Regime_B1_Direct_Implied_34_66")
        & (util["canonical_school_name"] == "Alberta Rider")
    ].iloc[0]
    assert 200.0 < ar_27_b1["headcount"] < 260.0
    assert not ar_27_b1["is_school_closed"]

    # 2028-29+ Alberta Rider closes completely under B1 & B2
    ar_28_plus = util[
        (util["fall_year"] >= 2028)
        & (util["regime"] != "Regime_A_Status_Quo")
        & (util["canonical_school_name"] == "Alberta Rider")
    ]
    assert (ar_28_plus["headcount"] == 0.0).all()
    assert ar_28_plus["is_school_closed"].all()
    assert (ar_28_plus["utilization_closure_pct"] == 0.0).all()

    # Check B1 sensitivity bounds order: Deer Creek 25/75 > 34/66 > 50/50
    dc_28 = util[
        (util["anchor"] == "prelim_2026_27_anchor")
        & (util["variant"] == "Base")
        & (util["fall_year"] == 2028)
        & (util["canonical_school_name"] == "Deer Creek")
    ].set_index("regime")["headcount"]
    assert dc_28["Regime_B1_Direct_Sens_25_75"] > dc_28["Regime_B1_Direct_Implied_34_66"]
    assert dc_28["Regime_B1_Direct_Implied_34_66"] > dc_28["Regime_B1_Direct_Sens_50_50"]

    # Check B2 Durham 2028-29 & Bridgeport 2029-30 swing-space annotations at AR building
    dur_28 = util[
        (util["anchor"] == "prelim_2026_27_anchor")
        & (util["variant"] == "Base")
        & (util["regime"] == "Regime_B2_Full_Cascade")
        & (util["fall_year"] == 2028)
        & (util["canonical_school_name"] == "Durham")
    ].iloc[0]
    assert "Durham Swing Space" in dur_28["notes"]
    assert 70.0 < dur_28["swing_site_ar_facility_util_pct"] < 90.0

    bp_29 = util[
        (util["anchor"] == "prelim_2026_27_anchor")
        & (util["variant"] == "Base")
        & (util["regime"] == "Regime_B2_Full_Cascade")
        & (util["fall_year"] == 2029)
        & (util["canonical_school_name"] == "Bridgeport")
    ].iloc[0]
    assert "Bridgeport Swing Space" in bp_29["notes"]
    assert 40.0 < bp_29["swing_site_ar_facility_util_pct"] < 70.0

    # Check breach flags consistency
    active = util[~util["is_school_closed"].astype(bool)]
    assert (active["breach_85_closure"].astype(bool) == (active["utilization_closure_pct"] >= 85.0)).all()
    assert (active["breach_95_closure"].astype(bool) == (active["utilization_closure_pct"] >= 95.0)).all()
    assert (active["breach_100_closure"].astype(bool) == (active["utilization_closure_pct"] >= 100.0)).all()


def test_decision_tipping_points_exactness() -> None:
    """Verify Alberta Rider 70%/75% recovery tipping points and receiving school breach percentiles."""
    combined = pd.read_parquet(PROCESSED_DIR / "v1_capacity_stress_test.parquet")

    ar_tip = combined[combined["record_type"] == "tipping_point_ar_recovery"].copy()
    assert len(ar_tip) == 8  # 2 anchors x 2 capacity bases x 2 thresholds (70%, 75%)
    for _, r in ar_tip.iterrows():
        assert r["required_annual_k_intake"] > r["base_avg_annual_k_intake"]
        assert r["required_k_pct_above_base"] > 30.0
        assert 0.08 < r["required_gpr_shift_per_year"] < 0.30

    rec_tip = combined[combined["record_type"] == "tipping_point_receiving_breach"].copy()
    b2_schools = set(
        rec_tip[rec_tip["regime"] == "Regime_B2_Full_Cascade"]["canonical_school_name"].unique()
    )
    assert b2_schools == set(RECEIVING_SCHOOLS_TARGET)

    b1_schools = set(
        rec_tip[rec_tip["regime"] == "Regime_B1_Direct_Implied_34_66"]["canonical_school_name"].unique()
    )
    assert b1_schools == {"Art Rutkin", "Deer Creek"}

    # Monotonicity: for each (anchor, regime, school, capacity_basis), 85% <= 95% <= 100% breach percentiles
    for _, grp in rec_tip.groupby(["anchor", "regime", "canonical_school_name", "capacity_basis"]):
        g = grp.sort_values("threshold_pct")
        assert list(g["threshold_pct"]) == [85.0, 95.0, 100.0]
        pcts = g["breach_percentile_empirical"].tolist()
        assert pcts[0] <= pcts[1] + 1e-9 <= pcts[2] + 1e-9
        assert all(0.0 <= p <= 100.0 for p in pcts)
