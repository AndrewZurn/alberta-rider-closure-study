from __future__ import annotations

import logging
from pathlib import Path

import openpyxl
import pandas as pd

from ttsd_forecast.config import PROCESSED_DIR, RAW_DIR

logger = logging.getLogger(__name__)

OHA_DIR = RAW_DIR / "oha"
OHA_WORKBOOKS: tuple[str, ...] = (
    "birthzipcode1989-2009.xlsx",
    "birthzipcode2010-2019.xlsx",
    "birthzipcode2020-2029.xlsx",
)
TARGET_COUNTIES: tuple[str, ...] = ("Washington", "Clackamas")
TTSD_AREA_ZIPS: tuple[str, ...] = (
    "97223",
    "97224",
    "97062",
    "97219",
    "97035",
    "97070",
    "97140",
)

ZIP_NOTES: dict[str, str] = {
    "97223": "Tigard / Metzger / Bull Mountain (core TTSD)",
    "97224": "Tigard / King City / Durham / Bull Mountain (core TTSD)",
    "97062": "Tualatin (core TTSD)",
    "97219": "SW Portland / Metzger fringe",
    "97035": "Lake Oswego / Rivergrove / Durham fringe",
    "97070": "Wilsonville / South Tualatin fringe",
    "97140": "Sherwood / West Bull Mountain fringe",
}


def _find_header_row(rows: list[tuple[object, ...]]) -> tuple[int, list[tuple[int, int]]]:
    """Locate the 'Resident Zip Code' header row and extract (col_idx, year) pairs."""
    for row_idx, row in enumerate(rows[:10]):
        if not row or row[0] is None:
            continue
        if "resident zip" in str(row[0]).strip().lower():
            year_cols: list[tuple[int, int]] = []
            for col_idx, cell in enumerate(row[1:], start=1):
                if cell is None:
                    continue
                text = str(cell).strip()
                if text.isdigit() and len(text) == 4:
                    year_cols.append((col_idx, int(text)))
            if not year_cols:
                raise ValueError(f"Header row {row_idx} contained no 4-digit year columns: {row}")
            return row_idx, year_cols
    raise ValueError("Could not locate 'Resident Zip Code' header row in OHA sheet")


def _coerce_int(cell: object, context: str) -> int:
    if cell is None or str(cell).strip() == "":
        return 0
    if isinstance(cell, bool):
        raise ValueError(f"Unexpected bool {cell!r} at {context}")
    if isinstance(cell, (int, float)):
        if int(cell) != cell:
            raise ValueError(f"Non-integer numeric {cell!r} at {context}")
        return int(cell)
    text = str(cell).strip().replace(",", "")
    try:
        return int(text)
    except ValueError as exc:
        raise ValueError(f"Unexpected non-numeric cell {cell!r} at {context}") from exc


def _parse_workbook(
    path: Path,
    target_zips: set[str],
) -> tuple[
    dict[tuple[int, str], int],
    dict[tuple[int, str], dict[str, int]],
    dict[int, str],
]:
    """Parse one OHA county-by-ZIP workbook and enforce ZIP sum == county Total checks."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    county_totals: dict[tuple[int, str], int] = {}
    zip_county_counts: dict[tuple[int, str], dict[str, int]] = {}
    year_sources: dict[int, str] = {}

    try:
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            rows = list(ws.iter_rows(values_only=True))
            if len(rows) < 3:
                raise ValueError(f"{path.name} sheet {sheet_name!r} has too few rows ({len(rows)})")

            hdr_idx, year_cols = _find_header_row(rows)
            printed_total: dict[int, int] | None = None
            zip_sums: dict[int, int] = {year: 0 for _, year in year_cols}

            for _, year in year_cols:
                year_sources[year] = path.name

            for r_offset, row in enumerate(rows[hdr_idx + 1 :], start=hdr_idx + 2):
                if not row or row[0] is None:
                    continue
                label = str(row[0]).strip()
                if not label or label.lower() == "end of worksheet":
                    break

                if label.lower() == "total":
                    printed_total = {
                        year: _coerce_int(
                            row[col_idx], f"{path.name}:{sheet_name}:R{r_offset}:{year}"
                        )
                        for col_idx, year in year_cols
                    }
                    continue

                for col_idx, year in year_cols:
                    val = _coerce_int(row[col_idx], f"{path.name}:{sheet_name}:{label}:{year}")
                    zip_sums[year] += val
                    if label in target_zips and val != 0:
                        bucket = zip_county_counts.setdefault((year, label), {})
                        bucket[sheet_name] = bucket.get(sheet_name, 0) + val

            if printed_total is None:
                raise ValueError(f"{path.name} sheet {sheet_name!r} missing 'Total' row")
            if printed_total != zip_sums:
                raise ValueError(
                    f"ZIP sum mismatch in {path.name} sheet {sheet_name!r}: "
                    f"printed={printed_total} vs summed={zip_sums}"
                )

            for _, year in year_cols:
                county_totals[(year, sheet_name)] = printed_total[year]
    finally:
        wb.close()

    return county_totals, zip_county_counts, year_sources


def parse_oha_births(
    oha_dir: Path = OHA_DIR,
    year_min: int = 2000,
    year_max: int = 2025,
) -> pd.DataFrame:
    """Parse OHA birth workbooks into a tidy table of Oregon, county, and TTSD ZIP births."""
    target_zip_set = set(TTSD_AREA_ZIPS)
    all_county_totals: dict[tuple[int, str], int] = {}
    all_zip_counts: dict[tuple[int, str], dict[str, int]] = {}
    year_sources: dict[int, str] = {}
    counties_seen: set[str] = set()

    for fname in OHA_WORKBOOKS:
        fpath = oha_dir / fname
        if not fpath.exists():
            raise FileNotFoundError(f"Missing expected OHA workbook: {fpath}")
        c_totals, z_counts, y_srcs = _parse_workbook(fpath, target_zip_set)
        for (year, county), val in c_totals.items():
            counties_seen.add(county)
            if (year, county) in all_county_totals:
                raise ValueError(f"Duplicate OHA county-year ({year}, {county}) across workbooks")
            all_county_totals[(year, county)] = val
        for (year, zc), breakdown in z_counts.items():
            if (year, zc) in all_zip_counts:
                raise ValueError(f"Duplicate OHA ZIP-year ({year}, {zc}) across workbooks")
            all_zip_counts[(year, zc)] = breakdown
        year_sources.update(y_srcs)

    expected_years = list(range(year_min, year_max + 1))
    missing_years = [y for y in expected_years if y not in year_sources]
    if missing_years:
        raise ValueError(f"Missing requested OHA birth years: {missing_years}")

    records: list[dict[str, object]] = []
    for year in expected_years:
        src = year_sources[year]

        # Oregon Total = sum across all 36 Oregon county worksheets
        or_total = sum(all_county_totals[(year, c)] for c in sorted(counties_seen))
        or_note = f"Sum of {len(counties_seen)} Oregon county sheets"
        if year in (2021, 2022):
            or_note += "; companion CSV lists 1 'Not stated' county birth (ZIP 00000)"
        records.append(
            {
                "year": year,
                "geo_type": "state_total",
                "geo_code": "OR",
                "geo_name": "Oregon Total",
                "births": or_total,
                "county_breakdown": "",
                "data_status": "audited_oha",
                "source_file": src,
                "notes": or_note,
            }
        )

        for county in TARGET_COUNTIES:
            records.append(
                {
                    "year": year,
                    "geo_type": "county",
                    "geo_code": county,
                    "geo_name": county,
                    "births": all_county_totals[(year, county)],
                    "county_breakdown": f"{county}={all_county_totals[(year, county)]}",
                    "data_status": "audited_oha",
                    "source_file": src,
                    "notes": f"{county} County resident births",
                }
            )

        for zip_code in TTSD_AREA_ZIPS:
            breakdown = all_zip_counts.get((year, zip_code), {})
            zip_total = sum(breakdown.values())
            breakdown_str = ", ".join(
                f"{c}={cnt}" for c, cnt in sorted(breakdown.items(), key=lambda kv: (-kv[1], kv[0]))
            )
            records.append(
                {
                    "year": year,
                    "geo_type": "zip",
                    "geo_code": zip_code,
                    "geo_name": zip_code,
                    "births": zip_total,
                    "county_breakdown": breakdown_str,
                    "data_status": "audited_oha",
                    "source_file": src,
                    "notes": ZIP_NOTES[zip_code],
                }
            )

    df = pd.DataFrame.from_records(records)
    df["year"] = df["year"].astype(int)
    df["births"] = df["births"].astype(int)
    return df


def write_oha_births(
    oha_dir: Path = OHA_DIR,
    out_dir: Path = PROCESSED_DIR,
    year_min: int = 2000,
    year_max: int = 2025,
) -> tuple[Path, Path]:
    """Parse OHA birth workbooks and write Parquet + CSV outputs."""
    out_dir.mkdir(parents=True, exist_ok=True)
    df = parse_oha_births(oha_dir=oha_dir, year_min=year_min, year_max=year_max)
    parquet_path = out_dir / "oha_births.parquet"
    csv_path = out_dir / "oha_births.csv"
    df.to_parquet(parquet_path, index=False)
    df.to_csv(csv_path, index=False)
    logger.info("Wrote %d OHA birth rows to %s and %s", len(df), parquet_path, csv_path)
    return parquet_path, csv_path


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    p_path, c_path = write_oha_births()
    out_df = pd.read_parquet(p_path)
    print(f"Wrote {len(out_df)} rows ({out_df['year'].min()}-{out_df['year'].max()}) -> {p_path}, {c_path}")
