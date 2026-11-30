from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path
from typing import Any

from ttsd_forecast.config import DATA_DIR, FIGURES_DIR, PROCESSED_DIR, RAW_DIR, REPORTS_DIR
from ttsd_forecast.report import build_website_v5

logger = logging.getLogger(__name__)


def run_pipeline(
    *,
    skip_fetch: bool = False,
    raw_dir: Path = RAW_DIR,
    data_dir: Path = DATA_DIR,
    processed_dir: Path = PROCESSED_DIR,
    figures_dir: Path = FIGURES_DIR,
    reports_dir: Path = REPORTS_DIR,
    docs_dir: Path = build_website_v5.DOCS_DIR,
) -> dict[str, Any]:
    """Run the end-to-end Milestone 5 (v5) static public website compilation pipeline."""
    t0 = time.perf_counter()
    docs_dir.mkdir(parents=True, exist_ok=True)

    if skip_fetch:
        logger.info("Milestone 5 builds offline from local v1–v4 datasets, figures & reports (--skip-fetch).")
    else:
        logger.info("Milestone 5 compiles strictly from local v1–v4 datasets, figures & reports (run pipeline_v1..v4 to refresh inputs).")

    logger.info("[1/4] Assembling unified v1–v4 JSON payload (11 schools, 10 options, 8 shifts, 1,696 streets)...")
    site_data = build_website_v5.build_site_payload(
        processed_dir=processed_dir,
        raw_dir=raw_dir,
        data_dir=data_dir,
        reports_dir=reports_dir,
    )

    logger.info("[2/4] Syncing 15 PNG figures, 17 CSV/JSON data pack files, workbench.html, .nojekyll & DEPLOY.md...")
    sync_counts = build_website_v5.sync_static_assets(
        raw_dir=raw_dir,
        data_dir=data_dir,
        processed_dir=processed_dir,
        figures_dir=figures_dir,
        reports_dir=reports_dir,
        docs_dir=docs_dir,
    )

    logger.info("[3/4] Rendering all 9 Markdown reports to HTML (with sticky TOC, print & raw .md)...")
    report_paths = build_website_v5.render_all_reports(
        reports_dir=reports_dir,
        docs_dir=docs_dir,
    )

    logger.info("[4/4] Writing zero-CDN CSS/JS assets, site_data.js & 7 interactive HTML pages...")
    page_paths = build_website_v5.write_website_pages(
        site_data=site_data,
        docs_dir=docs_dir,
    )

    elapsed = time.perf_counter() - t0
    site_data_kb = round((docs_dir / "assets" / "site_data.js").stat().st_size / 1024.0, 1)
    logger.info("Milestone 5 static website pipeline completed in %.2fs.", elapsed)
    return {
        "skip_fetch": skip_fetch,
        "elapsed_seconds": elapsed,
        "docs_dir": docs_dir,
        "pages": [*page_paths, docs_dir / "workbench.html"],
        "reports": report_paths,
        "figures_count": sync_counts["figures"],
        "data_files_count": sync_counts["data_files"],
        "site_data_kb": site_data_kb,
        "n_streets": site_data["meta"]["n_streets"],
        "n_shifts": site_data["meta"]["n_shifts"],
        "n_manifest_files": site_data["meta"]["n_manifest_files"],
    }


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the reproducible Milestone 5 (v5) TTSD zero-CDN static website generator (docs/)."
    )
    parser.add_argument(
        "--skip-fetch",
        action="store_true",
        help="Accepted for CLI parity with pipeline_v1..v4; Milestone 5 compiles offline from local datasets.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = _parse_args(argv)
    summary = run_pipeline(skip_fetch=args.skip_fetch)
    print(
        f"Milestone 5 pipeline complete in {summary['elapsed_seconds']:.2f}s | "
        f"Pages: {len(summary['pages'])} | Reports: {len(summary['reports'])} | "
        f"Figures: {summary['figures_count']} | Data Pack: {summary['data_files_count']} | "
        f"site_data.js: {summary['site_data_kb']} KB"
    )


if __name__ == "__main__":
    main()
