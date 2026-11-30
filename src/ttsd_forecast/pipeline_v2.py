from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path
from typing import Any

from ttsd_forecast.capacity import stress_test_v2
from ttsd_forecast.config import (
    FIGURES_DIR,
    MANIFEST_PATH,
    PROCESSED_DIR,
    RAW_DIR,
    REPORTS_DIR,
    REPO_ROOT,
)
from ttsd_forecast.fetch.run_v2 import run_v2_fetches
from ttsd_forecast.model import housing_yield_v2
from ttsd_forecast.parse import housing_pipeline
from ttsd_forecast.report import build_v2, figures_v2
from ttsd_forecast.spatial.boundaries import build_attendance_boundaries
from ttsd_forecast.spatial.census_crosswalk import build_census_crosswalk_and_profiles
from ttsd_forecast.spatial.housing_turnover import build_housing_stock_and_turnover

logger = logging.getLogger(__name__)


def run_pipeline(
    *,
    skip_fetch: bool = False,
    raw_dir: Path = RAW_DIR,
    processed_dir: Path = PROCESSED_DIR,
    figures_dir: Path = FIGURES_DIR,
    reports_dir: Path = REPORTS_DIR,
    manifest_path: Path = MANIFEST_PATH,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    """Run the end-to-end Milestone 2 (v2) GIS, housing pipeline/turnover, forecast & stress-test pipeline."""
    t0 = time.perf_counter()
    processed_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    if not skip_fetch:
        logger.info("[1/9] Fetching Milestone 2 public Census, GIS & housing raw datasets...")
        run_v2_fetches()
    else:
        logger.info("[1/9] Skipping network fetch (--skip-fetch); using local raw files.")

    logger.info("[2/9] Extracting & georeferencing 2026-27 attendance boundaries...")
    georef_res = build_attendance_boundaries(output_dir=processed_dir)

    logger.info("[3/9] Building 2020 DHC block crosswalk & 2024 ACS school profiles...")
    cw_df, csp_df = build_census_crosswalk_and_profiles(output_dir=processed_dir)

    logger.info("[4/9] Extracting FLO SGRs, 4-vintage housing pipeline & realization audit...")
    pipe_outputs = housing_pipeline.run_all(
        psu_dir=raw_dir / "psu_forecasts",
        closure_pdf=raw_dir / "ttsd" / "ClosureBoundaryReport11526.pdf",
        processed_dir=processed_dir,
    )

    logger.info("[5/9] Joining Metro RLIS taxlots, computing housing turnover & testing AR hypotheses...")
    stock_df, hyp_results = build_housing_stock_and_turnover(
        boundaries_path=processed_dir / "attendance_boundaries_2026_27.geojson",
        taxlots_path=raw_dir / "gis_housing" / "metro_rlis_taxlots_ttsd_bbox.json",
        taxlots_addl_path=raw_dir / "gis_housing" / "metro_rlis_taxlot_additional_ttsd_bbox.json",
        census_profiles_path=processed_dir / "census_school_profiles.parquet",
        observed_path=processed_dir / "observed_enrollment.parquet",
        prelim_path=processed_dir / "prelim_2026_27_enrollment.parquet",
        closure_factcheck_path=processed_dir / "closure_factcheck_results.json",
        output_dir=processed_dir,
    )

    logger.info("[6/9] Computing non-double-counted v2 housing yield, forecast & 4-component decomposition...")
    sched_df, summary_df, decomp_df = housing_yield_v2.run_all(processed_dir=processed_dir)

    logger.info("[7/9] Running v2 housing-adjusted capacity utilization stress-test...")
    stress_df, breach_df = stress_test_v2.run_all(processed_dir=processed_dir)

    logger.info("[8/9] Rendering 5 Milestone 2 publication figures (07..11)...")
    figure_paths = figures_v2.generate_v2_figures(
        processed_dir=processed_dir,
        raw_dir=raw_dir,
        figures_dir=figures_dir,
    )

    logger.info("[9/9] Building Milestone 2 data-driven Markdown report...")
    report_path = build_v2.build_v2_report(
        processed_dir=processed_dir,
        manifest_path=manifest_path,
        reports_dir=reports_dir,
        repo_root=repo_root,
    )

    elapsed = time.perf_counter() - t0
    logger.info("Milestone 2 pipeline completed in %.2fs.", elapsed)
    return {
        "skip_fetch": skip_fetch,
        "elapsed_seconds": elapsed,
        "georef_rmse_m": (
            georef_res.qc["georeferencing"]["control_point_rmse_m"]
            if hasattr(georef_res, "qc") and isinstance(georef_res.qc, dict)
            else None
        ),
        "crosswalk_rows": len(cw_df),
        "census_profile_rows": len(csp_df),
        "pipeline_project_rows": len(pipe_outputs["housing_pipeline_projects"]),
        "housing_stock_rows": len(stock_df),
        "hypothesis_count": len(hyp_results.get("hypotheses", [])),
        "yield_schedule_rows": len(sched_df),
        "v2_summary_rows": len(summary_df),
        "source_decomposition_rows": len(decomp_df),
        "stress_test_rows": len(stress_df),
        "tipping_point_rows": len(breach_df),
        "figure_paths": figure_paths,
        "report_path": report_path,
    }


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the reproducible Milestone 2 (v2) TTSD GIS, housing & capacity stress-test pipeline."
    )
    parser.add_argument(
        "--skip-fetch",
        action="store_true",
        help="Skip downloading raw data and rebuild strictly from existing data/raw/ and Milestone 1 processed files.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = _parse_args(argv)
    summary = run_pipeline(skip_fetch=args.skip_fetch)
    print(
        f"Milestone 2 pipeline complete in {summary['elapsed_seconds']:.2f}s | "
        f"Figures: {len(summary['figure_paths'])} | Report: {summary['report_path']}"
    )


if __name__ == "__main__":
    main()
