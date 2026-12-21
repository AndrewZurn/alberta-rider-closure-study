from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from ttsd_forecast import pipeline_v5
from ttsd_forecast.config import DATA_DIR, FIGURES_DIR, PROCESSED_DIR, RAW_DIR, REPORTS_DIR, REPO_ROOT
from ttsd_forecast.report import build_website_v5

DOCS_DIR = REPO_ROOT / "docs"
LEAK_PATTERN = re.compile(r"\b(NaN|nan|None|<NA>|inf|-inf)\b")
REPORT_PROSE_LEAK_PATTERN = re.compile(r"\b(NaN|nan|<NA>|inf|-inf)\b|<td>\s*None\s*</td>")

EXPECTED_ROOT_HTML = (
    "index.html",
    "overview_old.html",
    "handover.html",
    "options.html",
    "map.html",
    "forecast.html",
    "factcheck.html",
    "action.html",
    "reports.html",
    "workbench.html",
)

EXPECTED_REPORT_STEMS = (
    "01_executive_briefing_memo",
    "02_presentation_deck_outline",
    "03_public_comment_and_qa_guide",
    "04_technical_questions_for_ttsd",
    "v1_audit_and_baseline",
    "v2_housing_gis_report",
    "v4_boundaries_and_transportation",
    "nov19_legal_bond_rhetoric_analysis",
    "nov19_board_qa_one_pager",
)

EXPECTED_DATA_PACK = (
    "manifest.json",
    "v4_spatial_transport_scorecard.json",
    "v4_transportation_and_walkzone.csv",
    "v4_proposed_shifts_summary.csv",
    "v4_per_shift_transport.csv",
    "v4_street_transport_lookup.csv",
    "v3_options_executive_scorecard.json",
    "v3_policy_options_comparison.csv",
    "v3_split_grade_and_finance.csv",
    "v3_long_range_2036_outlook.csv",
    "closure_factcheck_results.json",
    "v1_backtest_comparison.csv",
    "psu_vintages.csv",
    "v2_forecast_k5_summary.csv",
    "v2_source_decomposition.csv",
    "housing_stock_and_turnover.csv",
    "school_capacities.csv",
)


def test_docs_deliverables_exist_and_nonempty() -> None:
    """Verify every required HTML, CSS, JS, PNG, CSV, JSON, .nojekyll & DEPLOY.md file exists."""
    assert DOCS_DIR.is_dir(), "Missing docs/ directory"
    assert (DOCS_DIR / ".nojekyll").exists(), "Missing docs/.nojekyll"
    assert (DOCS_DIR / "DEPLOY.md").exists() and (DOCS_DIR / "DEPLOY.md").stat().st_size > 200

    for fname in EXPECTED_ROOT_HTML:
        p = DOCS_DIR / fname
        assert p.exists(), f"Missing top-level HTML page: {p}"
        assert p.stat().st_size > 1_000, f"Empty/too small HTML page: {p}"

    for asset in ("styles.css", "site.js", "site_data.js"):
        p = DOCS_DIR / "assets" / asset
        assert p.exists() and p.stat().st_size > 5_000, f"Missing/empty asset: {p}"

    for stem in EXPECTED_REPORT_STEMS:
        hp = DOCS_DIR / "reports" / f"{stem}.html"
        mp = DOCS_DIR / "reports" / f"{stem}.md"
        assert hp.exists() and hp.stat().st_size > 5_000, f"Missing rendered report HTML: {hp}"
        assert mp.exists() and mp.stat().st_size > 2_000, f"Missing copied raw Markdown: {mp}"

    pngs = sorted((DOCS_DIR / "figures").glob("*.png"))
    assert len(pngs) == 15, f"Expected 15 PNG figures in docs/figures/, found {len(pngs)}"
    for i in range(1, 16):
        matches = [p for p in pngs if p.name.startswith(f"{i:02d}_")]
        assert len(matches) == 1 and matches[0].stat().st_size > 50_000

    for fname in EXPECTED_DATA_PACK:
        dp = DOCS_DIR / "data" / fname
        assert dp.exists() and dp.stat().st_size > 500, f"Missing data pack file: {dp}"


def test_docs_html_link_crawler_and_zero_external_cdns() -> None:
    """Crawl every HTML file in docs/ for zero broken relative links/anchors and zero external CDNs."""
    docs_root = DOCS_DIR.resolve()
    html_files = sorted(docs_root.rglob("*.html"))
    assert len(html_files) == 19

    broken: list[tuple[str, str, str]] = []
    ext_cdns: list[tuple[str, str]] = []
    leaks_found: list[tuple[str, list[str]]] = []

    for hf in html_files:
        raw = hf.read_text(encoding="utf-8")
        pattern = REPORT_PROSE_LEAK_PATTERN if hf.parent.name == "reports" else LEAK_PATTERN
        leaks = pattern.findall(raw)
        if leaks:
            leaks_found.append((str(hf.relative_to(docs_root)), leaks))
        assert "file:///" not in raw, f"file:/// link leaked in {hf.relative_to(docs_root)}"
        if hf.parent == docs_root:
            assert "Coming Next" not in raw, f"Placeholder 'Coming Next' found in {hf.relative_to(docs_root)}"

        for m in re.finditer(r"<(?:script|link)[^>]*(?:src|href)=['\"](https?://[^'\"]+)['\"]", raw, flags=re.I):
            ext_cdns.append((str(hf.relative_to(docs_root)), m.group(1)))

        soup = BeautifulSoup(raw, "lxml")
        local_ids = {el.get("id") for el in soup.find_all(attrs={"id": True})}
        for tag in soup.find_all(["a", "link", "script", "img"]):
            for attr in ("href", "src"):
                val = tag.get(attr)
                if not val or val == "#" or val.startswith(("http://", "https://", "mailto:", "javascript:", "data:")):
                    continue
                if val.startswith("#"):
                    if val[1:] not in local_ids:
                        broken.append((str(hf.relative_to(docs_root)), val, "missing same-page #anchor"))
                    continue
                path_part, _, frag = val.partition("#")
                clean_part = path_part.split("?")[0]
                target = (hf.parent / clean_part).resolve()
                if not target.exists() or not str(target).startswith(str(docs_root)):
                    broken.append((str(hf.relative_to(docs_root)), val, "target missing inside docs/"))
                elif frag and target.suffix == ".html":
                    t_soup = BeautifulSoup(target.read_text(encoding="utf-8"), "lxml")
                    t_ids = {el.get("id") for el in t_soup.find_all(attrs={"id": True})}
                    if frag not in t_ids:
                        broken.append((str(hf.relative_to(docs_root)), val, f"missing #{frag} in {target.name}"))

    assert not ext_cdns, f"External HTTP/HTTPS CDN tags found: {ext_cdns}"
    assert not broken, f"Broken relative href/src links found: {broken}"
    assert not leaks_found, f"NaN/None/inf leaks found in HTML: {leaks_found}"


def test_site_data_js_syntax_schema_projection_and_zero_pii() -> None:
    """Validate site.js + site_data.js syntax, strict JSON schema, unified SVG coords, and zero PII."""
    site_js = DOCS_DIR / "assets" / "site.js"
    site_data_js = DOCS_DIR / "assets" / "site_data.js"
    raw_data = site_data_js.read_text(encoding="utf-8")

    assert not LEAK_PATTERN.findall(raw_data), f"Leaks in site_data.js: {LEAK_PATTERN.findall(raw_data)}"
    assert "OWNER1" not in raw_data and "SITEADDR" not in raw_data

    node_bin = shutil.which("node")
    if node_bin:
        subprocess.run([node_bin, "--check", str(site_js)], check=True)
        subprocess.run([node_bin, "--check", str(site_data_js)], check=True)

    assert raw_data.startswith("window.TTSD_DATA = ")
    payload = json.loads(raw_data.split("window.TTSD_DATA = ", 1)[1].rstrip(";\n "))

    assert len(payload["schools"]) == 11
    assert len(payload["options"]) == 11
    assert len(payload["shifts"]) == 8
    assert len(payload["option1_boundaries"]) == 11
    assert len(payload["option1_nb_boundaries"]) == 11
    assert len(payload["option1_nb_streets"]) == 107
    assert payload["option1_nb_meta"]["homes_a"] == 618
    assert payload["option1_nb_meta"]["homes_b"] == 458
    assert payload["option1_nb_meta"]["homes_c"] == 304
    assert len(payload["street_lookup"]["rows"]) == 1696
    assert len(payload["claims"]) == 20
    assert len(payload["technical_questions"]) == 8
    assert len(payload["figures"]) == 15
    assert len(payload["reports_catalog"]) == 9
    assert len(payload["data_pack"]) == 17
    assert len(payload["manifest_summary"]["files"]) == 103
    assert len(payload["slides_12"]) == 12

    fa = payload["forecast_audit"]
    assert len(fa["methodology_steps"]) == 5
    assert len(fa["method_comparison_matrix"]) == 6
    assert len(fa["school_vs_flo_table"]) == 12
    h2h = fa["backtest_head_to_head"]
    assert len(h2h["by_horizon_district_all_years"]) >= 4
    assert len(h2h["all_years_all_h"]) >= 2
    assert len(h2h["ex_covid_all_h"]) >= 2
    assert len(h2h["live_2025_to_2026"]) >= 2
    assert h2h["summary"]["mae_reduction_district_all_pct"] == pytest.approx(40.7, abs=0.2)
    assert h2h["summary"]["our_district_all_mae"] == pytest.approx(300.9, abs=0.5)
    assert h2h["summary"]["psu_district_all_mae"] == pytest.approx(507.1, abs=0.5)

    # Unified 760x520 SVG projection + walk circle radius checks
    assert payload["map_meta"]["viewBox"] == "0 0 760 520"
    assert 45.0 <= payload["map_meta"]["walk_circle_svg_r"] <= 60.0
    for s in payload["schools"]:
        assert 0.0 <= s["map"]["pin_x"] <= 760.0
        assert 0.0 <= s["map"]["pin_y"] <= 520.0
        assert s["map"]["svg_path"].startswith("M")

    # Zero PII on all 1,696 street rows & valid SVG centroids
    for row in payload["street_lookup"]["rows"]:
        street_name = row[0]
        assert not re.match(r"^\d", street_name), f"Street starts with house number: {street_name}"
        assert 0.0 <= row[12] <= 760.0 and 0.0 <= row[13] <= 520.0

    # Verify v4 transport enrichment on Option 0 & Option 1
    opt0 = next(o for o in payload["options"] if o["option_id"] == "Option_0_TTSD_Proposed_B2")
    opt1 = next(o for o in payload["options"] if o["option_id"] == "Option_1_Keep_AR_West_Redraw")
    assert opt0["v4_transport"]["walk_zone_pct_base"] == pytest.approx(47.8, abs=0.1)
    assert opt0["v4_transport"]["net_10yr_after_transport_local_usd"] == pytest.approx(1_837_956.0, abs=10.0)
    assert opt0["v4_transport"]["net_10yr_after_transport_gross_usd"] == pytest.approx(-11_238_087.0, abs=10.0)
    assert opt1["v4_transport"]["walk_zone_pct_base"] == pytest.approx(65.28, abs=0.1)
    assert opt1["v4_transport"]["perm_total_routes_base"] == pytest.approx(0.73, abs=0.05)

    # Verify Option_1_North_of_Beef_Bend & synced Option_5A keep AR, DC & Tualatin well balanced through 2036-37 Base
    opt1_nb = next(o for o in payload["options"] if o["option_id"] == "Option_1_North_of_Beef_Bend")
    assert opt1_nb["variants"]["v2_Base"]["schools_util_pct"]["Alberta Rider"] == pytest.approx(66.0, abs=0.5)
    assert opt1_nb["variants"]["v2_Base"]["schools_util_pct"]["Deer Creek"] == pytest.approx(56.6, abs=0.5)
    assert opt1_nb["variants"]["v2_Base"]["schools_util_pct"]["Bridgeport"] == pytest.approx(84.2, abs=0.5)
    assert opt1_nb["variants"]["v2_Base"]["schools_util_pct"]["Tualatin"] == pytest.approx(87.1, abs=0.5)
    assert opt1_nb["variants"]["v2_Base"]["peak_school_util_pct"] < 90.0
    assert opt1_nb["variants"]["v2_Base"]["schools_ge_95"] == 0
    assert opt1_nb["outlook_2036_base"]["west_utils"]["Deer Creek"] < 80.0
    assert opt1_nb["v4_transport"]["walk_zone_pct_base"] == pytest.approx(65.0, abs=0.3)

    opt5a = next(o for o in payload["options"] if o["option_id"] == "Option_5A_Trigger_West_Redraw")
    assert opt5a["reassigned_2028_29"] == 0.0
    assert opt5a["variants"] == opt1_nb["variants"]
    assert opt5a["v4_transport"] == opt1_nb["v4_transport"]


def test_rendered_reports_toc_print_images_and_interactive_pages() -> None:
    """Verify rendered HTML reports (TOC, print, .md download, figure paths) & interactive page controls."""
    v4_html = (DOCS_DIR / "reports" / "v4_boundaries_and_transportation.html").read_text(encoding="utf-8")
    assert "report-toc" in v4_html
    assert "window.print()" in v4_html
    assert 'href="v4_boundaries_and_transportation.md"' in v4_html
    assert '../figures/14_proposed_2028_29_boundaries_and_shifts.png' in v4_html
    assert '../figures/15_walk_zone_and_transportation_impact.png' in v4_html

    nov19_html = (DOCS_DIR / "reports" / "nov19_legal_bond_rhetoric_analysis.html").read_text(encoding="utf-8")
    assert "report-toc" in nov19_html
    assert 'href="nov19_legal_bond_rhetoric_analysis.md"' in nov19_html
    assert "file:///" not in nov19_html

    nov19_qa_html = (DOCS_DIR / "reports" / "nov19_board_qa_one_pager.html").read_text(encoding="utf-8")
    assert 'href="nov19_board_qa_one_pager.md"' in nov19_qa_html

    overview_old_html = (DOCS_DIR / "overview_old.html").read_text(encoding="utf-8")
    for tok in (
        'data-page="overview_old"',
        "02_art_rutkin_superzone_decomposition.png",
        "11_v2_housing_adjusted_capacity_stress_test.png",
        "12_policy_options_scorecard_2031_36.png",
        "15_walk_zone_and_transportation_impact.png",
        "home-facility-table",
        "home-transport-table",
        "term-chip",
    ):
        assert tok in overview_old_html, f"Missing {tok!r} in overview_old.html"

    index_html = (DOCS_DIR / "index.html").read_text(encoding="utf-8")
    for tok in (
        'data-page="index"',
        'id="sec-enrollment"',
        'id="sec-neighborhoods"',
        'id="sec-walk-bus"',
        'id="home-map-pills"',
        'id="home-mini-map-svg"',
        'id="home-bus-svg"',
        'id="sec-buildings"',
        'id="sec-scenarios"',
        'id="home-all-options-table"',
        'id="sec-conclusion"',
        "Tigard-Tualatin School District",
        "Alberta Rider Elementary School",
        "reports.html#replacement-evidence",
        "reports.html#facility-evidence",
    ):
        assert tok in index_html, f"Missing {tok!r} in index.html"
    assert 'id="questions-before-voting"' not in index_html
    assert "Option_1_Keep_AR_West_Redraw" not in index_html
    assert "options.html?opt=" not in index_html.split('id="sec-conclusion"', 1)[1]
    assert 'id="home-facility-table"' not in index_html
    assert 'id="overview-roadmap"' not in index_html
    assert index_html.index('id="sec-scenarios"') < index_html.index('id="home-mini-map-svg"') < index_html.index('id="sec-conclusion"')
    assert index_html.index('id="sec-scenarios"') < index_html.index('id="home-bus-svg"') < index_html.index('id="sec-conclusion"')
    assert index_html.index('data-layer="current"') < index_html.index('data-layer="option0"') < index_html.index('data-layer="option1"')

    css_text = (DOCS_DIR / "assets" / "styles.css").read_text(encoding="utf-8")
    assert "minmax(0, 1fr)" in css_text
    assert "overflow-wrap: anywhere;" in css_text
    assert ".report-article { padding: 18px 16px; }" in css_text

    reports_html = (DOCS_DIR / "reports.html").read_text(encoding="utf-8")
    assert 'id="home-facility-table"' in reports_html
    assert 'id="facility-evidence"' in reports_html

    forecast_html = (DOCS_DIR / "forecast.html").read_text(encoding="utf-8")
    for tok in (
        'id="methodology"',
        'id="interactive-forecast"',
        'id="ev-traj-legend"',
        'id="ev-traj-kpis"',
        'id="flo-comparison"',
        'id="fc-flo-track-cards"',
        'id="long-range-2036"',
        'id="fc-flo-school-table"',
        'id="fc-flo-detail-btn"',
        'id="fc-method-matrix"',
        "early 2027",
    ):
        assert tok in forecast_html, f"Missing {tok!r} in forecast.html"
    assert ">Introduction</h2>" not in forecast_html
    assert 'id="ev-axis-pills"' not in forecast_html
    assert 'id="fc-bt-kpis"' not in forecast_html
    assert 'id="fc-flo-kpis"' not in forecast_html
    assert "Three Forecasts Side by Side" not in forecast_html

    factcheck_html = (DOCS_DIR / "factcheck.html").read_text(encoding="utf-8")
    for tok in (
        'id="fact-checks"',
        'id="fc-report-list"',
        'id="fc-r-source-pills"',
        'id="public-records"',
        'id="fc-sources-table"',
        'id="fc-r-verdict-pills"',
        'action.html#questions-before-voting',
    ):
        assert tok in factcheck_html, f"Missing {tok!r} in factcheck.html"
    assert 'id="fc-events-grid"' not in factcheck_html
    assert "3 key November milestones" not in factcheck_html
    assert 'id="questions-for-ttsd"' not in factcheck_html
    assert 'id="fc-questions-grid"' not in factcheck_html
    assert "Public-Record Fact-Checks (26)" not in factcheck_html
    assert 'id="closure-claims"' not in factcheck_html
    assert 'id="outside-records"' not in factcheck_html
    assert 'id="fc-meetings-list"' not in factcheck_html
    assert "fc-tabs" not in factcheck_html
    assert "fc-tab-faq" not in factcheck_html
    assert "fc-qa-list" not in factcheck_html
    assert "fc-r-category" not in factcheck_html
    assert "fc-m-verdict-pills" not in factcheck_html
    assert "Nov. 19 Meeting Claims" not in factcheck_html

    options_html = (DOCS_DIR / "options.html").read_text(encoding="utf-8")
    assert "sim-trans-btns" in options_html
    assert "sim-walk-card" in options_html
    assert 'id="live-lab"' in options_html
    assert 'id="sim-scorecard-table"' in options_html
    assert 'id="sim-other-table"' in options_html
    assert 'id="other-scenarios"' in options_html
    assert "sim-howto-toggle" not in options_html
    assert "term-chip" not in options_html
    assert "Interactive Scenario Lab" in options_html
    assert "Option_1_Keep_AR_West_Redraw" not in options_html

    map_html = (DOCS_DIR / "map.html").read_text(encoding="utf-8")
    assert "map-street-search" in map_html
    assert "map-street-school" in map_html
    assert "Changed in Option 1 (107)" in map_html
    assert "Changed in Option 0 (529)" in map_html
    assert "Loses Walk Zone in Option 0 (215)" in map_html
    assert "map-chk-walk" in map_html
    assert "Step 1" not in map_html
    assert "Step 2" not in map_html
    assert "Step 3" not in map_html
    assert "Charles F. Tigard" in map_html
    for lbl in (
        "Do Nothing",
        "Option 0 - District Proposal",
        "Option 1 - Recommendation",
        "Option 2 - 2-Yr Construction Swing",
        "Option 5A - Pause &amp; Verify",
    ):
        assert lbl in map_html, f"Missing {lbl!r} in map.html"
    assert "Shift #6" not in map_html
    assert "(#1–#9)" not in map_html
    assert "#3 Alberta Rider" not in map_html
    assert "Bridgeport Splits" not in map_html
    assert "Shift #6" not in index_html
    assert "Shift #6" not in options_html
    assert "try-slow-kt" in options_html
    assert "try-opt1b" not in options_html

    action_html = (DOCS_DIR / "action.html").read_text(encoding="utf-8")
    assert "Shift #6" not in action_html
    assert 'id="faq"' in action_html
    assert 'id="questions-before-voting"' in action_html
    assert 'id="act-qa-list"' in action_html
    assert "Questions the School Board" in action_html
    assert "act-timer-start" not in action_html
    assert "act-slide-card" not in action_html
    assert 'id="testimony"' not in action_html
    assert 'id="slides"' not in action_html
    assert "act-questions-grid" not in action_html

    handover_html = (DOCS_DIR / "handover.html").read_text(encoding="utf-8")
    for tok in (
        'data-page="handover"',
        'id="how-forecast"',
        'id="analysis-areas"',
        'id="site-tour"',
        'id="review-checklist"',
    ):
        assert tok in handover_html, f"Missing {tok!r} in handover.html"

    site_js = (DOCS_DIR / "assets" / "site.js").read_text(encoding="utf-8")
    assert "Option_1_North_of_Beef_Bend" in site_js
    assert "Option 1 - Recommendation" in site_js
    assert "Option 0 - District Proposal" in site_js
    assert "Option 2 - 2-Yr Construction Swing" in site_js
    assert 'k !== "west_side_super_zone"' in site_js
    assert 'tbody tr[data-opt-id]' in site_js
    assert 'tbody tr[data-st-idx]' in site_js
    assert "renderHomeMiniMap" in site_js
    assert "renderHomeBusChart" in site_js
    assert '{ href: "handover.html", label: "Handover" }' not in site_js
    assert '{ href: "overview_old.html", label: "overview_old" }' not in site_js
    assert '{ href: "action.html", label: "FAQ" }' in site_js
    assert "mode-toggle" not in site_js
    assert "theme-toggle-btn" not in site_js
    assert "open-glossary-btn" not in site_js
    assert "workbench.html" not in site_js
    assert "open-es-btn" in site_js
    assert (
        site_js.index('{ href: "index.html", label: "Overview" }')
        < site_js.index('{ href: "forecast.html", label: "Forecast" }')
        < site_js.index('{ href: "map.html", label: "Maps & Walk Zones" }')
        < site_js.index('{ href: "options.html", label: "Scenario Lab" }')
        < site_js.index('{ href: "factcheck.html", label: "Fact-Check" }')
        < site_js.index('{ href: "action.html", label: "FAQ" }')
        < site_js.index('{ href: "reports.html", label: "Evidence & Data" }')
    )

    site_data_js = (DOCS_DIR / "assets" / "site_data.js").read_text(encoding="utf-8")
    payload = json.loads(site_data_js.split("window.TTSD_DATA = ", 1)[1].rstrip(";\n "))
    assert len(payload["scripts"]["qa_rebuttals"]) == 18
    es_json = json.dumps(payload["spanish_summary"], ensure_ascii=False)
    assert "Laboratorio de Escenarios" in es_json
    assert "Mary Woodward" in es_json
    assert "$78.2M" in es_json
    assert "cascada B2" not in es_json
    assert "8 preguntas técnicas" not in es_json

    css_text = (DOCS_DIR / "assets" / "styles.css").read_text(encoding="utf-8")
    assert "minmax(0, 1fr)" in css_text
    assert "overflow-wrap: anywhere;" in css_text
    assert ".report-article { padding: 18px 16px; }" in css_text

    reports_html = (DOCS_DIR / "reports.html").read_text(encoding="utf-8")
    for tok in ('id="facility-evidence"', 'id="replacement-evidence"', 'id="library"', 'id="ev-lib-pills"', 'id="datapack"', 'id="provenance"'):
        assert tok in reports_html, f"Missing {tok!r} in reports.html"
    assert 'id="glossary"' not in reports_html
    assert "workbench.html" not in reports_html


def test_readme_includes_v4_and_v5_without_leaks() -> None:
    """Verify README.md appends Milestone 4 & Milestone 5 summaries cleanly with zero leaks."""
    text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert not LEAK_PATTERN.findall(text)
    for token in (
        "Milestone 4 (v4) Summary",
        "Milestone 5 (v5) Website Summary",
        "pipeline_v4.py",
        "pipeline_v5.py",
        "transportation_v4.py",
        "proposed_boundaries.py",
        "figures_v4.py",
        "build_v4.py",
        "build_website_v5.py",
        "docs/index.html",
        "reports/v4_boundaries_and_transportation.md",
    ):
        assert token in text, f"Missing {token!r} in README.md"


def test_pipeline_v5_cli_and_isolated_build(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Verify pipeline_v5 --skip-fetch CLI, orchestration order, and isolated build_website execution."""
    assert pipeline_v5._parse_args([]).skip_fetch is False
    assert pipeline_v5._parse_args(["--skip-fetch"]).skip_fetch is True
    proc = subprocess.run(
        [sys.executable, "-m", "ttsd_forecast.pipeline_v5", "--help"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "--skip-fetch" in proc.stdout

    # Isolated real build into tmp_path
    out_docs = tmp_path / "docs_out"
    res = build_website_v5.build_website(
        processed_dir=PROCESSED_DIR,
        raw_dir=RAW_DIR,
        data_dir=DATA_DIR,
        figures_dir=FIGURES_DIR,
        reports_dir=REPORTS_DIR,
        docs_dir=out_docs,
    )
    assert res["figures_count"] == 15
    assert res["data_files_count"] == 17
    assert len(res["pages"]) == 10
    assert len(res["reports"]) == 9
    assert (out_docs / ".nojekyll").exists()

    # Orchestration order check
    calls: list[str] = []
    monkeypatch.setattr(
        pipeline_v5.build_website_v5,
        "build_site_payload",
        lambda **kw: (calls.append("payload"), {"meta": {"n_streets": 1696, "n_shifts": 8, "n_manifest_files": 103}})[1],
    )
    monkeypatch.setattr(
        pipeline_v5.build_website_v5,
        "sync_static_assets",
        lambda **kw: (calls.append("sync"), {"figures": 15, "data_files": 17})[1],
    )
    monkeypatch.setattr(
        pipeline_v5.build_website_v5,
        "render_all_reports",
        lambda **kw: (calls.append("reports"), [tmp_path / "r.html"])[1],
    )

    def _mock_pages(**kw):
        calls.append("pages")
        (tmp_path / "assets").mkdir(parents=True, exist_ok=True)
        (tmp_path / "assets" / "site_data.js").write_text("window.TTSD_DATA={};", encoding="utf-8")
        return [tmp_path / "index.html"]

    monkeypatch.setattr(pipeline_v5.build_website_v5, "write_website_pages", _mock_pages)
    summary = pipeline_v5.run_pipeline(skip_fetch=True, docs_dir=tmp_path)
    assert summary["skip_fetch"] is True
    assert calls == ["payload", "sync", "reports", "pages"]
