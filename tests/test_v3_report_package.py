from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

from ttsd_forecast import pipeline_v3
from ttsd_forecast.config import FIGURES_DIR, PROCESSED_DIR, REPORTS_DIR, REPO_ROOT
from ttsd_forecast.report.build_v3_board_package import (
    BOARD_PACKAGE_FILENAMES,
    build_board_package,
    generate_board_package_markdowns,
)
from ttsd_forecast.report.figures_v3 import generate_v3_figures

EXPECTED_V3_FIGURES = (
    "12_policy_options_scorecard_2031_36.png",
    "13_split_grade_and_long_range_2036.png",
)

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
LEAK_PATTERN = re.compile(r"\b(NaN|nan|None|<NA>|inf|-inf)\b")


def test_v3_figures_generated_with_valid_png_headers(tmp_path: Path) -> None:
    """Verify figures_v3.py sets Agg/MPLCONFIGDIR before pyplot and produces 2 valid 300-DPI PNGs."""
    fig_src = (REPO_ROOT / "src" / "ttsd_forecast" / "report" / "figures_v3.py").read_text(encoding="utf-8")
    assert 'os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")' in fig_src
    assert 'matplotlib.use("Agg")' in fig_src
    assert fig_src.index('matplotlib.use("Agg")') < fig_src.index("import matplotlib.pyplot")

    for fname in EXPECTED_V3_FIGURES:
        fpath = FIGURES_DIR / fname
        assert fpath.exists(), f"Missing v3 figure: {fpath}"
        raw = fpath.read_bytes()
        assert len(raw) > 50_000, f"Figure too small ({len(raw)} bytes): {fpath}"
        assert raw.startswith(PNG_MAGIC), f"Invalid PNG magic header in {fpath}"

    rebuilt = generate_v3_figures(processed_dir=PROCESSED_DIR, figures_dir=tmp_path)
    assert [p.name for p in rebuilt] == list(EXPECTED_V3_FIGURES)
    for p in rebuilt:
        assert p.exists()
        data = p.read_bytes()
        assert data.startswith(PNG_MAGIC)
        assert len(data) > 50_000


def test_build_v3_board_package_deterministic_and_no_leaks(tmp_path: Path) -> None:
    """Verify build_v3_board_package.py generates all 4 board docs deterministically with zero leaks."""
    board_dir = REPORTS_DIR / "board_package"
    rebuilt_paths = build_board_package(processed_dir=PROCESSED_DIR, output_dir=tmp_path)
    assert [p.name for p in rebuilt_paths] == list(BOARD_PACKAGE_FILENAMES)
    generated = generate_board_package_markdowns(processed_dir=PROCESSED_DIR)

    texts: dict[str, str] = {}
    for fname in BOARD_PACKAGE_FILENAMES:
        disk_path = board_dir / fname
        assert disk_path.exists(), f"Missing board package file: {disk_path}"
        disk_text = disk_path.read_text(encoding="utf-8")
        rebuilt_text = (tmp_path / fname).read_text(encoding="utf-8")
        assert disk_text == rebuilt_text, f"On-disk {fname} differs from fresh build_board_package()"
        assert disk_text == generated[fname]

        leaks = LEAK_PATTERN.findall(disk_text)
        assert not leaks, f"Found unexpected NaN/None/inf leaks in {fname}: {leaks}"
        assert not re.findall(r"\{[^}]+\}", disk_text), f"Found uninterpolated braces in {fname}"
        texts[fname] = disk_text

    # 01_executive_briefing_memo.md checks
    memo = texts["01_executive_briefing_memo.md"]
    for phrase in (
        "Option 0: TTSD Proposed B2",
        "Option 1: Keep AR + West Redraw",
        "Option 1b: Keep AR + West + East TWI",
        "Option 2: 2-Yr Swing + Reopen 2030-31",
        "Option 3a: 50/50 + 75 DC Port. + B2",
        "Option 3b: 50/50 + 75 DC Port. (No B2)",
        "Option 4: Close 1979 Mary Woodward",
        "Option 5A: Delay Vote -> Redraw (KT>=60%)",
        "Option 5B: Delay Vote -> Close (KT<40%)",
        "102.7%",
        "1.0050",
        "King City 55+",
        "Bull Mountain",
        "-74",
        "-401",
        "../figures/12_policy_options_scorecard_2031_36.png",
        "../figures/13_split_grade_and_long_range_2036.png",
        "../figures/07_attendance_boundaries_and_acs_aging.png",
        "../figures/11_v2_housing_adjusted_capacity_stress_test.png",
    ):
        assert phrase in memo, f"Missing expected content in 01_executive_briefing_memo.md: {phrase}"

    # 02_presentation_deck_outline.md checks (12 slides)
    deck = texts["02_presentation_deck_outline.md"]
    for slide_num in range(1, 13):
        assert f"## Slide {slide_num}:" in deck, f"Missing Slide {slide_num} in deck outline"
    assert deck.count("**Recommended Visual / Table:**") == 12
    assert deck.count("**Key Takeaways:**") == 12
    assert deck.count("**Speaker Notes:**") == 12

    # 03_public_comment_and_qa_guide.md checks (timed 3-min script ~400-450 words, 1-min script, 10 Q&As)
    qa = texts["03_public_comment_and_qa_guide.md"]
    m_3min = re.search(
        r"## 1\. Timed 3-Minute Public Testimony Script.*?^Good evening.*?(?=^---)",
        qa,
        flags=re.MULTILINE | re.DOTALL,
    )
    assert m_3min is not None, "Could not extract 3-minute script body"
    script_3min_words = len(m_3min.group(0).split())
    assert 390 <= script_3min_words <= 460, f"3-min script word count out of range: {script_3min_words}"
    assert "## 2. Rapid 1-Minute Version" in qa
    for q_num in range(1, 11):
        assert f"### Q{q_num}." in qa, f"Missing Q{q_num} in Q&A guide"

    # 04_technical_questions_for_ttsd.md checks (8 technical points)
    tq = texts["04_technical_questions_for_ttsd.md"]
    for pt_num in range(1, 9):
        assert f"### {pt_num}." in tq, f"Missing Question {pt_num} in 04_technical_questions_for_ttsd.md"
    for phrase in ("3,953", "456", "~300", "88% and 90% TWI retention", "5,850", "OAR 660-023-0200"):
        assert phrase in tq, f"Missing phrase in 04_technical_questions_for_ttsd.md: {phrase}"


def test_readme_preserves_v1_v2_and_adds_v3_with_no_leaks() -> None:
    """Verify README.md satisfies all Milestone 1, 2, and 3 checks with zero NaN/None leaks."""
    readme_path = REPO_ROOT / "README.md"
    assert readme_path.exists()
    text = readme_path.read_text(encoding="utf-8")

    leaks = LEAK_PATTERN.findall(text)
    assert not leaks, f"Found unexpected NaN/None/inf leaks in README.md: {leaks}"

    required_all = (
        "uv sync",
        "uv run python -m ttsd_forecast.pipeline_v1 --skip-fetch",
        "uv run python -m ttsd_forecast.pipeline_v2 --skip-fetch",
        "uv run python -m ttsd_forecast.pipeline_v3 --skip-fetch",
        "uv run pytest -v",
        "reports/v1_audit_and_baseline.md",
        "reports/v2_housing_gis_report.md",
        "reports/board_package/01_executive_briefing_memo.md",
        "reports/board_package/02_presentation_deck_outline.md",
        "reports/board_package/03_public_comment_and_qa_guide.md",
        "reports/board_package/04_technical_questions_for_ttsd.md",
        "reports/ttsd_interactive_dashboard.html",
        "Repository Directory Layout",
        "Milestone 1 (v1) Summary",
        "Milestone 2 (v2) Summary",
        "Milestone 3 (v3) Summary",
        "pipeline_v2.py",
        "pipeline_v3.py",
        "figures_v2.py",
        "figures_v3.py",
        "build_v2.py",
        "build_v3_board_package.py",
        "dashboard_v3.py",
        "options_v3.py",
    )
    for required in required_all:
        assert required in text, f"Missing required text in README.md: {required}"


def test_pipeline_v3_cli_and_orchestration(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Verify pipeline_v3.py CLI flags, stage orchestration order, and dashboard_v3 call signature."""
    assert pipeline_v3._parse_args([]).skip_fetch is False
    assert pipeline_v3._parse_args(["--skip-fetch"]).skip_fetch is True
    proc = subprocess.run(
        [sys.executable, "-m", "ttsd_forecast.pipeline_v3", "--help"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "--skip-fetch" in proc.stdout

    calls: list[str] = []
    dashboard_kwargs: list[dict] = []

    monkeypatch.setattr(
        pipeline_v3.options_v3,
        "run_all",
        lambda **kwargs: (calls.append("options_v3"), ([1], [1], [1], {"conservation_max_abs_diff": 0.0}))[1],
    )
    monkeypatch.setattr(
        pipeline_v3.figures_v3,
        "generate_v3_figures",
        lambda **kwargs: (calls.append("figures_v3"), [Path(f) for f in EXPECTED_V3_FIGURES])[1],
    )
    monkeypatch.setattr(
        pipeline_v3.build_v3_board_package,
        "build_board_package",
        lambda **kwargs: (calls.append("board_package"), [Path(f) for f in BOARD_PACKAGE_FILENAMES])[1],
    )

    def _mock_dash(**kwargs):
        calls.append("dashboard_v3")
        dashboard_kwargs.append(kwargs)
        return kwargs["output_path"]

    monkeypatch.setattr(pipeline_v3.dashboard_v3, "build_interactive_dashboard", _mock_dash)

    expected_order = ["options_v3", "figures_v3", "board_package", "dashboard_v3"]

    rep_dir = tmp_path / "reports"
    proc_dir = tmp_path / "processed"
    fig_dir = tmp_path / "figures"

    summary_skip = pipeline_v3.run_pipeline(
        skip_fetch=True,
        processed_dir=proc_dir,
        figures_dir=fig_dir,
        reports_dir=rep_dir,
    )
    assert summary_skip["skip_fetch"] is True
    assert calls == expected_order
    assert dashboard_kwargs[-1] == {
        "processed_dir": proc_dir,
        "output_path": rep_dir / "ttsd_interactive_dashboard.html",
        "artifact_mode": False,
    }
    assert summary_skip["dashboard_path"] == rep_dir / "ttsd_interactive_dashboard.html"

    calls.clear()
    summary_std = pipeline_v3.run_pipeline(
        skip_fetch=False,
        processed_dir=proc_dir,
        figures_dir=fig_dir,
        reports_dir=rep_dir,
    )
    assert summary_std["skip_fetch"] is False
    assert calls == expected_order
