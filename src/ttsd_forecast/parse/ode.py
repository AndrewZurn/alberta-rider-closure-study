from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any, Final

import openpyxl
import pandas as pd
import xlrd

from ttsd_forecast.config import GRADES_K5, PROCESSED_DIR, RAW_DIR, REPO_ROOT
from ttsd_forecast.reconcile.schools import (
    TTSD_DISTRICT_ID,
    TTSD_DISTRICT_NAME,
    clean_institution_id,
    normalize_school,
    reconcile_district_k5,
    write_reconciliation,
)

ODE_RAW_DIR: Final[Path] = RAW_DIR / "ode"
GRADE_OUTPUT_ORDER: Final[tuple[str, ...]] = (*GRADES_K5, "K5_TOTAL")

OBSERVED_COLUMNS: Final[list[str]] = [
    "school_year",
    "fall_year",
    "data_status",
    "ode_district_id",
    "ode_school_id",
    "raw_school_name",
    "canonical_school_name",
    "school_category",
    "grade",
    "enrollment",
    "suppression_flag",
    "raw_cell_value",
    "source_file",
    "sheet_name",
    "source_row",
]

_GRADE_HEADER_PATTERNS: Final[dict[str, tuple[str, ...]]] = {
    "K": ("kindergarten",),
    "1": ("grade one", "grade 1"),
    "2": ("grade two", "grade 2"),
    "3": ("grade three", "grade 3"),
    "4": ("grade four", "grade 4"),
    "5": ("grade five", "grade 5"),
}


def infer_school_year_from_filename(path: Path) -> tuple[str, int]:
    """Extract ('YYYY-YY', fall_year) from fallmembershipreport_YYYYZZZZ.xls*."""
    match = re.search(r"fallmembershipreport_(\d{4})(\d{4})", path.name)
    if not match:
        raise ValueError(f"Cannot infer school year from ODE filename: {path.name}")
    y1 = int(match.group(1))
    y2 = int(match.group(2))
    if y2 != y1 + 1:
        raise ValueError(f"Unexpected school year pair in filename {path.name}: {y1}-{y2}")
    return f"{y1}-{y2 % 100:02d}", y1


def _norm_header(val: object) -> str:
    if val is None:
        return ""
    return re.sub(r"\s+", " ", str(val)).strip().lower()


def _format_raw_cell(raw_val: object) -> str:
    if raw_val is None:
        return ""
    if isinstance(raw_val, float):
        if math.isnan(raw_val):
            return ""
        if raw_val.is_integer():
            return str(int(raw_val))
        return str(raw_val)
    return str(raw_val).strip()


def parse_enrollment_cell(
    raw_val: object,
    *,
    dash_means_zero: bool = False,
) -> tuple[float | None, bool, str]:
    """Parse an ODE enrollment cell into (enrollment, suppression_flag, raw_cell_value).

    Suppressed cells (`*`, `<10`, `--`, or `-` when not accounting-zero) are never
    imputed and always return `(None, True, raw_cell_value)`.
    """
    raw_str = _format_raw_cell(raw_val)
    if isinstance(raw_val, (int, float)) and not isinstance(raw_val, bool):
        if isinstance(raw_val, float) and math.isnan(raw_val):
            return None, True, ""
        return float(raw_val), False, raw_str

    if raw_str == "":
        return None, True, ""

    if raw_str == "-" and dash_means_zero:
        return 0.0, False, raw_str

    cleaned = raw_str.replace(",", "")
    if re.fullmatch(r"\d+(?:\.\d+)?", cleaned):
        return float(cleaned), False, raw_str

    return None, True, raw_str


def _is_numeric_value(val: object) -> bool:
    if isinstance(val, bool):
        return False
    if isinstance(val, (int, float)):
        return not (isinstance(val, float) and math.isnan(val))
    if val is None:
        return False
    s = str(val).strip().replace(",", "")
    return bool(re.fullmatch(r"\d+(?:\.\d+)?", s))


def _read_workbook_sheets(path: Path) -> list[tuple[str, list[list[Any]]]]:
    """Read non-metadata sheets from an .xls or .xlsx workbook as row lists."""
    suffix = path.suffix.lower()
    sheets: list[tuple[str, list[list[Any]]]] = []
    if suffix == ".xls":
        wb = xlrd.open_workbook(str(path))
        for sname in wb.sheet_names():
            low = sname.strip().lower()
            if any(skip in low for skip in ("statewide", "key", "note", "def")):
                continue
            sh = wb.sheet_by_name(sname)
            rows = [
                [sh.cell_value(r, c) for c in range(sh.ncols)]
                for r in range(sh.nrows)
            ]
            sheets.append((sname, rows))
    elif suffix in {".xlsx", ".xlsm"}:
        wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
        try:
            for sname in wb.sheetnames:
                low = sname.strip().lower()
                if any(skip in low for skip in ("statewide", "key", "note", "def")):
                    continue
                sh = wb[sname]
                rows = [list(r) for r in sh.iter_rows(values_only=True)]
                sheets.append((sname, rows))
        finally:
            wb.close()
    else:
        raise ValueError(f"Unsupported ODE workbook extension: {path.name}")
    return sheets


def _find_header_row_and_columns(
    rows: list[list[Any]],
    *,
    is_district_sheet: bool,
    school_year: str,
) -> tuple[int, dict[str, int]]:
    """Locate the header row and column indices across 2009-2025 ODE schemas."""
    for r_idx in range(min(5, len(rows))):
        hdr = [_norm_header(c) for c in rows[r_idx]]
        has_k = any("kindergarten" in h for h in hdr)
        has_d = any("district" in h for h in hdr)
        if not (has_k and has_d):
            continue

        cols: dict[str, int] = {}
        for c_idx, h in enumerate(hdr):
            if not h:
                continue
            if ("dist" in h) and ("id" in h) and "district_id" not in cols:
                cols["district_id"] = c_idx
            elif ("district" in h) and ("id" not in h) and "district_name" not in cols:
                cols["district_name"] = c_idx
            elif not is_district_sheet and ("schl" in h or "school" in h) and ("id" in h):
                cols["school_id"] = c_idx
            elif (
                not is_district_sheet
                and ("school" in h)
                and ("id" not in h)
                and ("type" not in h)
            ):
                cols["school_name"] = c_idx
            elif not is_district_sheet and h == "school type":
                cols["school_type"] = c_idx
            elif not is_district_sheet and h == "virtual":
                cols["virtual"] = c_idx
            elif "total enrollment" in h:
                # Sheets list prior-year total first and current-year total last.
                cols["total_enrollment"] = c_idx

            for grade_key, patterns in _GRADE_HEADER_PATTERNS.items():
                if any(p in h for p in patterns):
                    cols[f"grade_{grade_key}"] = c_idx

            if "grade six" in h or "grade 6" in h or any(
                f"grade {w}" in h
                for w in ("seven", "eight", "nine", "ten", "eleven", "twelve", "6", "7", "8", "9", "10", "11", "12")
            ):
                cols.setdefault("_all_grade_cols", -1)

        missing = [
            req
            for req in ("district_name", *(f"grade_{g}" for g in GRADES_K5))
            if req not in cols
        ]
        if not is_district_sheet:
            for req in ("school_id", "school_name"):
                if req not in cols:
                    missing.append(req)
        if missing:
            raise ValueError(f"Missing expected columns {missing} in header: {hdr}")

        # Cross-check header year matches filename year if present.
        k_hdr = hdr[cols["grade_K"]]
        if school_year[:4] not in k_hdr:
            raise ValueError(
                f"Header year mismatch for {school_year}: Kindergarten header is {k_hdr!r}"
            )

        return r_idx, cols

    raise ValueError(f"Could not locate ODE header row for {school_year}")


def _find_all_grade_col_indices(header_row: list[Any]) -> list[int]:
    indices: list[int] = []
    for i, val in enumerate(header_row):
        h = _norm_header(val)
        if "kindergarten" in h or "grade " in h:
            indices.append(i)
    return indices


def _detect_dash_means_zero(
    rows: list[list[Any]],
    header_idx: int,
    all_grade_cols: list[int],
    total_col: int | None,
) -> bool:
    """Detect ODE workbooks (e.g. 2018-19) that export numeric 0 as '-' across grade columns.

    Returns True only if the sheet has zero numeric 0 entries in grade columns AND
    every row with a numeric Total Enrollment sums exactly to Total Enrollment when
    '-' is interpreted as 0.
    """
    if total_col is None or not all_grade_cols:
        return False

    has_numeric_zero = False
    has_dash_on_numeric_total = False
    mismatches = 0

    for row in rows[header_idx + 1 :]:
        tot_val = row[total_col] if total_col < len(row) else None
        tot_is_num = _is_numeric_value(tot_val)
        row_sum = 0.0
        for c in all_grade_cols:
            cell = row[c] if c < len(row) else None
            if isinstance(cell, (int, float)) and not isinstance(cell, bool):
                if cell == 0:
                    has_numeric_zero = True
                row_sum += float(cell)
            elif str(cell).strip() == "-":
                if tot_is_num:
                    has_dash_on_numeric_total = True
            elif tot_is_num:
                # Non-zero, non-dash string in a grade column on a numeric-total row means
                # dashes cannot safely be treated as accounting zeros.
                return False
        if tot_is_num and row_sum != float(str(tot_val).replace(",", "")):
            mismatches += 1

    return (not has_numeric_zero) and has_dash_on_numeric_total and mismatches == 0


def _row_matches_ttsd(row: list[Any], cols: dict[str, int]) -> bool:
    if "district_id" in cols:
        did = clean_institution_id(row[cols["district_id"]] if cols["district_id"] < len(row) else None)
        if did == TTSD_DISTRICT_ID:
            return True
    dname_idx = cols["district_name"]
    dname = str(row[dname_idx]).strip().lower() if dname_idx < len(row) and row[dname_idx] is not None else ""
    return dname == TTSD_DISTRICT_NAME.lower()


def parse_ode_workbook(path: Path) -> list[dict[str, Any]]:
    """Parse one ODE fall membership workbook (.xls or .xlsx) for Tigard-Tualatin SD 23J."""
    school_year, fall_year = infer_school_year_from_filename(path)
    try:
        rel_source = path.resolve().relative_to(REPO_ROOT.resolve()).as_posix()
    except ValueError:
        rel_source = path.as_posix()

    sheets = _read_workbook_sheets(path)
    records: list[dict[str, Any]] = []
    found_district = False
    found_school = False

    for sname, rows in sheets:
        low_s = sname.strip().lower()
        if "district" in low_s:
            is_district_sheet = True
            found_district = True
        elif "school" in low_s:
            is_district_sheet = False
            found_school = True
        else:
            continue

        header_idx, cols = _find_header_row_and_columns(
            rows, is_district_sheet=is_district_sheet, school_year=school_year
        )
        all_grade_cols = _find_all_grade_col_indices(rows[header_idx])
        total_col = cols.get("total_enrollment")
        sheet_dash_is_zero = _detect_dash_means_zero(
            rows, header_idx, all_grade_cols, total_col
        )

        matched_rows = 0
        for r_idx in range(header_idx + 1, len(rows)):
            row = rows[r_idx]
            if not _row_matches_ttsd(row, cols):
                continue
            matched_rows += 1

            did = (
                clean_institution_id(row[cols["district_id"]])
                if "district_id" in cols and cols["district_id"] < len(row)
                else TTSD_DISTRICT_ID
            ) or TTSD_DISTRICT_ID

            tot_val = row[total_col] if total_col is not None and total_col < len(row) else None
            row_dash_is_zero = sheet_dash_is_zero and _is_numeric_value(tot_val)

            if is_district_sheet:
                ode_school_id = None
                raw_school_name = (
                    str(row[cols["district_name"]]).strip()
                    if row[cols["district_name"]] is not None
                    else TTSD_DISTRICT_NAME
                )
                canonical_name, category = normalize_school(
                    raw_school_name, is_district_row=True
                )
            else:
                ode_school_id = clean_institution_id(
                    row[cols["school_id"]] if cols["school_id"] < len(row) else None
                )
                raw_school_name = (
                    str(row[cols["school_name"]]).strip()
                    if row[cols["school_name"]] is not None
                    else ""
                )
                school_type_hint = (
                    str(row[cols["school_type"]]).strip()
                    if "school_type" in cols
                    and cols["school_type"] < len(row)
                    and row[cols["school_type"]] is not None
                    else None
                )
                virtual_hint = (
                    str(row[cols["virtual"]]).strip()
                    if "virtual" in cols
                    and cols["virtual"] < len(row)
                    and row[cols["virtual"]] is not None
                    else None
                )
                canonical_name, category = normalize_school(
                    raw_school_name,
                    ode_school_id,
                    is_district_row=False,
                    school_type_hint=school_type_hint,
                    virtual_hint=virtual_hint,
                )

            k5_values: list[float] = []
            any_suppressed = False
            for grade in GRADES_K5:
                c_idx = cols[f"grade_{grade}"]
                raw_cell = row[c_idx] if c_idx < len(row) else None
                enrollment, supp_flag, raw_cell_str = parse_enrollment_cell(
                    raw_cell, dash_means_zero=row_dash_is_zero
                )
                if supp_flag or enrollment is None:
                    any_suppressed = True
                else:
                    k5_values.append(enrollment)

                records.append(
                    {
                        "school_year": school_year,
                        "fall_year": fall_year,
                        "data_status": "audited_ode",
                        "ode_district_id": did,
                        "ode_school_id": ode_school_id,
                        "raw_school_name": raw_school_name,
                        "canonical_school_name": canonical_name,
                        "school_category": category,
                        "grade": grade,
                        "enrollment": enrollment,
                        "suppression_flag": supp_flag,
                        "raw_cell_value": raw_cell_str,
                        "source_file": rel_source,
                        "sheet_name": sname,
                        "source_row": r_idx + 1,
                    }
                )

            if any_suppressed:
                k5_enrollment: float | None = None
                k5_supp = True
                k5_raw = "SUPPRESSED_COMPONENT"
            else:
                k5_sum = float(sum(k5_values))
                k5_enrollment = k5_sum
                k5_supp = False
                k5_raw = f"computed_sum_k5({int(k5_sum)})"

            records.append(
                {
                    "school_year": school_year,
                    "fall_year": fall_year,
                    "data_status": "audited_ode",
                    "ode_district_id": did,
                    "ode_school_id": ode_school_id,
                    "raw_school_name": raw_school_name,
                    "canonical_school_name": canonical_name,
                    "school_category": category,
                    "grade": "K5_TOTAL",
                    "enrollment": k5_enrollment,
                    "suppression_flag": k5_supp,
                    "raw_cell_value": k5_raw,
                    "source_file": rel_source,
                    "sheet_name": sname,
                    "source_row": r_idx + 1,
                }
            )

        if is_district_sheet and matched_rows != 1:
            raise ValueError(
                f"Expected 1 Tigard-Tualatin district row in {path.name} [{sname}], got {matched_rows}"
            )
        if not is_district_sheet and matched_rows == 0:
            raise ValueError(
                f"Expected >=1 Tigard-Tualatin school rows in {path.name} [{sname}], got 0"
            )

    if not found_district or not found_school:
        raise ValueError(
            f"Missing District ({found_district}) or School ({found_school}) sheet in {path.name}"
        )

    return records


def list_ode_membership_workbooks(ode_dir: Path = ODE_RAW_DIR) -> list[Path]:
    """Return fallmembershipreport_*.xls* sorted by fall year, ignoring ESSA/Post-Secondary."""
    files = [
        p
        for p in ode_dir.glob("fallmembershipreport_*.xls*")
        if p.is_file() and not p.name.startswith("~$")
    ]
    return sorted(files, key=lambda p: infer_school_year_from_filename(p)[1])


def parse_all_ode_workbooks(ode_dir: Path = ODE_RAW_DIR) -> pd.DataFrame:
    """Parse all ODE Fall Membership workbooks into the canonical observed_enrollment panel."""
    all_records: list[dict[str, Any]] = []
    for path in list_ode_membership_workbooks(ode_dir):
        all_records.extend(parse_ode_workbook(path))

    df = pd.DataFrame(all_records, columns=OBSERVED_COLUMNS)
    df["fall_year"] = df["fall_year"].astype("int64")
    df["source_row"] = df["source_row"].astype("int64")
    df["enrollment"] = df["enrollment"].astype("float64")
    df["suppression_flag"] = df["suppression_flag"].astype("bool")
    df["ode_district_id"] = df["ode_district_id"].astype("string")
    df["ode_school_id"] = df["ode_school_id"].astype("string")

    grade_order = {g: i for i, g in enumerate(GRADE_OUTPUT_ORDER)}
    df["_grade_ord"] = df["grade"].map(grade_order)
    df["_is_dist"] = (df["school_category"] == "district_total").astype(int)
    df = (
        df.sort_values(["fall_year", "_is_dist", "canonical_school_name", "_grade_ord"])
        .drop(columns=["_grade_ord", "_is_dist"])
        .reset_index(drop=True)
    )
    return df


def write_observed_enrollment(
    observed_df: pd.DataFrame,
    processed_dir: Path = PROCESSED_DIR,
) -> tuple[Path, Path]:
    """Write observed_enrollment.{parquet,csv} to processed_dir."""
    processed_dir.mkdir(parents=True, exist_ok=True)
    parquet_path = processed_dir / "observed_enrollment.parquet"
    csv_path = processed_dir / "observed_enrollment.csv"
    observed_df.to_parquet(parquet_path, index=False)
    observed_df.to_csv(csv_path, index=False)
    return parquet_path, csv_path


def run_ode_pipeline(
    ode_dir: Path = ODE_RAW_DIR,
    processed_dir: Path = PROCESSED_DIR,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Parse all ODE workbooks, reconcile district K-5 totals, and save processed outputs."""
    observed_df = parse_all_ode_workbooks(ode_dir=ode_dir)
    reconciliation_df = reconcile_district_k5(observed_df)
    write_observed_enrollment(observed_df, processed_dir=processed_dir)
    write_reconciliation(reconciliation_df, processed_dir=processed_dir)
    return observed_df, reconciliation_df


if __name__ == "__main__":
    obs, rec = run_ode_pipeline()
    print(f"Parsed {len(obs)} rows across {obs['school_year'].nunique()} school years.")
    print(rec.to_string(index=False))
