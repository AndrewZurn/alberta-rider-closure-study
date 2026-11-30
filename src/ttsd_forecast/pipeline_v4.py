from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path
from typing import Any

from ttsd_forecast.config import FIGURES_DIR, PROCESSED_DIR, RAW_DIR, REPORTS_DIR
from ttsd_forecast.policy import transportation_v4
from ttsd_forecast.report import build_v4, figures_v4
from ttsd_forecast.spatial import proposed_boundaries

logger = logging.getLogger(__name__)


def run_pipeline(
    *,
    skip_fetch: bool = False,
    raw_dir: Path = RAW_DIR,
    processed_dir: Path = PROCESSED_DIR,
    figures_dir: Path = FIGURES_DIR,
    reports_dir: Path = REPORTS_DIR,
) -> dict[str, Any]:
    """Run the end-to-end Milestone 4 (v4) proposed boundaries, walk-zone, busing & report pipeline."""
    t0 = time.perf_counter()
    processed_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    if skip_fetch:
        logger.info("Milestone 4 builds offline from local raw/processed datasets (--skip-fetch).")
    else:
        logger.info("Milestone 4 builds strictly from local raw/processed datasets (run pipeline_v1/v2 to refresh raw inputs).")

    logger.info("[1/4] Digitizing proposed 2028-29 boundaries, shifts (#1-#9) & parcel/DHC spatial audit...")
    boundary_res = proposed_boundaries.build_proposed_boundaries_and_audit(output_dir=processed_dir)

    logger.info("[2/4] Running parcel distances, ORS 327.043 walk zones & ORS 327.013 transport cost models...")
    transport_res = transportation_v4.run_all(
        processed_dir=processed_dir,
        nces_path=raw_dir / "gis_housing" / "nces_ttsd_schools.geojson",
    )

    logger.info("[3/4] Rendering Milestone 4 300-DPI figures (14..15)...")
    figure_paths = figures_v4.generate_v4_figures(
        processed_dir=processed_dir,
        raw_dir=raw_dir,
        figures_dir=figures_dir,
    )

    logger.info("[4/4] Building Milestone 4 technical audit report (reports/v4_boundaries_and_transportation.md)...")
    report_path = build_v4.build_v4_report(
        processed_dir=processed_dir,
        reports_dir=reports_dir,
    )

    elapsed = time.perf_counter() - t0
    logger.info("Milestone 4 pipeline completed in %.2fs.", elapsed)
    return {
        "skip_fetch": skip_fetch,
        "elapsed_seconds": elapsed,
        "parcel_count": len(boundary_res.parcel_assignments_df),
        "street_lookup_rows": len(transport_res.street_transport_df),
        "transport_rows": len(transport_res.transport_df),
        "per_shift_rows": len(transport_res.per_shift_df),
        "conservation_max_abs_diff": transport_res.scorecard.get("conservation_max_abs_diff"),
        "figure_paths": figure_paths,
        "report_path": report_path,
    }


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the reproducible Milestone 4 (v4) TTSD proposed boundaries, walk-zone & transportation pipeline."
    )
    parser.add_argument(
        "--skip-fetch",
        action="store_true",
        help="Accepted for CLI parity with pipeline_v1/pipeline_v2; Milestone 4 builds offline from local datasets.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = _parse_args(argv)
    summary = run_pipeline(skip_fetch=args.skip_fetch)
    print(
        f"Milestone 4 pipeline complete in {summary['elapsed_seconds']:.2f}s | "
        f"Figures: {len(summary['figure_paths'])} | Report: {summary['report_path']}"
    )


if __name__ == "__main__":
    main()
