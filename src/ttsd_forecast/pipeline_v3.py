from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path
from typing import Any

from ttsd_forecast.config import FIGURES_DIR, PROCESSED_DIR, REPORTS_DIR
from ttsd_forecast.policy import options_v3
from ttsd_forecast.report import build_v3_board_package, dashboard_v3, figures_v3

logger = logging.getLogger(__name__)


def run_pipeline(
    *,
    skip_fetch: bool = False,
    processed_dir: Path = PROCESSED_DIR,
    figures_dir: Path = FIGURES_DIR,
    reports_dir: Path = REPORTS_DIR,
) -> dict[str, Any]:
    """Run the end-to-end Milestone 3 (v3) policy options, figures, board package & dashboard pipeline."""
    t0 = time.perf_counter()
    processed_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)
    board_dir = reports_dir / "board_package"
    board_dir.mkdir(parents=True, exist_ok=True)

    if skip_fetch:
        logger.info("Milestone 3 uses local v1/v2 processed inputs (--skip-fetch); no network fetch needed.")
    else:
        logger.info("Milestone 3 operates strictly from local processed datasets (run pipeline_v1/v2 to refresh raw inputs).")

    logger.info("[1/4] Running v3 policy options (0-5), 2036 outlook & split-grade/finance models...")
    policy_df, outlook_df, sg_fin_df, scorecard = options_v3.run_all(processed_dir=processed_dir)

    logger.info("[2/4] Rendering Milestone 3 board-ready 300-DPI figures (12..13)...")
    figure_paths = figures_v3.generate_v3_figures(
        processed_dir=processed_dir,
        figures_dir=figures_dir,
    )

    logger.info("[3/4] Building Milestone 3 4-document board communication package...")
    board_package_paths = build_v3_board_package.build_board_package(
        processed_dir=processed_dir,
        output_dir=board_dir,
    )

    logger.info("[4/4] Building self-contained interactive HTML dashboard...")
    dashboard_path = dashboard_v3.build_interactive_dashboard(
        processed_dir=processed_dir,
        output_path=reports_dir / "ttsd_interactive_dashboard.html",
        artifact_mode=False,
    )

    elapsed = time.perf_counter() - t0
    logger.info("Milestone 3 pipeline completed in %.2fs.", elapsed)
    return {
        "skip_fetch": skip_fetch,
        "elapsed_seconds": elapsed,
        "policy_options_rows": len(policy_df),
        "long_range_2036_rows": len(outlook_df),
        "split_grade_finance_rows": len(sg_fin_df),
        "conservation_max_abs_diff": scorecard.get("conservation_max_abs_diff"),
        "figure_paths": figure_paths,
        "board_package_paths": board_package_paths,
        "dashboard_path": dashboard_path,
    }


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the reproducible Milestone 3 (v3) TTSD policy options, board package & interactive dashboard pipeline."
    )
    parser.add_argument(
        "--skip-fetch",
        action="store_true",
        help="Accepted for CLI parity with pipeline_v1/pipeline_v2; Milestone 3 builds offline from processed datasets.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = _parse_args(argv)
    summary = run_pipeline(skip_fetch=args.skip_fetch)
    print(
        f"Milestone 3 pipeline complete in {summary['elapsed_seconds']:.2f}s | "
        f"Figures: {len(summary['figure_paths'])} | "
        f"Board Docs: {len(summary['board_package_paths'])} | "
        f"Dashboard: {summary['dashboard_path']}"
    )


if __name__ == "__main__":
    main()
