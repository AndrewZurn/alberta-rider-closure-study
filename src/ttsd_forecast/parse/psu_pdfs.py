from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import pandas as pd
import pdfplumber

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, GRADES_K5, PROCESSED_DIR, RAW_DIR

logger = logging.getLogger(__name__)

PSU_DIR = RAW_DIR / "psu_forecasts"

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

SCHOOL_ALIAS_MAP: dict[str, tuple[str, str | None]] = {
    "alberta rider": ("Alberta Rider", None),
    "alberta rider es": ("Alberta Rider", None),
    "art rutkin": ("Art Rutkin", None),
    "art rutkin es": ("Art Rutkin", None),
    "bridgeport": ("Bridgeport", "Neighborhood"),
    "bridgeport es": ("Bridgeport", "Neighborhood"),
    "bridgeport immersion": ("Bridgeport", "TWI"),
    "bridgeport es twi": ("Bridgeport", "TWI"),
    "bridgeport twi": ("Bridgeport", "TWI"),
    "byrom": ("Edward Byrom", None),
    "byrom es": ("Edward Byrom", None),
    "edward byrom": ("Edward Byrom", None),
    "c.f. tigard": ("Charles F. Tigard", None),
    "c.f.tigard": ("Charles F. Tigard", None),
    "c.f. tigard es": ("Charles F. Tigard", None),
    "c.f.tigard es": ("Charles F. Tigard", None),
    "cf tigard": ("Charles F. Tigard", None),
    "cf tigard es": ("Charles F. Tigard", None),
    "charles f. tigard": ("Charles F. Tigard", None),
    "deer creek": ("Deer Creek", None),
    "deer creek es": ("Deer Creek", None),
    "durham": ("Durham", None),
    "durham es": ("Durham", None),
    "mary woodward": ("Mary Woodward", None),
    "mary woodward es": ("Mary Woodward", None),
    "woodward": ("Mary Woodward", None),
    "metzger": ("Metzger", "Neighborhood"),
    "metzger es": ("Metzger", "Neighborhood"),
    "metzger immersion": ("Metzger", "TWI"),
    "metzger es twi": ("Metzger", "TWI"),
    "metzger twi": ("Metzger", "TWI"),
    "templeton": ("James Templeton", None),
    "templeton es": ("James Templeton", None),
    "james templeton": ("James Templeton", None),
    "tualatin": ("Tualatin", None),
    "tualatin es": ("Tualatin", None),
    "tualatin elem.": ("Tualatin", None),
    "tigard-tualatin virtual academy (k-5)": ("Tigard-Tualatin Virtual Academy", None),
    "ttva (k-5)": ("Tigard-Tualatin Virtual Academy", None),
}

ELEMENTARY_TOTAL_LABELS = {
    "elementary totals",
    "elementary total",
    "k-5 total",
    "k-5 totals",
    "elementaries",
}

VINTAGE_META_BY_FILENAME: dict[str, tuple[str, int, str]] = {
    "ttsd_Enrollment_Forecast_2016-2017_to_2025-2026.pdf": (
        "2015-16",
        2015,
        "2016-17 to 2025-26",
    ),
    "ttsd_Enrollment_Forecast_2017-2018_to_2026-2027.pdf": (
        "2016-17",
        2016,
        "2017-18 to 2026-27",
    ),
    "ttsd_Enrollment_Forecast_2018-2019_to_2027-2028.pdf": (
        "2017-18",
        2017,
        "2018-19 to 2027-28",
    ),
    "ttsd_Enrollment_Forecast_2018-2019_to_2027-2028_Spring_Update.pdf": (
        "2017-18_Spring_Update",
        2017,
        "2018-19 to 2027-28 (Spring Update)",
    ),
    "ttsd_Enrollment_Forecast_2019-2020_to_2028-2029.pdf": (
        "2018-19",
        2018,
        "2019-20 to 2028-29",
    ),
    "ttsd_Enrollment_Forecast_2020-2021_to_2029-2030.pdf": (
        "2019-20",
        2019,
        "2020-21 to 2029-30",
    ),
    "ttsd_Enrollment_Forecast_2021-2022_to_2030-2031.pdf": (
        "2020-21",
        2020,
        "2021-22 to 2030-31",
    ),
    "ttsd_Enrollment_Forecast_2022-2023_to_2031-2032.pdf": (
        "2021-22",
        2021,
        "2022-23 to 2031-32",
    ),
    "ttsd_Enrollment_Forecast_2023-2024_to_2032-2033.pdf": (
        "2022-23",
        2022,
        "2023-24 to 2032-33",
    ),
    "ttsd_Enrollment_Forecast_2024-2025_to_2033-2034.pdf": (
        "2023-24",
        2023,
        "2024-25 to 2033-34",
    ),
    "ttsd_Enrollment_Forecast_2025-2026_to_2034-2035.pdf": (
        "2024-25",
        2024,
        "2025-26 to 2034-35",
    ),
    "ttsd_Enrollment_Forecast_2026-2027_to_2035-2036.pdf": (
        "2025-26",
        2025,
        "2026-27 to 2035-36",
    ),
}


@dataclass(frozen=True)
class PdfMeta:
    source_file: str
    vintage_year: str
    vintage_fall_year: int
    report_label: str
    forecast_author: str


def normalize_text(text: str) -> str:
    return text.translate(DASH_TRANSLATION)


def parse_school_year(tok: str) -> tuple[str, int]:
    """Normalize '2016-17' or '16-17' to ('2016-17', 2016)."""
    clean = normalize_text(tok).strip()
    m4 = re.fullmatch(r"(20\d{2})-(\d{2})", clean)
    if m4:
        fall = int(m4.group(1))
        return f"{fall}-{m4.group(2)}", fall
    m2 = re.fullmatch(r"(\d{2})-(\d{2})", clean)
    if m2:
        fall = 2000 + int(m2.group(1))
        return f"{fall}-{m2.group(2)}", fall
    raise ValueError(f"Unrecognized school-year token: {tok!r}")


def parse_int_token(tok: str) -> int:
    clean = normalize_text(tok).strip().replace(",", "")
    return int(clean)


def canonicalize_school(raw_label: str) -> tuple[str, str | None] | None:
    """Map raw PDF school label to (canonical_school_name, component_tag)."""
    clean = normalize_text(raw_label).strip()
    clean = re.sub(r"[*†]+$", "", clean).strip()
    clean = re.sub(r"\s+", " ", clean)
    key = clean.lower()
    if key in SCHOOL_ALIAS_MAP:
        return SCHOOL_ALIAS_MAP[key]
    return None


def detect_pdf_meta(pdf_path: Path, pdf: pdfplumber.PDF) -> PdfMeta:
    if pdf_path.name not in VINTAGE_META_BY_FILENAME:
        raise ValueError(f"Unexpected PDF filename in psu_forecasts: {pdf_path.name}")
    vintage_year, vintage_fall_year, report_label = VINTAGE_META_BY_FILENAME[pdf_path.name]

    front_text = "\n".join(
        normalize_text(pdf.pages[i].extract_text() or "") for i in range(min(4, len(pdf.pages)))
    )
    if "FLO Analytics" in front_text or "flo-analytics.com" in front_text:
        author = "FLO Analytics"
    elif "Population Research Center" in front_text or "Portland State" in front_text:
        author = "PSU Population Research Center"
    else:
        raise ValueError(f"Could not determine forecast_author from {pdf_path.name}")

    return PdfMeta(
        source_file=pdf_path.name,
        vintage_year=vintage_year,
        vintage_fall_year=vintage_fall_year,
        report_label=report_label,
        forecast_author=author,
    )


def _page_lines(page: pdfplumber.page.Page) -> list[str]:
    txt = normalize_text(page.extract_text(layout=True) or "")
    return [line.rstrip() for line in txt.splitlines() if line.strip()]


def _word_rows(page: pdfplumber.page.Page, y_tol: float = 3.0) -> list[list[dict[str, object]]]:
    """Group page words into visual rows sorted top-to-bottom, left-to-right."""
    words = page.extract_words(keep_blank_chars=False, x_tolerance=2, y_tolerance=2)
    for w in words:
        w["text"] = normalize_text(w["text"])
        w["x_mid"] = 0.5 * (w["x0"] + w["x1"])
    words.sort(key=lambda w: (w["top"], w["x0"]))
    rows: list[list[dict[str, object]]] = []
    for w in words:
        if not rows or abs(w["top"] - rows[-1][0]["top"]) > y_tol:
            rows.append([w])
        else:
            rows[-1].append(w)
    for row in rows:
        row.sort(key=lambda w: w["x0"])
    return rows


def _extract_title_from_lines(lines: list[str], patterns: Iterable[str]) -> str | None:
    joined_pairs: list[str] = []
    for idx, line in enumerate(lines):
        stripped = " ".join(line.split())
        joined_pairs.append(stripped)
        if idx + 1 < len(lines):
            joined_pairs.append(f"{stripped} {' '.join(lines[idx + 1].split())}")
    for pat in patterns:
        for candidate in joined_pairs:
            if re.search(pat, candidate, re.IGNORECASE):
                return candidate
    return None


def _assign_tokens_to_columns(
    row_words: list[dict[str, object]],
    col_centers: list[float],
    max_dist: float = 28.0,
) -> list[str | None]:
    """Map numeric/symbol tokens in a row to nearest column center."""
    assigned: list[str | None] = [None] * len(col_centers)
    for w in row_words:
        xm = float(w["x_mid"])
        best_idx = min(range(len(col_centers)), key=lambda i: abs(col_centers[i] - xm))
        if abs(col_centers[best_idx] - xm) <= max_dist:
            tok = str(w["text"]).strip()
            if assigned[best_idx] is None:
                assigned[best_idx] = tok
            else:
                assigned[best_idx] = f"{assigned[best_idx]} {tok}"
    return assigned


def _find_grade_header_row(
    rows: list[list[dict[str, object]]],
    start_idx: int = 0,
) -> tuple[int, list[tuple[str, int, float]]] | None:
    """Find a row containing school-year headers like '2016-17 ...' after 'Grade'."""
    for idx in range(start_idx, len(rows)):
        row = rows[idx]
        texts = [str(w["text"]).strip() for w in row]
        sy_cols: list[tuple[str, int, float]] = []
        for w in row:
            t = str(w["text"]).strip()
            if re.fullmatch(r"20\d{2}-\d{2}", t):
                sy, fy = parse_school_year(t)
                sy_cols.append((sy, fy, float(w["x_mid"])))
        if len(sy_cols) >= 5 and any(t.lower() == "grade" for t in texts):
            # Support 2021-22 Figure 23/24 where '2019-20' sits on row above 'Actual'
            if idx > 0:
                for w in row:
                    if str(w["text"]).strip().lower() == "actual":
                        ax = float(w["x_mid"])
                        if any(abs(c[2] - ax) < 15.0 for c in sy_cols):
                            continue
                        for w_up in rows[idx - 1]:
                            tu = str(w_up["text"]).strip()
                            if re.fullmatch(r"20\d{2}-\d{2}", tu) and abs(float(w_up["x_mid"]) - ax) < 15.0:
                                sy, fy = parse_school_year(tu)
                                sy_cols.append((sy, fy, float(w_up["x_mid"])))
                                break
            sy_cols.sort(key=lambda c: c[2])
            return idx, sy_cols
    return None


def _parse_grade_table_on_page(
    meta: PdfMeta,
    page: pdfplumber.page.Page,
    page_num: int,
    table_title: str,
    scenario: str,
    actual_years: set[int],
) -> tuple[list[dict[str, object]], dict[int, dict[str, int]]]:
    """Parse a district-wide grade-level forecast table and verify K..5 and K..12 totals."""
    rows = _word_rows(page)
    hdr_info = _find_grade_header_row(rows)
    if hdr_info is None:
        raise ValueError(f"Missing grade header row in {meta.source_file} p.{page_num} ({table_title})")
    hdr_idx, sy_cols = hdr_info
    col_centers = [c[2] for c in sy_cols]
    grade_hdr_x = next(
        (float(w["x_mid"]) for w in rows[hdr_idx] if str(w["text"]).strip().lower() == "grade"),
        col_centers[0] - 50.0,
    )

    grade_rows: dict[str, list[int]] = {}
    summary_rows: dict[str, list[int]] = {}
    grade_x_max = col_centers[0] - 12.0

    for row in rows[hdr_idx + 1 :]:
        row_text = " ".join(str(w["text"]) for w in row)
        if any(
            stop in row_text.lower()
            for stop in ["population research center", "notes", "sources", "5 year change", "annual change"]
        ):
            if "K5" in summary_rows or "K-5" in summary_rows:
                break

        left_tokens = [
            str(w["text"]).strip()
            for w in row
            if float(w["x_mid"]) < grade_x_max
            and not (re.fullmatch(r"A-\d+", str(w["text"]).strip()) and float(w["x_mid"]) < grade_hdr_x - 20.0)
        ]
        if not left_tokens:
            continue
        label = " ".join(left_tokens).strip()
        norm_label = label.upper().replace(" ", "")

        assigned = _assign_tokens_to_columns(row, col_centers, max_dist=25.0)
        if any(a is None for a in assigned):
            # Ignore non-data rows (e.g., footnote or header spill)
            continue
        try:
            vals = [parse_int_token(str(a)) for a in assigned]
        except ValueError:
            continue

        if norm_label in {"K", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12"}:
            grade_rows[norm_label] = vals
        elif norm_label in {"K-5", "K5"}:
            summary_rows["K-5"] = vals
        elif norm_label in {"6-8"}:
            summary_rows["6-8"] = vals
        elif norm_label in {"9-12"}:
            summary_rows["9-12"] = vals
        elif norm_label in {"TOTAL", "K-12"}:
            summary_rows["TOTAL"] = vals

    missing_grades = [g for g in [*GRADES_K5, "6", "7", "8", "9", "10", "11", "12"] if g not in grade_rows]
    if missing_grades or "K-5" not in summary_rows:
        raise ValueError(
            f"Incomplete grade table in {meta.source_file} p.{page_num} ({table_title}): "
            f"missing_grades={missing_grades}, summary={list(summary_rows)}"
        )

    # Strict mathematical fidelity verification for every column
    records: list[dict[str, object]] = []
    k5_by_fall_year: dict[int, int] = {}
    for col_i, (sy, fy, _) in enumerate(sy_cols):
        sum_k5 = sum(grade_rows[g][col_i] for g in GRADES_K5)
        printed_k5 = summary_rows["K-5"][col_i]
        diff_k5 = sum_k5 - printed_k5
        if abs(diff_k5) > 1:
            raise AssertionError(
                f"K-5 sum mismatch in {meta.source_file} p.{page_num} ({scenario}, {sy}): "
                f"sum(K..5)={sum_k5} vs printed K-5={printed_k5}"
            )
        if diff_k5 != 0:
            logger.warning(
                "Rounding diff ±1 in %s p.%d (%s, %s): sum(K..5)=%d vs printed=%d",
                meta.source_file,
                page_num,
                scenario,
                sy,
                sum_k5,
                printed_k5,
            )

        if "6-8" in summary_rows:
            sum_ms = sum(grade_rows[g][col_i] for g in ("6", "7", "8"))
            if abs(sum_ms - summary_rows["6-8"][col_i]) > 1:
                raise AssertionError(
                    f"6-8 sum mismatch in {meta.source_file} p.{page_num} ({scenario}, {sy})"
                )
        if "9-12" in summary_rows:
            sum_hs = sum(grade_rows[g][col_i] for g in ("9", "10", "11", "12"))
            if abs(sum_hs - summary_rows["9-12"][col_i]) > 1:
                raise AssertionError(
                    f"9-12 sum mismatch in {meta.source_file} p.{page_num} ({scenario}, {sy})"
                )
        if "TOTAL" in summary_rows and "6-8" in summary_rows and "9-12" in summary_rows:
            tot_sum = printed_k5 + summary_rows["6-8"][col_i] + summary_rows["9-12"][col_i]
            if abs(tot_sum - summary_rows["TOTAL"][col_i]) > 1:
                raise AssertionError(
                    f"K-12 sum mismatch in {meta.source_file} p.{page_num} ({scenario}, {sy}): "
                    f"{tot_sum} vs {summary_rows['TOTAL'][col_i]}"
                )

        is_actual = fy in actual_years or fy <= meta.vintage_fall_year
        horizon_h = fy - meta.vintage_fall_year
        k5_by_fall_year[fy] = printed_k5

        for grade in [*GRADES_K5, "K5_TOTAL"]:
            val = printed_k5 if grade == "K5_TOTAL" else grade_rows[grade][col_i]
            note = f"rounding_diff={diff_k5:+d}" if (grade == "K5_TOTAL" and diff_k5 != 0) else ""
            records.append(
                {
                    "vintage_year": meta.vintage_year,
                    "vintage_fall_year": meta.vintage_fall_year,
                    "forecast_author": meta.forecast_author,
                    "scenario": scenario,
                    "target_school_year": sy,
                    "target_fall_year": fy,
                    "horizon_h": horizon_h,
                    "canonical_school_name": "District Total",
                    "grade": grade,
                    "predicted_enrollment": val,
                    "is_actual": is_actual,
                    "source_file": meta.source_file,
                    "pdf_page": page_num,
                    "table_title": table_title,
                    "notes": note,
                }
            )

    return records, {meta.vintage_fall_year: k5_by_fall_year}


def _find_school_header_cols(
    rows: list[list[dict[str, object]]],
) -> tuple[int, list[tuple[str, int, float]]] | None:
    """Find school-year columns in individual-school tables (supports 1-line or 2-line wrapped headers)."""
    for idx, row in enumerate(rows):
        texts = [str(w["text"]).strip() for w in row]
        has_school_here = any(t.lower() in {"school", "school name"} for t in texts)
        # Support 2021-22 Figure 16 wrapped headers: row has '2021-' prefixes, row+1 has 'School' and '22'
        has_wrapped_next = (
            not has_school_here
            and idx + 1 < len(rows)
            and any(str(w["text"]).strip().lower() in {"school", "school name"} for w in rows[idx + 1])
            and sum(1 for w in row if re.fullmatch(r"20\d{2}-", str(w["text"]).strip())) >= 4
        )
        if not has_school_here and not has_wrapped_next:
            continue

        # Identify x-positions of any trailing Change column (title rows excluded: check up to 2 header lines above)
        change_xs = [
            float(w["x_mid"])
            for r in rows[max(0, idx - 2) : idx + 1]
            for w in r
            if (
                str(w["text"]).strip().lower() == "change"
                or re.fullmatch(r"20\d{2}-\d{2}-", str(w["text"]).strip())
                or (r is row and str(w["text"]).strip().lower() == "to")
            )
            and float(w["x_mid"]) > 400.0
        ]

        def _is_change_col(xm: float) -> bool:
            return any(abs(xm - cx) < 25.0 for cx in change_xs)

        if has_school_here:
            sy_cols: list[tuple[str, int, float]] = []
            for w in row:
                t = str(w["text"]).strip()
                xm = float(w["x_mid"])
                if re.fullmatch(r"20\d{2}-\d{2}", t) and not _is_change_col(xm):
                    sy, fy = parse_school_year(t)
                    sy_cols.append((sy, fy, xm))
            if len(sy_cols) >= 2:
                sy_cols.sort(key=lambda c: c[2])
                if len(sy_cols) >= 3 and sy_cols[-1][0] == sy_cols[-2][0]:
                    sy_cols = sy_cols[:-1]
                return idx, sy_cols

        if has_wrapped_next:
            row_next = rows[idx + 1]
            combined_cols: list[tuple[str, int, float]] = []
            for w in row_next:
                t = str(w["text"]).strip()
                xm = float(w["x_mid"])
                if _is_change_col(xm):
                    continue
                if re.fullmatch(r"20\d{2}-\d{2}", t):
                    sy, fy = parse_school_year(t)
                    combined_cols.append((sy, fy, xm))
                elif re.fullmatch(r"\d{2}", t):
                    matches = [
                        w_up
                        for w_up in row
                        if re.fullmatch(r"20\d{2}-", str(w_up["text"]).strip())
                        and abs(float(w_up["x_mid"]) - xm) < 16.0
                    ]
                    if matches:
                        prefix = str(matches[0]["text"]).strip()
                        sy, fy = parse_school_year(f"{prefix}{t}")
                        combined_cols.append((sy, fy, xm))
            if len(combined_cols) >= 5:
                combined_cols.sort(key=lambda c: c[2])
                return idx + 1, combined_cols
    return None


def _parse_school_table_on_page(
    meta: PdfMeta,
    page: pdfplumber.page.Page,
    page_num: int,
    table_title: str,
    scenario: str,
    actual_years: set[int],
) -> tuple[list[dict[str, object]], dict[int, int]]:
    """Parse an individual school K-5 enrollment forecast table and verify school sum == Elementary Total."""
    rows = _word_rows(page)
    hdr_info = _find_school_header_cols(rows)
    if hdr_info is None:
        raise ValueError(f"Missing school header row in {meta.source_file} p.{page_num} ({table_title})")
    hdr_idx, sy_cols = hdr_info
    col_centers = [c[2] for c in sy_cols]
    first_num_x = col_centers[0] - 16.0

    school_component_vals: dict[tuple[str, str | None], list[int]] = {}
    elem_total_vals: list[int] | None = None

    for row in rows[hdr_idx + 1 :]:
        left_words = [w for w in row if float(w["x_mid"]) < first_num_x]
        if not left_words:
            continue
        raw_label = " ".join(str(w["text"]) for w in left_words).strip()
        norm_label = re.sub(r"[*†]+$", "", raw_label).strip().lower()
        norm_label = re.sub(r"\s+", " ", norm_label)

        if norm_label in ELEMENTARY_TOTAL_LABELS:
            assigned = _assign_tokens_to_columns(row, col_centers, max_dist=22.0)
            if any(a is None for a in assigned):
                raise ValueError(
                    f"Missing value on Elementary Total row in {meta.source_file} p.{page_num}: {assigned}"
                )
            elem_total_vals = [parse_int_token(str(a)) for a in assigned]
            break

        mapped = canonicalize_school(raw_label)
        if mapped is None:
            continue

        assigned = _assign_tokens_to_columns(row, col_centers, max_dist=22.0)
        vals: list[int] = []
        for a in assigned:
            if a is None or a in {"--", "-", "N/A"}:
                vals.append(0)
            else:
                vals.append(parse_int_token(str(a)))
        school_component_vals[mapped] = vals

    if elem_total_vals is None:
        raise ValueError(f"Could not find Elementary Total row in {meta.source_file} p.{page_num}")

    # Merge neighborhood + TWI/Immersion sub-rows per canonical school
    merged_schools: dict[str, list[int]] = {}
    component_notes: dict[str, list[tuple[str, list[int]]]] = {}
    for (canon_name, comp_tag), vals in school_component_vals.items():
        if canon_name not in merged_schools:
            merged_schools[canon_name] = list(vals)
        else:
            merged_schools[canon_name] = [a + b for a, b in zip(merged_schools[canon_name], vals)]
        if comp_tag is not None:
            component_notes.setdefault(canon_name, []).append((comp_tag, vals))

    # Strict school sum == printed Elementary Total check
    records: list[dict[str, object]] = []
    elem_total_by_fall_year: dict[int, int] = {}
    for col_i, (sy, fy, _) in enumerate(sy_cols):
        school_sum = sum(vals[col_i] for vals in merged_schools.values())
        printed_elem = elem_total_vals[col_i]
        diff = school_sum - printed_elem
        if abs(diff) > 1:
            raise AssertionError(
                f"School sum mismatch in {meta.source_file} p.{page_num} ({scenario}, {sy}): "
                f"sum(schools)={school_sum} vs printed Elementary Total={printed_elem}"
            )
        if diff != 0:
            logger.warning(
                "School sum ±1 diff in %s p.%d (%s, %s): sum=%d vs printed=%d",
                meta.source_file,
                page_num,
                scenario,
                sy,
                school_sum,
                printed_elem,
            )

        is_actual = fy in actual_years or fy <= meta.vintage_fall_year
        horizon_h = fy - meta.vintage_fall_year
        elem_total_by_fall_year[fy] = printed_elem

        for canon_name, vals in merged_schools.items():
            note = ""
            if canon_name in component_notes:
                parts = [f"{tag}={cvals[col_i]}" for tag, cvals in component_notes[canon_name]]
                note = " + ".join(parts)
            # In 2023-24 Figure 9/21, Art Rutkin was '--' in 2022-23 actual before opening Fall 2023
            if canon_name == "Art Rutkin" and vals[col_i] == 0 and is_actual:
                note = "School not yet open (opened Fall 2023)"
            records.append(
                {
                    "vintage_year": meta.vintage_year,
                    "vintage_fall_year": meta.vintage_fall_year,
                    "forecast_author": meta.forecast_author,
                    "scenario": scenario,
                    "target_school_year": sy,
                    "target_fall_year": fy,
                    "horizon_h": horizon_h,
                    "canonical_school_name": canon_name,
                    "grade": "K5_TOTAL",
                    "predicted_enrollment": vals[col_i],
                    "is_actual": is_actual,
                    "source_file": meta.source_file,
                    "pdf_page": page_num,
                    "table_title": table_title,
                    "notes": note,
                }
            )

        records.append(
            {
                "vintage_year": meta.vintage_year,
                "vintage_fall_year": meta.vintage_fall_year,
                "forecast_author": meta.forecast_author,
                "scenario": scenario,
                "target_school_year": sy,
                "target_fall_year": fy,
                "horizon_h": horizon_h,
                "canonical_school_name": "Elementary Total",
                "grade": "K5_TOTAL",
                "predicted_enrollment": printed_elem,
                "is_actual": is_actual,
                "source_file": meta.source_file,
                "pdf_page": page_num,
                "table_title": table_title,
                "notes": f"sum_diff={diff:+d}" if diff != 0 else "",
            }
        )

    return records, elem_total_by_fall_year


def _parse_2021_22_figure15_high(
    meta: PdfMeta,
    page: pdfplumber.page.Page,
    page_num: int,
) -> tuple[list[dict[str, object]], dict[int, int]]:
    """Extract High Series K5_TOTAL from Figure 15 (p.42) in the 2021-22 report."""
    rows = _word_rows(page)
    in_high = False
    sy_cols: list[tuple[str, int, float]] = []
    k5_vals: list[int] | None = None

    for idx, row in enumerate(rows):
        row_txt = " ".join(str(w["text"]) for w in row)
        if "HIGH SERIES" in row_txt.upper():
            in_high = True
            continue
        if not in_high:
            continue

        if any(str(w["text"]).strip().lower() == "grade" for w in row):
            change_xs = [
                float(w["x_mid"])
                for r in rows[max(0, idx - 3) : idx + 1]
                for w in r
                if str(w["text"]).strip().lower() == "change"
            ]
            cols: list[tuple[str, int, float]] = []
            seen_sys: set[str] = set()
            for w in row:
                t = str(w["text"]).strip()
                xm = float(w["x_mid"])
                if re.fullmatch(r"20\d{2}-\d{2}", t):
                    # Skip trailing Change columns ('Change' header aligned or repeated year)
                    if any(abs(xm - cx) < 25.0 for cx in change_xs) or t in seen_sys:
                        continue
                    seen_sys.add(t)
                    sy, fy = parse_school_year(t)
                    cols.append((sy, fy, xm))
            sy_cols = cols
            continue

        if sy_cols and row[0]["text"] in {"K-5", "K5"}:
            col_centers = [c[2] for c in sy_cols]
            assigned = _assign_tokens_to_columns(row, col_centers, max_dist=25.0)
            k5_vals = [parse_int_token(str(a)) for a in assigned]
            break

    if not sy_cols or k5_vals is None:
        raise ValueError(f"Failed to parse HIGH SERIES K-5 from {meta.source_file} p.{page_num}")

    records: list[dict[str, object]] = []
    k5_map: dict[int, int] = {}
    for col_i, (sy, fy, _) in enumerate(sy_cols):
        val = k5_vals[col_i]
        k5_map[fy] = val
        is_actual = fy <= 2019
        records.append(
            {
                "vintage_year": meta.vintage_year,
                "vintage_fall_year": meta.vintage_fall_year,
                "forecast_author": meta.forecast_author,
                "scenario": "High",
                "target_school_year": sy,
                "target_fall_year": fy,
                "horizon_h": fy - meta.vintage_fall_year,
                "canonical_school_name": "District Total",
                "grade": "K5_TOTAL",
                "predicted_enrollment": val,
                "is_actual": is_actual,
                "source_file": meta.source_file,
                "pdf_page": page_num,
                "table_title": "Figure 15 Tigard-Tualatin S.D. Enrollment by School Level, 2021-22 to 2030-31 (HIGH SERIES)",
                "notes": "Extracted from Figure 15; Figure 25 (p.57) erroneously duplicated Figure 24 Middle Series",
            }
        )
    return records, k5_map


def _parse_psu_calendar_births_page(
    meta: PdfMeta,
    page: pdfplumber.page.Page,
    page_num: int,
    table_title: str,
) -> list[dict[str, object]]:
    """Parse PSU 'Annual Births, 2000 to YYYY' chart caption/table (2020-21, 2021-22, 2022-23)."""
    lines = _page_lines(page)
    years: list[int] = []
    births: list[int] = []
    pending_years: list[int] = []

    for line in lines:
        s = " ".join(line.split())
        if s.startswith("Year "):
            pending_years = [int(tok) for tok in s.split()[1:] if re.fullmatch(r"20\d{2}", tok)]
        elif s.startswith("Births ") and pending_years:
            vals = [parse_int_token(tok) for tok in s.split()[1:]]
            if len(vals) != len(pending_years):
                raise ValueError(
                    f"Births count mismatch in {meta.source_file} p.{page_num}: {pending_years} vs {vals}"
                )
            years.extend(pending_years)
            births.extend(vals)
            pending_years = []

    if not years:
        raise ValueError(f"No calendar-year births extracted in {meta.source_file} p.{page_num}")

    records: list[dict[str, object]] = []
    for y, b in zip(years, births):
        records.append(
            {
                "vintage_year": meta.vintage_year,
                "vintage_fall_year": meta.vintage_fall_year,
                "forecast_author": meta.forecast_author,
                "record_type": "annual_births",
                "scenario": "Actual",
                "is_forecast": False,
                "school_year": "",
                "birth_year": str(y),
                "period_year": y,
                "geography": "District Total",
                "grade_group": "Births",
                "metric": "ttsd_births_calendar_year",
                "value": float(b),
                "unit": "births",
                "data_status": "district_demographer_reported",
                "source_file": meta.source_file,
                "pdf_page": page_num,
                "table_title": table_title,
                "notes": "PSU-PRC geocoded births to mothers residing inside TTSD boundary",
            }
        )
    return records


def _parse_psu_transfers_table(
    meta: PdfMeta,
    page: pdfplumber.page.Page,
    page_num: int,
    table_title: str,
) -> list[dict[str, object]]:
    """Parse PSU Inter-District Transfers and Open Enrollment table (Table 7 / Table 8)."""
    lines = _page_lines(page)
    current_sy: str | None = None
    current_fy: int | None = None
    records: list[dict[str, object]] = []

    for line in lines:
        s = " ".join(line.split())
        m_yr = re.fullmatch(r"(20\d{2}-\d{2})", s)
        if m_yr:
            current_sy, current_fy = parse_school_year(m_yr.group(1))
            continue
        if current_sy is None or current_fy is None:
            continue
        parts = s.split()
        if parts and parts[0] in {"K-5", "6-8", "9-12", "K-12"} and len(parts) == 7:
            gg = parts[0]
            metric_names = [
                ("idt_into_ttsd", parts[1]),
                ("idt_out_of_ttsd", parts[2]),
                ("idt_net", parts[3]),
                ("open_enroll_into_ttsd", parts[4]),
                ("open_enroll_out_of_ttsd", parts[5]),
                ("open_enroll_net", parts[6]),
            ]
            for mname, raw_v in metric_names:
                if raw_v.upper() == "N/A":
                    continue
                val = parse_int_token(raw_v)
                records.append(
                    {
                        "vintage_year": meta.vintage_year,
                        "vintage_fall_year": meta.vintage_fall_year,
                        "forecast_author": meta.forecast_author,
                        "record_type": "transfer_summary",
                        "scenario": "Actual",
                        "is_forecast": False,
                        "school_year": current_sy,
                        "birth_year": "",
                        "period_year": current_fy,
                        "geography": "District Total",
                        "grade_group": gg,
                        "metric": mname,
                        "value": float(val),
                        "unit": "students",
                        "data_status": "district_demographer_reported",
                        "source_file": meta.source_file,
                        "pdf_page": page_num,
                        "table_title": table_title,
                        "notes": "PSU-PRC inter-district transfers and Oregon open enrollment",
                    }
                )
    if not records:
        raise ValueError(f"No transfer rows parsed from {meta.source_file} p.{page_num}")
    return records


def _parse_flo_birth_and_k_tables(
    meta: PdfMeta,
    page_births: pdfplumber.page.Page,
    page_births_num: int,
    page_ratios: pdfplumber.page.Page,
    page_ratios_num: int,
) -> list[dict[str, object]]:
    """Parse FLO Figure 14/15 (Births + Middle K) and Figure 15/16 (Low/Middle/High K & Ratio to Births)."""
    records: list[dict[str, object]] = []

    # 1. Births & Middle K page (Figure 14 in 2023-24/2024-25; Figure 15 in 2025-26/2026-27)
    lines_b = _page_lines(page_births)
    title_b = _extract_title_from_lines(lines_b, [r"Figure\s+\d+:\s+District Births.*"]) or "District Births and Kindergarten Enrollment"

    birth_years: list[tuple[str, int]] = []
    birth_vals: list[int] = []
    school_years: list[tuple[str, int]] = []
    k_vals_mid: list[int] = []
    ratio_vals_mid: list[float] = []

    for line_idx, line in enumerate(lines_b):
        s = " ".join(line.split())
        prev_s = " ".join(lines_b[line_idx - 1].split()) if line_idx > 0 else ""
        if s.startswith("Birth Year") and not birth_years:
            toks = s.replace("Birth Year:", "").replace("Birth Year", "").strip().split()
            prev_toks = prev_s.split()
            if (
                len(prev_toks) >= 10
                and all(re.fullmatch(r"20\d{2}", t) for t in prev_toks)
                and len(toks) == len(prev_toks)
            ):
                # 2023-24 Figure 14 puts 2013..2027 on the line above 'Birth Year: 1,066 ...'
                for t in prev_toks:
                    end_y = int(t)
                    birth_years.append((f"{end_y - 1}-{str(end_y)[-2:]}", end_y - 1))
                birth_vals = [parse_int_token(t) for t in toks]
            else:
                for t in toks:
                    if re.fullmatch(r"20\d{2}", t):
                        end_y = int(t)
                        birth_years.append((f"{end_y - 1}-{str(end_y)[-2:]}", end_y - 1))
                    elif re.fullmatch(r"\d{2}-\d{2}", t):
                        sy, fy = parse_school_year(t)
                        birth_years.append((sy, fy))
        elif s.startswith("Births ") and birth_years and not birth_vals:
            toks = s.split()[1:]
            if len(toks) == len(birth_years):
                birth_vals = [parse_int_token(t) for t in toks]
        elif s.startswith("School Year"):
            toks = s.replace("School Year:", "").replace("School Year", "").strip().split()
            for t in toks:
                if re.fullmatch(r"20\d{2}", t):
                    fy = int(t)
                    school_years.append((f"{fy}-{str(fy + 1)[-2:]}", fy))
                elif re.fullmatch(r"\d{2}-\d{2}", t):
                    school_years.append(parse_school_year(t))
        elif s.startswith("Kindergarten") and school_years and not k_vals_mid:
            toks = s.replace("Kindergarten:", "").replace("Kindergarten", "").strip().split()
            if len(toks) == len(school_years):
                k_vals_mid = [parse_int_token(t) for t in toks]
        elif (s.startswith("Ratio to Births") or s.startswith("Ratio:")) and school_years and not ratio_vals_mid:
            toks = s.replace("Ratio to Births", "").replace("Ratio:", "").strip().split()
            if len(toks) == len(school_years):
                ratio_vals_mid = [float(t) for t in toks]

    if not (birth_years and birth_vals and school_years and k_vals_mid and ratio_vals_mid):
        raise ValueError(
            f"Incomplete FLO births/K figure in {meta.source_file} p.{page_births_num}"
        )

    is_resident_only_k = meta.vintage_fall_year in {2022, 2023}
    k_note = (
        "Resident kindergarten students attending TTSD (excludes out-of-district)"
        if is_resident_only_k
        else "Total TTSD kindergarten enrollment (includes out-of-district)"
    )

    for idx, ((by_str, by_start), b_val) in enumerate(zip(birth_years, birth_vals)):
        is_fcst_b = by_start >= meta.vintage_fall_year
        sy_str, sy_fy = school_years[idx]
        records.append(
            {
                "vintage_year": meta.vintage_year,
                "vintage_fall_year": meta.vintage_fall_year,
                "forecast_author": meta.forecast_author,
                "record_type": "k_cohort_births_and_capture",
                "scenario": "Middle" if is_fcst_b else "Actual",
                "is_forecast": is_fcst_b,
                "school_year": sy_str,
                "birth_year": by_str,
                "period_year": by_start,
                "geography": "District Total",
                "grade_group": "Births",
                "metric": "ttsd_births_k_cohort",
                "value": float(b_val),
                "unit": "births",
                "data_status": "district_demographer_reported",
                "source_file": meta.source_file,
                "pdf_page": page_births_num,
                "table_title": title_b,
                "notes": f"Sept-Aug K-aligned birth cohort ({by_str} -> {sy_str} K)",
            }
        )

    # 2. Multi-scenario K Enrollment & Ratio to Births page
    rows_r = _word_rows(page_ratios)
    lines_r = _page_lines(page_ratios)
    title_r = _extract_title_from_lines(lines_r, [r"Figure\s+\d+:\s+.*Kindergarten.*Ratio.*"]) or "Kindergarten Enrollment and Ratio to Births"

    # Find header row with 'Scenario' and year columns
    r_cols: list[tuple[str, int, float]] = []
    r_hdr_idx = -1
    for idx, row in enumerate(rows_r):
        if any(str(w["text"]).strip().lower() == "scenario" for w in row):
            cols: list[tuple[str, int, float]] = []
            for w in row:
                t = str(w["text"]).strip()
                if re.fullmatch(r"20\d{2}", t):
                    fy = int(t)
                    cols.append((f"{fy}-{str(fy + 1)[-2:]}", fy, float(w["x_mid"])))
                elif re.fullmatch(r"\d{2}-\d{2}", t):
                    sy, fy = parse_school_year(t)
                    cols.append((sy, fy, float(w["x_mid"])))
            if len(cols) >= 10:
                r_cols = cols
                r_hdr_idx = idx
                break

    if not r_cols:
        raise ValueError(f"Missing Scenario header in {meta.source_file} p.{page_ratios_num}")

    col_centers = [c[2] for c in r_cols]
    current_scenario: str | None = None
    emitted_actual: dict[tuple[str, int], float] = {}
    parsed_ratio_mid_k: dict[int, int] = {}
    parsed_ratio_mid_r: dict[int, float] = {}

    def _by_for_k_fall(k_fall_year: int) -> str:
        b_start = k_fall_year - 6
        return f"{b_start}-{str(b_start + 1)[-2:]}"

    for row in rows_r[r_hdr_idx + 1 :]:
        row_txt = " ".join(str(w["text"]) for w in row)
        if any(stop in row_txt.lower() for stop in ["notes", "sources", "low scenario middle scenario"]):
            break
        left_txt = " ".join(
            str(w["text"]) for w in row if float(w["x_mid"]) < col_centers[0] - 10.0
        ).strip()
        if left_txt in {"Low", "Middle", "High"}:
            current_scenario = left_txt
            assigned = _assign_tokens_to_columns(row, col_centers, max_dist=18.0)
            for col_i, tok in enumerate(assigned):
                if tok is None:
                    continue
                sy_str, sy_fy = r_cols[col_i][0], r_cols[col_i][1]
                by_str = _by_for_k_fall(sy_fy)
                val = parse_int_token(tok)
                if current_scenario == "Middle":
                    parsed_ratio_mid_k[sy_fy] = val
                is_fcst = sy_fy > meta.vintage_fall_year
                if not is_fcst:
                    key = ("kindergarten_enrollment", sy_fy)
                    if key in emitted_actual:
                        if emitted_actual[key] != float(val):
                            raise AssertionError(
                                f"Actual K mismatch across scenarios in {meta.source_file} ({sy_str}): "
                                f"{emitted_actual[key]} vs {val}"
                            )
                        continue
                    emitted_actual[key] = float(val)
                records.append(
                    {
                        "vintage_year": meta.vintage_year,
                        "vintage_fall_year": meta.vintage_fall_year,
                        "forecast_author": meta.forecast_author,
                        "record_type": "k_cohort_births_and_capture",
                        "scenario": current_scenario if is_fcst else "Actual",
                        "is_forecast": is_fcst,
                        "school_year": sy_str,
                        "birth_year": by_str,
                        "period_year": sy_fy,
                        "geography": "District Total",
                        "grade_group": "K",
                        "metric": "kindergarten_enrollment",
                        "value": float(val),
                        "unit": "students",
                        "data_status": "district_demographer_reported",
                        "source_file": meta.source_file,
                        "pdf_page": page_ratios_num,
                        "table_title": title_r,
                        "notes": k_note,
                    }
                )
        elif left_txt.lower().startswith("ratio") and current_scenario is not None:
            assigned = _assign_tokens_to_columns(row, col_centers, max_dist=18.0)
            for col_i, tok in enumerate(assigned):
                if tok is None:
                    continue
                sy_str, sy_fy = r_cols[col_i][0], r_cols[col_i][1]
                by_str = _by_for_k_fall(sy_fy)
                val = float(tok)
                if current_scenario == "Middle":
                    parsed_ratio_mid_r[sy_fy] = val
                is_fcst = sy_fy > meta.vintage_fall_year
                if not is_fcst:
                    key = ("k_to_birth_ratio", sy_fy)
                    if key in emitted_actual:
                        if abs(emitted_actual[key] - val) > 0.011:
                            raise AssertionError(
                                f"Actual K/birth ratio mismatch across scenarios in {meta.source_file} ({sy_str}): "
                                f"{emitted_actual[key]} vs {val}"
                            )
                        continue
                    emitted_actual[key] = val
                records.append(
                    {
                        "vintage_year": meta.vintage_year,
                        "vintage_fall_year": meta.vintage_fall_year,
                        "forecast_author": meta.forecast_author,
                        "record_type": "k_cohort_births_and_capture",
                        "scenario": current_scenario if is_fcst else "Actual",
                        "is_forecast": is_fcst,
                        "school_year": sy_str,
                        "birth_year": by_str,
                        "period_year": sy_fy,
                        "geography": "District Total",
                        "grade_group": "K",
                        "metric": "k_to_birth_ratio",
                        "value": val,
                        "unit": "ratio",
                        "data_status": "district_demographer_reported",
                        "source_file": meta.source_file,
                        "pdf_page": page_ratios_num,
                        "table_title": title_r,
                        "notes": k_note,
                    }
                )

    # Cross-check Middle K and Ratio from Births figure vs Multi-scenario Ratio figure
    for (_, sy_fy), mk, mr in zip(school_years, k_vals_mid, ratio_vals_mid):
        if sy_fy in parsed_ratio_mid_k and parsed_ratio_mid_k[sy_fy] != mk:
            raise AssertionError(
                f"Middle K mismatch between births figure and ratio figure in {meta.source_file} ({sy_fy}): "
                f"{mk} vs {parsed_ratio_mid_k[sy_fy]}"
            )
        if sy_fy in parsed_ratio_mid_r and abs(parsed_ratio_mid_r[sy_fy] - mr) > 0.011:
            raise AssertionError(
                f"Middle K-to-birth ratio mismatch in {meta.source_file} ({sy_fy}): "
                f"{mr} vs {parsed_ratio_mid_r[sy_fy]}"
            )
    return records


def _parse_flo_transfer_rates_page(
    meta: PdfMeta,
    page: pdfplumber.page.Page,
    page_num: int,
) -> list[dict[str, object]]:
    """Parse FLO District-wide Transfer Rates table (Figure 10/11)."""
    lines = _page_lines(page)
    title = _extract_title_from_lines(lines, [r"Figure\s+\d+:\s+.*Transfer Rates.*"]) or "District-wide Transfer Rates"
    sy_str = meta.vintage_year
    sy_fy = meta.vintage_fall_year
    records: list[dict[str, object]] = []

    for line in lines:
        s = " ".join(line.split())
        m = re.match(
            r"^(K-5|6-8|9-12|District-wide)\s+([\d,]+)\s+([\d,]+)\s+([\d,]+)\s+([\d,]+)\s+([\d,]+)\s+([\d.]+)%\s+([\d.]+)%\s+([\d.]+)%$",
            s,
        )
        if not m:
            continue
        gg = m.group(1)
        if gg == "District-wide":
            gg = "K-12"
        # Note: in 2023-24 Figure 10, column order is:
        # Total | Out-of-District | Within-District | Intra-district | Total Transfers | Rate Intra | Rate OOD | Rate Total
        # Whereas in 2024-25/2025-26/2026-27 Figure 10/11, column order is:
        # Total | Within-District | Out-of-District | Intra-district | Total Transfers | Rate OOD | Rate Intra | Rate Total
        v1, v2, v3, v4, v5 = (parse_int_token(m.group(i)) for i in range(2, 7))
        p1, p2, p3 = (float(m.group(i)) for i in range(7, 10))
        if v1 != v2 + v3:
            raise AssertionError(f"Transfer row sum mismatch in {meta.source_file} p.{page_num}: {s}")
        if meta.vintage_fall_year == 2022:
            out_of_dist, within_dist = v2, v3
            rate_intra, rate_ood = p1, p2
        else:
            within_dist, out_of_dist = v2, v3
            rate_ood, rate_intra = p1, p2
        if v5 != out_of_dist + v4:
            raise AssertionError(f"Total transfers mismatch in {meta.source_file} p.{page_num}: {s}")

        metrics = [
            ("total_enrollment", float(v1), "students"),
            ("resident_enrollment", float(within_dist), "students"),
            ("out_of_district_enrollment", float(out_of_dist), "students"),
            ("intradistrict_transfers", float(v4), "students"),
            ("total_transfers", float(v5), "students"),
            ("transfer_rate_out_of_district", rate_ood, "percent"),
            ("transfer_rate_intradistrict", rate_intra, "percent"),
            ("transfer_rate_total", p3, "percent"),
        ]
        for mname, val, unit in metrics:
            records.append(
                {
                    "vintage_year": meta.vintage_year,
                    "vintage_fall_year": meta.vintage_fall_year,
                    "forecast_author": meta.forecast_author,
                    "record_type": "transfer_summary",
                    "scenario": "Actual",
                    "is_forecast": False,
                    "school_year": sy_str,
                    "birth_year": "",
                    "period_year": sy_fy,
                    "geography": "District Total",
                    "grade_group": gg,
                    "metric": mname,
                    "value": val,
                    "unit": unit,
                    "data_status": "district_demographer_reported",
                    "source_file": meta.source_file,
                    "pdf_page": page_num,
                    "table_title": title,
                    "notes": "FLO Analytics district-wide transfer & resident breakdown",
                }
            )
    if not records:
        raise ValueError(f"No District-wide Transfer Rates parsed from {meta.source_file} p.{page_num}")
    return records


def _parse_flo_k5_matrix_page(
    meta: PdfMeta,
    page: pdfplumber.page.Page,
    page_num: int,
) -> list[dict[str, object]]:
    """Parse FLO Grade K-5 Residence-Attendance Matrix summary metrics per school AA."""
    lines = _page_lines(page)
    title = _extract_title_from_lines(lines, [r"Figure\s+\d+:.*Residence-Attendance\s+Matrix.*"]) or "Grades K-5 Residence-Attendance Matrix"
    sy_str = meta.vintage_year
    sy_fy = meta.vintage_fall_year
    records: list[dict[str, object]] = []

    # Columns in matrix body:
    # 2023-24 (22-23 actual): 12 attendance columns (no Art Rutkin column yet, separate TWI)
    # 2024-25 (23-24 actual): 11 attendance columns (includes Art Rutkin ES, TWI combined)
    # 2025-26+ (24-25+ actual): 13 attendance columns (includes Art Rutkin ES + separate TWI)
    if meta.vintage_fall_year == 2022:
        col_schools: list[tuple[str, str | None]] = [
            ("Alberta Rider", None),
            ("Bridgeport", "Neighborhood"),
            ("Bridgeport", "TWI"),
            ("Edward Byrom", None),
            ("Charles F. Tigard", None),
            ("Deer Creek", None),
            ("Durham", None),
            ("Mary Woodward", None),
            ("Metzger", "Neighborhood"),
            ("Metzger", "TWI"),
            ("James Templeton", None),
            ("Tualatin", None),
        ]
    elif meta.vintage_fall_year == 2023:
        col_schools = [
            ("Alberta Rider", None),
            ("Art Rutkin", None),
            ("Bridgeport", None),
            ("Edward Byrom", None),
            ("Charles F. Tigard", None),
            ("Deer Creek", None),
            ("Durham", None),
            ("Mary Woodward", None),
            ("Metzger", None),
            ("James Templeton", None),
            ("Tualatin", None),
        ]
    else:
        col_schools = [
            ("Alberta Rider", None),
            ("Art Rutkin", None),
            ("Bridgeport", "Neighborhood"),
            ("Bridgeport", "TWI"),
            ("Edward Byrom", None),
            ("Charles F. Tigard", None),
            ("Deer Creek", None),
            ("Durham", None),
            ("Mary Woodward", None),
            ("Metzger", "Neighborhood"),
            ("Metzger", "TWI"),
            ("James Templeton", None),
            ("Tualatin", None),
        ]

    res_sum = 0
    k5_subtotal_res: int | None = None
    out_of_dist_cols: list[int] | None = None
    k5_total_cols: list[int] | None = None
    xfer_in_cols: list[int] | None = None

    for idx, line in enumerate(lines):
        s = " ".join(line.split())
        # School AA residence rows
        m_row = re.match(
            r"^(Alberta Rider|Art Rutkin|Bridgeport|Byrom|CharlESAA F Tigard|CF Tigard|C\.F\. Tigard|Deer Creek|Durham|Mary Woodward|Metzger|Templeton|Tualatin)\s+ES(?:AA)?(?:\s*\(a\))?\s+(.*)$",
            s,
        )
        if m_row:
            raw_s = m_row.group(1).replace("CharlESAA F Tigard", "Charles F. Tigard")
            canon_info = canonicalize_school(raw_s)
            if canon_info is None:
                continue
            canon_name = canon_info[0]
            rest = m_row.group(2)
            # In 2023-24 (22-23 actual), Alberta Rider ESAA's % stats are on the next line (below Art Rutkin ESAA)
            if canon_name == "Alberta Rider" and "%" not in rest and idx + 1 < len(lines):
                nxt = " ".join(lines[idx + 1].split())
                if re.match(r"^\d+\.\d+%\s+\d+\s+\d+\.\d+%$", nxt):
                    rest = f"{rest} {nxt}"
            toks = rest.split()
            res_count = parse_int_token(toks[0])
            res_sum += res_count
            records.append(
                {
                    "vintage_year": meta.vintage_year,
                    "vintage_fall_year": meta.vintage_fall_year,
                    "forecast_author": meta.forecast_author,
                    "record_type": "school_k5_capture_transfers",
                    "scenario": "Actual",
                    "is_forecast": False,
                    "school_year": sy_str,
                    "birth_year": "",
                    "period_year": sy_fy,
                    "geography": canon_name,
                    "grade_group": "K-5",
                    "metric": "aa_resident_k5_students",
                    "value": float(res_count),
                    "unit": "students",
                    "data_status": "district_demographer_reported",
                    "source_file": meta.source_file,
                    "pdf_page": page_num,
                    "table_title": title,
                    "notes": "K-5 students residing in school attendance area attending TTSD",
                }
            )
            if len(toks) >= 4 and toks[-1].endswith("%") and toks[-3].endswith("%"):
                cap_pct = float(toks[-3].rstrip("%"))
                xout_cnt = parse_int_token(toks[-2])
                xout_pct = float(toks[-1].rstrip("%"))
                for mname, val, unit in [
                    ("capture_rate", cap_pct, "percent"),
                    ("transfer_out_count", float(xout_cnt), "students"),
                    ("transfer_out_rate", xout_pct, "percent"),
                ]:
                    records.append(
                        {
                            "vintage_year": meta.vintage_year,
                            "vintage_fall_year": meta.vintage_fall_year,
                            "forecast_author": meta.forecast_author,
                            "record_type": "school_k5_capture_transfers",
                            "scenario": "Actual",
                            "is_forecast": False,
                            "school_year": sy_str,
                            "birth_year": "",
                            "period_year": sy_fy,
                            "geography": canon_name,
                            "grade_group": "K-5",
                            "metric": mname,
                            "value": val,
                            "unit": unit,
                            "data_status": "district_demographer_reported",
                            "source_file": meta.source_file,
                            "pdf_page": page_num,
                            "table_title": title,
                            "notes": "Share/count of AA residents attending assigned neighborhood school",
                        }
                    )
            continue

        if s.startswith("K-5 Subtotals"):
            toks = s.replace("K-5 Subtotals", "").strip().split()
            k5_subtotal_res = parse_int_token(toks[0])
            if len(toks) >= 4 and toks[-1].endswith("%") and toks[-3].endswith("%"):
                dist_cap = float(toks[-3].rstrip("%"))
                dist_xout_cnt = parse_int_token(toks[-2])
                dist_xout_pct = float(toks[-1].rstrip("%"))
                for mname, val, unit in [
                    ("capture_rate", dist_cap, "percent"),
                    ("transfer_out_count", float(dist_xout_cnt), "students"),
                    ("transfer_out_rate", dist_xout_pct, "percent"),
                ]:
                    records.append(
                        {
                            "vintage_year": meta.vintage_year,
                            "vintage_fall_year": meta.vintage_fall_year,
                            "forecast_author": meta.forecast_author,
                            "record_type": "school_k5_capture_transfers",
                            "scenario": "Actual",
                            "is_forecast": False,
                            "school_year": sy_str,
                            "birth_year": "",
                            "period_year": sy_fy,
                            "geography": "District Total",
                            "grade_group": "K-5",
                            "metric": mname,
                            "value": val,
                            "unit": unit,
                            "data_status": "district_demographer_reported",
                            "source_file": meta.source_file,
                            "pdf_page": page_num,
                            "table_title": title,
                            "notes": "District K-5 attendance-area capture/transfer-out summary from matrix",
                        }
                    )
        elif s.startswith("Out of District") or s.startswith("From Out-of-"):
            if s.startswith("From Out-of-") and idx + 1 < len(lines):
                num_line = " ".join(lines[idx + 1].split())
            else:
                num_line = s.replace("Out of District", "").strip()
            nums = [parse_int_token(t) for t in num_line.split() if re.fullmatch(r"[\d,]+", t)]
            if len(nums) == 1 + len(col_schools):
                out_of_dist_cols = nums
        elif s.startswith("K-5 Totals"):
            nums = [parse_int_token(t) for t in s.replace("K-5 Totals", "").split() if re.fullmatch(r"[\d,]+", t)]
            if len(nums) == 1 + len(col_schools):
                k5_total_cols = nums
        elif s.startswith("Transfer In Student Total") or s.startswith("Transfer-In Student"):
            if s.startswith("Transfer-In Student") and not re.search(r"\d", s) and idx + 1 < len(lines):
                num_line = " ".join(lines[idx + 1].split())
            else:
                num_line = re.sub(r"^Transfer[- ]In Student Total(?:\s*\(b\))?", "", s).strip()
            nums = [parse_int_token(t) for t in num_line.split() if re.fullmatch(r"[\d,]+", t)]
            if len(nums) == 1 + len(col_schools):
                xfer_in_cols = nums

    if k5_subtotal_res is None or res_sum != k5_subtotal_res:
        raise AssertionError(
            f"Matrix AA resident sum mismatch in {meta.source_file} p.{page_num}: "
            f"sum={res_sum} vs K-5 Subtotals={k5_subtotal_res}"
        )
    if out_of_dist_cols is None or k5_total_cols is None or xfer_in_cols is None:
        raise ValueError(f"Missing matrix summary row in {meta.source_file} p.{page_num}")
    if sum(k5_total_cols[1:]) != k5_total_cols[0]:
        raise AssertionError(
            f"Matrix K-5 Totals school sum mismatch in {meta.source_file} p.{page_num}: "
            f"sum={sum(k5_total_cols[1:])} vs total={k5_total_cols[0]}"
        )
    if k5_subtotal_res + out_of_dist_cols[0] != k5_total_cols[0]:
        raise AssertionError(
            f"Matrix resident + out-of-district != total in {meta.source_file} p.{page_num}: "
            f"{k5_subtotal_res} + {out_of_dist_cols[0]} vs {k5_total_cols[0]}"
        )

    # Combine Bridgeport + TWI and Metzger + TWI for attended school totals, out-of-district, transfer-in
    agg_tot: dict[str, int] = {}
    agg_ood: dict[str, int] = {}
    agg_xin: dict[str, int] = {}
    for col_i, (canon_name, _) in enumerate(col_schools, start=1):
        agg_tot[canon_name] = agg_tot.get(canon_name, 0) + k5_total_cols[col_i]
        agg_ood[canon_name] = agg_ood.get(canon_name, 0) + out_of_dist_cols[col_i]
        agg_xin[canon_name] = agg_xin.get(canon_name, 0) + xfer_in_cols[col_i]

    for canon_name in agg_tot:
        tot = agg_tot[canon_name]
        ood = agg_ood[canon_name]
        xin = agg_xin[canon_name]
        xin_pct = round(100.0 * xin / tot, 1) if tot > 0 else 0.0
        for mname, val, unit in [
            ("attended_school_k5_total", float(tot), "students"),
            ("out_of_district_enrollment", float(ood), "students"),
            ("transfer_in_count", float(xin), "students"),
            ("transfer_in_rate", xin_pct, "percent"),
        ]:
            records.append(
                {
                    "vintage_year": meta.vintage_year,
                    "vintage_fall_year": meta.vintage_fall_year,
                    "forecast_author": meta.forecast_author,
                    "record_type": "school_k5_capture_transfers",
                    "scenario": "Actual",
                    "is_forecast": False,
                    "school_year": sy_str,
                    "birth_year": "",
                    "period_year": sy_fy,
                    "geography": canon_name,
                    "grade_group": "K-5",
                    "metric": mname,
                    "value": val,
                    "unit": unit,
                    "data_status": "district_demographer_reported",
                    "source_file": meta.source_file,
                    "pdf_page": page_num,
                    "table_title": title,
                    "notes": "Includes neighborhood + TWI combined for Bridgeport and Metzger",
                }
            )
    return records


def _parse_2023_24_figure19_resident(
    meta: PdfMeta,
    page: pdfplumber.page.Page,
    page_num: int,
) -> list[dict[str, object]]:
    """Parse 2023-24 Figure 19 Residence-Based vs Out-of-District Enrollment Forecasts."""
    rows = _word_rows(page)
    lines = _page_lines(page)
    title = _extract_title_from_lines(lines, [r"Figure\s+19:\s+Residence-Based.*"]) or "Figure 19: Residence-Based Enrollment Forecasts by Individual Grade"
    hdr_info = _find_grade_header_row(rows)
    if hdr_info is None:
        raise ValueError(f"Missing header in {meta.source_file} p.{page_num}")
    _, sy_cols = hdr_info
    col_centers = [c[2] for c in sy_cols]

    seen_grade_12 = False
    k5_summary_rows: list[list[int]] = []
    for row in rows:
        row_txt = " ".join(str(w["text"]) for w in row)
        if "TTSD October" in row_txt:
            break
        left_tokens = [str(w["text"]).strip() for w in row if float(w["x_mid"]) < col_centers[0] - 12.0]
        if any(t == "12" for t in left_tokens):
            seen_grade_12 = True
            continue
        if not seen_grade_12:
            continue
        if any(str(w["text"]).strip() in {"K-5", "K5"} for w in row):
            assigned = _assign_tokens_to_columns(row, col_centers, max_dist=25.0)
            vals = [parse_int_token(str(a)) for a in assigned if a is not None]
            if len(vals) == len(sy_cols):
                k5_summary_rows.append(vals)

    if len(k5_summary_rows) != 3:
        raise ValueError(
            f"Expected 3 K-5 summary rows (Residing, Out-of-District, Total) in "
            f"{meta.source_file} p.{page_num}, got {len(k5_summary_rows)}"
        )

    res_vals, ood_vals, tot_vals = k5_summary_rows
    for col_i, (sy_str, _, _) in enumerate(sy_cols):
        if res_vals[col_i] + ood_vals[col_i] != tot_vals[col_i]:
            raise AssertionError(
                f"Figure 19 K-5 breakdown mismatch in {meta.source_file} p.{page_num} ({sy_str}): "
                f"{res_vals[col_i]} + {ood_vals[col_i]} != {tot_vals[col_i]}"
            )

    records: list[dict[str, object]] = []
    for metric, vals in [
        ("resident_enrollment", res_vals),
        ("out_of_district_enrollment", ood_vals),
        ("total_enrollment", tot_vals),
    ]:
        for col_i, (sy_str, sy_fy, _) in enumerate(sy_cols):
            # 2022-23 actual is already emitted from Figure 10 (p.19); emit forecast horizon here
            if sy_fy <= meta.vintage_fall_year:
                continue
            records.append(
                {
                    "vintage_year": meta.vintage_year,
                    "vintage_fall_year": meta.vintage_fall_year,
                    "forecast_author": meta.forecast_author,
                    "record_type": "transfer_summary",
                    "scenario": "Middle",
                    "is_forecast": True,
                    "school_year": sy_str,
                    "birth_year": "",
                    "period_year": sy_fy,
                    "geography": "District Total",
                    "grade_group": "K-5",
                    "metric": metric,
                    "value": float(vals[col_i]),
                    "unit": "students",
                    "data_status": "district_demographer_reported",
                    "source_file": meta.source_file,
                    "pdf_page": page_num,
                    "table_title": title,
                    "notes": "FLO 2023-24 Middle Scenario residence vs out-of-district breakdown",
                }
            )
    return records


def _is_toc_page(page_txt: str) -> bool:
    first_lines = [ln.strip() for ln in page_txt.splitlines()[:5] if ln.strip()]
    return any(
        ln.upper() in {"CONTENTS", "TABLES AND CHARTS", "FIGURES", "TABLES"}
        or ln.upper().startswith("TABLES AND CHARTS")
        for ln in first_lines
    )


def _has_grade_table_grid(page_txt: str) -> bool:
    norm = re.sub(r"[ \t]+", " ", page_txt)
    return (
        bool(re.search(r"\bGrade\b[^\n]{0,80}20\d{2}-\d{2}", norm))
        and "K-5" in norm
        and len(re.findall(r"20\d{2}-\d{2}", norm)) >= 5
    )


def _has_school_table_grid(page_txt: str) -> bool:
    low = page_txt.lower()
    return ("elementary totals" in low or "k-5 total" in low) and (
        "alberta rider" in low and "tualatin" in low
    )


def parse_single_psu_pdf(
    pdf_path: Path,
) -> tuple[list[dict[str, object]], list[dict[str, object]], dict[str, object]]:
    """Parse one forecast PDF and enforce all grade-level and school-level fidelity checks."""
    vintage_rows: list[dict[str, object]] = []
    birth_capture_rows: list[dict[str, object]] = []

    with pdfplumber.open(pdf_path) as pdf:
        meta = detect_pdf_meta(pdf_path, pdf)
        grade_k5_totals: dict[tuple[str, int], int] = {}
        school_k5_totals: dict[tuple[str, int], int] = {}
        grade_scenarios_seen: list[str] = []
        school_scenarios_seen: list[str] = []

        if meta.forecast_author == "PSU Population Research Center":
            # Scan pages for PSU-era tables
            for idx, page in enumerate(pdf.pages):
                pnum = idx + 1
                lines = [" ".join(ln.split()) for ln in _page_lines(page)]
                page_txt = "\n".join(lines)
                if _is_toc_page(page_txt):
                    continue

                # 1. District grade-level forecast tables
                if (
                    re.search(r"Table\s+(?:4|13)\b", page_txt)
                    and "Enrollment Forecasts" in page_txt
                    and "School Level" not in page_txt
                    and _has_grade_table_grid(page_txt)
                ):
                    title = _extract_title_from_lines(lines, [r"Tigard-Tualatin School District,\s*Enrollment Forecasts.*"]) or "Enrollment Forecasts"
                    rows_g, k5_dict = _parse_grade_table_on_page(
                        meta, page, pnum, title, "Base", {meta.vintage_fall_year}
                    )
                    vintage_rows.extend(rows_g)
                    grade_k5_totals.update({("Base", fy): val for fy, val in k5_dict[meta.vintage_fall_year].items()})
                    grade_scenarios_seen.append("Base")

                for scen, pat in [
                    ("Low", r"LOW SERIES Enrollment Forecasts"),
                    ("Middle", r"MIDDLE SERIES Enrollment Forecasts"),
                    ("High", r"HIGH SERIES Enrollment Forecasts"),
                ]:
                    if re.search(pat, page_txt, re.IGNORECASE) and _has_grade_table_grid(page_txt):
                        # Guard against 2021-22 Figure 25 print bug (High duplicated Middle)
                        if meta.vintage_fall_year == 2020 and scen == "High" and "Figure 25" in page_txt:
                            logger.warning(
                                "Skipping %s p.%d Figure 25 High Series table: PSU accidentally duplicated Middle Series values; using Figure 15 (p.42) High K5_TOTAL instead.",
                                meta.source_file,
                                pnum,
                            )
                            continue
                        title = _extract_title_from_lines(lines, [rf".*{pat}.*"]) or f"{scen} Series Enrollment Forecasts"
                        actual_yrs = {2019} if meta.vintage_fall_year == 2020 else {meta.vintage_fall_year}
                        rows_g, k5_dict = _parse_grade_table_on_page(
                            meta, page, pnum, title, scen, actual_yrs
                        )
                        vintage_rows.extend(rows_g)
                        grade_k5_totals.update({(scen, fy): val for fy, val in k5_dict[meta.vintage_fall_year].items()})
                        grade_scenarios_seen.append(scen)

                # 2021-22 Figure 15 (p.42) High Series K5_TOTAL
                if meta.vintage_fall_year == 2020 and "HIGH SERIES" in page_txt and "K-5" in page_txt and "Change" in page_txt:
                    rows_hi, hi_map = _parse_2021_22_figure15_high(meta, page, pnum)
                    vintage_rows.extend(rows_hi)
                    grade_k5_totals.update({("High", fy): val for fy, val in hi_map.items()})
                    grade_scenarios_seen.append("High (K5_TOTAL)")

                # 2. Individual School K-5 forecast tables
                if (
                    re.search(
                        r"(?:Enrollment Forecasts for Individual Schools|Low Series Enrollment Forecasts for Individual Schools)",
                        page_txt,
                    )
                    and _has_school_table_grid(page_txt)
                ):
                    if "Low Series Enrollment Forecasts for Individual Schools" in page_txt:
                        scen_s = "Low"
                        title_s = _extract_title_from_lines(lines, [r"Low Series Enrollment Forecasts for Individual Schools.*"]) or "Low Series Enrollment Forecasts for Individual Schools"
                        actual_yrs_s = {2019, 2020} if meta.vintage_fall_year == 2020 else {meta.vintage_fall_year}
                    else:
                        scen_s = "Base" if meta.vintage_fall_year <= 2017 else "Middle"
                        title_s = _extract_title_from_lines(lines, [r".*Enrollment Forecasts for Individual Schools.*"]) or "Enrollment Forecasts for Individual Schools"
                        actual_yrs_s = {2019} if meta.vintage_fall_year == 2020 else {meta.vintage_fall_year}
                    rows_s, elem_map = _parse_school_table_on_page(
                        meta, page, pnum, title_s, scen_s, actual_yrs_s
                    )
                    vintage_rows.extend(rows_s)
                    school_k5_totals.update({(scen_s, fy): val for fy, val in elem_map.items()})
                    school_scenarios_seen.append(scen_s)

                # 3. Births & Transfers
                if (
                    (
                        re.search(r"(?:Chart 2|Figure 4)\s*\.?\s*Annual Births", page_txt)
                        or re.search(r"Year\s+2000\s+2001", page_txt)
                    )
                    and re.search(r"\bBirths\b", page_txt)
                    and re.search(r"\bYear\b", page_txt)
                ):
                    title_b = (
                        _extract_title_from_lines(lines, [r"^(?:Chart 2|Figure 4)\s*\.?\s*Annual Births.*"])
                        or "Figure 4. Annual Births"
                    )
                    birth_capture_rows.extend(_parse_psu_calendar_births_page(meta, page, pnum, title_b))

                if "Inter-District Transfers" in page_txt and "Open Enrollment" in page_txt and "Into TTSD" in page_txt:
                    title_t = _extract_title_from_lines(lines, [r"Inter-District Transfers and Open Enrollment"]) or "Inter-District Transfers and Open Enrollment"
                    birth_capture_rows.extend(_parse_psu_transfers_table(meta, page, pnum, title_t))

        else:
            # FLO Analytics (2023-24 through 2026-27)
            birth_page_info: tuple[pdfplumber.page.Page, int] | None = None
            ratio_page_info: tuple[pdfplumber.page.Page, int] | None = None

            for idx, page in enumerate(pdf.pages):
                pnum = idx + 1
                lines = [" ".join(ln.split()) for ln in _page_lines(page)]
                page_txt = "\n".join(lines)
                if _is_toc_page(page_txt):
                    continue

                # 1. District grade-level forecast tables
                for scen, pat in [
                    ("Low", r"Figure\s+\d+:\s+(?:Total\s+)?Enrollment Forecasts by Individual Grade[:\s\-]+Low Scenario"),
                    ("Middle", r"Figure\s+\d+:\s+(?:Total\s+)?Enrollment Forecasts by Individual Grade[:\s\-]+Middle Scenario"),
                    ("High", r"Figure\s+\d+:\s+(?:Total\s+)?Enrollment Forecasts by Individual Grade[:\s\-]+High Scenario"),
                ]:
                    if re.search(pat, page_txt, re.IGNORECASE) and _has_grade_table_grid(page_txt):
                        title = _extract_title_from_lines(lines, [pat]) or f"Enrollment Forecasts by Individual Grade - {scen} Scenario"
                        rows_g, k5_dict = _parse_grade_table_on_page(
                            meta, page, pnum, title, scen, {meta.vintage_fall_year}
                        )
                        vintage_rows.extend(rows_g)
                        grade_k5_totals.update({(scen, fy): val for fy, val in k5_dict[meta.vintage_fall_year].items()})
                        grade_scenarios_seen.append(scen)

                # 2. Individual school K-5 forecast table
                if re.search(r"Figure\s+\d+:\s+Enrollment Forecasts by School/Program", page_txt, re.IGNORECASE) and _has_school_table_grid(page_txt):
                    title_s = _extract_title_from_lines(lines, [r"Figure\s+\d+:\s+Enrollment Forecasts by School/Program"]) or "Enrollment Forecasts by School/Program"
                    rows_s, elem_map = _parse_school_table_on_page(
                        meta, page, pnum, title_s, "Middle", {meta.vintage_fall_year}
                    )
                    vintage_rows.extend(rows_s)
                    school_k5_totals.update({("Middle", fy): val for fy, val in elem_map.items()})
                    school_scenarios_seen.append("Middle")

                # 3. Births, Capture, Transfers
                if re.search(r"Figure\s+\d+:\s+District Births and (?:Resident )?Kindergarten Enrollment", page_txt):
                    birth_page_info = (page, pnum)
                if re.search(r"Figure\s+\d+:\s+(?:Resident )?Kindergarten Enrollment and Ratio to Births", page_txt):
                    ratio_page_info = (page, pnum)
                if re.search(r"Figure\s+\d+:\s+(?:\d{4}-\d{4}\s+)?District-wide Transfer Rates", page_txt):
                    birth_capture_rows.extend(_parse_flo_transfer_rates_page(meta, page, pnum))
                if "Residence-Attendance Matrix" in page_txt and "K-5 Subtotals" in page_txt:
                    birth_capture_rows.extend(_parse_flo_k5_matrix_page(meta, page, pnum))
                if re.search(r"Figure\s+19:\s+Residence-Based Enrollment Forecasts", page_txt):
                    birth_capture_rows.extend(_parse_2023_24_figure19_resident(meta, page, pnum))

            if birth_page_info and ratio_page_info:
                birth_capture_rows.extend(
                    _parse_flo_birth_and_k_tables(
                        meta,
                        birth_page_info[0],
                        birth_page_info[1],
                        ratio_page_info[0],
                        ratio_page_info[1],
                    )
                )
            else:
                raise ValueError(f"Missing birth/K-ratio figure in {meta.source_file}")

        # Cross-table fidelity check: school Elementary Total == district K5_TOTAL
        for (scen, fy), elem_tot in school_k5_totals.items():
            if (scen, fy) in grade_k5_totals:
                dist_k5 = grade_k5_totals[(scen, fy)]
                if elem_tot != dist_k5:
                    raise AssertionError(
                        f"Cross-table Elementary Total vs District K-5 mismatch in {meta.source_file} "
                        f"({scen}, fall={fy}): school_table={elem_tot} vs grade_table={dist_k5}"
                    )

        if not grade_scenarios_seen or not school_scenarios_seen:
            raise ValueError(
                f"Incomplete extraction for {meta.source_file}: "
                f"grade_scenarios={grade_scenarios_seen}, school_scenarios={school_scenarios_seen}"
            )

    summary = {
        "source_file": meta.source_file,
        "vintage_year": meta.vintage_year,
        "vintage_fall_year": meta.vintage_fall_year,
        "forecast_author": meta.forecast_author,
        "grade_scenarios": sorted(set(grade_scenarios_seen)),
        "school_scenarios": sorted(set(school_scenarios_seen)),
        "n_vintage_rows": len(vintage_rows),
        "n_birth_capture_rows": len(birth_capture_rows),
    }
    return vintage_rows, birth_capture_rows, summary


def parse_all_psu_pdfs(
    psu_dir: Path = PSU_DIR,
) -> tuple[pd.DataFrame, pd.DataFrame, list[dict[str, object]]]:
    """Parse all 12 PSU/FLO forecast PDFs into (psu_vintages_df, psu_births_and_capture_df, summaries)."""
    pdf_files = sorted(psu_dir.glob("*.pdf"))
    if len(pdf_files) != 12:
        raise ValueError(f"Expected 12 forecast PDFs in {psu_dir}, found {len(pdf_files)}")

    all_vintage_rows: list[dict[str, object]] = []
    all_birth_rows: list[dict[str, object]] = []
    summaries: list[dict[str, object]] = []

    for pdf_path in pdf_files:
        v_rows, b_rows, summary = parse_single_psu_pdf(pdf_path)
        all_vintage_rows.extend(v_rows)
        all_birth_rows.extend(b_rows)
        summaries.append(summary)
        logger.info(
            "Parsed %s (%s, %s): %d vintage rows, %d birth/capture rows",
            summary["vintage_year"],
            summary["forecast_author"],
            summary["grade_scenarios"],
            summary["n_vintage_rows"],
            summary["n_birth_capture_rows"],
        )

    vintages_df = pd.DataFrame.from_records(all_vintage_rows)
    vintages_df["vintage_fall_year"] = vintages_df["vintage_fall_year"].astype(int)
    vintages_df["target_fall_year"] = vintages_df["target_fall_year"].astype(int)
    vintages_df["horizon_h"] = vintages_df["horizon_h"].astype(int)
    vintages_df["predicted_enrollment"] = vintages_df["predicted_enrollment"].astype(int)
    vintages_df["pdf_page"] = vintages_df["pdf_page"].astype(int)
    vintages_df["is_actual"] = vintages_df["is_actual"].astype(bool)

    births_df = pd.DataFrame.from_records(all_birth_rows)
    births_df["vintage_fall_year"] = births_df["vintage_fall_year"].astype(int)
    births_df["period_year"] = births_df["period_year"].astype(int)
    births_df["pdf_page"] = births_df["pdf_page"].astype(int)
    births_df["is_forecast"] = births_df["is_forecast"].astype(bool)
    births_df["value"] = births_df["value"].astype(float)

    # Check canonical 11 schools coverage
    schools_seen = set(vintages_df["canonical_school_name"].unique())
    missing_canon = set(CANONICAL_11_SCHOOLS) - schools_seen
    if missing_canon:
        raise AssertionError(f"Missing canonical schools in psu_vintages: {sorted(missing_canon)}")

    return vintages_df, births_df, summaries


def write_psu_outputs(
    psu_dir: Path = PSU_DIR,
    out_dir: Path = PROCESSED_DIR,
) -> tuple[Path, Path, Path, Path, list[dict[str, object]]]:
    """Parse all PSU/FLO forecast PDFs and write Parquet + CSV files."""
    out_dir.mkdir(parents=True, exist_ok=True)
    vintages_df, births_df, summaries = parse_all_psu_pdfs(psu_dir=psu_dir)

    v_pq = out_dir / "psu_vintages.parquet"
    v_csv = out_dir / "psu_vintages.csv"
    b_pq = out_dir / "psu_births_and_capture.parquet"
    b_csv = out_dir / "psu_births_and_capture.csv"

    vintages_df.to_parquet(v_pq, index=False)
    vintages_df.to_csv(v_csv, index=False)
    births_df.to_parquet(b_pq, index=False)
    births_df.to_csv(b_csv, index=False)

    logger.info("Wrote %d psu_vintages rows and %d psu_births_and_capture rows", len(vintages_df), len(births_df))
    return v_pq, v_csv, b_pq, b_csv, summaries


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    v_pq, v_csv, b_pq, b_csv, summaries = write_psu_outputs()
    for s in summaries:
        print(s)
