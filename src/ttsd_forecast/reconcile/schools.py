from __future__ import annotations

import re
from pathlib import Path
from typing import Final

import pandas as pd

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, GRADES_K5, PROCESSED_DIR

TTSD_DISTRICT_ID: Final[str] = "2242"
TTSD_DISTRICT_NAME: Final[str] = "Tigard-Tualatin SD 23J"
TTSD_PROGRAM_CANONICAL_NAME: Final[str] = "Tigard-Tualatin SD 23J (District Program)"

VALID_SCHOOL_CATEGORIES: Final[tuple[str, ...]] = (
    "neighborhood_elem",
    "charter",
    "virtual",
    "alternative",
    "middle",
    "high",
    "district_total",
    "other",
)

# Authoritative mapping by ODE Attending School Institution ID -> (canonical_school_name, school_category).
SCHOOL_REGISTRY_BY_ID: Final[dict[str, tuple[str, str]]] = {
    "4364": ("Alberta Rider", "neighborhood_elem"),
    "5819": ("Art Rutkin", "neighborhood_elem"),
    "1135": ("Bridgeport", "neighborhood_elem"),
    "1136": ("Charles F. Tigard", "neighborhood_elem"),
    "1369": ("Deer Creek", "neighborhood_elem"),
    "1138": ("Durham", "neighborhood_elem"),
    "1142": ("Edward Byrom", "neighborhood_elem"),
    "1139": ("James Templeton", "neighborhood_elem"),
    "1137": ("Mary Woodward", "neighborhood_elem"),
    "1140": ("Metzger", "neighborhood_elem"),
    "1143": ("Tualatin", "neighborhood_elem"),
    "3579": ("MITCH Charter", "charter"),
    "5687": ("Tigard-Tualatin Virtual Academy", "virtual"),
    "2714": ("Creekside Community High", "alternative"),
    "1284": ("Lifeworks Northwest", "alternative"),
    "2273": ("Janus Youth Programs - Cordero House", "alternative"),
    "1300": ("Hazelbrook Middle", "middle"),
    "1144": ("Thomas R. Fowler Middle", "middle"),
    "1145": ("Twality Middle", "middle"),
    "1146": ("Tigard High", "high"),
    "1301": ("Tualatin High", "high"),
    "2242": (TTSD_PROGRAM_CANONICAL_NAME, "other"),
}


def _clean_key(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
    return cleaned


_ALIAS_SEED: dict[str, tuple[str, str]] = {
    # 11 neighborhood elementary schools
    "alberta rider": ("Alberta Rider", "neighborhood_elem"),
    "alberta rider es": ("Alberta Rider", "neighborhood_elem"),
    "alberta rider elementary": ("Alberta Rider", "neighborhood_elem"),
    "alberta rider elementary school": ("Alberta Rider", "neighborhood_elem"),
    "art rutkin": ("Art Rutkin", "neighborhood_elem"),
    "art rutkin es": ("Art Rutkin", "neighborhood_elem"),
    "art rutkin elementary": ("Art Rutkin", "neighborhood_elem"),
    "art rutkin elementary school": ("Art Rutkin", "neighborhood_elem"),
    "bridgeport": ("Bridgeport", "neighborhood_elem"),
    "bridgeport es": ("Bridgeport", "neighborhood_elem"),
    "bridgeport elementary": ("Bridgeport", "neighborhood_elem"),
    "bridgeport elementary school": ("Bridgeport", "neighborhood_elem"),
    "charles f tigard": ("Charles F. Tigard", "neighborhood_elem"),
    "charles f tigard es": ("Charles F. Tigard", "neighborhood_elem"),
    "charles f tigard elementary": ("Charles F. Tigard", "neighborhood_elem"),
    "charles f tigard elementary school": ("Charles F. Tigard", "neighborhood_elem"),
    "c f tigard": ("Charles F. Tigard", "neighborhood_elem"),
    "c f tigard es": ("Charles F. Tigard", "neighborhood_elem"),
    "cf tigard": ("Charles F. Tigard", "neighborhood_elem"),
    "cf tigard es": ("Charles F. Tigard", "neighborhood_elem"),
    "deer creek": ("Deer Creek", "neighborhood_elem"),
    "deer creek es": ("Deer Creek", "neighborhood_elem"),
    "deer creek elementary": ("Deer Creek", "neighborhood_elem"),
    "deer creek elementary school": ("Deer Creek", "neighborhood_elem"),
    "durham": ("Durham", "neighborhood_elem"),
    "durham es": ("Durham", "neighborhood_elem"),
    "durham elementary": ("Durham", "neighborhood_elem"),
    "durham elementary school": ("Durham", "neighborhood_elem"),
    "edward byrom": ("Edward Byrom", "neighborhood_elem"),
    "byrom": ("Edward Byrom", "neighborhood_elem"),
    "byrom es": ("Edward Byrom", "neighborhood_elem"),
    "edward byrom es": ("Edward Byrom", "neighborhood_elem"),
    "edward byrom elementary": ("Edward Byrom", "neighborhood_elem"),
    "edward byrom elementary school": ("Edward Byrom", "neighborhood_elem"),
    "james templeton": ("James Templeton", "neighborhood_elem"),
    "templeton": ("James Templeton", "neighborhood_elem"),
    "templeton es": ("James Templeton", "neighborhood_elem"),
    "james templeton elementary": ("James Templeton", "neighborhood_elem"),
    "james templeton elementary school": ("James Templeton", "neighborhood_elem"),
    "mary woodward": ("Mary Woodward", "neighborhood_elem"),
    "woodward": ("Mary Woodward", "neighborhood_elem"),
    "mary woodward es": ("Mary Woodward", "neighborhood_elem"),
    "woodward es": ("Mary Woodward", "neighborhood_elem"),
    "mary woodward elementary": ("Mary Woodward", "neighborhood_elem"),
    "mary woodward elementary school": ("Mary Woodward", "neighborhood_elem"),
    "metzger": ("Metzger", "neighborhood_elem"),
    "metzger es": ("Metzger", "neighborhood_elem"),
    "metzger elementary": ("Metzger", "neighborhood_elem"),
    "metzger elementary school": ("Metzger", "neighborhood_elem"),
    "tualatin": ("Tualatin", "neighborhood_elem"),
    "tualatin es": ("Tualatin", "neighborhood_elem"),
    "tualatin elementary": ("Tualatin", "neighborhood_elem"),
    "tualatin elementary school": ("Tualatin", "neighborhood_elem"),
    # Charter & Virtual
    "mitch": ("MITCH Charter", "charter"),
    "mitch charter": ("MITCH Charter", "charter"),
    "mitch charter school": ("MITCH Charter", "charter"),
    "multi sensory instruction teaching children hands on mitch": ("MITCH Charter", "charter"),
    "tigard tualatin virtual academy": ("Tigard-Tualatin Virtual Academy", "virtual"),
    "ttva": ("Tigard-Tualatin Virtual Academy", "virtual"),
    "ttsd virtual academy": ("Tigard-Tualatin Virtual Academy", "virtual"),
    "tigard tualatin online academy": ("Tigard-Tualatin Virtual Academy", "virtual"),
    # Alternative / LTCT
    "creekside community high school": ("Creekside Community High", "alternative"),
    "creekside community high": ("Creekside Community High", "alternative"),
    "creekside community hs": ("Creekside Community High", "alternative"),
    "durham center": ("Creekside Community High", "alternative"),
    "lifeworks northwest": ("Lifeworks Northwest", "alternative"),
    "lifeworks nw": ("Lifeworks Northwest", "alternative"),
    "janus youth programs cordero house": ("Janus Youth Programs - Cordero House", "alternative"),
    "cordero residential": ("Janus Youth Programs - Cordero House", "alternative"),
    "cordero residential program": ("Janus Youth Programs - Cordero House", "alternative"),
    "cordero house": ("Janus Youth Programs - Cordero House", "alternative"),
    # Middle & High
    "hazelbrook middle school": ("Hazelbrook Middle", "middle"),
    "hazelbrook middle": ("Hazelbrook Middle", "middle"),
    "hazelbrook ms": ("Hazelbrook Middle", "middle"),
    "thomas r fowler middle school": ("Thomas R. Fowler Middle", "middle"),
    "thomas r fowler middle": ("Thomas R. Fowler Middle", "middle"),
    "fowler middle school": ("Thomas R. Fowler Middle", "middle"),
    "fowler ms": ("Thomas R. Fowler Middle", "middle"),
    "twality middle school": ("Twality Middle", "middle"),
    "twality middle": ("Twality Middle", "middle"),
    "twality ms": ("Twality Middle", "middle"),
    "tigard high school": ("Tigard High", "high"),
    "tigard high": ("Tigard High", "high"),
    "tigard hs": ("Tigard High", "high"),
    "tualatin high school": ("Tualatin High", "high"),
    "tualatin high": ("Tualatin High", "high"),
    "tualatin hs": ("Tualatin High", "high"),
    # District-enrolled program row
    "tigard tualatin sd 23j": (TTSD_PROGRAM_CANONICAL_NAME, "other"),
}

SCHOOL_ALIAS_MAP: Final[dict[str, tuple[str, str]]] = {
    _clean_key(k): v for k, v in _ALIAS_SEED.items()
}


def clean_institution_id(raw_id: object) -> str | None:
    """Normalize an ODE district or school institution ID to a digit string or None."""
    if raw_id is None:
        return None
    if isinstance(raw_id, float):
        if pd.isna(raw_id):
            return None
        if raw_id.is_integer():
            return str(int(raw_id))
    text = str(raw_id).strip()
    if not text or text.lower() in {"nan", "none", "<na>"}:
        return None
    if re.fullmatch(r"\d+\.0+", text):
        return text.split(".", 1)[0]
    return text


def normalize_school(
    raw_name: str,
    ode_school_id: object = None,
    *,
    is_district_row: bool = False,
    school_type_hint: str | None = None,
    virtual_hint: str | None = None,
) -> tuple[str, str]:
    """Map an ODE school/district record to (canonical_school_name, school_category)."""
    if is_district_row:
        return TTSD_DISTRICT_NAME, "district_total"

    sid = clean_institution_id(ode_school_id)
    if sid is not None and sid in SCHOOL_REGISTRY_BY_ID:
        return SCHOOL_REGISTRY_BY_ID[sid]

    cleaned = _clean_key(raw_name)
    if cleaned in SCHOOL_ALIAS_MAP:
        return SCHOOL_ALIAS_MAP[cleaned]

    # Fallback heuristic using optional ODE metadata if an unknown school ever appears.
    if virtual_hint and "virtual" in virtual_hint.lower():
        return raw_name.strip(), "virtual"
    if school_type_hint:
        low_t = school_type_hint.lower()
        if "charter" in low_t:
            return raw_name.strip(), "charter"
        if "alternative" in low_t or "care" in low_t or "special" in low_t:
            return raw_name.strip(), "alternative"
    return raw_name.strip(), "other"


def reconcile_district_k5(observed_df: pd.DataFrame) -> pd.DataFrame:
    """Reconcile school-level K-5 sums against ODE district K-5 totals per school year.

    Aggregates directly over individual grade rows (`K`..`5`) so that any `<10`
    suppressed cells contribute exact [0, 9] bounds rather than propagating NaN
    across an entire school's `K5_TOTAL`.
    """
    k5_rows = observed_df[observed_df["grade"].isin(GRADES_K5)].copy()
    records: list[dict[str, object]] = []

    for fall_year in sorted(k5_rows["fall_year"].unique()):
        yr_df = k5_rows[k5_rows["fall_year"] == fall_year]
        school_year = str(yr_df["school_year"].iloc[0])

        dist_df = yr_df[yr_df["school_category"] == "district_total"]
        if len(dist_df) != len(GRADES_K5):
            raise ValueError(
                f"Expected {len(GRADES_K5)} district_total grade rows for {school_year}, "
                f"found {len(dist_df)}"
            )
        if dist_df["suppression_flag"].any():
            raise ValueError(f"Unexpected suppressed district_total cell in {school_year}")
        ode_district_k5_total = float(dist_df["enrollment"].sum())

        schools_df = yr_df[yr_df["school_category"] != "district_total"]
        non_supp = schools_df[~schools_df["suppression_flag"]]
        supp = schools_df[schools_df["suppression_flag"]]

        def _cat_sum(cats: tuple[str, ...]) -> float:
            sub = non_supp[non_supp["school_category"].isin(cats)]
            return float(sub["enrollment"].fillna(0.0).sum())

        neighborhood_11_sum = _cat_sum(("neighborhood_elem",))
        charter_k5 = _cat_sum(("charter",))
        virtual_k5 = _cat_sum(("virtual",))
        other_k5 = _cat_sum(("alternative", "other", "middle", "high"))
        school_sum_k5 = neighborhood_11_sum + charter_k5 + virtual_k5 + other_k5

        suppressed_cell_count = int(len(supp))
        bound_min_k5 = school_sum_k5
        bound_max_k5 = school_sum_k5 + 9.0 * suppressed_cell_count
        diff_from_district_total = school_sum_k5 - ode_district_k5_total
        within_suppression_bounds = bool(bound_min_k5 <= ode_district_k5_total <= bound_max_k5)
        exact_match = bool(suppressed_cell_count == 0 and diff_from_district_total == 0.0)

        # Verify grade-by-grade exactness when no cells are suppressed.
        grade_mismatches: list[str] = []
        for g in GRADES_K5:
            d_g = float(dist_df.loc[dist_df["grade"] == g, "enrollment"].sum())
            s_g_rows = schools_df[schools_df["grade"] == g]
            s_g_obs = float(s_g_rows.loc[~s_g_rows["suppression_flag"], "enrollment"].fillna(0.0).sum())
            s_g_supp = int(s_g_rows["suppression_flag"].sum())
            if not (s_g_obs <= d_g <= s_g_obs + 9.0 * s_g_supp):
                grade_mismatches.append(f"{g}:{s_g_obs}vs{d_g}")
        if grade_mismatches:
            within_suppression_bounds = False

        n_neighborhood = int(
            schools_df.loc[
                schools_df["school_category"] == "neighborhood_elem",
                "canonical_school_name",
            ].nunique()
        )
        assert set(
            schools_df.loc[
                schools_df["school_category"] == "neighborhood_elem",
                "canonical_school_name",
            ].unique()
        ).issubset(set(CANONICAL_11_SCHOOLS))

        other_nonzero = (
            non_supp[
                non_supp["school_category"].isin(["alternative", "other", "middle", "high"])
                & (non_supp["enrollment"] > 0)
            ]
            .groupby("canonical_school_name")["enrollment"]
            .sum()
        )
        note_parts: list[str] = []
        if virtual_k5 > 0:
            note_parts.append(f"TTVA_K5={int(virtual_k5)}")
        for cname, cval in sorted(other_nonzero.items()):
            note_parts.append(f"{cname}={int(cval)}")
        if suppressed_cell_count > 0:
            note_parts.append(f"suppressed_cells={suppressed_cell_count}")
        if grade_mismatches:
            note_parts.append(f"grade_mismatches={','.join(grade_mismatches)}")

        records.append(
            {
                "school_year": school_year,
                "fall_year": int(fall_year),
                "neighborhood_11_sum": neighborhood_11_sum,
                "charter_k5": charter_k5,
                "virtual_k5": virtual_k5,
                "other_k5": other_k5,
                "school_sum_k5": school_sum_k5,
                "suppressed_cell_count": suppressed_cell_count,
                "bound_min_k5": bound_min_k5,
                "bound_max_k5": bound_max_k5,
                "ode_district_k5_total": ode_district_k5_total,
                "diff_from_district_total": diff_from_district_total,
                "within_suppression_bounds": within_suppression_bounds,
                "exact_match": exact_match,
                "n_neighborhood_schools_reporting": n_neighborhood,
                "notes": "; ".join(note_parts) if note_parts else "exact_zero_suppression",
            }
        )

    return pd.DataFrame(records).sort_values("fall_year").reset_index(drop=True)


def write_reconciliation(
    reconciliation_df: pd.DataFrame,
    processed_dir: Path = PROCESSED_DIR,
) -> tuple[Path, Path]:
    """Write district_k5_reconciliation.{parquet,csv} to processed_dir."""
    processed_dir.mkdir(parents=True, exist_ok=True)
    parquet_path = processed_dir / "district_k5_reconciliation.parquet"
    csv_path = processed_dir / "district_k5_reconciliation.csv"
    reconciliation_df.to_parquet(parquet_path, index=False)
    reconciliation_df.to_csv(csv_path, index=False)
    return parquet_path, csv_path
