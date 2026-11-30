from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from ttsd_forecast import pipeline_v2
from ttsd_forecast.config import CANONICAL_11_SCHOOLS, FIGURES_DIR, PROCESSED_DIR, RAW_DIR, REPORTS_DIR, REPO_ROOT
from ttsd_forecast.report.build_v2 import build_v2_report, generate_v2_report_markdown
from ttsd_forecast.report.figures_v2 import generate_v2_figures

EXPECTED_V2_FIGURES = (
    "07_attendance_boundaries_and_acs_aging.png",
    "08_housing_turnover_and_prices_by_school.png",
    "09_approved_housing_pipeline_and_sgr_yield.png",
    "10_v2_source_decomposition_2031_32.png",
    "11_v2_housing_adjusted_capacity_stress_test.png",
)

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
LEAK_PATTERN = re.compile(r"\b(NaN|nan|None|<NA>|inf|-inf)\b")


def test_v2_figures_generated_with_valid_png_headers(tmp_path: Path) -> None:
    """Verify figures_v2.py sets Agg/MPLCONFIGDIR, reads processed data, and writes 5 valid 300-DPI PNGs."""
    fig_src = (REPO_ROOT / "src" / "ttsd_forecast" / "report" / "figures_v2.py").read_text(encoding="utf-8")
    assert 'os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")' in fig_src
    assert 'matplotlib.use("Agg")' in fig_src
    assert fig_src.index('matplotlib.use("Agg")') < fig_src.index("import matplotlib.pyplot")

    for fname in EXPECTED_V2_FIGURES:
        fpath = FIGURES_DIR / fname
        assert fpath.exists(), f"Missing v2 figure: {fpath}"
        raw = fpath.read_bytes()
        assert len(raw) > 50_000, f"Figure too small ({len(raw)} bytes): {fpath}"
        assert raw.startswith(PNG_MAGIC), f"Invalid PNG magic header in {fpath}"

    rebuilt = generate_v2_figures(processed_dir=PROCESSED_DIR, raw_dir=RAW_DIR, figures_dir=tmp_path)
    assert [p.name for p in rebuilt] == list(EXPECTED_V2_FIGURES)
    for p in rebuilt:
        assert p.exists()
        data = p.read_bytes()
        assert data.startswith(PNG_MAGIC)
        assert len(data) > 50_000


def test_build_v2_report_sections_tables_embeds_and_no_leaks(tmp_path: Path) -> None:
    """Verify build_v2.py regenerates reports/v2_housing_gis_report.md identically with zero leaks."""
    report_path = REPORTS_DIR / "v2_housing_gis_report.md"
    assert report_path.exists(), "reports/v2_housing_gis_report.md missing"

    rebuilt_path = build_v2_report(
        processed_dir=PROCESSED_DIR,
        reports_dir=tmp_path,
    )
    rebuilt_text = rebuilt_path.read_text(encoding="utf-8")
    disk_text = report_path.read_text(encoding="utf-8")
    assert rebuilt_text == disk_text, "On-disk v2 report differs from fresh build_v2_report() output"
    assert generate_v2_report_markdown(processed_dir=PROCESSED_DIR) == disk_text

    leaks = LEAK_PATTERN.findall(disk_text)
    assert not leaks, f"Found unexpected NaN/None/inf leaks in v2 report: {leaks}"
    assert not re.findall(r"\{[^}]+\}", disk_text), "Found uninterpolated template braces in v2 report"

    required_phrases = [
        "## Executive Summary:",
        "## Answers to Milestone 2 Research Questions (Q6 & Q7)",
        "### Q6.",
        "### Q7.",
        "## 1. GIS Boundary Georeferencing QC & 2024 ACS 5-Year School Profiles",
        "59.90 m",
        "4112240",
        "Mary Woodward Elementary School",
        "CV > 30%",
        "## 2. Metro RLIS Taxlot Stock, Valuation, Turnover & Formal 5-Hypothesis Evaluation",
        "King City 55+",
        "Bull Mountain",
        "## 3. Empirical SGR Evolution & 4-Vintage FLO Pipeline Realization Audit",
        "## 4. Non-Double-Counted `2026-2032` v2 Forecast, Source Decomposition & Sensitivity",
        "Symmetric Slowdown",
        "Woodland Hearth",
        "## 5. v1 vs. v2 Housing-Adjusted Capacity Utilization Stress-Test",
        "Regime_B2_Proportional_Sens",
        "100% Breach",
        "## 6. Explicit Public-Data Limitations",
        "YEARBUILT=0",
    ]
    for phrase in required_phrases:
        assert phrase in disk_text, f"Missing required section/phrase in v2 report: {phrase}"

    for fname in EXPECTED_V2_FIGURES:
        assert f"(figures/{fname})" in disk_text, f"Missing markdown image embed for {fname}"

    for school in CANONICAL_11_SCHOOLS:
        assert school in disk_text, f"Missing school {school} in v2 report"

    hyp = json.loads((PROCESSED_DIR / "turnover_hypothesis_tests.json").read_text(encoding="utf-8"))
    for h in hyp["hypotheses"]:
        assert h["hypothesis_id"] in disk_text
        assert f"**{h['verdict']}**" in disk_text


def test_readme_preserves_v1_and_adds_v2_with_no_leaks() -> None:
    """Verify README.md satisfies all Milestone 1 and Milestone 2 checks with zero NaN/None leaks."""
    readme_path = REPO_ROOT / "README.md"
    assert readme_path.exists()
    text = readme_path.read_text(encoding="utf-8")

    leaks = LEAK_PATTERN.findall(text)
    assert not leaks, f"Found unexpected NaN/None/inf leaks in README.md: {leaks}"

    required_v1_and_v2 = (
        "uv sync",
        "uv run python -m ttsd_forecast.pipeline_v1 --skip-fetch",
        "uv run python -m ttsd_forecast.pipeline_v2 --skip-fetch",
        "uv run pytest -v",
        "reports/v1_audit_and_baseline.md",
        "reports/v2_housing_gis_report.md",
        "Repository Directory Layout",
        "Milestone 1 (v1) Summary",
        "Milestone 2 (v2) Summary",
        "pipeline_v2.py",
        "figures_v2.py",
        "build_v2.py",
    )
    for required in required_v1_and_v2:
        assert required in text, f"Missing required text in README.md: {required}"


def test_pipeline_v2_cli_and_orchestration(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Verify pipeline_v2.py CLI flags, --skip-fetch gating, and exact stage orchestration order."""
    assert pipeline_v2._parse_args([]).skip_fetch is False
    assert pipeline_v2._parse_args(["--skip-fetch"]).skip_fetch is True
    proc = subprocess.run(
        [sys.executable, "-m", "ttsd_forecast.pipeline_v2", "--help"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "--skip-fetch" in proc.stdout

    calls: list[str] = []

    def _rec(name: str, ret):
        def _fn(*args, **kwargs):
            calls.append(name)
            return ret

        return _fn

    monkeypatch.setattr(pipeline_v2, "run_v2_fetches", _rec("fetch_v2", None))
    monkeypatch.setattr(
        pipeline_v2,
        "build_attendance_boundaries",
        _rec("boundaries", SimpleNamespace(qc={"georeferencing": {"control_point_rmse_m": 59.9}})),
    )
    monkeypatch.setattr(
        pipeline_v2,
        "build_census_crosswalk_and_profiles",
        _rec("census_crosswalk", ([1], [1])),
    )
    monkeypatch.setattr(
        pipeline_v2.housing_pipeline,
        "run_all",
        _rec("housing_pipeline", {"housing_pipeline_projects": [1]}),
    )
    monkeypatch.setattr(
        pipeline_v2,
        "build_housing_stock_and_turnover",
        _rec("housing_turnover", ([1], {"hypotheses": [1, 2, 3, 4, 5]})),
    )
    monkeypatch.setattr(
        pipeline_v2.housing_yield_v2,
        "run_all",
        _rec("housing_yield_v2", ([1], [1], [1])),
    )
    monkeypatch.setattr(
        pipeline_v2.stress_test_v2,
        "run_all",
        _rec("stress_test_v2", ([1], [1])),
    )
    monkeypatch.setattr(
        pipeline_v2.figures_v2,
        "generate_v2_figures",
        _rec("figures_v2", [Path(f) for f in EXPECTED_V2_FIGURES]),
    )
    monkeypatch.setattr(
        pipeline_v2.build_v2,
        "build_v2_report",
        _rec("build_v2", tmp_path / "v2_housing_gis_report.md"),
    )

    expected_post_fetch = [
        "boundaries",
        "census_crosswalk",
        "housing_pipeline",
        "housing_turnover",
        "housing_yield_v2",
        "stress_test_v2",
        "figures_v2",
        "build_v2",
    ]

    summary_skip = pipeline_v2.run_pipeline(
        skip_fetch=True,
        processed_dir=tmp_path / "processed",
        figures_dir=tmp_path / "figures",
        reports_dir=tmp_path / "reports",
    )
    assert summary_skip["skip_fetch"] is True
    assert calls == expected_post_fetch

    calls.clear()
    summary_full = pipeline_v2.run_pipeline(
        skip_fetch=False,
        processed_dir=tmp_path / "processed",
        figures_dir=tmp_path / "figures",
        reports_dir=tmp_path / "reports",
    )
    assert summary_full["skip_fetch"] is False
    assert calls == ["fetch_v2", *expected_post_fetch]
