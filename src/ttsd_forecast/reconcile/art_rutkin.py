from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import pandas as pd

from ttsd_forecast.config import GRADES_K5, PROCESSED_DIR

TRANSITION_PAIRS: Final[list[tuple[int, int]]] = [
    (2022, 2023),
    (2023, 2024),
    (2024, 2025),
]


@dataclass(frozen=True)
class SuperZoneSpec:
    super_zone_id: str
    super_zone_label: str
    member_schools: tuple[str, ...]
    invariant_period: str
    boundary_change_context: str
    verified_transition_years: tuple[int, ...]


SUPER_ZONE_SPECS: Final[tuple[SuperZoneSpec, ...]] = (
    SuperZoneSpec(
        super_zone_id="alberta_art_rutkin",
        super_zone_label="Alberta Rider + Art Rutkin (2023-24 Opening Pair)",
        member_schools=("Alberta Rider", "Art Rutkin"),
        invariant_period="2016-17..2024-25",
        boundary_change_context=(
            "2023-24 Art Rutkin ES opening with Alberta Rider ES as sole donor AA "
            "(ClosureBoundaryReport11526.pdf p.42; FLO 2023-24 Forecast p.7,20)"
        ),
        verified_transition_years=(2023,),
    ),
    SuperZoneSpec(
        super_zone_id="west_side_super_zone",
        super_zone_label="West-Side Super-Zone (Alberta Rider + Art Rutkin + Deer Creek + Mary Woodward)",
        member_schools=("Alberta Rider", "Art Rutkin", "Deer Creek", "Mary Woodward"),
        invariant_period="2013-14..2025-26",
        boundary_change_context=(
            "Invariant across 2023-24 (Alberta Rider->Art Rutkin), 2025-26 "
            "(Mary Woodward & Deer Creek->Art Rutkin), and 2013-14 (Alberta Rider->Mary Woodward) "
            "(ClosureBoundaryReport11526.pdf p.42; FLO 2026-27 Forecast p.6,9)"
        ),
        verified_transition_years=(2023, 2024, 2025),
    ),
    SuperZoneSpec(
        super_zone_id="durham_bridgeport",
        super_zone_label="Durham + Bridgeport (2024-25 Realignment Pair)",
        member_schools=("Bridgeport", "Durham"),
        invariant_period="2009-10..2025-26",
        boundary_change_context=(
            "Invariant across 2024-25 Durham->Bridgeport overcrowding boundary shift "
            "(ClosureBoundaryReport11526.pdf p.42; FLO 2025-26 & 2026-27 Forecast p.9)"
        ),
        verified_transition_years=(2023, 2024, 2025),
    ),
)

HISTORICAL_BOUNDARY_ADJUSTMENTS: Final[list[dict[str, str]]] = [
    {
        "effective_school_year": "2013-14",
        "impacted_schools": "Edward Byrom <-> Tualatin; Alberta Rider -> Mary Woodward",
        "rationale": "Phased-in balancing adjustments (ClosureBoundaryReport11526.pdf p.42; PSU 2016-17 p.28,30)",
    },
    {
        "effective_school_year": "2015-16 / 2016-17",
        "impacted_schools": "Metzger -> Charles F. Tigard",
        "rationale": "Balance enrollment / new residents shifted from Metzger to C.F. Tigard (ClosureBoundaryReport11526.pdf p.42; PSU 2016-17 p.44)",
    },
    {
        "effective_school_year": "2023-24",
        "impacted_schools": "Alberta Rider -> Art Rutkin",
        "rationale": "Opening of Art Rutkin ES; Alberta Rider was sole donor AA (ClosureBoundaryReport11526.pdf p.42; FLO 2023-24 p.7,20)",
    },
    {
        "effective_school_year": "2024-25",
        "impacted_schools": "Durham -> Bridgeport",
        "rationale": "Address overcrowding at Durham ES (ClosureBoundaryReport11526.pdf p.42; FLO 2025-26 p.9)",
    },
    {
        "effective_school_year": "2025-26",
        "impacted_schools": "Mary Woodward & Deer Creek -> Art Rutkin",
        "rationale": "Increase enrollment at Art Rutkin ES (ClosureBoundaryReport11526.pdf p.42; FLO 2026-27 p.6,9)",
    },
]

_GRADE_ORDER: Final[tuple[str, ...]] = (*GRADES_K5, "K5_TOTAL")
_PREV_GRADE: Final[dict[str, str]] = {
    "1": "K",
    "2": "1",
    "3": "2",
    "4": "3",
    "5": "4",
}


def _aggregate_group_by_year_grade(
    observed_df: pd.DataFrame,
    member_schools: tuple[str, ...],
) -> dict[tuple[int, str], tuple[str, float]]:
    """Aggregate K..5 and K5_TOTAL enrollment for a tuple of canonical school names."""
    sub = observed_df[
        observed_df["canonical_school_name"].isin(member_schools)
        & observed_df["grade"].isin(GRADES_K5)
    ].copy()
    if sub.empty:
        raise ValueError(f"No observed rows found for schools: {member_schools}")
    if sub["suppression_flag"].any():
        raise ValueError(f"Unexpected suppressed cells in super-zone {member_schools}")

    year_map = (
        sub[["fall_year", "school_year"]]
        .drop_duplicates()
        .set_index("fall_year")["school_year"]
        .to_dict()
    )
    grouped = (
        sub.groupby(["fall_year", "grade"], as_index=False)["enrollment"]
        .sum()
    )

    out: dict[tuple[int, str], tuple[str, float]] = {}
    for fall_year, school_year in sorted(year_map.items()):
        yr_rows = grouped[grouped["fall_year"] == fall_year]
        k5_sum = 0.0
        for g in GRADES_K5:
            g_match = yr_rows.loc[yr_rows["grade"] == g, "enrollment"]
            val = float(g_match.iloc[0]) if not g_match.empty else 0.0
            out[(int(fall_year), g)] = (str(school_year), val)
            k5_sum += val
        out[(int(fall_year), "K5_TOTAL")] = (str(school_year), k5_sum)
    return out


def build_super_zones(
    observed_df: pd.DataFrame,
    specs: tuple[SuperZoneSpec, ...] = SUPER_ZONE_SPECS,
) -> pd.DataFrame:
    """Build boundary-consistent super-zone enrollment panel with cohort continuity metrics."""
    records: list[dict[str, Any]] = []
    grade_rank = {g: i for i, g in enumerate(_GRADE_ORDER)}

    for spec in specs:
        agg = _aggregate_group_by_year_grade(observed_df, spec.member_schools)
        years = sorted({yr for yr, _ in agg})
        member_str = "|".join(spec.member_schools)

        for fall_year in years:
            for grade in _GRADE_ORDER:
                school_year, enrollment = agg[(fall_year, grade)]
                prev_year = fall_year - 1

                prev_cohort: float | None = None
                continuing: float | None = None
                ratio: float | None = None
                pct_change: float | None = None
                abs_pct_change: float | None = None
                within_5pct: bool | None = None

                if prev_year in years:
                    if grade in _PREV_GRADE:
                        prev_g = _PREV_GRADE[grade]
                        _, prev_cohort = agg[(prev_year, prev_g)]
                        continuing = enrollment
                    elif grade == "K5_TOTAL":
                        prev_cohort = sum(agg[(prev_year, g)][1] for g in ("K", "1", "2", "3", "4"))
                        continuing = sum(agg[(fall_year, g)][1] for g in ("1", "2", "3", "4", "5"))

                    if prev_cohort is not None and prev_cohort > 0 and continuing is not None:
                        ratio = continuing / prev_cohort
                        pct_change = (ratio - 1.0) * 100.0
                        abs_pct_change = abs(pct_change)
                        within_5pct = bool(abs_pct_change <= 5.0)

                records.append(
                    {
                        "super_zone_id": spec.super_zone_id,
                        "super_zone_label": spec.super_zone_label,
                        "member_schools": member_str,
                        "n_member_schools": len(spec.member_schools),
                        "invariant_period": spec.invariant_period,
                        "boundary_change_context": spec.boundary_change_context,
                        "school_year": school_year,
                        "fall_year": int(fall_year),
                        "grade": grade,
                        "enrollment": float(enrollment),
                        "prev_cohort_enrollment": prev_cohort,
                        "continuing_enrollment": continuing,
                        "grade_progression_ratio": ratio,
                        "cohort_pct_change": pct_change,
                        "abs_cohort_pct_change": abs_pct_change,
                        "continuity_within_5pct": within_5pct,
                        "_grade_rank": grade_rank[grade],
                    }
                )

    df = pd.DataFrame(records)
    spec_rank = {s.super_zone_id: i for i, s in enumerate(specs)}
    df["_spec_rank"] = df["super_zone_id"].map(spec_rank)
    df = (
        df.sort_values(["_spec_rank", "fall_year", "_grade_rank"])
        .drop(columns=["_spec_rank", "_grade_rank"])
        .reset_index(drop=True)
    )
    return df


def compute_continuity_summary(
    observed_df: pd.DataFrame,
    transitions: list[tuple[int, int]] = TRANSITION_PAIRS,
) -> pd.DataFrame:
    """Compare standalone donor schools vs super-zones across boundary transition years."""
    entities: list[tuple[str, str, tuple[str, ...]]] = [
        ("standalone_alberta_rider", "standalone", ("Alberta Rider",)),
        ("standalone_durham", "standalone", ("Durham",)),
        ("standalone_mary_woodward", "standalone", ("Mary Woodward",)),
        ("standalone_deer_creek", "standalone", ("Deer Creek",)),
        *(
            (spec.super_zone_id, "super_zone", spec.member_schools)
            for spec in SUPER_ZONE_SPECS
        ),
    ]

    rows: list[dict[str, Any]] = []
    for entity_id, entity_type, members in entities:
        agg = _aggregate_group_by_year_grade(observed_df, members)
        for y_prev, y_curr in transitions:
            prev_k4 = sum(agg[(y_prev, g)][1] for g in ("K", "1", "2", "3", "4"))
            curr_15 = sum(agg[(y_curr, g)][1] for g in ("1", "2", "3", "4", "5"))
            cohort_pct = ((curr_15 / prev_k4) - 1.0) * 100.0

            grade_pcts = [
                ((agg[(y_curr, g_curr)][1] / agg[(y_prev, g_prev)][1]) - 1.0) * 100.0
                for g_prev, g_curr in (("K", "1"), ("1", "2"), ("2", "3"), ("3", "4"), ("4", "5"))
            ]
            rows.append(
                {
                    "entity_id": entity_id,
                    "entity_type": entity_type,
                    "member_schools": "|".join(members),
                    "transition": f"{y_prev}-{str(y_prev + 1)[2:]}->{y_curr}-{str(y_curr + 1)[2:]}",
                    "prev_fall_year": y_prev,
                    "curr_fall_year": y_curr,
                    "prev_k4_enrollment": prev_k4,
                    "curr_15_enrollment": curr_15,
                    "cohort_k4_to_15_pct_change": cohort_pct,
                    "mean_grade_pct_change": sum(grade_pcts) / len(grade_pcts),
                    "min_grade_pct_change": min(grade_pcts),
                    "max_grade_pct_change": max(grade_pcts),
                    "within_5pct_cohort": bool(abs(cohort_pct) <= 5.0),
                }
            )
    return pd.DataFrame(rows)


def write_super_zones(
    super_zones_df: pd.DataFrame,
    processed_dir: Path = PROCESSED_DIR,
) -> tuple[Path, Path]:
    """Write super_zones.{parquet,csv} to processed_dir."""
    processed_dir.mkdir(parents=True, exist_ok=True)
    parquet_path = processed_dir / "super_zones.parquet"
    csv_path = processed_dir / "super_zones.csv"
    super_zones_df.to_parquet(parquet_path, index=False)
    super_zones_df.to_csv(csv_path, index=False)
    return parquet_path, csv_path


def run_super_zone_pipeline(
    processed_dir: Path = PROCESSED_DIR,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load observed_enrollment.parquet, build super_zones, save outputs, and return summary."""
    obs_path = processed_dir / "observed_enrollment.parquet"
    observed_df = pd.read_parquet(obs_path)
    super_zones_df = build_super_zones(observed_df)
    write_super_zones(super_zones_df, processed_dir=processed_dir)
    summary_df = compute_continuity_summary(observed_df)
    return super_zones_df, summary_df


if __name__ == "__main__":
    sz_df, summary = run_super_zone_pipeline()
    print(f"Built super_zones with {len(sz_df)} rows ({sz_df['super_zone_id'].nunique()} zones).")
    print("\nTransition Continuity Summary (2022-23->2025-26):")
    print(summary.to_string(index=False))
