from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
from pathlib import Path

import pandas as pd
from bs4 import BeautifulSoup

from ttsd_forecast.config import CANONICAL_11_SCHOOLS, PROCESSED_DIR, REPORTS_DIR
from ttsd_forecast.report.dashboard_v3 import (
    build_interactive_dashboard,
    render_dashboard_html,
)

LEAK_PATTERN = re.compile(r"\b(NaN|nan|None|undefined|<NA>|inf|-inf)\b")
GSTATIC_TAILWIND_URL = "https://www.gstatic.com/antigravity/web/dev/tailwindcss.min.js"


def _extract_embedded_payload(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    script = soup.find("script", id="dashboard-data", type="application/json")
    assert script is not None, "Missing <script id='dashboard-data' type='application/json'>"
    raw_json = script.string or script.text
    assert raw_json, "Embedded dashboard-data JSON is empty"
    return json.loads(raw_json)


def test_build_offline_dashboard_html_parity_and_offline_isolation(tmp_path: Path) -> None:
    """Verify artifact_mode=False builds self-contained offline HTML matching disk and < 450 KB."""
    disk_path = REPORTS_DIR / "ttsd_interactive_dashboard.html"
    assert disk_path.exists(), f"Missing generated dashboard: {disk_path}"

    rebuilt_path = build_interactive_dashboard(
        processed_dir=PROCESSED_DIR,
        output_path=tmp_path / "ttsd_interactive_dashboard.html",
        artifact_mode=False,
    )
    assert rebuilt_path.exists()
    rebuilt_html = rebuilt_path.read_text(encoding="utf-8")
    disk_html = disk_path.read_text(encoding="utf-8")
    assert rebuilt_html == disk_html, "On-disk HTML differs from fresh build_interactive_dashboard()"
    assert render_dashboard_html(processed_dir=PROCESSED_DIR, artifact_mode=False) == disk_html

    size_bytes = len(disk_html.encode("utf-8"))
    assert size_bytes < 450_000, f"Offline HTML unexpectedly large ({size_bytes} bytes)"
    assert not LEAK_PATTERN.findall(disk_html), "Found NaN/undefined/None leak in offline HTML"

    # Offline mode must have ZERO external URLs or CDN <script>/<link> dependencies
    assert not re.findall(r"https?://", disk_html), "Offline dashboard must not reference external URLs"

    soup = BeautifulSoup(disk_html, "html.parser")
    assert soup.find("svg", id="t1-bar-svg") is not None
    assert soup.find("svg", id="t2-map-svg") is not None
    assert soup.find("svg", id="t3-traj-svg") is not None
    assert soup.find("svg", id="t3-decomp-svg") is not None
    assert soup.find("svg", id="t4-bars-svg") is not None
    assert soup.find("input", id="t4-kt-slider") is not None
    assert soup.find("input", id="t4-split-slider") is not None
    assert soup.find("button", id="t5-copy-all-btn") is not None


def test_render_artifact_mode_generative_ui_compliance(tmp_path: Path) -> None:
    """Verify artifact_mode=True follows all Antigravity Generative UI rules and size budget."""
    art_path = build_interactive_dashboard(
        processed_dir=PROCESSED_DIR,
        output_path=tmp_path / "artifact_dashboard.html",
        artifact_mode=True,
    )
    html = art_path.read_text(encoding="utf-8")
    size_bytes = len(html.encode("utf-8"))
    assert size_bytes < 600_000, f"Artifact HTML exceeds 600 KB ({size_bytes} bytes)"
    assert size_bytes < 450_000, f"Artifact HTML exceeds 450 KB target ({size_bytes} bytes)"
    assert not LEAK_PATTERN.findall(html), "Found NaN/undefined/None leak in artifact HTML"

    # Allowlisted gstatic Tailwind script ONLY
    ext_urls = re.findall(r'https?://[^\s"\'<>]+', html)
    assert ext_urls == [GSTATIC_TAILWIND_URL], f"Unexpected external URLs in artifact mode: {ext_urls}"
    assert f'<script src="{GSTATIC_TAILWIND_URL}"></script>' in html

    # Semantic theme variable usage and themechange listener
    for token in (
        "bg-[var(--background)]",
        "bg-[var(--card)]",
        "text-[var(--foreground)]",
        "text-[var(--muted-foreground)]",
        "border-[var(--border)]",
        "var(--primary)",
        "var(--success)",
        "var(--warning)",
        "var(--error)",
        "var(--chart-1)",
        "themechange",
    ):
        assert token in html, f"Missing expected semantic theme token/hook: {token}"

    # Strictly forbidden Generative UI anti-patterns
    forbidden_patterns = [
        r":root\s*\{",
        r"--vscode-",
        r"--app-",
        r"\bbg-slate-",
        r"\bbg-gray-",
        r"\bbg-zinc-",
        r"\bbg-white\b",
        r"\bbg-black\b",
        r"\btext-white\b",
        r"\btext-black\b",
        r"\btext-slate-",
        r"\btext-gray-",
        r"\bh-screen\b",
        r"\bmin-h-screen\b",
        r"\b100vh\b",
        r"height:\s*100%",
    ]
    for pat in forbidden_patterns:
        matches = re.findall(pat, html)
        assert not matches, f"Forbidden Generative UI pattern '{pat}' found in artifact_mode=True: {matches}"


def test_embedded_json_payload_completeness_and_parity() -> None:
    """Validate JSON structure, 11 schools, Options 0-5, 20 claims, 8 questions, and v3 data parity."""
    html_off = render_dashboard_html(processed_dir=PROCESSED_DIR, artifact_mode=False)
    html_art = render_dashboard_html(processed_dir=PROCESSED_DIR, artifact_mode=True)

    data_off = _extract_embedded_payload(html_off)
    data_art = _extract_embedded_payload(html_art)
    assert data_off == data_art, "Offline and artifact modes must embed identical JSON payloads"

    # 11 schools + simplified SVG boundaries + 2031 grade shares
    schools = data_off["schools"]
    assert len(schools) == 11
    assert [s["name"] for s in schools] == CANONICAL_11_SCHOOLS
    for s in schools:
        assert s["map"]["svg_path"].startswith("M")
        assert 0.0 <= s["map"]["label_x"] <= 760.0
        assert 0.0 <= s["map"]["label_y"] <= 520.0
        assert abs(sum(s["grades_2031_shares"]) - 1.0) < 1e-4

    # Options 0..5 coverage + exact split-grade/finance parity with v3 parquet
    options = data_off["options"]
    groups = {o["option_group"] for o in options}
    assert {"Status_Quo", "Option_0", "Option_1", "Option_2", "Option_3", "Option_4", "Option_5"}.issubset(groups)

    sgf = pd.read_parquet(PROCESSED_DIR / "v3_split_grade_and_finance.parquet")
    sg_sum = sgf[(sgf["record_type"] == "split_grade_option_summary") & (sgf["fall_year"] == 2031)].set_index("option_id")
    fin_df = sgf[sgf["record_type"] == "financial_10yr_tradeoff"].set_index("option_id")

    for opt in options:
        oid = opt["option_id"]
        v2b = opt["variants"]["v2_Base"]
        assert abs(sum(v2b["schools_hc"].values()) - v2b["district_headcount"]) < 0.2
        assert abs(opt["finance_10yr"]["net_10yr_true_savings_ex_replacement"] - float(fin_df.loc[oid, "net_10yr_true_savings_ex_replacement_usd"])) < 1.0
        assert opt["split_grade_2031_32"]["sections_single_grade_ceil25"] == int(sg_sum.loc[oid, "sections_single_grade_ceil25"])

    # Forecast entities (District, West-Side Super-Zone, 11 schools)
    fe = data_off["forecast_entities"]
    assert len(fe) == 13
    assert "District Neighborhood K-5" in fe
    assert "west_side_super_zone" in fe
    for s in CANONICAL_11_SCHOOLS:
        assert s in fe
        assert len(fe[s]["v2_base"]) == 6
        assert len(fe[s]["p10"]) == 6
        assert len(fe[s]["p90"]) == 6
        assert abs(fe[s]["decomposition"]["identity_error"]) < 1e-4

    # 20 fact-checked claims + 8 technical questions
    claims = data_off["claims"]
    assert len(claims) == 20
    assert data_off["meta"]["verdict_counts"] == {
        "verified": 3,
        "verified_with_caveat": 12,
        "discrepancy": 1,
        "unverifiable_publicly": 4,
    }
    assert len(data_off["technical_questions"]) == 8
    assert len(data_off["alberta_rider_submarkets"]["submarkets"]) == 2


def test_embedded_javascript_syntax_valid(tmp_path: Path) -> None:
    """If node is installed, verify the embedded dashboard JS parses with zero syntax errors."""
    node_bin = shutil.which("node")
    if node_bin is None:
        return
    html = render_dashboard_html(processed_dir=PROCESSED_DIR, artifact_mode=False)
    soup = BeautifulSoup(html, "html.parser")
    js_scripts = [s for s in soup.find_all("script") if s.get("id") != "dashboard-data" and s.string]
    assert len(js_scripts) == 1
    js_file = tmp_path / "dashboard.js"
    js_file.write_text(js_scripts[0].string, encoding="utf-8")
    proc = subprocess.run([node_bin, "--check", str(js_file)], capture_output=True, text=True)
    assert proc.returncode == 0, f"JavaScript syntax error: {proc.stderr}"
