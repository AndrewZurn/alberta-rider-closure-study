from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path
from typing import Any

from ttsd_forecast.audit.closure_factcheck import run_closure_factcheck
from ttsd_forecast.audit.vintage_backtest import run_vintage_backtest
from ttsd_forecast.capacity.stress_test import run_all as run_stress_test
from ttsd_forecast.config import (
    FIGURES_DIR,
    MANIFEST_PATH,
    PROCESSED_DIR,
    RAW_DIR,
    REPORTS_DIR,
    REPO_ROOT,
)
from ttsd_forecast.fetch.run_all import run_all_fetches
from ttsd_forecast.model.backtest import run_all as run_model_backtest
from ttsd_forecast.model.cohort_v1 import run_all as run_cohort_v1
from ttsd_forecast.parse.closure_report import run_all as run_closure_parse
from ttsd_forecast.parse.ode import run_ode_pipeline
from ttsd_forecast.parse.oha import write_oha_births
from ttsd_forecast.parse.psu_pdfs import write_psu_outputs
from ttsd_forecast.reconcile.art_rutkin import run_super_zone_pipeline
from ttsd_forecast.report.build_v1 import build_report
from ttsd_forecast.report.figures import generate_all_figures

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
    """Run the end-to-end Milestone 1 (v1) TTSD enrollment audit and forecast pipeline."""
    t0 = time.perf_counter()
    processed_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    if not skip_fetch:
        logger.info("[1/12] Fetching public raw datasets...")
        run_all_fetches()
    else:
        logger.info("[1/12] Skipping network fetch (--skip-fetch); using local raw files.")

    logger.info("[2/12] Parsing ODE Fall Membership workbooks & reconciling K-5 totals...")
    obs_df, rec_df = run_ode_pipeline(ode_dir=raw_dir / "ode", processed_dir=processed_dir)

    logger.info("[3/12] Building boundary-consistent Super-Zones (Art Rutkin & Durham/Bridgeport)...")
    sz_df, _ = run_super_zone_pipeline(processed_dir=processed_dir)

    logger.info("[4/12] Parsing OHA resident birth workbooks...")
    write_oha_births(oha_dir=raw_dir / "oha", out_dir=processed_dir)

    logger.info("[5/12] Parsing PSU PRC / FLO Analytics forecast PDFs...")
    v_pq, _, b_pq, _, psu_summaries = write_psu_outputs(
        psu_dir=raw_dir / "psu_forecasts",
        out_dir=processed_dir,
    )

    logger.info("[6/12] Parsing Nov 2026 Closure Report, 2024 LRFP, & Ed Adequacy PDFs...")
    ttsd_dir = raw_dir / "ttsd"
    psu_dir = raw_dir / "psu_forecasts"
    closure_outputs = run_closure_parse(
        output_dir=processed_dir,
        closure_pdf_path=ttsd_dir / "ClosureBoundaryReport11526.pdf",
        lrfp_pdf_path=ttsd_dir / "ttsd_2024_Long_Range_Facility_Plan.pdf",
        ed_adequacy_pdf_path=ttsd_dir / "ttsd_2024_Educational_Adequacy_Report.pdf",
        faq_pdf_path=ttsd_dir / "ttsd_Community_Boundary_Update_FAQ.pdf",
        art_rutkin_profile_path=ttsd_dir / "ttsd_Art_Rutkin_Elementary_Profile.pdf",
        forecast_2026_27_path=psu_dir / "ttsd_Enrollment_Forecast_2026-2027_to_2035-2036.pdf",
    )

    logger.info("[7/12] Running multi-vintage PSU/FLO accuracy audit...")
    err_df, met_df = run_vintage_backtest(processed_dir=processed_dir)

    logger.info("[8/12] Running 20-claim Closure Report fact-check & Alberta Rider profile...")
    factcheck_res = run_closure_factcheck(processed_dir=processed_dir)

    logger.info("[9/12] Running strictly causal rolling backtest & model ablations...")
    _, bt_summary_df = run_model_backtest(processed_dir=processed_dir)

    logger.info("[10/12] Generating independent v1 K-5 forecasts (2026-27 to 2031-32)...")
    by_grade_df, k5_df, _, cov_df = run_cohort_v1(processed_dir=processed_dir)

    logger.info("[11/12] Running capacity utilization stress-test & tipping-point solver...")
    stress_df, _, _ = run_stress_test(processed_dir=processed_dir)

    logger.info("[12/12] Rendering 6 publication figures & Milestone 1 Markdown report...")
    figure_paths = generate_all_figures(processed_dir=processed_dir, figures_dir=figures_dir)
    report_path = build_report(
        processed_dir=processed_dir,
        manifest_path=manifest_path,
        reports_dir=reports_dir,
        repo_root=repo_root,
    )

    elapsed = time.perf_counter() - t0
    logger.info("Pipeline completed in %.2fs.", elapsed)
    return {
        "skip_fetch": skip_fetch,
        "elapsed_seconds": elapsed,
        "observed_rows": len(obs_df),
        "reconciliation_years": len(rec_df),
        "super_zone_rows": len(sz_df),
        "psu_vintages_parsed": len(psu_summaries),
        "psu_vintages_path": v_pq,
        "psu_births_path": b_pq,
        "closure_outputs": closure_outputs,
        "psu_audit_errors_rows": len(err_df),
        "psu_audit_metrics_rows": len(met_df),
        "factcheck_verdicts": factcheck_res["metadata"]["verdict_counts"],
        "backtest_rows": len(bt_summary_df),
        "forecast_by_grade_rows": len(by_grade_df),
        "forecast_k5_rows": len(k5_df),
        "loo_coverage_rows": len(cov_df),
        "stress_test_rows": len(stress_df),
        "figure_paths": figure_paths,
        "report_path": report_path,
    }


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the reproducible Milestone 1 TTSD K-5 audit & forecast pipeline."
    )
    parser.add_argument(
        "--skip-fetch",
        action="store_true",
        help="Skip downloading raw data and rebuild strictly from existing data/raw/ files.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = _parse_args(argv)
    summary = run_pipeline(skip_fetch=args.skip_fetch)
    print(
        f"Milestone 1 pipeline complete in {summary['elapsed_seconds']:.2f}s | "
        f"Figures: {len(summary['figure_paths'])} | Report: {summary['report_path']}"
    )


if __name__ == "__main__":
    main()
