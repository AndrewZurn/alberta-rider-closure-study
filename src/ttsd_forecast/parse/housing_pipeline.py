"""Parsers and realization audit for TTSD student generation rates and residential development pipeline.

Reads (read-only):
- data/raw/psu_forecasts/*.pdf (all 4 FLO Analytics vintages 2022-23..2025-26 + earlier PSU PRC SGR assumptions)
- data/raw/ttsd/ClosureBoundaryReport11526.pdf (cross-check development & growth notes)

Writes (under data/processed/):
- student_generation_rates.{parquet,csv}
- housing_pipeline_projects.{parquet,csv}
- flo_pipeline_realization_audit.{parquet,csv}
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pdfplumber

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, PROCESSED_DIR, RAW_DIR

logger = logging.getLogger(__name__)

PSU_DIR = RAW_DIR / "psu_forecasts"
CLOSURE_REPORT_PATH = RAW_DIR / "ttsd" / "ClosureBoundaryReport11526.pdf"

DASH_TRANSLATION = str.maketrans(
    {
        "\u2010": "-",
        "\u2011": "-",
        "\u2012": "-",
        "\u2013": "-",
        "\u2014": "-",
        "\u2015": "-",
        "\u2212": "-",
    }
)


@dataclass(frozen=True)
class FloVintageSpec:
    vintage_year: str
    vintage_fall_year: int
    source_file: str
    sgr_page: int
    sgr_table_title: str
    housing_period: str
    pipeline_pages: tuple[int, ...]
    pipeline_table_title: str
    units_column_basis: str


FLO_VINTAGE_SPECS: tuple[FloVintageSpec, ...] = (
    FloVintageSpec(
        vintage_year="2022-23",
        vintage_fall_year=2022,
        source_file="ttsd_Enrollment_Forecast_2023-2024_to_2032-2033.pdf",
        sgr_page=13,
        sgr_table_title="Figure 5: Student Generation Rates",
        housing_period="2014-2021",
        pipeline_pages=(15, 16),
        pipeline_table_title="Figure 7: Residential Development Details",
        units_column_basis="total_at_buildout",
    ),
    FloVintageSpec(
        vintage_year="2023-24",
        vintage_fall_year=2023,
        source_file="ttsd_Enrollment_Forecast_2024-2025_to_2033-2034.pdf",
        sgr_page=12,
        sgr_table_title="Figure 5: Student Generation Rates",
        housing_period="2013-2022",
        pipeline_pages=(14, 15, 16),
        pipeline_table_title="Figure 7: Residential Development",
        units_column_basis="total_at_buildout",
    ),
    FloVintageSpec(
        vintage_year="2024-25",
        vintage_fall_year=2024,
        source_file="ttsd_Enrollment_Forecast_2025-2026_to_2034-2035.pdf",
        sgr_page=18,
        sgr_table_title="Figure 6: Student Generation Rates",
        housing_period="2014-2023",
        pipeline_pages=(20, 21),
        pipeline_table_title="Figure 8: Residential Development Detail",
        units_column_basis="total_at_buildout",
    ),
    FloVintageSpec(
        vintage_year="2025-26",
        vintage_fall_year=2025,
        source_file="ttsd_Enrollment_Forecast_2026-2027_to_2035-2036.pdf",
        sgr_page=18,
        sgr_table_title="Figure 6: Student Generation Rates",
        housing_period="2015-2024",
        pipeline_pages=(20, 21),
        pipeline_table_title="Figure 8: Residential Development Details",
        units_column_basis="remaining_uncompleted",
    ),
)

PSU_RIVER_TERRACE_SGR_SPECS: tuple[tuple[str, int, str, int, str], ...] = (
    (
        "2015-16",
        2015,
        "ttsd_Enrollment_Forecast_2016-2017_to_2025-2026.pdf",
        42,
        "Table 14: River Terrace Forecast Assumptions",
    ),
    (
        "2018-19",
        2018,
        "ttsd_Enrollment_Forecast_2019-2020_to_2028-2029.pdf",
        22,
        "Table 6: River Terrace Forecast Assumptions",
    ),
    (
        "2019-20",
        2019,
        "ttsd_Enrollment_Forecast_2020-2021_to_2029-2030.pdf",
        22,
        "Table 6: River Terrace Forecast Assumptions",
    ),
    (
        "2020-21",
        2020,
        "ttsd_Enrollment_Forecast_2021-2022_to_2030-2031.pdf",
        28,
        "Figure 9: River Terrace Forecast Assumptions",
    ),
    (
        "2021-22",
        2021,
        "ttsd_Enrollment_Forecast_2022-2023_to_2031-2032.pdf",
        24,
        "Figure 9: River Terrace Forecast Assumptions",
    ),
)

ELEMENTARY_SCHOOL_ALIASES: dict[str, str] = {
    "alberta rider": "Alberta Rider",
    "alberta rider es": "Alberta Rider",
    "art rutkin": "Art Rutkin",
    "art rutkin es": "Art Rutkin",
    "bridgeport": "Bridgeport",
    "bridgeport es": "Bridgeport",
    "byrom": "Edward Byrom",
    "byrom es": "Edward Byrom",
    "edward byrom": "Edward Byrom",
    "edward byrom es": "Edward Byrom",
    "charles f tigard": "Charles F. Tigard",
    "charles f. tigard": "Charles F. Tigard",
    "c.f. tigard": "Charles F. Tigard",
    "c.f. tigard es": "Charles F. Tigard",
    "cf tigard": "Charles F. Tigard",
    "cf tigard es": "Charles F. Tigard",
    "tigard": "Charles F. Tigard",
    "tigard es": "Charles F. Tigard",
    "deer creek": "Deer Creek",
    "deer creek es": "Deer Creek",
    "durham": "Durham",
    "durham es": "Durham",
    "james templeton": "James Templeton",
    "templeton": "James Templeton",
    "templeton es": "James Templeton",
    "mary woodward": "Mary Woodward",
    "mary woodward es": "Mary Woodward",
    "woodward": "Mary Woodward",
    "woodward es": "Mary Woodward",
    "metzger": "Metzger",
    "metzger es": "Metzger",
    "tualatin": "Tualatin",
    "tualatin es": "Tualatin",
    "out of district": "Out of District",
}

DEFAULT_FEEDER_BY_ES: dict[str, tuple[str, str]] = {
    "Alberta Rider": ("Twality", "Tualatin"),
    "Art Rutkin": ("Twality", "Tualatin"),
    "Bridgeport": ("Hazelbrook", "Tualatin"),
    "Edward Byrom": ("Hazelbrook", "Tualatin"),
    "Charles F. Tigard": ("Fowler", "Tigard"),
    "Deer Creek": ("Twality", "Tualatin"),
    "Durham": ("Twality", "Tigard"),
    "James Templeton": ("Twality", "Tigard"),
    "Mary Woodward": ("Fowler", "Tigard"),
    "Metzger": ("Fowler", "Tigard"),
    "Tualatin": ("Hazelbrook", "Tualatin"),
    "Out of District": ("Out of District", "Out of District"),
}

# Canonical project linkage across 2022-23..2025-26 FLO vintages (keyed by (dev_name_lower, type_raw)).
# Where a project was renamed or split across phases, explicit rules below link them reliably.
PROJECT_KEY_OVERRIDES: dict[tuple[str, str], str] = {
    ("triangle pointe apartments", "MF"): "montage_apartments_mf",
    ("montage apartments", "MF"): "montage_apartments_mf",
    ("tigard grove apartments", "MF"): "the_grove_mf",
    ("the grove", "MF"): "the_grove_mf",
    ("the grove", "SF"): "the_grove_sf",
    ("cross water development cottages", "SF"): "edgewood_cottages_sf",
    ("edgewood cottages", "SF"): "edgewood_cottages_sf",
    ("array apartments", "MF"): "array_apartments_mf",
    ("array apartments (formerly hoodview terrace)", "MF"): "array_apartments_mf",
    ("bull mountain apartments", "MF"): "bull_mountain_apartments_mf",
    ("kingston terrace", "MF"): "kingston_terrace_town_center_mf",
    ("kingston terrace town center", "MF"): "kingston_terrace_town_center_mf",
    ("kingston terrace town center", "SF"): "kingston_terrace_town_center_sf",
    ("kingston terrace", "SF"): "kingston_terrace_concept_sf_mf",
    (
        "kingston terrace- beef bend, central & rural character neighborhoods",
        "SF+MF",
    ): "kingston_terrace_concept_sf_mf",
    (
        "kingston terrace-beef bend, central & rural character neighborhoods",
        "SF+MF",
    ): "kingston_terrace_concept_sf_mf",
    ("river terrace 2.0", "SF+MF"): "river_terrace_2_0_concept_sf_mf",
    ("habitat for humanity", "MF"): "habitat_for_humanity_townhomes",
    ("habitat for humanity", "SF"): "habitat_for_humanity_townhomes",
    ("mission homes nw", "SF"): "sevilla_place_sf",
    ("sevilla place", "SF"): "sevilla_place_sf",
    ("mission homes nw (sevilla place subdivision)", "SF"): "mission_homes_nw_2023_24_dup_sf",
    ("heights at bull mountain", "SF"): "heights_at_bull_mountain_sf",
    ("heights at bull mountain phase 1", "SF"): "heights_at_bull_mountain_phase_1_sf",
    ("heights at bull mountain phase 2", "SF"): "heights_at_bull_mountain_phase_2_sf",
    ("dartmouth crossing apartments", "MF"): "dartmouth_crossing_apartments_ph1_mf",
    ("dartmouth crossing apartments phase 2", "MF"): "dartmouth_crossing_apartments_ph2_mf",
}


def _clean_text(text: str | None) -> str:
    if not text:
        return ""
    cleaned = text.translate(DASH_TRANSLATION)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _parse_int(tok: str | None) -> int | None:
    if not tok:
        return None
    s = _clean_text(tok).replace(",", "")
    if re.fullmatch(r"\d+", s):
        return int(s)
    return None


def _normalize_es_name(raw_name: str) -> str:
    key = _clean_text(raw_name).lower()
    if key in ELEMENTARY_SCHOOL_ALIASES:
        return ELEMENTARY_SCHOOL_ALIASES[key]
    raise ValueError(f"Unrecognized elementary school name in pipeline table: {raw_name!r}")


def _normalize_sgr_housing_type(raw_label: str) -> tuple[str, str, bool]:
    """Return (canonical_housing_type, parent_housing_type, is_aggregate_row)."""
    cleaned = _clean_text(raw_label)
    cleaned_no_fn = re.sub(r"\([a-z0-9]+\)", "", cleaned, flags=re.I).strip()
    low = cleaned_no_fn.lower()

    if low == "single-family":
        return "Single-family", "", True
    if low == "detached":
        return "Detached", "Single-family", False
    if low == "attached":
        return "Attached", "Single-family", False
    if low == "multifamily":
        return "Multifamily", "", True
    if low in {"market-rate", "market rate"}:
        return "Market-rate", "Multifamily", False
    if low == "income-restricted":
        return "Income-restricted", "Multifamily", False
    if "2+ bedroom income-restricted" in low:
        return "2+ bedroom income-restricted", "Multifamily", False
    raise ValueError(f"Unrecognized SGR housing type label: {raw_label!r}")


def _extract_narrative_2plus_br_counts(page_text: str) -> tuple[int | None, int | None]:
    """Extract (2+BR units, students) from FLO page 4 text when published."""
    cleaned = _clean_text(page_text)
    m = re.search(
        r"Assuming that all (\d+) students residing in affordable housing built between "
        r"\d{4} and \d{4} live in the (\d+) units built with two or more bedrooms",
        cleaned,
        flags=re.I,
    )
    if m:
        return int(m.group(2)), int(m.group(1))
    return None, None


def _parse_psu_river_terrace_sgr(psu_dir: Path) -> list[dict[str, Any]]:
    """Parse historical PSU PRC River Terrace SGR assumptions from 2015-16..2021-22 PDFs."""
    rows: list[dict[str, Any]] = []
    for vy, vfy, fname, pno, title in PSU_RIVER_TERRACE_SGR_SPECS:
        pdf_path = psu_dir / fname
        with pdfplumber.open(pdf_path) as pdf:
            txt = _clean_text(pdf.pages[pno - 1].extract_text() or "")

        if vy == "2021-22":
            m_k5 = re.search(r"K-5\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)", txt)
            m_68 = re.search(r"6-8\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)", txt)
            m_912 = re.search(r"9-12\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)", txt)
            m_k12 = re.search(r"K-12\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)", txt)
            if not (m_k5 and m_68 and m_912 and m_k12):
                raise ValueError(f"Could not parse PSU SGR rows in {fname} p.{pno}")
            col_meta = [
                ("Apartments", "Apartments", "Multifamily", False),
                ("Attached Homes", "Attached", "Single-family", False),
                ("Detached Small Lot (<4,000 sq ft)", "Detached Small Lot", "Single-family", False),
                (
                    "Detached Medium or Large Lot (>=4,000 sq ft)",
                    "Detached Medium/Large Lot",
                    "Single-family",
                    False,
                ),
            ]
            for idx, (raw_lbl, norm_lbl, parent_lbl, is_agg) in enumerate(col_meta, start=1):
                k5 = float(m_k5.group(idx))
                g68 = float(m_68.group(idx))
                g912 = float(m_912.group(idx))
                k12 = float(m_k12.group(idx))
                rows.append(
                    {
                        "vintage_year": vy,
                        "vintage_fall_year": vfy,
                        "forecast_author": "PSU Population Research Center",
                        "methodology_scope": "river_terrace_assumption",
                        "housing_period": "buildout_assumption",
                        "housing_type_raw": raw_lbl,
                        "housing_type": norm_lbl,
                        "parent_housing_type": parent_lbl,
                        "is_aggregate_row": is_agg,
                        "housing_units": pd.NA,
                        "students_k5": pd.NA,
                        "students_6_8": pd.NA,
                        "students_9_12": pd.NA,
                        "students_k12": pd.NA,
                        "sgr_k5": k5,
                        "sgr_6_8": g68,
                        "sgr_9_12": g912,
                        "sgr_k12": k12,
                        "sgr_sum_check_diff": round(abs((k5 + g68 + g912) - k12), 6),
                        "rate_vs_ratio_max_diff": np.nan,
                        "narrative_units_noted": pd.NA,
                        "narrative_students_k12": pd.NA,
                        "source_file": fname,
                        "pdf_page": pno,
                        "table_title": title,
                        "notes": (
                            "PSU PRC assumption based on similar developments near River Terrace "
                            "(excludes 55+ South River Terrace in 2018-19..2020-21; 2021-22 uses 4,000 sq ft cutoff)."
                        ),
                    }
                )
        else:
            m_k5 = re.search(r"K-5\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)", txt)
            m_68 = re.search(r"6-8\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)", txt)
            m_912 = re.search(r"9-12\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)", txt)
            m_k12 = re.search(r"K-12\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)", txt)
            if not (m_k5 and m_68 and m_912 and m_k12):
                raise ValueError(f"Could not parse PSU SGR rows in {fname} p.{pno}")
            col_meta = [
                ("Attached", "Attached", "Single-family", False),
                ("Detached Small Lot (<3,600 sq ft)", "Detached Small Lot", "Single-family", False),
                (
                    "Detached Medium or Large Lot (>=3,600 sq ft)",
                    "Detached Medium/Large Lot",
                    "Single-family",
                    False,
                ),
            ]
            for idx, (raw_lbl, norm_lbl, parent_lbl, is_agg) in enumerate(col_meta, start=1):
                k5 = float(m_k5.group(idx))
                g68 = float(m_68.group(idx))
                g912 = float(m_912.group(idx))
                k12 = float(m_k12.group(idx))
                rows.append(
                    {
                        "vintage_year": vy,
                        "vintage_fall_year": vfy,
                        "forecast_author": "PSU Population Research Center",
                        "methodology_scope": "river_terrace_assumption",
                        "housing_period": "buildout_assumption",
                        "housing_type_raw": raw_lbl,
                        "housing_type": norm_lbl,
                        "parent_housing_type": parent_lbl,
                        "is_aggregate_row": is_agg,
                        "housing_units": pd.NA,
                        "students_k5": pd.NA,
                        "students_6_8": pd.NA,
                        "students_9_12": pd.NA,
                        "students_k12": pd.NA,
                        "sgr_k5": k5,
                        "sgr_6_8": g68,
                        "sgr_9_12": g912,
                        "sgr_k12": k12,
                        "sgr_sum_check_diff": round(abs((k5 + g68 + g912) - k12), 6),
                        "rate_vs_ratio_max_diff": np.nan,
                        "narrative_units_noted": pd.NA,
                        "narrative_students_k12": pd.NA,
                        "source_file": fname,
                        "pdf_page": pno,
                        "table_title": title,
                        "notes": (
                            "PSU PRC assumption based on similar recent developments near River Terrace "
                            "(attached rate also applied to any apartments; 3,600 sq ft small/large lot cutoff)."
                        ),
                    }
                )
    return rows


def parse_student_generation_rates(psu_dir: Path = PSU_DIR) -> pd.DataFrame:
    """Parse Figure 5/6 empirical SGR tables across all 4 FLO PDFs plus PSU PRC River Terrace assumptions."""
    records: list[dict[str, Any]] = []

    for spec in FLO_VINTAGE_SPECS:
        pdf_path = psu_dir / spec.source_file
        with pdfplumber.open(pdf_path) as pdf:
            pg = pdf.pages[spec.sgr_page - 1]
            tables = pg.extract_tables()
            if not tables:
                raise ValueError(f"No SGR table extracted from {spec.source_file} p.{spec.sgr_page}")
            tbl = tables[0]
            page_text = _clean_text(pg.extract_text() or "")
            narrative_p4 = ""
            if len(pdf.pages) >= 4:
                narrative_p4 = _clean_text(pdf.pages[3].extract_text() or "")

        m_period = re.search(r"Built\s+(\d{4}-\d{4})", page_text)
        housing_period = m_period.group(1) if m_period else spec.housing_period
        if housing_period != spec.housing_period:
            raise ValueError(
                f"Unexpected housing_period {housing_period!r} in {spec.source_file} "
                f"(expected {spec.housing_period!r})"
            )

        narr_2br_units, narr_2br_students = _extract_narrative_2plus_br_counts(narrative_p4)

        notes_shared = (
            "Attached includes townhomes, cottage clusters, and detached homes on lots <2,750 sq ft. "
            "Multifamily excludes senior housing."
        )
        if spec.vintage_fall_year >= 2024:
            notes_shared += f" Units built in {spec.vintage_fall_year} excluded (incomplete by Oct {spec.vintage_fall_year})."
        elif spec.vintage_fall_year == 2023:
            notes_shared += " Units built in 2023 excluded (incomplete by Oct 2023)."

        for raw_row in tbl:
            cells = [_clean_text(c) for c in raw_row]
            if not cells or not cells[0]:
                continue
            first = cells[0]
            if (
                first.startswith("Housing Type")
                or first.startswith("Summary of")
                or first.startswith("K-12 Students")
                or first.startswith("Notes")
            ):
                continue

            housing_type, parent_type, is_agg = _normalize_sgr_housing_type(first)

            if len(cells) == 5:
                # 2022-23 and 2023-24: rates only
                units = None
                st_k5 = st_68 = st_912 = st_k12 = None
                r_k5, r_68, r_912, r_k12 = (float(cells[i]) for i in range(1, 5))
            elif len(cells) == 10:
                # 2024-25 and 2025-26: counts + rates
                units = _parse_int(cells[1])
                st_k5 = _parse_int(cells[2])
                st_68 = _parse_int(cells[3])
                st_912 = _parse_int(cells[4])
                st_k12 = _parse_int(cells[5])
                r_k5, r_68, r_912, r_k12 = (float(cells[i]) for i in range(6, 10))
            else:
                raise ValueError(f"Unexpected SGR column count ({len(cells)}) in {spec.source_file}: {cells}")

            rate_diff = np.nan
            if units is not None and units > 0 and None not in (st_k5, st_68, st_912, st_k12):
                diffs = [
                    abs(st_k5 / units - r_k5),
                    abs(st_68 / units - r_68),
                    abs(st_912 / units - r_912),
                    abs(st_k12 / units - r_k12),
                ]
                rate_diff = round(float(max(diffs)), 6)
                if rate_diff > 0.006:
                    raise ValueError(
                        f"Arithmetic mismatch in {spec.source_file} {housing_type}: max diff {rate_diff}"
                    )

            row_narr_units: int | Any = pd.NA
            row_narr_students: int | Any = pd.NA
            row_note = notes_shared
            if housing_type == "2+ bedroom income-restricted" and narr_2br_units is not None:
                row_narr_units = narr_2br_units
                row_narr_students = narr_2br_students
                row_note = (
                    f"Narrative p.4 states {narr_2br_students} K-12 income-restricted students across "
                    f"{narr_2br_units} 2+ bedroom units ({narr_2br_students}/{narr_2br_units}="
                    f"{narr_2br_students / narr_2br_units:.3f}). " + notes_shared
                )

            records.append(
                {
                    "vintage_year": spec.vintage_year,
                    "vintage_fall_year": spec.vintage_fall_year,
                    "forecast_author": "FLO Analytics",
                    "methodology_scope": "district_wide_empirical",
                    "housing_period": housing_period,
                    "housing_type_raw": first,
                    "housing_type": housing_type,
                    "parent_housing_type": parent_type,
                    "is_aggregate_row": is_agg,
                    "housing_units": pd.NA if units is None else units,
                    "students_k5": pd.NA if st_k5 is None else st_k5,
                    "students_6_8": pd.NA if st_68 is None else st_68,
                    "students_9_12": pd.NA if st_912 is None else st_912,
                    "students_k12": pd.NA if st_k12 is None else st_k12,
                    "sgr_k5": r_k5,
                    "sgr_6_8": r_68,
                    "sgr_9_12": r_912,
                    "sgr_k12": r_k12,
                    "sgr_sum_check_diff": round(abs((r_k5 + r_68 + r_912) - r_k12), 6),
                    "rate_vs_ratio_max_diff": rate_diff,
                    "narrative_units_noted": row_narr_units,
                    "narrative_students_k12": row_narr_students,
                    "source_file": spec.source_file,
                    "pdf_page": spec.sgr_page,
                    "table_title": spec.sgr_table_title,
                    "notes": row_note,
                }
            )

    records.extend(_parse_psu_river_terrace_sgr(psu_dir))

    df = pd.DataFrame(records)
    for int_col in (
        "housing_units",
        "students_k5",
        "students_6_8",
        "students_9_12",
        "students_k12",
        "narrative_units_noted",
        "narrative_students_k12",
    ):
        df[int_col] = df[int_col].astype("Int64")

    return df.sort_values(["vintage_fall_year", "methodology_scope"], kind="mergesort").reset_index(drop=True)


def _classify_housing_type(
    type_raw: str,
    dev_name: str,
    notes: str,
    is_concept: bool,
) -> str:
    """Normalize housing type into the 6 canonical Task 2 classes."""
    t = _clean_text(type_raw).upper()
    combined = f"{dev_name} {notes}".lower()

    if is_concept or t == "SF+MF":
        return "SF+MF Concept"

    if t == "MF":
        if "affordable" in combined or "income-restricted" in combined or "income restricted" in combined:
            return "MF Income-Restricted"
        return "MF Market-Rate"

    if t == "SF":
        if "cottage cluster" in combined or "cottages" in dev_name.lower() or "cottage homes" in dev_name.lower():
            return "SF Attached"
        has_detached = "detached" in combined or "detatched" in combined
        has_attached_word = any(
            kw in combined for kw in ("rowhome", "rowhouse", "townhome", "townhouse", "sf attached", "cottage style")
        )
        if has_detached and has_attached_word:
            return "SF Mixed"
        if "townhome" in combined or "townhouse" in combined or "rowhome" in combined:
            return "SF Attached"
        return "SF Detached"

    raise ValueError(f"Unrecognized type_raw {type_raw!r} for {dev_name!r}")


def _classify_status_category(status_raw: str, notes: str, is_concept: bool) -> str:
    """Map raw status text to one of the 4 canonical pipeline status categories."""
    s = _clean_text(status_raw).lower()
    n = _clean_text(notes).lower()

    if is_concept or s == "proposed" or "awaiting annexation" in s or "long-range" in s:
        return "long_range_concept"

    # Pre-application items that mention a prior zoning/plan map amendment approval
    if "would be required to approve" in s or "plan map amendment" in s:
        return "pre_application"

    # Under construction / opening / active buildout
    if any(
        kw in s
        for kw in (
            "under construction",
            "nearing completion",
            "completed",
            "opening ",
            "new homes for rent",
            "end of 2024 occupied",
            "site cleared",
        )
    ):
        return "under_construction"

    if s == "site work underway":
        return "under_construction"

    # Approved / platted / permitted (including horizontal site work before vertical home starts)
    if any(
        kw in s
        for kw in (
            "approved",
            "permitted",
            "permitting",
            "permits issued",
            "platted",
            "plat recorded",
            "plat recording",
            "site work permit on hold",
            "construction expected to begin",
            "five lots remain available",
            "planned; site work underway",
        )
    ):
        return "approved_permitted"

    if s == "planned" and "site work permit issued" in n:
        return "approved_permitted"

    # Pre-application / in review / early assistance / early planning
    if any(
        kw in s
        for kw in (
            "pre-application",
            "early assistance",
            "under review",
            "application",
            "neighborhood hearing",
            "pending appeal",
            "land use in review",
            "still being designed",
            "planned",
        )
    ):
        return "pre_application"

    raise ValueError(f"Unclassified status_raw: {status_raw!r}")


def _parse_units_and_notes(
    units_raw: str,
    notes: str,
    status_raw: str,
    units_basis: str,
    is_concept: bool,
) -> tuple[int, int, int, int | None, int | None, str]:
    """Parse units_remaining, units_min, units_max, total_project_units, completed_units_noted, basis."""
    u_clean = _clean_text(units_raw).replace(",", "")
    n_clean = _clean_text(notes)
    s_clean = _clean_text(status_raw)

    # Range entry (e.g. "2,000-2,500" or "3,000-4,500")
    m_range = re.fullmatch(r"(\d+)\s*-\s*(\d+)", u_clean)
    if m_range:
        u_min = int(m_range.group(1))
        u_max = int(m_range.group(2))
        u_rem = (u_min + u_max) // 2
        return u_rem, u_min, u_max, pd.NA, pd.NA, "concept_range"

    val = int(u_clean)
    u_min = val
    u_max = val

    # Note range override (e.g. Metzger Square "15-19 units")
    m_note_range = re.search(r"(\d+)\s*-\s*(\d+)\s*units", n_clean, flags=re.I)
    if m_note_range:
        u_min = int(m_note_range.group(1))
        u_max = int(m_note_range.group(2))

    if is_concept:
        return val, u_min, u_max, val, pd.NA, "concept_minimum" if "minimum" in n_clean.lower() else units_basis

    # Parse explicit completed-and-sold notes (2025-26 Figure 8)
    m_comp = re.search(
        r"(?:About\s+|about\s+)?(two|\d+)\s+of\s+(?:the\s+)?(\d+)\s+total\s+homes",
        n_clean,
        flags=re.I,
    )
    if m_comp:
        word_map = {"two": 2}
        first_tok = m_comp.group(1).lower()
        comp_n = word_map.get(first_tok) or int(first_tok)
        tot_n = int(m_comp.group(2))
        if "remain available" in n_clean.lower():
            # e.g. Durham Heights: "about 12 of the 36 total homes remain available"
            rem_n = comp_n
            completed = tot_n - rem_n
            return val, u_min, u_max, tot_n, completed, "remaining_uncompleted"
        return val, u_min, u_max, tot_n, comp_n, "remaining_uncompleted"

    # 2023-24 Sagert Grove: "five lots remain available in 7-lot subdivision"
    m_sagert = re.search(r"five lots remain available in (\d+)-lot subdivision", s_clean, flags=re.I)
    if m_sagert:
        tot_n = int(m_sagert.group(1))
        return val, u_min, u_max, tot_n, tot_n - val, "remaining_uncompleted"

    if units_basis == "total_at_buildout":
        return val, u_min, u_max, val, pd.NA, "total_at_buildout"

    # 2025-26 numbered projects without explicit completed counts
    return val, u_min, u_max, pd.NA, pd.NA, "remaining_uncompleted"


def _canonical_project_key(dev_name: str, type_raw: str) -> str:
    name_low = _clean_text(dev_name).lower()
    t_clean = _clean_text(type_raw).upper()
    if (name_low, t_clean) in PROJECT_KEY_OVERRIDES:
        return PROJECT_KEY_OVERRIDES[(name_low, t_clean)]
    slug = re.sub(r"[^a-z0-9]+", "_", name_low).strip("_")
    t_slug = re.sub(r"[^a-z0-9]+", "_", t_clean.lower()).strip("_")
    return f"{slug}_{t_slug}"


def _extract_closure_cross_check_context(closure_pdf: Path) -> dict[str, str]:
    """Read ClosureBoundaryReport11526.pdf growth/pipeline claims for cross-check notes."""
    if not closure_pdf.exists():
        return {}
    with pdfplumber.open(closure_pdf) as pdf:
        p20 = _clean_text(pdf.pages[19].extract_text() or "")
        p21 = _clean_text(pdf.pages[20].extract_text() or "")
        p24 = _clean_text(pdf.pages[23].extract_text() or "")
        p35 = _clean_text(pdf.pages[34].extract_text() or "")
        p43 = _clean_text(pdf.pages[42].extract_text() or "")
        p52 = _clean_text(pdf.pages[51].extract_text() or "")

    notes: dict[str, str] = {}
    if "no growth expected" in p20.lower() and "do not estimate student growth in the are" in p52.lower():
        notes["Alberta Rider"] = (
            "ClosureBoundaryReport11526.pdf pp.20,52 claims 'No growth expected' in ARE; "
            "however FLO Dec 2025 Fig. 8 lists 167 active pipeline units inside current ARE boundaries "
            "(later split 34.4% Art Rutkin / 65.6% Deer Creek upon closure)."
        )
    if "kingston terrace" in p20.lower() and "77 students" in p24.lower():
        notes["Deer Creek"] = (
            "ClosureBoundaryReport11526.pdf pp.20,24,35 identifies Deer Creek as primary growth school "
            "(Kingston Terrace) and shifts 77 Deer Creek students to Tualatin ES in 2028-29 to preserve capacity."
        )
    if "river terrace 2.0" in p35.lower() and "43" in str(43):
        notes["Art Rutkin"] = (
            "ClosureBoundaryReport11526.pdf pp.35,43 highlights Art Rutkin growth from River Terrace & River Terrace 2.0 "
            "(though FLO Dec 2025 p.8 notes River Terrace 2.0 is NOT yet factored into 10-yr forecast numbers) "
            "and notes post-2016 bond River Terrace delays / 50+ & MF shifts."
        )
    if "moved more slowly than projected" in p43.lower():
        notes["River Terrace Concept"] = (
            "ClosureBoundaryReport11526.pdf p.43 notes 2016 bond River Terrace >600-student forecast lagged due to "
            "builder changes, age-restricted 50+ conversions, and MF shifts."
        )
    return notes


def parse_housing_pipeline_projects(
    psu_dir: Path = PSU_DIR,
    closure_pdf: Path = CLOSURE_REPORT_PATH,
) -> pd.DataFrame:
    """Parse Figure 7/8 residential development tables across all 4 FLO PDFs."""
    closure_notes = _extract_closure_cross_check_context(closure_pdf)
    records: list[dict[str, Any]] = []

    for spec in FLO_VINTAGE_SPECS:
        pdf_path = psu_dir / spec.source_file
        with pdfplumber.open(pdf_path) as pdf:
            for pno in spec.pipeline_pages:
                tables = pdf.pages[pno - 1].extract_tables()
                if not tables:
                    raise ValueError(f"No pipeline table on {spec.source_file} p.{pno}")
                tbl = tables[0]
                for raw_row in tbl[1:]:
                    cells = [_clean_text(c) for c in raw_row]
                    if not cells or not cells[0]:
                        continue
                    if cells[0].startswith("Note") or cells[0].startswith("Sources"):
                        continue

                    if spec.vintage_fall_year == 2025:
                        if len(cells) != 11:
                            raise ValueError(f"Expected 11 cols in 2025-26 table, got {len(cells)}: {cells}")
                        (
                            map_id,
                            jurisdiction,
                            dev_name,
                            type_raw,
                            units_raw,
                            status_raw,
                            address,
                            es_raw,
                            ms_raw,
                            hs_raw,
                            notes,
                        ) = cells
                        source_attr = "Durham, King City, Tigard, and Tualatin city planners and websites"
                    else:
                        if len(cells) not in (10, 11):
                            raise ValueError(f"Expected 10-11 cols in {spec.vintage_year}, got {len(cells)}: {cells}")
                        map_id = cells[0]
                        jurisdiction = cells[1]
                        source_attr = cells[2]
                        dev_name = cells[3]
                        type_raw = cells[4]
                        units_raw = cells[5]
                        status_raw = cells[6]
                        address = cells[7]
                        es_raw = cells[8]
                        notes = cells[9]
                        ms_raw = ""
                        hs_raw = ""

                    is_concept = (
                        map_id == "(b)"
                        or "(a)" in map_id
                        or (spec.vintage_year == "2022-23" and dev_name.lower() == "kingston terrace")
                    )

                    es_norm = _normalize_es_name(es_raw)
                    if ms_raw and hs_raw:
                        ms_norm = ms_raw
                        hs_norm = hs_raw
                    else:
                        default_ms, default_hs = DEFAULT_FEEDER_BY_ES[es_norm]
                        if es_norm == "Deer Creek" and jurisdiction.lower() == "tualatin":
                            ms_norm, hs_norm = "Hazelbrook", "Tualatin"
                        else:
                            ms_norm, hs_norm = default_ms, default_hs

                    housing_type = _classify_housing_type(type_raw, dev_name, notes, is_concept)
                    status_cat = _classify_status_category(status_raw, notes, is_concept)
                    u_rem, u_min, u_max, tot_u, comp_u, u_basis = _parse_units_and_notes(
                        units_raw, notes, status_raw, spec.units_column_basis, is_concept
                    )

                    if spec.vintage_year == "2023-24" and dev_name == "Sears Redevelopment":
                        notes = (
                            (notes + " | " if notes else "")
                            + "Printed as 'Out of District' in 2023-24 PDF; assigned to Metzger ES in 2022-23, 2024-25, and 2025-26."
                        )

                    cc_note = ""
                    if es_norm in closure_notes:
                        cc_note = closure_notes[es_norm]
                    elif "river terrace" in dev_name.lower() and "River Terrace Concept" in closure_notes:
                        cc_note = closure_notes["River Terrace Concept"]

                    records.append(
                        {
                            "vintage_year": spec.vintage_year,
                            "vintage_fall_year": spec.vintage_fall_year,
                            "map_id": map_id,
                            "project_key": _canonical_project_key(dev_name, type_raw),
                            "jurisdiction": jurisdiction,
                            "development_name": dev_name,
                            "type_raw": type_raw,
                            "housing_type": housing_type,
                            "units_raw": units_raw,
                            "units_remaining": u_rem,
                            "units_min": u_min,
                            "units_max": u_max,
                            "total_project_units": tot_u,
                            "completed_units_noted": comp_u,
                            "units_basis": u_basis,
                            "status_raw": status_raw,
                            "status_category": status_cat,
                            "canonical_school_name": es_norm,
                            "middle_school": ms_norm,
                            "high_school": hs_norm,
                            "address": address,
                            "notes": notes,
                            "closure_cross_check_note": cc_note,
                            "is_concept_only": bool(is_concept),
                            "source_attribution": source_attr,
                            "source_file": spec.source_file,
                            "pdf_page": pno,
                            "table_title": spec.pipeline_table_title,
                        }
                    )

    df = pd.DataFrame(records)
    # Propagate explicit SF Mixed classification across all vintages of the same project
    # (e.g. 2022-23/2023-24 note '117 detached and 118 rowhome lots' where 2024-25/2025-26 omitted lot mix).
    mixed_keys = set(df.loc[df["housing_type"] == "SF Mixed", "project_key"])
    sf_mask = (df["type_raw"] == "SF") & (df["project_key"].isin(mixed_keys))
    df.loc[sf_mask, "housing_type"] = "SF Mixed"

    for col in ("units_remaining", "units_min", "units_max", "total_project_units", "completed_units_noted"):
        df[col] = df[col].astype("Int64")
    return df.reset_index(drop=True)


def _broad_housing_group(housing_type: str) -> str:
    if housing_type.startswith("SF "):
        return "SF"
    if housing_type.startswith("MF "):
        return "MF"
    return "SF+MF Concept"


def build_flo_realization_audit(projects_df: pd.DataFrame) -> pd.DataFrame:
    """Track recurring developments across 2022-23..2025-26 and compute empirical absorption rates."""
    work = projects_df.copy()

    # For audit continuity, unify Heights at Bull Mountain Phase 1 + Phase 2 under parent key
    heights_mask = work["project_key"].isin(
        {
            "heights_at_bull_mountain_sf",
            "heights_at_bull_mountain_phase_1_sf",
            "heights_at_bull_mountain_phase_2_sf",
        }
    )
    work.loc[heights_mask, "audit_project_key"] = "heights_at_bull_mountain_sf"
    work.loc[~heights_mask, "audit_project_key"] = work.loc[~heights_mask, "project_key"]

    vintages_order = ["2022-23", "2023-24", "2024-25", "2025-26"]
    vy_to_year = {"2022-23": 2022, "2023-24": 2023, "2024-25": 2024, "2025-26": 2025}

    trajectory_rows: list[dict[str, Any]] = []
    for pkey, grp in work.groupby("audit_project_key", sort=True):
        grp_sorted = grp.sort_values("vintage_fall_year")
        by_vy: dict[str, pd.Series | dict[str, Any]] = {}
        for vy, sub in grp_sorted.groupby("vintage_year"):
            if len(sub) == 1:
                by_vy[vy] = sub.iloc[0]
            else:
                # Aggregate Phase 1 + Phase 2 in 2024-25
                by_vy[vy] = {
                    "development_name": "Heights at Bull Mountain (Phases 1 & 2)",
                    "jurisdiction": sub.iloc[0]["jurisdiction"],
                    "canonical_school_name": sub.iloc[0]["canonical_school_name"],
                    "housing_type": sub.iloc[0]["housing_type"],
                    "units_remaining": int(sub["units_remaining"].sum()),
                    "total_project_units": int(sub["total_project_units"].sum()),
                    "completed_units_noted": pd.NA,
                    "status_category": "under_construction",
                    "status_raw": "; ".join(sub["status_raw"].tolist()),
                    "address": "; ".join(sub["address"].unique().tolist()),
                    "is_concept_only": bool(sub["is_concept_only"].any()),
                }

        present_vys = [vy for vy in vintages_order if vy in by_vy]
        first_vy = present_vys[0]
        last_vy = present_vys[-1]
        first_rec = by_vy[first_vy]
        last_rec = by_vy[last_vy]

        is_concept = bool(last_rec["is_concept_only"])
        dev_name = str(last_rec["development_name"])
        if pkey == "heights_at_bull_mountain_sf":
            dev_name = "Heights at Bull Mountain (Combined Ph 1 & 2)"

        # Baseline total units
        if pkey == "ponderosa_pines_sf":
            # 2023-24/2024-25 notes: "Existing house on 1 lot yielding 11 new units"; 2025-26: "Two of the 11 total homes..."
            initial_units = 11
        elif pkey == "south_river_terrace_mf":
            # Revised from 108 (2022-23/2023-24) to 118 (2024-25/2025-26)
            initial_units = 118
        elif pkey == "kingston_terrace_town_center_mf":
            # 2022-23 (1,222) and 2023-24 (1,000) were pre-annexation Town Center totals before splitting into 400 MF + 786 SF
            initial_units = 400
            audit_note_parts.append(
                "Pre-annexation 2022-23 (1,222) and 2023-24 (1,000) MF estimates split into 400 MF + 786 SF in 2024-25."
            )
        elif pkey == "the_grove_mf":
            initial_units = int(last_rec["units_remaining"])  # expanded 440 -> 565 while in pre-application
        elif pd.notna(last_rec["total_project_units"]):
            initial_units = int(last_rec["total_project_units"])
        else:
            initial_units = int(first_rec["units_remaining"])

        statuses = [str(by_vy[vy]["status_category"]) if vy in by_vy else "" for vy in vintages_order]
        units_seq = [int(by_vy[vy]["units_remaining"]) if vy in by_vy else None for vy in vintages_order]

        last_status = str(last_rec["status_category"])
        first_status = str(first_rec["status_category"])
        present_2025 = "2025-26" in by_vy

        # Determine realization outcome, observed completed units, and years at risk
        audit_note_parts: list[str] = []
        if pkey == "mission_homes_nw_2023_24_dup_sf":
            outcome = "duplicate_entry_removed"
            obs_completed = 0
            latest_rem: int | Any = pd.NA
            years_at_risk = np.nan
            audit_note_parts.append(
                "2023-24 Washington County filing (Ti-29) duplicated Tigard City filing Ti-20 Sevilla Place; removed in 2024-25."
            )
        elif is_concept:
            outcome = "concept_pipeline"
            obs_completed = 0
            latest_rem = int(last_rec["units_remaining"])
            years_at_risk = float(vy_to_year[last_vy] - vy_to_year[first_vy])
            audit_note_parts.append("Long-range unannexed/concept plan; excluded from active completion absorption.")
        elif present_2025 and first_vy == "2025-26":
            outcome = "new_in_2025_26"
            obs_completed = 0
            latest_rem = int(last_rec["units_remaining"])
            years_at_risk = 0.0
            audit_note_parts.append("Newly added in 2025-26 pipeline; 0 years observed follow-up.")
        elif present_2025:
            latest_rem = int(last_rec["units_remaining"])
            years_at_risk = float(2025 - vy_to_year[first_vy])
            if pkey == "heights_at_bull_mountain_sf":
                obs_completed = 63 - 33
                outcome = "partial_drawdown_active"
                audit_note_parts.append("Phase 1 (30 units) completed by Oct 2025; Phase 2 (33 units) under construction.")
            elif pd.notna(last_rec["completed_units_noted"]):
                obs_completed = int(last_rec["completed_units_noted"])
                outcome = "partial_drawdown_active" if obs_completed > 0 else "active_zero_completions"
                audit_note_parts.append(f"Explicitly noted {obs_completed} of {initial_units} units completed and sold.")
            else:
                obs_completed = 0
                if first_status in {"pre_application", "approved_permitted", "long_range_concept"} and last_status == first_status:
                    outcome = "stalled_or_no_completions"
                else:
                    outcome = "active_zero_completions"
                if "some occupied" in str(last_rec["status_raw"]).lower():
                    audit_note_parts.append("Status notes 'New homes for rent; some occupied', exact unit count unstated.")
        else:
            # Disappeared prior to 2025-26
            last_yr = vy_to_year[last_vy]
            exit_yr = last_yr + 1
            years_at_risk = float(exit_yr - vy_to_year[first_vy])
            last_raw_low = str(last_rec["status_raw"]).lower()
            is_tu_or_wc_2023_drop = (
                last_vy == "2023-24"
                and str(last_rec["jurisdiction"]) in {"Tualatin", "Washington County"}
                and last_status != "under_construction"
            )
            if last_status == "under_construction" or "homes permitted" in last_raw_low or "first sfd permits" in last_raw_low:
                outcome = "completed_and_exited"
                obs_completed = initial_units
                latest_rem = 0
                audit_note_parts.append(
                    f"Completed and exited pipeline after {last_vy} ({last_rec['status_raw']})."
                )
            elif pd.notna(last_rec["completed_units_noted"]):
                obs_completed = int(last_rec["completed_units_noted"])
                outcome = "partial_drawdown_exited" if obs_completed > 0 else "dropped_or_unreported"
                latest_rem = pd.NA
                audit_note_parts.append(
                    f"Partial completion noted ({obs_completed} of {initial_units}) prior to exiting after {last_vy}."
                )
            elif is_tu_or_wc_2023_drop:
                outcome = "dropped_or_unreported"
                obs_completed = 0
                latest_rem = pd.NA
                audit_note_parts.append(
                    "Tualatin/WashCo project omitted in 2024-25 report (not under construction in 2023-24); "
                    "excluded from completed count."
                )
            elif last_status == "approved_permitted" and initial_units <= 25:
                outcome = "exited_approved_unverified"
                obs_completed = 0
                latest_rem = pd.NA
                audit_note_parts.append(
                    f"Small approved/platted project ({last_rec['status_raw']}) exited after {last_vy}; "
                    "treated conservatively as 0 verified completions."
                )
            else:
                outcome = "dropped_or_unreported"
                obs_completed = 0
                latest_rem = pd.NA
                audit_note_parts.append(
                    f"Exited from {last_status} ({last_rec['status_raw']}) after {last_vy} without construction record."
                )

        if years_at_risk is not None and not np.isnan(years_at_risk) and years_at_risk > 0 and obs_completed is not None:
            abs_units_yr = round(float(obs_completed) / years_at_risk, 3)
            abs_pct_yr = round(100.0 * float(obs_completed) / (initial_units * years_at_risk), 3) if initial_units > 0 else np.nan
        else:
            abs_units_yr = np.nan
            abs_pct_yr = np.nan

        def _yoy_str(u0: int | None, u1: int | None, vy0: str, vy1: str) -> str:
            if u0 is not None and u1 is not None:
                return f"{u1 - u0:+d} ({vy0}->{vy1})"
            if u0 is not None and u1 is None:
                return f"exited_after_{vy0}"
            if u0 is None and u1 is not None:
                return f"entered_{vy1}"
            return ""

        non_empty_statuses = [f"{vy}:{st}" for vy, st in zip(vintages_order, statuses) if st]
        status_path = " -> ".join(non_empty_statuses)

        # Explicit accounting of why 2024-25 -> 2025-26 drawdown happened
        if present_2025 and obs_completed > 0 and units_seq[2] is not None and units_seq[3] is not None:
            audit_note_parts.append(
                f"2024-25->2025-26 reported units dropped {units_seq[2]}->{units_seq[3]} (-{units_seq[2]-units_seq[3]}) "
                "when FLO switched from Total Units to remaining Units(a)."
            )

        trajectory_rows.append(
            {
                "record_type": "project_trajectory",
                "project_key": pkey,
                "development_name": dev_name,
                "jurisdiction": str(last_rec["jurisdiction"]),
                "canonical_school_name_first": str(first_rec["canonical_school_name"]),
                "canonical_school_name_latest": str(last_rec["canonical_school_name"]),
                "housing_type_latest": str(last_rec["housing_type"]),
                "housing_group": _broad_housing_group(str(last_rec["housing_type"])),
                "initial_status_category": first_status,
                "latest_status_category": last_status,
                "is_concept_only": is_concept,
                "vintage_first_seen": first_vy,
                "vintage_last_seen": last_vy,
                "n_vintages_seen": len(present_vys),
                "present_in_latest_2025_26": present_2025,
                "status_2022_23": statuses[0],
                "status_2023_24": statuses[1],
                "status_2024_25": statuses[2],
                "status_2025_26": statuses[3],
                "units_2022_23": pd.NA if units_seq[0] is None else units_seq[0],
                "units_2023_24": pd.NA if units_seq[1] is None else units_seq[1],
                "units_2024_25": pd.NA if units_seq[2] is None else units_seq[2],
                "units_2025_26": pd.NA if units_seq[3] is None else units_seq[3],
                "initial_units_baseline": initial_units,
                "latest_units_remaining": latest_rem,
                "observed_completed_units": obs_completed,
                "observed_years_at_risk": years_at_risk,
                "annual_absorption_units_per_yr": abs_units_yr,
                "annual_absorption_pct_per_yr": abs_pct_yr,
                "yoy_drawdown_2022_to_2023": _yoy_str(units_seq[0], units_seq[1], "2022-23", "2023-24"),
                "yoy_drawdown_2023_to_2024": _yoy_str(units_seq[1], units_seq[2], "2023-24", "2024-25"),
                "yoy_drawdown_2024_to_2025": _yoy_str(units_seq[2], units_seq[3], "2024-25", "2025-26"),
                "status_transition_path": status_path,
                "realization_outcome": outcome,
                "n_projects": 1,
                "pct_completed_any": 100.0 if obs_completed > 0 else 0.0,
                "pct_advanced_or_completed": np.nan,
                "pct_stalled_or_dropped": np.nan,
                "audit_notes": " ".join(audit_note_parts).strip(),
            }
        )

    traj_df = pd.DataFrame(trajectory_rows)

    # Build empirical absorption & transition summary rows for @v2-modeler
    # Filter to non-concept, non-duplicate projects observed >= 1 year (i.e. entered in 2022-23, 2023-24, or 2024-25)
    elig = traj_df[
        (~traj_df["is_concept_only"])
        & (traj_df["realization_outcome"] != "duplicate_entry_removed")
        & (traj_df["observed_years_at_risk"] >= 1.0)
    ].copy()

    status_rank = {
        "long_range_concept": 0,
        "pre_application": 1,
        "approved_permitted": 2,
        "under_construction": 3,
    }
    elig["advanced_or_completed"] = elig.apply(
        lambda r: (
            r["observed_completed_units"] > 0
            or status_rank.get(r["latest_status_category"], 0) > status_rank.get(r["initial_status_category"], 0)
        ),
        axis=1,
    )

    summary_rows: list[dict[str, Any]] = []
    group_defs: list[tuple[str, pd.DataFrame, str, str]] = []

    # 1. By (housing_group, initial_status_category)
    for (hg, st), sub in elig.groupby(["housing_group", "initial_status_category"], sort=True):
        group_defs.append((f"summary_{hg.lower()}_{st}", sub, hg, st))

    # 2. By broad housing_group (all active statuses combined)
    for hg, sub in elig.groupby("housing_group", sort=True):
        group_defs.append((f"summary_{hg.lower()}_all_statuses", sub, hg, "ALL_ACTIVE"))

    # 3. By initial_status_category (all housing types combined)
    for st, sub in elig.groupby("initial_status_category", sort=True):
        group_defs.append((f"summary_all_types_{st}", sub, "ALL_ACTIVE", st))

    # 4. By detailed housing_type_latest (all statuses combined)
    for ht, sub in elig.groupby("housing_type_latest", sort=True):
        slug = re.sub(r"[^a-z0-9]+", "_", ht.lower()).strip("_")
        group_defs.append((f"summary_detail_{slug}", sub, ht, "ALL_ACTIVE"))

    # 5. Overall district active pipeline cohort (with & without long_range_concept)
    elig_ex_lr = elig[elig["initial_status_category"] != "long_range_concept"]
    group_defs.append(("summary_overall_active_pipeline_ex_long_range", elig_ex_lr, "ALL_ACTIVE_EX_LR", "ALL_ACTIVE_EX_LR"))
    group_defs.append(("summary_overall_active_pipeline", elig, "ALL_ACTIVE", "ALL_ACTIVE"))

    # 6. Verified 3-year partial-drawdown cohort (exact completed-and-sold counts tracked 2022-23 -> 2025-26)
    drawdown_3yr = elig[
        (elig["realization_outcome"] == "partial_drawdown_active")
        & (elig["observed_years_at_risk"] == 3.0)
    ]
    if not drawdown_3yr.empty:
        group_defs.append(("summary_verified_3yr_drawdown_cohort", drawdown_3yr, "ALL_3YR_DRAWDOWN", "3YR_PARTIAL_DRAWDOWN"))
        for hg, sub in drawdown_3yr.groupby("housing_group", sort=True):
            group_defs.append((f"summary_verified_3yr_drawdown_{hg.lower()}", sub, hg, "3YR_PARTIAL_DRAWDOWN"))

    for key_id, sub, hg_lbl, st_lbl in group_defs:
        tot_baseline_u = int(sub["initial_units_baseline"].sum())
        tot_completed_u = int(sub["observed_completed_units"].sum())
        unit_years = float((sub["initial_units_baseline"] * sub["observed_years_at_risk"]).sum())
        weighted_pct_yr = round(100.0 * tot_completed_u / unit_years, 3) if unit_years > 0 else np.nan
        total_proj_years = float(sub["observed_years_at_risk"].sum())
        weighted_units_yr = round(tot_completed_u / total_proj_years, 3) if total_proj_years > 0 else np.nan
        n_proj = int(len(sub))
        pct_comp_any = round(100.0 * float((sub["observed_completed_units"] > 0).mean()), 2)
        pct_adv = round(100.0 * float(sub["advanced_or_completed"].mean()), 2)
        pct_stall = round(100.0 - pct_adv, 2)

        summary_rows.append(
            {
                "record_type": "absorption_summary",
                "project_key": key_id,
                "development_name": f"Summary: {hg_lbl} | Initial Status: {st_lbl}",
                "jurisdiction": "District-wide",
                "canonical_school_name_first": "All",
                "canonical_school_name_latest": "All",
                "housing_type_latest": hg_lbl,
                "housing_group": hg_lbl,
                "initial_status_category": st_lbl,
                "latest_status_category": "SUMMARY",
                "is_concept_only": False,
                "vintage_first_seen": "2022-23..2024-25",
                "vintage_last_seen": "2025-26",
                "n_vintages_seen": 4,
                "present_in_latest_2025_26": True,
                "status_2022_23": "",
                "status_2023_24": "",
                "status_2024_25": "",
                "status_2025_26": "",
                "units_2022_23": pd.NA,
                "units_2023_24": pd.NA,
                "units_2024_25": pd.NA,
                "units_2025_26": pd.NA,
                "initial_units_baseline": tot_baseline_u,
                "latest_units_remaining": int(sub["latest_units_remaining"].fillna(0).sum()),
                "observed_completed_units": tot_completed_u,
                "observed_years_at_risk": round(float(sub["observed_years_at_risk"].mean()), 3),
                "annual_absorption_units_per_yr": weighted_units_yr,
                "annual_absorption_pct_per_yr": weighted_pct_yr,
                "yoy_drawdown_2022_to_2023": "",
                "yoy_drawdown_2023_to_2024": "",
                "yoy_drawdown_2024_to_2025": "",
                "status_transition_path": "",
                "realization_outcome": "absorption_summary",
                "n_projects": n_proj,
                "pct_completed_any": pct_comp_any,
                "pct_advanced_or_completed": pct_adv,
                "pct_stalled_or_dropped": pct_stall,
                "audit_notes": (
                    f"n={n_proj} projects, {tot_completed_u}/{tot_baseline_u} units realized across "
                    f"{unit_years:.0f} unit-years -> {weighted_pct_yr:.2f}%/yr empirical absorption; "
                    f"{pct_adv:.1f}% advanced or completed, {pct_stall:.1f}% stalled/dropped."
                ),
            }
        )

    out_df = pd.concat([traj_df, pd.DataFrame(summary_rows)], ignore_index=True)
    for col in (
        "units_2022_23",
        "units_2023_24",
        "units_2024_25",
        "units_2025_26",
        "initial_units_baseline",
        "latest_units_remaining",
        "observed_completed_units",
    ):
        out_df[col] = out_df[col].astype("Int64")
    return out_df


def run_all(
    psu_dir: Path = PSU_DIR,
    closure_pdf: Path = CLOSURE_REPORT_PATH,
    processed_dir: Path = PROCESSED_DIR,
) -> dict[str, pd.DataFrame]:
    """Run all housing pipeline extraction and audit tasks and write parquet + csv artifacts."""
    processed_dir.mkdir(parents=True, exist_ok=True)

    sgr_df = parse_student_generation_rates(psu_dir=psu_dir)
    projects_df = parse_housing_pipeline_projects(psu_dir=psu_dir, closure_pdf=closure_pdf)
    audit_df = build_flo_realization_audit(projects_df)

    outputs = {
        "student_generation_rates": sgr_df,
        "housing_pipeline_projects": projects_df,
        "flo_pipeline_realization_audit": audit_df,
    }
    for stem, df in outputs.items():
        df.to_parquet(processed_dir / f"{stem}.parquet", index=False)
        df.to_csv(processed_dir / f"{stem}.csv", index=False)

    return outputs


if __name__ == "__main__":
    results = run_all()
    for name, df in results.items():
        print(f"{name}: {df.shape[0]} rows x {df.shape[1]} cols")
