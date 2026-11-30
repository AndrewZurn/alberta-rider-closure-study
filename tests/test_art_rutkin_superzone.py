from __future__ import annotations

import pandas as pd
import pytest

from ttsd_forecast.config import GRADES_K5, PROCESSED_DIR
from ttsd_forecast.reconcile.art_rutkin import (
    SUPER_ZONE_SPECS,
    build_super_zones,
    compute_continuity_summary,
)


def test_super_zones_files_and_schema() -> None:
    parquet_path = PROCESSED_DIR / "super_zones.parquet"
    csv_path = PROCESSED_DIR / "super_zones.csv"
    assert parquet_path.exists()
    assert csv_path.exists()

    sz_p = pd.read_parquet(parquet_path)
    sz_c = pd.read_csv(csv_path)
    assert len(sz_p) == len(sz_c) == 3 * 17 * 7  # 357 rows: 3 zones x 17 years x (K..5 + K5_TOTAL)

    expected_ids = {"alberta_art_rutkin", "west_side_super_zone", "durham_bridgeport"}
    assert set(sz_p["super_zone_id"].unique()) == expected_ids
    assert set(sz_p["grade"].unique()) == {*GRADES_K5, "K5_TOTAL"}
    assert sorted(sz_p["fall_year"].unique()) == list(range(2009, 2026))


def test_super_zones_match_observed_sums() -> None:
    obs = pd.read_parquet(PROCESSED_DIR / "observed_enrollment.parquet")
    sz = pd.read_parquet(PROCESSED_DIR / "super_zones.parquet")

    for spec in SUPER_ZONE_SPECS:
        obs_sub = obs[
            obs["canonical_school_name"].isin(spec.member_schools)
            & obs["grade"].isin(GRADES_K5)
        ]
        expected = obs_sub.groupby(["fall_year", "grade"])["enrollment"].sum()
        sz_sub = sz[(sz["super_zone_id"] == spec.super_zone_id) & (sz["grade"].isin(GRADES_K5))]
        for _, row in sz_sub.iterrows():
            assert row["enrollment"] == expected.loc[(row["fall_year"], row["grade"])]

        piv = sz[sz["super_zone_id"] == spec.super_zone_id].pivot(
            index="fall_year", columns="grade", values="enrollment"
        )
        assert (piv["K5_TOTAL"] == piv[GRADES_K5].sum(axis=1)).all()


def test_art_rutkin_2023_discontinuity_disappears_in_super_zones() -> None:
    obs = pd.read_parquet(PROCESSED_DIR / "observed_enrollment.parquet")
    sz = pd.read_parquet(PROCESSED_DIR / "super_zones.parquet")
    summary = compute_continuity_summary(obs)

    def _row(entity_id: str, transition: str) -> pd.Series:
        sub = summary[(summary["entity_id"] == entity_id) & (summary["transition"] == transition)]
        assert len(sub) == 1
        return sub.iloc[0]

    # Standalone Alberta Rider drops -18.80% when Art Rutkin opens in Fall 2023.
    alberta_23 = _row("standalone_alberta_rider", "2022-23->2023-24")
    assert alberta_23["cohort_k4_to_15_pct_change"] == pytest.approx(-18.795181, abs=1e-4)
    assert bool(alberta_23["within_5pct_cohort"]) is False

    # Pairing Alberta Rider + Art Rutkin eliminates the 2023-24 discontinuity (+3.61% <= 5%).
    pair_23 = _row("alberta_art_rutkin", "2022-23->2023-24")
    assert abs(pair_23["cohort_k4_to_15_pct_change"]) <= 5.0
    assert bool(pair_23["within_5pct_cohort"]) is True

    # In 2025-26, Mary Woodward (-21.05%) and Deer Creek (-21.41%) donate to Art Rutkin,
    # causing the 2-school pair alone to jump +41.83%, while the 4-school West-Side Super-Zone
    # stays smooth across ALL THREE transition years (<= 5%).
    mw_25 = _row("standalone_mary_woodward", "2024-25->2025-26")
    dc_25 = _row("standalone_deer_creek", "2024-25->2025-26")
    pair_25 = _row("alberta_art_rutkin", "2024-25->2025-26")
    assert mw_25["cohort_k4_to_15_pct_change"] < -15.0
    assert dc_25["cohort_k4_to_15_pct_change"] < -15.0
    assert pair_25["cohort_k4_to_15_pct_change"] > 30.0

    for tr in ("2022-23->2023-24", "2023-24->2024-25", "2024-25->2025-26"):
        ws = _row("west_side_super_zone", tr)
        assert abs(ws["cohort_k4_to_15_pct_change"]) <= 5.0
        assert bool(ws["within_5pct_cohort"]) is True

    # Standalone Durham drops -11.50% in 2024-25 when students shift to Bridgeport;
    # the Durham + Bridgeport pair is smooth (<= 5%) across all three transitions.
    durham_24 = _row("standalone_durham", "2023-24->2024-25")
    assert durham_24["cohort_k4_to_15_pct_change"] < -10.0
    for tr in ("2022-23->2023-24", "2023-24->2024-25", "2024-25->2025-26"):
        db = _row("durham_bridgeport", tr)
        assert abs(db["cohort_k4_to_15_pct_change"]) <= 5.0
        assert bool(db["within_5pct_cohort"]) is True

    # Also verify super_zones.parquet K5_TOTAL continuity flags agree for those exact transitions.
    sz_k5 = sz[sz["grade"] == "K5_TOTAL"]
    ws_23_25 = sz_k5[
        (sz_k5["super_zone_id"] == "west_side_super_zone")
        & (sz_k5["fall_year"].isin([2023, 2024, 2025]))
    ]
    assert ws_23_25["continuity_within_5pct"].all()
    db_23_25 = sz_k5[
        (sz_k5["super_zone_id"] == "durham_bridgeport")
        & (sz_k5["fall_year"].isin([2023, 2024, 2025]))
    ]
    assert db_23_25["continuity_within_5pct"].all()
    ar_23 = sz_k5[
        (sz_k5["super_zone_id"] == "alberta_art_rutkin") & (sz_k5["fall_year"] == 2023)
    ]
    assert bool(ar_23["continuity_within_5pct"].iloc[0]) is True

    # Confirm build_super_zones is deterministic when called from observed_df.
    rebuilt = build_super_zones(obs)
    pd.testing.assert_frame_equal(rebuilt, sz)
