"""Parser and structured extractor for TTSD closure, capacity, and preliminary enrollment reports.

Parses:
- data/raw/ttsd/ClosureBoundaryReport11526.pdf
- data/raw/ttsd/ttsd_2024_Long_Range_Facility_Plan.pdf
- data/raw/ttsd/ttsd_2024_Educational_Adequacy_Report.pdf
- data/raw/ttsd/ttsd_Community_Boundary_Update_FAQ.pdf
- data/raw/ttsd/ttsd_Art_Rutkin_Elementary_Profile.pdf
- data/raw/psu_forecasts/ttsd_Enrollment_Forecast_2026-2027_to_2035-2036.pdf (read-only cross-check)

Outputs (under data/processed/):
- prelim_2026_27_enrollment.{parquet,csv}
- school_capacities.{parquet,csv}
- closure_proposal_mapping.{parquet,csv}
- closure_report_claims.json
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd
import pdfplumber
import pypdf

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, PROCESSED_DIR, RAW_DIR

CLOSURE_REPORT_PATH = RAW_DIR / "ttsd" / "ClosureBoundaryReport11526.pdf"
LRFP_2024_PATH = RAW_DIR / "ttsd" / "ttsd_2024_Long_Range_Facility_Plan.pdf"
ED_ADEQUACY_2024_PATH = RAW_DIR / "ttsd" / "ttsd_2024_Educational_Adequacy_Report.pdf"
FAQ_PDF_PATH = RAW_DIR / "ttsd" / "ttsd_Community_Boundary_Update_FAQ.pdf"
ART_RUTKIN_PROFILE_PATH = RAW_DIR / "ttsd" / "ttsd_Art_Rutkin_Elementary_Profile.pdf"
FORECAST_2026_27_PATH = (
    RAW_DIR / "psu_forecasts" / "ttsd_Enrollment_Forecast_2026-2027_to_2035-2036.pdf"
)

SCHOOL_NAME_ALIASES: dict[str, str] = {
    "alberta rider": "Alberta Rider",
    "alberta rider es": "Alberta Rider",
    "alberta rider elementary": "Alberta Rider",
    "alberta rider elementary school": "Alberta Rider",
    "albert rider": "Alberta Rider",
    "are": "Alberta Rider",
    "art rutkin": "Art Rutkin",
    "art rutkin es": "Art Rutkin",
    "art rutkin elementary": "Art Rutkin",
    "art rutkin elementary school": "Art Rutkin",
    "rutkin": "Art Rutkin",
    "bridgeport": "Bridgeport",
    "bridgeport es": "Bridgeport",
    "bridgeport elementary": "Bridgeport",
    "bridgeport elementary school": "Bridgeport",
    "byrom": "Edward Byrom",
    "byrom es": "Edward Byrom",
    "edward byrom": "Edward Byrom",
    "edward byrom elementary": "Edward Byrom",
    "edward byrom elementary school": "Edward Byrom",
    "charles f. tigard": "Charles F. Tigard",
    "charles f tigard": "Charles F. Tigard",
    "c.f. tigard": "Charles F. Tigard",
    "c.f.tigard": "Charles F. Tigard",
    "c.f. tigard es": "Charles F. Tigard",
    "c.f.tigard es": "Charles F. Tigard",
    "cf tigard": "Charles F. Tigard",
    "cft": "Charles F. Tigard",
    "deer creek": "Deer Creek",
    "deer creek es": "Deer Creek",
    "deer creek elementary": "Deer Creek",
    "deer creek elementary school": "Deer Creek",
    "durham": "Durham",
    "durham es": "Durham",
    "durham elementary": "Durham",
    "durham elementary school": "Durham",
    "mary woodward": "Mary Woodward",
    "mary woodward es": "Mary Woodward",
    "woodward": "Mary Woodward",
    "mary woodward elementary": "Mary Woodward",
    "metzger": "Metzger",
    "metzger es": "Metzger",
    "metzger elementary": "Metzger",
    "metzger elementary school": "Metzger",
    "templeton": "James Templeton",
    "templeton es": "James Templeton",
    "james templeton": "James Templeton",
    "james templeton elementary": "James Templeton",
    "tualatin": "Tualatin",
    "tualatin es": "Tualatin",
    "tualatin elementary": "Tualatin",
    "tualatin elementary school": "Tualatin",
}

ED_ADEQUACY_PROFILE_PAGES: dict[str, tuple[int, int]] = {
    "Alberta Rider": (25, 27),
    "Art Rutkin": (31, 33),
    "Bridgeport": (35, 37),
    "Edward Byrom": (41, 43),
    "Charles F. Tigard": (47, 49),
    "Deer Creek": (53, 55),
    "Durham": (59, 61),
    "Mary Woodward": (65, 67),
    "Metzger": (71, 73),
    "James Templeton": (79, 81),
    "Tualatin": (85, 87),
}

# Embedded raster chart data on ClosureBoundaryReport11526.pdf pp. 5, 6, 36-38
# (verified visually against the extracted PNGs; not present as PDF text objects).
CHART_IMAGE_METRICS: dict[str, Any] = {
    "p05_washco_births": {
        "pdf_page": 5,
        "report_page": 3,
        "title": "Washington County Birth Rates (Total Live Births, OHA)",
        "values": {
            "2017": "~6.7k",
            "2018": "~6.4k",
            "2019": "~6.2k",
            "2020": "~5.85k",
            "2021": "~5.9k",
            "2022": "~5.8k",
            "2023": "~5.75k",
            "2024": "~5.7k",
            "2025 (Est.)": "~5.65k",
            "2026 (Est.)": "~5.6k",
        },
    },
    "p06_enrollment_change_bar": {
        "pdf_page": 6,
        "report_page": 4,
        "title": "Enrollment Change: 2017-18 vs. 2026-27",
        "2017-18": {"Elementary": 5635, "Middle": 2837, "High": 4080, "Overall": 12552},
        "2026-27": {"Elementary": 4343, "Middle": 2525, "High": 3579, "Overall": 10447},
    },
}

# Neighborhood descriptions directly observed from Maps A-G (PDF pp. 28-34 and thumbnails pp. 23-25).
MAP_NEIGHBORHOOD_DETAILS: dict[tuple[int, str], str] = {
    (1, "Charles F. Tigard"): (
        "Entire non-TWI English-strand attendance area of Metzger Elementary (Map A, tan-shaded Metzger "
        "boundary north/northeast of Tigard St / Tiedeman Ave / Hwy 217) reassigned to Charles F. Tigard "
        "Elementary as Metzger converts to a TWI-only school."
    ),
    (2, "Mary Woodward"): (
        "Western edge of C.F. Tigard boundary (Map B, pink-shaded zone east of SW 121st Ave / Walnut St "
        "and north of SW Gaarde St, including SW 114th-121st Ave, Fonner St, Carmen St, Marion St, "
        "and James Rd area) absorbed into Mary Woodward Elementary."
    ),
    (3, "Art Rutkin"): (
        "Western portion of Alberta Rider boundary (Map C, light blue-grey): west of roughly "
        "SW 133rd Ave / SW Ashley Dr / SW Peach Tree Ln corridor south of SW Bull Mountain Rd, "
        "including SW Peachtree Dr, SW Scarlett Dr, SW Rhett Ct, SW 137th-148th Ave, SW Chardonnay Ave, "
        "SW Pinot Ct, and SW Cabernet Dr."
    ),
    (4, "Deer Creek"): (
        "Eastern portion of Alberta Rider boundary (Map C, medium blue): east of roughly "
        "SW 133rd Ave / SW Ashley Dr corridor between SW Bull Mountain Rd and SW Beef Bend Rd "
        "extending to SW Pacific Hwy 99W, including the Alberta Rider campus on SW 132nd Terrace, "
        "SW Andrews Ln, SW Winterview Dr, SW Crown Dr, SW Royalty Pkwy, SW 121st-125th Ave, "
        "SW Imperial Ave, and SW Queen Elizabeth Ave."
    ),
    (5, "Hazelbrook Middle School"): (
        "Southern Deer Creek Elementary area (Map D, pink-shaded zone south of SW Beef Bend Rd / "
        "Tualatin River corridor down to Tualatin Rd, including Roy Rogers Rd / Elsner Rd / River Ln / "
        "Fischer Rd south areas and Kingston Terrace south portion) reassigned from Twality MS to Hazelbrook MS."
    ),
    (6, "Tualatin"): (
        "Eastern portion of Deer Creek boundary within Tualatin city limits (Map E, pink-shaded zone "
        "north of SW Tualatin Rd and east of roughly SW 115th Ave, including SW Hazelbrook Rd, "
        "SW Jurgens Ln, SW Cheyenne Way, SW Pawnee Path, and SW 105th-114th Ave) moved to Tualatin Elementary."
    ),
    (7, "Tualatin"): (
        "Bridgeport Elementary English-strand attendance area north of SW Borland Rd / SW Sagert St "
        "(Map F, north portion of Bridgeport boundary including Nyberg / Brown's Ferry / Legacy Meridian Park "
        "Hospital corridor and Tualatin Commons area) reassigned to Tualatin Elementary."
    ),
    (8, "Edward Byrom"): (
        "Bridgeport Elementary English-strand attendance area south of SW Borland Rd / SW Sagert St "
        "(Map G, pink-shaded area along and south of Sagert St / I-205, including Sequoia Dr, "
        "SW 54th-65th Ave, Tenino Ln, and Delaware Dr) reassigned to Edward Byrom Elementary."
    ),
    (9, "Edward Byrom"): (
        "Southwestern Tualatin Elementary boundary (Map G, pink-shaded area west of SW 105th Ave and "
        "south of SW Blake St / SW Industrial Way along Westside Express Service rail corridor, "
        "including SW 108th-112th Ave, SW Roller Ct, and SW Herman/Helenius St area) reassigned to Edward Byrom."
    ),
}


def normalize_school_name(raw_name: str) -> str:
    """Map raw TTSD school name variants to the canonical 11 elementary school names."""
    cleaned = re.sub(r"\*+", "", raw_name).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    key = cleaned.lower()
    if key in SCHOOL_NAME_ALIASES:
        return SCHOOL_NAME_ALIASES[key]
    raise ValueError(f"Unrecognized elementary school name: {raw_name!r}")


def _parse_int(value: str | None) -> int | None:
    if value is None:
        return None
    cleaned = value.replace(",", "").strip()
    if not cleaned or cleaned.lower() in {"n/a", "--", "-"}:
        return None
    match = re.search(r"-?\d+", cleaned)
    return int(match.group(0)) if match else None


def _parse_float(value: str | None) -> float | None:
    if value is None:
        return None
    cleaned = value.replace(",", "").replace("%", "").replace("*", "").strip()
    if not cleaned or cleaned.lower() in {"n/a", "--", "-"}:
        return None
    match = re.search(r"-?\d+(?:\.\d+)?", cleaned)
    return float(match.group(0)) if match else None


def _clean_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _extract_page_texts(pdf_path: Path) -> list[str]:
    reader = pypdf.PdfReader(pdf_path)
    return [page.extract_text() or "" for page in reader.pages]


def parse_prelim_2026_27_enrollment(
    closure_pdf_path: Path = CLOSURE_REPORT_PATH,
) -> pd.DataFrame:
    """Extract Fall 2026-27 preliminary enrollment from ClosureBoundaryReport11526.pdf.

    Parses:
    - PDF page 8 (report page 6): 11 neighborhood elementary schools K-5 enrollment + TWI breakouts
    - PDF page 17 (report page 15): cross-check of 9 candidate schools' enrollment
    - PDF page 6 (report page 4): district grade-group totals from the 2017-18 vs 2026-27 bar chart
    """
    rows: list[dict[str, Any]] = []
    source_name = closure_pdf_path.name

    with pdfplumber.open(closure_pdf_path) as pdf:
        # 1. PDF page 8 table (report page 6)
        page8_tables = pdf.pages[7].extract_tables()
        if not page8_tables:
            raise RuntimeError("No tables extracted from ClosureBoundaryReport11526.pdf page 8")
        cap_table = page8_tables[0]

        # Cross-check table on PDF page 17 (report page 15)
        page17_tables = pdf.pages[16].extract_tables()
        page17_enroll: dict[str, int] = {}
        if len(page17_tables) >= 2:
            for row in page17_tables[1][1:]:
                school_cell, util_cell = row[0] or "", row[1] or ""
                school_line = school_cell.splitlines()[0].rstrip(",")
                canon = normalize_school_name(school_line)
                m = re.search(r"(\d+)\s+students", util_cell)
                if m:
                    page17_enroll[canon] = int(m.group(1))

        for raw_row in cap_table[1:]:
            raw_school = _clean_whitespace(raw_row[0] or "")
            enroll_cell = raw_row[1] or ""
            canonical = normalize_school_name(raw_school)

            lines = [ln.strip() for ln in enroll_cell.splitlines() if ln.strip()]
            total_enroll = _parse_int(lines[0])
            if total_enroll is None:
                raise ValueError(f"Failed to parse enrollment for {raw_school}: {enroll_cell!r}")

            if canonical in page17_enroll and page17_enroll[canonical] != total_enroll:
                raise AssertionError(
                    f"Page 8 vs Page 17 enrollment mismatch for {canonical}: "
                    f"{total_enroll} vs {page17_enroll[canonical]}"
                )

            twi_enroll: int | None = None
            eng_enroll: int | None = None
            note = "Grade-level (K..5) breakdown not reported in Nov 2026 Closure Report."
            if len(lines) > 1:
                m_twi = re.search(r"(\d+)\s+TWI", lines[1])
                if m_twi:
                    twi_enroll = int(m_twi.group(1))
                    eng_enroll = total_enroll - twi_enroll
                    note = (
                        f"Includes {twi_enroll} Two-Way Immersion (TWI) and "
                        f"{eng_enroll} English-strand students. "
                        "Grade-level (K..5) breakdown not reported in Nov 2026 Closure Report."
                    )

            rows.append(
                {
                    "school_year": "2026-27",
                    "fall_year": 2026,
                    "data_status": "preliminary_district_reported",
                    "raw_school_name": raw_school,
                    "canonical_school_name": canonical,
                    "school_category": "neighborhood_elem",
                    "grade": "K5_TOTAL",
                    "enrollment": total_enroll,
                    "twi_enrollment": twi_enroll,
                    "english_strand_enrollment": eng_enroll,
                    "grade_level_reported": False,
                    "source_file": source_name,
                    "pdf_page": 8,
                    "table_ref": "TTSD Current Enrollment, Capacity, and Utilization Rates (November 2026, report p. 6)",
                    "notes": note,
                }
            )

    elem_sum = sum(r["enrollment"] for r in rows)
    if len(rows) != 11:
        raise AssertionError(f"Expected 11 neighborhood elementary schools, parsed {len(rows)}")

    # 2. Add district-level grade-group summary rows from PDF page 6 bar chart
    # ("Enrollment Change: 2017-18 vs. 2026-27") for completeness, clearly tagged.
    p6_vals = CHART_IMAGE_METRICS["p06_enrollment_change_bar"]["2026-27"]
    summary_specs = [
        ("District Elementary Total (p. 6 chart)", "K5_TOTAL", p6_vals["Elementary"]),
        ("District Middle Total (p. 6 chart)", "6_8_TOTAL", p6_vals["Middle"]),
        ("District High Total (p. 6 chart)", "9_12_TOTAL", p6_vals["High"]),
        ("District Overall Total (p. 6 chart)", "K12_TOTAL", p6_vals["Overall"]),
    ]
    for label, grade_label, val in summary_specs:
        extra_note = (
            f"Embedded bar chart on PDF p. 6 (report p. 4); 11-school table sum on PDF p. 8 is {elem_sum} "
            f"(difference of {val - elem_sum} reflects non-neighborhood/TTVA/rounding scope)."
            if grade_label == "K5_TOTAL"
            else "Embedded bar chart 'Enrollment Change: 2017-18 vs. 2026-27' on PDF p. 6 (report p. 4)."
        )
        rows.append(
            {
                "school_year": "2026-27",
                "fall_year": 2026,
                "data_status": "preliminary_district_reported",
                "raw_school_name": label,
                "canonical_school_name": label,
                "school_category": "district_grade_group_total",
                "grade": grade_label,
                "enrollment": val,
                "twi_enrollment": None,
                "english_strand_enrollment": None,
                "grade_level_reported": False,
                "source_file": source_name,
                "pdf_page": 6,
                "table_ref": "Enrollment Change: 2017-18 vs. 2026-27 (embedded chart, report p. 4)",
                "notes": extra_note,
            }
        )

    df = pd.DataFrame(rows)
    for col in ("enrollment", "twi_enrollment", "english_strand_enrollment"):
        df[col] = df[col].astype("Int64")
    return df


def _parse_closure_capacity_table(closure_pdf_path: Path) -> dict[str, dict[str, Any]]:
    """Parse November 2026 capacity & utilization table from ClosureBoundaryReport11526.pdf p. 8."""
    with pdfplumber.open(closure_pdf_path) as pdf:
        p7_text = pdf.pages[6].extract_text() or ""
        table = pdf.pages[7].extract_tables()[0]

    prek_hosts = {"Alberta Rider", "Art Rutkin", "Metzger", "Tualatin"}
    planned_construction = {"Bridgeport", "Edward Byrom", "Durham", "Mary Woodward"}
    for school in prek_hosts:
        short = school.replace("Edward ", "")
        if short not in p7_text:
            raise AssertionError(f"Expected Pre-K host {short} on Closure Report p. 7")

    out: dict[str, dict[str, Any]] = {}
    for row in table[1:]:
        raw_school = _clean_whitespace(row[0] or "")
        canon = normalize_school_name(raw_school)
        enroll_lines = [ln.strip() for ln in (row[1] or "").splitlines() if ln.strip()]
        enroll = _parse_int(enroll_lines[0])
        cap = _parse_int(row[2])
        util_pct = _parse_float(row[3])
        if enroll is None or cap is None or util_pct is None:
            raise ValueError(f"Incomplete Closure Report capacity row: {row!r}")
        twi_match = re.search(r"(\d+)\s+TWI", enroll_lines[1]) if len(enroll_lines) > 1 else None
        twi_n = int(twi_match.group(1)) if twi_match else None

        notes_parts = [
            "Excludes portables; deducts 4 standard operational rooms "
            "(1 Reading intervention, 1 SPED resource, 1 SPED learning center, 1 WHAM PE) at 25 students/room."
        ]
        if canon in prek_hosts:
            notes_parts.append("Hosts Pre-K classroom(s) treated as capacity set-asides.")
        if canon in planned_construction:
            notes_parts.append("Capacity anticipates classroom changes from planned 2025 bond construction.")
        if canon == "Edward Byrom":
            notes_parts.append("Accounts for Trails programming space.")
        if twi_n is not None:
            notes_parts.append(f"Hosts Two-Way Immersion (TWI) strand ({twi_n} of {enroll} students).")

        out[canon] = {
            "closure_nov_2026_enrollment": enroll,
            "closure_twi_enrollment": twi_n,
            "closure_functional_capacity": cap,
            "closure_k5_classrooms_implied": cap // 25,
            "closure_reported_utilization_pct": util_pct,
            "closure_computed_utilization_pct": round(100.0 * enroll / cap, 2),
            "closure_headroom": cap - enroll,
            "closure_standard_setaside_rooms": 4,
            "closure_hosts_prek": canon in prek_hosts,
            "closure_planned_bond_construction": canon in planned_construction,
            "closure_special_program_notes": " ".join(notes_parts),
        }
    return out


def _parse_lrfp_2024_capacities(
    lrfp_pdf_path: Path, ed_adequacy_pdf_path: Path
) -> dict[str, dict[str, Any]]:
    """Parse 2024 LRFP (pp. 23, 63, 199) and 2024 Educational Adequacy Report (pp. 22, 135 & profiles)."""
    with pdfplumber.open(lrfp_pdf_path) as lrfp_pdf:
        p23_table = lrfp_pdf.pages[22].extract_tables()[0]
        p63_table = lrfp_pdf.pages[62].extract_tables()[0]
        p199_table = lrfp_pdf.pages[198].extract_tables()[0]

    with pdfplumber.open(ed_adequacy_pdf_path) as ed_pdf:
        p22_table = ed_pdf.pages[21].extract_tables()[0]
        p135_table = ed_pdf.pages[134].extract_tables()[0]
    ed_reader = pypdf.PdfReader(ed_adequacy_pdf_path)
    ed_texts = {
        pno: (ed_reader.pages[pno - 1].extract_text() or "")
        for pno_pair in ED_ADEQUACY_PROFILE_PAGES.values()
        for pno in pno_pair
    }

    # Parse LRFP p. 23 elementary rows
    lrfp_summary: dict[str, dict[str, Any]] = {}
    for row in p23_table:
        label = _clean_whitespace(row[1] or "")
        if not label or "enrollment" in label.lower() or "forecast" in label.lower():
            continue
        if label.lower() in {"fowler", "hazelbrook", "twality", "ttva", "tigard", "tualatin", "creekside community"}:
            # Distinguish Tualatin ES (in Elementary block) vs Tualatin HS (in High block)
            if len(lrfp_summary) >= 11:
                continue
        if len(lrfp_summary) >= 11:
            break
        canon = normalize_school_name(label)
        lrfp_summary[canon] = {
            "lrfp_2024_oct_2022_enrollment": _parse_int(row[2]),
            "lrfp_2024_main_building_capacity": _parse_int(row[3]),
            "lrfp_2024_available_capacity_excl_portables": _parse_int(row[4]),
            "lrfp_2024_projected_2032_33_enrollment": _parse_int(row[5]),
            "lrfp_2024_projected_2032_33_available": _parse_int(row[6]),
        }

    # Verify LRFP p. 199 matches Ed Adequacy p. 135 and parse classroom counts
    classroom_counts: dict[str, dict[str, Any]] = {}
    for r_lrfp, r_ed in zip(p199_table[1:], p135_table[1:], strict=True):
        if r_lrfp[1:] != r_ed[1:]:
            raise AssertionError(f"LRFP p.199 vs Ed Adequacy p.135 mismatch: {r_lrfp} vs {r_ed}")
        canon = normalize_school_name(r_lrfp[1] or "")
        total_rooms = _parse_int(r_lrfp[2]) or 0
        k5_rooms = _parse_int(r_lrfp[3]) or 0
        sped_rooms = _parse_int(r_lrfp[4]) or 0
        title1_rooms = _parse_int(r_lrfp[5]) or 0
        prek_rooms = _parse_int(r_lrfp[6]) or 0
        portable_rooms = _parse_int(r_lrfp[7]) or 0
        ratio = _parse_int(r_lrfp[8]) or 25
        if k5_rooms * ratio != lrfp_summary[canon]["lrfp_2024_main_building_capacity"]:
            raise AssertionError(f"Classroom math mismatch for {canon}")
        classroom_counts[canon] = {
            "lrfp_2024_total_building_classrooms": total_rooms,
            "lrfp_2024_k5_classrooms": k5_rooms,
            "lrfp_2024_sped_classrooms": sped_rooms,
            "lrfp_2024_title1_resource_classrooms": title1_rooms,
            "lrfp_2024_prek_classrooms_setaside": prek_rooms,
            "lrfp_2024_portable_classrooms": portable_rooms,
            "lrfp_2024_student_teacher_ratio": ratio,
            "lrfp_2024_portable_capacity": portable_rooms * ratio,
            "lrfp_2024_capacity_with_portables": (k5_rooms + portable_rooms) * ratio,
        }

    # Verify Ed Adequacy p. 22 portable capacities match
    for row in p22_table:
        label = _clean_whitespace(row[1] or "")
        if not label or "enrollment" in label.lower() or "capacity" in label.lower():
            continue
        if label.lower() in {"fowler", "hazelbrook", "twality", "ttva", "tigard", "creekside community"}:
            break
        canon = normalize_school_name(label)
        ed_port_cap = _parse_int(row[4]) or 0
        if ed_port_cap != classroom_counts[canon]["lrfp_2024_portable_capacity"]:
            raise AssertionError(
                f"Ed Adequacy p.22 portable cap mismatch for {canon}: "
                f"{ed_port_cap} vs {classroom_counts[canon]['lrfp_2024_portable_capacity']}"
            )
        if len(classroom_counts) == 11 and canon == "Tualatin":
            break

    # Parse legacy/design capacities from LRFP p. 63 (FLO 2023 Fig 22)
    design_caps: dict[str, dict[str, Any]] = {}
    for row in p63_table[2:13]:
        canon = normalize_school_name(row[0] or "")
        design_caps[canon] = {
            "design_capacity_excl_portables": _parse_int(row[1]),
            "design_capacity_incl_portables": _parse_int(row[2]),
        }

    # Extract building year, renovations, feeders, and utilization notes from Ed Adequacy profile pages
    profiles: dict[str, dict[str, Any]] = {}
    for canon, (sum_p, util_p) in ED_ADEQUACY_PROFILE_PAGES.items():
        sum_txt = _clean_whitespace(ed_texts[sum_p])
        util_txt = _clean_whitespace(ed_texts[util_p])

        built_m = re.search(r"built in (\d{4})", sum_txt)
        if not built_m and canon == "Art Rutkin":
            built_year = 2023
        else:
            built_year = int(built_m.group(1)) if built_m else None

        reno_m = re.search(r"renovations? in ([0-9, and]+)", sum_txt)
        reno_str = reno_m.group(1).strip().rstrip(".") if reno_m else "None (2023 construction)" if canon == "Art Rutkin" else "None reported"

        feeder_m = re.search(r"feeder school to ([^.]+?)\.", sum_txt)
        feeder_str = feeder_m.group(1).strip() if feeder_m else ""
        if canon == "Art Rutkin":
            feeder_str = (
                "Split feeder per Nov 2026 Closure Report p. 10: Twality MS -> Tualatin HS AND "
                "Fowler MS -> Tigard HS (2022 Ed Adequacy pre-opening listed Twality MS / Tualatin HS)"
            )

        bldg_util_m = re.search(
            r"BUILDING UTILIZATION\s*(.+?)\s*(?:SITE UTILIZATION|Educational Adequacy)",
            util_txt,
        )
        bldg_util_note = (
            bldg_util_m.group(1).strip()
            if bldg_util_m
            else "Under construction in 2022 Ed Adequacy (p. 31: designed for 600 with 24 K-5, 2 Pre-K, 1 SPED, 1 makerspace)."
        )

        profiles[canon] = {
            "building_built_year": built_year,
            "renovation_years": reno_str,
            "feeder_pathway": feeder_str,
            "ed_adequacy_building_notes": bldg_util_note,
            "ed_adequacy_profile_pages": f"{sum_p},{util_p}",
        }

    merged: dict[str, dict[str, Any]] = {}
    for canon in CANONICAL_11_SCHOOLS:
        merged[canon] = {
            **lrfp_summary[canon],
            **classroom_counts[canon],
            **design_caps[canon],
            **profiles[canon],
        }
    return merged


def _build_discrepancy_explanation(canon: str, closure_rec: dict[str, Any], lrfp_rec: dict[str, Any]) -> str:
    c_cap = closure_rec["closure_functional_capacity"]
    l_cap = lrfp_rec["lrfp_2024_main_building_capacity"]
    d_cap = lrfp_rec["design_capacity_excl_portables"]
    diff = c_cap - l_cap
    room_diff = diff // 25

    reasons: list[str] = []
    if diff == 0:
        reasons.append("Closure Report and 2024 LRFP report identical capacity.")
    else:
        reasons.append(
            f"Closure Report functional capacity ({c_cap}, {c_cap // 25} K-5 rooms) differs from "
            f"2024 LRFP ({l_cap}, {l_cap // 25} K-5 rooms from {lrfp_rec['lrfp_2024_total_building_classrooms']} "
            f"building spaces) by {diff:+d} seats ({room_diff:+d} rooms @ 25/room)."
        )

    reasons.append(
        "Methodology change: 2024 LRFP deducted 1 SPED + 1 Title I/Resource (0 at Art Rutkin) + "
        "1 blanket future Pre-K room (2 at Art Rutkin/Tualatin); Nov 2026 Closure Report deducts "
        "4 standard rooms (1 Reading, 1 SPED resource, 1 SPED learning center, 1 WHAM PE) and "
        "deducts Pre-K only at the 4 current host schools (Alberta Rider, Art Rutkin, Metzger, Tualatin)."
    )

    if canon in {"Charles F. Tigard", "Deer Creek", "James Templeton"}:
        reasons.append(
            f"Exact room math: {lrfp_rec['lrfp_2024_total_building_classrooms']} building rooms - "
            f"4 standard set-asides - 0 Pre-K = {c_cap // 25} rooms -> {c_cap} seats (net -1 vs 2024 LRFP's 3 set-asides)."
        )
    elif canon == "Metzger":
        reasons.append(
            f"Exact room math: {lrfp_rec['lrfp_2024_total_building_classrooms']} building rooms - "
            f"4 standard set-asides - 1 Pre-K = {c_cap // 25} rooms -> {c_cap} seats (net -2 vs 2024 LRFP)."
        )
    elif canon == "Tualatin":
        reasons.append(
            f"Exact room math: {lrfp_rec['lrfp_2024_total_building_classrooms']} building rooms - "
            f"4 standard set-asides - 2 Pre-K (ELC + Head Start) = {c_cap // 25} rooms -> {c_cap} seats (net -2 vs 2024 LRFP)."
        )
    elif canon == "Alberta Rider":
        reasons.append(
            "Alberta Rider has 26 building spaces; subtracting 4 standard set-asides plus Pre-K "
            "(2 rooms, or 1 Pre-K + 1 dedicated space) yields 20 K-5 rooms = 500 seats (down from 575 in 2024 LRFP and 600 in 2015/2023)."
        )
    elif canon == "Art Rutkin":
        reasons.append(
            "Ed Adequacy p. 31 lists 24 K-5 + 2 Pre-K + 1 SPED + 1 makerspace (28 spaces; Appendix p. 135 lists 27 total). "
            "Nov 2026 Closure Report uses 625 (25 K-5 rooms) while noting Art Rutkin hosts Pre-K and 4 standard set-asides, "
            "indicating classroom/makerspace/Pre-K allocation increased functional K-5 capacity by +1 room (+25) over initial 600 design."
        )
    elif canon in {"Bridgeport", "Durham", "Mary Woodward"}:
        reasons.append(
            "Closure Report explicitly incorporates classroom reconfigurations from planned 2025 bond construction "
            "in addition to the 4 standard operational set-asides and portable removal."
        )
    elif canon == "Edward Byrom":
        reasons.append(
            "Closure Report incorporates 4 standard operational set-asides, Trails programming space at Byrom, "
            "planned 2025 bond construction changes, and portable exclusion (-4 rooms / -100 vs 2024 LRFP)."
        )

    if d_cap and d_cap != l_cap:
        reasons.append(
            f"Earlier 2023 FLO Fig. 22 design capacity ({d_cap} excl. portables) did not apply the 2024 LRFP "
            "blanket future Pre-K set-aside."
        )
    return " ".join(reasons)


def parse_school_capacities(
    closure_pdf_path: Path = CLOSURE_REPORT_PATH,
    lrfp_pdf_path: Path = LRFP_2024_PATH,
    ed_adequacy_pdf_path: Path = ED_ADEQUACY_2024_PATH,
) -> pd.DataFrame:
    """Build reconciled 11-school capacity comparison across Closure Report, 2024 LRFP, and legacy design."""
    closure_caps = _parse_closure_capacity_table(closure_pdf_path)
    lrfp_caps = _parse_lrfp_2024_capacities(lrfp_pdf_path, ed_adequacy_pdf_path)

    rows: list[dict[str, Any]] = []
    for canon in CANONICAL_11_SCHOOLS:
        c = closure_caps[canon]
        l = lrfp_caps[canon]
        oct22 = l["lrfp_2024_oct_2022_enrollment"]
        lrfp_main = l["lrfp_2024_main_building_capacity"]
        lrfp_util = round(100.0 * oct22 / lrfp_main, 2) if oct22 is not None and lrfp_main else None
        diff = c["closure_functional_capacity"] - lrfp_main

        rows.append(
            {
                "canonical_school_name": canon,
                "building_built_year": l["building_built_year"],
                "renovation_years": l["renovation_years"],
                "feeder_pathway": l["feeder_pathway"],
                "design_capacity_excl_portables": l["design_capacity_excl_portables"],
                "design_capacity_incl_portables": l["design_capacity_incl_portables"],
                "closure_functional_capacity": c["closure_functional_capacity"],
                "closure_k5_classrooms_implied": c["closure_k5_classrooms_implied"],
                "closure_nov_2026_enrollment": c["closure_nov_2026_enrollment"],
                "closure_twi_enrollment": c["closure_twi_enrollment"],
                "closure_reported_utilization_pct": c["closure_reported_utilization_pct"],
                "closure_computed_utilization_pct": c["closure_computed_utilization_pct"],
                "closure_headroom": c["closure_headroom"],
                "closure_standard_setaside_rooms": c["closure_standard_setaside_rooms"],
                "closure_hosts_prek": c["closure_hosts_prek"],
                "closure_planned_bond_construction": c["closure_planned_bond_construction"],
                "closure_special_program_notes": c["closure_special_program_notes"],
                "lrfp_2024_total_building_classrooms": l["lrfp_2024_total_building_classrooms"],
                "lrfp_2024_k5_classrooms": l["lrfp_2024_k5_classrooms"],
                "lrfp_2024_sped_classrooms": l["lrfp_2024_sped_classrooms"],
                "lrfp_2024_title1_resource_classrooms": l["lrfp_2024_title1_resource_classrooms"],
                "lrfp_2024_prek_classrooms_setaside": l["lrfp_2024_prek_classrooms_setaside"],
                "lrfp_2024_portable_classrooms": l["lrfp_2024_portable_classrooms"],
                "lrfp_2024_student_teacher_ratio": l["lrfp_2024_student_teacher_ratio"],
                "lrfp_2024_main_building_capacity": lrfp_main,
                "lrfp_2024_portable_capacity": l["lrfp_2024_portable_capacity"],
                "lrfp_2024_capacity_with_portables": l["lrfp_2024_capacity_with_portables"],
                "lrfp_2024_oct_2022_enrollment": oct22,
                "lrfp_2024_available_capacity_excl_portables": l["lrfp_2024_available_capacity_excl_portables"],
                "lrfp_2024_computed_utilization_pct_excl_portables": lrfp_util,
                "lrfp_2024_projected_2032_33_enrollment": l["lrfp_2024_projected_2032_33_enrollment"],
                "lrfp_2024_projected_2032_33_available": l["lrfp_2024_projected_2032_33_available"],
                "ed_adequacy_building_notes": l["ed_adequacy_building_notes"],
                "capacity_diff_closure_minus_lrfp": diff,
                "classroom_diff_closure_minus_lrfp": diff // 25,
                "discrepancy_explanation": _build_discrepancy_explanation(canon, c, l),
                "source_file": (
                    f"{closure_pdf_path.name}; {lrfp_pdf_path.name}; {ed_adequacy_pdf_path.name}"
                ),
                "pdf_page": f"Closure p.7-8; LRFP p.23,63,199; EdAdq p.22,135,{l['ed_adequacy_profile_pages']}",
                "table_ref": (
                    "Closure: TTSD Current Enrollment, Capacity, and Utilization Rates; "
                    "LRFP: District-Wide Capacity Analysis & Fig. 22 & Elementary School Capacity Calculations"
                ),
            }
        )

    df = pd.DataFrame(rows)
    int_cols = [
        "building_built_year",
        "design_capacity_excl_portables",
        "design_capacity_incl_portables",
        "closure_functional_capacity",
        "closure_k5_classrooms_implied",
        "closure_nov_2026_enrollment",
        "closure_twi_enrollment",
        "closure_headroom",
        "closure_standard_setaside_rooms",
        "lrfp_2024_total_building_classrooms",
        "lrfp_2024_k5_classrooms",
        "lrfp_2024_sped_classrooms",
        "lrfp_2024_title1_resource_classrooms",
        "lrfp_2024_prek_classrooms_setaside",
        "lrfp_2024_portable_classrooms",
        "lrfp_2024_student_teacher_ratio",
        "lrfp_2024_main_building_capacity",
        "lrfp_2024_portable_capacity",
        "lrfp_2024_capacity_with_portables",
        "lrfp_2024_oct_2022_enrollment",
        "lrfp_2024_available_capacity_excl_portables",
        "lrfp_2024_projected_2032_33_enrollment",
        "lrfp_2024_projected_2032_33_available",
        "capacity_diff_closure_minus_lrfp",
        "classroom_diff_closure_minus_lrfp",
    ]
    for col in int_cols:
        df[col] = df[col].astype("Int64")
    return df


def _parse_boundary_changes_table(closure_pdf_path: Path) -> list[dict[str, Any]]:
    """Parse Boundary Changes #1-#9 from ClosureBoundaryReport11526.pdf PDF pp. 23-25 using word x/y geometry."""
    parsed: list[dict[str, Any]] = []
    with pdfplumber.open(closure_pdf_path) as pdf:
        for pno in (23, 24, 25):
            page = pdf.pages[pno - 1]
            # Full-width horizontal lines delimit header and each row.
            h_ys = sorted(
                {
                    round(line["top"], 1)
                    for line in page.lines
                    if abs(line["top"] - line["bottom"]) < 2.0 and (line["x1"] - line["x0"]) > 200
                }
            )
            words = sorted(page.extract_words(), key=lambda w: (round(w["top"], 1), w["x0"]))
            # Header bottom is ~122.0; row boundaries follow sequentially.
            row_ys = [y for y in h_ys if y >= 120.0]
            for y_top, y_bot in zip(row_ys[:-1], row_ys[1:]):
                row_words = [w for w in words if (y_top - 2.0) <= w["top"] < (y_bot - 1.0)]
                col1 = " ".join(w["text"] for w in row_words if w["x0"] < 90).strip()
                col2 = " ".join(w["text"] for w in row_words if 90 <= w["x0"] < 202).strip()
                col3 = " ".join(w["text"] for w in row_words if 202 <= w["x0"] < 395).strip()
                if not col1.isdigit():
                    continue
                map_m = re.search(r"See\s+map\s+([A-G])", col2, flags=re.IGNORECASE)
                parsed.append(
                    {
                        "boundary_change_num": int(col1),
                        "pdf_page": pno,
                        "boundary_change_text": _clean_whitespace(col2),
                        "rationale": _clean_whitespace(col3),
                        "map_ref": f"Map {map_m.group(1).upper()}" if map_m else None,
                    }
                )
    if len(parsed) != 9:
        raise AssertionError(f"Expected 9 boundary changes across pp. 23-25, got {len(parsed)}")
    return parsed


def _parse_transition_options_table(closure_pdf_path: Path) -> dict[str, str]:
    """Parse Sibling and Transition Options table from ClosureBoundaryReport11526.pdf pp. 47-49."""
    transitions: dict[str, str] = {}
    current_key: str | None = None
    with pdfplumber.open(closure_pdf_path) as pdf:
        for pno in (47, 48, 49):
            tables = pdf.pages[pno - 1].extract_tables()
            if not tables:
                continue
            for row in tables[0]:
                left = _clean_whitespace(row[0] or "")
                right = _clean_whitespace(row[1] or "")
                if left.lower() == "schools":
                    continue
                if left:
                    current_key = left
                    transitions[current_key] = right
                elif current_key:
                    transitions[current_key] = f"{transitions[current_key]} {right}".strip()
    return transitions


def _parse_q14_impact_counts(closure_pdf_path: Path) -> list[tuple[str, int, str]]:
    """Parse FAQ Q14 impacted student counts on ClosureBoundaryReport11526.pdf pp. 54-55."""
    counts: list[tuple[str, int, str]] = []
    with pdfplumber.open(closure_pdf_path) as pdf:
        raw_rows = pdf.pages[53].extract_tables()[1] + pdf.pages[54].extract_tables()[0]
    for label, val_cell in raw_rows:
        label_clean = _clean_whitespace(label or "")
        val_clean = _clean_whitespace(val_cell or "")
        m = re.search(r"(\d+)", val_clean)
        if not m:
            raise ValueError(f"Missing headcount in Q14 row: {label_clean} / {val_clean}")
        counts.append((label_clean, int(m.group(1)), val_clean))
    return counts


def parse_closure_proposal_mapping(
    closure_pdf_path: Path = CLOSURE_REPORT_PATH,
    faq_pdf_path: Path = FAQ_PDF_PATH,
) -> pd.DataFrame:
    """Extract Alberta Rider closure timeline, swing-site plan, and all 9 boundary reassignments."""
    changes = _parse_boundary_changes_table(closure_pdf_path)
    transitions = _parse_transition_options_table(closure_pdf_path)
    q14_counts = _parse_q14_impact_counts(closure_pdf_path)
    source_name = closure_pdf_path.name

    with pdfplumber.open(closure_pdf_path) as pdf:
        p4_text = pdf.pages[3].extract_text() or ""
        p50_text = pdf.pages[49].extract_text() or ""
        p56_text = pdf.pages[55].extract_text() or ""
    with pdfplumber.open(faq_pdf_path) as faq_pdf:
        faq_p3_text = faq_pdf.pages[2].extract_text() or ""

    if "2028-29" not in p50_text or "2029-30" not in p50_text or "2.5 million" not in p50_text:
        raise AssertionError("Swing-site details missing from ClosureBoundaryReport11526.pdf p. 50")
    if "early in 2027" not in p56_text or "early in 2027" not in faq_p3_text:
        raise AssertionError("Expected Board vote timing missing from Closure Report / FAQ")
    if "2027-28" not in p4_text or "2028-29" not in p4_text:
        raise AssertionError("Expected timeline missing from Closure Report p. 4")

    # Map boundary change numbers -> canonical (sending, receiving, transition_key, q14_match, grades)
    meta_map: dict[int, dict[str, Any]] = {
        1: {
            "sending": "Metzger",
            "receiving": "Charles F. Tigard",
            "trans_key": "Metzger → CFT",
            "headcount": 74,
            "grades": "Current K-1 English strand (excl. TWI transfers); phased over 3 years",
            "rule_2027_28": "K-1 English-strand students transition to CFT; Gr 2-5 siblings may move w/ transport or stay; non-sibling Gr 2-5 early transfer space-dependent w/o transport.",
            "rule_2028_29": "3-year TWI-only phase-in continues; Metzger transitions toward TWI-only school.",
            "rule_2029_30": "Final phase-in year of Metzger -> CFT English-strand transition.",
            "split_unspecified": True,
            "implied_share": None,
        },
        2: {
            "sending": "Charles F. Tigard",
            "receiving": "Mary Woodward",
            "trans_key": "CFT → Woodward",
            "headcount": 77,
            "grades": "Current K-3 (2026-27); approx. 77 students",
            "rule_2027_28": "New incoming kindergarteners zoned for Woodward enroll there; Gr 1-5 siblings may opt in; non-sibling Gr 1-5 may NOT opt in early due to Woodward construction.",
            "rule_2028_29": "All zoned CFT students move to Woodward after renovations complete; Gr 5 (current Gr 3) & younger siblings may remain at CFT for 1 year w/o transport.",
            "rule_2029_30": "Any grandfathered younger siblings remaining at CFT must transition to Woodward.",
            "split_unspecified": True,
            "implied_share": None,
        },
        3: {
            "sending": "Alberta Rider",
            "receiving": "Art Rutkin",
            "trans_key": "Alberta Rider → Deer Creek and Art Rutkin",
            "headcount": 53,
            "grades": "Current K-3 (2026-27); 2027-28 incoming K starts at Art Rutkin",
            "rule_2027_28": "Incoming kindergarteners do not attend Alberta Rider; they start at Art Rutkin. Current K-4 (2027-28 Gr 1-5) siblings may move w/ transport or stay; non-sibling early transfers space-dependent w/o transport.",
            "rule_2028_29": "Alberta Rider closes; all remaining zoned Alberta Rider students (2026-27 K-3, now Gr 2-5) transition to Art Rutkin. Current 4th/5th graders finish at Alberta Rider in 2026-27 and 2027-28.",
            "rule_2029_30": "Closed; students enrolled at Art Rutkin.",
            "split_unspecified": True,
            "implied_share": round(53.0 / (53 + 101) * 100.0, 2),
        },
        4: {
            "sending": "Alberta Rider",
            "receiving": "Deer Creek",
            "trans_key": "Alberta Rider → Deer Creek and Art Rutkin",
            "headcount": 101,
            "grades": "Current K-3 (2026-27); 2027-28 incoming K starts at Deer Creek",
            "rule_2027_28": "Incoming kindergarteners do not attend Alberta Rider; they start at Deer Creek. Current K-4 (2027-28 Gr 1-5) siblings may move w/ transport or stay; non-sibling early transfers space-dependent w/o transport.",
            "rule_2028_29": "Alberta Rider closes; all remaining zoned Alberta Rider students (2026-27 K-3, now Gr 2-5) transition to Deer Creek. Current 4th/5th graders finish at Alberta Rider in 2026-27 and 2027-28.",
            "rule_2029_30": "Closed; students enrolled at Deer Creek.",
            "split_unspecified": True,
            "implied_share": round(101.0 / (53 + 101) * 100.0, 2),
        },
        5: {
            "sending": "Twality Middle School",
            "receiving": "Hazelbrook Middle School",
            "trans_key": "Twality → Hazelbrook",
            "headcount": None,
            "grades": "Incoming 6th graders (current 5th graders) in Deer Creek portion",
            "rule_2027_28": "Incoming 6th graders (current 5th graders) from affected Deer Creek area start at Hazelbrook MS; 7th/8th-grade siblings at Twality may allow opt-in at Twality.",
            "rule_2028_29": "Last class of affected Deer Creek-area students is in 8th grade at Twality and may finish there.",
            "rule_2029_30": "Full feeder alignment to Hazelbrook MS complete.",
            "split_unspecified": True,
            "implied_share": None,
        },
        6: {
            "sending": "Deer Creek",
            "receiving": "Tualatin",
            "trans_key": "Deer Creek → Tualatin",
            "headcount": 77,
            "grades": "Current K-3 (2026-27)",
            "rule_2027_28": "New incoming kindergarteners zoned for Tualatin enroll there; Gr 1-5 siblings may opt in w/ transport; non-sibling early transfers space-dependent w/o transport.",
            "rule_2028_29": "All zoned Deer Creek students move to Tualatin; 2028-29 5th graders (PDF p. 48 prints 'current grade 4') & younger siblings may stay 1 year at Deer Creek w/o transport.",
            "rule_2029_30": "Grandfathered younger siblings remaining at Deer Creek must transition to Tualatin.",
            "split_unspecified": True,
            "implied_share": None,
        },
        7: {
            "sending": "Bridgeport",
            "receiving": "Tualatin",
            "trans_key": "Bridgeport → Tualatin",
            "headcount": 61,
            "grades": "Current K-2 English strand (excl. TWI transfers); phased over 2 years",
            "rule_2027_28": "K-1 English-strand students north of Borland/Sagert attend Tualatin; Gr 2-5 siblings may move w/ transport or stay; non-sibling early transfers space-dependent w/o transport.",
            "rule_2028_29": "Gr 2-4 English-strand students attend Tualatin; Gr 5 siblings may move or remain at Bridgeport.",
            "rule_2029_30": "Bridgeport operates as TWI-only school.",
            "split_unspecified": True,
            "implied_share": round(61.0 / (61 + 21) * 100.0, 2),
        },
        8: {
            "sending": "Bridgeport",
            "receiving": "Edward Byrom",
            "trans_key": "Bridgeport → Byrom",
            "headcount": 21,
            "grades": "Current English strand (phased 2 years: 2027-28 K-1, 2028-29 Gr 2-4)",
            "rule_2027_28": "K-1 English-strand students south of Borland/Sagert attend Byrom; Gr 2-5 siblings may move w/ transport; non-sibling Gr 2-5 may NOT opt in early due to Byrom construction.",
            "rule_2028_29": "Gr 2-4 English-strand students attend Byrom; Gr 5 siblings may move or remain at Bridgeport.",
            "rule_2029_30": "Bridgeport operates as TWI-only school.",
            "split_unspecified": True,
            "implied_share": round(21.0 / (61 + 21) * 100.0, 2),
        },
        9: {
            "sending": "Edward Byrom",  # Wait: sending is Tualatin -> receiving is Edward Byrom!
            "receiving": "Edward Byrom",
            "trans_key": "Tualatin → Byrom",
            "headcount": 38,
            "grades": "Current K-3 (2026-27)",
            "rule_2027_28": "New incoming kindergarteners zoned for Byrom enroll there; Gr 1-5 siblings may move w/ transport; non-sibling Gr 1-5 may NOT opt in early due to Byrom construction.",
            "rule_2028_29": "All zoned Tualatin students move to Byrom following Byrom renovations; 5th graders & younger siblings may stay 1 year at Tualatin w/o transport.",
            "rule_2029_30": "Grandfathered younger siblings remaining at Tualatin must transition to Byrom.",
            "split_unspecified": True,
            "implied_share": None,
        },
    }
    meta_map[9]["sending"] = "Tualatin"

    # Cross-verify Q14 headcount numbers match meta_map
    q14_total_parsed = sum(cnt for _, cnt, _ in q14_counts)
    meta_total = sum(m["headcount"] for m in meta_map.values() if m["headcount"] is not None)
    if q14_total_parsed != meta_total:
        raise AssertionError(f"Q14 headcount sum {q14_total_parsed} != boundary table sum {meta_total}")

    rows: list[dict[str, Any]] = []
    for ch in changes:
        num = ch["boundary_change_num"]
        m = meta_map[num]
        trans_text = transitions.get(m["trans_key"], "")
        if not trans_text:
            raise AssertionError(f"Missing transition text for key {m['trans_key']!r}")
        rows.append(
            {
                "record_type": "boundary_reassignment",
                "boundary_change_num": num,
                "map_ref": ch["map_ref"],
                "sending_school": m["sending"],
                "receiving_school": m["receiving"],
                "grade_level_scope": m["grades"],
                "effective_2027_28_rule": m["rule_2027_28"],
                "effective_2028_29_rule": m["rule_2028_29"],
                "effective_2029_30_rule": m["rule_2029_30"],
                "impacted_students_headcount": m["headcount"],
                "split_pct_reported": None,
                "split_pct_unspecified": m["split_unspecified"],
                "implied_share_of_reported_movers_pct": m["implied_share"],
                "geographic_neighborhood_description": MAP_NEIGHBORHOOD_DETAILS[
                    (num, m["receiving"])
                ],
                "rationale": f"{ch['boundary_change_text']} | Rationale: {ch['rationale']}",
                "transition_policy_detail": trans_text,
                "board_vote_status": "Proposed; School Board vote expected early 2027 (Closure Report p. 56; FAQ p. 3)",
                "source_file": source_name,
                "pdf_page": f"{ch['pdf_page']}; 47-49; 54-59",
                "table_ref": f"Boundary Change #{num} ({ch['map_ref']}); Sibling & Transition Options; FAQ Q14",
            }
        )

    # Add explicit Alberta Rider closure timeline milestones & swing-site building use rows
    milestone_rows = [
        {
            "record_type": "closure_timeline_milestone",
            "boundary_change_num": None,
            "map_ref": "Map C",
            "sending_school": "Alberta Rider",
            "receiving_school": "Art Rutkin / Deer Creek",
            "grade_level_scope": "Incoming 2027-28 Kindergarten + optional Gr 1-5 siblings",
            "effective_2027_28_rule": (
                "2027-28 Kindergarten Redirect: New incoming Alberta Rider kindergarteners do NOT attend "
                "Alberta Rider; they enroll directly at Art Rutkin or Deer Creek with district transportation. "
                "Gr 1-5 siblings may opt in early with transportation."
            ),
            "effective_2028_29_rule": "Precedes full closure in 2028-29 so only 4 grades (current K-3) shift instead of 5.",
            "effective_2029_30_rule": "Completed.",
            "impacted_students_headcount": 154,
            "split_pct_reported": None,
            "split_pct_unspecified": True,
            "implied_share_of_reported_movers_pct": None,
            "geographic_neighborhood_description": "Entire Alberta Rider attendance area split between Art Rutkin (west) and Deer Creek (east).",
            "rationale": "Allows an additional 5th grade class to finish at Alberta Rider and gives ~2 years for transition planning (PDF pp. 4, 47-48, 55 Q16).",
            "transition_policy_detail": transitions["Alberta Rider → Deer Creek and Art Rutkin"],
            "board_vote_status": "Proposed; School Board vote expected early 2027",
            "source_file": source_name,
            "pdf_page": "4; 47-48; 55; 58",
            "table_ref": "Introduction Timeline; Sibling and Transition Options; FAQ Q16",
        },
        {
            "record_type": "closure_timeline_milestone",
            "boundary_change_num": None,
            "map_ref": "Map C",
            "sending_school": "Alberta Rider",
            "receiving_school": "Art Rutkin / Deer Creek",
            "grade_level_scope": "All remaining K-5 grades (2026-27 K-3 cohort)",
            "effective_2027_28_rule": "Outreach (Nov 2026), tours (Dec 2026, May 2028), ParentSquare & PSO collaboration (Spring 2027-Spring 2028).",
            "effective_2028_29_rule": (
                "2028-29 Full Closure: Alberta Rider Elementary closes as a neighborhood school; all remaining "
                "students transition to Art Rutkin (53 current K-3) or Deer Creek (101 current K-3). "
                "Estimated ~$1,094,975 annual operational/staffing efficiency."
            ),
            "effective_2029_30_rule": "Closed as neighborhood elementary school; campus operates as Bridgeport swing site.",
            "impacted_students_headcount": 154,
            "split_pct_reported": None,
            "split_pct_unspecified": True,
            "implied_share_of_reported_movers_pct": None,
            "geographic_neighborhood_description": "Entire Alberta Rider attendance area split per Map C (exact % split not stated numerically; K-3 movers are 53 Art Rutkin / 101 Deer Creek).",
            "rationale": "Lowest student disruption (<300), maintains middle school feeders, compatible with TWI expansion, no projected residential growth, <$10M bond committed (pp. 15-21, 40).",
            "transition_policy_detail": "30-day family check-in scheduled October 2028 (PDF pp. 45-46).",
            "board_vote_status": "Proposed; School Board vote expected early 2027",
            "source_file": source_name,
            "pdf_page": "3-4; 23; 40; 45-48; 55; 58",
            "table_ref": "Boundary Change #3-#4; School Closure Financial Considerations; Helping Students Transition",
        },
        {
            "record_type": "swing_site_use",
            "boundary_change_num": None,
            "map_ref": None,
            "sending_school": "Durham",
            "receiving_school": "Alberta Rider Facility (Swing Site)",
            "grade_level_scope": "All Durham K-5 students during 2025 bond remodel",
            "effective_2027_28_rule": "Planning and preparation while Alberta Rider serves final K-5 year.",
            "effective_2028_29_rule": (
                "2028-29 Durham Swing Space: Durham Elementary students attend school at the vacated Alberta Rider "
                "building for 1 year while Durham undergoes its 2025 bond remodel (~$25M promised). "
                "Avoids portable installation (~$2.5M combined bond savings across Durham & Bridgeport)."
            ),
            "effective_2029_30_rule": "Durham students return to remodeled Durham Elementary campus.",
            "impacted_students_headcount": None,
            "split_pct_reported": None,
            "split_pct_unspecified": False,
            "implied_share_of_reported_movers_pct": None,
            "geographic_neighborhood_description": "Durham Elementary student body temporarily bused to Alberta Rider campus (14850 SW 132nd Terrace).",
            "rationale": "Eliminates classroom moves/construction disruption and saves part of ~$2.5M in bond portable expenses (PDF pp. 50, 61).",
            "transition_policy_detail": "1-year swing occupancy during 2028-29 school year.",
            "board_vote_status": "Proposed; School Board vote expected early 2027",
            "source_file": source_name,
            "pdf_page": "41; 50; 61",
            "table_ref": "Future Building Use (report p. 48); FAQ Q29-Q30 (report p. 59)",
        },
        {
            "record_type": "swing_site_use",
            "boundary_change_num": None,
            "map_ref": None,
            "sending_school": "Bridgeport",
            "receiving_school": "Alberta Rider Facility (Swing Site)",
            "grade_level_scope": "All Bridgeport K-5 TWI students during 2025 bond remodel",
            "effective_2027_28_rule": "English-strand phase-out begins (K-1 to Tualatin/Byrom).",
            "effective_2028_29_rule": "Alberta Rider facility hosts Durham; Bridgeport completes English-strand phase-out (Gr 2-4).",
            "effective_2029_30_rule": (
                "2029-30 Bridgeport Swing Space: Bridgeport Elementary students attend school at the Alberta Rider "
                "building for 1 year while Bridgeport undergoes its 2025 bond remodel (~$25M promised). "
                "Post-2030: TTSD retains ownership and explores community/leasing partnerships."
            ),
            "impacted_students_headcount": None,
            "split_pct_reported": None,
            "split_pct_unspecified": False,
            "implied_share_of_reported_movers_pct": None,
            "geographic_neighborhood_description": "Bridgeport Elementary student body temporarily bused to Alberta Rider campus (14850 SW 132nd Terrace).",
            "rationale": "Bridgeport too large for phased in-place construction; swing site saves ~$2.5M combined across Durham & Bridgeport (PDF pp. 50, 61).",
            "transition_policy_detail": "1-year swing occupancy during 2029-30; post-2030 community lease exploration; playground open after hours.",
            "board_vote_status": "Proposed; School Board vote expected early 2027",
            "source_file": source_name,
            "pdf_page": "41; 50; 61-62",
            "table_ref": "Future Building Use (report p. 48); FAQ Q29-Q35 (report pp. 59-60)",
        },
    ]
    rows.extend(milestone_rows)

    df = pd.DataFrame(rows)
    for col in ("boundary_change_num", "impacted_students_headcount"):
        df[col] = df[col].astype("Int64")
    return df


def extract_closure_report_claims(
    closure_pdf_path: Path = CLOSURE_REPORT_PATH,
    faq_pdf_path: Path = FAQ_PDF_PATH,
    art_rutkin_profile_path: Path = ART_RUTKIN_PROFILE_PATH,
    forecast_2026_27_path: Path = FORECAST_2026_27_PATH,
) -> dict[str, Any]:
    """Extract and PDF-verify every quantitative claim in ClosureBoundaryReport11526.pdf."""
    page_texts = _extract_page_texts(closure_pdf_path)
    norm_texts = [_clean_whitespace(t) for t in page_texts]

    with pdfplumber.open(closure_pdf_path) as pdf:
        p8_table = pdf.pages[7].extract_tables()[0]
        p40_table = pdf.pages[39].extract_tables()[0]
        p41_table = pdf.pages[40].extract_tables()[0]
        p54_proj_table = pdf.pages[53].extract_tables()[0]

    faq_reader = pypdf.PdfReader(faq_pdf_path)
    faq_p1 = _clean_whitespace(faq_reader.pages[0].extract_text() or "")
    faq_p2 = _clean_whitespace(faq_reader.pages[1].extract_text() or "")
    ar_reader = pypdf.PdfReader(art_rutkin_profile_path)
    ar_p1 = _clean_whitespace(ar_reader.pages[0].extract_text() or "")
    fc_reader = pypdf.PdfReader(forecast_2026_27_path)
    fc_p2 = _clean_whitespace(fc_reader.pages[1].extract_text() or "")
    fc_p34 = _clean_whitespace(fc_reader.pages[33].extract_text() or "")
    fc_p36 = _clean_whitespace(fc_reader.pages[35].extract_text() or "")

    # Verify key cross-document facts
    assert "about 12,000 students to about 10,000" in faq_p1
    assert "over 600 additional elementary students" in faq_p2
    assert "Student Enrollment 365" in ar_p1
    assert "Median class size. 22" in ar_p1
    assert "lost 876 students (16.0 percent)" in fc_p2
    assert "4,523" in fc_p34 and "4,523" in fc_p36

    # Build parsed table payloads so claims contain exact parsed metrics
    p8_schools = [
        {
            "school": normalize_school_name(r[0] or ""),
            "nov_2026_enrollment": _parse_int((r[1] or "").splitlines()[0]),
            "capacity": _parse_int(r[2]),
            "utilization_pct": _parse_float(r[3]),
            "headroom": (_parse_int(r[2]) or 0) - (_parse_int((r[1] or "").splitlines()[0]) or 0),
        }
        for r in p8_table[1:]
    ]
    p40_costs = {_clean_whitespace(r[0] or ""): _parse_int(r[1]) for r in p40_table[1:]}
    p41_bonds = [
        {
            "school": _clean_whitespace(r[0] or ""),
            "bond_2016_spent": _parse_int(r[1]),
            "bond_2025_spent_to_date": _parse_int(r[2]),
            "total_spent_10yr": _parse_int(r[3]),
            "bond_2025_promised": _parse_int(r[4]),
            "total_planned": _parse_int(r[5]),
        }
        for r in p41_table[3:]
    ]
    p54_projections = [
        {
            "school": normalize_school_name(r[0] or ""),
            "2028-29": _parse_int(r[1]),
            "2029-30": _parse_int(r[2]),
            "2030-31": _parse_int(r[3]),
            "2031-32": _parse_int(r[4]),
            "2032-33": _parse_int(r[5]),
            "2033-34": _parse_int(r[6]),
            "2034-35": _parse_int(r[7]),
            "2035-36": _parse_int(r[8]),
            "2036-37": _parse_int(r[9]),
            "utilization_2036_37_pct": _parse_float(r[10]),
            "twi_retention_adjusted_2034_to_2037": "*" in (r[10] or ""),
        }
        for r in p54_proj_table[1:]
    ]

    claims: list[dict[str, Any]] = [
        {
            "claim_id": "enr_01_peak_to_2026_decline",
            "category": "districtwide_enrollment_trend",
            "claim_summary": "Districtwide enrollment declined from ~12,500 in 2018 (exact 12,552 in 2017-18) to ~10,400 in Nov 2026 (exact 10,447 in 2026-27), a loss of ~2,100 students (~17%) in 8 years.",
            "quoted_text": "declined from a peak of approximately 12,500 students in 2018 to approximately 10,400 today, a decrease of 2,100 students, or about 17%, in eight years.",
            "verify_substring": "approximately 12,500 students in 2018 to approximately 10,400 today",
            "metrics": {"peak_approx": 12500, "current_approx": 10400, "drop_approx": 2100, "drop_pct_approx": 17.0, "years": 8},
            "source_file": closure_pdf_path.name,
            "pdf_page": 3,
            "report_page": 1,
            "extraction_method": "pdf_text",
            "cross_check_note": "Consistent with p. 6 chart (12,552 in 2017-18 -> 10,447 in 2026-27 = -2,105 / -16.8%); note FAQ p. 51 generalizes as ~12,000 to ~10,000.",
        },
        {
            "claim_id": "enr_02_chart_2017_vs_2026_by_level",
            "category": "districtwide_enrollment_trend",
            "claim_summary": "Enrollment Change 2017-18 vs 2026-27 bar chart: Elementary 5,635->4,343 (-1,292 / -22.9%), Middle 2,837->2,525 (-312 / -11.0%), High 4,080->3,579 (-501 / -12.3%), Overall 12,552->10,447 (-2,105 / -16.8%).",
            "quoted_text": "Enrollment Change: 2017-18 vs. 2026-27 (embedded bar chart)",
            "verify_substring": "elementary level, at this time",
            "metrics": {
                "2017-18": CHART_IMAGE_METRICS["p06_enrollment_change_bar"]["2017-18"],
                "2026-27": CHART_IMAGE_METRICS["p06_enrollment_change_bar"]["2026-27"],
                "elementary_diff": 4343 - 5635,
                "middle_diff": 2525 - 2837,
                "high_diff": 3579 - 4080,
                "overall_diff": 10447 - 12552,
            },
            "source_file": closure_pdf_path.name,
            "pdf_page": 6,
            "report_page": 4,
            "extraction_method": "embedded_chart_image",
            "cross_check_note": "Bar chart Elementary 2026-27 is 4,343 vs sum of 11 neighborhood schools on p. 8 (4,338); diff of 5.",
        },
        {
            "claim_id": "enr_03_2019_to_2025_demographer_k5_drop",
            "category": "districtwide_enrollment_trend",
            "claim_summary": "From 2019-20 to 2025-26, district enrolled 1,546 (-12.6%) fewer K-12 students, led by K-5 losing 876 students (-16.0%), 6-8 losing 398 (-13.6%), and 9-12 losing 272 (-7.0%).",
            "quoted_text": "The District enrolled 1,546 (12.6 percent) fewer students in 2025–26 than in 2019–20. The largest numeric and percentage decline during the period was among grades K–5, which lost 876 students (16.0 percent). Grades 6–8 lost 398 students (13.6 percent). The smallest numeric and percentage decline was a loss of 272 students (7.0 percent) in grades 9-12.",
            "verify_substring": "which lost 876 students (16.0 percent)",
            "metrics": {
                "k12_drop": -1546,
                "k12_drop_pct": -12.6,
                "k5_drop": -876,
                "k5_drop_pct": -16.0,
                "ms_6_8_drop": -398,
                "ms_6_8_drop_pct": -13.6,
                "hs_9_12_drop": -272,
                "hs_9_12_drop_pct": -7.0,
            },
            "source_file": closure_pdf_path.name,
            "pdf_page": 35,
            "report_page": 33,
            "extraction_method": "pdf_text",
            "cross_check_note": "Matches FLO Dec 19, 2025 Forecast Memo p. 2 verbatim (5,473 -> 4,597 K-5 = -876 / -16.0%).",
        },
        {
            "claim_id": "enr_04_faq_10yr_drop_and_forecast",
            "category": "districtwide_enrollment_trend",
            "claim_summary": "FAQ states enrollment decreased from ~12,000 to ~10,000 over past 10 years and is predicted to drop over 800 more students in next 10 years.",
            "quoted_text": "enrollment has decreased from about 12,000 students to about 10,000 students over the past ten years, and it is predicted to drop by over 800 students more in the next ten years.",
            "verify_substring": "drop by over 800 students more in the next ten years",
            "metrics": {"past_approx_start": 12000, "past_approx_end": 10000, "next_10yr_drop_gt": 800},
            "source_file": closure_pdf_path.name,
            "pdf_page": 51,
            "report_page": 49,
            "extraction_method": "pdf_text",
            "cross_check_note": "Also appears on p. 1 of ttsd_Community_Boundary_Update_FAQ.pdf; aligns with FLO Dec 2025 middle scenario K-12 loss of 941 students (10,738 -> 9,797).",
        },
        {
            "claim_id": "enr_05_flo_10yr_scenarios_2025_2035",
            "category": "districtwide_enrollment_forecast",
            "claim_summary": "Reproduced FLO Figure 18 & Figure 20 projections (2025-26 base 10,738 K-12 / 4,597 K-5): 2035-36 K-12 High 10,482, Middle 9,797, Low 9,191 (Low K-5: 4,469 in 2026-27, 4,116 in 2029-31, 4,260 in 2035-36).",
            "quoted_text": "Figure 18 shows district-wide enrollment forecasts that are based on the December 2025 demographer report... Figure 20 is also from the December 2025 demographer report.",
            "verify_substring": "Figure 18 shows district-wide enrollment forecasts",
            "metrics": {
                "base_2025_26_k12": 10738,
                "base_2025_26_k5": 4597,
                "forecast_2035_36_k12_high": 10482,
                "forecast_2035_36_k12_middle": 9797,
                "forecast_2035_36_k12_low": 9191,
                "forecast_2026_27_k5_low": 4469,
                "forecast_2026_27_k5_middle": 4523,
            },
            "source_file": closure_pdf_path.name,
            "pdf_page": 37,
            "report_page": 35,
            "extraction_method": "embedded_chart_image",
            "cross_check_note": "Figure 18 (p. 37) and Figure 20 (p. 38) images match FLO Dec 2025 Forecast Memo pp. 31, 33; note Nov 2026 actuals (4,338 / 4,343 K-5) fell ~126-185 students below even FLO's 2026-27 Low/Middle K-5 forecasts.",
        },
        {
            "claim_id": "birth_01_ttsd_resident_birth_decline",
            "category": "births_and_demographics",
            "claim_summary": "Births to TTSD residents fell for nine consecutive years from 1,114 in 2013-14 to a low of 849 in 2022-23, with preliminary OHA increase to 891 in 2024-25 (2030-31 K cohort).",
            "quoted_text": "The number of births to TTSD residents fell each year for nine consecutive years, from 1,114 in 2013–14 to a low of 849 in 2022–23. Preliminary birth totals from the Oregon Health Authority (OHA) reveal a modest increase to 891 in 2024–25, the cohort eligible to enroll in K in 2030–31.",
            "verify_substring": "from 1,114 in 2013–14 to a low of 849 in 2022–23",
            "metrics": {
                "births_2013_14": 1114,
                "births_2022_23_low": 849,
                "consecutive_decline_years": 9,
                "births_2024_25_prelim": 891,
                "drop_peak_to_trough": 849 - 1114,
                "drop_peak_to_trough_pct": round((849 - 1114) / 1114 * 100, 2),
            },
            "source_file": closure_pdf_path.name,
            "pdf_page": 35,
            "report_page": 33,
            "extraction_method": "pdf_text",
            "cross_check_note": "Matches FLO Dec 2025 Forecast Memo p. 2 & Fig. 15 (p. 28) verbatim.",
        },
        {
            "claim_id": "birth_02_washco_live_births_chart",
            "category": "births_and_demographics",
            "claim_summary": "Washington County live births (OHA) declined from ~6.7k in 2017 to ~5.7k in 2024 and ~5.6k (Est.) in 2026.",
            "quoted_text": "Washington County Birth Rates (Total Live Births, OHA bar chart)",
            "verify_substring": "birth trends across Washington County over the past ten years",
            "metrics": CHART_IMAGE_METRICS["p05_washco_births"]["values"],
            "source_file": closure_pdf_path.name,
            "pdf_page": 5,
            "report_page": 3,
            "extraction_method": "embedded_chart_image",
            "cross_check_note": "Extracted from embedded PNG chart on PDF p. 5; cross-check against @psu-parser OHA workbook totals.",
        },
        {
            "claim_id": "demo_01_census_age_shift_2000_2020",
            "category": "births_and_demographics",
            "claim_summary": "2000-2020 Decennial Census: TTSD adults (18+) grew +19,835 (+37.1%), ages 5-17 grew +1,868 (+14.3%), under age 5 fell -33 (-0.6%); under-18 share fell 25.4% (2000) -> 24.4% (2010) -> 21.5% (2020).",
            "quoted_text": "added 19,835 residents (37.1 percent) ages 18 and older between 2000 and 2020. In comparison, the school-age population (ages five to 17) grew by 1,868 (14.3 percent), and the number of children under the age of five decreased by 33 (0.6 percent)... proportion of TTSD population under the age of 18 was 25.4 percent in 2000, 24.4 percent in 2010, and 21.5 percent in 2020.",
            "verify_substring": "added 19,835 residents (37.1 percent) ages 18 and older",
            "metrics": {
                "adult_18plus_change": 19835,
                "adult_18plus_pct": 37.1,
                "ages_5_17_change": 1868,
                "ages_5_17_pct": 14.3,
                "under_5_change": -33,
                "under_5_pct": -0.6,
                "under_18_share_2000_pct": 25.4,
                "under_18_share_2010_pct": 24.4,
                "under_18_share_2020_pct": 21.5,
                "peer_districts_compared": 11,
            },
            "source_file": closure_pdf_path.name,
            "pdf_page": 35,
            "report_page": 33,
            "extraction_method": "pdf_text",
            "cross_check_note": "Figure 5 bar chart on PDF p. 36 shows all 11 metro districts under-18 share.",
        },
        {
            "claim_id": "cap_01_methodology_and_target_utilization",
            "category": "capacity_and_utilization",
            "claim_summary": "Capacity deducts 4 operational set-aside classrooms (Reading, SPED resource, SPED learning center, WHAM PE), excludes portables, deducts Pre-K at 4 host schools, anticipates 4 bond remodels, and targets 70-90% utilization (and >400 students to reduce split-grade classes).",
            "quoted_text": "accounts for four classrooms that must be “set aside”... Ideally, schools would operate within a 70–90% utilization range... even when utilization is below 70%, there are still over 400 children in the building.",
            "verify_substring": "within a 70–90% utilization range",
            "metrics": {
                "operational_setaside_rooms": 4,
                "target_utilization_min_pct": 70,
                "target_utilization_max_pct": 90,
                "scale_benchmark_students": 400,
                "prek_host_schools": ["Alberta Rider", "Art Rutkin", "Metzger", "Tualatin"],
                "planned_construction_schools": ["Bridgeport", "Edward Byrom", "Durham", "Mary Woodward"],
            },
            "source_file": closure_pdf_path.name,
            "pdf_page": 7,
            "report_page": 5,
            "extraction_method": "pdf_text",
            "cross_check_note": "Differs from 2024 LRFP (which deducted only 2 operational rooms + 1 blanket future Pre-K room).",
        },
        {
            "claim_id": "cap_02_nov_2026_11_schools_table",
            "category": "capacity_and_utilization",
            "claim_summary": "Nov 2026 enrollment (4,338 total), functional capacity (5,850 total), and utilization (58%-106%; 5 schools <=67%), highlighting Alberta Rider at 290 students / 500 capacity / 58% utilization (210 unused seats).",
            "quoted_text": "Current utilization ranges from 58% to 106%. Several schools are operating well below the district’s desired utilization range, with five elementary schools at or below 67% utilization.",
            "verify_substring": "five elementary schools at or below 67% utilization",
            "metrics": {
                "utilization_min_pct": 58,
                "utilization_max_pct": 106,
                "schools_at_or_below_67pct": 5,
                "total_11_school_enrollment": sum(s["nov_2026_enrollment"] for s in p8_schools),
                "total_11_school_capacity": sum(s["capacity"] for s in p8_schools),
                "total_11_school_headroom": sum(s["headroom"] for s in p8_schools),
                "alberta_rider": next(s for s in p8_schools if s["school"] == "Alberta Rider"),
                "art_rutkin": next(s for s in p8_schools if s["school"] == "Art Rutkin"),
                "deer_creek": next(s for s in p8_schools if s["school"] == "Deer Creek"),
                "schools": p8_schools,
            },
            "source_file": closure_pdf_path.name,
            "pdf_page": 8,
            "report_page": 6,
            "extraction_method": "pdf_table",
            "cross_check_note": "Tualatin 363/600 = 60.5% is printed as 60%; Bridgeport 476 includes 269 TWI; Metzger 519 includes 262 TWI.",
        },
        {
            "claim_id": "cap_03_feeder_and_ms_imbalance",
            "category": "capacity_and_utilization",
            "claim_summary": "District has 3 middle schools and 2 high schools; Deer Creek and Art Rutkin are split elementary feeders; Twality MS currently serves >200 more students than Hazelbrook and Fowler.",
            "quoted_text": "with three middle schools and two high schools... Twality currently serves more than 200 students than Hazelbrook and Fowler",
            "verify_substring": "more than 200 students than Hazelbrook and Fowler",
            "metrics": {"middle_schools": 3, "high_schools": 2, "twality_excess_gt": 200},
            "source_file": closure_pdf_path.name,
            "pdf_page": 24,
            "report_page": 22,
            "extraction_method": "pdf_text",
            "cross_check_note": "Split-feeder discussion also on PDF p. 12 (report p. 10); matches FLO 2025-26 actuals (Twality 956 vs Fowler 776 / Hazelbrook 788 = +168 to +180, growing toward +200+ in 2026-27).",
        },
        {
            "claim_id": "cap_04_closure_candidate_disruption_comparison",
            "category": "closure_analysis",
            "claim_summary": "Step 1-2 candidate comparison: Alberta Rider & Mary Woodward disrupt <300 students; Deer Creek 300-499 (~140 more than ARE) and splits 2 more feeders; Mary Woodward ~40 more than ARE and splits 2 more feeders; CFT 500-699; others 700+.",
            "quoted_text": "Alberta Rider: Fewer than 300... Deer Creek: Impacts about 140 more students than Alberta Rider... Mary Woodward: Impacts about 40 more students than Alberta Rider",
            "verify_substring": "Impacts about 140 more students than Alberta Rider",
            "metrics": {
                "under_300_schools": ["Alberta Rider", "Mary Woodward"],
                "300_to_499_schools": ["Deer Creek"],
                "500_to_699_schools": ["Charles F. Tigard"],
                "700_plus_schools": ["Bridgeport", "Edward Byrom", "Durham", "Metzger", "Tualatin"],
                "deer_creek_extra_impacted_approx": 140,
                "mary_woodward_extra_impacted_approx": 40,
                "additional_split_feeders_if_dc_or_mw_closed": 2,
            },
            "source_file": closure_pdf_path.name,
            "pdf_page": 20,
            "report_page": 18,
            "extraction_method": "pdf_text",
            "cross_check_note": "Step 1 impact buckets on PDF p. 15 (report p. 13); Step 2 comparison on PDF p. 20 (report p. 18); FAQ p. 53 cites 700+ for Byrom and $25M bond at Woodward (p. 21).",
        },
        {
            "claim_id": "map_01_reassignment_headcounts_and_headroom",
            "category": "receiving_schools_and_headroom",
            "claim_summary": "Boundary changes move 502 counted K-3/K-2/K-1 students across 8 elementary shifts, including 154 Alberta Rider K-3 students (53 to Art Rutkin, which has 206 open seats; 101 to Deer Creek, which has 193 open seats and also sheds 77 to Tualatin for net +24).",
            "quoted_text": "Art Rutkin receives 53 current Alberta Rider students in 2028-29... Deer Creek receives 101 current Alberta Rider students in 2028-29... Deer Creek boundary: 77 students",
            "verify_substring": "Art Rutkin receives 53 current Alberta Rider students",
            "metrics": {
                "metzger_to_cft_k1": 74,
                "cft_to_woodward_approx": 77,
                "alberta_rider_to_art_rutkin_k3": 53,
                "alberta_rider_to_deer_creek_k3": 101,
                "alberta_rider_total_k3_movers": 154,
                "deer_creek_to_tualatin": 77,
                "bridgeport_to_tualatin_k2": 61,
                "bridgeport_to_byrom": 21,
                "tualatin_to_byrom": 38,
                "art_rutkin_nov2026_headroom": 625 - 419,
                "deer_creek_nov2026_headroom": 525 - 332,
                "deer_creek_net_k3_change": 101 - 77,
            },
            "source_file": closure_pdf_path.name,
            "pdf_page": 23,
            "report_page": 21,
            "extraction_method": "pdf_text",
            "cross_check_note": "Spans PDF pp. 23-25 and FAQ Q14 pp. 54-55. Note 53+101=154 out of 290 ARE Nov 2026 total reflects K-3 only (Gr 4-5 finish at ARE by Spring 2028).",
        },
        {
            "claim_id": "map_02_post_closure_projections_2028_to_2036",
            "category": "receiving_schools_and_headroom",
            "claim_summary": "Post-closure 10-school enrollment projections (2028-29 to 2036-37) and 2036-37 utilizations (66%-93%), with Art Rutkin reaching 493 (2028-29) -> 570 (2036-37, 91%) and Deer Creek reaching 388 -> 456 (87%); TWI projections assume 88% and 90% K-5 retention.",
            "quoted_text": "*Adjusted based on 88% and 90% TWI retention K-5.",
            "verify_substring": "88% and 90% TWI retention",
            "metrics": {
                "twi_retention_assumptions_pct": [88, 90],
                "total_2028_29_projected": sum(r["2028-29"] for r in p54_projections),
                "total_2036_37_projected": sum(r["2036-37"] for r in p54_projections),
                "schools": p54_projections,
            },
            "source_file": closure_pdf_path.name,
            "pdf_page": 54,
            "report_page": 52,
            "extraction_method": "pdf_table",
            "cross_check_note": "Post-closure total capacity across 10 schools is 5,350 -> 73.9% utilized in 2028-29 (3,953) and 78.5% in 2036-37 (4,198).",
        },
        {
            "claim_id": "fin_01_annual_closure_savings",
            "category": "financial_and_bond_claims",
            "claim_summary": "Estimated annual operational efficiencies from closing a 250-450 student school total $1,094,975 ('approximately $1 million annually' on p. 3): Site-Specific Roles $522,575 + Ratio-Based Positions $374,000 + Facility Operating Expenses $198,400.",
            "quoted_text": "Based on TTSD's estimates for a school serving 250–450 students, these potential efficiencies total approximately $1,094,975.",
            "verify_substring": "$1,094,975",
            "metrics": {
                "school_size_band_min": 250,
                "school_size_band_max": 450,
                "staffing_site_specific_usd": p40_costs["Staffing - Site Specific Roles"],
                "staffing_ratio_based_usd": p40_costs["Staffing - Ratio Based Positions"],
                "facility_operating_expenses_usd": p40_costs["Facility Operating Expenses"],
                "total_estimated_savings_usd": p40_costs["TOTAL"],
                "summary_approx_usd": 1000000,
            },
            "source_file": closure_pdf_path.name,
            "pdf_page": 40,
            "report_page": 38,
            "extraction_method": "pdf_table",
            "cross_check_note": "Report explicitly notes 'not all of these costs represent immediate or guaranteed budget savings'; summary on PDF p. 3 cites 'approximately $1 million annually'.",
        },
        {
            "claim_id": "fin_02_swing_site_bond_savings",
            "category": "financial_and_bond_claims",
            "claim_summary": "Using vacated Alberta Rider as a swing site for Durham (2028-29) and Bridgeport (2029-30) saves approximately $2.5 million in bond funds by avoiding temporary portables.",
            "quoted_text": "This approach also saves approximately $2.5 million in bond funds, by avoiding the installation of temporary portables",
            "verify_substring": "$2.5 million in bond funds",
            "metrics": {
                "durham_swing_year": "2028-29",
                "bridgeport_swing_year": "2029-30",
                "swing_duration_years": 2,
                "bond_savings_approx_usd": 2500000,
            },
            "source_file": closure_pdf_path.name,
            "pdf_page": 50,
            "report_page": 48,
            "extraction_method": "pdf_text",
            "cross_check_note": "Also repeated in FAQ Q29 on PDF p. 61 (report p. 59) and p. 3 ('two years').",
        },
        {
            "claim_id": "fin_03_2016_and_2025_bond_investments",
            "category": "financial_and_bond_claims",
            "claim_summary": "2016 & 2025 Bond table across all 11 schools: $99.25M spent (2016), $9.885M spent to date (2025), $109.135M spent over 10 years, $131.9M promised in 2025 bond, $231.15M total planned; Alberta Rider has $7.7M planned ($2.7M 2016 + $5.0M 2025 promised, $1.1M spent to date) vs >$26M at Bridgeport/Byrom/Durham/Woodward.",
            "quoted_text": "2016 and 2025 Bond Funds Facility Investments (table)",
            "verify_substring": "$231,150,000",
            "metrics": {"schools_and_total": p41_bonds},
            "source_file": closure_pdf_path.name,
            "pdf_page": 41,
            "report_page": 39,
            "extraction_method": "pdf_table",
            "cross_check_note": "Summarized into <$10M vs $20-30M buckets on PDF pp. 17-18; note Templeton 2025 Promised printed as '600,000' without '$' and Total Planned G = Col B + Col F.",
        },
        {
            "claim_id": "hist_01_2016_bond_and_river_terrace_context",
            "category": "historical_context",
            "claim_summary": "TTSD purchased Art Rutkin site in 2010; Tigard annexed River Terrace Aug 2011; 2015-16 committee projected >600 new elementary students in River Terrace by 2026; Oct 1, 2015 Alberta Rider had 587 (98%) & Deer Creek 600 (100%); Nov 2016 voters approved $291.3M bond.",
            "quoted_text": "demographers projected over 600 additional elementary students in River Terrace by 2026. As of October 1, 2015, Alberta Rider served 587 students (98% utilization) and Deer Creek served 600 students (100% utilization)... voters approved a $291.3 million bond measure.",
            "verify_substring": "$291.3 million bond measure",
            "metrics": {
                "site_purchase_year": 2010,
                "river_terrace_annex_date": "2011-08",
                "projected_river_terrace_students_gt": 600,
                "oct_2015_alberta_rider_enroll": 587,
                "oct_2015_alberta_rider_util_pct": 98,
                "oct_2015_deer_creek_enroll": 600,
                "oct_2015_deer_creek_util_pct": 100,
                "bond_2016_amount_usd": 291300000,
            },
            "source_file": closure_pdf_path.name,
            "pdf_page": 43,
            "report_page": 41,
            "extraction_method": "pdf_text",
            "cross_check_note": "Oct 2015 implied denominator 587/0.98 ≈ 599 -> 600 capacity for Alberta Rider and 600/1.00 = 600 for Deer Creek.",
        },
        {
            "claim_id": "class_01_split_grade_and_class_size_qualitative",
            "category": "class_sizes_and_split_grades",
            "claim_summary": "Closure Report asserts small/underutilized schools face higher likelihood of split-grade classes, class-size fluctuations, midyear hiring/classroom changes, and shared specialists/WHAM limitations, WITHOUT reporting numeric class-size averages or split-grade counts.",
            "quoted_text": "Smaller schools are more impacted by enrollment fluctuations, which can lead to split grade-level classrooms, less consistent access to teacher specialists, and staff sharing their time between multiple schools.",
            "verify_substring": "split grade-level classrooms",
            "metrics": {
                "numeric_class_size_reported_in_closure_report": False,
                "numeric_split_grade_count_reported_in_closure_report": False,
                "district_target_k5_students_per_station_lrfp": 25,
                "art_rutkin_2025_26_median_class_size_ode_profile": 22,
                "oregon_median_class_size_ode_profile": 23,
            },
            "source_file": closure_pdf_path.name,
            "pdf_page": 3,
            "report_page": 1,
            "extraction_method": "pdf_text",
            "cross_check_note": "Also on PDF pp. 7, 9, 51. Cross-checked against 2024 LRFP p. 22 (25 students/station goal) and ttsd_Art_Rutkin_Elementary_Profile.pdf p. 1 (median class size 22 vs OR avg 23; 2025-26 enrollment 365).",
        },
        {
            "claim_id": "timeline_01_transition_and_board_vote",
            "category": "timeline_and_governance",
            "claim_summary": "Timeline provides ~2 years planning: early outreach Nov 2026, campus tours Dec 2026 & May 2028, Board vote likely early 2027, K redirect & TWI phase-in 2027-28, full closure & boundary shifts 2028-29 (4 grades impacted instead of 5), 30-day check-in Oct 2028.",
            "quoted_text": "Instead of affecting five grade levels of students, it will only impact four, since next years’ kindergarteners will go directly to their new school... The school board will vote on boundary changes and closure in the coming months, likely early in 2027.",
            "verify_substring": "only impact four",
            "metrics": {
                "planning_horizon_years_approx": 2,
                "impacted_grade_levels_waiting_to_2028_29": 4,
                "impacted_grade_levels_if_closed_2027_28": 5,
                "post_opening_checkin_days": 30,
                "board_vote_expected": "early 2027",
            },
            "source_file": closure_pdf_path.name,
            "pdf_page": 55,
            "report_page": 53,
            "extraction_method": "pdf_text",
            "cross_check_note": "Transition dates from PDF pp. 4, 45-46, 55-56; FAQ p. 3 Q10.",
        },
    ]

    # Verify every text/table claim against actual extracted PDF text
    for claim in claims:
        pno = claim["pdf_page"]
        sub = claim.pop("verify_substring")
        verified = sub in norm_texts[pno - 1]
        if not verified:
            raise AssertionError(
                f"Claim {claim['claim_id']} failed PDF text verification on p.{pno}: {sub!r}"
            )
        claim["verified_in_pdf"] = verified

    return {
        "schema_version": 1,
        "primary_source_file": closure_pdf_path.name,
        "total_pdf_pages": len(page_texts),
        "cross_checked_sources": [
            faq_pdf_path.name,
            art_rutkin_profile_path.name,
            forecast_2026_27_path.name,
            LRFP_2024_PATH.name,
            ED_ADEQUACY_2024_PATH.name,
        ],
        "claims": claims,
    }


def run_all(
    output_dir: Path = PROCESSED_DIR,
    closure_pdf_path: Path = CLOSURE_REPORT_PATH,
    lrfp_pdf_path: Path = LRFP_2024_PATH,
    ed_adequacy_pdf_path: Path = ED_ADEQUACY_2024_PATH,
    faq_pdf_path: Path = FAQ_PDF_PATH,
    art_rutkin_profile_path: Path = ART_RUTKIN_PROFILE_PATH,
    forecast_2026_27_path: Path = FORECAST_2026_27_PATH,
) -> dict[str, Path]:
    """Parse all TTSD closure/capacity/boundary reports and write owned processed outputs."""
    output_dir.mkdir(parents=True, exist_ok=True)

    df_prelim = parse_prelim_2026_27_enrollment(closure_pdf_path=closure_pdf_path)
    df_caps = parse_school_capacities(
        closure_pdf_path=closure_pdf_path,
        lrfp_pdf_path=lrfp_pdf_path,
        ed_adequacy_pdf_path=ed_adequacy_pdf_path,
    )
    df_map = parse_closure_proposal_mapping(
        closure_pdf_path=closure_pdf_path,
        faq_pdf_path=faq_pdf_path,
    )
    claims_payload = extract_closure_report_claims(
        closure_pdf_path=closure_pdf_path,
        faq_pdf_path=faq_pdf_path,
        art_rutkin_profile_path=art_rutkin_profile_path,
        forecast_2026_27_path=forecast_2026_27_path,
    )

    outputs: dict[str, Path] = {}
    for stem, df in [
        ("prelim_2026_27_enrollment", df_prelim),
        ("school_capacities", df_caps),
        ("closure_proposal_mapping", df_map),
    ]:
        pq_path = output_dir / f"{stem}.parquet"
        csv_path = output_dir / f"{stem}.csv"
        df.to_parquet(pq_path, index=False)
        df.to_csv(csv_path, index=False)
        outputs[f"{stem}_parquet"] = pq_path
        outputs[f"{stem}_csv"] = csv_path

    claims_path = output_dir / "closure_report_claims.json"
    claims_path.write_text(json.dumps(claims_payload, indent=2) + "\n", encoding="utf-8")
    outputs["closure_report_claims_json"] = claims_path
    return outputs


if __name__ == "__main__":
    written = run_all()
    for k, p in written.items():
        print(f"{k}: {p}")
