from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from ttsd_forecast import pipeline_v1
from ttsd_forecast.config import CANONICAL_11_SCHOOLS, FIGURES_DIR, PROCESSED_DIR, REPORTS_DIR, REPO_ROOT
from ttsd_forecast.report.build_v1 import build_report, generate_report_markdown
from ttsd_forecast.report.figures import generate_all_figures

EXPECTED_FIGURES = (
    "01_district_k5_and_births.png",
    "02_art_rutkin_superzone_decomposition.png",
    "03_psu_vintage_spaghetti_and_bias.png",
    "04_alberta_rider_gpr_profile.png",
    "05_v1_forecast_11_schools.png",
    "06_capacity_stress_test.png",
)

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
LEAK_PATTERN = re.compile(r"\b(NaN|nan|None|<NA>|inf|-inf)\b")


def test_figures_generated_with_valid_png_headers(tmp_path: Path) -> None:
    """Verify figures.py reads processed data and writes 6 valid 300-DPI PNG files."""
    # Check generated artifacts on disk
    for fname in EXPECTED_FIGURES:
        fpath = FIGURES_DIR / fname
        assert fpath.exists(), f"Missing figure: {fpath}"
        raw = fpath.read_bytes()
        assert len(raw) > 50_000, f"Figure too small ({len(raw)} bytes): {fpath}"
        assert raw.startswith(PNG_MAGIC), f"Invalid PNG magic header in {fpath}"

    # Verify programmatic regeneration into an isolated temp directory
    rebuilt = generate_all_figures(processed_dir=PROCESSED_DIR, figures_dir=tmp_path)
    assert [p.name for p in rebuilt] == list(EXPECTED_FIGURES)
    for p in rebuilt:
        assert p.exists()
        data = p.read_bytes()
        assert data.startswith(PNG_MAGIC)
        assert len(data) > 50_000


def test_build_v1_report_sections_claims_and_no_leaks(tmp_path: Path) -> None:
    """Verify build_v1.py generates a complete, data-driven report with zero NaN/None leaks."""
    report_path = REPORTS_DIR / "v1_audit_and_baseline.md"
    assert report_path.exists(), "reports/v1_audit_and_baseline.md missing"

    rebuilt_path = build_report(
        processed_dir=PROCESSED_DIR,
        reports_dir=tmp_path,
    )
    rebuilt_text = rebuilt_path.read_text(encoding="utf-8")
    disk_text = report_path.read_text(encoding="utf-8")
    assert rebuilt_text == disk_text, "On-disk report differs from fresh build_report() output"
    assert generate_report_markdown(processed_dir=PROCESSED_DIR) == disk_text

    # No NaN / None leaks
    leaks = LEAK_PATTERN.findall(disk_text)
    assert not leaks, f"Found unexpected NaN/None/inf leaks in report: {leaks}"

    # Required top-level sections & 5 Milestone 1 questions
    required_phrases = [
        "## Executive Summary",
        "## Answers to the 5 Milestone 1 Research Questions",
        "### Q1.",
        "### Q2.",
        "### Q3.",
        "### Q4.",
        "### Q5.",
        "## 5-Layer Evaluation Rubric Scorecard",
        "### Layer 1:",
        "### Layer 2:",
        "### Layer 3 & Layer 4:",
        "### 3. Layer 5:",
        "## Full 20-Claim Closure Report Fact-Check Ledger",
        "## School-by-School & District Forecast Summary",
        "prelim_2026_27_anchor",
        "audited_2025_26_anchor",
        "## Capacity Reconciliation & Closure Stress-Test",
        "Regime A",
        "Regime B1",
        "Regime B2",
        "Swing Space",
        "## Public-Data Limitations & Milestone 2 (v2) Next Steps",
    ]
    for phrase in required_phrases:
        assert phrase in disk_text, f"Missing required section/phrase in report: {phrase}"

    # All 6 figure embeds
    for fname in EXPECTED_FIGURES:
        assert f"(figures/{fname})" in disk_text, f"Missing markdown image embed for {fname}"

    # All 11 canonical schools present
    for school in CANONICAL_11_SCHOOLS:
        assert school in disk_text, f"Missing school {school} in report"

    # All 20 claims & all 4 verdict types present
    claims = json.loads((PROCESSED_DIR / "closure_report_claims.json").read_text(encoding="utf-8"))["claims"]
    assert len(claims) == 20
    for c in claims:
        assert c["claim_id"] in disk_text, f"Missing claim_id {c['claim_id']}"
    for verdict in ("verified", "verified_with_caveat", "discrepancy", "unverifiable_publicly"):
        assert f"**{verdict}**" in disk_text, f"Missing verdict {verdict}"


def test_readme_reproduction_commands_and_no_leaks() -> None:
    """Verify README.md contains exact reproduction commands, layout, summary, and zero leaks."""
    readme_path = REPO_ROOT / "README.md"
    assert readme_path.exists()
    text = readme_path.read_text(encoding="utf-8")

    leaks = LEAK_PATTERN.findall(text)
    assert not leaks, f"Found unexpected NaN/None/inf leaks in README.md: {leaks}"

    for required in (
        "uv sync",
        "uv run python -m ttsd_forecast.pipeline_v1 --skip-fetch",
        "uv run pytest -v",
        "reports/v1_audit_and_baseline.md",
        "Repository Directory Layout",
        "Milestone 1 (v1) Summary",
    ):
        assert required in text, f"Missing required text in README.md: {required}"


def test_pipeline_v1_cli_and_orchestration(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Verify pipeline_v1.py CLI flags, --skip-fetch gating, and exact stage orchestration order."""
    # CLI flag parsing & --help exit 0
    assert pipeline_v1._parse_args([]).skip_fetch is False
    assert pipeline_v1._parse_args(["--skip-fetch"]).skip_fetch is True
    proc = subprocess.run(
        [sys.executable, "-m", "ttsd_forecast.pipeline_v1", "--help"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "--skip-fetch" in proc.stdout

    # Stage orchestration order & skip_fetch toggle
    calls: list[str] = []

    def _rec(name: str, ret):
        def _fn(*args, **kwargs):
            calls.append(name)
            return ret

        return _fn

    monkeypatch.setattr(pipeline_v1, "run_all_fetches", _rec("fetch", None))
    monkeypatch.setattr(pipeline_v1, "run_ode_pipeline", _rec("ode", ([1], [1])))
    monkeypatch.setattr(pipeline_v1, "run_super_zone_pipeline", _rec("art_rutkin", ([1], [1])))
    monkeypatch.setattr(pipeline_v1, "write_oha_births", _rec("oha", None))
    monkeypatch.setattr(pipeline_v1, "write_psu_outputs", _rec("psu_pdfs", (Path("a"), Path("b"), Path("c"), Path("d"), [1])))
    monkeypatch.setattr(pipeline_v1, "run_closure_parse", _rec("closure_report", {}))
    monkeypatch.setattr(pipeline_v1, "run_vintage_backtest", _rec("vintage_backtest", ([1], [1])))
    monkeypatch.setattr(
        pipeline_v1,
        "run_closure_factcheck",
        _rec("closure_factcheck", {"metadata": {"verdict_counts": {}}}),
    )
    monkeypatch.setattr(pipeline_v1, "run_model_backtest", _rec("model_backtest", ([1], [1])))
    monkeypatch.setattr(pipeline_v1, "run_cohort_v1", _rec("cohort_v1", ([1], [1], [1], [1])))
    monkeypatch.setattr(pipeline_v1, "run_stress_test", _rec("stress_test", ([1], [1], [1])))
    monkeypatch.setattr(pipeline_v1, "generate_all_figures", _rec("figures", [Path(f) for f in EXPECTED_FIGURES]))
    monkeypatch.setattr(pipeline_v1, "build_report", _rec("build_v1", tmp_path / "v1_audit_and_baseline.md"))

    expected_post_fetch = [
        "ode",
        "art_rutkin",
        "oha",
        "psu_pdfs",
        "closure_report",
        "vintage_backtest",
        "closure_factcheck",
        "model_backtest",
        "cohort_v1",
        "stress_test",
        "figures",
        "build_v1",
    ]

    summary_skip = pipeline_v1.run_pipeline(
        skip_fetch=True,
        processed_dir=tmp_path / "processed",
        figures_dir=tmp_path / "figures",
        reports_dir=tmp_path / "reports",
    )
    assert summary_skip["skip_fetch"] is True
    assert calls == expected_post_fetch

    calls.clear()
    summary_full = pipeline_v1.run_pipeline(
        skip_fetch=False,
        processed_dir=tmp_path / "processed",
        figures_dir=tmp_path / "figures",
        reports_dir=tmp_path / "reports",
    )
    assert summary_full["skip_fetch"] is False
    assert calls == ["fetch", *expected_post_fetch]
