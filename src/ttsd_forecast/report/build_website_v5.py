from __future__ import annotations

import csv
import html
import json
import logging
import math
import re
import shutil
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Final

import geopandas as gpd
import pandas as pd
from pyproj import Transformer

from ttsd_forecast.config import (
    CANONICAL_11_SCHOOLS,
    DATA_DIR,
    FIGURES_DIR,
    PROCESSED_DIR,
    RAW_DIR,
    REPO_ROOT,
    REPORTS_DIR,
)
from ttsd_forecast.policy.transportation_v4 import load_nces_elementary_coords_2913
from ttsd_forecast.report.dashboard_v3 import _sanitize_json, build_dashboard_payload

logger = logging.getLogger(__name__)

DOCS_DIR: Final[Path] = REPO_ROOT / "docs"

CLOSURE_PDF_URL: Final[str] = (
    "https://resources.finalsite.net/images/v1794009225/ttsdschoolsorg/"
    "paorceobyflqbta0wge2/ClosureBoundaryReport11526.pdf"
)
FLO_2025_PDF_URL: Final[str] = (
    "https://www.ttsdschools.org/fs/resource-manager/view/45cd4661-d8e8-41b8-9f38-9aea17614b77"
)
FCA_2024_PDF_URL: Final[str] = (
    "https://www.ttsdschools.org/fs/resource-manager/view/57cc16ff-036f-4c99-b7d0-59e72bd14ce0"
)
EAR_2024_PDF_URL: Final[str] = (
    "https://www.ttsdschools.org/fs/resource-manager/view/5eb40f98-1738-414d-b541-7e3f51a0df87"
)
LRFP_2024_PDF_URL: Final[str] = (
    "https://www.ttsdschools.org/fs/resource-manager/view/29d672c3-ca2b-4392-b21d-e67fdf466c23"
)

LOCAL_PDF_TO_PUBLIC: Final[dict[str, str]] = {
    "ClosureBoundaryReport11526.pdf": CLOSURE_PDF_URL,
    "ttsd_Enrollment_Forecast_2026-2027_to_2035-2036.pdf": FLO_2025_PDF_URL,
    "ttsd_2024_Facility_Condition_Assessment.pdf": FCA_2024_PDF_URL,
    "ttsd_2024_Educational_Adequacy_Report.pdf": EAR_2024_PDF_URL,
    "ttsd_2024_Long_Range_Facility_Plan.pdf": LRFP_2024_PDF_URL,
}

SHIFT_COLORS: Final[dict[int, str]] = {
    1: "#D97706",
    2: "#DB2777",
    3: "#0891B2",
    4: "#2563EB",
    6: "#DC2626",
    7: "#EA580C",
    8: "#7C3AED",
    9: "#65A30D",
}

FIGURE_CATALOG: Final[list[dict[str, str]]] = [
    {
        "id": "fig01",
        "filename": "01_district_k5_and_births.png",
        "topic": "Enrollment & Forecast Audit",
        "title": "District K–5 Enrollment & Resident Births (2009–2025)",
        "takeaway": "District neighborhood K–5 fell -16.1% from 5,478 (2019-20) to 4,595 (2025-26) and prelim 4,338 (2026-27), tracking earlier birth declines—with births stabilizing in 2024–25 (891 TTSD / 5,949–6,000 WashCo).",
    },
    {
        "id": "fig02",
        "filename": "02_art_rutkin_superzone_decomposition.png",
        "topic": "Enrollment & Forecast Audit",
        "title": "Art Rutkin Carve-Out & West-Side Super-Zone Decomposition",
        "takeaway": "Nearly half (49.8% / 109 students) of Alberta Rider's audited 2019–25 drop came directly from carving out Art Rutkin Elementary in 2023-24; the rest matched districtwide trends.",
    },
    {
        "id": "fig03",
        "filename": "03_psu_vintage_spaghetti_and_bias.png",
        "topic": "Enrollment & Forecast Audit",
        "title": "Historical Demographer Vintages (11 PSU/FLO Reports, 2015–2025)",
        "takeaway": "40 of 40 historical h=1..5 District K–5 forecasts from PSU and FLO over-predicted actual enrollment (+470.7 mean bias); FLO's Dec 2025 Middle forecast already missed Nov 2026 by +185.",
    },
    {
        "id": "fig04",
        "filename": "04_alberta_rider_gpr_profile.png",
        "topic": "Enrollment & Forecast Audit",
        "title": "Alberta Rider Student Retention (GPR) & Cohort Profile",
        "takeaway": "Alberta Rider's post-split continuing retention (K4->15 GPR) is 1.0050 (>1.0) with 92.5% capture—refuting claims that families are fleeing the school.",
    },
    {
        "id": "fig05",
        "filename": "05_v1_forecast_11_schools.png",
        "topic": "Enrollment & Forecast Audit",
        "title": "Demographics-Only Baseline Forecast Across All 11 Schools",
        "takeaway": "On demographics alone (before new subdivisions), District K–5 settles near 4,071.2 in 2031-32 with 50% and 80% empirically calibrated prediction intervals.",
    },
    {
        "id": "fig06",
        "filename": "06_capacity_stress_test.png",
        "topic": "Enrollment & Forecast Audit",
        "title": "Demographics-Only Capacity Stress-Test (Before Housing Pipeline)",
        "takeaway": "Even before new subdivisions, direct closure pushes Deer Creek toward 91.6% Base (106% p90), while cascade shifts pressure onto Byrom, Tualatin, and Charles F. Tigard.",
    },
    {
        "id": "fig07",
        "filename": "07_attendance_boundaries_and_acs_aging.png",
        "topic": "Housing & Neighborhoods",
        "title": "2026-27 Georeferenced Boundaries, ACS 65+ Share & 1990–2009 Stock",
        "takeaway": "Georeferenced at 59.9m RMSE: Alberta Rider ranks #1 in 65+ householders (47.25%) and #11 in households with kids <18 (18.39%); 1990–2009 housing stock strongly predicts K decline (r=-0.806).",
    },
    {
        "id": "fig08",
        "filename": "08_housing_turnover_and_prices_by_school.png",
        "topic": "Housing & Neighborhoods",
        "title": "5-Year Resale Turnover & Home Prices (Refuting 'Frozen Homes')",
        "takeaway": "Alberta Rider ranks #1 in 5-year existing-home turnover (23.47%) because it splits into King City 55+ (29.8%–38.8% resale, ~0 kids) and $760k Bull Mountain SFR.",
    },
    {
        "id": "fig09",
        "filename": "09_approved_housing_pipeline_and_sgr_yield.png",
        "topic": "Housing & Neighborhoods",
        "title": "FLO Active Housing Pipeline & Student Generation Rates (SGR)",
        "takeaway": "Applying FLO's empirical absorption (36.9%/yr UC, 12.2%/yr approved) and 2025-26 SGRs (0.18 SF, 0.03 market MF) concentrates 1,577 active units inside Deer Creek.",
    },
    {
        "id": "fig10",
        "filename": "10_v2_source_decomposition_2031_32.png",
        "topic": "Housing & Neighborhoods",
        "title": "Non-Double-Counted Enrollment Drivers (2026-27 to 2031-32)",
        "takeaway": "Subtracting each zone's 2016–2025 RLIS SFR completion baseline adds +211.6 net K–5 students districtwide (+176.6 at Deer Creek, +24.8 at Art Rutkin, 0.0 at Alberta Rider).",
    },
    {
        "id": "fig11",
        "filename": "11_v2_housing_adjusted_capacity_stress_test.png",
        "topic": "Housing & Neighborhoods",
        "title": "Housing-Adjusted Capacity Stress-Test (Deer Creek Breach)",
        "takeaway": "Active Kingston Terrace growth drives Deer Creek to 93.3% in Status Quo, 125.2% in Direct Reassignment, and 102.7% under TTSD's Option 0 B2 Cascade (110.7% Aggressive).",
    },
    {
        "id": "fig12",
        "filename": "12_policy_options_scorecard_2031_36.png",
        "topic": "Policy Options & Costs",
        "title": "Policy Options 0–5 Scorecard (2031-32 Utilization, Financials & 2036-37)",
        "takeaway": "Option 1b eliminates all >=95% schools districtwide; Option 2 captures $2.50M swing-site savings and reopens AR in 2030-31; Option 0 leaves West Side short -74 to -401 seats in 2036-37.",
    },
    {
        "id": "fig13",
        "filename": "13_split_grade_and_long_range_2036.png",
        "topic": "Policy Options & Costs",
        "title": "Split-Grade Classroom Efficiency (2031-32) & West-Side 2036-37 Outlook",
        "takeaway": "Zero grade cohorts fall below 38 students in any option in 2031-32; Option 1b matches Option 0's class size (~21.4) while preserving +426 seats of 2036-37 West-Side headroom.",
    },
    {
        "id": "fig14",
        "filename": "14_proposed_2028_29_boundaries_and_shifts.png",
        "topic": "Boundaries & Transportation",
        "title": "Digitized 2028-29 Boundary Shifts (#1–#9) & Option 1 West Redraw",
        "takeaway": "All 8 elementary shifts georeferenced at 27.9–40.2 m RMSE across 8,841 residential parcels (7,917 family-eligible), vs. Option 1 keeping all 11 schools via targeted western KT/MW redraw.",
    },
    {
        "id": "fig15",
        "filename": "15_walk_zone_and_transportation_impact.png",
        "topic": "Boundaries & Transportation",
        "title": "ORS 327.043 Walk-Zone Loss, Busing Routes & ORS 327.013 Net 10-Yr Value",
        "takeaway": "Option 0 cuts <=1.0 mi walk-zone access from 66.1% to 47.8% (-785 students) and adds 20.29 permanent routes + 14 swing route-years ($5.60M local / $18.68M gross), reducing net savings to +$1.84M local (-$11.24M gross).",
    },
]

REPORTS_CATALOG: Final[list[dict[str, str]]] = [
    {
        "title": "Executive Briefing Memo (Options 0–5)",
        "tag": "Board Lead",
        "summary": "Core policy brief weighing Option 0 closure against Options 1, 1b, 2, 3a/3b, 4, and 5A/5B through 2036-37.",
        "src_rel": "board_package/01_executive_briefing_memo.md",
        "path": "reports/01_executive_briefing_memo.html",
        "raw_path": "reports/01_executive_briefing_memo.md",
    },
    {
        "title": "Boundaries, Walk Zones & Busing Audit (v4)",
        "tag": "Milestone 4 Spatial & Fiscal",
        "summary": "Digitizes 2028-29 shifts #1–#9, models ORS 327.043 1.0-mi walk zones across 26,881 parcels, swing shuttles, and ORS 327.013 net busing costs.",
        "src_rel": "v4_boundaries_and_transportation.md",
        "path": "reports/v4_boundaries_and_transportation.html",
        "raw_path": "reports/v4_boundaries_and_transportation.md",
    },
    {
        "title": "Nov. 19 Legal, Bond & Rhetoric Audit",
        "tag": "Public-Record Verification",
        "summary": "Deep dive on 1994/2001 land deeds & NRHP cabin, Measure 34-342 $25M Woodward bond law, Bull Mountain crosswalk quote, and 9 public claims.",
        "src_rel": "nov19_legal_bond_rhetoric_analysis.md",
        "path": "reports/nov19_legal_bond_rhetoric_analysis.html",
        "raw_path": "reports/nov19_legal_bond_rhetoric_analysis.md",
    },
    {
        "title": "Nov. 19 1-Page Summary & Q&A",
        "tag": "Printable Handout",
        "summary": "Concise 1-page fact sheet with Alberta Rider vs. Mary Woodward comparison and 6 key board questions.",
        "src_rel": "nov19_board_qa_one_pager.md",
        "path": "reports/nov19_board_qa_one_pager.html",
        "raw_path": "reports/nov19_board_qa_one_pager.md",
    },
    {
        "title": "Housing, GIS & Neighborhood Turnover Report (v2)",
        "tag": "Housing & GIS",
        "summary": "2024 ACS profiles, 31,375 Metro RLIS taxlot audit, King City 55+ vs. Bull Mountain split, and Deer Creek 102.7% capacity model.",
        "src_rel": "v2_housing_gis_report.md",
        "path": "reports/v2_housing_gis_report.html",
        "raw_path": "reports/v2_housing_gis_report.md",
    },
    {
        "title": "Enrollment Audit & Baseline Forecast (v1)",
        "tag": "Enrollment Audit",
        "summary": "17 audited ODE Fall Membership years, 11 historical PSU/FLO forecast accuracy audit, Art Rutkin 50/50 split, and 20-claim fact-check.",
        "src_rel": "v1_audit_and_baseline.md",
        "path": "reports/v1_audit_and_baseline.html",
        "raw_path": "reports/v1_audit_and_baseline.md",
    },
    {
        "title": "12-Slide Board Presentation Outline",
        "tag": "Presentation Deck",
        "summary": "Plain-language slide-by-slide briefing outline with speaker notes and figure pairings.",
        "src_rel": "board_package/02_presentation_deck_outline.md",
        "path": "reports/02_presentation_deck_outline.html",
        "raw_path": "reports/02_presentation_deck_outline.md",
    },
    {
        "title": "Public Comment Scripts & 10-Q Guide",
        "tag": "Public Comment Toolkit",
        "summary": "Word-counted 3-min and 1-min Board testimony scripts plus 10 evidence-backed rebuttal answers.",
        "src_rel": "board_package/03_public_comment_and_qa_guide.md",
        "path": "reports/03_public_comment_and_qa_guide.html",
        "raw_path": "reports/03_public_comment_and_qa_guide.md",
    },
    {
        "title": "8-Point Technical Questions for TTSD",
        "tag": "Board Questions",
        "summary": "Constructive audit questions on the unpublished 3,953 forecast, OHA birth chart gap, GIS files, and TWI 88%/90% retention.",
        "src_rel": "board_package/04_technical_questions_for_ttsd.md",
        "path": "reports/04_technical_questions_for_ttsd.html",
        "raw_path": "reports/04_technical_questions_for_ttsd.md",
    },
]

DATA_PACK_SPECS: Final[list[tuple[str, str, str, str]]] = [
    ("manifest.json", "manifest", "Provenance Registry", "SHA-256 checksums, byte sizes, publishers & URLs for all 103 public raw files."),
    ("v4_spatial_transport_scorecard.json", "processed", "Boundaries & Busing (v4)", "Complete Milestone 4 scorecard JSON: walk zones, swing shuttles, ORS 327.013 financials & shifts."),
    ("v4_transportation_and_walkzone.csv", "processed", "Boundaries & Busing (v4)", "10 option summaries + 110 school-level walk-zone rows under 1.28x/1.20x/1.35x circuity."),
    ("v4_proposed_shifts_summary.csv", "processed", "Boundaries & Busing (v4)", "Digitized 2028-29 shifts #1–#4, #6–#9 with parcel counts, 2020 DHC children, prices & top streets."),
    ("v4_per_shift_transport.csv", "processed", "Boundaries & Busing (v4)", "Per-shift road-mile deltas & walk-zone parcel/student losses across shifts #1–#9."),
    ("v4_street_transport_lookup.csv", "processed", "Boundaries & Busing (v4)", "Privacy-clean 1,696-street lookup (26,881 parcels, zero PII) showing Current -> Option 0 vs Option 1."),
    ("v3_options_executive_scorecard.json", "processed", "Policy Options (v3)", "Executive scorecard across Status Quo and Options 0–5 with capacity, 2036 & fiscal summaries."),
    ("v3_policy_options_comparison.csv", "processed", "Policy Options (v3)", "Year-by-year (2026–2031) headcount & utilization across all 12 policy variants and forecast regimes."),
    ("v3_split_grade_and_finance.csv", "processed", "Policy Options (v3)", "2031-32 grade section counts, split-grade pressure index & 10-year site+bond cashflows."),
    ("v3_long_range_2036_outlook.csv", "processed", "Policy Options (v3)", "2031–2037 West-Side growth outlook (River Terrace 2.0 + Kingston Terrace) Low/Base/High."),
    ("closure_factcheck_results.json", "processed", "Fact-Check Audit (v1)", "Programmatic verification of all 20 quantitative claims in ClosureBoundaryReport11526.pdf."),
    ("v1_backtest_comparison.csv", "processed", "Forecast Audit (v1)", "Strictly causal rolling & head-to-head backtest metrics comparing gpr_empirical_bayes vs. 11 PSU/FLO vintages and naive baselines."),
    ("psu_vintages.csv", "processed", "Forecast Audit (v1)", "Digitized historical forecasts across 11 PSU PRC and FLO Analytics reports (2015–2025) by school, grade, scenario & horizon."),
    ("v2_forecast_k5_summary.csv", "processed", "Forecast Model (v2)", "Non-double-counted 2026–2031 K–5 enrollment forecasts with empirical 50% and 80% PIs."),
    ("v2_source_decomposition.csv", "processed", "Forecast Model (v2)", "Exact 4-component additive attribution (aging, births, retention, housing) 2026->2031."),
    ("housing_stock_and_turnover.csv", "processed", "Housing & Parcels (v2)", "Metro RLIS stock, 5-year resale turnover, prices & King City 55+ vs Bull Mountain split."),
    ("school_capacities.csv", "processed", "Capacities (v1/v3)", "School-by-school Closure functional capacity (5,850) vs 2024 LRFP main (6,425) & portables (6,825)."),
]

GLOSSARY_TERMS: Final[list[dict[str, str]]] = [
    {
        "id": "ode",
        "term": "ODE (Oregon Department of Education)",
        "short": "Official state enrollment counts",
        "plain_english": "Oregon's state education agency. Every school district reports audited Fall Membership headcounts each October. Those 17 annual workbooks (2009–10 through 2025–26) are the gold-standard historical record used here.",
        "ttsd_example": "Audited ODE data confirms neighborhood K–5 fell -16.12% (5,478 to 4,595) from 2019–20 to 2025–26. Fall 2026–27 counts (4,338) are still preliminary district figures until ODE publishes its Spring 2027 audit.",
        "external_url": "https://www.oregon.gov/ode/reports-and-data/students/Pages/Student-Enrollment-Reports.aspx",
        "external_label": "ODE Student Enrollment Reports ↗",
    },
    {
        "id": "oha",
        "term": "OHA (Oregon Health Authority)",
        "short": "Official county & ZIP birth records",
        "plain_english": "Oregon's public health agency. Annual resident birth counts predict incoming Kindergarten classes five years later.",
        "ttsd_example": "Audited OHA Washington County births rebounded in 2021 (6,265) and plateaued near 5,949–6,000 in 2024–25—roughly +300 births/yr higher than depicted on page 5 of TTSD's Closure Report.",
        "external_url": "https://www.oregon.gov/oha/PH/BIRTHDEATHCERTIFICATES/Pages/index.aspx",
        "external_label": "OHA Vital Statistics ↗",
    },
    {
        "id": "ors_327_043",
        "term": "ORS 327.043 Walk Zone (1.0-Mile Rule)",
        "short": "Oregon elementary busing eligibility rule",
        "plain_english": "Under Oregon statute ORS 327.043 and TTSD Policy EEA, school districts must provide bus transportation for elementary students living more than 1.0 mile from their assigned school (estimated here using EPSG:2913 feet scaled by 1.28x road circuity).",
        "ttsd_example": "Under Status Quo, 66.1% of K–5 students (2,832) live within <= 1.0 mi (85.7% at Alberta Rider). Option 0 drops districtwide walk-zone coverage to 47.8% (-785 students), led by Metzger (#1) and Bridgeport (#7/#8) becoming TWI-only magnets.",
        "external_url": "https://www.oregonlegislature.gov/bills_laws/ors/ors327.html",
        "external_label": "Oregon ORS Chapter 327 ↗",
    },
    {
        "id": "ors_327_013",
        "term": "ORS 327.013 (70% State Transport Grant)",
        "short": "How Oregon splits busing costs (70% State / 30% Local)",
        "plain_english": "Oregon's State School Fund Transportation Grant reimburses districts for 70% of approved pupil transportation expenses, leaving 30% as the local district operating share—though taxpayers fund 100% of the gross bill across state and local budgets.",
        "ttsd_example": "Option 0 adds $18.68M in 10-year gross busing ($5.60M TTSD 30% local share), cutting pre-transport net savings from +$7.44M down to +$1.84M Local (and -$11.24M Gross taxpayer net).",
        "external_url": "https://www.oregonlegislature.gov/bills_laws/ors/ors327.html",
        "external_label": "ORS 327.013 Text ↗",
    },
    {
        "id": "flo_psu",
        "term": "FLO Analytics & PSU PRC",
        "short": "TTSD's hired enrollment demographers",
        "plain_english": "Portland State University's Population Research Center (PSU PRC) and private GIS/demographics firm FLO Analytics prepared TTSD's annual 10-year enrollment forecasts.",
        "ttsd_example": "40 out of 40 historical 1–5 year District projections by PSU/FLO over-predicted actual ODE enrollment, while TTSD's Nov. 2026 Closure Report cites a new unpublished forecast (3,953 in 2028–29) whose methodology has not been released.",
        "external_url": FLO_2025_PDF_URL,
        "external_label": "FLO Dec. 2025 Forecast PDF ↗",
    },
    {
        "id": "twi",
        "term": "TWI (Two-Way Immersion)",
        "short": "Spanish–English dual-language schools",
        "plain_english": "TTSD's bilingual elementary program where native Spanish and English speakers learn together in both languages, hosted at Bridgeport and Metzger.",
        "ttsd_example": "Under Option 0 (B2 cascade), Bridgeport and Metzger become TWI-only districtwide magnets, stripping 2,439 local walk-zone parcels of neighborhood English-strand schools while requiring cross-district TWI hub shuttles (92%–97% riders >1.0 mi).",
        "external_url": f"{CLOSURE_PDF_URL}#page=23",
        "external_label": "TTSD Boundary Changes (p. 23) ↗",
    },
    {
        "id": "gpr",
        "term": "Student Retention Rate (GPR / Grade Progression Ratio)",
        "short": "Whether students stay once enrolled",
        "plain_english": "Measures how many students advance from one grade to the next the following fall (e.g., Kindergarten–4th graders advancing to 1st–5th grade). Above 1.00 means more kids move in than leave.",
        "ttsd_example": "Alberta Rider's post-split GPR is 1.0050 (>1.0) with 92.5% neighborhood capture—proving families stay once enrolled rather than fleeing.",
        "external_url": f"{FLO_2025_PDF_URL}#page=25",
        "external_label": "FLO Capture Matrix (p. 25) ↗",
    },
    {
        "id": "capacity_basis",
        "term": "Closure Functional vs. 2024 LRFP Capacity",
        "short": "Two different ways TTSD counts building seats",
        "plain_english": "TTSD's Nov. 2026 Closure Report sets functional capacity lower (5,850 seats across 11 schools) by excluding portables and deducting 4 specialty rooms per school—whereas TTSD's 2024 Long-Range Facility Plan (LRFP) rated those same main buildings at 6,425 seats (6,825 with portables).",
        "ttsd_example": "Mary Woodward (285 students) actually serves 5 fewer kids than Alberta Rider (290), yet prints higher utilization (63% vs. 58%) because Closure rules cut Woodward to 450 seats vs. Alberta Rider's 500.",
        "external_url": f"{CLOSURE_PDF_URL}#page=7",
        "external_label": "TTSD Capacity Rules (p. 7–8) ↗",
    },
    {
        "id": "fci_ea",
        "term": "FCI & Educational Adequacy (EA)",
        "short": "Building repair backlog & classroom quality scores",
        "plain_english": "Facility Condition Index (FCI) compares 10-year repair needs against replacement cost (lower is healthier). Educational Adequacy (EA, 0–5) scores layout, acoustics, air quality, and safety.",
        "ttsd_example": "2005 Alberta Rider scores 0.116 FCI ($7.33M repairs) and 4.61/5.0 EA (5/5 acoustics/IAQ), beating 1979 Mary Woodward (0.180 FCI, $11.44M repairs, 3.90/5.0 EA, 1/5 acoustics).",
        "external_url": FCA_2024_PDF_URL,
        "external_label": "TTSD 2024 Facility Assessment PDF ↗",
    },
    {
        "id": "sgr",
        "term": "SGR (Student Generation Rate)",
        "short": "Average elementary kids per new home",
        "plain_english": "How many K–5 students each newly built home or apartment typically adds to local schools.",
        "ttsd_example": "FLO's 2025–26 audit of recent TTSD builds shows detached houses yield 0.18 K–5 students each, townhomes 0.12, market-rate apartments 0.03, and 2+ bedroom income-restricted apartments 0.36.",
        "external_url": f"{FLO_2025_PDF_URL}#page=4",
        "external_label": "FLO Empirical SGRs (p. 4) ↗",
    },
    {
        "id": "rlis_acs",
        "term": "Metro RLIS & U.S. Census ACS",
        "short": "Parcel home-sale records & age demographics",
        "plain_english": "Oregon Metro's Regional Land Information System (RLIS) tracks every property parcel, build year, and sale price; the U.S. Census American Community Survey (ACS) measures resident age and households with children.",
        "ttsd_example": "Joining 31,375 parcels shows Alberta Rider ranks #1 in 65+ householders (47.25%) AND #1 in 5-year home sales (23.47%) because it spans both King City 55+ retirement homes and Bull Mountain 1990–2009 family homes.",
        "external_url": "https://rlisdiscovery.oregonmetro.gov/",
        "external_label": "Oregon Metro RLIS Portal ↗",
    },
    {
        "id": "swing_split",
        "term": "Swing Site & Split-Grade Class",
        "short": "Temporary host campus & blended classrooms",
        "plain_english": "A 'swing site' temporarily houses students from another school while their own campus is remodeled with bond funds. A 'split-grade' classroom combines two grade levels (like 2nd/3rd) when a cohort is small.",
        "ttsd_example": "Option 2 uses Alberta Rider as a 2-year swing site for Durham (2028–29, 2.99 mi) and Bridgeport (2029–30, 4.59 mi)—requiring 14 shuttle route-years ($1.33M gross / $0.40M local) against $2.50M bond avoidance—before reopening AR in 2030–31. Zero grades fall under 38 in 2031–32.",
        "external_url": f"{CLOSURE_PDF_URL}#page=50",
        "external_label": "TTSD Swing Site Plan (p. 50) ↗",
    },
    {
        "id": "bond_nrhp",
        "term": "Measure 34-342 & NRHP Goal 5",
        "short": "May 2025 $421.3M bond & 1925 cabin historic rule",
        "plain_english": "Measure 34-342 is TTSD's May 2025 school construction bond (naming Mary Woodward for $25M renovation, with $24.15M unspent). NRHP #08000554 is the National Register listing for the 1925 Doriot-Rider log cabin on campus.",
        "ttsd_example": "Oregon Goal 5 protects the 1925 cabin with a public hearing before demolition/relocation—not the 2005 school building—while Options 1, 1b, and 5A keep all 11 schools open so Woodward's bond and AR's $50M+ building are both preserved.",
        "external_url": "https://npgallery.nps.gov/AssetDetail/NRIS/08000554",
        "external_label": "NPS National Register File #08000554 ↗",
    },
]

MEETING_EVENTS: Final[list[dict[str, str]]] = [
    {
        "date": "Nov. 5, 2026",
        "title": "TTSD Closure Announcement & 62-Page Report",
        "type": "District Release",
        "status": "Verified Record",
        "summary": "TTSD publicly named Alberta Rider Elementary for proposed 2028–29 closure and published the 62-page Closure and Boundary Report (ClosureBoundaryReport11526.pdf).",
        "source_label": "ClosureBoundaryReport11526.pdf",
        "source_kind": "external",
        "url": CLOSURE_PDF_URL,
    },
    {
        "date": "Nov. 9, 2026",
        "title": "TTSD Board Presentation & Parent Petition",
        "type": "School Board Meeting",
        "status": "Verified Record",
        "summary": "District staff presented the 62-page report four days (including a weekend) after the Nov. 5 notice; parents launched a petition raising process and growth concerns.",
        "source_label": "Parent Petition & Timeline",
        "source_kind": "external",
        "url": "https://www.change.org/p/save-alberta-rider-from-permanent-closure",
    },
    {
        "date": "Nov. 10, 2026",
        "title": "Tigard City Council Bull Mountain Crosswalk Briefing",
        "type": "City Council",
        "status": "Verified Record",
        "summary": "Councilor Faraz Ghoddusi warned infrastructure lags River Terrace 2.0 & Kingston Terrace growth; CIP 95089 adds an RRFB crosswalk at SW Bull Mountain & SW Foran Terrace in 2027 regardless of closure.",
        "source_label": "Tigard Agenda & CIP 95089 Memo",
        "source_kind": "external",
        "url": "https://public.destinyhosted.com/agenda_publish.cfm?id=84427",
    },
]

MEETING_CLAIMS: Final[list[dict[str, Any]]] = [
    {
        "id": "mc_woodward_bond_promise",
        "stakeholder": "TTSD",
        "meeting_ref": "Closure Report FAQ Q32 (p. 62)",
        "claim_quote": "We have a responsibility to fulfill the Measure 34-342 promise at Mary Woodward ($25M) and cannot simply transfer those bond funds to another school.",
        "verdict_group": "caveated",
        "verdict_label": "Needs Context / Policy Choice",
        "plain_english_summary": "Voters approved renovating Mary Woodward in the May 2025 ballot summary, so skipping it would break a clear voter commitment—but keeping all 11 schools open under Option 1 preserves that $25M upgrade anyway.",
        "verified_facts": [
            "Measure 34-342 ($421.3M) passed on May 20, 2025 (52.79% Yes) with a Ballot Summary naming renovations at Bridgeport, Byrom, Durham, and Mary Woodward.",
            "Oregon Constitution Art. XI & ORS 287A.145 bar diverting voter-approved bond proceeds to general operations or unapproved buildings.",
            "About $24.15M (96.6%) of Mary Woodward's $25M bond allocation remains unspent ahead of summer 2027 construction.",
            "Option 1 and Option 1b avoid any bond conflict by keeping both 1979 Mary Woodward and 2005 Alberta Rider open.",
        ],
        "technical_detail": "Crucially, Option 1, Option 1b, and Option 5A avoid this conflict entirely: keeping all 11 schools open preserves Woodward's voter-approved renovation while avoiding stranded capital or closure disruption.",
        "sources": [
            {"label": "Closure Report pp. 41, 62", "kind": "external", "url": f"{CLOSURE_PDF_URL}#page=62"},
            {"label": "WashCo Elections Archive", "kind": "external", "url": "https://www.washingtoncountyor.gov/elections/elections-archive"},
            {"label": "ORS 287A.145", "kind": "external", "url": "https://www.oregonlegislature.gov/bills_laws/ors/ors287A.html"},
        ],
    },
    {
        "id": "mc_annual_and_swing_savings",
        "stakeholder": "TTSD",
        "meeting_ref": "Closure Report pp. 3, 40, 50",
        "claim_quote": "Closing Alberta Rider yields $1,094,975/yr ('about $1M/yr') in operational efficiencies plus ~$2.5M in swing-site portable savings.",
        "verdict_group": "caveated",
        "verdict_label": "Needs Context / Net Overstated",
        "plain_english_summary": "A third of TTSD's $1.095M/yr figure ($374K/yr) is teaching staff that moves with students, and added ongoing busing plus construction shuttles eat 75% of local savings ($7.44M down to $1.84M Local, or -$11.24M Total Tax Dollars).",
        "verified_facts": [
            "Closure Report p. 40 splits $1,094,975/yr into $522,575 site-specific roles + $198,400 utilities/maintenance = $720,975/yr true building savings, plus $374,000 in teacher pay that follows children.",
            "In 2028–29 (Durham) and 2029–30 (Bridgeport), Alberta Rider stays open as construction swing space, delaying building savings until 2030–31 while requiring 14 shuttle route-years ($1.33M Total / $0.40M Local).",
            "Adding ~20.3 modeled permanent bus routes ($17.35M Total / $5.21M Local) shrinks 10-year net savings from +$7.44M to +$1.84M Local (-$11.24M Total)—before any future replacement school.",
        ],
        "technical_detail": "See the Boundaries & Transportation v4 audit report for full Low/Base/High circuity and route-cost sensitivity matrices.",
        "sources": [
            {"label": "Closure Report p. 40", "kind": "external", "url": f"{CLOSURE_PDF_URL}#page=40"},
            {"label": "Closure Report p. 50", "kind": "external", "url": f"{CLOSURE_PDF_URL}#page=50"},
            {"label": "Boundaries & Busing Report", "kind": "internal", "url": "reports/v4_boundaries_and_transportation.html"},
        ],
    },
    {
        "id": "mc_most_underutilized_fewest_disrupted",
        "stakeholder": "TTSD",
        "meeting_ref": "Closure Report pp. 8, 17–21",
        "claim_quote": "Alberta Rider (58% utilization, 290 students) is the most underutilized elementary school and closing it disrupts the fewest students.",
        "verdict_group": "caveated",
        "verdict_label": "Needs Context",
        "plain_english_summary": "Alberta Rider actually serves 5 MORE students than Mary Woodward (290 vs. 285). It prints a lower percentage (58% vs. 63%) only because Closure math rates Woodward at 450 seats vs. 500 for Alberta Rider.",
        "verified_facts": [
            "Nov. 2026 enrollment: Alberta Rider has 290 students vs. 285 at Mary Woodward.",
            "Under the 2024 Long-Range Facility Plan, main building seats are 575 at Alberta Rider (50.4% full) vs. 525 at Mary Woodward (54.3% full); Closure capacity lowered both by 75 seats while raising Art Rutkin +25 (600 -> 625).",
            "Option 0 also removes 1-mile neighborhood English walk access for 2,439 homes around Metzger and Bridgeport when converting them to Dual-Language-only schools (-785 walking students districtwide).",
        ],
        "technical_detail": "Step 1 table on p. 15 omits Art Rutkin and James Templeton entirely, and lists Charles F. Tigard (427 prelim) in the '500–699 disrupted' cascade bucket.",
        "sources": [
            {"label": "Closure Report p. 8", "kind": "external", "url": f"{CLOSURE_PDF_URL}#page=8"},
            {"label": "2024 Facilities Plan PDF", "kind": "external", "url": LRFP_2024_PDF_URL},
        ],
    },
    {
        "id": "mc_split_grade_claim",
        "stakeholder": "TTSD",
        "meeting_ref": "Closure Report p. 3 & FAQ Q1, Q4",
        "claim_quote": "Schools below 400 students face higher risk of split-grade blended classrooms and shared specialists.",
        "verdict_group": "unverifiable",
        "verdict_label": "Not Public / Refuted by 2031–32 Math",
        "plain_english_summary": "The Closure Report prints zero current blended-classroom counts. Projecting grade by grade to 2031–32 shows zero grade levels under 38 students at any school—even keeping all 11 schools open.",
        "verified_facts": [
            "The 62-page Closure Report provides zero school-by-grade class rosters or split-grade section counts.",
            "At the District's own 70% fullness target, 6 of 11 TTSD elementary buildings hold fewer than 400 students (Alberta Rider 350, Woodward 315, Bridgeport 315, Byrom 298, Durham 333, Deer Creek 368).",
            "Under Option 1b (all 11 open), 2031–32 class size averages 21.41 students per single-grade classroom across 200 rooms—practically identical to Option 0's 21.63 average across 198 rooms.",
        ],
        "technical_detail": "Mary Woodward (285) and Alberta Rider (290) average ~48 students per grade today. Note that grade-level K..5 counts for Fall 2026-27 were omitted from p. 8.",
        "sources": [
            {"label": "Closure Report pp. 3, 51", "kind": "external", "url": f"{CLOSURE_PDF_URL}#page=51"},
            {"label": "Executive Briefing Memo", "kind": "internal", "url": "reports/01_executive_briefing_memo.html"},
        ],
    },
    {
        "id": "mc_tigard_crosswalk_boom",
        "stakeholder": "Tigard Council",
        "meeting_ref": "Nov. 10, 2026 · Tigard City Council Briefing",
        "claim_quote": "Tigard Council warned 'we don't have the infrastructure for the growth in that location' near the planned Bull Mountain Rd crosswalk.",
        "verdict_group": "partially_true",
        "verdict_label": "Partly Accurate / Border Split",
        "plain_english_summary": "Thousands of new homes really ARE coming on Bull Mountain Rd—just on Deer Creek's side of the attendance line. That is why closing Alberta Rider fills neighboring Deer Creek past 100% by 2031–32.",
        "verified_facts": [
            "On Nov. 10, 2026, Tigard Councilor Faraz Ghoddusi warned infrastructure lags growth in River Terrace, River Terrace 2.0 (3,000–4,500 homes), and Kingston Terrace (3,300–3,600 homes).",
            "Tigard CIP 95089 builds a flashing crosswalk at SW Bull Mountain Rd & SW Foran Terrace in summer 2027 due to 8,077–12,230 cars/day corridor traffic.",
            "On Alberta Rider's current boundary, King City 55+ and Bull Mountain's 1990–2009 homes add 0.0 pipeline units under frozen lines—while neighboring Deer Creek holds 1,577 active units in Kingston Terrace, pushing Deer Creek to 102.7% by 2031–32 if Alberta Rider closes.",
        ],
        "technical_detail": "New detached homes generate ~0.18 elementary students vs. 0.03 for market apartments.",
        "sources": [
            {"label": "Tigard Council Agenda Nov. 10", "kind": "external", "url": "https://public.destinyhosted.com/agenda_publish.cfm?id=84427"},
            {"label": "Tigard CIP 95089 Staff Memo", "kind": "external", "url": "https://public.destinyhosted.com/tigardocs/2026/CCBSNS/20261110_2733/6303%5FSafety%20%26%20Connectivity%20of%20Bull%20Mountain%20Rd%20Memo%20to%20Council%2Epdf"},
            {"label": "River Terrace 2.0 Plan", "kind": "external", "url": "https://www.tigard-or.gov/your-government/departments/community-development/planning/projects/river-terrace-2-0"},
        ],
    },
    {
        "id": "mc_four_day_notice",
        "stakeholder": "Community",
        "meeting_ref": "Nov. 9 Board Presentation & Parent Petition",
        "claim_quote": "Families were given only four days' notice, including a weekend, between naming Alberta Rider and the Nov. 9 School Board presentation.",
        "verdict_group": "verified",
        "verdict_label": "Exact Match",
        "plain_english_summary": "Verified: TTSD released the closure report naming Alberta Rider on Thursday, Nov. 5 and presented to the Board on Monday, Nov. 9—with the final Board vote scheduled for early 2027.",
        "verified_facts": [
            "Report metadata and Nov. 5 release confirm four calendar days (including the weekend) before Monday's Nov. 9 School Board presentation.",
            "Report p. 55 schedules community outreach through Dec. 2026, a Board vote in early 2027, Kindergarten redirect Fall 2027, and full closure Fall 2028.",
        ],
        "technical_detail": "The petition criticizing the single-option rollout and four-day advance notice has drawn broad parent engagement ahead of the early-2027 vote.",
        "sources": [
            {"label": "Parent Petition (Change.org)", "kind": "external", "url": "https://www.change.org/p/save-alberta-rider-from-permanent-closure"},
            {"label": "Closure Report p. 55", "kind": "external", "url": f"{CLOSURE_PDF_URL}#page=55"},
        ],
    },
]

FACILITY_COMPARISON: Final[list[dict[str, str]]] = [
    {"metric": "Year Built (Remodels)", "ar": "2005 (2020) — 21 yrs old", "mw": "1979 (1991, 2019) — 47 yrs old", "dc": "1997 (2020) — 29 yrs old", "cite": "2024 FCA pp. 11, 35, 57, 67", "url": FCA_2024_PDF_URL},
    {"metric": "Building Size / Acreage", "ar": "67,000 SF / 9.24 ac (0 portables)", "mw": "68,330 SF / 10.67 ac (4 portables)", "dc": "61,380 SF / 17.40 ac (2 portables)", "cite": "2024 FCA; Ed. Adq p. 135", "url": FCA_2024_PDF_URL},
    {"metric": "Facility Condition Index (FCI)", "ar": "0.116 (Best pre-2019 ES)", "mw": "0.180 (+55% higher backlog)", "dc": "0.209", "cite": "2024 FCA pp. 29, 39, 61, 71", "url": FCA_2024_PDF_URL},
    {"metric": "10-Yr FCA Repair Backlog", "ar": "$7.33M ($279k Priority I)", "mw": "$11.44M ($1.05M Priority I)", "dc": "$11.75M ($2.99M Priority I)", "cite": "2024 FCA pp. 32, 39, 61, 71", "url": FCA_2024_PDF_URL},
    {"metric": "Educational Adequacy (0–5)", "ar": "4.61 / 5.0 (Acoustics 5/5, IAQ 5/5)", "mw": "3.90 / 5.0 (Acoustics 1/5, no pods)", "dc": "4.18 / 5.0 (Acoustics 1/5)", "cite": "2024 EAR pp. 13–14, 25–70", "url": EAR_2024_PDF_URL},
    {"metric": "Nov. 2026 Prelim Enrollment", "ar": "290 students (58% Closure / 50.4% LRFP)", "mw": "285 students (63% Closure / 54.3% LRFP)", "dc": "332 students (63% Closure / 60.4% LRFP)", "cite": "Closure Report p. 8", "url": f"{CLOSURE_PDF_URL}#page=8"},
    {"metric": "2024 ACS Kids <18 / Age 65+", "ar": "18.39% w/ kids / 47.25% 65+", "mw": "37.69% w/ kids / 20.96% 65+", "dc": "34.11% w/ kids / 32.75% 65+", "cite": "U.S. Census 2024 ACS / 2020 DHC", "url": "https://www.census.gov/programs-surveys/acs"},
    {"metric": "2025 Bond Promised / Unspent", "ar": "$5.00M promised ($3.90M unspent)", "mw": "$25.00M promised ($24.15M unspent)", "dc": "$5.80M promised ($3.30M unspent)", "cite": "Closure Report p. 41", "url": f"{CLOSURE_PDF_URL}#page=41"},
    {"metric": "Walk-Zone <= 1.0 Mi (Status Quo)", "ar": "85.7% (0.58 mi mean)", "mw": "27.0% (1.78 mi mean)", "dc": "77.5% (0.78 mi mean)", "cite": "v4 Boundaries & Busing Audit", "url": ""},
]

CITATIONS: Final[dict[str, dict[str, str]]] = {
    "ode_panel": {
        "title": "Audited ODE Fall Membership (2009-10 to 2025-26)",
        "source": "Oregon Department of Education · 17 annual workbooks (0 suppressed K-5 cells, diff = 0.0)",
        "summary": "Neighborhood K-5 fell from 5,478 (2019-20) to 4,595 (2025-26, -16.12%). Preliminary Nov. 2026 district counts (4,338) are strictly separated from audited ODE data.",
        "link": "forecast.html",
        "internal_label": "Explore Forecast →",
        "external_url": "https://www.oregon.gov/ode/reports-and-data/students/Pages/Student-Enrollment-Reports.aspx",
        "external_label": "ODE Fall Membership Portal ↗",
    },
    "flo_pipeline": {
        "title": "FLO Analytics 2025-26 Active Housing Pipeline",
        "source": "ttsd_Enrollment_Forecast_2026-2027_to_2035-2036.pdf pp. 4, 8, 20–21",
        "summary": "Lists 3,784 active district units (ex-Sears), including 1,577 active units inside Deer Creek (1,186 Kingston Terrace Town Center UC + 366 approved SF). Empirical 2025-26 SGRs: 0.18 detached SF, 0.03 market MF, 0.36 2+BR income-restricted.",
        "link": "options.html",
        "internal_label": "Test in Policy Simulator →",
        "external_url": f"{FLO_2025_PDF_URL}#page=20",
        "external_label": "FLO Dec. 2025 PDF (p. 20) ↗",
    },
    "v4_transport": {
        "title": "ORS 327.043 Walk Zones & ORS 327.013 Transportation Audit (v4)",
        "source": "ClosureBoundaryReport11526.pdf pp. 28–34 · 26,881 Metro RLIS Parcels · 1,696 Streets",
        "summary": "Option 0 reduces <=1.0 mi walk-zone access from 66.1% to 47.8% (-785 students) and adds 20.29 permanent routes + 14 swing route-years ($5.60M local / $18.68M gross), cutting net 10-yr savings to +$1.84M local (-$11.24M gross). Option 1 (North of Beef Bend + Tualatin East of 99W) preserves 65.0% walk access with 0.93 extra routes ($0.21M local); archived KT Growth Test keeps 65.3% with 0.73 routes.",
        "link": "reports/v4_boundaries_and_transportation.html",
        "internal_label": "Read v4 Transport Report →",
        "external_url": f"{CLOSURE_PDF_URL}#page=28",
        "external_label": "TTSD Shift Maps (pp. 28–34) ↗",
    },
    "closure_p40": {
        "title": "TTSD Annual Cost Breakdown (Closure Report p. 40)",
        "source": "ClosureBoundaryReport11526.pdf p. 40",
        "summary": "Headline $1,094,975/yr blends $522,575 site roles + $198,400 facility/utilities ($720,975/yr true site savings) with $374,000/yr (34.2%) in student-following ratio staffing—before subtracting added busing.",
        "link": "factcheck.html",
        "internal_label": "View Fact-Check →",
        "external_url": f"{CLOSURE_PDF_URL}#page=40",
        "external_label": "TTSD Closure Report (p. 40) ↗",
    },
    "closure_p50": {
        "title": "2028–30 Swing-Site Portable Avoidance ($2.50M)",
        "source": "ClosureBoundaryReport11526.pdf p. 50",
        "summary": "Using vacated Alberta Rider for Durham (2028-29) and Bridgeport (2029-30) bond remodels avoids ~$2.5M in temporary portable costs—offset by 14 swing shuttle route-years ($1.33M gross / $0.40M local) and deferred facility savings.",
        "link": "options.html?opt=Option_2_Mothball_Swing_Reopen",
        "internal_label": "Simulate Option 2 →",
        "external_url": f"{CLOSURE_PDF_URL}#page=50",
        "external_label": "TTSD Closure Report (p. 50) ↗",
    },
    "closure_p54": {
        "title": "Unpublished Nov. 2026 Demographer Model (pp. 35, 54)",
        "source": "ClosureBoundaryReport11526.pdf pp. 35, 54",
        "summary": "Projects 3,953 district K-5 in 2028-29 (-323 below FLO Dec 2025 Middle 4,276) and keeps Deer Creek at 456 (87%) in 2036-37 without releasing assumptions.",
        "link": "factcheck.html",
        "internal_label": "Inspect Fact-Check →",
        "external_url": f"{CLOSURE_PDF_URL}#page=54",
        "external_label": "TTSD Closure Report (p. 54) ↗",
    },
    "closure_p5_births": {
        "title": "Confirmed Discrepancy: OHA Birth Chart (p. 5)",
        "source": "ClosureBoundaryReport11526.pdf p. 5 vs. OHA Resident Birth Tables",
        "summary": "Report p. 5 shows ~5.9k (2021) -> ~5.7k (2024) -> ~5.65k Est. (2025), omitting audited OHA 2021 rebound (6,265) and understating 2024–25 (6,000 / 5,949) by ~300 births/yr (+5.3%).",
        "link": "factcheck.html",
        "internal_label": "Inspect Discrepancy →",
        "external_url": f"{CLOSURE_PDF_URL}#page=5",
        "external_label": "TTSD Closure Report (p. 5) ↗",
    },
    "forecast_vs_flo": {
        "title": "Causal Forecast Methodology & Head-to-Head vs. PSU/FLO",
        "source": "11 PSU/FLO Vintages (2015–2025) · v1 Backtest · FLO Dec. 2025 PDF",
        "summary": "Empirical Bayes GPR + Birth-Lagged K + non-double-counted RLIS housing cuts matched 2015–25 District MAE by 40.7% (300.9 vs. 507.1) across all 40/40 PSU/FLO over-predictions, while converging closely with FLO Dec. 2025 on 2028–30 District & Deer Creek growth.",
        "link": "forecast.html#methodology",
        "internal_label": "Explore Forecast & FLO Comparison →",
        "external_url": FLO_2025_PDF_URL,
        "external_label": "FLO Dec. 2025 Forecast PDF ↗",
    },
    "rlis_turnover": {
        "title": "Metro RLIS Parcel Turnover (31,375 Taxlots)",
        "source": "Oregon Metro RLIS Taxlots + 2020–2025 Sales Audit",
        "summary": "Refutes 'frozen turnover': Alberta Rider ranks #1 of 11 in 5-year existing-home resale turnover (23.47%) because King City 55+ turns over at 29.8%–38.8% while Bull Mountain is 63.9% built 1990–2009.",
        "link": "map.html",
        "internal_label": "Explore Map & Streets →",
        "external_url": "https://rlisdiscovery.oregonmetro.gov/",
        "external_label": "Oregon Metro RLIS Portal ↗",
    },
    "acs_2024": {
        "title": "2024 ACS 5-Year & 2020 DHC Block Profiles",
        "source": "U.S. Census Bureau · Georeferenced 2026-27 Boundaries (59.9m RMSE)",
        "summary": "Alberta Rider ranks #1 in 65+ householders (47.25%) and #11 in households with children <18 (18.39%); Mary Woodward is 37.69% with kids <18.",
        "link": "map.html",
        "internal_label": "Explore ACS Map →",
        "external_url": "https://www.census.gov/programs-surveys/acs",
        "external_label": "U.S. Census 2024 ACS ↗",
    },
    "fca_ear_2024": {
        "title": "TTSD 2024 Facility Condition & Ed. Adequacy Audits",
        "source": "ttsd_2024_Facility_Condition_Assessment.pdf & Educational_Adequacy_Report.pdf",
        "summary": "2005 Alberta Rider (0.116 FCI, $7.33M repairs, 4.61 EA) outperforms 1979 Mary Woodward (0.180 FCI, $11.44M repairs, 3.90 EA, 1/5 acoustics).",
        "link": "reports/nov19_legal_bond_rhetoric_analysis.html",
        "internal_label": "Read Facility & Bond Audit →",
        "external_url": FCA_2024_PDF_URL,
        "external_label": "TTSD 2024 FCA PDF ↗",
    },
    "bond_34_342": {
        "title": "May 2025 Measure 34-342 ($421.3M GO Bond)",
        "source": "WashCo Elections Archive; ORS 287A.145; Closure Report p. 41",
        "summary": "Passed 52.79%. Explicitly names Mary Woodward ($25M scope; $24.15M unspent). ORS 287A.145 bars diverting bond money to operations, while ~$224.18M authorized debt remains unissued.",
        "link": "factcheck.html",
        "internal_label": "See Bond Check →",
        "external_url": "https://www.washingtoncountyor.gov/elections/elections-archive",
        "external_label": "WashCo Elections Archive ↗",
    },
    "nrhp_cabin": {
        "title": "Doriot-Rider Log House (NRHP #08000554) & WashCo R2108513",
        "source": "NPS NPGallery; OAR 660-023-0200(8); ORS 332.155(5)",
        "summary": "1994/2001 life estate expired in 2009. Oregon Goal 5 protects the 1925 cabin with a public hearing before demolition/relocation, while ORS 332.155(5) lets the Board close or lease the 2005 school.",
        "link": "reports/nov19_legal_bond_rhetoric_analysis.html",
        "internal_label": "Read Deed & Cabin Audit →",
        "external_url": "https://npgallery.nps.gov/AssetDetail/NRIS/08000554",
        "external_label": "NPS NRHP #08000554 ↗",
    },
    "tigard_cip_95089": {
        "title": "Tigard Bull Mountain Crosswalk (CIP 95089) & RT 2.0",
        "source": "Tigard City Council Nov. 10, 2026 Briefing; Valley Times Nov. 14, 2026",
        "summary": "Summer 2027 RRFB crosswalk at SW Bull Mountain & SW Foran Terrace serves 8,077–12,230 cars/day corridor traffic from River Terrace 2.0 & Kingston Terrace regardless of school closure.",
        "link": "factcheck.html",
        "internal_label": "See Crosswalk Check →",
        "external_url": "https://public.destinyhosted.com/agenda_publish.cfm?id=84427",
        "external_label": "Tigard Council Nov. 10 ↗",
    },
    "v3_options": {
        "title": "Options 0–5 Policy Engine (Exact Headcount Conservation)",
        "source": "TTSD Closure Report p. 8 & Independent Options 0–5 Model",
        "summary": "Option 1 (North of Beef Bend + Tualatin East of 99W) keeps all 11 open with 0.93 extra bus routes ($0.21M local) and 65.0% walk access (archived KT Growth Test: 0.73 routes, 65.3% walk); Option 1b keeps AR open while adding East TWI hubs; Option 2 captures $2.50M swing savings and reopens AR at 77.6%.",
        "link": "options.html",
        "internal_label": "Simulate Options →",
        "external_url": f"{CLOSURE_PDF_URL}#page=8",
        "external_label": "TTSD Capacity Table (p. 8) ↗",
    },
    "v3_2036": {
        "title": "2036-37 Long-Range West-Side Outlook (RT 2.0 + KT)",
        "source": "River Terrace 2.0 & Kingston Terrace Concept Plans vs. TTSD p. 54",
        "summary": "Phased River Terrace 2.0 (3,000–4,500 units) + Kingston Terrace (2,000–2,500) push West-Side K-5 to 1,521–2,001 by 2036-37 (-74 to -401 seats short without Alberta Rider).",
        "link": "forecast.html",
        "internal_label": "Inspect 2036 Outlook →",
        "external_url": f"{CLOSURE_PDF_URL}#page=54",
        "external_label": "TTSD 2036 Table (p. 54) ↗",
    },
}

SOURCE_DIRECTORY: Final[list[dict[str, str]]] = [
    {"category": "District Reports", "kind": "external", "title": "TTSD School Closure and Boundary Change Report (Nov. 5, 2026)", "ref": "62 pages · ClosureBoundaryReport11526.pdf", "url": CLOSURE_PDF_URL},
    {"category": "District Reports", "kind": "external", "title": "FLO Analytics Dec. 2025 Enrollment Forecast (2026–2036)", "ref": "SGRs (p. 4), RT 2.0 (p. 8), Pipeline (pp. 20–21)", "url": FLO_2025_PDF_URL},
    {"category": "District Reports", "kind": "external", "title": "TTSD 2024 Facility Condition Assessment (FCA)", "ref": "FCI, Priority I–IV costs, parcel 2S109AC02100", "url": FCA_2024_PDF_URL},
    {"category": "District Reports", "kind": "external", "title": "TTSD 2024 Educational Adequacy Report (EAR)", "ref": "Campus scoring tables & classroom matrix", "url": EAR_2024_PDF_URL},
    {"category": "District Reports", "kind": "external", "title": "TTSD 2024 Long-Range Facility Plan (LRFP)", "ref": "Main & portable capacities (6,425 / 6,825)", "url": LRFP_2024_PDF_URL},
    {"category": "Legal & Property", "kind": "external", "title": "Oregon Revised Statutes Ch. 327 (ORS 327.043 Walk Zones & 327.013 70% Grant)", "ref": "1.0-mi elementary busing threshold & 70% SSF grant", "url": "https://www.oregonlegislature.gov/bills_laws/ors/ors327.html"},
    {"category": "Legal & Property", "kind": "external", "title": "Doriot-Rider Log House National Register File (#08000554)", "ref": "NPS Asset Detail · 1994 sale & life-estate facts", "url": "https://npgallery.nps.gov/AssetDetail/NRIS/08000554"},
    {"category": "Legal & Property", "kind": "external", "title": "Oregon Historic Sites Database Record #647849", "ref": "SHPO summary · 0 Section 106 federal triggers", "url": "https://heritagedata.prd.state.or.us/historic/index.cfm?do=v.dsp_siteSummary&resultDisplay=647849"},
    {"category": "Legal & Property", "kind": "external", "title": "Washington County Assessment & Taxation Account R2108513", "ref": "Tax Lot 2S109AC02100 · 9.24 ac · $17.02M RMV", "url": "https://washcotax.co.washington.or.us/Property-Detail/PropertyQuickRefID/R2108513/PartyQuickRefID/O306033"},
    {"category": "Legal & Property", "kind": "external", "title": "TTSD Official History: Who is Alberta Rider?", "ref": "May 2001 sale & life estate (Jan. 7, 1913 – Aug. 12, 2009)", "url": "https://rider.ttsdschools.org/about-us/who-is-alberta-rider"},
    {"category": "Legal & Property", "kind": "external", "title": "Oregon Revised Statutes Ch. 332 (ORS 332.155 School Property)", "ref": "Board authority to close, lease, or convey property", "url": "https://www.oregonlegislature.gov/bills_laws/ors/ors332.html"},
    {"category": "Legal & Property", "kind": "external", "title": "Oregon Revised Statutes Ch. 287A (ORS 287A.145 GO Bonds)", "ref": "Anti-diversion rules on voter-approved bond proceeds", "url": "https://www.oregonlegislature.gov/bills_laws/ors/ors287A.html"},
    {"category": "City & Elections", "kind": "external", "title": "Tigard City Council Agenda (Nov. 10, 2026) & CIP 95089 Memo", "ref": "SW Bull Mountain Rd crosswalk & 8,077–12,230 ADT", "url": "https://public.destinyhosted.com/agenda_publish.cfm?id=84427"},
    {"category": "City & Elections", "kind": "external", "title": "Tigard River Terrace 2.0 Community Plan", "ref": "490.6 UGB acres · 3,000–4,500 future homes", "url": "https://www.tigard-or.gov/your-government/departments/community-development/planning/projects/river-terrace-2-0"},
    {"category": "City & Elections", "kind": "external", "title": "Washington County Elections Archive (May 20, 2025 Measure 34-342)", "ref": "10,599 Yes (52.79%) / 9,480 No ($421.3M bond)", "url": "https://www.washingtoncountyor.gov/elections/elections-archive"},
    {"category": "City & Elections", "kind": "external", "title": "Parent Petition: Save Alberta Rider from Permanent Closure", "ref": "Nov. 5–9 timeline & parent outreach", "url": "https://www.change.org/p/save-alberta-rider-from-permanent-closure"},
    {"category": "Audit Reports", "kind": "internal", "title": "Executive Briefing Memo: Options 0–5 Evaluation", "ref": "Board policy brief & recommendations", "url": "reports/01_executive_briefing_memo.html"},
    {"category": "Audit Reports", "kind": "internal", "title": "Boundaries, ORS 327.043 Walk Zones & Busing Audit (v4)", "ref": "8 digitized shifts, 1,696 streets & ORS 327.013 net busing", "url": "reports/v4_boundaries_and_transportation.html"},
    {"category": "Audit Reports", "kind": "internal", "title": "Nov. 19 Legal, Bond, Crosswalk & Rhetoric Audit", "ref": "Full public-record verification & 9-claim matrix", "url": "reports/nov19_legal_bond_rhetoric_analysis.html"},
    {"category": "Audit Reports", "kind": "internal", "title": "Nov. 19 1-Page Board Q&A Summary", "ref": "Side-by-side asset table & 6 board questions", "url": "reports/nov19_board_qa_one_pager.html"},
    {"category": "Audit Reports", "kind": "internal", "title": "Housing, GIS & Neighborhood Turnover Report (v2)", "ref": "31,375 parcels, King City 55+ split & Deer Creek stress-test", "url": "reports/v2_housing_gis_report.html"},
    {"category": "Audit Reports", "kind": "internal", "title": "Enrollment Audit & Baseline Forecast Report (v1)", "ref": "17 ODE workbooks, 11 PSU/FLO vintages, backtest & 20-claim check", "url": "reports/v1_audit_and_baseline.html"},
]

SPANISH_SUMMARY: Final[dict[str, Any]] = {
    "title": "Resumen en Español — Auditoría Escolar de TTSD K–5",
    "subtitle": "Información clara e independiente basada en datos públicos antes de la votación de principios de 2027",
    "shared_ground": "Es cierto que la matrícula de primaria K–5 en el distrito TTSD bajó un 16.1% desde 2019 (de 5,478 a 4,595 en 2025-26, y 4,338 preliminar en nov. 2026) y que dejar los límites iguales dejaría a Alberta Rider al 51% en 2031-32.",
    "core_problem": "Sin embargo, cerrar permanentemente Alberta Rider (2005) en 2028-29 bajo la Opción 0 empujaría a Deer Creek al 102.7% en 2031-32 por 1,577 viviendas activas en Kingston Terrace, dejaría un déficit de 74 a 401 asientos en el oeste en 2036-37, reduciría el acceso caminable <=1.0 milla del 66.1% al 47.8% (-785 estudiantes) y sumaría $18.68M en transporte bruto ($5.60M locales), dejando solo +$1.84M locales netos (-$11.24M brutos).",
    "recommendations": [
        {
            "badge": "Recomendación #1 · Opción 1",
            "title": "Mantener las 11 escuelas abiertas (Norte de Beef Bend + Tualatin al este de 99W)",
            "detail": "Mueve 49 calles al norte de Beef Bend Rd hacia Alberta Rider (66.0%) y el área de Tualatin al este de la autopista 99W hacia Tualatin ES (75.5%)—sin convertir escuelas en exclusivas de TWI. Deja SW 130th Ter y Kingston Terrace en Deer Creek (56.6% en 2031–32; 76.3% en 2036–37), preserva el 65.0% caminable y añade <1 ruta ($0.21M locales en 10 años).",
        },
        {
            "badge": "Si Se Pausa · Opción 5A",
            "title": "Aplazar el voto hasta publicar el modelo de 3,953 y verificar 2026–28",
            "detail": "La Opción 5A exige publicar primero el pronóstico de 3,953 estudiantes y verificar la construcción real en Kingston Terrace, para luego aplicar los límites de la Opción 1 sin cerrar ninguna escuela.",
        },
        {
            "badge": "Si Se Usa Durante Obras · Opción 2",
            "title": "Uso temporal 2 años (2028–30) para Durham y Bridgeport y reapertura",
            "detail": "La Opción 2 captura $2.50M de ahorro en aulas portátiles durante las obras de Durham y Bridgeport (neto de $1.33M brutos / $0.40M locales en autobuses temporales) y reabre Alberta Rider en 2030-31.",
        },
    ],
    "twi_note": "Impacto en programas de Doble Inmersión (TWI — Bridgeport y Metzger): En la propuesta Opción 0 (cascada B2), Bridgeport y Metzger se vuelven escuelas exclusivas de TWI y eliminan el acceso caminable local a escuelas en inglés para 2,439 lotes residenciales (#1 Metzger y #7/#8 Bridgeport), además de caer en 2034-35 bajo supuestos no publicados de 'retención del 88% y 90%'.",
    "key_facts": [
        "La mitad (49.8%) de la caída de Alberta Rider provino de abrir Art Rutkin en 2023; la retención de familias inscritas supera el 100% (GPR 1.005).",
        "Alberta Rider (290 estudiantes) atiende a 5 niños MÁS que Mary Woodward (285), aunque aparece como 58% vs. 63% por un reajuste de capacidad.",
        "Bajo ORS 327.013 (70% reembolso estatal / 30% local), el transporte adicional consume 75% de los supuestos ahorros locales de la Opción 0 (+$7.44M -> +$1.84M locales; -$11.24M brutos para contribuyentes).",
    ],
    "cta": "Busque su calle en el Mapa Interactivo, compare los escenarios con costos de transporte o copie las 8 preguntas técnicas antes de la votación de principios de 2027.",
}

QUESTION_EXTERNAL_LINKS: Final[dict[str, dict[str, str]]] = {
    "1": {"url": f"{CLOSURE_PDF_URL}#page=54", "label": "TTSD Closure Report (pp. 35, 54) ↗"},
    "2": {"url": f"{CLOSURE_PDF_URL}#page=5", "label": "TTSD Closure Report (p. 5) ↗"},
    "3": {"url": f"{FLO_2025_PDF_URL}#page=20", "label": "FLO Dec. 2025 Pipeline (p. 20) ↗"},
    "4": {"url": f"{CLOSURE_PDF_URL}#page=8", "label": "TTSD Closure Report (pp. 7–8) ↗"},
    "5": {"url": f"{CLOSURE_PDF_URL}#page=54", "label": "TTSD Closure Report (p. 54) ↗"},
    "6": {"url": f"{CLOSURE_PDF_URL}#page=23", "label": "TTSD Closure Report (p. 23) ↗"},
    "7": {"url": f"{CLOSURE_PDF_URL}#page=40", "label": "TTSD Closure Report (p. 40) ↗"},
    "8": {"url": f"{CLOSURE_PDF_URL}#page=50", "label": "TTSD Closure Report (p. 50) ↗"},
}

SCRIPTS_FALLBACK: Final[dict[str, Any]] = {
    "three_min": {
        "title": "3-Minute Public Testimony Script",
        "word_count": 423,
        "duration_sec": 180,
        "delivery_note": "Paced for ~140 WPM with natural pauses between the three numbered points.",
        "paragraphs": [
            "Good evening Chair, Superintendent, and members of the Board. Thank you for the hard work you are putting into Tigard-Tualatin's budget and facility planning.",
            "We all agree districtwide elementary enrollment has dropped since 2019, and that standing still leaves seats unevenly distributed. Tonight, I want to share three verified facts from our independent audit of ODE enrollment, Washington County taxlots, and FLO Analytics' housing pipeline that show why permanently closing Alberta Rider in 2028-29 solves yesterday's problem while creating a costly capacity crisis just three years later.",
            "First, Alberta Rider's decline is not families leaving the school. Nearly half of its post-2019 drop came from opening Art Rutkin in 2023. Since that split, continuing student retention at Alberta Rider has stayed above 100 percent, with 92.5 percent resident capture. Nor is housing turnover frozen: Alberta Rider actually ranks number one in the district for 5-year existing-home resales at 23.5 percent—because one-third of its zone sits in King City 55-plus communities, while Bull Mountain's 1990s-2000s homes are only now turning over.",
            "Second, the growth TTSD says is 'five-plus years away' is already under construction right next door in Deer Creek. FLO's 2025-26 pipeline lists 1,577 active units in Deer Creek, including 1,186 units under construction at Kingston Terrace Town Center. Even after subtracting historical baseline building to avoid double-counting, Deer Creek adds 177 net new K-5 students by 2031-32. Under Option 0, closing Alberta Rider pushes Deer Creek to 102.7 percent capacity by 2031-32—and up to 111 percent under faster absorption—forcing portables or another boundary upheaval within four years. By 2036-37, as River Terrace 2.0 and Kingston Terrace build out, closing Alberta Rider leaves the West Side 74 to 401 seats short of capacity, before 4,200 remaining concept homes are even built.",
            "Third, there are far better options that protect taxpayers and students alike. Keeping all 11 schools open under Option 1—moving close-in homes north of Beef Bend Road to Alberta Rider and Tualatin homes east of Highway 99W to Tualatin Elementary, while leaving SW 130th Terrace and all 1,577 Kingston Terrace homes in Deer Creek—balances all three schools between 57 and 76 percent through 2036–37, preserves 65.0 percent walk-zone access, adds less than one extra bus route, and skips costly Dual-Language-only hub busing. Or, if the Board needs the $2.5 million swing-site portable savings for Durham and Bridgeport, Option 2 uses Alberta Rider as temporary swing space for two years, retains ownership of our 2005 building worth $50 million-plus to replace, and reopens it in 2030-31.",
            "Before voting in early 2027, please release the unpublished 3,953-student forecast and parcel maps, and choose Option 1, Option 5A, or Option 2 over irreversible closure. Thank you.",
        ],
    },
    "one_min": {
        "title": "Rapid 1-Minute Version",
        "word_count": 144,
        "duration_sec": 60,
        "delivery_note": "Designed for 60-second time limits while preserving core capacity, financial, and solution numbers.",
        "paragraphs": [
            "Good evening Board members. Using ODE data, 31,000 county taxlots, and FLO's own 2025-26 housing pipeline, our independent audit found a critical flaw in closing Alberta Rider permanently. FLO tracks 1,577 active units in neighboring Deer Creek—including 1,186 under construction at Kingston Terrace Town Center. Under Option 0, Deer Creek reaches 102.7 percent capacity by 2031-32, and closing Alberta Rider leaves the West Side 74 to 401 seats short by 2036-37 as River Terrace 2.0 builds out. Meanwhile, closing a 2005 school worth $50 million-plus nets only $7.4 million over 10 years after excluding staffing that follows students. You have better choices: Option 1 keeps all 11 schools open by moving homes north of Beef Bend Road to Alberta Rider and Tualatin east of Highway 99W to Tualatin Elementary (preserving 65 percent walking with under one extra bus route), and Option 2 captures the $2.5 million Durham/Bridgeport swing savings while reopening Alberta Rider in 2030-31. Please release the unpublished forecast and protect our 2005 west-side school. Thank you.",
        ],
    },
    "qa_rebuttals": [
        {
            "num": "Q1",
            "question": "Alberta Rider is only at 58% (290 students) — how can we justify keeping a half-empty building open?",
            "answer": "Alberta Rider (290 students) actually serves 5 MORE students than Mary Woodward (285). Woodward only prints fuller (63% vs. 58%) because the closure report sets Woodward's capacity at 450 seats vs. Alberta Rider's 500 (both lowered by 75 seats from the district's 2024 facilities plan). Leaving today's boundaries untouched would keep Alberta Rider around 51% full by 2031–32—but Option 1 (North of Beef Bend + Tualatin East of 99W) solves that without closing a school: it moves 49 close-in streets north of SW Beef Bend Road (618 homes, ~75 kids) to Alberta Rider (lifting it to 66.0%) and 41 Tualatin streets east of Hwy 99W (458 homes, ~118 kids, 0 lost walk zones—a shift the district's own plan already draws) to Tualatin ES (75.5%), keeping SW 130th Terrace and all 1,577 Kingston Terrace homes in Deer Creek (56.6% in 2031–32; 76.3% in 2036–37), holding 65.0% walking, and adding under 1 extra bus route ($0.21M local over 10 years).",
        },
        {
            "num": "Q2",
            "question": "Don't schools below 400 students force split-grade classrooms and fewer specialists?",
            "answer": "Not here. Across all 11 schools by 2031–32, zero grade levels fall below 38 students under any option (roughly 2 classrooms per grade). Keeping all 11 schools open under Option 1 averages 21.3 students per single-grade classroom (201 classrooms districtwide vs. 198 averaging 21.6 under the district's closure plan), while avoiding the district plan's overcrowding (+3 classrooms over capacity at Deer Creek, plus overflow at Byrom).",
        },
        {
            "num": "Q3",
            "question": "Doesn't closing Alberta Rider save ~$1.095M every year plus $2.5M in swing portables?",
            "answer": "Not once teacher pay and added buses are counted. The district's $1,094,975/year headline (Closure Report p. 40) includes $374,000/year (34.2%) in classroom staffing pay that moves with students to their new schools. True fixed building savings are $720,975/year, paused during the two 2028–30 swing construction years. Even counting $2.5M in avoided construction portables, closing Alberta Rider nets +$7.44M over 10 years before buses—but adding ~20.3 permanent bus routes plus 2-year construction shuttles drains $18.68M in total tax dollars ($5.60M local). That leaves only +$1.84M locally and a net -$11.24M total taxpayer loss—before even risking a $78M–$107M+ replacement school ($115M–$145M+ with bond interest).",
        },
        {
            "num": "Q4",
            "question": "Why not close older 1979 Mary Woodward instead and skip its $25M bond remodel?",
            "answer": "Even though 1979 Mary Woodward (285 students) is older and carries a larger repair backlog ($11.44M vs. Alberta Rider's $7.33M) and slightly fewer students than 2005 Alberta Rider (290 students), closing Woodward would split two more middle-school feeder paths and strand $25M explicitly promised to voters on the May 2025 bond ballot—turning into an estimated -$18.51M pre-bus / -$19.26M local 10-year loss. Keeping all 11 schools open under Option 1 honors the May 2025 bond commitment while protecting both campuses.",
        },
        {
            "num": "Q5",
            "question": "The district's page 54 table projects Deer Creek at only 456 students (87%) in 2036–37—why does your model show 102.7% by 2031–32?",
            "answer": "Page 54 relies on an unpublished forecast update that drops 2028–29 elementary enrollment down to 3,953 students—323 below FLO Analytics' own published December 2025 middle forecast (4,276) and 215 below FLO's low forecast (4,168). Meanwhile, FLO's own 2025–26 housing pipeline counts 1,577 active new homes in Deer Creek (1,186 under construction at Kingston Terrace Town Center plus 366 approved houses). Even after subtracting Deer Creek's historical 9.5 homes/year building pace so nothing is counted twice, new homes add 177 extra elementary students by 2031–32—pushing Deer Creek to 102.7% full if Alberta Rider closes.",
        },
        {
            "num": "Q6",
            "question": "Won't families aging in place in Bull Mountain keep shrinking Alberta Rider anyway?",
            "answer": "Two public records show families are not leaving and homes are not frozen: once children enroll at Alberta Rider, virtually 100% stay from grade to grade (with 92.5% neighborhood capture, above the 90.2% district average), and the zone ranks #1 out of all 11 schools in 5-year home resales (23.5%). Smaller kindergarten classes reflect nearby 55+ retirement communities in King City (~36% of single-family homes, ~0 elementary kids) plus 1990s–2000s Bull Mountain homes turning over more gradually at ~$760k median prices. Pulling adjacent close-in homes north of Beef Bend into Alberta Rider (Option 1) lifts enrollment to 66% without closing a school.",
        },
        {
            "num": "Q7",
            "question": "Can't TTSD close Alberta Rider 50/50 and just keep Deer Creek's 3 portables?",
            "answer": "Testing a 50/50 closure split while keeping portables at Deer Creek still fails stress tests: paired with the district's east-side boundary changes, it pushes Art Rutkin to 91.2% (and over 98%–102% under faster homebuilding), leaves Deer Creek near 95% of permanent classrooms, adds $18.87M in 10-year busing ($5.66M local), and still sacrifices a 2005 campus worth $50M+ to replace before River Terrace 2.0 arrives. Skipping the east-side shifts still pushes Deer Creek to 102.9% even with portables.",
        },
        {
            "num": "Q8",
            "question": "What if Kingston Terrace stalls or builds mostly low-yield apartments?",
            "answer": "Our forecast already uses FLO Analytics' own conservative student-per-home rates—just 0.03 elementary kids per market-rate apartment vs. 0.18 per detached house and 0.36 per 2+ bedroom affordable apartment—and paces approved permits at only 12.2% per year. Even if homebuilding slows by 25%, closing Alberta Rider still pushes Deer Creek to 100.5% capacity. If the Board wants real-world proof first, Option 5A pauses any closure until 2026–28 state enrollment counts and actual Kingston Terrace home completions confirm growth.",
        },
        {
            "num": "Q9",
            "question": "Why consider Option 2 (2-Year Construction Swing + Reopen) vs. Option 5A (Pause & Verify)?",
            "answer": "If TTSD wants to capture $2.5M by avoiding temporary portables while rebuilding Durham (2028–29) and Bridgeport (2029–30)—note 2 years of construction shuttles still cost $1.33M total ($0.40M local)—Option 2 hosts those two schools at Alberta Rider temporarily, keeps District ownership of the 2005 building, and reopens it in 2030–31. Option 5A avoids closing or moving anyone until official 2026–28 state student counts and Kingston Terrace home completions are verified—and then applies Option 1 boundary lines.",
        },
        {
            "num": "Q10",
            "question": "Does Alberta Rider's original land sale or historic log cabin legally prevent closing the school?",
            "answer": "Public records show Alberta Rider's 1994 and May 2001 land sales included a lifetime right for her to live in her 1925 cabin until her death (Aug. 12, 2009), which has expired. The Doriot-Rider Log House (National Register landmark on the consolidated campus parcel) is protected under Oregon land-use rules requiring a public hearing before demolishing or moving the cabin—but does not block decisions on the separate 2005 school building. Still, TTSD should retrieve and publish the offline 1994/2001 deeds before any vote.",
        },
        {
            "num": "Q11",
            "question": "How long did it take to build Art Rutkin, and what would a replacement school cost in 2036?",
            "answer": "Art Rutkin Elementary (75,000–80,000 sq ft on ~10 acres) took nearly 7 years from voter bond approval in November 2016 ($291.3M bond) to May 13, 2021 groundbreaking and Fall 2023 opening (~2 years of construction), costing ~$38M–$41.6M to build plus ~$1.8M startup ($50.0M all-in replacement benchmark in our model, matching peer builds like Hillsboro Tamarack at $41.1M and Lake Oswego Forest Hills at $38.8M base bid). At 3.5%–6.0%/yr compound construction inflation, rebuilding lost capacity in 2036 projects to $78.2M–$106.6M from a 2023 $50M base ($70.5M–$89.5M from a 2026 $50M base)—before buying ~10 acres of land or paying 20+ years of bond interest ($115M–$145M+ total taxpayer cost)—and would require passing another voter bond around 2030–2032, just 2–4 years after closing Alberta Rider.",
        },
        {
            "num": "Q12",
            "question": "What is the added busing cost across the main choices?",
            "answer": "Under Oregon's school bus formula (70% state / 30% local property tax—though taxpayers fund all 100% across state and local taxes—at 50 riders per bus and $95,000/route per year), 10-year added busing varies sharply: Do Nothing adds $0. The District Proposal (Option 0) adds ~20.3 permanent routes plus 2-year construction shuttles = $18.68M total ($5.60M local), turning closure into a -$11.24M total taxpayer loss (+$1.84M local). Option 1 (North of Beef Bend + Tualatin East of 99W) and Pause Plan Option 5A keep Metzger and Bridgeport as walkable neighborhood schools and add under 1 extra route = $0.71M total ($0.21M local). Option 2 (2-Year Swing + Reopen) runs $15.46M total ($4.64M local) if paired with Dual-Language shuttles. Extra stress tests—including a 50/50 split ($18.87M total with east shifts; $5.91M without), closing Mary Woodward ($2.50M), or delayed closure ($13.49M)—can be compared in the Interactive Scenario Lab.",
        },
        {
            "num": "Q13",
            "question": "Are homeowners aging out in Alberta Rider, and why aren't younger families moving into resold homes?",
            "answer": "County parcel and 2024 Census data reveal two separate housing markets inside Alberta Rider: (1) King City 55+ (707 single-family homes at $406,250 + 214 condos, 36.3% of Alberta Rider single-family stock) turns over rapidly (29.84% 5-year single-family resales; 38.79% condos), but block groups are 76%–91% age 65+ with 0% households with children under 18—meaning older owners sell mostly to other retirees. (2) Bull Mountain (1,240 single-family homes, 63.86% built 1990–2009) had original 1990s/2000s families age out (strongly tracking Kindergarten declines). Those homes ARE reselling (19.84% over 5 years, matching the 19.89% district average), but at a $760,000 median sale price (vs. $585k Deer Creek / $550k Metzger), fewer entry-level families with young Kindergarteners can buy in. Public taxlot and Census records do not publish individual homebuyers' ages at closing.",
        },
        {
            "num": "Q14",
            "question": "What would happen if Alberta Rider closes and 47-year-old Mary Woodward gets the $25M remodel—what hidden issues (lead pipes, asbestos, HVAC) remain unknown?",
            "answer": "Closing healthy 2005 Alberta Rider while sinking $25M ($24.15M unspent; ~$87,719 per current student) into 47-year-old 1979 Mary Woodward carries real construction and backup-space risks. What TTSD's 2024 building reports already confirm at Woodward: an $11.44M repair backlog (including $1.05M in urgent safety repairs vs. $279k at Alberta Rider), obsolete ~40-year-old electrical switchboards from long-defunct makers, $2.42M in mechanical/HVAC needs plus an un-air-conditioned gym and cafeteria, non-operable classroom windows (2/5 temperature score), open-plan classroom partitions (1/5 sound rating vs. 5/5 at Alberta Rider), $2.42M in outer-shell/window repairs, and 4 aging portables (0 at Alberta Rider). What still remains unknown before opening 1979 walls: (1) Behind-wall plumbing & lead solder—state water testing checks outlets/faucets rather than aging 1979 supply pipes sealed inside walls (and Woodward's recent water report PDF was not among our collected site files); (2) Concealed asbestos—federal asbestos plans only log known accessible areas, whereas pre-1980 pipe insulation, floor mastic, and ceiling plenums are often uncovered only once demolition starts; and (3) Full HVAC, seismic & code escalation—since no final contractor bid or itemized scope has been released, hidden mechanical, electrical, or hazmat surprises could overrun $25M or force scope cuts leaving portables or window issues unresolved. If delays or closures occur mid-remodel, having already closed Alberta Rider—while Deer Creek climbs toward 102.7% capacity—leaves the west side with no clean backup campus.",
        },
        {
            "num": "Q15",
            "question": "What are the bus ride times to and from school—and mental health impacts—for displaced Alberta Rider students?",
            "answer": "Under Option 0, 154 counted K–3 students (and ~255 projected 2031 baseline K–5 across Shifts #3 and #4) leave Alberta Rider (where 85.7% live within a <=1.0 mi walk). In Shift #3 (AR -> Art Rutkin, 622 lots), average one-way road distance nearly triples from 0.61 miles to 1.62 miles, stripping walk-zone status from 490 of 622 lots; in Shift #4 (AR -> Deer Creek, 621 family-eligible lots), distance grows from 0.54 miles to 0.86 miles, cutting 215 walk-zone lots. While exact bus stop loops are unpublished, a 1.6-to-2.5+ mile multi-stop suburban bus route typically takes ~15–30 minutes each way (30–60 minutes round-trip) vs. a short walk (and Metzger/Bridgeport shifts reach 2.04–2.34 mi). Education and child-health research links longer morning bus rides to lost elementary sleep and higher morning stress, which—paired with a forced closure splitting neighborhood friends across two schools—raises transition anxiety and transfer attrition risk.",
        },
        {
            "num": "Q16",
            "question": "How does our tax money pay for schools, and how much of our property tax bill goes to Tigard-Tualatin schools?",
            "answer": "Tigard-Tualatin schools run on about $178 million to $180 million a year in General Fund money, paid for through a mix of state income taxes and local property taxes. Under Oregon's State School Fund formula, districts receive roughly $11,407 to $11,431 per weighted student. Local property taxes supply about $70.5 million toward that formula through the district's permanent operating rate of $4.9892 per $1,000 of Assessed Value (which grows at most 3% per year under Oregon law, separate from market sale price), and the state fills in the rest. On top of that base rate, local voters pay two extra school lines on their property tax bill: (1) a voter-approved $1.00 per $1,000 Local Option Levy (renewed for 2025–2026 through 2029–2030, raising $12.6 million growing to $14.2 million a year to fund about 100 classroom teaching jobs—though Oregon's Measure 5 limits total non-bond school taxes to $5.00 per $1,000 of Real Market Value), and (2) voter-approved school construction bonds outside that cap, including the $421.3 million bond (Measure 34-342, passed May 2025 at +$0.99 per $1,000 estimated increase). Because typical combined Tigard property tax bills range around $17.00 to $18.72 per $1,000 across city, county, fire, and special districts, school taxes make up roughly one-third to over 40% of a homeowner's bill. At the district median Assessed Value of $354,110 ($417,010 in Alberta Rider), just the $5.9892 permanent and local-option rates cost $2,121 a year ($2,498 in Alberta Rider) before adding school bond payments. Remember too that Oregon's 70% State School Fund bus reimbursement does not make added buses free—taxpayers fund all 100% of the $18.68 million ten-year closure busing cost across state and local taxes.",
        },
        {
            "num": "Q17",
            "question": "How would closing a neighborhood elementary school affect nearby property values and homeowners?",
            "answer": "Housing and urban planning studies across the United States consistently find that walkable neighborhood elementary schools raise nearby home values—and closing one removes that neighborhood benefit while sending a negative signal to homebuyers. Academic studies of elementary school closures document average nearby property value drops ranging from about 6.8% to 10%–13% when families lose close neighborhood school access or face a vacant, un-repurposed school building. Locally, our 31,375-parcel taxlot audit shows homeowners in Alberta Rider already pay on strong property bases ($638,860 median Real Market Value and $417,010 median Assessed Value; $760,000 median 2022–2025 sale price in family-eligible Bull Mountain), and led all eleven schools in five-year home resales (457 single-family homes sold, or 23.47%). Under the district's closure plan, Bull Mountain's 622 homes shifted to Art Rutkin Elementary see average road travel nearly triple from 0.61 miles to 1.62 miles—taking one-mile walk access away from 490 of those 622 homes. In addition, permanently giving up a 2005 school worth $50 million+ to replace today right next to 1,577 active new Deer Creek homes exposes homeowners' future property tax bills to a $78 million to $107 million replacement bond by 2036 ($115 million to $145 million+ with 20+ years of bond interest).",
        },
        {
            "num": "Q18",
            "question": "More than 7 in 10 households do not have kids in school—why should empty-nesters, retirees, and the wider community care?",
            "answer": "According to 2024 United States Census data, 71.6% of all Tigard-Tualatin households do not have children under age 18 at home (and 81.6% in Alberta Rider's boundary, where 47.25% of householders are 65 or older)—yet every property owner and renter pays school taxes every year. All taxpayers have three clear reasons to care before the early 2027 Board vote: (1) Avoiding higher net taxpayer costs—adding 20+ permanent bus routes and construction shuttles drains $18.68 million in total public tax money over ten years ($5.60 million local plus $13.08 million state), turning the closure plan into a -$11.24 million net taxpayer loss; (2) Protecting prior taxpayer investments—voters just passed the $421.3 million Measure 34-342 construction bond in May 2025 by only 1,119 votes (52.79% Yes), and closing a newer 2005 campus right before River Terrace 2.0 and Kingston Terrace finish building out risks asking taxpayers to pay for another $115 million to $145 million+ replacement bond in the 2030s; and (3) Protecting neighborhood stability and future school levies—keeping all eleven schools open through simple boundary balancing (Option 1, which balances Alberta Rider, Deer Creek, and Tualatin at 57% to 76% with less than one extra bus route) or a temporary two-year swing resolution protects home values and sustains voter support when the district asks taxpayers to renew the $12.6 million-to-$14.2 million-a-year Local Option Levy.",
        },
    ],
}


def _clean_num(val: Any, decimals: int | None = 2) -> int | float | None:
    """Convert numeric scalars to finite JSON-safe ints/floats."""
    if val is None or pd.isna(val):
        return None
    if isinstance(val, bool):
        return bool(val)
    fval = float(val)
    if not math.isfinite(fval):
        return None
    if decimals == 0:
        return int(round(fval))
    return round(fval, decimals) if decimals is not None else fval


def _projection_context(
    processed_dir: Path,
    width: float = 760.0,
    height: float = 520.0,
    pad: float = 24.0,
) -> dict[str, Any]:
    """Compute unified EPSG:2913 -> 760x520 SVG projection matching dashboard_v3.py."""
    gdf = gpd.read_file(processed_dir / "attendance_boundaries_2026_27.geojson").to_crs("EPSG:2913")
    minx, miny, maxx, maxy = gdf.total_bounds
    scale = min((width - 2.0 * pad) / (maxx - minx), (height - 2.0 * pad) / (maxy - miny))
    x_off = (width - (maxx - minx) * scale) / 2.0
    y_off = (height - (maxy - miny) * scale) / 2.0

    def proj(x: float, y: float) -> tuple[float, float]:
        sx = x_off + (x - minx) * scale
        sy = height - (y_off + (y - miny) * scale)
        return round(sx, 1), round(sy, 1)

    def geom_to_svg_path(geom: Any) -> str:
        if geom is None or geom.is_empty:
            return ""
        parts: list[str] = []
        polys = [geom] if geom.geom_type == "Polygon" else list(geom.geoms)
        for poly in polys:
            if poly.geom_type != "Polygon":
                continue
            for ring in (poly.exterior, *poly.interiors):
                coords = list(ring.coords)
                if len(coords) < 3:
                    continue
                pts = [proj(float(x), float(y)) for x, y in coords[:-1]]
                cmd = f"M{pts[0][0]},{pts[0][1]}" + "".join(f"L{x},{y}" for x, y in pts[1:]) + "Z"
                parts.append(cmd)
        return "".join(parts)

    walk_circle_svg_r = round((5280.0 / 1.28) * scale, 1)
    return {
        "width": width,
        "height": height,
        "pad": pad,
        "scale": scale,
        "walk_circle_svg_r": walk_circle_svg_r,
        "proj": proj,
        "geom_to_svg_path": geom_to_svg_path,
    }


def _project_geom_with_label(
    geom: Any,
    tolerance_ft: float,
    proj: Any,
    geom_to_svg_path: Any,
) -> tuple[str, float, float]:
    """Simplify polygonal geometry cleanly and return (svg_path, label_x, label_y)."""
    if geom is None or geom.is_empty:
        return "", 0.0, 0.0
    if geom.geom_type == "Point":
        lx, ly = proj(float(geom.x), float(geom.y))
        return "", lx, ly
    simp = geom.simplify(tolerance_ft, preserve_topology=True)
    if simp.geom_type == "Polygon":
        main_poly = simp
    elif hasattr(simp, "geoms"):
        poly_parts = [g for g in simp.geoms if g.geom_type == "Polygon"]
        main_poly = max(poly_parts, key=lambda g: g.area) if poly_parts else simp
    else:
        main_poly = simp
    rep = main_poly.representative_point()
    lx, ly = proj(float(rep.x), float(rep.y))
    return geom_to_svg_path(simp), lx, ly


def _build_unified_svg_layers(
    processed_dir: Path,
    raw_dir: Path,
) -> dict[str, Any]:
    """Project NCES school pins, 1.0-mi walk radius, 8 Option 0 shifts, and Option 0/1 polygons."""
    ctx = _projection_context(processed_dir)
    proj = ctx["proj"]
    geom_to_svg_path = ctx["geom_to_svg_path"]

    # 1. NCES elementary school pins in 760x520 SVG space
    nces_coords = load_nces_elementary_coords_2913(raw_dir / "gis_housing" / "nces_ttsd_schools.geojson")
    school_pins: dict[str, dict[str, float]] = {}
    for canon, (x, y) in nces_coords.items():
        px, py = proj(x, y)
        school_pins[canon] = {"pin_x": px, "pin_y": py}

    # 2. Option 0 8 shift polygons (#1,#2,#3,#4,#6,#7,#8,#9) + v4 shift metrics
    shifts_gdf = gpd.read_file(processed_dir / "proposed_shift_polygons_2028_29.geojson").to_crs("EPSG:2913")
    ps_df = pd.read_csv(processed_dir / "v4_proposed_shifts_summary.csv").set_index("shift_change_num")
    pt_df = pd.read_csv(processed_dir / "v4_per_shift_transport.csv").set_index("shift_change_num")

    shifts_out: list[dict[str, Any]] = []
    for _, row in shifts_gdf.sort_values("shift_change_num").iterrows():
        snum = int(row["shift_change_num"])
        svg_path, lx, ly = _project_geom_with_label(row.geometry, 55.0, proj, geom_to_svg_path)
        ps_r = ps_df.loc[snum]
        pt_r = pt_df.loc[snum]
        shifts_out.append(
            {
                "shift_num": snum,
                "map_ref": str(row["map_ref"]),
                "sending_school": str(row["sending_school"]),
                "receiving_school": str(row["receiving_school"]),
                "reported_movers_k3": int(row["reported_movers_k3"]),
                "color": SHIFT_COLORS.get(snum, "#2563EB"),
                "svg_path": svg_path,
                "label_x": lx,
                "label_y": ly,
                "area_sq_km": _clean_num(ps_r.get("area_sq_km"), 2),
                "area_sq_mi": _clean_num(ps_r.get("area_sq_mi"), 2),
                "n_res_parcels": int(ps_r["n_res_parcels"]),
                "n_king_city_55_plus": int(ps_r["n_king_city_55_plus"]),
                "n_family_eligible_res": int(ps_r["n_family_eligible_res"]),
                "dhc_2020_age_0_9": _clean_num(ps_r.get("dhc_2020_age_0_9"), 1),
                "median_sale_price_2022_25": _clean_num(ps_r.get("median_sale_price_2022_25"), 0),
                "top_streets": str(ps_r.get("top_streets", "")),
                "neighborhood_desc": str(ps_r.get("geographic_neighborhood_description", "")),
                "mean_current_road_mi": _clean_num(pt_r.get("mean_current_road_mi"), 2),
                "mean_option0_road_mi": _clean_num(pt_r.get("mean_option0_road_mi"), 2),
                "mean_delta_road_mi": _clean_num(pt_r.get("mean_delta_road_mi"), 2),
                "parcels_walk_zone_current": int(pt_r["parcels_walk_zone_current"]),
                "parcels_walk_zone_option0": int(pt_r["parcels_walk_zone_option0"]),
                "parcels_losing_walk_zone": int(pt_r["parcels_losing_walk_zone"]),
                "parcels_gaining_walk_zone": int(pt_r["parcels_gaining_walk_zone"]),
                "net_walk_zone_parcels_delta": int(pt_r["net_walk_zone_parcels_delta"]),
                "weighted_students_losing_walk_zone": _clean_num(pt_r.get("weighted_students_losing_walk_zone"), 1),
                "english_strand_share_moved": _clean_num(pt_r.get("english_strand_share_moved"), 3),
                "weighted_english_movers_losing_walk_zone": _clean_num(
                    pt_r.get("weighted_english_movers_losing_walk_zone"), 1
                ),
            }
        )

    # 3. Option 1 West Redraw polygons
    opt1_gdf = gpd.read_file(processed_dir / "proposed_boundaries_option1_west_redraw.geojson").to_crs("EPSG:2913")
    opt1_out: list[dict[str, Any]] = []
    for _, row in opt1_gdf.iterrows():
        svg_path, lx, ly = _project_geom_with_label(row.geometry, 65.0, proj, geom_to_svg_path)
        opt1_out.append(
            {
                "name": str(row["canonical_school_name"]),
                "boundary_modified": bool(row["boundary_modified"]),
                "redraw_notes": str(row["redraw_notes"]),
                "area_sq_km": _clean_num(row.get("area_sq_km"), 2),
                "area_sq_mi": _clean_num(row.get("area_sq_mi"), 2),
                "svg_path": svg_path,
                "label_x": lx,
                "label_y": ly,
            }
        )

    # 4. Option 0 2028-29 boundaries (8 geographic + 2 TWI-only)
    opt0_gdf = gpd.read_file(processed_dir / "proposed_boundaries_option0_2028_29.geojson").to_crs("EPSG:2913")
    opt0_out: list[dict[str, Any]] = []
    for _, row in opt0_gdf.iterrows():
        svg_path, lx, ly = _project_geom_with_label(row.geometry, 65.0, proj, geom_to_svg_path)
        opt0_out.append(
            {
                "name": str(row["canonical_school_name"]),
                "zone_role": str(row["zone_role"]),
                "twi_only_districtwide": bool(row["twi_only_districtwide"]),
                "is_geographic_partition": bool(row["is_geographic_partition"]),
                "absorbed_or_shifted_zones": str(row.get("absorbed_or_shifted_zones", "")),
                "svg_path": svg_path,
                "label_x": lx,
                "label_y": ly,
            }
        )

    # 5. Georef QC summary
    qc = json.loads((processed_dir / "proposed_boundary_georef_qc.json").read_text(encoding="utf-8"))
    georef_views = {}
    for v_name, v_obj in qc.get("views", {}).items():
        georef_views[v_name] = {
            "n_gcps": len(v_obj.get("gcps", [])),
            "rmse_m": _clean_num(v_obj.get("rmse_m"), 2),
            "max_residual_m": _clean_num(v_obj.get("max_residual_m"), 2),
        }

    return {
        "map_meta": {
            "viewBox": "0 0 760 520",
            "scale": _clean_num(ctx["scale"], 8),
            "walk_circle_svg_r": ctx["walk_circle_svg_r"],
            "circuity_base": 1.28,
            "walk_zone_miles": 1.0,
            "georef_views": georef_views,
            "shift_5_note": "Shift #5 (Map D, Twality -> Hazelbrook) is a middle-school feeder change inside southern Deer Creek and is tracked as non-elementary metadata.",
        },
        "school_pins": school_pins,
        "shifts": shifts_out,
        "option1_boundaries": opt1_out,
        "option0_boundaries": opt0_out,
        "proj": proj,
    }


def _build_compact_street_lookup(
    processed_dir: Path,
    proj: Any,
) -> dict[str, Any]:
    """Encode 1,696 privacy-clean street summaries compactly with SVG coordinates."""
    df = pd.read_csv(processed_dir / "v4_street_transport_lookup.csv")
    transformer = Transformer.from_crs("EPSG:4326", "EPSG:2913", always_xy=True)
    xs_2913, ys_2913 = transformer.transform(
        df["centroid_lon"].to_numpy(dtype=float),
        df["centroid_lat"].to_numpy(dtype=float),
    )

    rows: list[list[Any]] = []
    for idx, r in enumerate(df.itertuples(index=False)):
        sx, sy = proj(float(xs_2913[idx]), float(ys_2913[idx]))
        rows.append(
            [
                str(r.normalized_street),
                str(r.site_city),
                str(r.current_school_2026_27),
                int(r.shift_change_num),
                str(r.option0_school_2028_29),
                str(r.option1_school_2028_29),
                int(r.n_res_parcels),
                round(float(r.current_road_mi), 2),
                round(float(r.option0_road_mi), 2),
                round(float(r.option0_delta_mi), 2),
                1 if bool(r.loses_walk_zone_opt0) else 0,
                round(float(r.option1_road_mi), 2),
                sx,
                sy,
            ]
        )
    return {
        "cols": [
            "street",
            "city",
            "cur",
            "shift",
            "opt0",
            "opt1",
            "parcels",
            "cur_mi",
            "opt0_mi",
            "delta_mi",
            "loses_walk",
            "opt1_mi",
            "sx",
            "sy",
        ],
        "rows": rows,
    }


def _parse_12_slides(reports_dir: Path) -> list[dict[str, Any]]:
    """Extract the 12 presentation slides from reports/board_package/02_presentation_deck_outline.md."""
    deck_path = reports_dir / "board_package" / "02_presentation_deck_outline.md"
    if not deck_path.exists():
        return []
    text = deck_path.read_text(encoding="utf-8")
    parts = re.split(r"^## Slide (\d+):\s*", text, flags=re.MULTILINE)
    slides: list[dict[str, Any]] = []
    for i in range(1, len(parts), 2):
        num = int(parts[i])
        block = parts[i + 1]
        lines = block.splitlines()
        title = lines[0].strip().replace("`", "")
        figs = sorted(set(re.findall(r"([0-9]{2}_[0-9a-zA-Z_]+\.png)", block)))
        if num == 1 and not figs:
            figs = ["01_district_k5_and_births.png"]
        if num == 12 and not figs:
            figs = ["14_proposed_2028_29_boundaries_and_shifts.png", "15_walk_zone_and_transportation_impact.png"]

        visual_desc = ""
        m_vis = re.search(r"\*\*Recommended Visual / Table:\*\*\s*(.+)", block)
        if m_vis:
            visual_desc = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", m_vis.group(1)).replace("`", "").strip()

        notes = ""
        m_notes = re.search(r"\*\*Speaker Notes:\*\*\s*(.+)", block)
        if m_notes:
            notes = m_notes.group(1).replace("`", "").strip()

        takeaways: list[str] = []
        in_tk = False
        for ln in lines[1:]:
            s = ln.strip()
            if s.startswith("* **Key Takeaways:**"):
                in_tk = True
                continue
            if in_tk:
                if s.startswith("* **Speaker Notes:**") or s.startswith("---"):
                    break
                if s.startswith("* "):
                    tk = s[2:].strip().replace("**", "").replace("`", "")
                    takeaways.append(tk)

        slides.append(
            {
                "num": num,
                "title": title,
                "visual_desc": visual_desc,
                "figures": figs,
                "takeaways": takeaways,
                "speaker_notes": notes,
            }
        )
    return slides


def _summarize_manifest(data_dir: Path) -> dict[str, Any]:
    """Summarize all 103 SHA-256 tracked raw files from data/manifest.json."""
    manifest = json.loads((data_dir / "manifest.json").read_text(encoding="utf-8"))
    raw_files = manifest.get("files", [])
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    all_rows: list[dict[str, Any]] = []

    items = raw_files if isinstance(raw_files, list) else list(raw_files.values())
    for meta in items:
        cat = str(meta.get("category", "other"))
        sha = str(meta.get("sha256", ""))
        rec = {
            "id": str(meta.get("id", "")),
            "category": cat,
            "publisher": str(meta.get("source_publisher", "")),
            "url": str(meta.get("source_url", "")),
            "local_path": str(meta.get("local_path", "")),
            "bytes": int(meta.get("bytes", 0) or 0),
            "sha256_short": sha[:12] if sha else "",
            "sha256_ok": bool(sha),
            "notes": str(meta.get("notes", "")),
        }
        groups[cat].append(rec)
        all_rows.append(rec)

    cat_labels = {
        "ode": "Oregon Department of Education (ODE)",
        "ttsd": "Tigard-Tualatin School District (TTSD)",
        "census": "U.S. Census Bureau (2024 ACS & 2020 DHC)",
        "psu_forecasts": "PSU Population Research Center & FLO Analytics",
        "gis_housing": "Oregon Metro RLIS GIS & Taxlots",
        "oha": "Oregon Health Authority (OHA Births)",
    }

    agencies = []
    for cat in ("ode", "ttsd", "census", "psu_forecasts", "gis_housing", "oha"):
        recs = groups.get(cat, [])
        agencies.append(
            {
                "category": cat,
                "agency_label": cat_labels.get(cat, cat),
                "file_count": len(recs),
                "verified_count": sum(1 for r in recs if r["sha256_ok"]),
            }
        )

    return {
        "total_files": len(all_rows),
        "total_verified": sum(1 for r in all_rows if r["sha256_ok"]),
        "updated_at_utc": str(manifest.get("updated_at_utc", "")),
        "agencies": agencies,
        "files": all_rows,
    }


def _build_data_pack_catalog(data_dir: Path, processed_dir: Path) -> list[dict[str, Any]]:
    """Collect metadata and row counts for the 15 downloadable CSV/JSON files."""
    out: list[dict[str, Any]] = []
    for fname, source_kind, category, desc in DATA_PACK_SPECS:
        src = (data_dir / fname) if source_kind == "manifest" else (processed_dir / fname)
        if not src.exists():
            raise FileNotFoundError(f"Expected data pack input missing: {src}")
        size_kb = round(src.stat().st_size / 1024.0, 1)
        fmt = "JSON" if fname.endswith(".json") else "CSV"
        row_info = ""
        if fmt == "CSV":
            with src.open("r", encoding="utf-8") as fh:
                n_rows = max(0, sum(1 for _ in fh) - 1)
            row_info = f"{n_rows:,} rows"
        elif fname == "manifest.json":
            n_files = len(json.loads(src.read_text(encoding="utf-8")).get("files", []))
            row_info = f"{n_files} files"
        elif fname == "closure_factcheck_results.json":
            row_info = "20 claims"
        elif fname == "v4_spatial_transport_scorecard.json":
            row_info = "10 options + 8 shifts"
        elif fname == "v3_options_executive_scorecard.json":
            row_info = "10 options + 2036"

        out.append(
            {
                "filename": fname,
                "href": f"data/{fname}",
                "format": fmt,
                "category": category,
                "size_kb": size_kb,
                "row_info": row_info,
                "description": desc,
            }
        )
    return out


FORECAST_METHODOLOGY_STEPS: list[dict[str, str]] = [
    {
        "step": "1",
        "title": "Start From Official Public Counts",
        "summary": "Starts with 17 years of state fall student counts (2009–2025) and Oregon birth records, keeping the district’s Nov. 2026 count (4,338) separate from charter schools.",
        "tech": "Every historical backtest uses only data from fall years on or before the test start year (zero future leakage), avoiding synthetic smoothing across 2023 boundary splits.",
    },
    {
        "step": "2",
        "title": "Track How Classes Move Up Each Grade",
        "summary": "Tracks how many kids stay from one grade to the next (K through 5th) and blends small schools gently with district trends so one odd year doesn’t skew 5 years out.",
        "tech": "Hierarchical Empirical Bayes grade-to-grade progression (decay=0.75, excluding 2020 COVID shock, 2023–24 post-split guards for Art Rutkin and Alberta Rider, pooled variance tau0^2=0.0004 District, tau_c^2=0.0003 Super-Zone).",
    },
    {
        "step": "3",
        "title": "Link Future Kindergarteners to Local Births",
        "summary": "Checks Washington County births from 5 years earlier and recent Kindergarten enrollment shares—avoiding an assumed rebound that hasn’t happened yet.",
        "tech": "Applies decay=0.55 on ex-COVID district kindergarten capture (reaching 0.753) paired with damped post-split school kindergarten shares (decay=0.65), capturing Washington County's 2021 birth bump (6,265) and 2024–25 stabilization (5,949–6,000).",
    },
    {
        "step": "4",
        "title": "Add New Homes Without Double-Counting",
        "summary": "Counts future kids from 68 active housing developments (1,577 units near Deer Creek), subtracting each neighborhood’s past 2016–25 building pace first so nothing is counted twice.",
        "tech": "Uses FLO's empirical absorption (36.9%/yr under construction, 12.2%/yr approved, 0.7%/yr pre-application) and 2025–26 student yields (0.18 single-family, 0.12 townhome, 0.03 market multifamily, 0.36 affordable) minus 2016–25 Metro RLIS single-family baseline (225.2/yr districtwide; 9.5/yr Deer Creek) = +211.6 net excess kindergarten through fifth grade (+176.6 Deer Creek, 0.0 Alberta Rider).",
    },
    {
        "step": "5",
        "title": "Test Against History & Set Honest Ranges",
        "summary": "Runs the math blindly across 2012–2025 history against consultant reports and uses real past errors to draw honest 50% and 80% forecast bands.",
        "tech": "Leave-one-out empirical interval calibration hits 49.1% realized 50% coverage and 81.8% realized 80% coverage districtwide (47.7% / 78.1% school-level) without fragile normality assumptions.",
    },
]


FORECAST_METHOD_MATRIX: list[dict[str, str]] = [
    {
        "dimension": "Projected 2028–29 Total",
        "ours": "4,223 students (4,132 without new homes)",
        "flo": "4,276 students (Low 4,168 to High 4,405)",
        "ttsd_unpub": "3,953 students (323 below FLO; 270 below us)",
    },
    {
        "dimension": "New Homes & Deer Creek",
        "ours": "Adds +177 net kids from 1,577 Deer Creek homes (after subtracting normal building)",
        "flo": "Tracks 3,784 planned homes; sees Deer Creek reaching 457 (2030) and 543 (2035)",
        "ttsd_unpub": "Sees Deer Creek reaching only 416 (2031) and 456 (2036), despite nearby builds",
    },
    {
        "dimension": "2026–27 Starting Count",
        "ours": "4,338 students (real Nov. 2026 headcount)",
        "flo": "Started from 2025–26 data (projected 4,523 for this fall, +185 high)",
        "ttsd_unpub": "4,338 students (Nov. 2026 headcount; one chart prints 4,343)",
    },
    {
        "dimension": "How Grades Move Up",
        "ours": "Uses school history, skips the 2020 COVID blip, and adjusts for Art Rutkin opening",
        "flo": "Standard grade-to-grade advancement with local births and housing",
        "ttsd_unpub": "Not shared — only summary totals were printed",
    },
    {
        "dimension": "Past Accuracy (2015–2025)",
        "ours": "Avg. miss: 301 kids (40.7% smaller error than past reports)",
        "flo": "Avg. miss: 507 kids (40/40 too high overall; Dec. 2025 improved to 2.6%)",
        "ttsd_unpub": "No past accuracy test published",
    },
    {
        "dimension": "Public Math & Sources",
        "ours": "100% open code, 103 public records, and honest 50% / 80% error ranges",
        "flo": "Published Low / Middle / High ranges in Dec. 2025 report",
        "ttsd_unpub": "Underlying math and housing assumptions were never released",
    },
]


def _build_forecast_audit_vs_flo(processed_dir: Path) -> dict[str, Any]:
    """Assemble methodology overview, causal backtest vs. PSU/FLO & school-by-school FLO Dec 2025 table."""
    bt = pd.read_csv(processed_dir / "v1_backtest_comparison.csv")
    pv = pd.read_csv(processed_dir / "psu_vintages.csv")
    v2 = pd.read_csv(processed_dir / "v2_forecast_k5_summary.csv")

    model_labels = {
        "gpr_empirical_bayes": "Our Model (Empirical Bayes GPR)",
        "psu_flo_published": "PSU / FLO Published (11 Vintages)",
        "flo_published_middle": "FLO Dec. 2025 Middle",
        "gpr_ex_covid_5yr": "5-Yr Ex-COVID GPR",
        "gpr_recent_3yr": "3-Yr Recent GPR",
        "naive_district_gpr": "Unshrunk District GPR",
        "naive_flat": "Naive Flat Roll-Forward",
    }

    def row_dict(r: pd.Series) -> dict[str, Any]:
        m = str(r["model"])
        return {
            "level": str(r["level"]),
            "horizon_h": str(r["horizon_h"]),
            "model": m,
            "model_label": model_labels.get(m, m),
            "n_obs": int(r["n_obs"]),
            "signed_bias": _clean_num(r["signed_bias"], 1),
            "mae": _clean_num(r["mae"], 1),
            "rmse": _clean_num(r["rmse"], 1),
            "wape_pct": _clean_num(r["wape_pct"], 2),
        }

    h2h_all = bt[
        (bt["evaluation_scope"] == "head_to_head_vs_psu_flo_2015_2025")
        & (bt["regime"] == "all_years")
        & (bt["horizon_h"] == "all_h")
        & (bt["model"].isin(["gpr_empirical_bayes", "psu_flo_published", "gpr_ex_covid_5yr", "naive_district_gpr", "naive_flat"]))
    ]
    h2h_ex = bt[
        (bt["evaluation_scope"] == "head_to_head_vs_psu_flo_2015_2025")
        & (bt["regime"] == "ex_covid")
        & (bt["horizon_h"] == "all_h")
        & (bt["model"].isin(["gpr_empirical_bayes", "psu_flo_published", "gpr_ex_covid_5yr", "naive_district_gpr", "naive_flat"]))
    ]
    h2h_horizons = bt[
        (bt["evaluation_scope"] == "head_to_head_vs_psu_flo_2015_2025")
        & (bt["regime"] == "all_years")
        & (bt["level"] == "district_neighborhood")
        & (bt["model"].isin(["gpr_empirical_bayes", "psu_flo_published"]))
    ]
    live_rows = bt[
        (bt["evaluation_scope"] == "live_2025_to_2026_prelim")
        & (bt["model"].isin(["gpr_empirical_bayes", "flo_published_middle", "naive_flat", "naive_district_gpr"]))
    ]

    def find_row(df_sub: pd.DataFrame, level: str, horizon: str, model: str) -> pd.Series:
        hit = df_sub[(df_sub["level"] == level) & (df_sub["horizon_h"] == horizon) & (df_sub["model"] == model)]
        return hit.iloc[0]

    d_our = find_row(h2h_horizons, "district_neighborhood", "all_h", "gpr_empirical_bayes")
    d_psu = find_row(h2h_horizons, "district_neighborhood", "all_h", "psu_flo_published")
    h5_our = find_row(h2h_horizons, "district_neighborhood", "5", "gpr_empirical_bayes")
    h5_psu = find_row(h2h_horizons, "district_neighborhood", "5", "psu_flo_published")
    ex_our = find_row(h2h_ex, "district_neighborhood", "all_h", "gpr_empirical_bayes")
    ex_psu = find_row(h2h_ex, "district_neighborhood", "all_h", "psu_flo_published")
    sch_our = find_row(h2h_all, "school", "all_h", "gpr_empirical_bayes")
    sch_psu = find_row(h2h_all, "school", "all_h", "psu_flo_published")
    sz_our = find_row(h2h_all, "super_zone", "all_h", "gpr_empirical_bayes")
    sz_psu = find_row(h2h_all, "super_zone", "all_h", "psu_flo_published")
    live_our = find_row(live_rows, "district_neighborhood", "1", "gpr_empirical_bayes")
    live_flo = find_row(live_rows, "district_neighborhood", "1", "flo_published_middle")

    summary = {
        "n_vintages": int(pv["vintage_fall_year"].nunique()),
        "n_district_matched_obs": int(d_psu["n_obs"]),
        "psu_flo_positive_bias_eq_mae": abs(float(d_psu["signed_bias"]) - float(d_psu["mae"])) < 1e-6,
        "our_district_all_mae": _clean_num(d_our["mae"], 1),
        "psu_district_all_mae": _clean_num(d_psu["mae"], 1),
        "mae_reduction_district_all_pct": _clean_num(100.0 * (1.0 - float(d_our["mae"]) / float(d_psu["mae"])), 1),
        "bias_reduction_district_all_pct": _clean_num(100.0 * (1.0 - float(d_our["signed_bias"]) / float(d_psu["signed_bias"])), 1),
        "our_district_ex_covid_mae": _clean_num(ex_our["mae"], 1),
        "psu_district_ex_covid_mae": _clean_num(ex_psu["mae"], 1),
        "mae_reduction_ex_covid_pct": _clean_num(100.0 * (1.0 - float(ex_our["mae"]) / float(ex_psu["mae"])), 1),
        "our_h5_mae": _clean_num(h5_our["mae"], 1),
        "psu_h5_mae": _clean_num(h5_psu["mae"], 1),
        "mae_reduction_h5_pct": _clean_num(100.0 * (1.0 - float(h5_our["mae"]) / float(h5_psu["mae"])), 1),
        "our_school_mae": _clean_num(sch_our["mae"], 1),
        "psu_school_mae": _clean_num(sch_psu["mae"], 1),
        "mae_reduction_school_pct": _clean_num(100.0 * (1.0 - float(sch_our["mae"]) / float(sch_psu["mae"])), 1),
        "our_superzone_mae": _clean_num(sz_our["mae"], 1),
        "psu_superzone_mae": _clean_num(sz_psu["mae"], 1),
        "mae_reduction_superzone_pct": _clean_num(100.0 * (1.0 - float(sz_our["mae"]) / float(sz_psu["mae"])), 1),
        "live_2026_our_bias": _clean_num(live_our["signed_bias"], 1),
        "live_2026_flo_bias": _clean_num(live_flo["signed_bias"], 1),
    }

    # School-by-school + District side-by-side comparison vs FLO Dec. 2025 Middle
    flo25 = pv[(pv["vintage_fall_year"] == 2025) & (pv["grade"] == "K5_TOTAL") & (pv["scenario"] == "Middle")]
    flo_map: dict[tuple[str, int], float] = {}
    for _, r in flo25.iterrows():
        val = r["predicted_enrollment"]
        if pd.notna(val):
            cname = str(r["canonical_school_name"])
            if cname == "District Total":
                cname = "District Neighborhood K-5"
            flo_map[(cname, int(r["target_fall_year"]))] = float(val)

    v2_sub = v2[v2["anchor"] == "prelim_2026_27_anchor"]
    v1_map: dict[tuple[str, int], float] = {}
    v2_map: dict[tuple[str, int], float] = {}
    for _, r in v2_sub.iterrows():
        key = (str(r["canonical_school_name"]), int(r["fall_year"]))
        if str(r["variant"]) == "v1_Base":
            v1_map[key] = float(r["point_forecast"])
        elif str(r["variant"]) == "v2_Base":
            v2_map[key] = float(r["point_forecast"])

    school_vs_flo: list[dict[str, Any]] = []
    for name in ["District Neighborhood K-5", *CANONICAL_11_SCHOOLS]:
        p26 = v2_map.get((name, 2026))
        f26 = flo_map.get((name, 2026))
        o28 = v2_map.get((name, 2028))
        f28 = flo_map.get((name, 2028))
        o30 = v2_map.get((name, 2030))
        f30 = flo_map.get((name, 2030))
        o31_v1 = v1_map.get((name, 2031))
        o31_v2 = v2_map.get((name, 2031))
        f31 = flo_map.get((name, 2031))
        f35 = flo_map.get((name, 2035))
        school_vs_flo.append(
            {
                "name": name,
                "is_district": name == "District Neighborhood K-5",
                "prelim_2026": _clean_num(p26, 0),
                "flo_2026": _clean_num(f26, 0),
                "flo_2026_miss": _clean_num(f26 - p26, 0) if (f26 is not None and p26 is not None) else None,
                "our_v2_2028": _clean_num(o28, 1),
                "flo_2028": _clean_num(f28, 0),
                "our_v2_2030": _clean_num(o30, 1),
                "flo_2030": _clean_num(f30, 0),
                "diff_2030": _clean_num(o30 - f30, 1) if (o30 is not None and f30 is not None) else None,
                "our_v1_2031": _clean_num(o31_v1, 1),
                "our_v2_2031": _clean_num(o31_v2, 1),
                "flo_2031": _clean_num(f31, 0),
                "flo_2035": _clean_num(f35, 0),
            }
        )

    return {
        "methodology_steps": FORECAST_METHODOLOGY_STEPS,
        "method_comparison_matrix": FORECAST_METHOD_MATRIX,
        "backtest_head_to_head": {
            "summary": summary,
            "all_years_all_h": [row_dict(r) for _, r in h2h_all.iterrows()],
            "ex_covid_all_h": [row_dict(r) for _, r in h2h_ex.iterrows()],
            "by_horizon_district_all_years": [row_dict(r) for _, r in h2h_horizons.iterrows()],
            "live_2025_to_2026": [row_dict(r) for _, r in live_rows.iterrows()],
        },
        "school_vs_flo_table": school_vs_flo,
    }


def _load_existing_site_data(docs_dir: Path) -> dict[str, Any]:
    """Load serialized window.TTSD_DATA payload from an existing docs/assets/site_data.js."""
    site_data_path = docs_dir / "assets" / "site_data.js"
    raw = site_data_path.read_text(encoding="utf-8")
    prefix = "window.TTSD_DATA = "
    if not raw.startswith(prefix):
        raise ValueError(f"Unexpected site_data.js format in {site_data_path}")
    return json.loads(raw[len(prefix) :].rstrip(";\n "))


def _inject_option1_north_beef_bend(site_data: dict[str, Any]) -> dict[str, Any]:
    """Compute and inject Option_1_North_of_Beef_Bend (Strict North of Beef Bend + Shift #6 to Tualatin)."""
    import copy
    import math
    import re
    from shapely.geometry import Point, Polygon

    def _svg_to_poly(d: str) -> Polygon:
        parts = [p.strip() for p in d.split("Z") if p.strip()]
        polys = [
            Polygon([(float(c[i]), float(c[i + 1])) for i in range(0, len(c), 2)]).buffer(0)
            for p in parts
            if len((c := re.findall(r"[-+]?\d*\.?\d+", p))) >= 6
        ]
        res = polys[0]
        for p in polys[1:]:
            res = res.difference(p) if res.contains(p) else res.union(p)
        return res.buffer(0)

    def _poly_to_svg(geom: Any) -> str:
        def _ring(coords: Any) -> str:
            pts = list(coords)
            if len(pts) > 1 and pts[0] == pts[-1]:
                pts = pts[:-1]
            return ("M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + "Z") if len(pts) >= 3 else ""

        geoms = list(geom.geoms) if hasattr(geom, "geoms") else [geom]
        cmds = []
        for g in geoms:
            if g.is_empty or g.area < 1e-4:
                continue
            cmds.append(_ring(g.exterior.coords))
            for interior in g.interiors:
                cmds.append(_ring(interior.coords))
        return "".join(cmds)

    schools_by_name = {s["name"]: s for s in site_data["schools"]}
    dc_s = schools_by_name["Deer Creek"]
    ar_s = schools_by_name["Alberta Rider"]
    tu_s = schools_by_name["Tualatin"]
    sh6_obj = next(sh for sh in site_data["shifts"] if sh["shift_num"] == 6)

    dc_poly = _svg_to_poly(dc_s["map"]["svg_path"])
    ar_poly = _svg_to_poly(ar_s["map"]["svg_path"])
    tu_poly = _svg_to_poly(tu_s["map"]["svg_path"])
    sh6_poly = _svg_to_poly(sh6_obj["svg_path"])

    ar_pin = (float(ar_s["map"]["pin_x"]), float(ar_s["map"]["pin_y"]))
    dc_pin = (float(dc_s["map"]["pin_x"]), float(dc_s["map"]["pin_y"]))
    tu_pin = (float(tu_s["map"]["pin_x"]), float(tu_s["map"]["pin_y"]))

    # Strict north of SW Beef Bend Rd (leaving Deer Creek ES, SW 130th Ter, and Kingston Terrace in Deer Creek)
    # + Shift #6 East of 99W in Tualatin moved cleanly to Tualatin ES.
    nb_mask = Polygon(
        [
            (275.0, 0.0),
            (440.0, 0.0),
            (440.0, 242.9),
            (358.2, 242.9),
            (320.2, 259.5),
            (275.0, 271.1),
        ]
    ).buffer(0)
    moved_a_poly = dc_poly.intersection(nb_mask).buffer(0)
    moved_b_poly = dc_poly.intersection(sh6_poly).buffer(0)
    dc_rem = dc_poly.difference(moved_a_poly).difference(moved_b_poly).buffer(0)
    ar_new = ar_poly.union(moved_a_poly).buffer(0)
    tu_new = tu_poly.union(moved_b_poly).buffer(0)
    assert ar_new.contains(Point(*ar_pin))
    assert dc_rem.contains(Point(*dc_pin))
    assert tu_new.contains(Point(*tu_pin))

    px_per_mi = 51.7528275
    rows = site_data["street_lookup"]["rows"]
    nb_streets: dict[str, list[Any]] = {}
    nb_rows: list[tuple[list[Any], float]] = []
    sh6_rows: list[tuple[list[Any], float]] = []
    stay_rows: list[list[Any]] = []
    dc_all_rows: list[list[Any]] = []
    for idx, r in enumerate(rows):
        if r[2] == "Deer Creek":
            dc_all_rows.append(r)
            if r[3] == 6:
                d_tu = round(float(r[8]), 2)
                nb_streets[str(idx)] = ["Tualatin", d_tu]
                sh6_rows.append((r, float(r[8])))
            elif moved_a_poly.covers(Point(float(r[12]), float(r[13]))):
                d_ar = math.hypot(float(r[12]) - ar_pin[0], float(r[13]) - ar_pin[1]) / px_per_mi
                nb_streets[str(idx)] = ["Alberta Rider", round(d_ar, 2)]
                nb_rows.append((r, d_ar))
            else:
                stay_rows.append(r)

    dc_total_homes = sum(int(r[6]) for r in dc_all_rows)
    homes_a = sum(int(r[6]) for r, _ in nb_rows)
    homes_b = sum(int(r[6]) for r, _ in sh6_rows)
    stay_homes = dc_total_homes - homes_a - homes_b
    share_nb = homes_a / float(dc_total_homes)

    # Extract Shift #6 exact modeled v3 transfer fraction (p_dc_tua = Opt0_Tua - Opt1b_Tua / SQ_DC_v1_Base)
    sq = next(o for o in site_data["options"] if o["option_id"] == "Status_Quo_Baseline")
    opt0 = next(o for o in site_data["options"] if o["option_id"] == "Option_0_TTSD_Proposed_B2")
    opt1b = next(o for o in site_data["options"] if o["option_id"] == "Option_1b_West_Redraw_Plus_TWI")
    sq_dc_v1_31 = float(sq["variants"]["v1_Base"]["schools_hc"]["Deer Creek"])
    shift_31_sh6 = float(opt0["variants"]["v2_Base"]["schools_hc"]["Tualatin"]) - float(
        opt1b["variants"]["v2_Base"]["schools_hc"]["Tualatin"]
    )
    share_sh6 = shift_31_sh6 / sq_dc_v1_31
    shift_31_nb = sq_dc_v1_31 * share_nb

    base_bnds = copy.deepcopy(site_data.get("option1_boundaries", []))
    if not base_bnds:
        base_bnds = [
            {
                "name": s["name"],
                "boundary_modified": False,
                "redraw_notes": "Unchanged from 2026-27 attendance boundary.",
                "area_sq_km": s["map"]["area_sq_km"],
                "area_sq_mi": s["map"]["area_sq_mi"],
                "svg_path": s["map"]["svg_path"],
                "label_x": s["map"]["label_x"],
                "label_y": s["map"]["label_y"],
            }
            for s in site_data["schools"]
        ]
    moved_a_svg = _poly_to_svg(moved_a_poly)
    moved_b_svg = _poly_to_svg(moved_b_poly)
    ca = moved_a_poly.centroid
    cb = moved_b_poly.centroid
    nb_boundaries: list[dict[str, Any]] = []
    for b in base_bnds:
        sn = b["name"]
        if sn == "Alberta Rider":
            scale_mi = ar_s["map"]["area_sq_mi"] / max(1e-6, ar_poly.area)
            area_mi = round(ar_new.area * scale_mi, 2)
            nb_boundaries.append(
                {
                    "name": "Alberta Rider",
                    "boundary_modified": True,
                    "redraw_notes": "Retained open; absorbs Deer Creek neighborhoods strictly north of SW Beef Bend Rd (49 streets / 618 homes).",
                    "area_sq_km": round(area_mi * 2.58999, 2),
                    "area_sq_mi": area_mi,
                    "svg_path": _poly_to_svg(ar_new),
                    "label_x": ar_s["map"]["label_x"],
                    "label_y": ar_s["map"]["label_y"],
                }
            )
        elif sn == "Deer Creek":
            scale_mi = dc_s["map"]["area_sq_mi"] / max(1e-6, dc_poly.area)
            area_mi = round(dc_rem.area * scale_mi, 2)
            nb_boundaries.append(
                {
                    "name": "Deer Creek",
                    "boundary_modified": True,
                    "redraw_notes": "Yields north-of-Beef-Bend homes to Alberta Rider and Tualatin East of 99W to Tualatin ES; keeps Deer Creek ES, SW 130th Ter & Kingston Terrace.",
                    "area_sq_km": round(area_mi * 2.58999, 2),
                    "area_sq_mi": area_mi,
                    "svg_path": _poly_to_svg(dc_rem),
                    "label_x": dc_s["map"]["label_x"],
                    "label_y": dc_s["map"]["label_y"],
                }
            )
        elif sn == "Tualatin":
            scale_mi = tu_s["map"]["area_sq_mi"] / max(1e-6, tu_poly.area)
            area_mi = round(tu_new.area * scale_mi, 2)
            nb_boundaries.append(
                {
                    "name": "Tualatin",
                    "boundary_modified": True,
                    "redraw_notes": "Absorbs 41 Tualatin streets east of Hwy 99W (already routed to Tualatin ES in TTSD Map E) from Deer Creek with zero lost walk zones.",
                    "area_sq_km": round(area_mi * 2.58999, 2),
                    "area_sq_mi": area_mi,
                    "svg_path": _poly_to_svg(tu_new),
                    "label_x": tu_s["map"]["label_x"],
                    "label_y": tu_s["map"]["label_y"],
                }
            )
        else:
            orig_s = schools_by_name[sn]
            nb_boundaries.append(
                {
                    "name": sn,
                    "boundary_modified": False,
                    "redraw_notes": "Unchanged from 2026-27 attendance boundary.",
                    "area_sq_km": orig_s["map"]["area_sq_km"],
                    "area_sq_mi": orig_s["map"]["area_sq_mi"],
                    "svg_path": orig_s["map"]["svg_path"],
                    "label_x": orig_s["map"]["label_x"],
                    "label_y": orig_s["map"]["label_y"],
                }
            )

    caps_closure = {s["name"]: s["capacities"]["closure"] for s in site_data["schools"]}
    caps_lrfp_m = {s["name"]: s["capacities"]["lrfp_main"] for s in site_data["schools"]}
    caps_lrfp_p = {s["name"]: s["capacities"]["lrfp_portables"] for s in site_data["schools"]}

    variants_nb: dict[str, Any] = {}
    for vkey in ("v2_Base", "v2_Conservative", "v2_Aggressive", "v1_Base"):
        src_v = sq["variants"][vkey]
        hc_map = copy.deepcopy(src_v["schools_hc"])
        hc_map["Alberta Rider"] = round(float(hc_map["Alberta Rider"]) + shift_31_nb, 2)
        hc_map["Tualatin"] = round(float(hc_map["Tualatin"]) + shift_31_sh6, 2)
        hc_map["Deer Creek"] = round(float(hc_map["Deer Creek"]) - shift_31_nb - shift_31_sh6, 2)
        util_map = {sn: round(100.0 * hc_map[sn] / caps_closure[sn], 1) for sn in hc_map}
        tot_hc = sum(hc_map.values())
        variants_nb[vkey] = {
            "district_headcount": round(tot_hc, 1),
            "district_util_closure_pct": round(100.0 * tot_hc / sum(caps_closure.values()), 1),
            "district_util_lrfp_main_pct": round(100.0 * tot_hc / sum(caps_lrfp_m.values()), 1),
            "district_util_lrfp_portables_pct": round(100.0 * tot_hc / sum(caps_lrfp_p.values()), 1),
            "schools_ge_85": sum(1 for u in util_map.values() if u >= 85.0),
            "schools_ge_95": sum(1 for u in util_map.values() if u >= 95.0),
            "schools_ge_100": sum(1 for u in util_map.values() if u >= 100.0),
            "schools_le_65": sum(1 for u in util_map.values() if u <= 65.0),
            "peak_school_util_pct": round(max(util_map.values()), 1),
            "schools_hc": hc_map,
            "schools_util_pct": util_map,
        }

    v2b_hc = variants_nb["v2_Base"]["schools_hc"]
    secs_single = 0
    secs_opt = 0
    small_lt38 = 0
    awk_band = 0
    awk_51_62 = 0
    over_rooms = 0
    for sn, s in schools_by_name.items():
        hc = v2b_hc[sn]
        gs = [hc * float(sh) for sh in s["grades_2031_shares"]]
        sc_s = sum(math.ceil(g / 25.0) for g in gs if g > 0)
        sc_o = math.ceil(hc / 25.0) if hc > 0 else 0
        secs_single += sc_s
        secs_opt += sc_o
        small_lt38 += sum(1 for g in gs if g < 38.0)
        awk_band += sum(1 for g in gs if (g < 19.0) or (25.0 < g < 38.0) or (50.0 < g < 63.0))
        awk_51_62 += sum(1 for g in gs if 50.0 < g < 63.0)
        if sc_s > round(caps_closure[sn] / 25.0):
            over_rooms += 1
    p_score = round(2.0 * small_lt38 + 1.0 * awk_51_62 + 0.5 * max(0, secs_single - secs_opt), 1)
    split_nb = {
        "sections_single_grade_ceil25": int(secs_single),
        "sections_optimal_split": int(secs_opt),
        "implied_mean_class_size": round(sum(v2b_hc.values()) / max(1, secs_single), 2),
        "small_grades_lt38_count": int(small_lt38),
        "awkward_remainder_grades_count": int(awk_band),
        "split_grade_pressure_score": p_score,
        "schools_over_functional_rooms": int(over_rooms),
    }

    sq_out = copy.deepcopy(sq["outlook_2036_base"])
    lr_b = site_data["sim_globals"]["long_range_2036"]["scenarios"]["Base"]
    dc_base_36 = float(lr_b["Deer Creek"]["projected"][5]) - float(lr_b["Deer Creek"]["housing_excess"][5])
    shift_36_nb = dc_base_36 * share_nb
    shift_36_sh6 = dc_base_36 * share_sh6
    out_hcs = dict(sq_out["west_hcs"])
    out_hcs["Alberta Rider"] = round(float(out_hcs["Alberta Rider"]) + shift_36_nb, 1)
    out_hcs["Deer Creek"] = round(float(out_hcs["Deer Creek"]) - shift_36_nb - shift_36_sh6, 1)
    out_utils = {sn: round(100.0 * out_hcs[sn] / caps_closure[sn], 1) for sn in out_hcs}
    outlook_nb = {
        **sq_out,
        "west_hcs": out_hcs,
        "west_utils": out_utils,
        "peak_west_util_pct": round(max(out_utils.values()), 1),
        "west_ge_95": sum(1 for u in out_utils.values() if u >= 95.0),
        "west_ge_100": sum(1 for u in out_utils.values() if u >= 100.0),
    }

    # Walk-zone & busing impact summing consistently across Alberta Rider, Deer Creek & Tualatin
    sq_vt = sq["v4_transport"]
    sq_ar_w = sq_vt["schools_walkzone"]["Alberta Rider"]
    sq_dc_w = sq_vt["schools_walkzone"]["Deer Creek"]
    sq_tu_w = sq_vt["schools_walkzone"]["Tualatin"]

    w_a_frac = sum(int(r[6]) for r, d in nb_rows if d <= 1.0) / float(homes_a)
    w_stay_frac = sum(int(r[6]) for r in stay_rows if float(r[7]) <= 1.0) / float(stay_homes)
    w_a_low = sum(int(r[6]) for r, d in nb_rows if d * (1.15 / 1.28) <= 1.0) / float(homes_a)
    w_a_high = sum(int(r[6]) for r, d in nb_rows if d * (1.40 / 1.28) <= 1.0) / float(homes_a)
    w_stay_low = sum(int(r[6]) for r in stay_rows if float(r[7]) * (1.15 / 1.28) <= 1.0) / float(stay_homes)
    w_stay_high = sum(int(r[6]) for r in stay_rows if float(r[7]) * (1.40 / 1.28) <= 1.0) / float(stay_homes)

    ar_hc_31 = float(v2b_hc["Alberta Rider"])
    dc_hc_31 = float(v2b_hc["Deer Creek"])
    tu_hc_31 = float(v2b_hc["Tualatin"])
    ar_walk_hc = float(sq_ar_w["walk_hc"]) + shift_31_nb * w_a_frac
    dc_walk_hc = dc_hc_31 * w_stay_frac
    tu_walk_hc = float(sq_tu_w["walk_hc"])  # 0 walk zones gained/lost in Shift #6

    moved_mi_a = sum(int(r[6]) * d for r, d in nb_rows) / float(homes_a)
    moved_mi_b = sum(int(r[6]) * d for r, d in sh6_rows) / float(homes_b)
    stay_mi_dc = sum(int(r[6]) * float(r[7]) for r in stay_rows) / float(stay_homes)

    ar_mean_mi = (float(sq_ar_w["hc"]) * float(sq_ar_w["mean_mi"]) + shift_31_nb * moved_mi_a) / ar_hc_31
    tu_mean_mi = (float(sq_tu_w["hc"]) * float(sq_tu_w["mean_mi"]) + shift_31_sh6 * moved_mi_b) / tu_hc_31
    dc_mean_mi = stay_mi_dc

    tot_dist_hc = float(sq_vt["walk_zone_students_base"]) + float(sq_vt["bus_eligible_students_base"])
    dist_walk_hc = (
        float(sq_vt["walk_zone_students_base"])
        - float(sq_ar_w["walk_hc"])
        - float(sq_dc_w["walk_hc"])
        - float(sq_tu_w["walk_hc"])
        + ar_walk_hc
        + dc_walk_hc
        + tu_walk_hc
    )
    dist_bus_hc = tot_dist_hc - dist_walk_hc
    delta_walk = dist_walk_hc - float(sq_vt["walk_zone_students_base"])
    delta_bus = -delta_walk
    routes = max(0.0, delta_bus / 50.0)
    ann_gross = routes * 95000.0
    ann_local = ann_gross * 0.30
    ten_gross = round(ann_gross * 8.0)
    ten_local = round(ann_local * 8.0)
    low_gross = round((routes * (50.0 / 55.0)) * 80000.0 * 8.0)
    high_gross = round((routes * (50.0 / 45.0)) * 115000.0 * 8.0)

    d_low = (float(sq_ar_w["walk_hc"]) + shift_31_nb * w_a_low + dc_hc_31 * w_stay_low + float(sq_tu_w["walk_hc"])) - (
        float(sq_ar_w["walk_hc"]) + float(sq_dc_w["walk_hc"]) + float(sq_tu_w["walk_hc"])
    )
    d_high = (float(sq_ar_w["walk_hc"]) + shift_31_nb * w_a_high + dc_hc_31 * w_stay_high + float(sq_tu_w["walk_hc"])) - (
        float(sq_ar_w["walk_hc"]) + float(sq_dc_w["walk_hc"]) + float(sq_tu_w["walk_hc"])
    )
    walk_pct_low = round(float(sq_vt["walk_zone_pct_low_circ"]) + 100.0 * d_low / tot_dist_hc, 2)
    walk_pct_high = round(float(sq_vt["walk_zone_pct_high_circ"]) + 100.0 * d_high / tot_dist_hc, 2)

    dist_mean_mi = (
        float(sq_vt["mean_road_miles_base"]) * tot_dist_hc
        - float(sq_ar_w["hc"]) * float(sq_ar_w["mean_mi"])
        - float(sq_dc_w["hc"]) * float(sq_dc_w["mean_mi"])
        - float(sq_tu_w["hc"]) * float(sq_tu_w["mean_mi"])
        + ar_hc_31 * ar_mean_mi
        + dc_hc_31 * dc_mean_mi
        + tu_hc_31 * tu_mean_mi
    ) / tot_dist_hc

    sch_wz = copy.deepcopy(sq_vt["schools_walkzone"])
    sch_wz["Alberta Rider"] = {
        "status": "open_neighborhood",
        "hc": round(ar_hc_31, 1),
        "mean_mi": round(ar_mean_mi, 2),
        "walk_pct": round(100.0 * ar_walk_hc / ar_hc_31, 1),
        "walk_hc": round(ar_walk_hc, 1),
        "bus_hc": round(ar_hc_31 - ar_walk_hc, 1),
    }
    sch_wz["Deer Creek"] = {
        "status": "open_neighborhood",
        "hc": round(dc_hc_31, 1),
        "mean_mi": round(dc_mean_mi, 2),
        "walk_pct": round(100.0 * dc_walk_hc / dc_hc_31, 1),
        "walk_hc": round(dc_walk_hc, 1),
        "bus_hc": round(dc_hc_31 - dc_walk_hc, 1),
    }
    sch_wz["Tualatin"] = {
        "status": "open_neighborhood",
        "hc": round(tu_hc_31, 1),
        "mean_mi": round(tu_mean_mi, 2),
        "walk_pct": round(100.0 * tu_walk_hc / tu_hc_31, 1),
        "walk_hc": round(tu_walk_hc, 1),
        "bus_hc": round(tu_hc_31 - tu_walk_hc, 1),
    }

    reassigned_28 = round(311.6003546368813 * (share_nb + share_sh6), 1)
    opt_nb = {
        "option_id": "Option_1_North_of_Beef_Bend",
        "option_group": "Option_1",
        "short_label": "Opt 1: North of Beef Bend + Tualatin E. of 99W",
        "option_label": "Option 1: Keep All 11 Open (North of Beef Bend → AR + Tualatin E. of 99W → Tualatin ES)",
        "description": "Keep all 11 schools open without Dual-Language-only hubs. Move 49 streets north of SW Beef Bend Rd (618 homes) to Alberta Rider and 41 Tualatin streets east of Hwy 99W (458 homes) to Tualatin ES, keeping Deer Creek ES, SW 130th Ter, and all 1,577 Kingston Terrace homes in Deer Creek.",
        "open_schools": 11,
        "closed_school": "",
        "reassigned_2028_29": reassigned_28,
        "split_grade_2031_32": split_nb,
        "finance_10yr": {
            "closure_operating_years": 0,
            "swing_host_years": 0,
            "true_10yr_site_facility_savings": 0.0,
            "swing_site_portable_bond_avoidance": 0.0,
            "reopening_transition_friction_cost": 0.0,
            "deer_creek_portable_risk_mid": 0.0,
            "bond_2025_stranded_exposure": 0.0,
            "replacement_school_option_retained": 50000000.0,
            "replacement_school_capital_risk_if_disposed": 0.0,
            "net_10yr_true_savings_ex_replacement": 0.0,
            "net_10yr_risk_adjusted_incl_replacement": 0.0,
            "feeder_split_impact": "Tualatin East of 99W: Twality MS -> Hazelbrook MS (keeps Tualatin HS)",
        },
        "variants": variants_nb,
        "outlook_2036_base": outlook_nb,
        "sim": {
            "ar_closes": False,
            "mw_closes": False,
            "dc_portables_retained": False,
            "default_ar_art_share": 0.3442,
            "kt_routing": {"Alberta Rider": 0.0, "Deer Creek": 1.0},
            "split_grade_pressure_base": p_score,
        },
        "v4_transport": {
            "mean_road_miles_base": round(dist_mean_mi, 2),
            "median_road_miles_base": float(sq_vt["median_road_miles_base"]),
            "walk_zone_students_base": round(dist_walk_hc, 2),
            "bus_eligible_students_base": round(dist_bus_hc, 2),
            "walk_zone_pct_base": round(100.0 * dist_walk_hc / tot_dist_hc, 2),
            "walk_zone_pct_low_circ": walk_pct_low,
            "walk_zone_pct_high_circ": walk_pct_high,
            "delta_walk_students_vs_sq": round(delta_walk, 2),
            "delta_bus_students_vs_sq": round(delta_bus, 2),
            "twi_only_schools_count": 0.0,
            "twi_only_students_total": 0.0,
            "twi_out_of_zone_bus_students": 0.0,
            "perm_corridor_delta_routes_base": round(routes, 2),
            "perm_twi_hub_shuttle_routes_base": 0.0,
            "perm_total_routes_base": round(routes, 2),
            "perm_total_routes_rounded_base": round(routes),
            "active_operating_years": 8.0,
            "swing_years": 0.0,
            "annual_perm_transport_gross_usd": round(ann_gross),
            "annual_perm_transport_local_usd": round(ann_local),
            "perm_10yr_transport_local_usd": ten_local,
            "perm_10yr_transport_gross_usd": ten_gross,
            "swing_durham_2028_hc": 0.0,
            "swing_durham_road_mi": 0.0,
            "swing_durham_routes_base": 0.0,
            "swing_bridgeport_2029_hc": 0.0,
            "swing_bridgeport_road_mi": 0.0,
            "swing_bridgeport_routes_base": 0.0,
            "swing_total_route_years_base": 0.0,
            "swing_10yr_transport_local_usd": 0,
            "swing_10yr_transport_gross_usd": 0,
            "swing_net_bond_offset_local_usd": 0,
            "swing_net_bond_offset_gross_usd": 0,
            "total_10yr_transport_local_usd": ten_local,
            "total_10yr_transport_gross_usd": ten_gross,
            "total_10yr_transport_local_low_usd": round(low_gross * 0.30),
            "total_10yr_transport_local_high_usd": round(high_gross * 0.30),
            "total_10yr_transport_gross_low_usd": low_gross,
            "total_10yr_transport_gross_high_usd": high_gross,
            "net_10yr_after_transport_local_usd": -ten_local,
            "net_10yr_after_transport_gross_usd": -ten_gross,
            "net_10yr_after_transport_local_incl_repl_usd": -ten_local,
            "net_10yr_after_transport_gross_incl_repl_usd": -ten_gross,
            "schools_walkzone": sch_wz,
        },
    }

    opt_5a = copy.deepcopy(opt_nb)
    opt_5a["option_id"] = "Option_5A_Trigger_West_Redraw"
    opt_5a["option_group"] = "Option_5"
    opt_5a["short_label"] = "Opt 5A: Pause → Opt 1"
    opt_5a["option_label"] = "Option 5A: Pause Vote to 2029–30 → Apply Option 1 (North of Beef Bend + Tualatin E. of 99W)"
    opt_5a["description"] = (
        "Hold Status Quo through 2028–29 pending TTSD’s unpublished 3,953 model and 2026–28 "
        "building checks; apply Option 1 (North of Beef Bend → AR and Tualatin East of 99W → "
        "Tualatin ES) in 2029–30 if new homebuilding reaches >=60%."
    )
    opt_5a["reassigned_2028_29"] = 0.0

    existing_opts = [o for o in site_data["options"] if o["option_id"] != "Option_1_North_of_Beef_Bend"]
    new_opts: list[dict[str, Any]] = []
    inserted = False
    for o in existing_opts:
        if o["option_id"] == "Option_1_Keep_AR_West_Redraw" and not inserted:
            new_opts.append(opt_nb)
            inserted = True
        if o["option_id"] == "Option_5A_Trigger_West_Redraw":
            new_opts.append(opt_5a)
        else:
            new_opts.append(o)
    if not inserted:
        new_opts.append(opt_nb)

    site_data["options"] = new_opts
    site_data["option1_nb_boundaries"] = nb_boundaries
    site_data["option1_nb_meta"] = {
        "moved_a_svg_path": moved_a_svg,
        "moved_b_svg_path": moved_b_svg,
        "bx_a": round(ca.x, 1),
        "by_a": round(ca.y, 1),
        "bx_b": round(cb.x, 1),
        "by_b": round(cb.y, 1),
        "streets_a": len(nb_rows),
        "homes_a": homes_a,
        "walk_homes_a": sum(int(r[6]) for r, d in nb_rows if d <= 1.0),
        "mean_mi_a_ar": round(moved_mi_a, 2),
        "mean_mi_a_dc": round(sum(int(r[6]) * float(r[7]) for r, _ in nb_rows) / float(homes_a), 2),
        "streets_b": len(sh6_rows),
        "homes_b": homes_b,
        "walk_homes_b": 0,
        "mean_mi_b_tu": round(moved_mi_b, 2),
        "mean_mi_b_dc": round(sum(int(r[6]) * float(r[7]) for r, _ in sh6_rows) / float(homes_b), 2),
    }
    site_data["option1_nb_streets"] = nb_streets
    return site_data


def build_site_payload(
    *,
    processed_dir: Path = PROCESSED_DIR,
    raw_dir: Path = RAW_DIR,
    data_dir: Path = DATA_DIR,
    reports_dir: Path = REPORTS_DIR,
    seed_docs_dir: Path = DOCS_DIR,
) -> dict[str, Any]:
    """Assemble and validate window.TTSD_DATA payload combining v1, v2, v3, and v4 findings."""
    if not (processed_dir / "v4_spatial_transport_scorecard.json").exists():
        seed_site_data = seed_docs_dir / "assets" / "site_data.js"
        if seed_site_data.exists():
            logger.info(
                "Using existing %s because %s is not populated locally.",
                seed_site_data,
                processed_dir,
            )
            site_data = _load_existing_site_data(seed_docs_dir)
            manifest_summary = _summarize_manifest(data_dir)
            slides_12 = _parse_12_slides(reports_dir)
            figures = [{**item, "src": f"figures/{item['filename']}"} for item in FIGURE_CATALOG]
            reports_cat = [{k: v for k, v in item.items() if k != "src_rel"} for item in REPORTS_CATALOG]
            for q in site_data.get("technical_questions", []):
                ext = QUESTION_EXTERNAL_LINKS.get(str(q["num"]), {})
                q["external_url"] = ext.get("url", CLOSURE_PDF_URL)
                q["external_label"] = ext.get("label", "TTSD Closure Report ↗")
            site_data.update(
                {
                    "meta": {
                        **site_data["meta"],
                        "title": "TTSD K–5 Enrollment, Housing, Policy, Boundaries & Busing Audit (v5)",
                        "closure_report_pdf_url": CLOSURE_PDF_URL,
                        "n_figures": len(figures),
                        "n_reports": len(reports_cat),
                        "n_manifest_files": manifest_summary["total_files"],
                        "n_slides": len(slides_12),
                    },
                    "slides_12": slides_12,
                    "figures": figures,
                    "reports_catalog": reports_cat,
                    "manifest_summary": manifest_summary,
                    "glossary": GLOSSARY_TERMS,
                    "meeting_events": MEETING_EVENTS,
                    "meeting_claims": MEETING_CLAIMS,
                    "facility_comparison": FACILITY_COMPARISON,
                    "forecast_audit": {
                        **site_data["forecast_audit"],
                        "methodology_steps": FORECAST_METHODOLOGY_STEPS,
                        "method_comparison_matrix": FORECAST_METHOD_MATRIX,
                    },
                    "scripts": SCRIPTS_FALLBACK,
                    "citations": CITATIONS,
                    "source_directory": SOURCE_DIRECTORY,
                    "spanish_summary": SPANISH_SUMMARY,
                }
            )
            site_data = _inject_option1_north_beef_bend(site_data)
            clean = _sanitize_json(site_data)
            assert len(clean["schools"]) == 11
            assert len(clean["options"]) == 11
            assert len(clean["shifts"]) == 8
            assert len(clean["street_lookup"]["rows"]) == 1696
            assert len(clean["claims"]) == 20
            assert len(clean["technical_questions"]) == 8
            assert len(clean["figures"]) == 15
            assert len(clean["reports_catalog"]) == 9
            assert len(clean["data_pack"]) == 17
            assert len(clean["forecast_audit"]["school_vs_flo_table"]) == 12
            assert len(clean["forecast_audit"]["methodology_steps"]) == 5
            assert len(clean["manifest_summary"]["files"]) == 103
            assert len(clean["slides_12"]) == 12
            return clean

    payload = build_dashboard_payload(processed_dir)
    v4_sc = json.loads((processed_dir / "v4_spatial_transport_scorecard.json").read_text(encoding="utf-8"))
    wz_df = pd.read_parquet(processed_dir / "v4_transportation_and_walkzone.parquet")

    opt_wz_summary = wz_df[wz_df["record_type"] == "option_summary"].set_index("option_id")
    sch_wz_df = wz_df[wz_df["record_type"] == "school_walkzone"]

    svg_layers = _build_unified_svg_layers(processed_dir, raw_dir)
    street_lookup = _build_compact_street_lookup(processed_dir, svg_layers["proj"])
    forecast_audit = _build_forecast_audit_vs_flo(processed_dir)

    # Enrich 11 schools with exact NCES pin_x, pin_y
    for s in payload["schools"]:
        pin = svg_layers["school_pins"][s["name"]]
        s["map"]["pin_x"] = pin["pin_x"]
        s["map"]["pin_y"] = pin["pin_y"]

    # Enrich 10 options with v4 transportation & school walkzone breakdown
    transport_cols = [
        "mean_road_miles_base",
        "median_road_miles_base",
        "walk_zone_students_base",
        "bus_eligible_students_base",
        "walk_zone_pct_base",
        "walk_zone_pct_low_circ",
        "walk_zone_pct_high_circ",
        "delta_walk_students_vs_sq",
        "delta_bus_students_vs_sq",
        "twi_only_schools_count",
        "twi_only_students_total",
        "twi_out_of_zone_bus_students",
        "perm_corridor_delta_routes_base",
        "perm_twi_hub_shuttle_routes_base",
        "perm_total_routes_base",
        "perm_total_routes_rounded_base",
        "active_operating_years",
        "swing_years",
        "annual_perm_transport_gross_usd",
        "annual_perm_transport_local_usd",
        "perm_10yr_transport_local_usd",
        "perm_10yr_transport_gross_usd",
        "swing_durham_2028_hc",
        "swing_durham_road_mi",
        "swing_durham_routes_base",
        "swing_bridgeport_2029_hc",
        "swing_bridgeport_road_mi",
        "swing_bridgeport_routes_base",
        "swing_total_route_years_base",
        "swing_10yr_transport_local_usd",
        "swing_10yr_transport_gross_usd",
        "swing_net_bond_offset_local_usd",
        "swing_net_bond_offset_gross_usd",
        "total_10yr_transport_local_usd",
        "total_10yr_transport_gross_usd",
        "total_10yr_transport_local_low_usd",
        "total_10yr_transport_local_high_usd",
        "total_10yr_transport_gross_low_usd",
        "total_10yr_transport_gross_high_usd",
        "net_10yr_after_transport_local_usd",
        "net_10yr_after_transport_gross_usd",
        "net_10yr_after_transport_local_incl_repl_usd",
        "net_10yr_after_transport_gross_incl_repl_usd",
    ]
    for opt in payload["options"]:
        oid = opt["option_id"]
        wr = opt_wz_summary.loc[oid]
        t_obj = {col: _clean_num(wr[col], 2 if "usd" not in col else 0) for col in transport_cols}
        sw_sub = sch_wz_df[sch_wz_df["option_id"] == oid]
        t_obj["schools_walkzone"] = {
            str(r["canonical_school_name"]): {
                "status": str(r["school_status"]),
                "hc": _clean_num(r["headcount_2031_v2_base"], 1),
                "mean_mi": _clean_num(r["mean_road_miles_base"], 2),
                "walk_pct": _clean_num(r["walk_zone_pct_base"], 1),
                "walk_hc": _clean_num(r["walk_zone_students_base"], 1),
                "bus_hc": _clean_num(r["bus_eligible_students_base"], 1),
            }
            for _, r in sw_sub.iterrows()
        }
        opt["v4_transport"] = t_obj

    for q in payload["technical_questions"]:
        ext = QUESTION_EXTERNAL_LINKS.get(str(q["num"]), {})
        q["external_url"] = ext.get("url", CLOSURE_PDF_URL)
        q["external_label"] = ext.get("label", "TTSD Closure Report ↗")

    manifest_summary = _summarize_manifest(data_dir)
    data_pack = _build_data_pack_catalog(data_dir, processed_dir)
    slides_12 = _parse_12_slides(reports_dir)

    figures = [{**item, "src": f"figures/{item['filename']}"} for item in FIGURE_CATALOG]
    reports_cat = [{k: v for k, v in item.items() if k != "src_rel"} for item in REPORTS_CATALOG]

    site_data = {
        **payload,
        "meta": {
            **payload["meta"],
            "title": "TTSD K–5 Enrollment, Housing, Policy, Boundaries & Busing Audit (v5)",
            "closure_report_pdf_url": CLOSURE_PDF_URL,
            "n_figures": len(figures),
            "n_reports": len(reports_cat),
            "n_shifts": len(svg_layers["shifts"]),
            "n_streets": len(street_lookup["rows"]),
            "n_manifest_files": manifest_summary["total_files"],
            "n_slides": len(slides_12),
        },
        "v4_scorecard": {
            "parameters": v4_sc["parameters"],
            "status_quo_baseline": v4_sc["status_quo_baseline"],
            "swing_site_distance_geometry": v4_sc["swing_site_distance_geometry"],
            "street_lookup_summary": v4_sc["street_lookup_summary"],
        },
        "map_meta": svg_layers["map_meta"],
        "shifts": svg_layers["shifts"],
        "option1_boundaries": svg_layers["option1_boundaries"],
        "option0_boundaries": svg_layers["option0_boundaries"],
        "street_lookup": street_lookup,
        "slides_12": slides_12,
        "forecast_audit": forecast_audit,
        "figures": figures,
        "reports_catalog": reports_cat,
        "data_pack": data_pack,
        "manifest_summary": manifest_summary,
        "glossary": GLOSSARY_TERMS,
        "meeting_events": MEETING_EVENTS,
        "meeting_claims": MEETING_CLAIMS,
        "facility_comparison": FACILITY_COMPARISON,
        "scripts": SCRIPTS_FALLBACK,
        "citations": CITATIONS,
        "source_directory": SOURCE_DIRECTORY,
        "spanish_summary": SPANISH_SUMMARY,
    }

    site_data = _inject_option1_north_beef_bend(site_data)
    clean = _sanitize_json(site_data)
    assert len(clean["schools"]) == 11
    assert len(clean["options"]) == 11
    assert len(clean["shifts"]) == 8
    assert len(clean["street_lookup"]["rows"]) == 1696
    assert len(clean["claims"]) == 20
    assert len(clean["technical_questions"]) == 8
    assert len(clean["figures"]) == 15
    assert len(clean["reports_catalog"]) == 9
    assert len(clean["data_pack"]) == 17
    assert len(clean["forecast_audit"]["school_vs_flo_table"]) == 12
    assert len(clean["forecast_audit"]["methodology_steps"]) == 5
    assert len(clean["manifest_summary"]["files"]) == 103
    assert len(clean["slides_12"]) == 12
    return clean


# ---------------------------------------------------------------------------
# Stdlib Markdown -> HTML Report Converter (with TOC, XSS escaping, Print)
# ---------------------------------------------------------------------------

_LOCAL_MD_STEMS: Final[set[str]] = {Path(r["src_rel"]).name for r in REPORTS_CATALOG}
_DATA_PACK_FILENAMES: Final[set[str]] = {spec[0] for spec in DATA_PACK_SPECS}


def _rewrite_report_url(raw_url: str) -> str:
    """Rewrite report Markdown relative URLs cleanly to docs/ targets or public URLs."""
    u = raw_url.strip()
    if u.startswith(("http://", "https://", "#")):
        return u
    clean, _, frag = u.partition("#")
    frag_suffix = f"#{frag}" if (frag and not re.match(r"^L\d+(?:-L?\d+)?$", frag)) else ""
    fname = Path(clean).name
    if fname in LOCAL_PDF_TO_PUBLIC:
        pdf_frag = f"#{frag}" if (frag and frag.startswith("page=")) else ""
        return f"{LOCAL_PDF_TO_PUBLIC[fname]}{pdf_frag}"
    if fname in _LOCAL_MD_STEMS:
        return f"{Path(fname).stem}.html{frag_suffix}"
    if fname.endswith(".png"):
        return f"../figures/{fname}"
    if fname in _DATA_PACK_FILENAMES:
        return f"../data/{fname}"
    if u.startswith("file:///") or "data/" in clean:
        return "../reports.html#datapack"
    return u


def _format_inline_md(text: str) -> str:
    """Escape HTML and format inline markdown spans (images, links, code, bold, italic)."""
    code_tokens: list[str] = []

    def stash_code(m: re.Match[str]) -> str:
        idx = len(code_tokens)
        code_tokens.append(f"<code>{html.escape(m.group(1))}</code>")
        return f"@@CODE{idx}@@"

    s = re.sub(r"`([^`]+)`", stash_code, text)
    link_tokens: list[str] = []

    def stash_img(m: re.Match[str]) -> str:
        alt = html.escape(m.group(1))
        src = html.escape(_rewrite_report_url(m.group(2)))
        idx = len(link_tokens)
        link_tokens.append(
            f'<figure class="figure-box" style="margin:18px 0;">'
            f'<img src="{src}" alt="{alt}" />'
            f'<figcaption class="figure-caption">{alt}</figcaption>'
            f"</figure>"
        )
        return f"@@LINK{idx}@@"

    def stash_link(m: re.Match[str]) -> str:
        label = m.group(1)
        url = _rewrite_report_url(m.group(2))
        ext = url.startswith(("http://", "https://"))
        attrs = ' target="_blank" rel="noopener noreferrer"' if ext else ""
        label_html = html.escape(label)
        label_html = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", label_html)
        label_html = re.sub(r"@@CODE(\d+)@@", lambda cm: code_tokens[int(cm.group(1))], label_html)
        idx = len(link_tokens)
        link_tokens.append(f'<a href="{html.escape(url)}"{attrs}>{label_html}</a>')
        return f"@@LINK{idx}@@"

    s = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", stash_img, s)
    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", stash_link, s)
    s = html.escape(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", s)

    for idx, tok in enumerate(link_tokens):
        s = s.replace(f"@@LINK{idx}@@", tok)
    for idx, tok in enumerate(code_tokens):
        s = s.replace(f"@@CODE{idx}@@", tok)
    return s


def _slugify(text: str, seen: dict[str, int]) -> str:
    """Create unique deterministic anchor IDs for report headings."""
    plain = re.sub(r"[`*_]", "", text)
    plain = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", plain)
    slug = re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-") or "section"
    cnt = seen.get(slug, 0)
    seen[slug] = cnt + 1
    return f"sec-{slug}" if cnt == 0 else f"sec-{slug}-{cnt}"


def _parse_table_alignments(sep_line: str) -> list[str]:
    """Parse GitHub pipe-table separator alignment markers (:---, :---:, ---:)."""
    aligns: list[str] = []
    for cell in sep_line.strip().strip("|").split("|"):
        c = cell.strip()
        if c.startswith(":") and c.endswith(":"):
            aligns.append("center")
        elif c.endswith(":"):
            aligns.append("right")
        else:
            aligns.append("left")
    return aligns


def render_markdown_to_report_html(md_text: str, title: str, tag: str, raw_filename: str) -> str:
    """Convert a Markdown report into a styled HTML document with sticky TOC, print & back-nav."""
    lines = md_text.splitlines()
    out: list[str] = []
    toc_items: list[tuple[int, str, str]] = []
    seen_slugs: dict[str, int] = {}
    i = 0
    n = len(lines)

    def is_table_sep(line: str) -> bool:
        stripped = line.strip()
        return stripped.startswith("|") and set(stripped.replace("|", "").replace(":", "").replace("-", "").strip()) == set()

    def split_pipe_row(line: str) -> list[str]:
        # Handle escaped \| inside markdown tables cleanly
        raw = line.strip().strip("|")
        cells = re.split(r"(?<!\\)\|", raw)
        return [c.replace(r"\|", "|").strip() for c in cells]

    def parse_list(start_idx: int) -> tuple[str, int]:
        """Parse possibly nested unordered/ordered lists by indentation depth."""
        list_items: list[tuple[int, str, str]] = []
        idx = start_idx
        while idx < n:
            raw_ln = lines[idx]
            st = raw_ln.strip()
            if not st:
                # Allow single blank lines between items of the same list (e.g. 1. ... [blank] 2. ...)
                if idx + 1 < n and list_items:
                    nxt = lines[idx + 1]
                    root_tag = list_items[0][1]
                    continues_same = (
                        bool(re.match(r"^\s{2,}[-*]\s+", nxt))
                        or (root_tag == "ol" and bool(re.match(r"^\d+\.\s+", nxt)))
                        or (root_tag == "ul" and bool(re.match(r"^[-*]\s+", nxt)))
                    )
                    if continues_same:
                        idx += 1
                        continue
                break
            m_ul = re.match(r"^(\s*)[-*]\s+(.*)$", raw_ln)
            m_ol = re.match(r"^(\s*)(\d+)\.\s+(.*)$", raw_ln)
            if m_ul:
                list_items.append((len(m_ul.group(1)), "ul", m_ul.group(2).strip()))
                idx += 1
            elif m_ol:
                list_items.append((len(m_ol.group(1)), "ol", m_ol.group(3).strip()))
                idx += 1
            elif raw_ln.startswith("  ") and list_items:
                prev_ind, prev_tag, prev_txt = list_items[-1]
                list_items[-1] = (prev_ind, prev_tag, f"{prev_txt} {st}")
                idx += 1
            else:
                break

        stack: list[tuple[int, str]] = []
        buf: list[str] = []
        for indent, tag_name, item_text in list_items:
            if not stack:
                buf.append(f"<{tag_name}>")
                stack.append((indent, tag_name))
            elif indent > stack[-1][0]:
                buf.append(f"<{tag_name}>")
                stack.append((indent, tag_name))
            else:
                while stack and indent < stack[-1][0]:
                    _, closed_tag = stack.pop()
                    buf.append(f"</li></{closed_tag}>")
                if stack and stack[-1][1] != tag_name:
                    _, closed_tag = stack.pop()
                    buf.append(f"</li></{closed_tag}><{tag_name}>")
                    stack.append((indent, tag_name))
                elif stack:
                    buf.append("</li>")
                else:
                    buf.append(f"<{tag_name}>")
                    stack.append((indent, tag_name))
            buf.append(f"<li>{_format_inline_md(item_text)}")

        while stack:
            _, closed_tag = stack.pop()
            buf.append(f"</li></{closed_tag}>")
        return "".join(buf), idx

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        if stripped.startswith("```"):
            code_lines: list[str] = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(html.escape(lines[i]))
                i += 1
            i += 1
            out.append("<pre><code>" + "\n".join(code_lines) + "</code></pre>")
            continue

        if stripped in ("---", "***", "___"):
            out.append("<hr />")
            i += 1
            continue

        hm = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if hm:
            lvl = min(4, len(hm.group(1)))
            h_text = hm.group(2).strip()
            slug = _slugify(h_text, seen_slugs)
            if lvl in (2, 3):
                plain_toc = re.sub(r"[`*_]", "", re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", h_text))
                toc_items.append((lvl, slug, plain_toc))
            out.append(f'<h{lvl} id="{slug}">{_format_inline_md(h_text)}</h{lvl}>')
            i += 1
            continue

        if stripped.startswith(">"):
            bq_lines: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                bq_lines.append(re.sub(r"^>\s?", "", lines[i].strip()))
                i += 1
            joined = " ".join(x for x in bq_lines if x).strip()
            joined = re.sub(r"^\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\s*", r"**\1:** ", joined)
            out.append(f'<blockquote class="pull-quote">{_format_inline_md(joined)}</blockquote>')
            continue

        if stripped.startswith("|") and i + 1 < n and is_table_sep(lines[i + 1]):
            headers = split_pipe_row(stripped)
            aligns = _parse_table_alignments(lines[i + 1])
            i += 2
            rows_html: list[str] = []
            while i < n and lines[i].strip().startswith("|"):
                cells = split_pipe_row(lines[i])
                tds = []
                for c_idx, c_val in enumerate(cells):
                    al = aligns[c_idx] if c_idx < len(aligns) else "left"
                    cls = ' class="num"' if al == "right" else (' style="text-align:center;"' if al == "center" else "")
                    tds.append(f"<td{cls}>{_format_inline_md(c_val)}</td>")
                rows_html.append(f"<tr>{''.join(tds)}</tr>")
                i += 1
            ths = []
            for c_idx, h_val in enumerate(headers):
                al = aligns[c_idx] if c_idx < len(aligns) else "left"
                cls = ' class="num"' if al == "right" else (' style="text-align:center;"' if al == "center" else "")
                ths.append(f"<th{cls}>{_format_inline_md(h_val)}</th>")
            out.append(
                f'<div class="table-wrap" style="margin:16px 0;">'
                f'<table><thead><tr>{"".join(ths)}</tr></thead>'
                f'<tbody>{"".join(rows_html)}</tbody></table></div>'
            )
            continue

        if re.match(r"^\s*[-*]\s+", line) or re.match(r"^\s*\d+\.\s+", line):
            list_html, i = parse_list(i)
            out.append(list_html)
            continue

        para_lines: list[str] = []
        while i < n:
            cur_raw = lines[i]
            cur_s = cur_raw.strip()
            if (
                not cur_s
                or cur_s.startswith(("#", ">", "```", "|"))
                or cur_s in ("---", "***", "___")
                or re.match(r"^\s*[-*]\s+", cur_raw)
                or re.match(r"^\s*\d+\.\s+", cur_raw)
            ):
                break
            para_lines.append(cur_s)
            i += 1
        out.append(f'<p>{_format_inline_md(" ".join(para_lines))}</p>')

    toc_links = "".join(
        f'<a class="toc-link toc-l{lvl}" href="#{slug}">{html.escape(label)}</a>'
        for lvl, slug, label in toc_items
    )
    toc_sidebar = (
        '<aside class="report-toc no-print">'
        '  <div class="card">'
        '    <div class="eyebrow" style="margin-bottom:8px;">Contents</div>'
        f'    <nav aria-label="Table of contents">{toc_links}</nav>'
        "  </div>"
        "</aside>"
        if toc_items
        else ""
    )

    body_html = "\n".join(out)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(title)} · TTSD K–5 Audit</title>
  <link rel="stylesheet" href="../assets/styles.css" />
</head>
<body>
  <header class="site-header">
    <div class="nav-inner">
      <a class="brand" href="../index.html">
        <span class="brand-mark">AR</span>
        <span>TTSD K–5 Audit<span class="brand-sub">Published Audit Report</span></span>
      </a>
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;" class="no-print">
        <a class="btn btn-sm" href="../reports.html">&larr; Back to Evidence &amp; Data</a>
        <a class="btn btn-sm" href="../index.html">Executive Overview</a>
        <a class="btn btn-sm" href="{html.escape(raw_filename)}" download>Download Raw .md</a>
        <button type="button" class="btn btn-sm btn-primary" onclick="window.print()">Print Report</button>
      </div>
    </div>
  </header>
  <main class="band">
    <div class="container report-shell">
      {toc_sidebar}
      <article class="card report-article">
        <span class="badge badge-info" style="margin-bottom:10px;">{html.escape(tag)}</span>
        {body_html}
      </article>
    </div>
  </main>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# Static Assets, CSS, JS & HTML Builders (Zero External CDNs)
# ---------------------------------------------------------------------------

def _build_styles_css() -> str:
    """Return zero-CDN responsive editorial design system with light/dark theme tokens."""
    return r""":root {
  --bg: #ffffff;
  --surface: #f8f9fa;
  --surface-2: #f1f3f4;
  --surface-blue: #f4f8fe;
  --card-bg: #ffffff;
  --header-bg: rgba(255, 255, 255, 0.96);
  --input-bg: #ffffff;
  --hero-bg: linear-gradient(180deg, #f8fbff 0%, #ffffff 100%);
  --map-bg: #f8f9fa;
  --map-label-halo: rgba(255, 255, 255, 0.92);
  --featured-bg: linear-gradient(180deg, #f4f8fe 0%, #ffffff 42%);
  --danger-bg: linear-gradient(180deg, #fef5f4 0%, #ffffff 44%);
  --ink: #202124;
  --ink-2: #3c4043;
  --muted: #5f6368;
  --border: #dadce0;
  --border-light: #e8eaed;
  --blue: #1a73e8;
  --blue-hover: #1557b0;
  --blue-tint: #e8f0fe;
  --blue-border: #aecbfa;
  --blue-ink: #174ea6;
  --green: #137333;
  --green-tint: #e6f4ea;
  --amber: #b06000;
  --amber-tint: #fef7e0;
  --red: #c5221f;
  --red-tint: #fce8e6;
  --red-border: #f28b82;
  --slate: #3c4043;
  --slate-tint: #f1f3f4;
  --chart-blue: #1a73e8;
  --chart-cyan: #0097a7;
  --chart-green: #188038;
  --chart-amber: #e37400;
  --chart-red: #d93025;
  --chart-purple: #8430ce;
  --shadow-sm: 0 1px 2px rgba(60, 64, 67, 0.08), 0 1px 3px 1px rgba(60, 64, 67, 0.05);
  --shadow-md: 0 4px 12px rgba(60, 64, 67, 0.14), 0 1px 3px rgba(60, 64, 67, 0.08);
  --shadow-lg: 0 12px 32px rgba(32, 33, 36, 0.18), 0 2px 6px rgba(32, 33, 36, 0.08);
  --radius: 10px;
  --radius-sm: 6px;
  --font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  --font-serif: Charter, Georgia, "Times New Roman", serif;
  --font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
}

*, *::before, *::after { box-sizing: border-box; }
html { scroll-behavior: smooth; -webkit-font-smoothing: antialiased; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--ink);
  font-family: var(--font-sans);
  font-size: 15px;
  line-height: 1.6;
}
.tabular { font-variant-numeric: tabular-nums; }
a { color: var(--blue); text-decoration: none; }
a:hover { text-decoration: underline; }
h1, h2, h3, h4 {
  margin: 0 0 0.5rem;
  color: var(--ink);
  letter-spacing: -0.015em;
  line-height: 1.24;
}
h1 { font-size: clamp(1.7rem, 2.9vw, 2.4rem); font-weight: 700; }
h2 { font-size: clamp(1.25rem, 2.1vw, 1.65rem); font-weight: 700; }
h3 { font-size: 1.05rem; font-weight: 600; }
p { margin: 0 0 0.85rem; color: var(--ink-2); }
code {
  font-family: var(--font-mono);
  font-size: 0.88em;
  background: var(--surface-2);
  padding: 1px 5px;
  border-radius: 4px;
}

.container { max-width: 1240px; margin: 0 auto; padding: 0 20px; }
.band { padding: 38px 0; border-bottom: 1px solid var(--border-light); }
.band-surface { background: var(--surface); }
.band-hero { padding: 34px 0 38px; background: var(--hero-bg); border-bottom: 1px solid var(--border); }

.eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--blue-ink);
  margin-bottom: 8px;
}
.standfirst {
  font-family: var(--font-serif);
  font-size: clamp(1.04rem, 1.4vw, 1.2rem);
  line-height: 1.58;
  color: var(--ink-2);
  max-width: 100%;
}
.pull-quote {
  font-family: var(--font-serif);
  font-size: 1.02rem;
  line-height: 1.55;
  color: var(--ink);
  border-left: 3px solid var(--blue);
  background: var(--surface);
  padding: 12px 16px;
  border-radius: 0 var(--radius-sm) var(--radius-sm) 0;
  margin: 12px 0;
}

/* Sticky Navigation */
.site-header {
  position: sticky;
  top: 0;
  z-index: 60;
  background: var(--header-bg);
  backdrop-filter: blur(8px);
  border-bottom: 1px solid var(--border);
}
.nav-inner {
  max-width: 1360px;
  margin: 0 auto;
  padding: 0 12px;
  min-height: 62px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}
.brand {
  display: inline-flex;
  align-items: center;
  gap: 9px;
  color: var(--ink);
  font-weight: 700;
  font-size: 14px;
  white-space: nowrap;
  flex-shrink: 0;
}
.brand:hover { text-decoration: none; }
.brand-mark {
  width: 28px;
  height: 28px;
  border-radius: 7px;
  background: var(--blue);
  color: #ffffff;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-weight: 800;
  font-size: 13px;
}
.brand-sub {
  font-size: 10.5px;
  font-weight: 600;
  color: var(--muted);
  display: block;
  line-height: 1.1;
}
.nav-links { display: flex; align-items: center; gap: 2px; flex-wrap: nowrap; }
.nav-link {
  padding: 19px 4px 17px;
  font-size: 12px;
  font-weight: 600;
  color: var(--muted);
  border-bottom: 2.5px solid transparent;
  white-space: nowrap;
}
.nav-link:hover { color: var(--ink); text-decoration: none; }
.nav-link.active { color: var(--blue); border-bottom-color: var(--blue); }
.nav-actions { display: flex; align-items: center; gap: 4px; flex-shrink: 0; }

.btn-es {
  border: 1px solid var(--blue-border);
  background: var(--blue-tint);
  color: var(--blue-ink);
  font-family: var(--font-sans);
  font-size: 11px;
  font-weight: 700;
  padding: 4px 8px;
  border-radius: 999px;
  cursor: pointer;
  white-space: nowrap;
}

.mobile-menu-btn {
  display: none;
  border: 1px solid var(--border);
  background: var(--card-bg);
  color: var(--ink);
  border-radius: var(--radius-sm);
  padding: 5px 10px;
  font-weight: 600;
  font-size: 12.5px;
  cursor: pointer;
}

.tech-detail,
.tech-inline { display: none; }

/* Grids & Cards */
.grid-2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; }
.grid-3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }
.grid-4 { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; }
.split-layout { display: grid; grid-template-columns: minmax(0, 1.3fr) minmax(0, 1fr); gap: 22px; align-items: start; }
.split-map { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(0, 0.95fr); gap: 20px; align-items: start; }

.card {
  background: var(--card-bg);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 18px 20px;
  box-shadow: var(--shadow-sm);
}
.card-subtle {
  background: var(--surface);
  border: 1px solid var(--border-light);
  border-radius: var(--radius);
  padding: 14px 16px;
}
.card-interactive { transition: box-shadow 0.16s ease, border-color 0.16s ease, transform 0.16s ease; }
.card-interactive:hover { box-shadow: var(--shadow-md); border-color: var(--blue-border); transform: translateY(-1px); }
.card-featured { border-color: var(--blue); background: var(--featured-bg); }
.card-danger { border-color: var(--red-border); background: var(--danger-bg); }

/* Buttons & Pills */
.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  font-family: var(--font-sans);
  font-size: 13.5px;
  font-weight: 600;
  padding: 8px 14px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border);
  background: var(--card-bg);
  color: var(--ink);
  cursor: pointer;
  text-decoration: none;
}
.btn:hover { background: var(--surface-2); text-decoration: none; }
.btn-primary { background: var(--blue); border-color: var(--blue); color: #ffffff; }
.btn-primary:hover { background: var(--blue-hover); border-color: var(--blue-hover); color: #ffffff; }
.btn-sm { font-size: 12px; padding: 5px 10px; }

.pill-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  border: 1px solid var(--border);
  background: var(--card-bg);
  color: var(--ink-2);
  font-family: var(--font-sans);
  font-size: 12px;
  font-weight: 600;
  padding: 5px 11px;
  border-radius: 999px;
  cursor: pointer;
}
.pill-btn:hover { background: var(--surface-2); }
.pill-btn.active { background: var(--blue-tint); border-color: var(--blue-border); color: var(--blue-ink); }

.badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 11.5px;
  font-weight: 700;
  padding: 3px 9px;
  border-radius: 999px;
  white-space: nowrap;
  line-height: 1.3;
}
.badge-ok { background: var(--green-tint); color: var(--green); }
.badge-warn { background: var(--amber-tint); color: var(--amber); }
.badge-err { background: var(--red-tint); color: var(--red); }
.badge-info { background: var(--blue-tint); color: var(--blue-ink); }
.badge-neutral { background: var(--slate-tint); color: var(--slate); }

.cite-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 1px solid var(--blue-border);
  background: var(--blue-tint);
  color: var(--blue-ink);
  font-family: var(--font-sans);
  font-size: 11px;
  font-weight: 700;
  padding: 1px 8px;
  border-radius: 999px;
  cursor: pointer;
  margin: 0 2px;
  line-height: 1.5;
}
.cite-chip::before { content: "§"; font-weight: 800; opacity: 0.78; }

.callout-v4 {
  background: var(--surface-blue);
  border: 1px solid var(--blue-border);
  border-left: 4px solid var(--blue);
  border-radius: var(--radius);
  padding: 14px 18px;
  font-size: 13.5px;
  color: var(--ink-2);
}

.kpi-val {
  font-size: clamp(1.5rem, 2.3vw, 2.05rem);
  font-weight: 800;
  line-height: 1.15;
  font-variant-numeric: tabular-nums;
  margin: 6px 0 4px;
}
.text-ok { color: var(--green); }
.text-warn { color: var(--amber); }
.text-err { color: var(--red); }
.text-blue { color: var(--blue); }
.text-muted { color: var(--muted); }

/* Tables */
.table-wrap { overflow-x: auto; border: 1px solid var(--border); border-radius: var(--radius); background: var(--card-bg); }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th, td { padding: 9px 11px; border-bottom: 1px solid var(--border-light); text-align: left; vertical-align: top; }
th { background: var(--surface); color: var(--ink); font-weight: 700; font-size: 12px; white-space: nowrap; }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
tbody tr:last-child td { border-bottom: 0; }
tbody tr.clickable-row { cursor: pointer; }
tbody tr.clickable-row:hover { background: var(--surface-blue); }
tbody tr.row-selected { background: var(--blue-tint); }

/* Inputs */
select, input[type="text"], input[type="search"] {
  font-family: var(--font-sans);
  font-size: 13.5px;
  color: var(--ink);
  background: var(--input-bg);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  padding: 7px 10px;
}
input[type="range"] { width: 100%; accent-color: var(--blue); cursor: pointer; }

/* Tabs */
.tabs-bar { display: flex; gap: 6px; border-bottom: 1px solid var(--border); margin-bottom: 18px; flex-wrap: wrap; }
.tab-btn {
  border: 0;
  border-bottom: 2.5px solid transparent;
  background: transparent;
  font-family: var(--font-sans);
  font-size: 13.5px;
  font-weight: 600;
  color: var(--muted);
  padding: 10px 13px;
  cursor: pointer;
}
.tab-btn:hover { color: var(--ink); }
.tab-btn.active { color: var(--blue); border-bottom-color: var(--blue); }
.tab-panel.hidden { display: none; }

/* Figures */
.figure-box { background: var(--card-bg); border: 1px solid var(--border); border-radius: var(--radius); padding: 12px; box-shadow: var(--shadow-sm); margin: 0; }
.figure-box img { display: block; width: 100%; height: auto; border-radius: 6px; cursor: zoom-in; background: #ffffff; }
.figure-caption { font-size: 12.5px; color: var(--muted); margin-top: 8px; line-height: 1.45; }

/* Overlays */
.cite-popover {
  position: fixed;
  z-index: 120;
  width: min(370px, calc(100vw - 24px));
  background: var(--card-bg);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: var(--shadow-lg);
  padding: 14px 16px;
  font-size: 13px;
}
.cite-popover.hidden { display: none; }

.hover-tooltip {
  position: fixed;
  z-index: 130;
  pointer-events: none;
  background: rgba(15, 23, 42, 0.95);
  color: #f8fafc;
  padding: 8px 11px;
  border-radius: 6px;
  font-size: 12px;
  line-height: 1.45;
  max-width: 290px;
  box-shadow: var(--shadow-md);
}
.hover-tooltip.hidden { display: none; }

.drawer-backdrop {
  position: fixed;
  inset: 0;
  z-index: 140;
  background: rgba(15, 23, 42, 0.55);
  display: flex;
  justify-content: flex-end;
}
.drawer-backdrop.hidden { display: none; }
.drawer-panel { width: min(540px, 100vw); height: 100%; background: var(--card-bg); box-shadow: var(--shadow-lg); overflow-y: auto; padding: 24px; }

.lightbox-backdrop {
  position: fixed;
  inset: 0;
  z-index: 150;
  background: rgba(15, 23, 42, 0.88);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
}
.lightbox-backdrop.hidden { display: none; }
.lightbox-card { background: var(--card-bg); border-radius: var(--radius); max-width: 1080px; width: 100%; max-height: 92vh; overflow: auto; padding: 18px 20px; box-shadow: var(--shadow-lg); }
.lightbox-card img { width: 100%; height: auto; border-radius: 6px; background: #ffffff; }

.toast {
  position: fixed;
  bottom: 22px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 160;
  background: var(--ink);
  color: var(--bg);
  padding: 9px 16px;
  border-radius: 999px;
  font-size: 13px;
  font-weight: 600;
  box-shadow: var(--shadow-md);
}
.toast.hidden { display: none; }

/* Accordion & Timer */
.accordion-item { background: var(--card-bg); border: 1px solid var(--border); border-radius: var(--radius); margin-bottom: 10px; overflow: hidden; }
.accordion-trigger {
  width: 100%;
  text-align: left;
  background: var(--card-bg);
  border: 0;
  padding: 13px 16px;
  font-family: var(--font-sans);
  font-size: 14px;
  font-weight: 600;
  color: var(--ink);
  cursor: pointer;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}
.accordion-trigger:hover { background: var(--surface); }
.accordion-body { padding: 12px 16px 14px; border-top: 1px solid var(--border-light); color: var(--ink-2); font-size: 14px; }
.accordion-body.hidden { display: none; }

.timer-box { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 14px 16px; }
.timer-digits { font-size: 2rem; font-weight: 800; font-variant-numeric: tabular-nums; }
.timer-bar-bg { height: 7px; border-radius: 999px; background: var(--border-light); overflow: hidden; margin-top: 10px; }
.timer-bar-fill { height: 100%; background: var(--blue); transition: width 0.25s linear, background 0.2s ease; }

.ext-badge, .int-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
  white-space: nowrap;
}
.ext-badge { background: var(--blue-tint); color: var(--blue-ink); border: 1px solid var(--blue-border); }
.int-badge { background: var(--surface-2); color: var(--ink-2); border: 1px solid var(--border); }

.how-to-box {
  background: var(--card-bg);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 16px 20px;
  margin-bottom: 16px;
  box-shadow: var(--shadow-sm);
}
.try-btn {
  border: 1px solid var(--blue-border);
  background: var(--surface-blue);
  color: var(--blue-ink);
  font-family: var(--font-sans);
  font-size: 12px;
  font-weight: 700;
  padding: 6px 11px;
  border-radius: 999px;
  cursor: pointer;
}
.term-chip {
  border: 0;
  background: transparent;
  padding: 0;
  font: inherit;
  color: var(--blue-ink);
  border-bottom: 1.5px dotted var(--blue);
  cursor: pointer;
}

/* Rendered Report Shell + Sticky TOC */
.report-shell {
  display: grid;
  grid-template-columns: 270px minmax(0, 1fr);
  gap: 24px;
  align-items: start;
}
.report-toc { position: sticky; top: 80px; max-height: calc(100vh - 100px); overflow-y: auto; }
.toc-link {
  display: block;
  font-size: 12.5px;
  color: var(--muted);
  padding: 4px 0;
  border-left: 2px solid transparent;
  padding-left: 8px;
  line-height: 1.35;
}
.toc-link:hover { color: var(--ink); border-left-color: var(--blue); text-decoration: none; }
.toc-l3 { padding-left: 18px; font-size: 12px; }
.report-article { padding: 28px 32px; min-width: 0; }
.report-article h1 { font-size: 1.8rem; margin-bottom: 0.75rem; }
.report-article h2 { font-size: 1.32rem; margin-top: 1.8rem; padding-top: 1rem; border-top: 1px solid var(--border-light); }
.report-article h3 { font-size: 1.06rem; margin-top: 1.2rem; }
.report-article ul, .report-article ol { padding-left: 22px; color: var(--ink-2); margin: 0.5rem 0 0.9rem; }
.report-article li { margin-bottom: 0.35rem; }
.report-article pre { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-sm); padding: 12px 14px; overflow-x: auto; font-size: 12.5px; }
.report-article hr { border: 0; border-top: 1px solid var(--border-light); margin: 1.4rem 0; }

.site-footer { background: var(--surface); border-top: 1px solid var(--border); padding: 28px 0; font-size: 13px; color: var(--muted); }
.footer-grid { display: flex; justify-content: space-between; flex-wrap: wrap; gap: 16px; align-items: center; }
.hidden { display: none !important; }

@media (max-width: 1420px) {
  .nav-link { font-size: 11.5px; padding: 19px 3px 17px; }
}

@media (max-width: 1280px) {
  .mobile-menu-btn { display: inline-flex; align-items: center; justify-content: center; }
  .nav-inner { flex-wrap: wrap; padding-top: 10px; padding-bottom: 10px; gap: 8px; }
  .nav-actions { margin-left: auto; gap: 6px; }
  .nav-links { order: 10; display: none; width: 100%; padding: 8px 0 4px; border-top: 1px solid var(--border-light); margin-top: 4px; }
  .nav-links.open { display: flex; flex-direction: column; align-items: center; gap: 4px; }
  .nav-link { width: min(100%, 340px); text-align: center; padding: 9px 14px; border-bottom: 0; border-radius: 8px; font-size: 13.5px; }
  .nav-link.active { background: var(--blue-tint); }
}

@media (max-width: 1180px) {
  .grid-4 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .grid-3 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .split-layout, .split-map, .report-shell { grid-template-columns: 1fr; }
  .report-toc { position: static; max-height: none; }
}

@media (max-width: 640px) {
  .grid-4, .grid-3, .grid-2 { grid-template-columns: 1fr; }
  .band { padding: 26px 0; }
  .brand { gap: 7px; font-size: 13px; }
  .brand-sub { font-size: 9.5px; }
}

@media print {
  .site-header, .nav-actions, .btn-es, .cite-popover,
  .hover-tooltip, .drawer-backdrop, .lightbox-backdrop, .toast,
  .report-toc, .no-print { display: none !important; }
  body { font-size: 11pt; color: #000000; background: #ffffff; }
  .report-shell { grid-template-columns: 1fr; }
  .band { padding: 12px 0; border-bottom: 1px solid #cccccc; }
  .card { box-shadow: none; border: 1px solid #cccccc; background: #ffffff; }
}
"""


def _build_site_js() -> str:
    """Return shared UI chrome, overlays, and scoped page controllers."""
    return r"""/* TTSD K-5 Audit Website Controller (Zero CDN / Offline Safe) */
(function () {
  var NAV_PAGES = [
    { href: "index.html", label: "Overview" },
    { href: "forecast.html", label: "Forecast" },
    { href: "map.html", label: "Maps & Walk Zones" },
    { href: "options.html", label: "Scenario Lab" },
    { href: "factcheck.html", label: "Fact-Check" },
    { href: "action.html", label: "FAQ" },
    { href: "reports.html", label: "Evidence & Data" }
  ];

  var OPTION_META = {
    Status_Quo_Baseline: {
      name: "Do Nothing",
      family: "Baseline",
      shortDesc: "Keep all 11 schools and current 2026–27 boundaries unchanged.",
      summary: "Keep all 11 schools and today’s boundary lines unchanged through 2031–32."
    },
    Option_0_TTSD_Proposed_B2: {
      name: "Option 0 - District Proposal",
      family: "District Closure",
      shortDesc: "Close Alberta Rider in 2028–29 (34% Art Rutkin / 66% Deer Creek), convert Metzger & Bridgeport into Dual-Language-only hubs, and move 8 zones.",
      summary: "Close Alberta Rider in 2028–29 (shifting kids 34% to Art Rutkin and 66% to Deer Creek), convert Metzger & Bridgeport into Dual-Language-only hubs, move 8 boundary zones districtwide, keep Kingston Terrace at Deer Creek, and host Durham & Bridgeport construction."
    },
    Option_1_North_of_Beef_Bend: {
      name: "Option 1 - Recommendation",
      family: "Keep All 11 Open",
      shortDesc: "Keep all 11 schools open without Dual-Language-only hubs. Move homes north of Beef Bend Rd to Alberta Rider and Tualatin homes east of 99W to Tualatin ES; keep SW 130th Ter and all 1,577 Kingston Terrace homes in Deer Creek.",
      summary: "Keep all 11 schools open without Dual-Language-only conversions. Move 49 streets strictly north of SW Beef Bend Rd (618 homes) to Alberta Rider and 41 Tualatin streets east of Hwy 99W (458 homes, 0 lost walk zones) to Tualatin ES—keeping Deer Creek ES, SW 130th Ter, and all 1,577 Kingston Terrace homes in Deer Creek."
    },
    Option_1_Keep_AR_West_Redraw: {
      name: "Option 1 (KT Growth Test)",
      family: "Keep All 11 Open",
      shortDesc: "Earlier conceptual growth test routing 75% of Kingston Terrace new homes to AR.",
      summary: "Earlier conceptual test routing 75% of Kingston Terrace growth to Alberta Rider."
    },
    Option_1b_West_Redraw_Plus_TWI: {
      name: "Option 1b - Keep AR + Dual-Language Hubs",
      family: "Other Stress Tests",
      shortDesc: "Keep all 11 schools open, but also convert Metzger & Bridgeport into Dual-Language-only hubs (-$11.74M busing; 53.5% walking).",
      summary: "Stress test keeping all 11 schools open while also adopting TTSD’s Metzger and Bridgeport Dual-Language-only magnet conversions—cutting district walk zones to 53.5% and adding 15.44 extra bus routes."
    },
    Option_2_Mothball_Swing_Reopen: {
      name: "Option 2 - 2-Yr Construction Swing",
      family: "Temporary Swing",
      shortDesc: "Host Durham (2028–29) and Bridgeport (2029–30) construction at Alberta Rider to save $2.5M in portables, keep the building, and reopen it in 2030–31.",
      summary: "Use Alberta Rider temporarily for Durham (2028–29) and Bridgeport (2029–30) construction to save $2.5M in portables, keep the building, and reopen Alberta Rider in 2030–31."
    },
    Option_3a_With_B2_Cascade: {
      name: "Option 3a - 50/50 Split + Portables + East",
      family: "50/50 Split Tests",
      shortDesc: "Close Alberta Rider, split students 50/50 between Art Rutkin and Deer Creek with Deer Creek’s 75 portable seats kept, plus east-side changes.",
      summary: "Close Alberta Rider in 2028–29, split its students 50/50 between Art Rutkin and Deer Creek while keeping Deer Creek’s 75 portable seats, and keep all east-side boundary changes."
    },
    Option_3b_Direct_West_No_Cascade: {
      name: "Option 3b - 50/50 Split + Portables Only",
      family: "50/50 Split Tests",
      shortDesc: "Close Alberta Rider, split students 50/50 between Art Rutkin and Deer Creek with Deer Creek’s 75 portable seats kept, and skip east-side changes.",
      summary: "Close Alberta Rider in 2028–29, split its students 50/50 between Art Rutkin and Deer Creek while keeping Deer Creek’s 75 portable seats, with no east-side boundary changes."
    },
    Option_4_Alt_Closure_Mary_Woodward: {
      name: "Option 4 - Close 1979 Woodward",
      family: "Alt. Closure Test",
      shortDesc: "Close older Mary Woodward instead (50% AR / 30% C.F. Tigard / 20% Art Rutkin); fails because it strands $25M promised in the May 2025 voter bond.",
      summary: "Close 1979 Mary Woodward in 2028–29 (splitting students 50% to Alberta Rider, 30% to C.F. Tigard, 20% to Art Rutkin); fails because it strands $25M promised in the May 2025 voter bond."
    },
    Option_5A_Trigger_West_Redraw: {
      name: "Option 5A - Pause & Verify",
      family: "Wait & Verify",
      shortDesc: "Hold today’s lines until TTSD releases its 3,953 model and 2026–28 home builds are verified, then apply Option 1 boundaries if growth hits >=60%.",
      summary: "Pause through 2028–29 until TTSD releases its unpublished model and real homebuilding is verified; then apply Option 1’s North of Beef Bend and Tualatin East of 99W boundaries instead of closing."
    },
    Option_5B_Trigger_Closure: {
      name: "Option 5B - Pause & Close If Stalled",
      family: "Wait & Verify",
      shortDesc: "Hold today’s lines through 2028–29; carry out TTSD’s delayed closure in 2030–31 only if Kingston Terrace building stalls below 40%.",
      summary: "Pause through 2028–29; carry out delayed closure with districtwide boundary shifts in 2030–31 only if Kingston Terrace construction stalls below 40%."
    }
  };

  var ESC_MAP = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
  function esc(str) {
    return String(str == null ? "" : str).replace(/[&<>"']/g, function (ch) {
      return ESC_MAP[ch];
    });
  }

  function fmtUsdM(v) {
    var n = Number(v || 0);
    var m = n / 1e6;
    if (m > 0.004) return "+$" + Math.abs(m).toFixed(2) + "M";
    if (m < -0.004) return "-$" + Math.abs(m).toFixed(2) + "M";
    return "$0.00M";
  }

  function fmtUsd(v) {
    var n = Number(v || 0);
    var abs = Math.abs(Math.round(n));
    return (n < 0 ? "-$" : "$") + abs.toLocaleString("en-US");
  }

  function utilBadgeClass(u) {
    if (u >= 100) return "badge badge-err";
    if (u >= 95) return "badge badge-warn";
    if (u >= 85) return "badge badge-info";
    return "badge badge-ok";
  }

  function utilColor(u) {
    if (u >= 100) return "var(--chart-red)";
    if (u >= 95) return "var(--chart-amber)";
    if (u >= 85) return "var(--chart-cyan)";
    return "var(--chart-blue)";
  }

  function verdictBadgeClass(verdict) {
    if (verdict === "verified") return "badge badge-ok";
    if (verdict === "discrepancy") return "badge badge-err";
    if (verdict === "unverifiable_publicly" || verdict === "unverifiable") return "badge badge-neutral";
    return "badge badge-warn";
  }

  function verdictLabel(verdict) {
    var map = {
      verified: "Exact Match",
      verified_with_caveat: "Needs Context",
      discrepancy: "Data Mismatch",
      unverifiable_publicly: "Not Released Publicly"
    };
    return map[verdict] || verdict;
  }

  function showToast(msg) {
    var el = document.getElementById("site-toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "site-toast";
      el.className = "toast hidden";
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.classList.remove("hidden");
    clearTimeout(el._timer);
    el._timer = setTimeout(function () { el.classList.add("hidden"); }, 2200);
  }

  function fallbackCopy(text) {
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.left = "-9999px";
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand("copy"); } catch (e) {}
    document.body.removeChild(ta);
  }

  function copyText(text, btnEl) {
    var done = function () {
      showToast("Copied to clipboard");
      if (btnEl) {
        var orig = btnEl.getAttribute("data-orig-text") || btnEl.textContent;
        btnEl.setAttribute("data-orig-text", orig);
        btnEl.textContent = "Copied!";
        clearTimeout(btnEl._copyTimer);
        btnEl._copyTimer = setTimeout(function () { btnEl.textContent = orig; }, 1600);
      }
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done).catch(function () { fallbackCopy(text); done(); });
    } else {
      fallbackCopy(text);
      done();
    }
  }

  function mountQaAccordion(items, listId, searchId, toggleId) {
    var list = document.getElementById(listId);
    var searchEl = document.getElementById(searchId);
    var toggleEl = document.getElementById(toggleId);
    if (!list) return;
    var qaQuery = "";
    var allExpanded = false;
    function render() {
      var q = qaQuery.trim().toLowerCase();
      var filtered = (items || []).filter(function (item) {
        return !q || (item.num + " " + item.question + " " + item.answer).toLowerCase().indexOf(q) !== -1;
      });
      list.innerHTML = filtered.length ? filtered.map(function (item, idx) {
        var open = allExpanded || idx < 2;
        return (
          '<div class="accordion-item">' +
          '  <button type="button" class="accordion-trigger" aria-expanded="' + (open ? "true" : "false") + '">' +
          '    <span><span class="badge badge-info" style="margin-right:8px;">' + esc(item.num) + "</span>" + esc(item.question) + "</span>" +
          '    <span class="text-muted" style="font-size:18px;line-height:1;">' + (open ? "&minus;" : "+") + "</span>" +
          "  </button>" +
          '  <div class="accordion-body' + (open ? "" : " hidden") + '"><p style="margin:0;">' + esc(item.answer) + "</p></div>" +
          "</div>"
        );
      }).join("") : '<div class="card text-muted">No Q&amp;A items match your search.</div>';
      list.querySelectorAll(".accordion-trigger").forEach(function (trig) {
        trig.addEventListener("click", function () {
          var isHidden = trig.nextElementSibling.classList.toggle("hidden");
          trig.setAttribute("aria-expanded", isHidden ? "false" : "true");
          trig.lastElementChild.innerHTML = isHidden ? "+" : "&minus;";
        });
      });
    }
    if (searchEl) searchEl.addEventListener("input", function (e) { qaQuery = e.target.value; render(); });
    if (toggleEl) toggleEl.addEventListener("click", function (e) {
      allExpanded = !allExpanded;
      e.currentTarget.textContent = allExpanded ? "Collapse All" : "Expand All";
      render();
    });
    render();
  }

  function currentFileName() {
    var parts = (window.location.pathname || "").replace(/\/+$/, "").split("/");
    var name = parts[parts.length - 1] || "index.html";
    return name.indexOf(".") === -1 ? name + ".html" : name;
  }

  function renderHeaderFooter() {
    var active = currentFileName();
    var header = document.getElementById("site-header");
    if (header) {
      header.className = "site-header";
      header.innerHTML =
        '<div class="nav-inner">' +
        '  <a class="brand" href="index.html">' +
        '    <span class="brand-mark">AR</span>' +
        '    <span>TTSD K–5 Audit<span class="brand-sub">Public-Data Review · Early-2027 Vote</span></span>' +
        "  </a>" +
        '  <nav class="nav-links" id="nav-links" aria-label="Primary navigation">' +
        NAV_PAGES.map(function (p) {
          return '<a class="nav-link' + (active === p.href ? " active" : "") + '" href="' + p.href + '">' + esc(p.label) + "</a>";
        }).join("") +
        "  </nav>" +
        '  <div class="nav-actions">' +
        '    <button type="button" class="btn-es" id="open-es-btn">Español</button>' +
        '    <button type="button" class="mobile-menu-btn" id="mobile-menu-btn" aria-expanded="false">Menu</button>' +
        "  </div>" +
        "</div>";

      var mBtn = document.getElementById("mobile-menu-btn");
      var nLinks = document.getElementById("nav-links");
      if (mBtn && nLinks) {
        mBtn.addEventListener("click", function () {
          var open = nLinks.classList.toggle("open");
          mBtn.setAttribute("aria-expanded", open ? "true" : "false");
        });
      }

      var esBtn = document.getElementById("open-es-btn");
      if (esBtn) esBtn.addEventListener("click", openSpanishDrawer);
    }

    var footer = document.getElementById("site-footer");
    if (footer) {
      footer.className = "site-footer";
      var nFiles = window.TTSD_DATA && window.TTSD_DATA.manifest_summary ? window.TTSD_DATA.manifest_summary.total_files : 103;
      footer.innerHTML =
        '<div class="container footer-grid">' +
        "  <div>" +
        "    <strong>Independent Public-Data Audit — Tigard-Tualatin School District 23J</strong><br>" +
        "    <span>" + nFiles + " SHA-256 verified public files · 26,881 parcels · 1,696 privacy-clean streets · Zero external CDNs.</span>" +
        "  </div>" +
        '  <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;">' +
        '    <a href="index.html">Overview</a>' +
        '    <a href="forecast.html">Forecast</a>' +
        '    <a href="map.html">Maps &amp; Walk Zones</a>' +
        '    <a href="options.html">Scenario Lab</a>' +
        '    <a href="factcheck.html">Fact-Check</a>' +
        '    <a href="action.html">FAQ</a>' +
        '    <a href="reports.html">Evidence &amp; Data</a>' +
        "  </div>" +
        "</div>";
    }
  }

  function ensureOverlays() {
    if (!document.getElementById("cite-popover")) {
      var pop = document.createElement("div");
      pop.id = "cite-popover";
      pop.className = "cite-popover hidden";
      document.body.appendChild(pop);
    }
    if (!document.getElementById("hover-tooltip")) {
      var tip = document.createElement("div");
      tip.id = "hover-tooltip";
      tip.className = "hover-tooltip hidden";
      document.body.appendChild(tip);
    }
    if (!document.getElementById("glossary-drawer")) {
      var gl = document.createElement("div");
      gl.id = "glossary-drawer";
      gl.className = "drawer-backdrop hidden";
      gl.innerHTML =
        '<div class="drawer-panel" role="dialog" aria-label="Key Terms Explained">' +
        '  <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;margin-bottom:12px;">' +
        '    <div><span class="badge badge-info">Plain-English Glossary</span><h2 style="margin-top:6px;">Key Terms Explained</h2><p class="text-muted" style="font-size:13px;margin:0;">Every statute, agency acronym, and forecast term in plain English.</p></div>' +
        '    <button type="button" class="btn btn-sm" id="close-glossary-btn">Close</button>' +
        "  </div>" +
        '  <input id="glossary-search" type="search" placeholder="Search terms (e.g. ORS, TWI, FCI, SGR)..." style="width:100%;margin-bottom:14px;" />' +
        '  <div id="glossary-drawer-list" style="display:flex;flex-direction:column;gap:10px;"></div>' +
        "</div>";
      document.body.appendChild(gl);
      gl.addEventListener("click", function (e) { if (e.target === gl) gl.classList.add("hidden"); });
      document.getElementById("close-glossary-btn").addEventListener("click", function () { gl.classList.add("hidden"); });
      document.getElementById("glossary-search").addEventListener("input", function (e) { renderGlossaryList(e.target.value); });
    }
    if (!document.getElementById("es-drawer")) {
      var es = document.createElement("div");
      es.id = "es-drawer";
      es.className = "drawer-backdrop hidden";
      es.innerHTML =
        '<div class="drawer-panel" role="dialog" aria-label="Resumen en Español">' +
        '  <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;margin-bottom:14px;">' +
        '    <div><span class="badge badge-info">Resumen en Español</span><h2 id="es-title" style="margin-top:6px;"></h2><p id="es-sub" class="text-muted" style="font-size:13px;margin:0;"></p></div>' +
        '    <button type="button" class="btn btn-sm" id="close-es-btn">Cerrar</button>' +
        "  </div>" +
        '  <div id="es-body"></div>' +
        '  <div style="display:flex;gap:8px;margin-top:18px;padding-top:14px;border-top:1px solid var(--border);flex-wrap:wrap;">' +
        '    <button type="button" class="btn btn-sm btn-primary" onclick="window.print()">Imprimir</button>' +
        '    <a class="btn btn-sm" href="options.html">Abrir Simulador</a>' +
        '    <a class="btn btn-sm" href="map.html">Buscar Calle</a>' +
        '    <a class="btn btn-sm" href="action.html">Preguntas</a>' +
        "  </div>" +
        "</div>";
      document.body.appendChild(es);
      es.addEventListener("click", function (e) { if (e.target === es) es.classList.add("hidden"); });
      document.getElementById("close-es-btn").addEventListener("click", function () { es.classList.add("hidden"); });
    }
    if (!document.getElementById("global-lightbox")) {
      var lb = document.createElement("div");
      lb.id = "global-lightbox";
      lb.className = "lightbox-backdrop hidden";
      lb.innerHTML =
        '<div class="lightbox-card">' +
        '  <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:12px;flex-wrap:wrap;">' +
        '    <div><span id="lb-ms" class="badge badge-info"></span> <strong id="lb-title" style="margin-left:6px;"></strong></div>' +
        '    <div style="display:flex;gap:8px;align-items:center;">' +
        '      <a id="lb-download" class="btn btn-sm" href="#" download>Download PNG</a>' +
        '      <button type="button" class="btn btn-sm" id="lb-close">Close</button>' +
        "    </div>" +
        "  </div>" +
        '  <img id="lb-img" src="" alt="" />' +
        '  <p id="lb-caption" style="margin:10px 0 0;font-size:13.5px;color:var(--ink-2);"></p>' +
        "</div>";
      document.body.appendChild(lb);
      lb.addEventListener("click", function (e) { if (e.target === lb) lb.classList.add("hidden"); });
      document.getElementById("lb-close").addEventListener("click", function () { lb.classList.add("hidden"); });
    }
  }

  function renderGlossaryList(filterText) {
    var listEl = document.getElementById("glossary-drawer-list");
    var terms = (window.TTSD_DATA && window.TTSD_DATA.glossary) || [];
    if (!listEl) return;
    var q = String(filterText || "").trim().toLowerCase();
    var filtered = terms.filter(function (t) {
      return !q || (t.term + " " + t.short + " " + t.plain_english + " " + t.ttsd_example).toLowerCase().indexOf(q) !== -1;
    });
    if (!filtered.length) {
      listEl.innerHTML = '<div class="card-subtle text-muted">No terms match your search.</div>';
      return;
    }
    listEl.innerHTML = filtered.map(function (t) {
      return (
        '<div class="card-subtle">' +
        '  <div style="display:flex;justify-content:space-between;align-items:baseline;gap:8px;flex-wrap:wrap;">' +
        '    <strong style="font-size:14px;">' + esc(t.term) + "</strong>" +
        '    <span class="text-muted" style="font-size:11.5px;">' + esc(t.short) + "</span>" +
        "  </div>" +
        '  <p style="margin:6px 0;font-size:13px;">' + esc(t.plain_english) + "</p>" +
        '  <div style="font-size:12.5px;color:var(--blue-ink);background:var(--surface-blue);padding:7px 9px;border-radius:6px;">' +
        "    <strong>In TTSD:</strong> " + esc(t.ttsd_example) +
        "  </div>" +
        (t.external_url ? '<div style="margin-top:6px;"><a href="' + esc(t.external_url) + '" target="_blank" rel="noopener noreferrer" style="font-size:12px;font-weight:700;">' + esc(t.external_label || "Official Source ↗") + "</a></div>" : "") +
        "</div>"
      );
    }).join("");
  }

  function openGlossaryDrawer(initialQuery) {
    var gl = document.getElementById("glossary-drawer");
    if (!gl) return;
    var inp = document.getElementById("glossary-search");
    if (inp) { inp.value = initialQuery || ""; renderGlossaryList(inp.value); }
    gl.classList.remove("hidden");
  }

  function openSpanishDrawer() {
    var drawer = document.getElementById("es-drawer");
    var d = window.TTSD_DATA && window.TTSD_DATA.spanish_summary;
    if (!drawer || !d) return;
    document.getElementById("es-title").textContent = d.title;
    document.getElementById("es-sub").textContent = d.subtitle;
    document.getElementById("es-body").innerHTML =
      '<div class="pull-quote">' + esc(d.shared_ground) + "</div>" +
      '<p style="font-size:14px;">' + esc(d.core_problem) + "</p>" +
      '<h3 style="margin-top:14px;">Alternativas Recomendadas</h3>' +
      d.recommendations.map(function (r) {
        return '<div class="card-subtle" style="margin-bottom:10px;"><span class="badge badge-ok">' + esc(r.badge) + '</span><div style="font-weight:700;margin:6px 0 4px;">' + esc(r.title) + '</div><p style="margin:0;font-size:13.5px;">' + esc(r.detail) + "</p></div>";
      }).join("") +
      '<div class="callout-v4" style="margin:12px 0;">' + esc(d.twi_note) + "</div>" +
      '<h3 style="margin-top:14px;">Datos Verificados Clave</h3><ul style="padding-left:18px;font-size:13.5px;">' +
      d.key_facts.map(function (f) { return '<li style="margin-bottom:6px;">' + esc(f) + "</li>"; }).join("") +
      '</ul><p style="font-size:13.5px;font-weight:600;color:var(--blue-ink);">' + esc(d.cta) + "</p>";
    drawer.classList.remove("hidden");
  }

  function openLightbox(src, title, caption, topic) {
    var lb = document.getElementById("global-lightbox");
    if (!lb) return;
    document.getElementById("lb-img").src = src;
    document.getElementById("lb-img").alt = title || "Figure";
    document.getElementById("lb-title").textContent = title || "";
    document.getElementById("lb-caption").textContent = caption || "";
    document.getElementById("lb-ms").textContent = topic || "Figure";
    document.getElementById("lb-download").href = src;
    lb.classList.remove("hidden");
  }

  function openCitePopover(btnEl, key) {
    var pop = document.getElementById("cite-popover");
    var citations = window.TTSD_DATA && window.TTSD_DATA.citations;
    if (!pop || !citations || !citations[key]) return;
    var c = citations[key];
    pop.innerHTML =
      '<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;">' +
      '  <strong style="font-size:13.5px;">' + esc(c.title) + "</strong>" +
      '  <button type="button" id="close-cite-pop" style="border:0;background:transparent;font-size:16px;cursor:pointer;color:var(--muted);line-height:1;">&times;</button>' +
      "</div>" +
      '<div style="font-size:11.5px;font-weight:700;color:var(--blue-ink);margin:4px 0 7px;">' + esc(c.source) + "</div>" +
      '<p style="margin:0 0 11px;font-size:13px;line-height:1.48;">' + esc(c.summary) + "</p>" +
      '<div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">' +
      (c.external_url ? '<a class="btn btn-sm btn-primary" href="' + esc(c.external_url) + '" target="_blank" rel="noopener noreferrer">' + esc(c.external_label || "Open Source ↗") + "</a>" : "") +
      '<a class="btn btn-sm" href="' + esc(c.link) + '">' + esc(c.internal_label || "Explore →") + "</a>" +
      "</div>";
    pop.classList.remove("hidden");
    var rect = btnEl.getBoundingClientRect();
    var popW = Math.min(370, window.innerWidth - 24);
    var left = Math.min(rect.left, Math.max(12, window.innerWidth - popW - 12));
    var top = rect.bottom + 8;
    if (top + 220 > window.innerHeight - 12) top = Math.max(12, rect.top - 220);
    pop.style.left = left + "px";
    pop.style.top = top + "px";
    document.getElementById("close-cite-pop").addEventListener("click", function () { pop.classList.add("hidden"); });
  }

  function showTip(evt, htmlStr) {
    var tip = document.getElementById("hover-tooltip");
    if (!tip) return;
    tip.innerHTML = htmlStr;
    tip.classList.remove("hidden");
    var x = evt.clientX + 12, y = evt.clientY + 12;
    if (x + 295 > window.innerWidth) x = Math.max(8, evt.clientX - 290);
    if (y + 160 > window.innerHeight) y = Math.max(8, evt.clientY - 150);
    tip.style.left = x + "px";
    tip.style.top = y + "px";
  }

  function hideTip() {
    var tip = document.getElementById("hover-tooltip");
    if (tip) tip.classList.add("hidden");
  }

  function initGlobalDelegation() {
    document.addEventListener("click", function (e) {
      var chip = e.target.closest(".cite-chip");
      if (chip) { e.stopPropagation(); openCitePopover(chip, chip.getAttribute("data-cite")); return; }
      var termBtn = e.target.closest("[data-term]");
      if (termBtn) { e.stopPropagation(); openGlossaryDrawer(termBtn.getAttribute("data-term")); return; }
      var zoomImg = e.target.closest("[data-fig-zoom]");
      if (zoomImg) {
        openLightbox(
          zoomImg.getAttribute("src") || zoomImg.getAttribute("data-fig-src"),
          zoomImg.getAttribute("data-fig-title") || zoomImg.getAttribute("alt"),
          zoomImg.getAttribute("data-fig-caption") || "",
          zoomImg.getAttribute("data-fig-ms") || ""
        );
        return;
      }
      var pop = document.getElementById("cite-popover");
      if (pop && !pop.classList.contains("hidden") && !pop.contains(e.target)) pop.classList.add("hidden");
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") {
        var pop = document.getElementById("cite-popover");
        if (pop) pop.classList.add("hidden");
        ["es-drawer", "glossary-drawer", "global-lightbox"].forEach(function (id) {
          var el = document.getElementById(id);
          if (el) el.classList.add("hidden");
        });
      }
    });
  }

  function renderFacilityComparisonTable() {
    var data = window.TTSD_DATA;
    var tbl = document.getElementById("home-facility-table");
    if (tbl && data.facility_comparison) {
      tbl.innerHTML =
        "<thead><tr><th>Facility &amp; Capital Metric</th><th>Alberta Rider (Proposed Closure)</th><th>Mary Woodward ($25M Remodel)</th><th>Deer Creek (West Receiver)</th><th>Source</th></tr></thead><tbody>" +
        data.facility_comparison.map(function (r) {
          var s = r.url
            ? '<a href="' + esc(r.url) + '" target="_blank" rel="noopener noreferrer" style="font-size:12px;font-weight:700;white-space:nowrap;">' + esc(r.cite) + " &#8599;</a>"
            : '<a href="reports/v4_boundaries_and_transportation.html" style="font-size:12px;font-weight:700;white-space:nowrap;">' + esc(r.cite) + " &rarr;</a>";
          return "<tr><td><strong>" + esc(r.metric) + "</strong></td><td>" + esc(r.ar) + "</td><td>" + esc(r.mw) + "</td><td>" + esc(r.dc) + "</td><td>" + s + "</td></tr>";
        }).join("") +
        "</tbody>";
    }

    var homeMapSvg = document.getElementById("home-mini-map-svg");
    var SHIFT_ZONE_NUM = { 1: 1, 2: 2, 3: 3, 4: 4, 6: 5, 7: 6, 8: 7, 9: 8 };
    var MINI_LABEL_OFF = {
      "Metzger": [0, -10],
      "Mary Woodward": [0, -10],
      "Charles F. Tigard": [0, -10],
      "Alberta Rider": [0, -13],
      "Art Rutkin": [0, 14],
      "James Templeton": [0, -10],
      "Durham": [8, 14],
      "Deer Creek": [0, 14],
      "Tualatin": [-8, -10],
      "Bridgeport": [-4, -11],
      "Edward Byrom": [6, 14]
    };

    function bindHomeTip(node, html) {
      node.addEventListener("mousemove", function (e) { showTip(e, html); });
      node.addEventListener("mouseleave", hideTip);
    }

    function renderHomeMiniMap(layer) {
      if (!homeMapSvg) return;
      var homeMapLayer = layer || "option0";
      document.querySelectorAll("#home-map-pills button").forEach(function (b) {
        b.classList.toggle("active", b.getAttribute("data-layer") === homeMapLayer);
      });

      var subEl = document.getElementById("home-map-sub");
      var legEl = document.getElementById("home-map-legend");
      var nbMeta = data.option1_nb_meta || {};
      var opt1Obj = data.options.find(function (o) { return o.option_id === "Option_1_North_of_Beef_Bend"; });
      var opt1Util = opt1Obj && opt1Obj.variants && opt1Obj.variants.v2_Base ? opt1Obj.variants.v2_Base.schools_util_pct : null;
      var opt1Bounds = data.option1_nb_boundaries || [];
      var walkR = (data.map_meta && data.map_meta.walk_circle_svg_r) || 51.8;

      if (subEl) {
        if (homeMapLayer === "option0") {
          subEl.textContent = "Closes Alberta Rider; redraws 8 neighborhood zones (1–8) and cuts 785 walk-zone seats.";
        } else if (homeMapLayer === "option1") {
          subEl.textContent = "Keeps all 11 schools open; shifts Area A (Beef Bend N) to Alberta Rider & Area B (E of 99W) to Tualatin.";
        } else {
          subEl.textContent = "Today's 11 neighborhood zones shaded by how full each school is in 2026–27.";
        }
      }

      var svgParts = ['<rect x="0" y="0" width="760" height="520" fill="var(--map-bg)"/>'];

      if (homeMapLayer === "option1") {
        data.schools.forEach(function (s) {
          svgParts.push('<path d="' + s.map.svg_path + '" fill="var(--surface)" stroke="var(--muted)" stroke-opacity="0.55" stroke-width="1" stroke-dasharray="3,2"/>');
        });
        opt1Bounds.forEach(function (b, idx) {
          var u1 = opt1Util && opt1Util[b.name] != null ? Number(opt1Util[b.name]) : 0;
          var fill1 = u1 ? "color-mix(in srgb, " + utilColor(u1) + " 24%, var(--card-bg))" : "var(--card-bg)";
          svgParts.push('<path class="hmap-poly" data-kind="opt1" data-idx="' + idx + '" d="' + b.svg_path + '" fill="' + fill1 + '" stroke="#137333" stroke-width="1.8" style="cursor:pointer;"/>');
        });
        if (nbMeta.moved_a_svg_path) {
          svgParts.push('<path class="hmap-poly" data-kind="area" data-area="A" d="' + nbMeta.moved_a_svg_path + '" fill="#1a73e8" fill-opacity="0.45" stroke="#1a73e8" stroke-width="2" style="cursor:pointer;"/>');
        }
        if (nbMeta.moved_b_svg_path) {
          svgParts.push('<path class="hmap-poly" data-kind="area" data-area="B" d="' + nbMeta.moved_b_svg_path + '" fill="#0f766e" fill-opacity="0.45" stroke="#0f766e" stroke-width="2" style="cursor:pointer;"/>');
        }
      } else {
        data.schools.forEach(function (s, idx) {
          var isClosedAR = homeMapLayer === "option0" && s.name === "Alberta Rider";
          var uNow = Number(s.metrics.util_2026_27_pct || 0);
          var fill = isClosedAR
            ? "color-mix(in srgb, var(--chart-red) 14%, var(--card-bg))"
            : (homeMapLayer === "current"
              ? "color-mix(in srgb, " + utilColor(uNow) + " 30%, var(--card-bg))"
              : "var(--card-bg)");
          var stroke = isClosedAR ? "#d93025" : "var(--ink)";
          svgParts.push('<path class="hmap-poly" data-kind="school" data-idx="' + idx + '" d="' + s.map.svg_path + '" fill="' + fill + '" stroke="' + stroke + '" stroke-opacity="0.45" stroke-width="1.2" style="cursor:pointer;"/>');
        });
      }

      if (homeMapLayer === "option0") {
        data.shifts.forEach(function (sh, idx) {
          var zNum = SHIFT_ZONE_NUM[sh.shift_num] || (idx + 1);
          svgParts.push('<path class="hmap-poly" data-kind="shift" data-idx="' + idx + '" d="' + sh.svg_path + '" fill="' + sh.color + '" fill-opacity="0.72" stroke="#ffffff" stroke-width="1.3" style="cursor:pointer;"/>');
          svgParts.push('<circle class="hmap-poly" data-kind="shift" data-idx="' + idx + '" cx="' + sh.label_x + '" cy="' + sh.label_y + '" r="9.5" fill="#0f172a" stroke="#ffffff" stroke-width="1.5" style="cursor:pointer;"/>');
          svgParts.push('<text x="' + sh.label_x + '" y="' + (sh.label_y + 3.5) + '" text-anchor="middle" font-size="10" font-weight="800" fill="#ffffff" pointer-events="none">' + zNum + "</text>");
        });
      } else if (homeMapLayer === "option1") {
        if (nbMeta.bx_a != null && nbMeta.moved_a_svg_path) {
          svgParts.push('<circle class="hmap-poly" data-kind="area" data-area="A" cx="' + nbMeta.bx_a + '" cy="' + nbMeta.by_a + '" r="10.5" fill="#1a73e8" stroke="#ffffff" stroke-width="1.5" style="cursor:pointer;"/>');
          svgParts.push('<text x="' + nbMeta.bx_a + '" y="' + (nbMeta.by_a + 3.5) + '" text-anchor="middle" font-size="10" font-weight="800" fill="#ffffff" pointer-events="none">A</text>');
        }
        if (nbMeta.bx_b != null && nbMeta.moved_b_svg_path) {
          svgParts.push('<circle class="hmap-poly" data-kind="area" data-area="B" cx="' + nbMeta.bx_b + '" cy="' + nbMeta.by_b + '" r="10.5" fill="#0f766e" stroke="#ffffff" stroke-width="1.5" style="cursor:pointer;"/>');
          svgParts.push('<text x="' + nbMeta.bx_b + '" y="' + (nbMeta.by_b + 3.5) + '" text-anchor="middle" font-size="10" font-weight="800" fill="#ffffff" pointer-events="none">B</text>');
        }
      }

      data.schools.forEach(function (s) {
        var isClosedAR = homeMapLayer === "option0" && s.name === "Alberta Rider";
        svgParts.push('<circle cx="' + s.map.pin_x + '" cy="' + s.map.pin_y + '" r="' + walkR + '" fill="none" stroke="' + (isClosedAR ? "#d93025" : "var(--ink)") + '" stroke-opacity="' + (isClosedAR ? "0.65" : "0.26") + '" stroke-width="' + (isClosedAR ? "1.5" : "1") + '" stroke-dasharray="3,3" pointer-events="none"/>');
      });

      data.schools.forEach(function (s, idx) {
        var isClosedAR = homeMapLayer === "option0" && s.name === "Alberta Rider";
        var dotColor = isClosedAR ? "#d93025" : (homeMapLayer === "option1" ? "#137333" : "#1a73e8");
        var off = MINI_LABEL_OFF[s.name] || [0, 14];
        var lx = s.map.pin_x + off[0];
        var ly = s.map.pin_y + off[1];
        svgParts.push('<circle class="hmap-poly" data-kind="school" data-idx="' + idx + '" cx="' + s.map.pin_x + '" cy="' + s.map.pin_y + '" r="' + (isClosedAR ? "5.5" : "4.5") + '" fill="' + dotColor + '" stroke="#ffffff" stroke-width="1.5" style="cursor:pointer;"/>');
        svgParts.push('<text x="' + lx + '" y="' + ly + '" text-anchor="middle" font-size="10" font-weight="700" fill="' + (isClosedAR ? "#c5221f" : "var(--ink)") + '" style="paint-order:stroke;stroke:var(--map-label-halo);stroke-width:3px;stroke-linejoin:round;" pointer-events="none">' + esc(s.short_name || s.name) + (isClosedAR ? " (Closed)" : "") + "</text>");
      });

      homeMapSvg.innerHTML = svgParts.join("");

      homeMapSvg.querySelectorAll(".hmap-poly").forEach(function (el) {
        var kind = el.getAttribute("data-kind");
        if (kind === "shift") {
          var sh = data.shifts[Number(el.getAttribute("data-idx"))];
          var zNum = SHIFT_ZONE_NUM[sh.shift_num] || sh.shift_num;
          bindHomeTip(el, "<strong>Zone " + zNum + ": " + esc(sh.sending_school) + " &rarr; " + esc(sh.receiving_school) + "</strong><br>" + sh.n_res_parcels.toLocaleString() + " homes &middot; Avg trip: " + sh.mean_current_road_mi.toFixed(2) + " &rarr; " + sh.mean_option0_road_mi.toFixed(2) + " mi");
        } else if (kind === "area") {
          var isA = el.getAttribute("data-area") === "A";
          if (isA) {
            bindHomeTip(el, "<strong>Area A: North of Beef Bend &rarr; Alberta Rider</strong><br>" + (nbMeta.streets_a || 49) + " streets &middot; " + (nbMeta.homes_a || 618) + " homes (" + (nbMeta.walk_homes_a || 320) + " within 1 mi)");
          } else {
            bindHomeTip(el, "<strong>Area B: Tualatin E. of 99W &rarr; Tualatin</strong><br>" + (nbMeta.streets_b || 41) + " streets &middot; " + (nbMeta.homes_b || 458) + " homes (0 walk zones lost)");
          }
        } else if (kind === "opt1") {
          var b = opt1Bounds[Number(el.getAttribute("data-idx"))];
          var u1 = opt1Util && opt1Util[b.name] != null ? Number(opt1Util[b.name]).toFixed(1) + "% projected (2028–31)" : "";
          bindHomeTip(el, "<strong>" + esc(b.name) + " (Option 1)</strong><br>" + (u1 ? u1 + "<br>" : "") + esc(b.redraw_notes || ""));
        } else if (kind === "school") {
          var s = data.schools[Number(el.getAttribute("data-idx"))];
          var closedTxt = (homeMapLayer === "option0" && s.name === "Alberta Rider") ? "<br><span style=\"color:#d93025;font-weight:700;\">Closed in Option 0 (red dashed 1-mi walk zone lost)</span>" : "";
          bindHomeTip(el, "<strong>" + esc(s.name) + "</strong><br>Today (2026–27): " + s.prelim_2026_27 + " of " + s.capacities.closure + " seats (" + Number(s.metrics.util_2026_27_pct).toFixed(1) + "% full)" + closedTxt);
        }
      });

      if (legEl) {
        if (homeMapLayer === "option0") {
          legEl.innerHTML = '<span><i style="display:inline-block;width:10px;height:10px;border-radius:2px;background:#e37400;margin-right:4px;vertical-align:-1px;"></i>Zones 1–8 = Moved neighborhoods</span><span><i style="display:inline-block;width:10px;height:10px;border-radius:50%;border:1.5px dashed #d93025;margin-right:4px;vertical-align:-1px;"></i>Red dashed ring = Lost 1-mi walk zone</span>';
        } else if (homeMapLayer === "option1") {
          legEl.innerHTML = '<span><i style="display:inline-block;width:10px;height:10px;border-radius:2px;background:#1a73e8;margin-right:4px;vertical-align:-1px;"></i>Area A (Beef Bend N &rarr; AR)</span><span><i style="display:inline-block;width:10px;height:10px;border-radius:2px;background:#0f766e;margin-right:4px;vertical-align:-1px;"></i>Area B (Tualatin E of 99W &rarr; Tualatin)</span><span><i style="display:inline-block;width:12px;height:0;border-top:2px solid #137333;margin-right:4px;vertical-align:3px;"></i>Option 1 lines</span>';
        } else {
          legEl.innerHTML = '<span><i style="display:inline-block;width:10px;height:10px;border-radius:50%;border:1.5px dashed var(--ink);opacity:0.5;margin-right:4px;vertical-align:-1px;"></i>1-mi walk ring</span><span>Darker shading = fuller campus in 2026–27 (hover any zone)</span>';
        }
      }
    }

    function renderHomeBusChart() {
      var busSvg = document.getElementById("home-bus-svg");
      if (!busSvg) return;
      var SHORT_NAME = {
        "Status_Quo_Baseline": "Do Nothing (Today)",
        "Option_1_North_of_Beef_Bend": "Option 1 · Keep All 11",
        "Option_5A_Trigger_West_Redraw": "Option 5A · Trigger Pause",
        "Option_2_Mothball_Swing_Reopen": "Option 2 · 2-Yr Swing",
        "Option_0_TTSD_Proposed_B2": "Option 0 · District Plan"
      };
      var core = getCoreOptions(data).slice().sort(function (a, b) {
        var ga = Number((a.v4_transport && a.v4_transport.total_10yr_transport_gross_usd) || 0);
        var gb = Number((b.v4_transport && b.v4_transport.total_10yr_transport_gross_usd) || 0);
        if (ga !== gb) return ga - gb;
        return a.option_id === "Option_1_North_of_Beef_Bend" ? -1 : 1;
      });
      var maxGross = Math.max.apply(null, core.map(function (o) { return Number((o.v4_transport && o.v4_transport.total_10yr_transport_gross_usd) || 0); })) || 1;
      var barX = 158, maxBarW = 228;
      var parts = [
        '<text x="4" y="16" font-size="10" font-weight="700" fill="var(--muted)">SCENARIO</text>',
        '<text x="158" y="16" font-size="10" font-weight="700" fill="var(--muted)">10-YR TAXPAYER BUS COST</text>',
        '<text x="394" y="16" font-size="10" font-weight="700" fill="var(--muted)">COST</text>',
        '<text x="536" y="16" text-anchor="end" font-size="10" font-weight="700" fill="var(--muted)">1-MI WALK</text>',
        '<line x1="0" y1="24" x2="540" y2="24" stroke="var(--border-light)" stroke-width="1"/>'
      ];

      core.forEach(function (opt, idx) {
        var tr = opt.v4_transport || {};
        var gross = Number(tr.total_10yr_transport_gross_usd || 0);
        var perm = Number(tr.perm_total_routes_base || 0);
        var swingYrs = Number(tr.swing_total_route_years_base || 0);
        var walkPct = Number(tr.walk_zone_pct_base || 0);
        var rowY = 32 + idx * 46;
        var barW = gross > 0 ? Math.max(8, Math.round((gross / maxGross) * maxBarW)) : 0;
        var barColor = gross === 0 ? "#137333" : (gross < 2000000 ? "#137333" : (opt.option_id === "Option_0_TTSD_Proposed_B2" ? "#d93025" : "#e37400"));
        var walkColor = walkPct >= 64 ? "#137333" : (walkPct >= 52 ? "#b06000" : "#c5221f");
        var routeSub = opt.option_id === "Option_5A_Trigger_West_Redraw"
          ? "0 in 2028 · +0.9 after trigger"
          : (perm === 0
            ? "0 extra routes"
            : (swingYrs > 0 ? "+" + perm.toFixed(1) + " perm + " + swingYrs + " shuttle" : "+" + perm.toFixed(1) + " extra route"));
        var lbl = SHORT_NAME[opt.option_id] || ((OPTION_META[opt.option_id] && OPTION_META[opt.option_id].name) || opt.option_id);

        parts.push('<g class="home-bus-row" data-idx="' + idx + '" style="cursor:pointer;">');
        parts.push('<rect x="0" y="' + rowY + '" width="540" height="42" rx="6" fill="transparent"/>');
        parts.push('<text x="4" y="' + (rowY + 15) + '" font-size="11.5" font-weight="700" fill="var(--ink)">' + esc(lbl) + "</text>");
        parts.push('<text x="4" y="' + (rowY + 29) + '" font-size="10" fill="var(--muted)">' + esc(routeSub) + "</text>");
        parts.push('<rect x="' + barX + '" y="' + (rowY + 8) + '" width="' + maxBarW + '" height="20" rx="4" fill="var(--surface)" stroke="var(--border-light)"/>');
        if (barW > 0) {
          parts.push('<rect x="' + barX + '" y="' + (rowY + 8) + '" width="' + barW + '" height="20" rx="4" fill="' + barColor + '"/>');
        }
        parts.push('<text x="394" y="' + (rowY + 22) + '" font-size="12" font-weight="800" fill="' + (gross > 2000000 ? barColor : "var(--ink)") + '">' + (gross === 0 ? "$0" : fmtUsdM(gross)) + "</text>");
        parts.push('<text x="536" y="' + (rowY + 22) + '" text-anchor="end" font-size="11.5" font-weight="700" fill="' + walkColor + '">' + walkPct.toFixed(1) + "%</text>");
        parts.push("</g>");
      });

      parts.push('<line x1="' + barX + '" y1="264" x2="' + (barX + maxBarW) + '" y2="264" stroke="var(--border)" stroke-width="1"/>');
      parts.push('<text x="' + barX + '" y="276" font-size="9.5" fill="var(--muted)">$0</text>');
      parts.push('<text x="' + (barX + Math.round(maxBarW * 0.5)) + '" y="276" text-anchor="middle" font-size="9.5" fill="var(--muted)">' + fmtUsdM(maxGross * 0.5) + "</text>");
      parts.push('<text x="' + (barX + maxBarW) + '" y="276" text-anchor="end" font-size="9.5" fill="var(--muted)">' + fmtUsdM(maxGross) + "</text>");

      busSvg.innerHTML = parts.join("");

      busSvg.querySelectorAll(".home-bus-row").forEach(function (rowEl) {
        var opt = core[Number(rowEl.getAttribute("data-idx"))];
        var tr = opt.v4_transport || {};
        var gross = Number(tr.total_10yr_transport_gross_usd || 0);
        var local = Number(tr.total_10yr_transport_local_usd || 0);
        var state = Math.max(0, gross - local);
        var tip = "<strong>" + esc((OPTION_META[opt.option_id] && OPTION_META[opt.option_id].name) || opt.option_id) + "</strong><br>" +
          "10-Yr Taxpayer Total: <strong>" + (gross === 0 ? "$0" : fmtUsdM(gross)) + "</strong>" +
          (gross > 0 ? " (" + fmtUsdM(local) + " local TTSD + " + fmtUsdM(state) + " state SSF)" : "") + "<br>" +
          "Routes: +" + Number(tr.perm_total_routes_base || 0).toFixed(1) + " permanent" +
          (tr.swing_total_route_years_base ? " + " + tr.swing_total_route_years_base + " shuttle route-yrs" : "") + "<br>" +
          "1-Mile Walk Access: <strong>" + Number(tr.walk_zone_pct_base || 0).toFixed(1) + "%</strong> &middot; Avg trip: " + Number(tr.mean_road_miles_base || 0).toFixed(2) + " mi";
        bindHomeTip(rowEl, tip);
      });
    }

    document.querySelectorAll("#home-map-pills button").forEach(function (btn) {
      btn.addEventListener("click", function () {
        renderHomeMiniMap(btn.getAttribute("data-layer"));
      });
    });
    renderHomeMiniMap("option0");
    renderHomeBusChart();
  }

  var CORE_OPTION_IDS = [
    "Status_Quo_Baseline",
    "Option_0_TTSD_Proposed_B2",
    "Option_1_North_of_Beef_Bend",
    "Option_2_Mothball_Swing_Reopen",
    "Option_5A_Trigger_West_Redraw"
  ];

  function getVisibleOptions(data) {
    return (data.options || []).filter(function (o) {
      return o.option_id !== "Option_1_Keep_AR_West_Redraw";
    });
  }

  function getCoreOptions(data) {
    var byId = {};
    getVisibleOptions(data).forEach(function (o) { byId[o.option_id] = o; });
    return CORE_OPTION_IDS.map(function (id) { return byId[id]; }).filter(Boolean);
  }

  function getStressTestOptions(data) {
    return getVisibleOptions(data).filter(function (o) {
      return CORE_OPTION_IDS.indexOf(o.option_id) === -1;
    });
  }

  /* ================= PAGE 1: INDEX ================= */
  function initIndexPage() {
    var data = window.TTSD_DATA;
    renderFacilityComparisonTable();

    var tTbl = document.getElementById("home-transport-table");
    if (tTbl && data.options) {
      var pick = [
        "Status_Quo_Baseline",
        "Option_0_TTSD_Proposed_B2",
        "Option_1_North_of_Beef_Bend",
        "Option_1b_West_Redraw_Plus_TWI",
        "Option_2_Mothball_Swing_Reopen"
      ];
      tTbl.innerHTML =
        '<thead><tr><th>Option</th><th class="num">2028–29 Moves</th><th class="num">Walk &le;1.0 Mi (Mean)</th><th class="num">Extra Bus Routes (Perm + Swing)</th><th class="num">10-Yr Net Ex-Trans.</th><th class="num">After 30% Local Bus</th><th class="num">After 100% Gross Bus</th></tr></thead><tbody>' +
        pick.map(function (oid) {
          var o = data.options.find(function (x) { return x.option_id === oid; });
          var vt = o.v4_transport;
          var netPre = o.finance_10yr.net_10yr_true_savings_ex_replacement;
          var netLoc = vt.net_10yr_after_transport_local_usd;
          var netGrs = vt.net_10yr_after_transport_gross_usd;
          return (
            "<tr>" +
            '<td><a href="options.html?opt=' + esc(oid) + '"><strong>' + esc(o.short_label) + "</strong></a></td>" +
            '<td class="num">' + o.reassigned_2028_29.toFixed(0) + "</td>" +
            '<td class="num">' + vt.walk_zone_pct_base.toFixed(1) + "% (" + vt.mean_road_miles_base.toFixed(2) + " mi)</td>" +
            '<td class="num">' + vt.perm_total_routes_base.toFixed(2) + (vt.swing_total_route_years_base > 0 ? " + " + vt.swing_total_route_years_base + " swing rt-yrs" : "") + "</td>" +
            '<td class="num">' + fmtUsdM(netPre) + "</td>" +
            '<td class="num"><strong class="' + (netLoc < 0 ? "text-err" : (netLoc > 0 ? "text-ok" : "")) + '">' + fmtUsdM(netLoc) + "</strong></td>" +
            '<td class="num"><strong class="' + (netGrs < 0 ? "text-err" : (netGrs > 0 ? "text-ok" : "")) + '">' + fmtUsdM(netGrs) + "</strong></td>" +
            "</tr>"
          );
        }).join("") +
        "</tbody>";
    }

    var allOptTbl = document.getElementById("home-all-options-table");
    if (allOptTbl && data.options) {
      allOptTbl.innerHTML =
        '<thead><tr><th style="min-width:255px;">Scenario (Click to Test)</th><th class="num">Kids<br>Moving</th><th class="num">Alberta<br>Rider</th><th class="num">Deer<br>Creek</th><th class="num">Tualatin</th><th class="num">Art<br>Rutkin</th><th class="num">Can Walk<br>&le;1 Mi</th><th class="num">+Bus<br>Routes</th><th class="num">10-Yr<br>Local Net</th><th class="num">10-Yr<br>Total Tax</th></tr></thead><tbody>' +
        getCoreOptions(data).map(function (opt) {
          var meta = OPTION_META[opt.option_id] || { name: opt.short_label, family: opt.option_group };
          var u = opt.variants.v2_Base.schools_util_pct;
          var vt = opt.v4_transport;
          var netLoc = vt.net_10yr_after_transport_local_usd;
          var netGrs = vt.net_10yr_after_transport_gross_usd;
          return (
            "<tr>" +
            '<td><a href="options.html?opt=' + esc(opt.option_id) + '"><strong>' + esc(meta.name) + '</strong></a><div class="text-muted" style="font-size:12.5px;margin-top:2px;line-height:1.35;">' + esc(meta.shortDesc || meta.summary || opt.description) + "</div></td>" +
            '<td class="num">' + opt.reassigned_2028_29.toFixed(0) + "</td>" +
            '<td class="num">' + (opt.sim.ar_closes ? '<span class="text-muted">Closed</span>' : u["Alberta Rider"].toFixed(1) + "%") + "</td>" +
            '<td class="num"><span class="' + utilBadgeClass(u["Deer Creek"]) + '">' + u["Deer Creek"].toFixed(1) + "%</span></td>" +
            '<td class="num"><span class="' + utilBadgeClass(u["Tualatin"]) + '">' + u["Tualatin"].toFixed(1) + "%</span></td>" +
            '<td class="num"><span class="' + utilBadgeClass(u["Art Rutkin"]) + '">' + u["Art Rutkin"].toFixed(1) + "%</span></td>" +
            '<td class="num">' + vt.walk_zone_pct_base.toFixed(1) + "%</td>" +
            '<td class="num">' + (vt.perm_total_routes_base > 0 ? "+" : "") + vt.perm_total_routes_base.toFixed(1) + (vt.swing_total_route_years_base > 0 ? " (+swing)" : "") + "</td>" +
            '<td class="num"><strong class="' + (netLoc < 0 ? "text-err" : (netLoc > 0 ? "text-ok" : "")) + '">' + fmtUsdM(netLoc) + "</strong></td>" +
            '<td class="num"><strong class="' + (netGrs < 0 ? "text-err" : (netGrs > 0 ? "text-ok" : "")) + '">' + fmtUsdM(netGrs) + "</strong></td>" +
            "</tr>"
          );
        }).join("") +
        "</tbody>";
    }

    var homeMapSvg = document.getElementById("home-mini-map-svg");
    var SHIFT_ZONE_NUM = { 1: 1, 2: 2, 3: 3, 4: 4, 6: 5, 7: 6, 8: 7, 9: 8 };
    var MINI_LABEL_OFF = {
      "Metzger": [0, -10],
      "Mary Woodward": [0, -10],
      "Charles F. Tigard": [0, -10],
      "Alberta Rider": [0, -13],
      "Art Rutkin": [0, 14],
      "James Templeton": [0, -10],
      "Durham": [8, 14],
      "Deer Creek": [0, 14],
      "Tualatin": [-8, -10],
      "Bridgeport": [-4, -11],
      "Edward Byrom": [6, 14]
    };

    function bindHomeTip(node, html) {
      node.addEventListener("mousemove", function (e) { showTip(e, html); });
      node.addEventListener("mouseleave", hideTip);
    }

    function renderHomeMiniMap(layer) {
      if (!homeMapSvg) return;
      var homeMapLayer = layer || "option0";
      document.querySelectorAll("#home-map-pills button").forEach(function (b) {
        b.classList.toggle("active", b.getAttribute("data-layer") === homeMapLayer);
      });

      var subEl = document.getElementById("home-map-sub");
      var legEl = document.getElementById("home-map-legend");
      var nbMeta = data.option1_nb_meta || {};
      var opt1Obj = data.options.find(function (o) { return o.option_id === "Option_1_North_of_Beef_Bend"; });
      var opt1Util = opt1Obj && opt1Obj.variants && opt1Obj.variants.v2_Base ? opt1Obj.variants.v2_Base.schools_util_pct : null;
      var opt1Bounds = data.option1_nb_boundaries || [];
      var walkR = (data.map_meta && data.map_meta.walk_circle_svg_r) || 51.8;

      if (subEl) {
        if (homeMapLayer === "option0") {
          subEl.textContent = "Closes Alberta Rider; redraws 8 neighborhood zones (1–8) and cuts 785 walk-zone seats.";
        } else if (homeMapLayer === "option1") {
          subEl.textContent = "Keeps all 11 schools open; shifts Area A (Beef Bend N) to Alberta Rider & Area B (E of 99W) to Tualatin.";
        } else {
          subEl.textContent = "Today's 11 neighborhood zones shaded by how full each school is in 2026–27.";
        }
      }

      var svgParts = ['<rect x="0" y="0" width="760" height="520" fill="var(--map-bg)"/>'];

      if (homeMapLayer === "option1") {
        data.schools.forEach(function (s) {
          svgParts.push('<path d="' + s.map.svg_path + '" fill="var(--surface)" stroke="var(--muted)" stroke-opacity="0.55" stroke-width="1" stroke-dasharray="3,2"/>');
        });
        opt1Bounds.forEach(function (b, idx) {
          var u1 = opt1Util && opt1Util[b.name] != null ? Number(opt1Util[b.name]) : 0;
          var fill1 = u1 ? "color-mix(in srgb, " + utilColor(u1) + " 24%, var(--card-bg))" : "var(--card-bg)";
          svgParts.push('<path class="hmap-poly" data-kind="opt1" data-idx="' + idx + '" d="' + b.svg_path + '" fill="' + fill1 + '" stroke="#137333" stroke-width="1.8" style="cursor:pointer;"/>');
        });
        if (nbMeta.moved_a_svg_path) {
          svgParts.push('<path class="hmap-poly" data-kind="area" data-area="A" d="' + nbMeta.moved_a_svg_path + '" fill="#1a73e8" fill-opacity="0.45" stroke="#1a73e8" stroke-width="2" style="cursor:pointer;"/>');
        }
        if (nbMeta.moved_b_svg_path) {
          svgParts.push('<path class="hmap-poly" data-kind="area" data-area="B" d="' + nbMeta.moved_b_svg_path + '" fill="#0f766e" fill-opacity="0.45" stroke="#0f766e" stroke-width="2" style="cursor:pointer;"/>');
        }
      } else {
        data.schools.forEach(function (s, idx) {
          var isClosedAR = homeMapLayer === "option0" && s.name === "Alberta Rider";
          var uNow = Number(s.metrics.util_2026_27_pct || 0);
          var fill = isClosedAR
            ? "color-mix(in srgb, var(--chart-red) 14%, var(--card-bg))"
            : (homeMapLayer === "current"
              ? "color-mix(in srgb, " + utilColor(uNow) + " 30%, var(--card-bg))"
              : "var(--card-bg)");
          var stroke = isClosedAR ? "#d93025" : "var(--ink)";
          svgParts.push('<path class="hmap-poly" data-kind="school" data-idx="' + idx + '" d="' + s.map.svg_path + '" fill="' + fill + '" stroke="' + stroke + '" stroke-opacity="0.45" stroke-width="1.2" style="cursor:pointer;"/>');
        });
      }

      if (homeMapLayer === "option0") {
        data.shifts.forEach(function (sh, idx) {
          var zNum = SHIFT_ZONE_NUM[sh.shift_num] || (idx + 1);
          svgParts.push('<path class="hmap-poly" data-kind="shift" data-idx="' + idx + '" d="' + sh.svg_path + '" fill="' + sh.color + '" fill-opacity="0.72" stroke="#ffffff" stroke-width="1.3" style="cursor:pointer;"/>');
          svgParts.push('<circle class="hmap-poly" data-kind="shift" data-idx="' + idx + '" cx="' + sh.label_x + '" cy="' + sh.label_y + '" r="9.5" fill="#0f172a" stroke="#ffffff" stroke-width="1.5" style="cursor:pointer;"/>');
          svgParts.push('<text x="' + sh.label_x + '" y="' + (sh.label_y + 3.5) + '" text-anchor="middle" font-size="10" font-weight="800" fill="#ffffff" pointer-events="none">' + zNum + "</text>");
        });
      } else if (homeMapLayer === "option1") {
        if (nbMeta.bx_a != null && nbMeta.moved_a_svg_path) {
          svgParts.push('<circle class="hmap-poly" data-kind="area" data-area="A" cx="' + nbMeta.bx_a + '" cy="' + nbMeta.by_a + '" r="10.5" fill="#1a73e8" stroke="#ffffff" stroke-width="1.5" style="cursor:pointer;"/>');
          svgParts.push('<text x="' + nbMeta.bx_a + '" y="' + (nbMeta.by_a + 3.5) + '" text-anchor="middle" font-size="10" font-weight="800" fill="#ffffff" pointer-events="none">A</text>');
        }
        if (nbMeta.bx_b != null && nbMeta.moved_b_svg_path) {
          svgParts.push('<circle class="hmap-poly" data-kind="area" data-area="B" cx="' + nbMeta.bx_b + '" cy="' + nbMeta.by_b + '" r="10.5" fill="#0f766e" stroke="#ffffff" stroke-width="1.5" style="cursor:pointer;"/>');
          svgParts.push('<text x="' + nbMeta.bx_b + '" y="' + (nbMeta.by_b + 3.5) + '" text-anchor="middle" font-size="10" font-weight="800" fill="#ffffff" pointer-events="none">B</text>');
        }
      }

      data.schools.forEach(function (s) {
        var isClosedAR = homeMapLayer === "option0" && s.name === "Alberta Rider";
        svgParts.push('<circle cx="' + s.map.pin_x + '" cy="' + s.map.pin_y + '" r="' + walkR + '" fill="none" stroke="' + (isClosedAR ? "#d93025" : "var(--ink)") + '" stroke-opacity="' + (isClosedAR ? "0.65" : "0.26") + '" stroke-width="' + (isClosedAR ? "1.5" : "1") + '" stroke-dasharray="3,3" pointer-events="none"/>');
      });

      data.schools.forEach(function (s, idx) {
        var isClosedAR = homeMapLayer === "option0" && s.name === "Alberta Rider";
        var dotColor = isClosedAR ? "#d93025" : (homeMapLayer === "option1" ? "#137333" : "#1a73e8");
        var off = MINI_LABEL_OFF[s.name] || [0, 14];
        var lx = s.map.pin_x + off[0];
        var ly = s.map.pin_y + off[1];
        svgParts.push('<circle class="hmap-poly" data-kind="school" data-idx="' + idx + '" cx="' + s.map.pin_x + '" cy="' + s.map.pin_y + '" r="' + (isClosedAR ? "5.5" : "4.5") + '" fill="' + dotColor + '" stroke="#ffffff" stroke-width="1.5" style="cursor:pointer;"/>');
        svgParts.push('<text x="' + lx + '" y="' + ly + '" text-anchor="middle" font-size="10" font-weight="700" fill="' + (isClosedAR ? "#c5221f" : "var(--ink)") + '" style="paint-order:stroke;stroke:var(--map-label-halo);stroke-width:3px;stroke-linejoin:round;" pointer-events="none">' + esc(s.short_name || s.name) + (isClosedAR ? " (Closed)" : "") + "</text>");
      });

      homeMapSvg.innerHTML = svgParts.join("");

      homeMapSvg.querySelectorAll(".hmap-poly").forEach(function (el) {
        var kind = el.getAttribute("data-kind");
        if (kind === "shift") {
          var sh = data.shifts[Number(el.getAttribute("data-idx"))];
          var zNum = SHIFT_ZONE_NUM[sh.shift_num] || sh.shift_num;
          bindHomeTip(el, "<strong>Zone " + zNum + ": " + esc(sh.sending_school) + " &rarr; " + esc(sh.receiving_school) + "</strong><br>" + sh.n_res_parcels.toLocaleString() + " homes &middot; Avg trip: " + sh.mean_current_road_mi.toFixed(2) + " &rarr; " + sh.mean_option0_road_mi.toFixed(2) + " mi");
        } else if (kind === "area") {
          var isA = el.getAttribute("data-area") === "A";
          if (isA) {
            bindHomeTip(el, "<strong>Area A: North of Beef Bend &rarr; Alberta Rider</strong><br>" + (nbMeta.streets_a || 49) + " streets &middot; " + (nbMeta.homes_a || 618) + " homes (" + (nbMeta.walk_homes_a || 320) + " within 1 mi)");
          } else {
            bindHomeTip(el, "<strong>Area B: Tualatin E. of 99W &rarr; Tualatin</strong><br>" + (nbMeta.streets_b || 41) + " streets &middot; " + (nbMeta.homes_b || 458) + " homes (0 walk zones lost)");
          }
        } else if (kind === "opt1") {
          var b = opt1Bounds[Number(el.getAttribute("data-idx"))];
          var u1 = opt1Util && opt1Util[b.name] != null ? Number(opt1Util[b.name]).toFixed(1) + "% projected (2028–31)" : "";
          bindHomeTip(el, "<strong>" + esc(b.name) + " (Option 1)</strong><br>" + (u1 ? u1 + "<br>" : "") + esc(b.redraw_notes || ""));
        } else if (kind === "school") {
          var s = data.schools[Number(el.getAttribute("data-idx"))];
          var closedTxt = (homeMapLayer === "option0" && s.name === "Alberta Rider") ? "<br><span style=\"color:#d93025;font-weight:700;\">Closed in Option 0 (red dashed 1-mi walk zone lost)</span>" : "";
          bindHomeTip(el, "<strong>" + esc(s.name) + "</strong><br>Today (2026–27): " + s.prelim_2026_27 + " of " + s.capacities.closure + " seats (" + Number(s.metrics.util_2026_27_pct).toFixed(1) + "% full)" + closedTxt);
        }
      });

      if (legEl) {
        if (homeMapLayer === "option0") {
          legEl.innerHTML = '<span><i style="display:inline-block;width:10px;height:10px;border-radius:2px;background:#e37400;margin-right:4px;vertical-align:-1px;"></i>Zones 1–8 = Moved neighborhoods</span><span><i style="display:inline-block;width:10px;height:10px;border-radius:50%;border:1.5px dashed #d93025;margin-right:4px;vertical-align:-1px;"></i>Red dashed ring = Lost 1-mi walk zone</span>';
        } else if (homeMapLayer === "option1") {
          legEl.innerHTML = '<span><i style="display:inline-block;width:10px;height:10px;border-radius:2px;background:#1a73e8;margin-right:4px;vertical-align:-1px;"></i>Area A (Beef Bend N &rarr; AR)</span><span><i style="display:inline-block;width:10px;height:10px;border-radius:2px;background:#0f766e;margin-right:4px;vertical-align:-1px;"></i>Area B (Tualatin E of 99W &rarr; Tualatin)</span><span><i style="display:inline-block;width:12px;height:0;border-top:2px solid #137333;margin-right:4px;vertical-align:3px;"></i>Option 1 lines</span>';
        } else {
          legEl.innerHTML = '<span><i style="display:inline-block;width:10px;height:10px;border-radius:50%;border:1.5px dashed var(--ink);opacity:0.5;margin-right:4px;vertical-align:-1px;"></i>1-mi walk ring</span><span>Darker shading = fuller campus in 2026–27 (hover any zone)</span>';
        }
      }
    }

    function renderHomeBusChart() {
      var busSvg = document.getElementById("home-bus-svg");
      if (!busSvg) return;
      var SHORT_NAME = {
        "Status_Quo_Baseline": "Do Nothing (Today)",
        "Option_1_North_of_Beef_Bend": "Option 1 · Keep All 11",
        "Option_5A_Trigger_West_Redraw": "Option 5A · Trigger Pause",
        "Option_2_Mothball_Swing_Reopen": "Option 2 · 2-Yr Swing",
        "Option_0_TTSD_Proposed_B2": "Option 0 · District Plan"
      };
      var core = getCoreOptions(data).slice().sort(function (a, b) {
        var ga = Number((a.v4_transport && a.v4_transport.total_10yr_transport_gross_usd) || 0);
        var gb = Number((b.v4_transport && b.v4_transport.total_10yr_transport_gross_usd) || 0);
        if (ga !== gb) return ga - gb;
        return a.option_id === "Option_1_North_of_Beef_Bend" ? -1 : 1;
      });
      var maxGross = Math.max.apply(null, core.map(function (o) { return Number((o.v4_transport && o.v4_transport.total_10yr_transport_gross_usd) || 0); })) || 1;
      var barX = 158, maxBarW = 228;
      var parts = [
        '<text x="4" y="16" font-size="10" font-weight="700" fill="var(--muted)">SCENARIO</text>',
        '<text x="158" y="16" font-size="10" font-weight="700" fill="var(--muted)">10-YR TAXPAYER BUS COST</text>',
        '<text x="394" y="16" font-size="10" font-weight="700" fill="var(--muted)">COST</text>',
        '<text x="536" y="16" text-anchor="end" font-size="10" font-weight="700" fill="var(--muted)">1-MI WALK</text>',
        '<line x1="0" y1="24" x2="540" y2="24" stroke="var(--border-light)" stroke-width="1"/>'
      ];

      core.forEach(function (opt, idx) {
        var tr = opt.v4_transport || {};
        var gross = Number(tr.total_10yr_transport_gross_usd || 0);
        var perm = Number(tr.perm_total_routes_base || 0);
        var swingYrs = Number(tr.swing_total_route_years_base || 0);
        var walkPct = Number(tr.walk_zone_pct_base || 0);
        var rowY = 32 + idx * 46;
        var barW = gross > 0 ? Math.max(8, Math.round((gross / maxGross) * maxBarW)) : 0;
        var barColor = gross === 0 ? "#137333" : (gross < 2000000 ? "#137333" : (opt.option_id === "Option_0_TTSD_Proposed_B2" ? "#d93025" : "#e37400"));
        var walkColor = walkPct >= 64 ? "#137333" : (walkPct >= 52 ? "#b06000" : "#c5221f");
        var routeSub = opt.option_id === "Option_5A_Trigger_West_Redraw"
          ? "0 in 2028 · +0.9 after trigger"
          : (perm === 0
            ? "0 extra routes"
            : (swingYrs > 0 ? "+" + perm.toFixed(1) + " perm + " + swingYrs + " shuttle" : "+" + perm.toFixed(1) + " extra route"));
        var lbl = SHORT_NAME[opt.option_id] || ((OPTION_META[opt.option_id] && OPTION_META[opt.option_id].name) || opt.option_id);

        parts.push('<g class="home-bus-row" data-idx="' + idx + '" style="cursor:pointer;">');
        parts.push('<rect x="0" y="' + rowY + '" width="540" height="42" rx="6" fill="transparent"/>');
        parts.push('<text x="4" y="' + (rowY + 15) + '" font-size="11.5" font-weight="700" fill="var(--ink)">' + esc(lbl) + "</text>");
        parts.push('<text x="4" y="' + (rowY + 29) + '" font-size="10" fill="var(--muted)">' + esc(routeSub) + "</text>");
        parts.push('<rect x="' + barX + '" y="' + (rowY + 8) + '" width="' + maxBarW + '" height="20" rx="4" fill="var(--surface)" stroke="var(--border-light)"/>');
        if (barW > 0) {
          parts.push('<rect x="' + barX + '" y="' + (rowY + 8) + '" width="' + barW + '" height="20" rx="4" fill="' + barColor + '"/>');
        }
        parts.push('<text x="394" y="' + (rowY + 22) + '" font-size="12" font-weight="800" fill="' + (gross > 2000000 ? barColor : "var(--ink)") + '">' + (gross === 0 ? "$0" : fmtUsdM(gross)) + "</text>");
        parts.push('<text x="536" y="' + (rowY + 22) + '" text-anchor="end" font-size="11.5" font-weight="700" fill="' + walkColor + '">' + walkPct.toFixed(1) + "%</text>");
        parts.push("</g>");
      });

      parts.push('<line x1="' + barX + '" y1="264" x2="' + (barX + maxBarW) + '" y2="264" stroke="var(--border)" stroke-width="1"/>');
      parts.push('<text x="' + barX + '" y="276" font-size="9.5" fill="var(--muted)">$0</text>');
      parts.push('<text x="' + (barX + Math.round(maxBarW * 0.5)) + '" y="276" text-anchor="middle" font-size="9.5" fill="var(--muted)">' + fmtUsdM(maxGross * 0.5) + "</text>");
      parts.push('<text x="' + (barX + maxBarW) + '" y="276" text-anchor="end" font-size="9.5" fill="var(--muted)">' + fmtUsdM(maxGross) + "</text>");

      busSvg.innerHTML = parts.join("");

      busSvg.querySelectorAll(".home-bus-row").forEach(function (rowEl) {
        var opt = core[Number(rowEl.getAttribute("data-idx"))];
        var tr = opt.v4_transport || {};
        var gross = Number(tr.total_10yr_transport_gross_usd || 0);
        var local = Number(tr.total_10yr_transport_local_usd || 0);
        var state = Math.max(0, gross - local);
        var tip = "<strong>" + esc((OPTION_META[opt.option_id] && OPTION_META[opt.option_id].name) || opt.option_id) + "</strong><br>" +
          "10-Yr Taxpayer Total: <strong>" + (gross === 0 ? "$0" : fmtUsdM(gross)) + "</strong>" +
          (gross > 0 ? " (" + fmtUsdM(local) + " local TTSD + " + fmtUsdM(state) + " state SSF)" : "") + "<br>" +
          "Routes: +" + Number(tr.perm_total_routes_base || 0).toFixed(1) + " permanent" +
          (tr.swing_total_route_years_base ? " + " + tr.swing_total_route_years_base + " shuttle route-yrs" : "") + "<br>" +
          "1-Mile Walk Access: <strong>" + Number(tr.walk_zone_pct_base || 0).toFixed(1) + "%</strong> &middot; Avg trip: " + Number(tr.mean_road_miles_base || 0).toFixed(2) + " mi";
        bindHomeTip(rowEl, tip);
      });
    }

    document.querySelectorAll("#home-map-pills button").forEach(function (btn) {
      btn.addEventListener("click", function () {
        renderHomeMiniMap(btn.getAttribute("data-layer"));
      });
    });
    renderHomeMiniMap("option0");
    renderHomeBusChart();
  }

  /* ================= PAGE 2: OPTIONS & COST SIMULATOR ================= */
  function initOptionsPage() {
    var data = window.TTSD_DATA;
    var PRESETS = CORE_OPTION_IDS.slice();
    var TABLE_SCENS = [
      { id: "v2_Base", label: "Expected Growth (Base)" },
      { id: "v2_Conservative", label: "Slower Homes" },
      { id: "v2_Aggressive", label: "Faster Homes" },
      { id: "v1_Base", label: "No New Homes" },
      { id: "2036-37 Base", label: "2036–37 West Side" }
    ];
    var TRANS_BASES = [
      { id: "local", label: "Net Local 30% (State Grant Pays 70%)" },
      { id: "gross", label: "Full Taxpayer Cost (100%)" },
      { id: "exclude", label: "Ignore Bus Costs (Headline)" }
    ];
    var STATE = {
      optionId: "Option_0_TTSD_Proposed_B2",
      ktPct: 100,
      arArtPct: 34.4,
      capBasis: "closure",
      transBasis: "local",
      lrPacing: "Base",
      tableScenario: "v2_Base"
    };

    var qOpt = new URLSearchParams(window.location.search || "").get("opt");
    if (qOpt && data.options.some(function (o) { return o.option_id === qOpt; })) STATE.optionId = qOpt;

    function schoolCap(s, opt, basis) {
      if (basis === "lrfp_main") return s.capacities.lrfp_main;
      if (basis === "lrfp_portables") return s.capacities.lrfp_portables;
      if (opt.sim.dc_portables_retained && s.name === "Deer Creek") return s.capacities.lrfp_portables;
      return s.capacities.closure;
    }

    function syncSplit() {
      var opt = data.options.find(function (o) { return o.option_id === STATE.optionId; });
      STATE.arArtPct = Number((opt.sim.default_ar_art_share * 100).toFixed(1));
      document.getElementById("sim-split-slider").value = String(STATE.arArtPct);
    }

    function applyPreset(oid, kt, cap, tb) {
      STATE.optionId = oid;
      STATE.ktPct = kt;
      STATE.capBasis = cap;
      if (tb) STATE.transBasis = tb;
      document.getElementById("sim-opt-select").value = oid;
      document.getElementById("sim-kt-slider").value = String(kt);
      syncSplit();
      render();
    }

    syncSplit();
    document.getElementById("try-slow-kt").addEventListener("click", function () {
      applyPreset("Option_0_TTSD_Proposed_B2", 75, "closure");
      showToast("Loaded District Plan with 25% slower Kingston Terrace building");
    });
    document.getElementById("try-lrfp").addEventListener("click", function () {
      applyPreset("Option_0_TTSD_Proposed_B2", 100, "lrfp_main");
      showToast("Loaded District Plan vs. 2024 classroom counts (6,425 seats)");
    });
    document.getElementById("sim-reset-btn").addEventListener("click", function () {
      STATE.lrPacing = "Base";
      applyPreset("Option_0_TTSD_Proposed_B2", 100, "closure", "local");
    });

    var coreOpts = getCoreOptions(data);
    var stressOpts = getStressTestOptions(data);
    var sel = document.getElementById("sim-opt-select");
    sel.innerHTML =
      '<optgroup label="5 Main Scenarios (Overview)">' +
      coreOpts.map(function (o) {
        var lbl = (OPTION_META[o.option_id] && OPTION_META[o.option_id].name) || o.option_label;
        return '<option value="' + esc(o.option_id) + '">' + esc(lbl) + "</option>";
      }).join("") +
      '</optgroup><optgroup label="5 Other Tested Scenarios">' +
      stressOpts.map(function (o) {
        var lbl = (OPTION_META[o.option_id] && OPTION_META[o.option_id].name) || o.option_label;
        return '<option value="' + esc(o.option_id) + '">' + esc(lbl) + "</option>";
      }).join("") +
      "</optgroup>";
    sel.value = STATE.optionId;
    sel.addEventListener("change", function () {
      STATE.optionId = sel.value;
      syncSplit();
      render();
    });

    var presetWrap = document.getElementById("sim-preset-pills");
    presetWrap.innerHTML = PRESETS.map(function (id) {
      var o = data.options.find(function (x) { return x.option_id === id; });
      var lbl = (OPTION_META[id] && OPTION_META[id].name) || o.short_label;
      return '<button type="button" class="pill-btn" data-opt="' + esc(id) + '">' + esc(lbl) + "</button>";
    }).join("");
    presetWrap.querySelectorAll("button").forEach(function (b) {
      b.addEventListener("click", function () {
        STATE.optionId = b.getAttribute("data-opt");
        sel.value = STATE.optionId;
        syncSplit();
        render();
      });
    });

    document.getElementById("sim-cap-btns").innerHTML = [
      { id: "closure", lbl: "Closure Rule (5,850)" },
      { id: "lrfp_main", lbl: "2024 Rooms (6,425)" },
      { id: "lrfp_portables", lbl: "With Portables (6,825)" }
    ].map(function (b) {
      return '<button type="button" class="pill-btn" data-cap="' + b.id + '">' + esc(b.lbl) + "</button>";
    }).join("");
    document.querySelectorAll("#sim-cap-btns button").forEach(function (b) {
      b.addEventListener("click", function () { STATE.capBasis = b.getAttribute("data-cap"); render(); });
    });

    document.getElementById("sim-trans-btns").innerHTML = TRANS_BASES.map(function (t) {
      return '<button type="button" class="pill-btn" data-tb="' + t.id + '">' + esc(t.label) + "</button>";
    }).join("");
    document.querySelectorAll("#sim-trans-btns button").forEach(function (b) {
      b.addEventListener("click", function () { STATE.transBasis = b.getAttribute("data-tb"); render(); });
    });

    document.getElementById("sim-lr-btns").innerHTML = [
      { id: "Low", lbl: "Slower Pace" },
      { id: "Base", lbl: "Expected Pace" },
      { id: "High", lbl: "Faster Pace" }
    ].map(function (p) {
      return '<button type="button" class="pill-btn" data-lr="' + p.id + '">' + esc(p.lbl) + "</button>";
    }).join("");
    document.querySelectorAll("#sim-lr-btns button").forEach(function (b) {
      b.addEventListener("click", function () { STATE.lrPacing = b.getAttribute("data-lr"); render(); });
    });

    document.getElementById("sim-kt-slider").addEventListener("input", function (e) {
      STATE.ktPct = parseInt(e.target.value, 10);
      render();
    });
    document.getElementById("sim-split-slider").addEventListener("input", function (e) {
      STATE.arArtPct = parseFloat(e.target.value);
      render();
    });

    document.getElementById("sim-table-scen-btns").innerHTML = TABLE_SCENS.map(function (s) {
      return '<button type="button" class="pill-btn" data-scen="' + esc(s.id) + '">' + esc(s.label) + "</button>";
    }).join("");
    document.querySelectorAll("#sim-table-scen-btns button").forEach(function (b) {
      b.addEventListener("click", function () { STATE.tableScenario = b.getAttribute("data-scen"); renderScorecard(); });
    });

    function render() {
      var opt = data.options.find(function (o) { return o.option_id === STATE.optionId; });
      var vt = opt.v4_transport;
      document.querySelectorAll("#sim-preset-pills button").forEach(function (b) { b.classList.toggle("active", b.getAttribute("data-opt") === STATE.optionId); });
      document.querySelectorAll("#sim-cap-btns button").forEach(function (b) { b.classList.toggle("active", b.getAttribute("data-cap") === STATE.capBasis); });
      document.querySelectorAll("#sim-trans-btns button").forEach(function (b) { b.classList.toggle("active", b.getAttribute("data-tb") === STATE.transBasis); });
      document.querySelectorAll("#sim-lr-btns button").forEach(function (b) { b.classList.toggle("active", b.getAttribute("data-lr") === STATE.lrPacing); });

      var ktMult = STATE.ktPct / 100.0;
      var ktYield = ktMult * data.sim_globals.dc_kt_base_excess_2031;
      var deltaKt = (ktMult - 1.0) * data.sim_globals.dc_kt_base_excess_2031;
      document.getElementById("sim-kt-label").textContent = STATE.ktPct + "% (" + ktYield.toFixed(1) + " K-5)";

      var arArtFrac = STATE.arArtPct / 100.0;
      document.getElementById("sim-split-label").textContent = STATE.arArtPct.toFixed(1) + "% Art / " + (100 - STATE.arArtPct).toFixed(1) + "% DC";
      var shiftStudents = (arArtFrac - opt.sim.default_ar_art_share) * data.sim_globals.ar_sq_v2b_2031;
      document.getElementById("sim-split-note").textContent = opt.sim.ar_closes
        ? "Shifting " + (shiftStudents >= 0 ? "+" : "") + shiftStudents.toFixed(1) + " AR students vs. default."
        : "Alberta Rider stays open in this option.";

      var simHc = {};
      var baseHc = opt.variants.v2_Base.schools_hc;
      data.schools.forEach(function (s) { simHc[s.name] = baseHc[s.name]; });
      simHc["Alberta Rider"] += deltaKt * (opt.sim.kt_routing["Alberta Rider"] || 0);
      simHc["Deer Creek"] += deltaKt * (opt.sim.kt_routing["Deer Creek"] || 0);
      if (opt.sim.ar_closes) { simHc["Art Rutkin"] += shiftStudents; simHc["Deer Creek"] -= shiftStudents; }

      var totalHc = 0, totalCap = 0, ge95 = 0, ge100 = 0;
      var totalSections = 0, totalOptSections = 0, totalSmall = 0, totalAwk = 0, overRooms = 0;
      var rows = data.schools.map(function (s) {
        var closed = (s.name === "Alberta Rider" && opt.sim.ar_closes) || (s.name === "Mary Woodward" && opt.sim.mw_closes);
        var hc = closed ? 0 : Math.max(0, simHc[s.name]);
        var cap = schoolCap(s, opt, STATE.capBasis);
        var util = closed ? 0 : (100.0 * hc / cap);
        if (!closed) {
          totalHc += hc; totalCap += cap;
          if (util >= 95) ge95++;
          if (util >= 100) ge100++;
          var secsSingle = 0, smallLt38 = 0, awk = 0;
          s.grades_2031_shares.forEach(function (sh) {
            var g = hc * sh;
            if (g > 0) secsSingle += Math.ceil(g / 25.0);
            if (g < 38.0) smallLt38++;
            if (g > 50.0 && g < 63.0) awk++;
          });
          totalSections += secsSingle;
          totalOptSections += hc > 0 ? Math.ceil(hc / 25.0) : 0;
          totalSmall += smallLt38; totalAwk += awk;
          if (secsSingle > Math.round(cap / 25.0)) overRooms++;
        }
        return { school: s, closed: closed, hc: hc, cap: cap, util: util };
      });

      var dcRow = rows.find(function (r) { return r.school.name === "Deer Creek"; });
      var artRow = rows.find(function (r) { return r.school.name === "Art Rutkin"; });
      var arRow = rows.find(function (r) { return r.school.name === "Alberta Rider"; });

      var dcRiskTriggered = dcRow.util >= 100.0;
      var dcRiskUsd = dcRiskTriggered ? data.sim_globals.dc_portable_risk_mid_usd : 0.0;
      var fin = opt.finance_10yr;
      var preTransNet = fin.true_10yr_site_facility_savings + fin.swing_site_portable_bond_avoidance - fin.reopening_transition_friction_cost - fin.bond_2025_stranded_exposure - dcRiskUsd;
      var permTransUsd = STATE.transBasis === "exclude" ? 0 : (STATE.transBasis === "gross" ? vt.perm_10yr_transport_gross_usd : vt.perm_10yr_transport_local_usd);
      var swingTransUsd = STATE.transBasis === "exclude" ? 0 : (STATE.transBasis === "gross" ? vt.swing_10yr_transport_gross_usd : vt.swing_10yr_transport_local_usd);
      var totalTransUsd = permTransUsd + swingTransUsd;
      var netAfterTrans = preTransNet - totalTransUsd;
      var netInclRepl = netAfterTrans - fin.replacement_school_capital_risk_if_disposed;

      var lrScen = data.sim_globals.long_range_2036.scenarios[STATE.lrPacing];
      var west36Base = lrScen["West-Side Total"].projected[5];
      var dcExc36 = lrScen["Deer Creek"].housing_excess[5];
      var west36Sim = west36Base + (ktMult - 1.0) * Math.min(dcExc36, data.sim_globals.dc_kt_base_excess_2031);
      var westCap = opt.sim.ar_closes ? (opt.sim.dc_portables_retained ? 1675 : 1600) : (opt.sim.mw_closes ? 1650 : 2100);
      var west36Util = 100.0 * west36Sim / westCap;
      var west36Headroom = westCap - west36Sim;

      var basisTitle = STATE.transBasis === "exclude" ? "Ignoring Buses" : (STATE.transBasis === "gross" ? "100% Full Tax Cost" : "30% Local Share");
      var vBadge = ge100 > 0 || west36Util >= 100 ? "badge badge-err" : (ge95 > 0 || west36Util >= 95 ? "badge badge-warn" : "badge badge-ok");
      var vText = ge100 > 0 ? "Overcrowded (" + ge100 + " school >=100%)" : (ge95 > 0 ? "Tight Capacity (" + ge95 + " school >=95%)" : "Balanced (0 tight schools)");

      var activeTitle = (OPTION_META[opt.option_id] && OPTION_META[opt.option_id].name) || opt.option_label;
      var banner = document.getElementById("sim-verdict-banner");
      banner.className = "card " + (ge100 > 0 ? "card-danger" : (ge95 > 0 ? "" : "card-featured"));
      banner.innerHTML =
        '<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:6px;">' +
        '  <strong style="font-size:15.5px;">' + esc(activeTitle) + "</strong>" +
        '  <span class="' + vBadge + '">' + esc(vText) + "</span>" +
        "</div>" +
        '<p style="margin:0;font-size:14px;">' + esc((OPTION_META[opt.option_id] && OPTION_META[opt.option_id].summary) || opt.description) + " Deer Creek sits at " + dcRow.util.toFixed(1) + "%, Art Rutkin at " + artRow.util.toFixed(1) + "%" +
        (arRow.closed ? " (Alberta Rider closes)" : ", Alberta Rider at " + arRow.util.toFixed(1) + "%") +
        ". <strong>" + vt.walk_zone_pct_base.toFixed(1) + "% of kids can walk &le;1 mi</strong> (+" + vt.perm_total_routes_base.toFixed(2) + " permanent bus routes). Net 10-Yr (" + esc(basisTitle) + "): <strong>" + fmtUsdM(netAfterTrans) + "</strong>.</p>" +
        '<div class="tech-detail">Kids moving (2028–29): ' + opt.reassigned_2028_29.toFixed(0) + " · 2036–37 West Side (" + esc(STATE.lrPacing) + "): " + west36Util.toFixed(1) + "% (" + (west36Headroom >= 0 ? "+" : "") + west36Headroom.toFixed(0) + " seats) · Net incl. $50M Replacement School Risk: " + fmtUsdM(netInclRepl) + ".</div>";

      var distUtil = totalCap > 0 ? (100.0 * totalHc / totalCap) : 0;
      document.getElementById("sim-dist-badge").innerHTML =
        totalHc.toFixed(1) + " / " + totalCap.toLocaleString() + " (" + distUtil.toFixed(1) + '%) · <span class="' + (ge100 > 0 ? "text-err" : (ge95 > 0 ? "text-warn" : "text-ok")) + '">Tight (&ge;95%): ' + ge95 + " | Over (100%+): " + ge100 + "</span>";

      var svg = document.getElementById("sim-bars-svg");
      var padL = 110, padR = 148, padT = 24, padB = 26, W = 680, H = 390;
      var plotW = W - padL - padR, rowH = (H - padT - padB) / 11;
      var xPx = function (u) { return padL + (Math.min(130, Math.max(0, u)) / 130) * plotW; };
      var bHtml = '<rect x="' + xPx(70).toFixed(1) + '" y="' + padT + '" width="' + (xPx(90) - xPx(70)).toFixed(1) + '" height="' + (H - padT - padB) + '" fill="var(--green-tint)" opacity="0.7" />';
      [0, 50, 70, 90, 95, 100, 120].forEach(function (t) {
        var x = xPx(t).toFixed(1), isD = t === 95 || t === 100;
        var col = t === 100 ? "var(--red)" : (t === 95 ? "var(--amber)" : "var(--border)");
        bHtml += '<line x1="' + x + '" y1="' + padT + '" x2="' + x + '" y2="' + (H - padB) + '" stroke="' + col + '" stroke-width="' + (isD ? "1.6" : "1") + '" ' + (isD ? 'stroke-dasharray="4 3"' : "") + " />";
        bHtml += t === 95
          ? '<text x="' + x + '" y="15" text-anchor="middle" fill="var(--amber)" font-size="11" font-weight="700">95%</text>'
          : '<text x="' + x + '" y="' + (H - 8) + '" text-anchor="middle" fill="' + (t === 100 ? "var(--red)" : "var(--muted)") + '" font-size="11.5" font-weight="' + (t === 100 ? "700" : "500") + '">' + t + "%</text>";
      });
      rows.forEach(function (r, idx) {
        var y = padT + idx * rowH, bh = rowH - 8;
        bHtml += '<text x="' + (padL - 8) + '" y="' + (y + bh * 0.72).toFixed(1) + '" text-anchor="end" fill="' + (r.closed ? "var(--muted)" : "var(--ink)") + '" font-size="12" font-weight="' + (r.school.west_side ? "700" : "500") + '">' + esc(r.school.short_name) + "</text>";
        bHtml += '<rect x="' + padL + '" y="' + (y + 2) + '" width="' + plotW + '" height="' + bh + '" rx="4" fill="var(--surface-2)" opacity="0.75" />';
        if (r.closed) {
          bHtml += '<text x="' + (padL + 8) + '" y="' + (y + bh * 0.72).toFixed(1) + '" fill="var(--muted)" font-size="11.5" font-style="italic">Closed / Temporary Swing Only</text>';
        } else {
          var w = Math.max(2, xPx(r.util) - padL), c = utilColor(r.util);
          bHtml += '<rect class="sim-bar" data-name="' + esc(r.school.name) + '" data-hc="' + r.hc.toFixed(1) + '" data-cap="' + r.cap + '" data-util="' + r.util.toFixed(1) + '" x="' + padL + '" y="' + (y + 2) + '" width="' + w.toFixed(1) + '" height="' + bh + '" rx="4" fill="' + c + '" />';
          var flag = r.util >= 100 ? " OVER" : (r.util >= 95 ? " HIGH" : "");
          bHtml += '<text x="' + (W - padR + 8) + '" y="' + (y + bh * 0.72).toFixed(1) + '" fill="' + (r.util >= 95 ? c : "var(--ink)") + '" font-size="12" font-weight="700">' + r.hc.toFixed(0) + "/" + r.cap + " (" + r.util.toFixed(1) + "%)" + flag + "</text>";
        }
      });
      svg.innerHTML = bHtml;
      svg.querySelectorAll(".sim-bar").forEach(function (el) {
        el.addEventListener("mousemove", function (e) {
          showTip(e, "<strong>" + esc(el.getAttribute("data-name")) + "</strong><br>" + el.getAttribute("data-hc") + " of " + el.getAttribute("data-cap") + " seats (<strong>" + el.getAttribute("data-util") + "% full</strong>)");
        });
        el.addEventListener("mouseleave", hideTip);
      });

      var dBus = vt.delta_bus_students_vs_sq;
      document.getElementById("sim-walk-card").innerHTML =
        '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;"><h3>Walk Zones &amp; Extra Bus Routes</h3><span class="badge ' + (vt.walk_zone_pct_base < 55 ? "badge-err" : "badge-ok") + '">' + vt.walk_zone_pct_base.toFixed(1) + "% Can Walk</span></div>" +
        '<div class="grid-2" style="gap:8px;font-size:12.5px;">' +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">Avg Trip to School</div><strong class="tabular" style="font-size:1.1rem;">' + vt.mean_road_miles_base.toFixed(2) + ' mi</strong><div class="text-muted" style="font-size:11px;">Walk range ' + vt.walk_zone_pct_high_circ.toFixed(1) + "%–" + vt.walk_zone_pct_low_circ.toFixed(1) + "%</div></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">Added Bus Riders</div><strong class="tabular ' + (dBus > 100 ? "text-err" : "") + '" style="font-size:1.1rem;">' + (dBus >= 0 ? "+" : "") + dBus.toFixed(1) + '</strong><div class="text-muted" style="font-size:11px;">Total ' + vt.bus_eligible_students_base.toFixed(0) + " riders</div></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">New Perm. Bus Routes</div><strong class="tabular" style="font-size:1.1rem;">+' + vt.perm_total_routes_base.toFixed(2) + '</strong><div class="text-muted" style="font-size:11px;">' + vt.perm_corridor_delta_routes_base.toFixed(2) + " zone + " + vt.perm_twi_hub_shuttle_routes_base.toFixed(2) + " Dual-Lang</div></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">Temp. Construction Buses</div><strong class="tabular" style="font-size:1.1rem;">' + (vt.swing_total_route_years_base > 0 ? vt.swing_total_route_years_base + " bus-yrs" : "None") + '</strong><div class="text-muted" style="font-size:11px;">' + (vt.swing_years > 0 ? "2-yr shuttles (Durham " + vt.swing_durham_routes_base + " + BP " + vt.swing_bridgeport_routes_base + ")" : "Zero construction shuttles") + "</div></div>" +
        "</div>";

      document.getElementById("sim-finance-card").innerHTML =
        '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;"><h3>10-Year Money Bottom Line (2027–2036)</h3><span class="badge badge-info">' + esc(basisTitle) + "</span></div>" +
        '<div style="display:flex;flex-direction:column;gap:5px;font-size:12.5px;">' +
        '  <div style="display:flex;justify-content:space-between;"><span>True Site &amp; Building Savings (' + fin.closure_operating_years + ' yrs):</span><strong class="tabular">' + fmtUsdM(fin.true_10yr_site_facility_savings) + "</strong></div>" +
        '  <div style="display:flex;justify-content:space-between;"><span>Portables Avoided During Construction:</span><strong class="tabular">' + fmtUsdM(fin.swing_site_portable_bond_avoidance) + "</strong></div>" +
        (fin.reopening_transition_friction_cost > 0 ? '  <div style="display:flex;justify-content:space-between;" class="text-warn"><span>2030 Reopening Cost:</span><strong class="tabular">-' + fmtUsdM(fin.reopening_transition_friction_cost).replace("+$", "$") + "</strong></div>" : "") +
        (fin.bond_2025_stranded_exposure > 0 ? '  <div style="display:flex;justify-content:space-between;" class="text-err"><span>Lost 2025 Bond Spend (Woodward):</span><strong class="tabular">-' + fmtUsdM(fin.bond_2025_stranded_exposure).replace("+$", "$") + "</strong></div>" : "") +
        '  <div style="display:flex;justify-content:space-between;" class="' + (dcRiskTriggered ? "text-err" : "text-muted") + '"><span>Deer Creek Portable Risk (' + dcRow.util.toFixed(1) + '% full):</span><strong class="tabular">' + (dcRiskTriggered ? "-$1.15M" : "$0.00M") + "</strong></div>" +
        '  <div style="display:flex;justify-content:space-between;" class="' + (permTransUsd > 0 ? "text-err" : "text-muted") + '"><span>Permanent New Bus Routes (' + vt.active_operating_years + ' yrs):</span><strong class="tabular">-' + fmtUsdM(permTransUsd).replace("+$", "$") + "</strong></div>" +
        '  <div style="display:flex;justify-content:space-between;" class="' + (swingTransUsd > 0 ? "text-err" : "text-muted") + '"><span>Temp. Construction Shuttles (' + (vt.swing_years > 0 ? "2 yrs" : "0 yrs") + '):</span><strong class="tabular">-' + fmtUsdM(swingTransUsd).replace("+$", "$") + "</strong></div>" +
        '  <div style="border-top:1px solid var(--border);padding-top:6px;display:flex;justify-content:space-between;font-weight:700;font-size:13.5px;"><span>Net 10-Yr Result (' + esc(basisTitle) + '):</span><span class="tabular ' + (netAfterTrans < 0 ? "text-err" : (netAfterTrans > 0 ? "text-ok" : "")) + '">' + fmtUsdM(netAfterTrans) + "</span></div>" +
        '  <div style="display:flex;justify-content:space-between;font-size:12px;"><span>$50M+ Building Kept? (Incl. Repl. Risk):</span><strong class="tabular ' + (fin.replacement_school_capital_risk_if_disposed > 0 ? "text-err" : "text-ok") + '">' + (fin.replacement_school_capital_risk_if_disposed > 0 ? "At Risk (" + fmtUsdM(netInclRepl) + ")" : "Kept (+$50M)") + "</strong></div>" +
        "</div>";

      var meanClass = totalSections > 0 ? (totalHc / totalSections) : 0;
      var lrNameMap = { Low: "Slower", Base: "Expected", High: "Faster" };
      document.getElementById("sim-split-card").innerHTML =
        '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;"><h3>Classrooms &amp; 2036–37 Seat Outlook</h3><span class="badge ' + (totalSmall === 0 ? "badge-ok" : "badge-warn") + '">' + totalSmall + " small grades (&lt;38)</span></div>" +
        '<div class="grid-2" style="gap:8px;font-size:12.5px;">' +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">Homerooms &amp; Class Size</div><strong class="tabular" style="font-size:1.1rem;">' + totalSections + " (" + meanClass.toFixed(1) + " avg)</strong></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">Schools Over Room Cap</div><strong class="tabular ' + (overRooms > 1 ? "text-warn" : "") + '" style="font-size:1.1rem;">' + overRooms + ' of 11</strong></div>' +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">2036–37 West (' + esc(lrNameMap[STATE.lrPacing] || STATE.lrPacing) + ')</div><strong class="tabular" style="font-size:1.1rem;">' + west36Sim.toFixed(0) + " (" + west36Util.toFixed(1) + "%)</strong></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">2036–37 West Headroom</div><strong class="tabular ' + (west36Headroom < 0 ? "text-err" : "text-ok") + '" style="font-size:1.1rem;">' + (west36Headroom >= 0 ? "+" : "") + west36Headroom.toFixed(0) + " / " + westCap + " seats</strong></div>" +
        "</div>";

      renderScorecard();
    }

    function renderScorecard() {
      var scen = STATE.tableScenario;
      var is2036 = scen === "2036-37 Base";
      document.querySelectorAll("#sim-table-scen-btns button").forEach(function (b) { b.classList.toggle("active", b.getAttribute("data-scen") === scen); });
      var tbLabel = STATE.transBasis === "exclude" ? "10-Yr Net (No Bus)" : (STATE.transBasis === "gross" ? "10-Yr Net (100% Tax)" : "10-Yr Net (30% Local)");
      var head =
        '<thead><tr><th>Policy Choice</th><th class="num">Kids Moving</th><th class="num">Alberta Rider</th><th class="num">Art Rutkin</th><th class="num">Deer Creek</th><th class="num">Tualatin</th><th class="num">Woodward</th><th class="num">Walk &le;1 Mi</th><th class="num">+Bus Routes</th><th class="num">Tight / Over</th><th class="num">' + esc(tbLabel) + "</th></tr></thead>";
      function rowHtml(opt) {
        var vt = opt.v4_transport;
        var u = is2036 ? opt.outlook_2036_base.west_utils : opt.variants[scen].schools_util_pct;
        var ge = is2036 ? (opt.outlook_2036_base.west_ge_95 + " / " + opt.outlook_2036_base.west_ge_100) : (opt.variants[scen].schools_ge_95 + " / " + opt.variants[scen].schools_ge_100);
        var netVal = STATE.transBasis === "exclude" ? opt.finance_10yr.net_10yr_true_savings_ex_replacement : (STATE.transBasis === "gross" ? vt.net_10yr_after_transport_gross_usd : vt.net_10yr_after_transport_local_usd);
        var metaObj = OPTION_META[opt.option_id] || {};
        var shortLbl = metaObj.name || opt.short_label;
        var descTxt = metaObj.shortDesc || opt.option_label;
        var tuaCell = (u && u.Tualatin != null) ? '<span class="' + utilBadgeClass(u.Tualatin) + '">' + u.Tualatin.toFixed(1) + "%</span>" : '<span class="text-muted">&mdash;</span>';
        return (
          '<tr class="clickable-row ' + (opt.option_id === STATE.optionId ? "row-selected" : "") + '" data-opt-id="' + esc(opt.option_id) + '">' +
          "<td><strong>" + esc(shortLbl) + '</strong><div class="text-muted" style="font-size:12px;margin-top:2px;line-height:1.35;">' + esc(descTxt) + "</div></td>" +
          '<td class="num">' + opt.reassigned_2028_29.toFixed(0) + "</td>" +
          '<td class="num">' + (opt.sim.ar_closes ? '<span class="text-muted">Closed</span>' : u["Alberta Rider"].toFixed(1) + "%") + "</td>" +
          '<td class="num"><span class="' + utilBadgeClass(u["Art Rutkin"]) + '">' + u["Art Rutkin"].toFixed(1) + "%</span></td>" +
          '<td class="num"><span class="' + utilBadgeClass(u["Deer Creek"]) + '">' + u["Deer Creek"].toFixed(1) + "%</span></td>" +
          '<td class="num">' + tuaCell + "</td>" +
          '<td class="num">' + (opt.sim.mw_closes ? '<span class="text-muted">Closed</span>' : u["Mary Woodward"].toFixed(1) + "%") + "</td>" +
          '<td class="num">' + vt.walk_zone_pct_base.toFixed(1) + "%</td>" +
          '<td class="num">' + vt.perm_total_routes_base.toFixed(1) + "</td>" +
          '<td class="num">' + ge + "</td>" +
          '<td class="num"><strong class="' + (netVal < 0 ? "text-err" : (netVal > 0 ? "text-ok" : "")) + '">' + fmtUsdM(netVal) + "</strong></td>" +
          "</tr>"
        );
      }
      var tbl = document.getElementById("sim-scorecard-table");
      tbl.innerHTML = head + "<tbody>" + coreOpts.map(rowHtml).join("") + "</tbody>";
      var otherTbl = document.getElementById("sim-other-table");
      if (otherTbl) otherTbl.innerHTML = head + "<tbody>" + stressOpts.map(rowHtml).join("") + "</tbody>";
      [tbl, otherTbl].forEach(function (tEl) {
        if (!tEl) return;
        tEl.querySelectorAll("tbody tr[data-opt-id]").forEach(function (tr) {
          tr.addEventListener("click", function () {
            STATE.optionId = tr.getAttribute("data-opt-id");
            document.getElementById("sim-opt-select").value = STATE.optionId;
            syncSplit();
            render();
            var labEl = document.getElementById("live-lab");
            if (labEl && labEl.scrollIntoView) labEl.scrollIntoView({ behavior: "smooth", block: "start" });
          });
        });
      });
    }

    render();
  }

  /* ================= PAGE 3: MAP & LIVE STREET LOOKUP ================= */
  function initMapPage() {
    var data = window.TTSD_DATA;
    var METRICS = [
      { key: "util_2026_27_pct", label: "How Full Schools Are Today (%)", fmt: function (v) { return v.toFixed(1) + "%"; }, tone: "risk" },
      { key: "incremental_k5_2027_31", label: "Extra Kids From New Homes (by 2031)", fmt: function (v) { return (v >= 0 ? "+" : "") + Math.round(v).toLocaleString(); }, tone: "risk" },
      { key: "acs_65_plus_pct", label: "Households Age 65 or Older (%)", fmt: function (v) { return v.toFixed(1) + "%"; }, tone: "warn" },
      { key: "acs_kids_lt18_pct", label: "Households With Kids Under 18 (%)", fmt: function (v) { return v.toFixed(1) + "%"; }, tone: "good" },
      { key: "sfr_1990_2009_pct", label: "Homes Built in 1990–2009 (%)", fmt: function (v) { return v.toFixed(1) + "%"; }, tone: "warn" },
      { key: "sfr_resale_5yr_pct", label: "Homes Sold in Last 5 Years (%)", fmt: function (v) { return v.toFixed(1) + "%"; }, tone: "blue" },
      { key: "sale_price_2022_25", label: "Typical Home Sale Price (2022–25)", fmt: function (v) { return "$" + Math.round(v / 1000) + "k"; }, tone: "blue" }
    ];
    var STATE = {
      layer: "option0",
      metric: "util_2026_27_pct",
      selectedSchool: "Alberta Rider",
      selectedShift: 4,
      selectedOpt1Area: "A",
      showPins: true,
      showWalkCircles: true,
      streetQuery: "",
      streetFilter: "all",
      selectedStreetIdx: null
    };

    function fillColor(val, minV, maxV, tone) {
      var t = maxV > minV ? Math.max(0, Math.min(1, (val - minV) / (maxV - minV))) : 0.5;
      var pct = Math.round(18 + t * 66);
      var base = "#1a73e8";
      if (tone === "risk") base = t > 0.7 ? "#d93025" : (t > 0.42 ? "#e37400" : "#1a73e8");
      else if (tone === "good") base = "#188038";
      else if (tone === "warn") base = "#e37400";
      return "color-mix(in srgb, " + base + " " + pct + "%, var(--card-bg))";
    }

    function renderMap() {
      document.querySelectorAll("#map-layer-pills button").forEach(function (b) { b.classList.toggle("active", b.getAttribute("data-layer") === STATE.layer); });
      document.getElementById("map-metric-wrap").classList.toggle("hidden", STATE.layer !== "current");
      document.querySelectorAll("[data-quick-school]").forEach(function (b) { b.classList.toggle("active", b.getAttribute("data-quick-school") === STATE.selectedSchool); });

      var mDef = METRICS.find(function (m) { return m.key === STATE.metric; });
      var vals = data.schools.map(function (s) { return Number(s.metrics[mDef.key] || 0); });
      var minV = Math.min.apply(null, vals), maxV = Math.max.apply(null, vals);

      var opt1Obj = data.options.find(function (o) { return o.option_id === "Option_1_North_of_Beef_Bend"; }) || data.options.find(function (o) { return o.option_id === "Option_1_Keep_AR_West_Redraw"; });
      var opt2Obj = data.options.find(function (o) { return o.option_id === "Option_2_Mothball_Swing_Reopen"; });
      var opt5aObj = data.options.find(function (o) { return o.option_id === "Option_5A_Trigger_West_Redraw"; });
      var opt1Util = opt1Obj && opt1Obj.variants && opt1Obj.variants.v2_Base ? opt1Obj.variants.v2_Base.schools_util_pct : null;
      var opt2Util = opt2Obj && opt2Obj.variants && opt2Obj.variants.v2_Base ? opt2Obj.variants.v2_Base.schools_util_pct : null;
      var isOpt1Map = STATE.layer === "option1" || STATE.layer === "option5a";
      var OPT2_SHIFTS = [1, 2, 7, 8, 9];
      var nbMeta = data.option1_nb_meta || { bx_a: 300.2, by_a: 250.4, bx_b: 403.5, by_b: 309.5, streets_a: 49, homes_a: 618, streets_b: 41, homes_b: 458, walk_homes_a: 320, mean_mi_a_ar: 1.02, moved_a_svg_path: "", moved_b_svg_path: "" };
      var OPT1_AREAS = {
        A: {
          key: "A",
          title: "Area A: North of Beef Bend → Alberta Rider",
          from: "Deer Creek",
          to: "Alberta Rider",
          streets: nbMeta.streets_a,
          homes: nbMeta.homes_a,
          bx: nbMeta.bx_a,
          by: nbMeta.by_a,
          color: "#1a73e8",
          where: "All neighborhoods strictly north of SW Beef Bend Rd (leaving Deer Creek ES, SW 130th Ter, and all 1,577 Kingston Terrace homes in Deer Creek).",
          sample: "SW Peachtree Dr, SW Colyer Way, SW Willow Top Ln, SW Barrington Ter"
        },
        B: {
          key: "B",
          title: "Area B: Tualatin East of Hwy 99W → Tualatin ES",
          from: "Deer Creek",
          to: "Tualatin",
          streets: nbMeta.streets_b,
          homes: nbMeta.homes_b,
          bx: nbMeta.bx_b,
          by: nbMeta.by_b,
          color: "#0f766e",
          where: "The Tualatin city-limits neighborhood east of Hwy 99W (already routed to Tualatin ES in TTSD’s proposal)—lifts under-capacity Tualatin ES (55.8% → 75.5%) with zero walk zones lost.",
          sample: "SW 111th Ave, SW 110th Ave, SW Kiowa St, SW Hazelbrook Rd, SW Pueblo St"
        }
      };

      var SHIFT_UI = {
        1: { idx: 1, shortLbl: "Metzger → C.F. Tigard" },
        2: { idx: 2, shortLbl: "C.F. Tigard → Woodward" },
        3: { idx: 3, shortLbl: "AR → Art Rutkin" },
        4: { idx: 4, shortLbl: "AR → Deer Creek" },
        6: { idx: 5, shortLbl: "Deer Creek → Tualatin" },
        7: { idx: 6, shortLbl: "Bridgeport → Tualatin" },
        8: { idx: 7, shortLbl: "Bridgeport → Byrom" },
        9: { idx: 8, shortLbl: "Tualatin → Byrom" }
      };

      var viewTitle = document.getElementById("map-view-title");
      var viewDesc = document.getElementById("map-view-desc");
      if (viewTitle && viewDesc) {
        if (STATE.layer === "option0") {
          viewTitle.textContent = "Option 0 - District Proposal: 8 Moved Neighborhoods";
          viewDesc.textContent = "Colored areas (1–8) show neighborhoods moved in 2028–29. Solid dots = schools; dashed circles = 1-mile walk zones. Click any colored zone or badge to inspect.";
        } else if (STATE.layer === "option1") {
          viewTitle.textContent = "Option 1 - Recommendation: North of Beef Bend + Tualatin East of 99W";
          viewDesc.textContent = "Dashed gray = today’s borders. Solid green = Option 1 borders. Area A (blue) moves homes north of Beef Bend to AR; Area B (teal) moves Tualatin homes east of Hwy 99W to Tualatin ES.";
        } else if (STATE.layer === "option2") {
          viewTitle.textContent = "Option 2 - 2-Yr Construction Swing: Reopen AR (2030–31) + East Hubs";
          viewDesc.textContent = "In 2028–30 AR hosts Durham & Bridgeport construction. Starting 2030–31, AR reopens while East-Side Dual-Language shifts (Metzger, C.F. Tigard, Bridgeport & Tualatin) stay active.";
        } else if (STATE.layer === "option5a") {
          viewTitle.textContent = "Option 5A - Pause & Verify: Hold Today → Trigger Option 1 in 2029–30";
          viewDesc.textContent = "Holds Do Nothing lines in 2028–29 while verifying the 3,953 model & 2026–28 home builds, then applies the exact Option 1 borders (Area A + Area B green lines) shown here.";
        } else {
          viewTitle.textContent = "Do Nothing (2026–27 Lines): " + mDef.label;
          viewDesc.textContent = "Today’s 11 attendance boundaries unchanged (0 moved neighborhoods). Darker shading shows " + mDef.label.toLowerCase() + " (from " + mDef.fmt(minV) + " to " + mDef.fmt(maxV) + "). Click any school to inspect details.";
        }
      }

      var svg = document.getElementById("map-svg");
      var html = '<rect x="0" y="0" width="760" height="520" fill="var(--map-bg)" />';

      if (isOpt1Map) {
        var nbBnds = data.option1_nb_boundaries || data.option1_boundaries;
        var curDc = data.schools.find(function (x) { return x.name === "Deer Creek"; });
        var curAr = data.schools.find(function (x) { return x.name === "Alberta Rider"; });
        var curTu = data.schools.find(function (x) { return x.name === "Tualatin"; });
        nbBnds.forEach(function (b) {
          var isSel = b.name === STATE.selectedSchool;
          html += '<path class="map-zone" data-school="' + esc(b.name) + '" d="' + esc(b.svg_path) + '" fill="var(--surface)" fill-rule="evenodd" stroke="' + (isSel ? "var(--ink)" : "#94a3b8") + '" stroke-width="' + (isSel ? "3" : "1.1") + '" style="cursor:pointer;" />';
        });
        if (nbMeta.moved_a_svg_path) {
          html += '<path class="map-opt1-area" data-area="A" d="' + esc(nbMeta.moved_a_svg_path) + '" fill="#1a73e8" fill-opacity="' + (STATE.selectedOpt1Area === "A" ? "0.50" : "0.32") + '" fill-rule="evenodd" stroke="#1a73e8" stroke-width="1.8" style="cursor:pointer;" />';
        }
        if (nbMeta.moved_b_svg_path) {
          html += '<path class="map-opt1-area" data-area="B" d="' + esc(nbMeta.moved_b_svg_path) + '" fill="#0f766e" fill-opacity="' + (STATE.selectedOpt1Area === "B" ? "0.50" : "0.32") + '" fill-rule="evenodd" stroke="#0f766e" stroke-width="1.8" style="cursor:pointer;" />';
        }
        [curAr, curDc, curTu].forEach(function (cs) {
          if (cs) html += '<path d="' + esc(cs.map.svg_path) + '" fill="none" stroke="#64748b" stroke-width="1.7" stroke-dasharray="5 3" style="pointer-events:none;" />';
        });
        nbBnds.forEach(function (b) {
          if (b.boundary_modified) {
            html += '<path d="' + esc(b.svg_path) + '" fill="none" stroke="#137333" stroke-width="2.6" style="pointer-events:none;" />';
          }
        });
      } else {
        data.schools.forEach(function (s) {
          var isSel = s.name === STATE.selectedSchool;
          var fill = STATE.layer === "current" ? fillColor(Number(s.metrics[mDef.key] || 0), minV, maxV, mDef.tone) : "var(--surface)";
          html += '<path class="map-zone" data-school="' + esc(s.name) + '" d="' + esc(s.map.svg_path) + '" fill="' + fill + '" fill-rule="evenodd" stroke="' + (isSel ? "var(--ink)" : "#64748b") + '" stroke-width="' + (isSel ? "3" : "1.2") + '" style="cursor:pointer;" />';
        });
      }

      if (STATE.layer === "option0" || STATE.layer === "option2") {
        data.shifts.forEach(function (sh) {
          if (STATE.layer === "option2" && OPT2_SHIFTS.indexOf(sh.shift_num) === -1) return;
          var isSelSh = sh.shift_num === STATE.selectedShift;
          html += '<path class="map-shift-poly" data-shift="' + sh.shift_num + '" d="' + esc(sh.svg_path) + '" fill="' + esc(sh.color) + '" fill-opacity="' + (isSelSh ? "0.52" : "0.28") + '" fill-rule="evenodd" stroke="' + esc(sh.color) + '" stroke-width="' + (isSelSh ? "2.6" : "1.3") + '" style="cursor:pointer;" />';
        });
      }

      var walkR = data.map_meta.walk_circle_svg_r || 51.8;
      if (STATE.showWalkCircles) {
        data.schools.forEach(function (s) {
          var isSel = s.name === STATE.selectedSchool;
          html += '<circle cx="' + s.map.pin_x + '" cy="' + s.map.pin_y + '" r="' + walkR + '" fill="none" stroke="' + (isSel ? "var(--blue)" : "#64748b") + '" stroke-width="' + (isSel ? "2" : "1") + '" stroke-dasharray="4 3" opacity="' + (isSel ? "0.95" : "0.42") + '" style="pointer-events:none;" />';
        });
      }

      if (STATE.layer === "option0" || STATE.layer === "option2") {
        var SH_OFF = { 1: { dx: 24, dy: -16 }, 2: { dx: 18, dy: 6 }, 4: { dx: 24, dy: 24 }, 7: { dx: -22, dy: -18 } };
        data.shifts.forEach(function (sh) {
          if (STATE.layer === "option2" && OPT2_SHIFTS.indexOf(sh.shift_num) === -1) return;
          var so = SH_OFF[sh.shift_num] || { dx: 0, dy: 0 };
          var bx = sh.label_x + so.dx, by = sh.label_y + so.dy;
          var sui = SHIFT_UI[sh.shift_num] || { idx: sh.shift_num };
          html += '<g class="map-shift-poly" data-shift="' + sh.shift_num + '" style="cursor:pointer;"><circle cx="' + bx + '" cy="' + by + '" r="8.5" fill="' + esc(sh.color) + '" stroke="#ffffff" stroke-width="1.5" />' +
            '<text x="' + bx + '" y="' + (by + 3.2) + '" text-anchor="middle" fill="#ffffff" font-size="9.5" font-weight="800">' + sui.idx + "</text></g>";
        });
      } else if (isOpt1Map) {
        ["A", "B"].forEach(function (ak) {
          var ar = OPT1_AREAS[ak], isSelA = STATE.selectedOpt1Area === ak;
          html += '<g class="map-opt1-area" data-area="' + ak + '" style="cursor:pointer;"><circle cx="' + ar.bx + '" cy="' + ar.by + '" r="' + (isSelA ? "10" : "8.5") + '" fill="' + ar.color + '" stroke="#ffffff" stroke-width="1.8" />' +
            '<text x="' + ar.bx + '" y="' + (ar.by + 3.5) + '" text-anchor="middle" fill="#ffffff" font-size="10" font-weight="800">' + ak + "</text></g>";
        });
      }

      var OFF = { "Alberta Rider": { dx: 2, dy: -12 }, "Deer Creek": { dx: -14, dy: 8 }, "Bridgeport": { dx: 12, dy: 8 }, "Metzger": { dx: -14, dy: 12 }, "Mary Woodward": { dx: -16, dy: -6 } };
      data.schools.forEach(function (s) {
        var off = OFF[s.name] || { dx: 0, dy: 0 };
        var lx = s.map.label_x + off.dx, ly = s.map.label_y + off.dy;
        var isSel = s.name === STATE.selectedSchool;
        var subTxt = STATE.layer === "current"
          ? mDef.fmt(Number(s.metrics[mDef.key] || 0))
          : (isOpt1Map && opt1Util && opt1Util[s.name] != null
              ? (opt1Util[s.name].toFixed(1) + "% ('31)")
              : (STATE.layer === "option2" && opt2Util && opt2Util[s.name] != null
                  ? (s.name === "Alberta Rider" ? ("Reopens " + opt2Util[s.name].toFixed(1) + "%") : ((s.name === "Metzger" || s.name === "Bridgeport") ? ("Dual-Lang " + opt2Util[s.name].toFixed(1) + "%") : (opt2Util[s.name].toFixed(1) + "% ('31)")))
                  : (STATE.layer === "option0" && (s.name === "Alberta Rider" || s.name === "Metzger" || s.name === "Bridgeport")
                      ? (s.name === "Alberta Rider" ? "Closes (Plan)" : "Dual-Lang Only")
                      : (s.metrics.util_2026_27_pct + "% full"))));
        html += '<g style="pointer-events:none;paint-order:stroke fill;stroke:var(--map-label-halo);stroke-width:3.5px;stroke-linejoin:round;">' +
          '<text x="' + lx + '" y="' + (ly - 4) + '" text-anchor="middle" fill="var(--ink)" font-size="10.5" font-weight="' + (isSel ? "800" : "600") + '">' + esc(s.short_name) + "</text>" +
          '<text x="' + lx + '" y="' + (ly + 9) + '" text-anchor="middle" fill="var(--ink)" font-size="10.5" font-weight="700">' + esc(subTxt) + "</text>" +
          "</g>";
      });

      if (STATE.showPins) {
        data.schools.forEach(function (s) {
          var isSel = s.name === STATE.selectedSchool;
          html += '<circle cx="' + s.map.pin_x + '" cy="' + s.map.pin_y + '" r="' + (isSel ? "5.5" : "4") + '" fill="' + (isSel ? "var(--blue)" : "var(--ink)") + '" stroke="#ffffff" stroke-width="1.5" style="pointer-events:none;" />';
        });
      }

      if (STATE.selectedStreetIdx !== null && data.street_lookup.rows[STATE.selectedStreetIdx]) {
        var sr = data.street_lookup.rows[STATE.selectedStreetIdx];
        var sx = sr[12], sy = sr[13];
        html += '<g style="pointer-events:none;"><circle cx="' + sx + '" cy="' + sy + '" r="11" fill="var(--red)" fill-opacity="0.22" stroke="var(--red)" stroke-width="2" />' +
          '<circle cx="' + sx + '" cy="' + sy + '" r="4.5" fill="var(--red)" stroke="#ffffff" stroke-width="1.5" />' +
          '<text x="' + sx + '" y="' + (sy - 13) + '" text-anchor="middle" fill="var(--red)" font-size="10.5" font-weight="800" style="paint-order:stroke fill;stroke:var(--map-label-halo);stroke-width:3px;">' + esc(sr[0]) + "</text></g>";
      }

      var legTitle = STATE.layer === "current"
        ? mDef.label
        : (STATE.layer === "option0"
            ? "Option 0 - District Proposal (Zones 1–8)"
            : (STATE.layer === "option2"
                ? "Option 2 - 2-Yr Swing + Reopen AR"
                : (STATE.layer === "option5a" ? "Option 5A - Pause → Option 1" : "Option 1 - Recommendation")));
      var legSub = STATE.layer === "current"
        ? ("Low " + mDef.fmt(minV) + " · High " + mDef.fmt(maxV))
        : (isOpt1Map
            ? "Dashed gray = Old · Solid green = New line"
            : (STATE.layer === "option2"
                ? "AR hosts construction '28–'30, then reopens"
                : (STATE.showWalkCircles ? "Dots = Schools · Dashed circles = 1-mile walk" : "Dots = Schools · Colored zones 1–8 = Moved")));
      var legSub2 = isOpt1Map
        ? "Blue A = N of Beef Bend → AR · Teal B = E of 99W → Tualatin"
        : (STATE.layer === "option2" ? "Colored zones = East Dual-Language hub shifts" : "Click any school dot or colored zone 1–8 to inspect");
      html += '<g transform="translate(14, 444)"><rect x="0" y="0" width="292" height="62" rx="8" fill="var(--card-bg)" stroke="var(--border)" />' +
        '<text x="11" y="21" fill="var(--ink)" font-size="11" font-weight="700">' + esc(legTitle) + "</text>" +
        '<text x="11" y="38" fill="var(--muted)" font-size="10.5">' + esc(legSub) + "</text>" +
        '<text x="11" y="53" fill="var(--muted)" font-size="10">' + esc(legSub2) + "</text></g>";

      svg.innerHTML = html;
      svg.querySelectorAll(".map-zone").forEach(function (el) {
        var sName = el.getAttribute("data-school");
        var s = data.schools.find(function (x) { return x.name === sName; });
        el.addEventListener("click", function () { STATE.selectedSchool = sName; renderMap(); });
        el.addEventListener("mousemove", function (e) {
          var extra = "";
          if (isOpt1Map && opt1Util && opt1Util[s.name] != null) extra = "<br>" + (STATE.layer === "option5a" ? "Option 5A" : "Option 1") + " in 2031–32: <strong>" + opt1Util[s.name].toFixed(1) + "% full</strong>";
          else if (STATE.layer === "option2" && opt2Util && opt2Util[s.name] != null) extra = "<br>Option 2 in 2031–32: <strong>" + opt2Util[s.name].toFixed(1) + "% full</strong>";
          else extra = "<br>" + esc(mDef.label) + ": " + esc(mDef.fmt(Number(s.metrics[mDef.key] || 0)));
          showTip(e, "<strong>" + esc(s.name) + " Elementary</strong><br>Today: " + s.prelim_2026_27 + " of " + s.capacities.closure + " seats (" + s.metrics.util_2026_27_pct + "% full)" + extra);
        });
        el.addEventListener("mouseleave", hideTip);
      });
      svg.querySelectorAll(".map-shift-poly").forEach(function (el) {
        var snum = parseInt(el.getAttribute("data-shift"), 10);
        var sh = data.shifts.find(function (x) { return x.shift_num === snum; });
        el.addEventListener("click", function (e) { e.stopPropagation(); STATE.selectedShift = snum; renderMap(); });
        el.addEventListener("mousemove", function (e) {
          var sui = SHIFT_UI[sh.shift_num] || { idx: sh.shift_num };
          showTip(e, "<strong>Zone " + sui.idx + ": " + esc(sh.sending_school) + " &rarr; " + esc(sh.receiving_school) + "</strong><br>" + sh.n_res_parcels.toLocaleString() + " homes · Trip: " + sh.mean_current_road_mi.toFixed(2) + " &rarr; " + sh.mean_option0_road_mi.toFixed(2) + " mi");
        });
        el.addEventListener("mouseleave", hideTip);
      });
      svg.querySelectorAll(".map-opt1-area").forEach(function (el) {
        var ak = el.getAttribute("data-area"), ar = OPT1_AREAS[ak];
        el.addEventListener("click", function (e) { e.stopPropagation(); STATE.selectedOpt1Area = ak; renderMap(); });
        el.addEventListener("mousemove", function (e) {
          showTip(e, "<strong>" + esc(ar.title) + "</strong><br>" + ar.streets + " streets · " + ar.homes + " homes<br>Click to inspect");
        });
        el.addEventListener("mouseleave", hideTip);
      });

      renderProfile();
      renderShiftCard();
    }

    function renderProfile() {
      var s = data.schools.find(function (x) { return x.name === STATE.selectedSchool; });
      var m = s.metrics, cap = s.capacities;
      var sqWz = data.options.find(function (o) { return o.option_id === "Status_Quo_Baseline"; }).v4_transport.schools_walkzone[s.name];
      var o0Wz = data.options.find(function (o) { return o.option_id === "Option_0_TTSD_Proposed_B2"; }).v4_transport.schools_walkzone[s.name];
      var o1Wz = (data.options.find(function (o) { return o.option_id === "Option_1_North_of_Beef_Bend"; }) || data.options.find(function (o) { return o.option_id === "Option_1_Keep_AR_West_Redraw"; })).v4_transport.schools_walkzone[s.name];
      var o2Wz = data.options.find(function (o) { return o.option_id === "Option_2_Mothball_Swing_Reopen"; }).v4_transport.schools_walkzone[s.name];

      var activeWz = STATE.layer === "option0" ? o0Wz : (STATE.layer === "option2" ? o2Wz : (STATE.layer === "current" ? sqWz : o1Wz));
      var viewShort = STATE.layer === "current" ? "Do Nothing" : (STATE.layer === "option0" ? "Option 0" : (STATE.layer === "option2" ? "Option 2" : (STATE.layer === "option5a" ? "Option 5A" : "Option 1")));

      var statusNote = "";
      if (STATE.layer === "option2") {
        if (s.name === "Alberta Rider") {
          statusNote = "Option 2 hosts Durham (2028–29) and Bridgeport (2029–30) construction here for 2 years, then reopens Alberta Rider in 2030–31 at 77.6% full.";
        } else if (o2Wz.status === "twi_only_districtwide") {
          statusNote = "Option 2 keeps TTSD’s East-Side Dual-Language-only hub switch at " + s.name + "—cutting walkability from " + sqWz.walk_pct.toFixed(1) + "% to " + o2Wz.walk_pct.toFixed(1) + "%.";
        } else {
          statusNote = "Under Option 2, 1-mile walk access sits at " + o2Wz.walk_pct.toFixed(1) + "% in 2031–32 once Alberta Rider reopens (vs. " + sqWz.walk_pct.toFixed(1) + "% today).";
        }
      } else if (STATE.layer === "current") {
        statusNote = "Under Do Nothing (2026–27 lines), " + sqWz.walk_pct.toFixed(1) + "% of students live within 1 mile today (" + sqWz.mean_mi.toFixed(2) + " mi avg trip). Nearby home builds add +" + Math.round(m.incremental_k5_2027_31).toLocaleString() + " students by 2031–32.";
      } else if (o0Wz.status === "closed") {
        statusNote = "Option 0 closes this " + cap.year_built + " building—shifting its " + sqWz.walk_pct.toFixed(1) + "% walkable zone onto longer trips. " + (STATE.layer === "option5a" ? "Option 5A holds 2028–29 and keeps it open at " : "Option 1 keeps it open with ") + o1Wz.walk_pct.toFixed(1) + "% walking.";
      } else if (o0Wz.status === "twi_only_districtwide") {
        statusNote = "Option 0 turns " + s.name + " into a Dual-Language-only campus, cutting walkability from " + sqWz.walk_pct.toFixed(1) + "% to " + o0Wz.walk_pct.toFixed(1) + "%. Option 1 / 5A keeps neighborhood walk access intact (" + o1Wz.walk_pct.toFixed(1) + "%).";
      } else if (s.name === "Deer Creek") {
        statusNote = "Currently " + m.util_2026_27_pct + "% full, with nearby subdivisions adding +" + Math.round(m.incremental_k5_2027_31).toLocaleString() + " students by 2031–32. Option 1 & Option 5A keep Deer Creek at 56.6% in 2031–32 (76.3% in 2036–37) vs. 102.7% under Option 0.";
      } else if (o0Wz.walk_pct < sqWz.walk_pct - 5) {
        statusNote = "Option 0 cuts 1-mile walk access here from " + sqWz.walk_pct.toFixed(1) + "% to " + o0Wz.walk_pct.toFixed(1) + "% (avg trip " + sqWz.mean_mi.toFixed(2) + " &rarr; " + o0Wz.mean_mi.toFixed(2) + " mi). Option 1 / 5A holds it at " + o1Wz.walk_pct.toFixed(1) + "%.";
      } else {
        statusNote = "Walkable share sits at " + sqWz.walk_pct.toFixed(1) + "% today vs. " + o0Wz.walk_pct.toFixed(1) + "% under Option 0 and " + o1Wz.walk_pct.toFixed(1) + "% in Option 1 / 5A.";
      }

      var newHomeNote = Number(m.incremental_k5_2027_31) >= 1
        ? (Math.round(m.v2_base_2031_32).toLocaleString() + " students (+" + Math.round(m.incremental_k5_2027_31).toLocaleString() + " new homes)")
        : (Math.round(m.v2_base_2031_32).toLocaleString() + " students (steady)");

      var walkBoxVal = STATE.layer === "current"
        ? (sqWz.walk_pct.toFixed(1) + "% (" + sqWz.mean_mi.toFixed(2) + " mi)")
        : (sqWz.walk_pct.toFixed(1) + "% &rarr; " + (activeWz.status === "closed" ? "Closed" : activeWz.walk_pct.toFixed(1) + "%"));

      document.getElementById("map-school-profile").innerHTML =
        '<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;margin-bottom:8px;">' +
        '  <div><h3 style="margin:0;font-size:1.12rem;">Selected School: ' + esc(s.name) + '</h3><div class="text-muted" style="font-size:12px;">Built ' + cap.year_built + " · " + (s.west_side ? "West Side" : "Central / East") + "</div></div>" +
        '  <span class="' + utilBadgeClass(m.util_2026_27_pct) + '">' + m.util_2026_27_pct + "% Full Today</span>" +
        "</div>" +
        '<p style="font-size:13px;margin:0 0 10px;color:var(--ink-2);">' + statusNote + "</p>" +
        '<div class="grid-2" style="gap:8px;font-size:12.5px;">' +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">Students vs. Room Today</div><strong class="tabular">' + s.prelim_2026_27.toLocaleString() + " / " + cap.closure.toLocaleString() + " seats</strong></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">2031–32 Projection</div><strong class="tabular">' + newHomeNote + "</strong></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">Walk &le;1 Mi (Today &rarr; ' + esc(viewShort) + ')</div><strong class="tabular">' + walkBoxVal + "</strong></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">Age 65+ / Kids &lt;18</div><strong class="tabular">' + m.acs_65_plus_pct + "% / " + m.acs_kids_lt18_pct + "%</strong></div>" +
        "</div>";
    }

    function renderShiftCard() {
      if (STATE.layer === "current") {
        var sqRec = data.options.find(function (o) { return o.option_id === "Status_Quo_Baseline"; });
        var sqUt = sqRec ? sqRec.variants.v2_Base.schools_util_pct : { "Alberta Rider": 51.1, "Deer Creek": 93.3, Tualatin: 55.8, Bridgeport: 99.7 };
        document.getElementById("map-shift-card").innerHTML =
          '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px;">' +
          '  <h3 style="margin:0;font-size:1.05rem;">Do Nothing: Current 2026–27 Lines Unchanged</h3>' +
          '  <span class="badge badge-neutral">0 families move</span>' +
          "</div>" +
          '<div class="grid-2" style="gap:8px;font-size:12.5px;margin-bottom:10px;">' +
          '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">2028–29 Moves</div><strong class="tabular">0 students (0 streets)</strong></div>' +
          '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">Walk &le;1 Mi / Busing</div><strong class="tabular">66.1% walk · +0.0 routes</strong></div>' +
          '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">2031–32 Balance</div><strong class="tabular">AR ' + sqUt["Alberta Rider"].toFixed(1) + "% · DC " + sqUt["Deer Creek"].toFixed(1) + "% · Tua " + sqUt.Tualatin.toFixed(1) + "%</strong></div>" +
          '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">10-Yr Net Impact</div><strong class="tabular">$0.00M (baseline)</strong></div>' +
          "</div>" +
          '<p style="font-size:12.5px;margin:0;color:var(--ink-2);"><strong>Tradeoff:</strong> Leaves every family at today’s school, but lets Alberta Rider slip to <strong>51.1%</strong> while new homes push Deer Creek to <strong>93.3%</strong> in 2031–32 (and <strong>113.3%</strong> by 2036–37). Use the metric selector above to inspect neighborhood demographics.</p>';
        return;
      }

      if (STATE.layer === "option1" || STATE.layer === "option5a") {
        var nbMetaC = data.option1_nb_meta || { streets_a: 49, homes_a: 618, walk_homes_a: 320, mean_mi_a_ar: 1.02, mean_mi_a_dc: 0.76, streets_b: 41, homes_b: 458, walk_homes_b: 0, mean_mi_b_tu: 1.91, mean_mi_b_dc: 1.79 };
        var is5a = STATE.layer === "option5a";
        var opt1Rec = data.options.find(function (o) { return o.option_id === (is5a ? "Option_5A_Trigger_West_Redraw" : "Option_1_North_of_Beef_Bend"); });
        var o1Ut = opt1Rec ? opt1Rec.variants.v2_Base.schools_util_pct : { "Alberta Rider": 66.0, "Deer Creek": 56.6, Tualatin: 75.5 };
        var o1Ut36 = opt1Rec ? opt1Rec.outlook_2036_base.west_utils : { "Alberta Rider": 67.2, "Deer Creek": 76.3 };
        var INFO = {
          A: {
            title: "Area A: North of Beef Bend → Alberta Rider",
            badge: "~75 kids move",
            stat1Lbl: "Homes in Area A",
            stat1Val: nbMetaC.streets_a + " streets · " + nbMetaC.homes_a.toLocaleString() + " homes",
            stat2Lbl: "Walk <=1 Mi to AR",
            stat2Val: nbMetaC.walk_homes_a.toLocaleString() + " homes (" + nbMetaC.mean_mi_a_ar.toFixed(2) + " mi avg)",
            why: "Follows SW Beef Bend Rd cleanly so nobody crosses it south-to-north. SW 130th Ter (0.15 mi), Deer Creek ES, and all 1,577 Kingston Terrace homes stay in Deer Creek.",
            sample: "SW Peachtree Dr, SW Colyer Way, SW Willow Top Ln, SW Barrington Ter"
          },
          B: {
            title: "Area B: Tualatin East of Hwy 99W → Tualatin ES",
            badge: "~118 K–5 (77 K–3)",
            stat1Lbl: "Homes in Area B",
            stat1Val: nbMetaC.streets_b + " streets · " + nbMetaC.homes_b.toLocaleString() + " homes",
            stat2Lbl: "Walk-Zone Impact",
            stat2Val: "0 walk zones lost (" + nbMetaC.mean_mi_b_dc.toFixed(2) + " → " + nbMetaC.mean_mi_b_tu.toFixed(2) + " mi)",
            why: "Uses the same Tualatin city-limits boundary east of Hwy 99W already drawn in TTSD’s proposal—lifting half-full Tualatin ES (55.8% → 75.5%) with zero walk zones lost (moving middle school from Twality to Hazelbrook while keeping Tualatin HS).",
            sample: "SW 111th Ave, SW 110th Ave, SW Kiowa St, SW Hazelbrook Rd, SW Pueblo St"
          }
        };
        var curA = INFO[STATE.selectedOpt1Area] || INFO.A;
        document.getElementById("map-shift-card").innerHTML =
          '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px;">' +
          '  <h3 style="margin:0;font-size:1.05rem;">' + esc(curA.title) + "</h3>" +
          '  <span class="badge badge-ok">' + (is5a ? "0 in 2028–29 · ~192 when triggered" : "~192 students total (A + B)") + "</span>" +
          "</div>" +
          (is5a ? '<div style="font-size:12px;color:var(--blue-ink);background:var(--blue-tint);padding:7px 10px;border-radius:6px;margin-bottom:8px;"><strong>Timing:</strong> Holds <em>Do Nothing</em> lines in 2028–29 until TTSD releases the 3,953 model &amp; checks 2026–28 builds, then activates these exact Option 1 borders in 2029–30.</div>' : "") +
          '<div style="font-size:12px;color:var(--muted);margin-bottom:6px;">Pick a boundary move (dashed gray = old · solid green = new):</div>' +
          '<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px;">' +
          '  <button type="button" class="pill-btn map-pick-opt1' + (STATE.selectedOpt1Area === "A" ? " active" : "") + '" data-area="A">Area A: Beef Bend → AR (~75)</button>' +
          '  <button type="button" class="pill-btn map-pick-opt1' + (STATE.selectedOpt1Area === "B" ? " active" : "") + '" data-area="B">Area B: Tualatin E. of 99W → Tualatin (~118)</button>' +
          "</div>" +
          '<div class="grid-2" style="gap:8px;font-size:12.5px;margin-bottom:10px;">' +
          '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">' + esc(curA.stat1Lbl) + '</div><strong class="tabular">' + esc(curA.stat1Val) + "</strong></div>" +
          '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">' + esc(curA.stat2Lbl) + '</div><strong class="tabular">' + esc(curA.stat2Val) + "</strong></div>" +
          '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">2031–32 Balance</div><strong class="tabular">AR ' + o1Ut["Alberta Rider"].toFixed(1) + "% · DC " + o1Ut["Deer Creek"].toFixed(1) + "% · Tua " + o1Ut.Tualatin.toFixed(1) + "%</strong></div>" +
          '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">2036–37 Base (AR / DC)</div><strong class="tabular">' + o1Ut36["Alberta Rider"].toFixed(1) + "% / " + o1Ut36["Deer Creek"].toFixed(1) + "% full</strong></div>" +
          "</div>" +
          '<p style="font-size:12.5px;margin:0 0 10px;color:var(--ink-2);"><strong>Why it fits:</strong> ' + esc(curA.why) + "<br><strong>Sample streets:</strong> " + esc(curA.sample) + ".</p>" +
          '<button type="button" class="btn btn-sm" id="map-opt1-filter-btn">Filter Street Lookup to Option 1 Changes (90 Streets) &darr;</button>';
        document.querySelectorAll(".map-pick-opt1").forEach(function (b) {
          b.addEventListener("click", function () { STATE.selectedOpt1Area = b.getAttribute("data-area"); renderMap(); });
        });
        var opt1Btn = document.getElementById("map-opt1-filter-btn");
        if (opt1Btn) {
          opt1Btn.addEventListener("click", function () {
            STATE.streetFilter = "opt1_changed";
            document.querySelectorAll("#map-street-filter-pills button").forEach(function (x) { x.classList.toggle("active", x.getAttribute("data-sf") === "opt1_changed"); });
            renderStreetLookup();
            var stEl = document.getElementById("street-lookup");
            if (stEl) stEl.scrollIntoView({ behavior: "smooth", block: "start" });
          });
        }
        return;
      }

      var SHIFT_LBL = {
        1: { idx: 1, lbl: "1. Metzger → C.F. Tigard" },
        2: { idx: 2, lbl: "2. C.F. Tigard → Woodward" },
        3: { idx: 3, lbl: "3. AR → Art Rutkin" },
        4: { idx: 4, lbl: "4. AR → Deer Creek" },
        6: { idx: 5, lbl: "5. Deer Creek → Tualatin" },
        7: { idx: 6, lbl: "6. Bridgeport → Tualatin" },
        8: { idx: 7, lbl: "7. Bridgeport → Byrom" },
        9: { idx: 8, lbl: "8. Tualatin → Byrom" }
      };

      if (STATE.layer === "option2") {
        var o2Allowed = [1, 2, 7, 8, 9];
        var sh2 = data.shifts.find(function (x) { return x.shift_num === STATE.selectedShift && o2Allowed.indexOf(x.shift_num) !== -1; }) || data.shifts[0];
        var sh2Ui = SHIFT_LBL[sh2.shift_num] || { idx: sh2.shift_num, lbl: sh2.sending_school + " → " + sh2.receiving_school };
        document.getElementById("map-shift-card").innerHTML =
          '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px;">' +
          '  <h3 style="margin:0;font-size:1.05rem;">Option 2: 2-Yr Construction Swing + Reopen AR</h3>' +
          '  <span class="badge badge-info">Reopens 2030–31 at 77.6%</span>' +
          "</div>" +
          '<p style="font-size:12.5px;margin:0 0 8px;color:var(--ink-2);"><strong>Two phases:</strong> In 2028–30, AR temporarily hosts Durham &amp; Bridgeport construction (saving $2.5M in portables). Starting 2030–31, AR reopens while East Dual-Language hubs remain active (<strong>53.5% walking</strong>, <strong>+15.44</strong> ongoing + <strong>14</strong> swing bus routes).</p>' +
          '<div style="font-size:12px;color:var(--muted);margin-bottom:6px;">Inspect an ongoing East-Side shift:</div>' +
          '<div style="display:flex;gap:5px;flex-wrap:wrap;margin-bottom:10px;">' +
          o2Allowed.map(function (num) {
            var ui = SHIFT_LBL[num] || { lbl: String(num) };
            return '<button type="button" class="pill-btn map-pick-o2-shift' + (num === sh2.shift_num ? " active" : "") + '" data-sh="' + num + '" style="padding:3px 9px;font-size:11.5px;">' + esc(ui.lbl) + "</button>";
          }).join("") +
          "</div>" +
          '<div class="grid-2" style="gap:8px;font-size:12.5px;margin-bottom:8px;">' +
          '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">Zone ' + sh2Ui.idx + ' (' + esc(sh2.map_ref) + ')</div><strong class="tabular">' + esc(sh2.sending_school) + " &rarr; " + esc(sh2.receiving_school) + "</strong></div>" +
          '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">Homes / Walk Loss</div><strong class="tabular">' + sh2.n_res_parcels.toLocaleString() + " homes · " + sh2.parcels_losing_walk_zone.toLocaleString() + " lose walk</strong></div>" +
          "</div>" +
          '<p style="font-size:12px;margin:0;color:var(--muted);"><strong>Where it is:</strong> ' + esc(sh2.neighborhood_desc) + ".</p>";
        document.querySelectorAll(".map-pick-o2-shift").forEach(function (b) {
          b.addEventListener("click", function () {
            STATE.selectedShift = parseInt(b.getAttribute("data-sh"), 10);
            renderMap();
          });
        });
        return;
      }

      var sh = data.shifts.find(function (x) { return x.shift_num === STATE.selectedShift; }) || data.shifts[0];
      var shUi = SHIFT_LBL[sh.shift_num] || { idx: sh.shift_num, lbl: sh.sending_school + " → " + sh.receiving_school };
      var switchNote = STATE.layer !== "option0" ? ' <span class="text-muted" style="font-weight:400;">(clicking shows District Plan map)</span>' : "";
      document.getElementById("map-shift-card").innerHTML =
        '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px;">' +
        '  <h3 style="margin:0;font-size:1.05rem;">Zone ' + shUi.idx + ": " + esc(sh.sending_school) + " &rarr; " + esc(sh.receiving_school) + "</h3>" +
        '  <span class="badge badge-info">~' + sh.reported_movers_k3 + " K–3 students</span>" +
        "</div>" +
        '<div style="font-size:12px;color:var(--muted);margin-bottom:6px;">Pick any moved neighborhood (1–8):' + switchNote + "</div>" +
        '<div style="display:flex;gap:5px;flex-wrap:wrap;margin-bottom:10px;">' +
        data.shifts.map(function (x) {
          var ui = SHIFT_LBL[x.shift_num] || { lbl: String(x.shift_num) };
          return '<button type="button" class="pill-btn map-pick-shift' + (x.shift_num === sh.shift_num ? " active" : "") + '" data-sh="' + x.shift_num + '" style="padding:3px 9px;font-size:11.5px;">' + esc(ui.lbl) + "</button>";
        }).join("") +
        "</div>" +
        '<div class="grid-2" style="gap:8px;font-size:12.5px;margin-bottom:10px;">' +
        '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">Homes Reassigned</div><strong class="tabular">' + sh.n_res_parcels.toLocaleString() + " homes</strong></div>" +
        '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">Avg Trip (Today &rarr; Plan)</div><strong class="tabular">' + sh.mean_current_road_mi.toFixed(2) + " &rarr; " + sh.mean_option0_road_mi.toFixed(2) + " mi (" + (sh.mean_delta_road_mi >= 0 ? "+" : "") + sh.mean_delta_road_mi.toFixed(2) + ")</strong></div>" +
        '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">1-Mile Walk Impact</div><strong class="tabular text-err">' + sh.parcels_losing_walk_zone.toLocaleString() + ' lose walk</strong> / <strong class="text-ok">' + sh.parcels_gaining_walk_zone.toLocaleString() + " gain</strong></div>" +
        '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">Young Kids Living Here</div><strong class="tabular">' + sh.dhc_2020_age_0_9.toFixed(0) + " kids (ages 0–9)</strong></div>" +
        "</div>" +
        '<p style="font-size:12.5px;margin:0;color:var(--ink-2);"><strong>Where it is (' + esc(sh.map_ref) + "):</strong> " + esc(sh.neighborhood_desc) + " <strong>Key streets:</strong> " + esc(sh.top_streets) + ".</p>";

      document.querySelectorAll(".map-pick-shift").forEach(function (b) {
        b.addEventListener("click", function () {
          STATE.selectedShift = parseInt(b.getAttribute("data-sh"), 10);
          STATE.layer = "option0";
          renderMap();
        });
      });
    }

    function renderSubmarkets() {
      var sub = data.alberta_rider_submarkets;
      var bm = sub.submarkets[0], kc = sub.submarkets[1];
      document.getElementById("map-submarket-card").innerHTML =
        '<article class="card">' +
        '  <span class="badge badge-warn">Retirement Core</span>' +
        '  <h3 style="margin-top:8px;">King City 55+ Communities</h3>' +
        '  <p style="font-size:13.5px;margin-bottom:10px;">Age-restricted retirement homes sell frequently from one older homeowner to another, contributing roughly zero elementary students.</p>' +
        '  <div class="grid-2" style="gap:8px;font-size:12.5px;">' +
        '    <div class="card-subtle" style="padding:9px;"><div class="text-muted">Housing Stock</div><strong class="tabular">' + kc.n_sfr_parcels.toLocaleString() + " houses + " + kc.n_mfr_102_condos.toLocaleString() + " condos</strong></div>" +
        '    <div class="card-subtle" style="padding:9px;"><div class="text-muted">Typical Home</div><strong class="tabular">Built ' + kc.sfr_median_year_built + " · " + fmtUsd(kc.sfr_median_sale_price_2022_2025) + "</strong></div>" +
        '    <div class="card-subtle" style="padding:9px;"><div class="text-muted">Sold in Last 5 Years</div><strong class="tabular">' + kc.sfr_pct_resale_turnover_5yr_2021_2025 + "% houses · " + kc.mfr_102_pct_turnover_5yr_2021_2025 + "% condos</strong></div>" +
        '    <div class="card-subtle" style="padding:9px;"><div class="text-muted">Elementary Children</div><strong class="tabular">~0 elementary students</strong></div>' +
        "  </div>" +
        "</article>" +
        '<article class="card card-featured">' +
        '  <span class="badge badge-info">Family Housing Next Door</span>' +
        '  <h3 style="margin-top:8px;">Bull Mountain Neighborhoods</h3>' +
        '  <p style="font-size:13.5px;margin-bottom:10px;">Large 1990s–2000s single-family houses near the school are now entering empty-nester turnover, bringing new families with school-age children back onto these streets.</p>' +
        '  <div class="grid-2" style="gap:8px;font-size:12.5px;">' +
        '    <div class="card-subtle" style="padding:9px;"><div class="text-muted">Housing Stock</div><strong class="tabular">' + bm.n_sfr_parcels.toLocaleString() + " family houses</strong></div>" +
        '    <div class="card-subtle" style="padding:9px;"><div class="text-muted">Typical Home</div><strong class="tabular">Built ' + bm.sfr_median_year_built + " · " + bm.sfr_median_bldgsqft.toLocaleString() + " sq ft · " + fmtUsd(bm.sfr_median_sale_price_2022_2025) + "</strong></div>" +
        '    <div class="card-subtle" style="padding:9px;"><div class="text-muted">1990–2009 Boom Share</div><strong class="tabular">' + bm.sfr_pct_built_1990_2009 + "% of homes</strong></div>" +
        '    <div class="card-subtle" style="padding:9px;"><div class="text-muted">Sold in Last 5 Years</div><strong class="tabular">' + bm.sfr_pct_resale_turnover_5yr_2021_2025 + "% (rising as families move in)</strong></div>" +
        "  </div>" +
        "</article>";
    }

    function renderStreetLookup() {
      var nbMap = data.option1_nb_streets || {};
      var rows = data.street_lookup.rows;
      var q = STATE.streetQuery.trim().toUpperCase();
      var matches = [];
      for (var i = 0; i < rows.length; i++) {
        var r = rows[i];
        var nbPair = nbMap[String(i)];
        var effOpt1 = nbPair ? nbPair[0] : r[2];
        var effOpt1Mi = nbPair ? nbPair[1] : r[7];
        var st = r[0], city = r[1], cur = r[2], sh = r[3], opt0 = r[4], loses = r[10];
        if (STATE.streetFilter === "loses_walk" && !loses) continue;
        if (STATE.streetFilter === "shift_1" && sh !== 1) continue;
        if (STATE.streetFilter === "shift_3" && sh !== 3) continue;
        if (STATE.streetFilter === "shift_4" && sh !== 4) continue;
        if (STATE.streetFilter === "shift_7_8" && sh !== 7 && sh !== 8) continue;
        if (STATE.streetFilter === "opt1_changed" && !nbPair) continue;
        if (q && (st + " " + city + " " + cur + " " + opt0 + " " + effOpt1).toUpperCase().indexOf(q) === -1) continue;
        matches.push({ idx: i, r: r, effOpt1: effOpt1, effOpt1Mi: effOpt1Mi });
      }
      var shown = matches.slice(0, 40);
      document.getElementById("map-street-count").textContent = "Showing " + shown.length + " of " + matches.length.toLocaleString() + " matching streets (out of 1,696 districtwide, covering 26,881 homes with zero personal data).";

      var selCard = document.getElementById("map-street-selected-card");
      if (STATE.selectedStreetIdx !== null && rows[STATE.selectedStreetIdx]) {
        var sr = rows[STATE.selectedStreetIdx];
        var selNbPair = nbMap[String(STATE.selectedStreetIdx)];
        var selOpt1 = selNbPair ? selNbPair[0] : sr[2];
        var selOpt1Mi = selNbPair ? selNbPair[1] : sr[7];
        var dMi = sr[9];
        selCard.classList.remove("hidden");
        selCard.innerHTML =
          '<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:8px;">' +
          '  <div><strong style="font-size:1.05rem;">' + esc(sr[0]) + '</strong> <span class="badge badge-info">' + esc(sr[1]) + '</span> <span class="text-muted" style="font-size:12px;">' + sr[6] + " homes on street</span></div>" +
          '  <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">' +
          (sr[10] ? '<span class="badge badge-err">Loses 1-Mile Walk Zone in District Plan</span>' : (sr[8] <= 1.0 ? '<span class="badge badge-ok">Stays Within 1-Mile Walk Zone</span>' : '<span class="badge badge-neutral">Bus Ride (&gt;1 Mile)</span>')) +
          '    <a class="btn btn-sm" href="#interactive-map">See Red Pin on Map &uarr;</a>' +
          '    <button type="button" class="btn btn-sm" id="map-clear-pin-btn">Clear Pin</button>' +
          "  </div>" +
          "</div>" +
          '<div class="grid-3" style="gap:10px;font-size:13px;">' +
          '  <div class="card-subtle" style="padding:10px;"><div class="text-muted">School Today (2026–27)</div><strong>' + esc(sr[2]) + '</strong><div class="tabular">' + sr[7].toFixed(2) + " miles by road</div></div>" +
          '  <div class="card-subtle" style="padding:10px;"><div class="text-muted">District Closure Plan' + (sr[3] > 0 ? " (Changed)" : " (Same)") + '</div><strong>' + esc(sr[4]) + '</strong><div class="tabular">' + sr[8].toFixed(2) + " mi (" + (dMi >= 0 ? "+" : "") + dMi.toFixed(2) + " mi change)</div></div>" +
          '  <div class="card-subtle" style="padding:10px;"><div class="text-muted">Option 1 - Recommendation</div><strong>' + esc(selOpt1) + '</strong><div class="tabular">' + selOpt1Mi.toFixed(2) + " miles by road</div></div>" +
          "</div>";
        var clrBtn = document.getElementById("map-clear-pin-btn");
        if (clrBtn) {
          clrBtn.addEventListener("click", function () {
            STATE.selectedStreetIdx = null;
            renderStreetLookup();
            renderMap();
          });
        }
      } else {
        selCard.classList.add("hidden");
      }

      var tbl = document.getElementById("map-street-table");
      tbl.innerHTML =
        '<thead><tr><th>Street</th><th>City</th><th>Today</th><th>District Plan</th><th>Option 1</th><th class="num">Homes</th><th class="num">Miles Today</th><th class="num">Plan Miles (Change)</th><th class="num">Option 1 Miles</th><th>Walk Zone</th></tr></thead><tbody>' +
        shown.map(function (m) {
          var r = m.r;
          var isSel = m.idx === STATE.selectedStreetIdx;
          var badge = r[10] ? '<span class="badge badge-err">Loses Walk</span>' : (r[8] <= 1.0 ? '<span class="badge badge-ok">&le;1.0 Mi Walk</span>' : '<span class="badge badge-neutral">Bus (&gt;1 Mi)</span>');
          return (
            '<tr class="clickable-row' + (isSel ? " row-selected" : "") + '" data-st-idx="' + m.idx + '">' +
            "<td><strong>" + esc(r[0]) + "</strong></td>" +
            "<td>" + esc(r[1]) + "</td>" +
            "<td>" + esc(r[2]) + "</td>" +
            "<td>" + esc(r[4]) + (r[3] > 0 ? ' <span class="badge badge-info">Moved</span>' : "") + "</td>" +
            "<td>" + esc(m.effOpt1) + "</td>" +
            '<td class="num">' + r[6].toLocaleString() + "</td>" +
            '<td class="num">' + r[7].toFixed(2) + "</td>" +
            '<td class="num">' + r[8].toFixed(2) + " (" + (r[9] >= 0 ? "+" : "") + r[9].toFixed(2) + ")</td>" +
            '<td class="num">' + m.effOpt1Mi.toFixed(2) + "</td>" +
            "<td>" + badge + "</td>" +
            "</tr>"
          );
        }).join("") +
        "</tbody>";

      tbl.querySelectorAll("tbody tr[data-st-idx]").forEach(function (tr) {
        tr.addEventListener("click", function () {
          STATE.selectedStreetIdx = parseInt(tr.getAttribute("data-st-idx"), 10);
          var sr = rows[STATE.selectedStreetIdx];
          if (sr[3] > 0) STATE.selectedShift = sr[3];
          STATE.selectedSchool = sr[2];
          renderStreetLookup();
          renderMap();
        });
      });
    }

    var mSel = document.getElementById("map-metric-select");
    mSel.innerHTML = METRICS.map(function (m) { return '<option value="' + m.key + '">' + esc(m.label) + "</option>"; }).join("");
    mSel.value = STATE.metric;
    mSel.addEventListener("change", function () { STATE.metric = mSel.value; renderMap(); });

    document.querySelectorAll("#map-layer-pills button").forEach(function (b) {
      b.addEventListener("click", function () { STATE.layer = b.getAttribute("data-layer"); renderMap(); });
    });
    document.querySelectorAll("[data-quick-school]").forEach(function (b) {
      b.addEventListener("click", function () { STATE.selectedSchool = b.getAttribute("data-quick-school"); renderMap(); });
    });
    document.getElementById("map-chk-pins").addEventListener("change", function (e) { STATE.showPins = e.target.checked; renderMap(); });
    document.getElementById("map-chk-walk").addEventListener("change", function (e) { STATE.showWalkCircles = e.target.checked; renderMap(); });

    document.getElementById("map-street-search").addEventListener("input", function (e) {
      STATE.streetQuery = e.target.value;
      renderStreetLookup();
    });
    document.querySelectorAll("#map-street-filter-pills button").forEach(function (b) {
      b.addEventListener("click", function () {
        STATE.streetFilter = b.getAttribute("data-sf");
        document.querySelectorAll("#map-street-filter-pills button").forEach(function (x) { x.classList.toggle("active", x === b); });
        renderStreetLookup();
      });
    });

    renderMap();
    renderSubmarkets();
    renderStreetLookup();
  }

  /* ================= PAGE 4: FORECAST (2015-2037) ================= */
  function initForecastPage() {
    var data = window.TTSD_DATA;
    var STATE = { entity: "District Neighborhood K-5", showPi: true, showV1: true, showFlo: true, showClosure: true, showVintages: false, lrPacing: "Base", lrKeepAr: true, floDetail: false };
    function fmtInt(n) { return (Math.round(n) || 0).toLocaleString(); }
    function fmtSignedInt(n) { var r = Math.round(n) || 0; return (r > 0 ? "+" : "") + r.toLocaleString(); }
    function fmtDec1(n) { return Number(Number(n).toFixed(1)).toLocaleString(undefined, { minimumFractionDigits: 1, maximumFractionDigits: 1 }); }

    function buildLinePath(pts, xPx, yPx) {
      var d = "", pen = false;
      pts.forEach(function (p) {
        if (p.value == null) { pen = false; return; }
        d += (pen ? "L" : "M") + xPx(p.year).toFixed(1) + "," + yPx(p.value).toFixed(1);
        pen = true;
      });
      return d;
    }

    function renderForecast() {
      var ent = data.forecast_entities[STATE.entity];
      if (!ent) return;
      var isDist = STATE.entity === "District Neighborhood K-5";
      document.getElementById("ev-chart-title").textContent = ent.label + " (2015–2031)";
      var flo35 = ent.flo_dec_2025.find(function (p) { return p.year === 2035; });
      document.getElementById("ev-flo-badge").textContent = flo35
        ? "FLO Dec. 2025 (2035–36): " + fmtInt(flo35.value) + " vs. Our Forecast (2031–32): " + fmtInt(ent.v2_base[ent.v2_base.length - 1])
        : "Our Forecast w/ Homes (2031–32): " + fmtInt(ent.v2_base[ent.v2_base.length - 1]);

      var allY = [ent.prelim_2026_27];
      ent.ode_2015_2025.forEach(function (p) { if (p.value != null) allY.push(p.value); });
      ent.v2_base.forEach(function (v) { allY.push(v); });
      if (STATE.showV1) ent.v1_base.forEach(function (v) { allY.push(v); });
      if (STATE.showPi) { ent.p10.forEach(function (v) { allY.push(v); }); ent.p90.forEach(function (v) { allY.push(v); }); }
      if (STATE.showFlo) ent.flo_dec_2025.filter(function (p) { return p.year <= 2031; }).forEach(function (p) { allY.push(p.value); });
      if (isDist && STATE.showClosure) allY.push(3953);
      if (STATE.showVintages) ent.historical_vintages.forEach(function (hv) { hv.points.forEach(function (p) { allY.push(p.value); }); });

      var rawMax = Math.max.apply(null, allY);
      var steps = [100, 200, 500, 1000, 2000];
      var step = 1000;
      for (var si = 0; si < steps.length; si++) {
        if (Math.ceil((rawMax * 1.05) / steps[si]) <= 7) { step = steps[si]; break; }
      }
      var nTicks = Math.max(4, Math.ceil((rawMax * 1.05) / step));
      var yMin = 0, yMax = nTicks * step, ticks = [];
      for (var ti = 0; ti <= nTicks; ti++) ticks.push(ti * step);

      var clsWrap = document.getElementById("ev-chk-closure-wrap");
      if (clsWrap) clsWrap.style.display = isDist ? "" : "none";

      var leg = document.getElementById("ev-traj-legend");
      if (leg) {
        leg.innerHTML =
          '<span style="display:inline-flex;align-items:center;gap:6px;"><span style="width:16px;height:3px;background:var(--ink);display:inline-block;border-radius:2px;"></span>Actual State Counts + Nov. \'26</span>' +
          '<span style="display:inline-flex;align-items:center;gap:6px;"><span style="width:16px;height:3px;background:var(--chart-blue);display:inline-block;border-radius:2px;"></span>Our Forecast (w/ Homes)</span>' +
          (STATE.showV1 ? '<span style="display:inline-flex;align-items:center;gap:6px;"><span style="width:16px;height:0;border-top:2.5px dashed var(--chart-cyan);display:inline-block;"></span>Without New Homes</span>' : "") +
          (STATE.showFlo ? '<span style="display:inline-flex;align-items:center;gap:6px;"><span style="width:16px;height:0;border-top:2.5px dotted var(--chart-amber);display:inline-block;"></span>FLO Dec. 2025</span>' : "") +
          (isDist && STATE.showClosure ? '<span style="display:inline-flex;align-items:center;gap:6px;"><span style="width:9px;height:9px;background:var(--red);border-radius:50%;display:inline-block;"></span>District Report 2028–29 (3,953)</span>' : "");
      }

      var padL = 52, padR = 24, padT = 22, padB = 34, W = 740, H = 340, plotW = W - padL - padR, plotH = H - padT - padB;
      var xPx = function (yr) { return padL + ((yr - 2015) / 16) * plotW; };
      var yPx = function (val) { return padT + plotH - ((val - yMin) / Math.max(1, yMax - yMin)) * plotH; };
      var halo = 'paint-order:stroke;stroke:var(--card-bg);stroke-width:3.5px;stroke-linejoin:round;';

      var html = "";
      ticks.forEach(function (val) {
        var y = yPx(val).toFixed(1), isZero = val === 0;
        html += '<line x1="' + padL + '" y1="' + y + '" x2="' + (W - padR) + '" y2="' + y + '" stroke="' + (isZero ? "var(--ink)" : "var(--border-light)") + '" stroke-width="' + (isZero ? "1.3" : "1") + '" opacity="' + (isZero ? "0.65" : "1") + '" />';
        html += '<text x="' + (padL - 8) + '" y="' + (parseFloat(y) + 4) + '" text-anchor="end" fill="var(--muted)" font-size="11.5">' + Math.round(val).toLocaleString() + "</text>";
      });
      for (var yr = 2015; yr <= 2031; yr += 2) {
        html += '<text x="' + xPx(yr).toFixed(1) + '" y="' + (H - 10) + '" text-anchor="middle" fill="var(--muted)" font-size="11.5">' + yr + "-" + String(yr + 1).slice(-2) + "</text>";
      }
      html += '<line x1="' + xPx(2026).toFixed(1) + '" y1="' + padT + '" x2="' + xPx(2026).toFixed(1) + '" y2="' + (H - padB) + '" stroke="var(--border)" stroke-dasharray="4 3" />';
      html += '<text x="' + (xPx(2026) + 5).toFixed(1) + '" y="' + (padT + 12) + '" fill="var(--muted)" font-size="10.5" font-weight="600">Nov. 2026 Start</text>';

      if (STATE.showVintages) {
        ent.historical_vintages.forEach(function (hv) {
          var d = buildLinePath(hv.points, xPx, yPx);
          if (d) html += '<path d="' + d + '" fill="none" stroke="var(--muted)" stroke-width="1.2" opacity="0.32" />';
        });
      }
      if (STATE.showPi) {
        var yrs = ent.forecast_years;
        var poly80 = yrs.map(function (y, idx) { return xPx(y).toFixed(1) + "," + yPx(ent.p90[idx]).toFixed(1); }).concat(yrs.slice().reverse().map(function (y, idx) { return xPx(y).toFixed(1) + "," + yPx(ent.p10[yrs.length - 1 - idx]).toFixed(1); })).join(" ");
        var poly50 = yrs.map(function (y, idx) { return xPx(y).toFixed(1) + "," + yPx(ent.p75[idx]).toFixed(1); }).concat(yrs.slice().reverse().map(function (y, idx) { return xPx(y).toFixed(1) + "," + yPx(ent.p25[yrs.length - 1 - idx]).toFixed(1); })).join(" ");
        html += '<polygon points="' + poly80 + '" fill="var(--chart-blue)" opacity="0.14" /><polygon points="' + poly50 + '" fill="var(--chart-blue)" opacity="0.24" />';
      }
      var odeD = buildLinePath(ent.ode_2015_2025, xPx, yPx);
      if (odeD) html += '<path d="' + odeD + '" fill="none" stroke="var(--ink)" stroke-width="2.6" />';
      var ode25 = ent.ode_2015_2025.find(function (p) { return p.year === 2025; });
      if (ode25 && ode25.value != null) html += '<line x1="' + xPx(2025).toFixed(1) + '" y1="' + yPx(ode25.value).toFixed(1) + '" x2="' + xPx(2026).toFixed(1) + '" y2="' + yPx(ent.prelim_2026_27).toFixed(1) + '" stroke="var(--ink)" stroke-width="2" stroke-dasharray="3 2" />';
      if (STATE.showV1) html += '<path d="' + buildLinePath(ent.forecast_years.map(function (y, idx) { return { year: y, value: ent.v1_base[idx] }; }), xPx, yPx) + '" fill="none" stroke="var(--chart-cyan)" stroke-width="2.2" stroke-dasharray="6 4" />';
      html += '<path d="' + buildLinePath(ent.forecast_years.map(function (y, idx) { return { year: y, value: ent.v2_base[idx] }; }), xPx, yPx) + '" fill="none" stroke="var(--chart-blue)" stroke-width="2.9" />';
      if (STATE.showFlo) {
        var floPts = ent.flo_dec_2025.filter(function (p) { return p.year <= 2031; });
        if (floPts.length > 1) {
          html += '<path d="' + buildLinePath(floPts, xPx, yPx) + '" fill="none" stroke="var(--chart-amber)" stroke-width="2.4" stroke-dasharray="2 3" />';
          floPts.forEach(function (p) { html += '<circle cx="' + xPx(p.year).toFixed(1) + '" cy="' + yPx(p.value).toFixed(1) + '" r="3.4" fill="var(--chart-amber)" />'; });
        }
      }
      if (isDist && STATE.showClosure) {
        var cxC = xPx(2028), cyC = yPx(3953), lblYC = cyC + 30;
        html += '<line x1="' + cxC.toFixed(1) + '" y1="' + (cyC + 5).toFixed(1) + '" x2="' + cxC.toFixed(1) + '" y2="' + (lblYC - 12).toFixed(1) + '" stroke="var(--red)" stroke-width="1.2" stroke-dasharray="2 2" />';
        html += '<circle cx="' + cxC.toFixed(1) + '" cy="' + cyC.toFixed(1) + '" r="5" fill="var(--red)" stroke="var(--card-bg)" stroke-width="1.8" />';
        html += '<text x="' + cxC.toFixed(1) + '" y="' + lblYC.toFixed(1) + '" text-anchor="middle" fill="var(--red)" font-size="11.5" font-weight="700" style="' + halo + '">Closure Report: 3,953</text>';
      }

      var firstOde = ent.ode_2015_2025.find(function (p) { return p.value != null; });
      if (firstOde) {
        var sAnchor = firstOde.year === 2015 ? "start" : "end";
        var sTxtX = firstOde.year === 2015 ? xPx(firstOde.year) + 6 : xPx(firstOde.year) - 6;
        var sTxtY = firstOde.year === 2015 ? yPx(firstOde.value) - 8 : yPx(firstOde.value) + 4;
        html += '<circle cx="' + xPx(firstOde.year).toFixed(1) + '" cy="' + yPx(firstOde.value).toFixed(1) + '" r="3.5" fill="var(--ink)" />';
        html += '<text x="' + sTxtX.toFixed(1) + '" y="' + sTxtY.toFixed(1) + '" text-anchor="' + sAnchor + '" fill="var(--ink)" font-size="11" font-weight="700" style="' + halo + '">' + Math.round(firstOde.value).toLocaleString() + "</text>";
      }
      html += '<circle cx="' + xPx(2026).toFixed(1) + '" cy="' + yPx(ent.prelim_2026_27).toFixed(1) + '" r="4.5" fill="var(--ink)" stroke="var(--card-bg)" stroke-width="1.6" />';
      html += '<text x="' + (xPx(2026) - 6).toFixed(1) + '" y="' + (yPx(ent.prelim_2026_27) + 16).toFixed(1) + '" text-anchor="end" fill="var(--ink)" font-size="11" font-weight="700" style="' + halo + '">' + Math.round(ent.prelim_2026_27).toLocaleString() + "</text>";
      var end2031Val = ent.v2_base[ent.v2_base.length - 1];
      html += '<circle cx="' + xPx(2031).toFixed(1) + '" cy="' + yPx(end2031Val).toFixed(1) + '" r="4" fill="var(--chart-blue)" stroke="var(--card-bg)" stroke-width="1.3" />';
      html += '<text x="' + (xPx(2031) - 4).toFixed(1) + '" y="' + (yPx(end2031Val) - 10).toFixed(1) + '" text-anchor="end" fill="var(--chart-blue)" font-size="11" font-weight="700" style="' + halo + '">' + Math.round(end2031Val).toLocaleString() + "</text>";

      for (var ycol = 2015; ycol <= 2031; ycol++) {
        html += '<rect class="ev-hover-col" data-yr="' + ycol + '" x="' + (xPx(ycol) - plotW / 32).toFixed(1) + '" y="' + padT + '" width="' + (plotW / 16).toFixed(1) + '" height="' + plotH + '" fill="transparent" />';
      }

      var svg = document.getElementById("ev-traj-svg");
      svg.innerHTML = html;
      svg.querySelectorAll(".ev-hover-col").forEach(function (col) {
        col.addEventListener("mousemove", function (e) {
          var yr = parseInt(col.getAttribute("data-yr"), 10), sy = yr + "-" + String(yr + 1).slice(-2);
          var lines = ["<strong>" + esc(sy) + "</strong>"];
          var odeP = ent.ode_2015_2025.find(function (p) { return p.year === yr; });
          if (odeP && odeP.value != null) lines.push("State Audited Count: <strong>" + fmtInt(odeP.value) + "</strong>");
          if (yr === 2026) lines.push("Nov. 2026 District Count: <strong>" + fmtInt(ent.prelim_2026_27) + "</strong>");
          var fIdx = ent.forecast_years.indexOf(yr);
          if (fIdx >= 0) {
            lines.push("Our Forecast (w/ Homes): <strong>" + fmtDec1(ent.v2_base[fIdx]) + "</strong> (80% likely range: " + fmtInt(ent.p10[fIdx]) + "&ndash;" + fmtInt(ent.p90[fIdx]) + ")");
            lines.push("Without New Homes: " + fmtDec1(ent.v1_base[fIdx]));
          }
          var floP = ent.flo_dec_2025.find(function (p) { return p.year === yr; });
          if (floP) lines.push("FLO Analytics (Dec. 2025): " + fmtInt(floP.value));
          if (isDist && yr === 2028) lines.push("Closure Report (Unpublished): <strong>3,953</strong>");
          showTip(e, lines.join("<br>"));
        });
        col.addEventListener("mouseleave", hideTip);
      });

      var trajKpis = document.getElementById("ev-traj-kpis");
      var trajKpisTitle = document.getElementById("ev-traj-kpis-title");
      if (trajKpisTitle) trajKpisTitle.textContent = "Quick Takeaways for " + ent.label;
      if (trajKpis) {
        var ode19 = ent.ode_2015_2025.find(function (p) { return p.year === 2019; });
        var v2_28 = ent.v2_base[2];
        var pctOfStart = firstOde ? Math.round((ent.prelim_2026_27 / firstOde.value) * 100) : 100;
        var pctChg26 = ((end2031Val - ent.prelim_2026_27) / Math.max(1, ent.prelim_2026_27)) * 100;
        var absPct26 = Math.abs(pctChg26).toFixed(1) + "%";
        var trendPhrase = Math.abs(pctChg26) < 2.5
          ? "Levels off (" + (pctChg26 >= 0 ? "up " : "down ") + absPct26 + " from today; " + fmtInt(v2_28) + " in 2028–29)"
          : (pctChg26 > 0 ? "Up " + absPct26 + " from today (" + fmtInt(v2_28) + " in 2028–29)" : "Down " + absPct26 + " from today (" + fmtInt(v2_28) + " in 2028–29)");
        var startLbl = firstOde && firstOde.year === 2015
          ? "Ten Years Ago (2015–16)"
          : (firstOde ? "Opened in " + firstOde.year + "–" + String(firstOde.year + 1).slice(-2) : "Starting Count");
        var startSub = (ode19 && ode19.value != null && firstOde && firstOde.year < 2019)
          ? "2019–20 count before COVID: " + fmtInt(ode19.value)
          : (ode25 && ode25.value != null ? "2025–26 state count: " + fmtInt(ode25.value) : "Official state student count");
        var novSub = (firstOde && firstOde.year <= 2019)
          ? pctOfStart + "% of the " + firstOde.year + "–" + String(firstOde.year + 1).slice(-2) + " student count"
          : (firstOde ? ((ent.prelim_2026_27 - firstOde.value >= 0 ? "Up " : "Down ") + fmtInt(Math.abs(ent.prelim_2026_27 - firstOde.value)) + " since " + firstOde.year + " opening") : "District November count");
        trajKpis.innerHTML =
          '<div class="card" style="padding:12px 14px;"><div class="text-muted" style="font-size:11px;font-weight:700;text-transform:uppercase;">' + esc(startLbl) + '</div><div class="kpi-val" style="font-size:1.3rem;">' + (firstOde ? fmtInt(firstOde.value) + " students" : "—") + '</div><div class="text-muted" style="font-size:12px;">' + esc(startSub) + "</div></div>" +
          '<div class="card" style="padding:12px 14px;"><div class="text-muted" style="font-size:11px;font-weight:700;text-transform:uppercase;">Where Things Stand Today (Nov. 2026)</div><div class="kpi-val" style="font-size:1.3rem;">' + fmtInt(ent.prelim_2026_27) + ' students</div><div class="text-muted" style="font-size:12px;">' + esc(novSub) + "</div></div>" +
          '<div class="card" style="padding:12px 14px;"><div class="text-muted" style="font-size:11px;font-weight:700;text-transform:uppercase;">Our Forecast in 5 Years (2031–32)</div><div class="kpi-val text-blue" style="font-size:1.3rem;">' + fmtInt(end2031Val) + ' students</div><div class="text-muted" style="font-size:12px;">' + esc(trendPhrase) + "</div></div>";
      }

      var dc = ent.decomposition;
      var decompSub = document.getElementById("ev-decomp-sub");
      if (decompSub) {
        decompSub.textContent = "Why our forecast moves from " + fmtInt(dc.prelim_2026_27) + " students in Nov. 2026 to " + fmtInt(dc.v2_base_2031_32) + " in 2031–32.";
      }
      var comps = [
        { label: "Smaller Early Grades", val: dc.cohort_aging, color: "var(--chart-red)", tip: "Today's smaller kindergarten class size compared with larger 1st–5th grades currently in school." },
        { label: "Birth Rates", val: dc.birth_trend, color: "var(--chart-amber)", tip: "Changes in incoming kindergarten classes based on local births five years earlier." },
        { label: "Existing Home Move-Ins", val: dc.baseline_gpr_migration, color: "var(--chart-cyan)", tip: "Net students staying year to year plus families moving into existing neighborhood homes." },
        { label: "New Home Builds", val: dc.incremental_housing_yield, color: "var(--chart-green)", tip: "Extra children arriving from approved new subdivisions on top of normal past homebuilding." }
      ];
      var maxAbs = Math.max(15, Math.max.apply(null, comps.map(function (c) { return Math.abs(c.val); })));
      var zX = 288, halfW = 90;
      var dHtml = '<line x1="' + zX + '" y1="10" x2="' + zX + '" y2="188" stroke="var(--border)" stroke-width="1.5" />';
      comps.forEach(function (c, idx) {
        var y = 20 + idx * 42, bw = (Math.abs(c.val) / maxAbs) * halfW, bx = c.val >= 0 ? zX : zX - bw;
        dHtml += '<text x="140" y="' + (y + 15) + '" text-anchor="end" fill="var(--ink)" font-size="11">' + esc(c.label) + "</text>";
        dHtml += '<rect class="ev-decomp-bar" data-tip="' + esc(c.label + ": " + (c.val >= 0 ? "+" : "") + c.val.toFixed(1) + " students — " + c.tip) + '" x="' + bx.toFixed(1) + '" y="' + y + '" width="' + Math.max(2, bw).toFixed(1) + '" height="22" rx="3" fill="' + c.color + '" />';
        dHtml += '<text x="' + (c.val >= 0 ? zX + bw + 6 : zX - bw - 6).toFixed(1) + '" y="' + (y + 15) + '" text-anchor="' + (c.val >= 0 ? "start" : "end") + '" fill="var(--ink)" font-size="11.5" font-weight="700">' + (c.val >= 0 ? "+" : "") + c.val.toFixed(1) + "</text>";
      });
      var dSvg = document.getElementById("ev-decomp-svg");
      dSvg.innerHTML = dHtml;
      dSvg.querySelectorAll(".ev-decomp-bar").forEach(function (el) {
        el.addEventListener("mousemove", function (e) { showTip(e, esc(el.getAttribute("data-tip"))); });
        el.addEventListener("mouseleave", hideTip);
      });
    }

    function renderLongRange2036() {
      var lr = data.sim_globals.long_range_2036;
      var sc = lr.scenarios[STATE.lrPacing];
      var yrs = lr.years;
      var westSeries = sc["West-Side Total"].projected;
      var ttsdSeries = sc["West-Side Total"].ttsd_p54;
      var cap = STATE.lrKeepAr ? 2100 : 1600;
      var endVal = westSeries[westSeries.length - 1];
      var diff = cap - endVal;
      var pct = (100 * endVal / cap).toFixed(1);
      var paceLabels = { Low: "Slower Homebuilding", Base: "Expected Pace", High: "Faster Homebuilding" };
      var paceLbl = paceLabels[STATE.lrPacing] || STATE.lrPacing;
      var halo = 'paint-order:stroke;stroke:var(--card-bg);stroke-width:3.5px;stroke-linejoin:round;';

      document.querySelectorAll("#fc-lr-pacing-btns button").forEach(function (b) { b.classList.toggle("active", b.getAttribute("data-lr") === STATE.lrPacing); });
      document.querySelectorAll("#fc-lr-closure-btns button").forEach(function (b) { b.classList.toggle("active", (b.getAttribute("data-keep") === "1") === STATE.lrKeepAr); });

      var lrKpiEl = document.getElementById("fc-lr-kpis");
      if (lrKpiEl) {
        lrKpiEl.innerHTML =
          '<div class="card-subtle" style="padding:10px;"><div class="text-muted" style="font-size:11.5px;">2036–37 West-Side Total (' + esc(paceLbl) + ')</div><strong class="tabular" style="font-size:1.25rem;">' + fmtInt(endVal) + '</strong><div class="text-muted" style="font-size:11px;">vs. District Closure Report: 1,361</div></div>' +
          '<div class="card-subtle" style="padding:10px;"><div class="text-muted" style="font-size:11.5px;">West-Side Building Space</div><strong class="tabular" style="font-size:1.25rem;">' + cap.toLocaleString() + '</strong><div class="text-muted" style="font-size:11px;">' + (STATE.lrKeepAr ? "4 schools (keep Alberta Rider)" : "3 schools (Alberta Rider closed)") + "</div></div>" +
          '<div class="card-subtle" style="padding:10px;"><div class="text-muted" style="font-size:11.5px;">2036–37 Open Seats / Deficit</div><strong class="tabular ' + (diff < 0 ? "text-err" : "text-ok") + '" style="font-size:1.25rem;">' + fmtSignedInt(diff) + '</strong><div class="text-muted" style="font-size:11px;">' + pct + "% Full</div></div>" +
          '<div class="card-subtle" style="padding:10px;"><div class="text-muted" style="font-size:11.5px;">Homes Still Unbuilt After 2036</div><strong class="tabular" style="font-size:1.25rem;">' + Number(sc.unbuilt_concept_units_post_2036 || 0).toLocaleString() + '</strong><div class="text-muted" style="font-size:11px;">River Terrace 2.0 + Kingston Terrace</div></div>';
      }

      var titleEl = document.getElementById("fc-lr-chart-title");
      if (titleEl) titleEl.textContent = "West-Side Elementary Enrollment vs. Seats (" + paceLbl + ")";
      var badgeEl = document.getElementById("fc-lr-status-badge");
      if (badgeEl) {
        badgeEl.className = "badge " + (diff < 0 ? "badge-err" : (parseFloat(pct) >= 90 ? "badge-warn" : "badge-ok"));
        badgeEl.textContent = diff < 0
          ? Math.round(endVal).toLocaleString() + " students · " + Math.round(Math.abs(diff)).toLocaleString() + " over capacity (" + pct + "% full)"
          : Math.round(endVal).toLocaleString() + " students · +" + Math.round(diff).toLocaleString() + " open seats (" + pct + "% full)";
      }
      var legEl = document.getElementById("fc-lr-legend");
      if (legEl) {
        legEl.innerHTML =
          '<span style="display:inline-flex;align-items:center;gap:6px;"><span style="width:16px;height:3px;background:var(--chart-blue);display:inline-block;border-radius:2px;"></span>Our Forecast (' + esc(paceLbl) + ')</span>' +
          '<span style="display:inline-flex;align-items:center;gap:6px;"><span style="width:16px;height:0;border-top:2.5px dotted var(--chart-amber);display:inline-block;"></span>District Closure Report (3 schools)</span>' +
          '<span style="display:inline-flex;align-items:center;gap:6px;opacity:' + (STATE.lrKeepAr ? "1" : "0.55") + ';"><span style="width:16px;height:0;border-top:2px dashed var(--green);display:inline-block;"></span>2,100 Seats (Keep AR)</span>' +
          '<span style="display:inline-flex;align-items:center;gap:6px;opacity:' + (!STATE.lrKeepAr ? "1" : "0.55") + ';"><span style="width:16px;height:0;border-top:2px dashed var(--red);display:inline-block;"></span>1,600 Seats (Close AR)</span>';
      }

      var padL = 56, padR = 26, padT = 26, padB = 34, W = 720, H = 270, plotW = W - padL - padR, plotH = H - padT - padB;
      var yMin = 0, yMax = 2500;
      var xPx = function (idx) { return padL + (idx / (yrs.length - 1)) * plotW; };
      var yPx = function (v) { return padT + plotH - ((v - yMin) / (yMax - yMin)) * plotH; };
      var lHtml = "";
      [0, 500, 1000, 1500, 2000, 2500].forEach(function (v) {
        var y = yPx(v).toFixed(1), isZero = v === 0;
        lHtml += '<line x1="' + padL + '" y1="' + y + '" x2="' + (W - padR) + '" y2="' + y + '" stroke="' + (isZero ? "var(--ink)" : "var(--border-light)") + '" stroke-width="' + (isZero ? "1.3" : "1") + '" opacity="' + (isZero ? "0.65" : "1") + '" />';
        lHtml += '<text x="' + (padL - 8) + '" y="' + (parseFloat(y) + 4) + '" text-anchor="end" fill="var(--muted)" font-size="11">' + v.toLocaleString() + "</text>";
      });
      yrs.forEach(function (yr, idx) { lHtml += '<text x="' + xPx(idx).toFixed(1) + '" y="' + (H - 10) + '" text-anchor="middle" fill="var(--muted)" font-size="11">' + esc(yr) + "</text>"; });

      var keepOp = STATE.lrKeepAr ? "1" : "0.45";
      var closeOp = !STATE.lrKeepAr ? "1" : "0.45";
      lHtml += '<line x1="' + padL + '" y1="' + yPx(1600).toFixed(1) + '" x2="' + (W - padR) + '" y2="' + yPx(1600).toFixed(1) + '" stroke="var(--red)" stroke-width="' + (!STATE.lrKeepAr ? "2.4" : "1.4") + '" stroke-dasharray="5 3" opacity="' + closeOp + '" />';
      lHtml += '<text x="' + (padL + 8) + '" y="' + (yPx(1600) - 6).toFixed(1) + '" fill="var(--red)" font-size="11" font-weight="700" opacity="' + closeOp + '" style="' + halo + '">1,600 Seats (Alberta Rider Closed)</text>';
      lHtml += '<line x1="' + padL + '" y1="' + yPx(2100).toFixed(1) + '" x2="' + (W - padR) + '" y2="' + yPx(2100).toFixed(1) + '" stroke="var(--green)" stroke-width="' + (STATE.lrKeepAr ? "2.4" : "1.4") + '" stroke-dasharray="5 3" opacity="' + keepOp + '" />';
      lHtml += '<text x="' + (padL + 8) + '" y="' + (yPx(2100) - 6).toFixed(1) + '" fill="var(--green)" font-size="11" font-weight="700" opacity="' + keepOp + '" style="' + halo + '">2,100 Seats (Alberta Rider Open)</text>';

      var tPts = ttsdSeries.map(function (v, idx) { return v != null ? (idx === 0 ? "M" : "L") + xPx(idx).toFixed(1) + "," + yPx(v).toFixed(1) : ""; }).join("");
      if (tPts) {
        lHtml += '<path d="' + tPts + '" fill="none" stroke="var(--chart-amber)" stroke-width="2.2" stroke-dasharray="3 3" />';
        var tEnd = ttsdSeries[ttsdSeries.length - 1];
        if (tEnd != null) {
          lHtml += '<circle cx="' + xPx(yrs.length - 1).toFixed(1) + '" cy="' + yPx(tEnd).toFixed(1) + '" r="3.8" fill="var(--chart-amber)" />';
          lHtml += '<text x="' + (xPx(yrs.length - 1) - 6).toFixed(1) + '" y="' + (yPx(tEnd) + 15).toFixed(1) + '" text-anchor="end" fill="#b45309" font-size="11" font-weight="700" style="' + halo + '">District Report: ' + Math.round(tEnd).toLocaleString() + "</text>";
        }
      }

      var pPath = westSeries.map(function (v, idx) { return (idx === 0 ? "M" : "L") + xPx(idx).toFixed(1) + "," + yPx(v).toFixed(1); }).join("");
      lHtml += '<path d="' + pPath + '" fill="none" stroke="var(--chart-blue)" stroke-width="3" />';
      westSeries.forEach(function (v, idx) {
        var isOver = v > cap;
        lHtml += '<circle cx="' + xPx(idx).toFixed(1) + '" cy="' + yPx(v).toFixed(1) + '" r="' + (idx === yrs.length - 1 ? "5" : "4") + '" fill="' + (isOver ? "var(--red)" : "var(--chart-blue)") + '" stroke="var(--card-bg)" stroke-width="1.4"><title>' + esc(yrs[idx]) + ': ' + Math.round(v).toLocaleString() + " students</title></circle>";
      });
      var endX = xPx(yrs.length - 1), endY = yPx(endVal);
      var endLblY = endVal > 1880 ? endY + 15 : (endVal > 1620 ? endY - 10 : endY + 3);
      var endLblX = endVal > 1620 ? endX - 6 : endX - 9;
      lHtml += '<text x="' + endLblX.toFixed(1) + '" y="' + endLblY.toFixed(1) + '" text-anchor="end" fill="' + (endVal > cap ? "var(--red)" : "var(--chart-blue)") + '" font-size="11.5" font-weight="700" style="' + halo + '">' + Math.round(endVal).toLocaleString() + "</text>";
      document.getElementById("fc-lr-svg").innerHTML = lHtml;

      var schools = ["Alberta Rider", "Art Rutkin", "Deer Creek", "Mary Woodward", "West-Side Total"];
      document.getElementById("fc-lr-table").innerHTML =
        '<thead><tr><th>West-Side School</th><th class="num">2031–32</th><th class="num">2033–34</th><th class="num">2036–37</th><th class="num">Extra From New Homes</th><th class="num">District Closure Report</th></tr></thead><tbody>' +
        schools.map(function (s) {
          var row = sc[s];
          var isTot = s === "West-Side Total";
          var val36 = row.projected[5];
          var totCls = isTot ? (diff < 0 ? ' class="text-err"' : ' class="text-ok"') : "";
          var rowStyle = isTot ? ' style="background:var(--surface);border-top:2px solid var(--border);"' : "";
          return "<tr" + rowStyle + "><td><strong>" + esc(s) + '</strong></td><td class="num">' + fmtInt(row.projected[0]) + '</td><td class="num">' + fmtInt(row.projected[2]) + '</td><td class="num"><strong' + totCls + ">" + fmtInt(val36) + '</strong></td><td class="num">' + fmtSignedInt(row.housing_excess[5]) + '</td><td class="num">' + (row.ttsd_p54[5] != null ? fmtInt(row.ttsd_p54[5]) : "— (Closes)") + "</td></tr>";
        }).join("") +
        "</tbody>";
    }

    function renderForecastAudit() {
      var fa = data.forecast_audit;
      if (!fa) return;

      document.getElementById("fc-method-steps").innerHTML = fa.methodology_steps.map(function (st) {
        return (
          '<article class="card">' +
          '  <span class="badge badge-info">Step ' + esc(st.step) + "</span>" +
          '  <h3 style="margin-top:8px;">' + esc(st.title) + "</h3>" +
          '  <p style="font-size:13px;margin:0;">' + esc(st.summary) + "</p>" +
          '  <div class="tech-detail">' + esc(st.tech) + "</div>" +
          "</article>"
        );
      }).join("");

      document.getElementById("fc-method-matrix").innerHTML =
        '<thead><tr><th style="min-width:170px;">What We Compared</th><th>Our Forecast</th><th>FLO Analytics (Dec. 2025)</th><th>Closure Report (Unpublished)</th></tr></thead><tbody>' +
        fa.method_comparison_matrix.map(function (row, idx) {
          var isTop = idx === 0;
          var rs = isTop ? ' style="background:var(--surface-blue);font-weight:600;"' : "";
          var ttCls = isTop ? ' class="text-err"' : "";
          return "<tr" + rs + "><td><strong>" + esc(row.dimension) + "</strong></td><td>" + esc(row.ours) + "</td><td>" + esc(row.flo) + '</td><td' + ttCls + ">" + esc(row.ttsd_unpub) + "</td></tr>";
        }).join("") +
        "</tbody>";

      var trackCards = document.getElementById("fc-flo-track-cards");
      if (trackCards && data.forecast_entities["District Neighborhood K-5"]) {
        var dEnt = data.forecast_entities["District Neighborhood K-5"];
        var act26 = dEnt.prelim_2026_27;
        var floRuns = dEnt.historical_vintages
          .filter(function (hv) { return hv.author === "FLO"; })
          .map(function (hv) {
            var p26 = hv.points.find(function (p) { return p.year === 2026; });
            return p26 ? { lbl: "FLO " + hv.vintage + " Report", pred: p26.value } : null;
          })
          .filter(Boolean);
        var floDecPt = dEnt.flo_dec_2025.find(function (p) { return p.year === 2026; });
        if (floDecPt) floRuns.push({ lbl: "FLO Dec. 2025 Report", pred: floDecPt.value });
        trackCards.innerHTML = floRuns.map(function (run) {
          var miss = run.pred - act26;
          return (
            '<div class="card-subtle" style="padding:11px 13px;">' +
            '<div class="text-muted" style="font-size:11px;font-weight:700;text-transform:uppercase;">' + esc(run.lbl) + "</div>" +
            '<div style="font-size:1.15rem;font-weight:700;margin:3px 0;">Predicted ' + Math.round(run.pred).toLocaleString() + "</div>" +
            '<div class="text-warn" style="font-size:12px;font-weight:600;">+' + Math.round(miss).toLocaleString() + " too high (Actual: " + Math.round(act26).toLocaleString() + ")</div>" +
            "</div>"
          );
        }).join("");
      }

      var fTbl = document.getElementById("fc-flo-school-table");
      function renderFloSchoolTable() {
        if (STATE.floDetail) {
          fTbl.innerHTML =
            '<thead><tr><th>School or District Total</th><th class="num">Nov. 2026 Count</th><th class="num">FLO 2026 (Miss)</th><th class="num">Our 2028–29</th><th class="num">FLO 2028–29</th><th class="num">Our 2030–31</th><th class="num">FLO 2030–31</th><th class="num">2030 Difference</th><th class="num">No New Homes \'31–32</th><th class="num">Our 2031–32</th><th class="num">FLO End (\'31 or \'35)</th></tr></thead><tbody>' +
            fa.school_vs_flo_table.map(function (r) {
              var entKey = r.is_district ? "District Neighborhood K-5" : r.name;
              var floMiss = r.flo_2026_miss != null ? fmtSignedInt(r.flo_2026_miss) : "—";
              var diff30 = r.diff_2030 != null ? ((r.diff_2030 > 0 ? "+" : "") + fmtDec1(r.diff_2030)) : "—";
              var floEnd = r.flo_2031 != null ? (fmtInt(r.flo_2031) + " ('31)") : (r.flo_2035 != null ? (fmtInt(r.flo_2035) + " ('35)") : "—");
              return (
                '<tr class="clickable-row' + (r.is_district ? " row-selected" : "") + '" data-ent="' + esc(entKey) + '">' +
                "<td><strong>" + esc(r.name) + "</strong></td>" +
                '<td class="num">' + (r.prelim_2026 != null ? r.prelim_2026.toLocaleString() : "—") + "</td>" +
                '<td class="num">' + (r.flo_2026 != null ? r.flo_2026.toLocaleString() : "—") + ' <span class="text-muted">(' + esc(floMiss) + ")</span></td>" +
                '<td class="num">' + fmtDec1(r.our_v2_2028) + "</td>" +
                '<td class="num">' + (r.flo_2028 != null ? r.flo_2028.toLocaleString() : "—") + "</td>" +
                '<td class="num"><strong>' + fmtDec1(r.our_v2_2030) + "</strong></td>" +
                '<td class="num">' + (r.flo_2030 != null ? r.flo_2030.toLocaleString() : "—") + "</td>" +
                '<td class="num tabular">' + esc(diff30) + "</td>" +
                '<td class="num text-muted">' + fmtDec1(r.our_v1_2031) + "</td>" +
                '<td class="num"><strong>' + fmtDec1(r.our_v2_2031) + "</strong></td>" +
                '<td class="num">' + esc(floEnd) + "</td>" +
                "</tr>"
              );
            }).join("") +
            "</tbody>";
        } else {
          fTbl.innerHTML =
            "<thead>" +
            '<tr><th rowspan="2" style="vertical-align:bottom;">School or District Total</th><th colspan="2" style="text-align:center;border-bottom:1px solid var(--border-light);">This School Year (2026–27)</th><th colspan="2" style="text-align:center;border-bottom:1px solid var(--border-light);">2028–29 Forecast</th><th colspan="2" style="text-align:center;border-bottom:1px solid var(--border-light);">2030–31 Forecast</th></tr>' +
            '<tr><th class="num">Actual Now</th><th class="num">FLO Expected (Miss)</th><th class="num">Our Forecast</th><th class="num">FLO Forecast</th><th class="num">Our Forecast</th><th class="num">FLO Forecast</th></tr>' +
            "</thead><tbody>" +
            fa.school_vs_flo_table.map(function (r) {
              var entKey = r.is_district ? "District Neighborhood K-5" : r.name;
              var m = r.flo_2026_miss;
              var missBadge = m == null ? "—" : (m === 0 ? '<span class="badge badge-ok">On target</span>' : (m > 0 ? '<span class="badge badge-warn">+' + Math.round(m) + " high</span>" : '<span class="badge badge-info">' + Math.round(m) + " low</span>"));
              var noteTag = r.name === "Alberta Rider" ? ' <span class="badge badge-err">Proposed Closure</span>' : (r.name === "Deer Creek" ? ' <span class="badge badge-ok">High Growth</span>' : "");
              return (
                '<tr class="clickable-row' + (r.is_district ? " row-selected" : "") + '" data-ent="' + esc(entKey) + '">' +
                "<td><strong>" + esc(r.name) + "</strong>" + noteTag + "</td>" +
                '<td class="num"><strong>' + (r.prelim_2026 != null ? r.prelim_2026.toLocaleString() : "—") + "</strong></td>" +
                '<td class="num">' + (r.flo_2026 != null ? r.flo_2026.toLocaleString() : "—") + " " + missBadge + "</td>" +
                '<td class="num text-blue"><strong>' + Math.round(r.our_v2_2028).toLocaleString() + "</strong></td>" +
                '<td class="num">' + (r.flo_2028 != null ? Math.round(r.flo_2028).toLocaleString() : "—") + "</td>" +
                '<td class="num text-blue"><strong>' + Math.round(r.our_v2_2030).toLocaleString() + "</strong></td>" +
                '<td class="num">' + (r.flo_2030 != null ? Math.round(r.flo_2030).toLocaleString() : "—") + "</td>" +
                "</tr>"
              );
            }).join("") +
            "</tbody>";
        }
        var fDetBtn = document.getElementById("fc-flo-detail-btn");
        if (fDetBtn) fDetBtn.textContent = STATE.floDetail ? "Switch Back to Simple Table" : "Show All 11 Columns (Incl. 2031–32 & 2035–36)";
        fTbl.querySelectorAll("tbody tr").forEach(function (tr) {
          tr.addEventListener("click", function () {
            var k = tr.getAttribute("data-ent");
            if (data.forecast_entities[k]) {
              STATE.entity = k;
              document.getElementById("ev-entity-select").value = k;
              renderForecast();
              var target = document.getElementById("interactive-forecast");
              if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
              else window.scrollTo({ top: 120, behavior: "smooth" });
            }
          });
        });
      }
      var fDetBtnEl = document.getElementById("fc-flo-detail-btn");
      if (fDetBtnEl) {
        fDetBtnEl.addEventListener("click", function () {
          STATE.floDetail = !STATE.floDetail;
          renderFloSchoolTable();
        });
      }
      renderFloSchoolTable();
    }

    var sel = document.getElementById("ev-entity-select");
    sel.innerHTML = Object.keys(data.forecast_entities).filter(function (k) {
      return k !== "west_side_super_zone";
    }).map(function (k) {
      return '<option value="' + esc(k) + '">' + esc(data.forecast_entities[k].label) + "</option>";
    }).join("");
    sel.value = STATE.entity;
    sel.addEventListener("change", function () { STATE.entity = sel.value; renderForecast(); });
    [["ev-chk-pi", "showPi"], ["ev-chk-v1", "showV1"], ["ev-chk-flo", "showFlo"], ["ev-chk-closure", "showClosure"], ["ev-chk-vint", "showVintages"]].forEach(function (pair) {
      var el = document.getElementById(pair[0]);
      if (el) el.addEventListener("change", function (e) { STATE[pair[1]] = e.target.checked; renderForecast(); });
    });
    document.querySelectorAll("#fc-lr-pacing-btns button").forEach(function (b) {
      b.addEventListener("click", function () { STATE.lrPacing = b.getAttribute("data-lr"); renderLongRange2036(); });
    });
    document.querySelectorAll("#fc-lr-closure-btns button").forEach(function (b) {
      b.addEventListener("click", function () { STATE.lrKeepAr = b.getAttribute("data-keep") === "1"; renderLongRange2036(); });
    });

    renderForecast();
    renderForecastAudit();
    renderLongRange2036();
  }

  /* ================= PAGE 5: FACT-CHECK & PUBLIC RECORDS ================= */
  function initFactCheckPage() {
    var data = window.TTSD_DATA;
    var STATE = { rVerdict: "all", rSource: "all", rQuery: "", sCategory: "all", sQuery: "" };
    var vc = data.meta.verdict_counts;
    var CAT_LABELS = {
      births_and_demographics: "Births & Census",
      capacity_and_utilization: "Building Capacity",
      class_sizes_and_split_grades: "Class Sizes & Split Grades",
      closure_analysis: "Closure Candidates",
      districtwide_enrollment_forecast: "Enrollment Forecast",
      districtwide_enrollment_trend: "Past Enrollment",
      financial_and_bond_claims: "Savings & Bonds",
      historical_context: "History & Growth",
      receiving_schools_and_headroom: "Neighborhood Shifts & Space",
      timeline_and_governance: "Timeline & Vote"
    };

    var pdfBase = data.meta.closure_report_pdf_url || "";
    var ALL_CHECKS = (data.claims || []).map(function (c) {
      return {
        sourceType: "report",
        verdictKey: c.verdict,
        badgeCls: verdictBadgeClass(c.verdict),
        badgeTxt: verdictLabel(c.verdict),
        extUrl: pdfBase + "#page=" + c.pdf_page,
        extLbl: "Closure Report p. " + c.pdf_page,
        tagLbl: CAT_LABELS[c.category] || c.category.replace(/_/g, " "),
        title: c.claim_summary,
        summary: c.explanation,
        facts: [],
        links: []
      };
    }).concat((data.meeting_claims || []).map(function (c) {
      var vk = c.verdict_group === "verified" ? "verified" : (c.verdict_group === "unverifiable" ? "unverifiable_publicly" : "verified_with_caveat");
      return {
        sourceType: "outside",
        verdictKey: vk,
        badgeCls: verdictBadgeClass(vk),
        badgeTxt: c.verdict_label,
        extUrl: "",
        extLbl: "",
        tagLbl: c.stakeholder + " · " + c.meeting_ref,
        title: c.claim_quote,
        summary: c.plain_english_summary,
        facts: c.verified_facts || [],
        links: c.sources || []
      };
    }));

    var cntMap = { all: ALL_CHECKS.length, discrepancy: 0, unverifiable_publicly: 0, verified_with_caveat: 0, verified: 0 };
    var srcCnt = { all: ALL_CHECKS.length, report: 0, outside: 0 };
    ALL_CHECKS.forEach(function (ch) {
      if (cntMap[ch.verdictKey] != null) cntMap[ch.verdictKey] += 1;
      srcCnt[ch.sourceType] = (srcCnt[ch.sourceType] || 0) + 1;
    });

    document.getElementById("fc-summary-cards").innerHTML = [
      { label: "Total Fact-Checks", val: String(ALL_CHECKS.length) + " Checks", sub: srcCnt.report + " Closure Report + " + srcCnt.outside + " Timeline, Bond & City", cls: "text-blue", cardCls: "card" },
      { label: "Data Error Found", val: String(cntMap.discrepancy) + " Mismatch", sub: "County birth chart (p. 5) is ~300/yr off", cls: "text-err", cardCls: "card card-danger" },
      { label: "Missing Public Math", val: String(cntMap.unverifiable_publicly) + " Unreleased", sub: "3,953 model, split classes, $1.09M & $2.5M", cls: "text-warn", cardCls: "card" },
      { label: "Verified / Context", val: String(cntMap.verified + cntMap.verified_with_caveat) + " Grounded", sub: cntMap.verified + " exact matches + " + cntMap.verified_with_caveat + " needing context", cls: "card-ok text-ok", cardCls: "card card-featured" }
    ].map(function (c) {
      return '<div class="' + c.cardCls + '"><div class="text-muted" style="font-size:11.5px;font-weight:700;text-transform:uppercase;">' + esc(c.label) + '</div><div class="kpi-val ' + c.cls + '">' + esc(c.val) + '</div><div class="text-muted" style="font-size:12.5px;">' + esc(c.sub) + "</div></div>";
    }).join("");

    function renderFactChecks() {
      var pills = [
        { id: "all", lbl: "All (" + cntMap.all + ")" },
        { id: "discrepancy", lbl: "Data Mismatch (" + cntMap.discrepancy + ")" },
        { id: "unverifiable_publicly", lbl: "Not Public (" + cntMap.unverifiable_publicly + ")" },
        { id: "verified_with_caveat", lbl: "Needs Context (" + cntMap.verified_with_caveat + ")" },
        { id: "verified", lbl: "Exact Match (" + cntMap.verified + ")" }
      ];
      var pWrap = document.getElementById("fc-r-verdict-pills");
      pWrap.innerHTML = pills.map(function (p) { return '<button type="button" class="pill-btn' + (STATE.rVerdict === p.id ? " active" : "") + '" data-v="' + p.id + '">' + esc(p.lbl) + "</button>"; }).join("");
      pWrap.querySelectorAll("button").forEach(function (b) { b.addEventListener("click", function () { STATE.rVerdict = b.getAttribute("data-v"); renderFactChecks(); }); });

      var srcPills = [
        { id: "all", lbl: "All Sources (" + srcCnt.all + ")" },
        { id: "report", lbl: "Closure Report (" + srcCnt.report + ")" },
        { id: "outside", lbl: "Timeline, Bond & City (" + srcCnt.outside + ")" }
      ];
      var sWrap = document.getElementById("fc-r-source-pills");
      if (sWrap) {
        sWrap.innerHTML = srcPills.map(function (p) { return '<button type="button" class="pill-btn' + (STATE.rSource === p.id ? " active" : "") + '" data-src="' + p.id + '">' + esc(p.lbl) + "</button>"; }).join("");
        sWrap.querySelectorAll("button").forEach(function (b) { b.addEventListener("click", function () { STATE.rSource = b.getAttribute("data-src"); renderFactChecks(); }); });
      }

      var q = STATE.rQuery.trim().toLowerCase();
      var filtered = ALL_CHECKS.filter(function (c) {
        if (STATE.rVerdict !== "all" && c.verdictKey !== STATE.rVerdict) return false;
        if (STATE.rSource !== "all" && c.sourceType !== STATE.rSource) return false;
        if (q && [c.title, c.summary, c.tagLbl, c.facts.join(" ")].join(" ").toLowerCase().indexOf(q) === -1) return false;
        return true;
      });
      var list = document.getElementById("fc-report-list");
      list.innerHTML = filtered.length ? filtered.map(function (c) {
        var factsHtml = c.facts.length ? ('<ul style="padding-left:18px;font-size:13.5px;margin:8px 0 0;color:var(--ink-2);">' + c.facts.map(function (f) { return "<li>" + esc(f) + "</li>"; }).join("") + "</ul>") : "";
        var linksHtml = c.links.length ? ('<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;">' + c.links.map(function (src) {
          var ext = src.kind === "external" || src.url.indexOf("http") === 0;
          return '<a class="btn btn-sm" href="' + esc(src.url) + '"' + (ext ? ' target="_blank" rel="noopener noreferrer"' : "") + ">" + esc(src.label) + (ext ? " &#8599;" : " &rarr;") + "</a>";
        }).join("") + "</div>") : "";
        return (
          '<article class="card">' +
          '  <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-bottom:6px;">' +
          '    <span class="' + c.badgeCls + '">' + esc(c.badgeTxt) + "</span>" +
          (c.extUrl ? '    <a class="ext-badge" href="' + esc(c.extUrl) + '" target="_blank" rel="noopener noreferrer">' + esc(c.extLbl) + " &#8599;</a>" : "") +
          '    <span class="badge badge-neutral">' + esc(c.tagLbl) + "</span>" +
          "  </div>" +
          '  <h3 style="font-size:1rem;">' + (c.sourceType === "outside" ? "&ldquo;" + esc(c.title) + "&rdquo;" : esc(c.title)) + "</h3>" +
          '  <p style="font-size:13.5px;margin-bottom:0;">' + esc(c.summary) + "</p>" +
          factsHtml +
          linksHtml +
          "</article>"
        );
      }).join("") : '<div class="card text-muted">No fact-checks match this search or filter.</div>';
    }

    function renderSources() {
      var cats = ["all", "District Reports", "Legal & Property", "City & Elections", "Audit Reports"];
      var wrap = document.getElementById("fc-s-cat-pills");
      wrap.innerHTML = cats.map(function (c) { return '<button type="button" class="pill-btn' + (STATE.sCategory === c ? " active" : "") + '" data-sc="' + esc(c) + '">' + (c === "all" ? "All Categories" : esc(c)) + "</button>"; }).join("");
      wrap.querySelectorAll("button").forEach(function (b) { b.addEventListener("click", function () { STATE.sCategory = b.getAttribute("data-sc"); renderSources(); }); });

      var q = STATE.sQuery.trim().toLowerCase();
      var rows = data.source_directory.filter(function (s) {
        if (STATE.sCategory !== "all" && s.category !== STATE.sCategory) return false;
        if (q && (s.title + " " + s.ref + " " + s.category).toLowerCase().indexOf(q) === -1) return false;
        return true;
      });
      document.getElementById("fc-sources-table").innerHTML =
        "<thead><tr><th>Type</th><th>Category</th><th>Record / Document</th><th>Details</th><th>Open</th></tr></thead><tbody>" +
        rows.map(function (s) {
          var ext = s.kind === "external" || s.url.indexOf("http") === 0;
          return "<tr><td>" + (ext ? '<span class="ext-badge">Official &#8599;</span>' : '<span class="int-badge">Review</span>') + '</td><td><span class="badge badge-info">' + esc(s.category) + "</span></td><td><strong>" + esc(s.title) + '</strong></td><td class="text-muted">' + esc(s.ref) + '</td><td><a href="' + esc(s.url) + '"' + (ext ? ' target="_blank" rel="noopener noreferrer"' : "") + ">" + (ext ? "Open &#8599;" : "Read &rarr;") + "</a></td></tr>";
        }).join("") + "</tbody>";
    }

    document.getElementById("fc-r-search").addEventListener("input", function (e) { STATE.rQuery = e.target.value; renderFactChecks(); });
    document.getElementById("fc-s-search").addEventListener("input", function (e) { STATE.sQuery = e.target.value; renderSources(); });

    renderFactChecks();
    renderSources();
  }

  /* ================= PAGE 6: FAQ & BOARD Q&A ================= */
  function initActionPage() {
    var data = window.TTSD_DATA;
    mountQaAccordion(data.scripts.qa_rebuttals, "act-qa-list", "act-qa-search", "act-qa-toggle-all");
  }

  /* ================= PAGE 7: ONE EVIDENCE & DOWNLOADS PAGE ================= */
  function initReportsPage() {
    var data = window.TTSD_DATA;
    var STATE = { tab: "", figFilter: "All", manCat: "all", manQuery: "" };

    function setTab(tabKey) {
      STATE.tab = tabKey;
      var tabs = [
        { id: "provenance", lbl: data.manifest_summary.total_files + " Public Sources" },
        { id: "datapack", lbl: data.data_pack.length + " CSV/JSON Files" },
        { id: "figures", lbl: data.figures.length + " Charts" },
        { id: "reports", lbl: "Written Archive (" + data.reports_catalog.length + ")" }
      ];
      var pWrap = document.getElementById("ev-lib-pills");
      if (pWrap) {
        pWrap.innerHTML = tabs.map(function (t) {
          return '<button type="button" class="pill-btn' + (STATE.tab === t.id ? " active" : "") + '" data-evtab="' + t.id + '">' + esc(t.lbl) + "</button>";
        }).join("");
        pWrap.querySelectorAll("button").forEach(function (b) {
          b.addEventListener("click", function () {
            var k = b.getAttribute("data-evtab");
            setTab(STATE.tab === k ? "" : k);
          });
        });
      }
      tabs.forEach(function (t) {
        var panel = document.getElementById("ev-panel-" + t.id);
        if (panel) panel.classList.toggle("hidden", STATE.tab !== t.id);
      });
    }

    function syncTabFromHash() {
      var h = (window.location.hash || "").replace(/^#/, "");
      if (h === "datapack" || h === "provenance" || h === "figures" || h === "reports") {
        setTab(h);
        var el = document.getElementById(h);
        if (el) setTimeout(function () { el.scrollIntoView({ behavior: "auto", block: "start" }); }, 20);
      }
    }

    document.getElementById("ev-reports-table").innerHTML =
      "<thead><tr><th>Report</th><th>Focus</th><th>Summary</th><th>Open</th></tr></thead><tbody>" +
      data.reports_catalog.map(function (r) {
        return (
          "<tr><td><strong>" + esc(r.title) + "</strong></td>" +
          '<td><span class="badge badge-info">' + esc(r.tag) + "</span></td>" +
          '<td class="text-muted">' + esc(r.summary) + "</td>" +
          '<td style="white-space:nowrap;"><a class="btn btn-sm" href="' + esc(r.path) + '">Read</a> <a href="' + esc(r.raw_path) + '" download style="font-size:12px;color:var(--muted);margin-left:6px;">.md</a></td></tr>'
        );
      }).join("") +
      "</tbody>";

    function renderFigures() {
      var filters = ["All", "Enrollment & Forecast Audit", "Housing & Neighborhoods", "Policy Options & Costs", "Boundaries & Transportation"];
      var pWrap = document.getElementById("ev-fig-pills");
      pWrap.innerHTML = filters.map(function (f) {
        return '<button type="button" class="pill-btn' + (STATE.figFilter === f ? " active" : "") + '" data-ff="' + esc(f) + '">' + esc(f === "All" ? "All (" + data.figures.length + ")" : f) + "</button>";
      }).join("");
      pWrap.querySelectorAll("button").forEach(function (b) { b.addEventListener("click", function () { STATE.figFilter = b.getAttribute("data-ff"); renderFigures(); }); });

      var figs = data.figures.filter(function (f) { return STATE.figFilter === "All" || f.topic === STATE.figFilter; });
      document.getElementById("ev-fig-grid").innerHTML = figs.map(function (f) {
        return (
          '<figure class="figure-box">' +
          '  <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;"><span class="badge badge-info">' + esc(f.topic) + '</span><a href="' + esc(f.src) + '" download style="font-size:12px;font-weight:700;">PNG</a></div>' +
          '  <img src="' + esc(f.src) + '" alt="' + esc(f.title) + '" data-fig-zoom="1" data-fig-ms="' + esc(f.topic) + '" data-fig-title="' + esc(f.title) + '" data-fig-caption="' + esc(f.takeaway) + '" />' +
          '  <figcaption class="figure-caption"><strong style="color:var(--ink);">' + esc(f.title) + "</strong><br>" + esc(f.takeaway) + "</figcaption>" +
          "</figure>"
        );
      }).join("");
    }

    document.getElementById("ev-datapack-table").innerHTML =
      '<thead><tr><th>Dataset File</th><th>Category</th><th>Format / Size</th><th>Description</th><th>Download</th></tr></thead><tbody>' +
      data.data_pack.map(function (d) {
        return "<tr><td><code>" + esc(d.filename) + '</code></td><td><span class="badge badge-info">' + esc(d.category) + '</span></td><td class="tabular">' + esc(d.format) + " · " + d.size_kb.toFixed(1) + " KB (" + esc(d.row_info) + ")</td><td>" + esc(d.description) + '</td><td><a class="btn btn-sm" href="' + esc(d.href) + '" download>Download</a></td></tr>';
      }).join("") +
      "</tbody>";

    function renderManifest() {
      var ms = data.manifest_summary;
      document.getElementById("ev-manifest-badge").textContent = ms.total_verified + " / " + ms.total_files + " SHA-256 Verified";
      var catWrap = document.getElementById("ev-manifest-cat-pills");
      catWrap.innerHTML = '<button type="button" class="pill-btn' + (STATE.manCat === "all" ? " active" : "") + '" data-mc="all">All (' + ms.total_files + ")</button>" +
        ms.agencies.map(function (a) {
          return '<button type="button" class="pill-btn' + (STATE.manCat === a.category ? " active" : "") + '" data-mc="' + esc(a.category) + '">' + esc(a.category.toUpperCase()) + " (" + a.file_count + ")</button>";
        }).join("");
      catWrap.querySelectorAll("button").forEach(function (b) { b.addEventListener("click", function () { STATE.manCat = b.getAttribute("data-mc"); renderManifest(); }); });

      var q = STATE.manQuery.trim().toLowerCase();
      var files = ms.files.filter(function (f) {
        if (STATE.manCat !== "all" && f.category !== STATE.manCat) return false;
        if (q && (f.id + " " + f.publisher + " " + f.notes + " " + f.local_path).toLowerCase().indexOf(q) === -1) return false;
        return true;
      });
      document.getElementById("ev-manifest-table").innerHTML =
        '<thead><tr><th>File ID</th><th>Category</th><th>Publisher</th><th class="num">Size</th><th>SHA-256</th><th>Source</th></tr></thead><tbody>' +
        files.map(function (f) {
          return "<tr><td><strong>" + esc(f.id) + '</strong><div class="text-muted" style="font-size:11.5px;">' + esc(f.notes) + '</div></td><td><span class="badge badge-info">' + esc(f.category) + "</span></td><td>" + esc(f.publisher) + '</td><td class="num">' + (f.bytes / 1024).toFixed(1) + ' KB</td><td style="font-family:var(--font-mono);font-size:11.5px;">' + esc(f.sha256_short) + '</td><td><a href="' + esc(f.url) + '" target="_blank" rel="noopener noreferrer">Official &#8599;</a></td></tr>';
        }).join("") +
        "</tbody>";
    }

    document.getElementById("ev-manifest-search").addEventListener("input", function (e) { STATE.manQuery = e.target.value; renderManifest(); });
    window.addEventListener("hashchange", syncTabFromHash);
    renderFacilityComparisonTable();
    renderFigures();
    renderManifest();
    setTab("");
    syncTabFromHash();
  }

  function boot() {
    renderHeaderFooter();
    ensureOverlays();
    initGlobalDelegation();

    var page = document.body.getAttribute("data-page");
    if (page === "index" || page === "overview_old") initIndexPage();
    else if (page === "options") initOptionsPage();
    else if (page === "map") initMapPage();
    else if (page === "forecast") initForecastPage();
    else if (page === "factcheck") initFactCheckPage();
    else if (page === "action") initActionPage();
    else if (page === "reports") initReportsPage();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
"""


def _page_shell(title: str, page_id: str, body_html: str) -> str:
    """Wrap page content in a zero-CDN responsive HTML5 shell."""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(title)} · TTSD K–5 Audit</title>
  <link rel="stylesheet" href="assets/styles.css" />
</head>
<body data-page="{html.escape(page_id)}">
  <header id="site-header"></header>
  <main>
{body_html}
  </main>
  <footer id="site-footer"></footer>
  <script src="assets/site_data.js"></script>
  <script src="assets/site.js"></script>
</body>
</html>
"""


def _render_overview_old_html() -> str:
    body = """    <section class="band-hero">
      <div class="container">
        <span class="eyebrow">Independent Public-Data Audit · Early-2027 TTSD Board Vote</span>
        <h1>Should TTSD Permanently Close Alberta Rider Elementary?</h1>
        <p class="standfirst">
          <strong>Shared ground first:</strong> Elementary enrollment across Tigard-Tualatin School District fell 16.1% since 2019
          <button type="button" class="cite-chip" data-cite="ode_panel">ODE Fall Membership</button>, and leaving boundaries unchanged leaves Alberta Rider at 51% by 2031–32.
          <strong>The catch:</strong> 1,577 active homes are already approved or under construction next door in Deer Creek’s Kingston Terrace zone
          <button type="button" class="cite-chip" data-cite="flo_pipeline">FLO Pipeline</button>. Closing Alberta Rider in 2028–29 pushes Deer Creek to <strong>102.7% by 2031–32</strong>, cuts walk-zone access to <strong>47.8%</strong>, adds <strong>$18.68M gross ($5.60M local)</strong> in busing
          <button type="button" class="cite-chip" data-cite="v4_transport">Boundaries &amp; Busing</button>, and creates a <strong>74–401 seat west-side shortage by 2036–37</strong>
          <button type="button" class="cite-chip" data-cite="v3_2036">2036 Outlook</button>.
        </p>

        <div class="tech-detail">
          <strong>Full Reproducibility Scope:</strong> Audited ODE Fall Membership (2009–10 to 2025–26) and preliminary Nov. 2026 district counts (4,338) are strictly separated. Capacity checks both Closure Functional (5,850) and 2024 LRFP Main (6,425), conserving exact headcounts (4,282.9 in 2031–32; max |diff| = 9.09e-13) across all 10 options, 8 digitized 2028–29 boundary shifts, and 26,881 Metro RLIS residential parcels.
        </div>

        <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin:18px 0 24px;">
          <a class="btn btn-primary" href="options.html">Simulate Options &amp; Busing &rarr;</a>
          <a class="btn" href="handover.html">Reviewer Handover &amp; Site Guide</a>
          <a class="btn" href="map.html">Look Up Your Street &amp; Walk Zone</a>
          <a class="btn" href="forecast.html#methodology">How We Built the Forecast vs. FLO</a>
          <a class="btn" href="factcheck.html">Verify 20 Claims &amp; Meeting Notes</a>
          <a class="btn" href="action.html">Board &amp; Community Q&amp;A</a>
          <button type="button" class="btn no-print" data-term="">Unfamiliar with ODE, TWI, or FCI? Open Key Terms</button>
          <button type="button" class="btn no-print" onclick="window.print()">Print Brief</button>
        </div>

        <div class="grid-4">
          <article class="card card-danger">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
              <span class="badge badge-err">Not Recommended</span>
              <span class="text-muted tabular" style="font-size:12px;">864 moves · -785 walk</span>
            </div>
            <h3 style="margin-top:8px;">Option 0: TTSD Closure</h3>
            <p style="font-size:13.5px;margin-bottom:8px;">
              Pushes <strong>Deer Creek to 102.7%</strong>, adds <strong>20.29 perm routes + 14 swing rt-yrs</strong>, and cuts 10-yr net savings from +$7.44M down to <strong>+$1.84M local (-$11.24M gross)</strong> while risking a $50M+ campus.
            </p>
            <div class="tech-detail">Walk zone drops 66.1% &rarr; 47.8% (-785 kids); 2,439 Metzger &amp; Bridgeport walk-zone lots lose neighborhood English schools.</div>
            <a href="options.html?opt=Option_0_TTSD_Proposed_B2" style="font-size:12.5px;font-weight:700;color:var(--red);">Inspect Option 0 &rarr;</a>
          </article>

          <article class="card card-featured">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
              <span class="badge badge-ok">Lowest Busing &amp; Moves</span>
              <span class="text-muted tabular" style="font-size:12px;">142 moves · 65.3% walk</span>
            </div>
            <h3 style="margin-top:8px;">Option 1: Keep Open + Redraw</h3>
            <p style="font-size:13.5px;margin-bottom:8px;">
              Shifts western Kingston Terrace (75%) to Alberta Rider, balancing all 4 west schools at <strong>65%–71%</strong>, keeping <strong>65.3% walk access</strong>, and adding only <strong>0.73 bus routes ($0.17M local)</strong>.
            </p>
            <div class="tech-detail">Preserves $50M+ AR building and +426 west seats in 2036–37 with virtually zero east-side disruption.</div>
            <a href="options.html?opt=Option_1_Keep_AR_West_Redraw" style="font-size:12.5px;font-weight:700;">Simulate Option 1 &rarr;</a>
          </article>

          <article class="card card-featured">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
              <span class="badge badge-info">Zero &ge;95% Districtwide</span>
              <span class="text-muted tabular" style="font-size:12px;">0 &ge;95% schools</span>
            </div>
            <h3 style="margin-top:8px;">Option 1b: West + East TWI</h3>
            <p style="font-size:13.5px;margin-bottom:8px;">
              Pairs west redraw with east <button type="button" class="term-chip" data-term="TWI">TWI</button> relief, balancing west schools at <strong>68%–84%</strong> with <strong>0 crowded buildings</strong> and 21.41 avg class size (note: +15.44 routes for east TWI shuttles).
            </p>
            <div class="tech-detail">200 single-grade sections @ 21.41 avg vs Opt 0's 198 @ 21.63; 0 grades &lt;38; +426 west seats in 2036–37.</div>
            <a href="options.html?opt=Option_1b_West_Redraw_Plus_TWI" style="font-size:12.5px;font-weight:700;">Simulate Option 1b &rarr;</a>
          </article>

          <article class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
              <span class="badge badge-warn">Swing / Verify-First</span>
              <span class="text-muted tabular" style="font-size:12px;">AR Retained</span>
            </div>
            <h3 style="margin-top:8px;">Options 2 &amp; 5A</h3>
            <p style="font-size:13.5px;margin-bottom:8px;">
              <strong>Opt 2:</strong> 2-yr swing host ($2.50M bond savings minus $0.40M local / $1.33M gross shuttles) + reopen AR in 2030–31. <strong>Opt 5A:</strong> Delay vote until 3,953 model &amp; KT permits verify.
            </p>
            <div class="tech-detail">Option 2 requires 14 swing route-years for Durham (2.99 mi) &amp; Bridgeport (4.59 mi) before reopening AR at 77.6%.</div>
            <a href="options.html?opt=Option_2_Mothball_Swing_Reopen" style="font-size:12.5px;font-weight:700;">Compare Options 2 &amp; 5A &rarr;</a>
          </article>
        </div>
      </div>
    </section>

    <section class="band band-surface">
      <div class="container">
        <div class="grid-4">
          <div class="card">
            <div class="text-muted" style="font-size:12px;font-weight:700;">DEER CREEK UNDER OPTION 0 (2031–32)</div>
            <div class="kpi-val text-err">102.7%</div>
            <p style="font-size:13px;margin:0;">539.3 students in a 525-seat school—breaches 100% at the 55.4th empirical percentile. <button type="button" class="cite-chip" data-cite="v3_options">Capacity</button></p>
            <div class="tech-detail">100.5% Slower Housing; 110.7% Faster Housing; 115.5% p90.</div>
          </div>
          <div class="card">
            <div class="text-muted" style="font-size:12px;font-weight:700;">WALK-ZONE LOSS (OPTION 0)</div>
            <div class="kpi-val text-err">66.1% &rarr; 47.8%</div>
            <p style="font-size:13px;margin:0;">-785.0 students lose &le;1.0 mi walk access (215 streets / 3,691 lots cross 1.0 mi). <button type="button" class="cite-chip" data-cite="v4_transport">v4 Audit</button></p>
            <div class="tech-detail">Shifts #1 (Metzger) &amp; #7/#8 (Bridgeport) strip 2,439 walk-zone lots of local English schools.</div>
          </div>
          <div class="card">
            <div class="text-muted" style="font-size:12px;font-weight:700;">10-YR NET AFTER BUSING (OPT 0)</div>
            <div class="kpi-val text-warn">+$1.84M / -$11.24M</div>
            <p style="font-size:13px;margin:0;">+$1.84M local (30%) or -$11.24M gross taxpayer (100%) after $5.60M/$18.68M busing—risking $50M+. <button type="button" class="cite-chip" data-cite="v4_transport">ORS 327.013</button></p>
            <div class="tech-detail">20.29 perm routes ($1.93M/yr gross) + 14 swing rt-yrs ($1.33M gross) eat 75% of $7.44M pre-transport net.</div>
          </div>
          <div class="card">
            <div class="text-muted" style="font-size:12px;font-weight:700;">ALBERTA RIDER DIAGNOSIS</div>
            <div class="kpi-val text-ok">1.005 GPR / 0 &lt;38</div>
            <p style="font-size:13px;margin:0;">49.8% of drop was opening Art Rutkin; retention &gt;100%, #1 resale (23.5%), 0 grades &lt;38 in 2031–32. <button type="button" class="cite-chip" data-cite="rlis_turnover">RLIS</button></p>
            <div class="tech-detail">King City 55+ (36.3% SFR, ~0 kids) + 1990–2009 Bull Mountain cohort aging drive small K classes.</div>
          </div>
        </div>
      </div>
    </section>

    <section class="band">
      <div class="container split-layout">
        <div>
          <span class="eyebrow">1. Why Enrollment Dropped</span>
          <h2>Opening Art Rutkin caused half the drop—and King City 55+ masks Bull Mountain turnover</h2>
          <p>Alberta Rider fell from 537 students in 2019–20 to 318 in 2025–26 (290 in Nov. 2026). Nearly half of that drop (<strong>109 students, 49.8%</strong>) came straight from drawing the new <strong>Art Rutkin Elementary</strong> boundary in 2023–24.</p>
          <p>Nor are families fleeing or locked into &ldquo;frozen homes.&rdquo; Continuing <button type="button" class="term-chip" data-term="Student Retention">student retention</button> stays above 100% (<code>1.0050</code> GPR, 92.5% capture), and the zone ranks <strong>#1 of 11</strong> in 5-year home resales (<code>23.47%</code>) <button type="button" class="cite-chip" data-cite="rlis_turnover">31,375 Parcels</button>. The paradox happens because 707 SFR + 214 condos sit in <strong>King City 55+</strong> (~0 K–5 kids), while 1,240 Bull Mountain homes built in 1990–2009 ($760k median) are transitioning between cohorts.</p>
          <div class="tech-detail">2024 ACS + 2020 DHC profiles rank Alberta Rider #1 in 65+ householders (47.25%) and #11 in households with kids &lt;18 (18.39%). Across 10 schools, % SFR built 1990–2009 correlates with 2019–25 K decline at r = -0.806 (p = 0.0049).</div>
          <a href="map.html" style="font-weight:700;">Explore the King City 55+ vs. Bull Mountain map &rarr;</a>
        </div>
        <figure class="figure-box">
          <img src="figures/02_art_rutkin_superzone_decomposition.png" alt="Art Rutkin carve-out and West-Side Super-Zone decomposition" data-fig-zoom="1" data-fig-ms="Enrollment Audit" data-fig-title="Art Rutkin Carve-Out & West-Side Super-Zone Decomposition" data-fig-caption="Half of Alberta Rider's 2019–2025 drop came directly from carving out Art Rutkin in 2023–24; the remaining decline matches districtwide birth trends." />
          <figcaption class="figure-caption"><strong>Click chart to enlarge.</strong> Nearly half of Alberta Rider's post-2019 drop came from carving out Art Rutkin in 2023–24.</figcaption>
        </figure>
      </div>
    </section>

    <section class="band band-surface">
      <div class="container split-layout">
        <figure class="figure-box">
          <img src="figures/11_v2_housing_adjusted_capacity_stress_test.png" alt="Housing-adjusted capacity stress test across Current Borders, Direct, and B2 Cascade" data-fig-zoom="1" data-fig-ms="Housing & Neighborhoods" data-fig-title="Housing-Adjusted Capacity Stress-Test (2031–32)" data-fig-caption="Once 1,577 active Kingston Terrace units are added to Deer Creek's 9.5 SFR/yr baseline, Option 0 pushes Deer Creek to 102.7%." />
          <figcaption class="figure-caption"><strong>Click chart to enlarge.</strong> Active Kingston Terrace homes push Deer Creek to 102.7% under Option 0.</figcaption>
        </figure>
        <div>
          <span class="eyebrow">2. The Growth Next Door &amp; Forecast Comparison vs. FLO</span>
          <h2>Growth isn’t 5+ years away—and both our causal model and FLO Dec. 2025 refute TTSD’s 3,953 dip</h2>
          <p>TTSD’s Closure Report relies on an <em>unpublished</em> Nov. 2026 forecast dropping 2028–29 district K–5 to <code>3,953</code> and keeping Deer Creek at 87% through 2036–37 <button type="button" class="cite-chip" data-cite="closure_p54">Closure pp. 35, 54</button>. Yet FLO Analytics’ own Dec. 2025 pipeline tracks <strong>1,577 active units inside Deer Creek</strong>—including 1,186 Town Center units already under construction at Kingston Terrace <button type="button" class="cite-chip" data-cite="flo_pipeline">FLO Pipeline</button>.</p>
          <p>In a strictly causal backtest across 11 PSU/FLO vintages (<code>2015–2025</code>), our Empirical Bayes <button type="button" class="term-chip" data-term="GPR">GPR</button> model cuts historical District MAE by <strong>40.7%</strong> (<code>300.9 vs. 507.1</code>) <button type="button" class="cite-chip" data-cite="forecast_vs_flo">Backtest vs. FLO</button>. Combined with empirical <button type="button" class="term-chip" data-term="SGR">student yields</button> (<code>0.18</code> SF / <code>0.03</code> market MF) minus baseline construction, our model converges closely with FLO Dec. 2025 (<code>4,223 vs. 4,276</code> in 2028–29)—confirming Deer Creek surges to <strong>102.7% under Option 0</strong> before River Terrace 2.0 even finishes.</p>
          <div class="tech-detail">Subtracting each zone’s 2016–2025 Metro RLIS SFR baseline (225.2/yr districtwide; 9.5/yr Deer Creek) adds +211.6 net non-double-counted K–5 students by 2031–32 (+176.6 Deer Creek, +24.8 Art Rutkin, 0.0 Alberta Rider).</div>
          <a href="forecast.html#methodology" style="font-weight:700;">Inspect how we built the forecast &amp; compared it to FLO Analytics &rarr;</a>
        </div>
      </div>
    </section>

    <section class="band">
      <div class="container split-layout">
        <div>
          <span class="eyebrow">3. Walk Zones &amp; Hidden Busing Costs</span>
          <h2>Option 0 eliminates 785 walk-zone seats and spends 75% of local savings on extra buses</h2>
          <p>Digitizing all 8 proposed 2028–29 boundary shifts (<code>27.9–40.2 m</code> RMSE) across 26,881 residential parcels shows TTSD’s cascade cuts districtwide <button type="button" class="term-chip" data-term="ORS 327.043">&le;1.0 mi walk-zone</button> access from <strong>66.1% to 47.8%</strong>—driven most sharply by converting Metzger (<code>#1</code>) and Bridgeport (<code>#7/#8</code>) into TWI-only magnets (<code>2,439</code> walk-zone lots shifted to <code>2.04–2.34 mi</code>).</p>
          <p>Under Oregon’s <button type="button" class="term-chip" data-term="ORS 327.013">ORS 327.013</button> 70%/30% grant split, adding <strong>20.29 permanent routes + 14 swing shuttle route-years</strong> costs <strong>$18.68M gross ($5.60M local)</strong> over 10 years, shrinking Option 0’s net savings to <strong>+$1.84M local (-$11.24M gross taxpayer)</strong>. By contrast, <strong>Option 1</strong> preserves 65.3% walk access with just <code>0.73</code> routes ($0.17M local).</p>
          <div style="display:flex;gap:14px;flex-wrap:wrap;margin-top:8px;">
            <a href="map.html#street-lookup" style="font-weight:700;">Look up your street &amp; walk distance &rarr;</a>
            <a href="reports/v4_boundaries_and_transportation.html" style="font-weight:700;">Read v4 Transport Audit Report &rarr;</a>
          </div>
        </div>
        <figure class="figure-box">
          <img src="figures/15_walk_zone_and_transportation_impact.png" alt="ORS 327.043 Walk-Zone Loss, Busing Routes and Net 10-Yr Financial Impact" data-fig-zoom="1" data-fig-ms="Boundaries & Busing" data-fig-title="Walk-Zone Loss, Busing Demand & Net 10-Year Value (v4)" data-fig-caption="Option 0 reduces walk-zone coverage from 66.1% to 47.8% and adds $5.60M local ($18.68M gross) in 10-year busing." />
          <figcaption class="figure-caption"><strong>Click chart to enlarge.</strong> Milestone 4 walk-zone losses &amp; ORS 327.013 net-of-busing economics.</figcaption>
        </figure>
      </div>
    </section>

    <section class="band band-surface">
      <div class="container">
        <span class="eyebrow">4. Building Quality, Bond Dollars &amp; Net-of-Busing Scoreboard</span>
        <h2>Why closing a 2005 building while spending $25M on a 1979 building raises hard questions</h2>
        <p>
          TTSD notes Alberta Rider sits at 58% utilization—yet in Nov. 2026 Alberta Rider actually served <strong>5 more students than Mary Woodward (290 vs. 285)</strong>
          <button type="button" class="cite-chip" data-cite="fca_ear_2024">2024 FCA &amp; EAR</button>.
          While Measure 34-342 explicitly named Mary Woodward in its May 2025 ballot summary, <strong>$24.15M of Woodward’s $25M stays unspent</strong>
          <button type="button" class="cite-chip" data-cite="bond_34_342">Measure 34-342</button>. Keeping all 11 schools open avoids stranding bond promises or sacrificing a newer 2005 campus.
        </p>
        <div class="table-wrap" style="margin:14px 0 22px;"><table id="home-facility-table"></table></div>
        <h3 style="margin-bottom:8px;">Core Options Net-of-Busing Scoreboard (ORS 327.043 Walk Zones &amp; ORS 327.013 Busing)</h3>
        <div class="table-wrap"><table id="home-transport-table"></table></div>
      </div>
    </section>

    <section class="band">
      <div class="container split-layout">
        <div>
          <span class="eyebrow">5. Better Alternatives</span>
          <h2>Options 1, 1b, 2 &amp; 5A solve crowding without sacrificing a $50M+ school</h2>
          <p>The Board does not face a binary choice between doing nothing (Current Borders) and permanently closing Alberta Rider (Option 0).</p>
          <ul style="padding-left:18px;color:var(--ink-2);margin-bottom:14px;">
            <li style="margin-bottom:6px;"><strong>Option 1 (Lowest Busing &amp; Moves):</strong> Shifts 142 students so Alberta Rider absorbs 75% of Kingston Terrace growth—balancing west-side schools at 65%–71% while preserving 65.3% walk access and adding just 0.73 bus routes ($0.17M local / 10 yrs).</li>
            <li style="margin-bottom:6px;"><strong>Option 1b (Zero &ge;95% Districtwide):</strong> Pairs west redraw with east TWI relief, balancing west schools at 68%–84% with zero crowded buildings and ~21.4 avg class size (0 grades &lt;38; +426 west seats in 2036–37).</li>
            <li style="margin-bottom:6px;"><strong>Option 2 (2-Yr Swing + Reopen):</strong> Hosts Durham (2028–29) and Bridgeport (2029–30) to capture $2.50M portable savings (net of $0.40M local / $1.33M gross shuttles), then reopens AR in 2030–31 at 77.6%.</li>
            <li><strong>Option 5A (Delay &amp; Verify):</strong> Holds boundaries until TTSD releases the unpublished 3,953 model and 2026–28 Kingston Terrace permits verify reality.</li>
          </ul>
          <a class="btn btn-primary" href="options.html">Open Interactive Scenario Lab &rarr;</a>
        </div>
        <figure class="figure-box">
          <img src="figures/12_policy_options_scorecard_2031_36.png" alt="Policy Options 0 to 5 Scorecard" data-fig-zoom="1" data-fig-ms="Policy Options & Costs" data-fig-title="Policy Options 0–5 Scorecard (2031–32 Utilization, Financials & 2036–37)" data-fig-caption="Comparing all 10 policy variants on peak school utilization, 10-year site+bond cashflow, and 2036–37 West-Side seat capacity." />
          <figcaption class="figure-caption"><strong>Click chart to enlarge.</strong> Scorecard across all 10 evaluated policy options through 2036–37.</figcaption>
        </figure>
      </div>
    </section>

    <section class="band band-surface">
      <div class="container">
        <div style="display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap;margin-bottom:14px;">
          <h2 style="margin:0;">Choose Your Next Step</h2>
          <div style="display:flex;gap:14px;font-size:13px;font-weight:700;">
            <a href="factcheck.html">Verify 20 Claims &amp; Nov. 19 Notes &rarr;</a>
            <a href="reports.html">9 Reports, 15 PNGs &amp; 17 Datasets &rarr;</a>
          </div>
        </div>
        <div class="grid-4">
          <a class="card card-interactive" href="options.html" style="color:inherit;"><span class="badge badge-info">Parents &amp; Neighbors</span><h3 style="margin-top:8px;">Scenario &amp; Busing Lab</h3><p style="font-size:13px;margin:0;">Toggle Kingston Terrace pace, capacity standards &amp; 30% vs. 100% busing cost shares.</p></a>
          <a class="card card-interactive" href="map.html#street-lookup" style="color:inherit;"><span class="badge badge-info">Check Your Street</span><h3 style="margin-top:8px;">1,696-Street Lookup</h3><p style="font-size:13px;margin:0;">Search any street to compare Current vs. Option 0 &amp; Option 1 + 1.0-mi walk rings.</p></a>
          <a class="card card-interactive" href="forecast.html#methodology" style="color:inherit;"><span class="badge badge-ok">Model &amp; FLO Audit</span><h3 style="margin-top:8px;">Forecast vs. FLO</h3><p style="font-size:13px;margin:0;">See our 5-step causal methodology, 2015–25 backtest wins &amp; FLO school comparison.</p></a>
          <a class="card card-interactive" href="action.html" style="color:inherit;"><span class="badge badge-warn">Board &amp; Community Q&amp;A</span><h3 style="margin-top:8px;">18 Key Questions (FAQ)</h3><p style="font-size:13px;margin:0;">Read plain-English answers to 18 essential Board and taxpayer questions before voting.</p></a>
        </div>
      </div>
    </section>"""
    return _page_shell("Executive Briefing (Previous Overview)", "overview_old", body)


def _render_handover_html() -> str:
    body = """    <section class="band-hero">
      <div class="container">
        <span class="eyebrow">Reviewer Handover &amp; Orientation Guide · Plain-English Project Summary</span>
        <h1>TTSD K–5 Enrollment Forecast &amp; Alberta Rider Study: Reviewer Guide</h1>
        <p class="standfirst">
          This independent, reproducible public-data audit evaluates <strong>Tigard-Tualatin School District 23J (TTSD)</strong> elementary enrollment (<code>2009–10</code> through <code>2036–37</code>), historical demographer accuracy, neighborhood housing dynamics, and the proposal to permanently close <strong>Alberta Rider Elementary</strong> in <code>2028–29</code>—built strictly from <code>103</code> verified public records and <code>80</code> automated checks.
        </p>

        <div class="callout-v4" style="margin:16px 0 18px;">
          <strong>The Bottom Line in 60 Seconds:</strong> Elementary enrollment across TTSD fell <code>16.1%</code> since <code>2019–20</code>, and leaving attendance boundaries untouched leaves Alberta Rider near <code>51%</code> capacity by <code>2031–32</code>. However, <strong>1,577 active housing units</strong> are already approved or under construction next door in <strong>Deer Creek’s</strong> Kingston Terrace zone <button type="button" class="cite-chip" data-cite="flo_pipeline">FLO Pipeline</button>. Closing Alberta Rider (<code>Option 0</code>) pushes Deer Creek to <strong>102.7%</strong> by <code>2031–32</code>, creates a <strong>74–401 seat west-side shortage by 2036–37</strong>, strips walkable (<code>&le;1.0 mi</code>) access from <strong>785 students</strong>, and adds <strong>$18.68M gross ($5.60M local)</strong> in 10-year busing—wiping out <code>75%</code> of local pre-transport savings while giving up a <code>2005</code> campus (<code>$50M+</code> replacement benchmark). Redrawing west-side boundaries (<code>Option 1</code> / <code>Option 1b</code>) balances all four west-side schools while keeping all <code>11</code> campuses open.
        </div>

        <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:22px;">
          <a class="btn btn-primary" href="#site-tour">Guided Tour of Website Tabs &darr;</a>
          <a class="btn" href="#how-forecast">How the Forecast Works &darr;</a>
          <a class="btn" href="#analysis-areas">5 Areas of Analysis &darr;</a>
          <a class="btn" href="#review-checklist">Reviewer Checklist &darr;</a>
          <button type="button" class="btn no-print" onclick="window.print()">Print Handover</button>
        </div>

        <div class="grid-4">
          <div class="card">
            <span class="badge badge-info">Forecast Accuracy</span>
            <div class="kpi-val text-blue">-40.7% MAE</div>
            <p style="font-size:13px;margin:0;">Historical PSU/FLO reports over-predicted <code>40/40</code> times (<code>507.1</code> MAE); our causal model cuts error to <code>300.9</code> MAE.</p>
          </div>
          <div class="card card-danger">
            <span class="badge badge-err">Option 0 Crowding</span>
            <div class="kpi-val text-err">102.7%</div>
            <p style="font-size:13px;margin:0;">Deer Creek hits <code>539.3</code> students in <code>525</code> seats by <code>2031–32</code>, with <code>-74</code> to <code>-401</code> west-side seats short by <code>2036–37</code>.</p>
          </div>
          <div class="card">
            <span class="badge badge-warn">Walk &amp; Busing Impact</span>
            <div class="kpi-val text-warn">66.1% &rarr; 47.8%</div>
            <p style="font-size:13px;margin:0;"><code>-785</code> walk-zone seats and <code>$5.60M</code> local (<code>$18.68M</code> gross) busing shrink Opt 0 savings to <code>+$1.84M</code> local (<code>-$11.24M</code> gross).</p>
          </div>
          <div class="card card-featured">
            <span class="badge badge-ok">Balanced Alternatives</span>
            <div class="kpi-val text-ok">Option 1 / 1b</div>
            <p style="font-size:13px;margin:0;">Opt 1 moves <code>192</code> kids (<code>57%–76%</code> across AR, Deer Creek &amp; Tualatin; <code>0.93</code> extra routes); Opt 1b yields <code>0</code> schools <code>&ge;95%</code> districtwide.</p>
          </div>
        </div>
      </div>
    </section>

    <section class="band band-surface" id="how-forecast">
      <div class="container">
        <div style="display:flex;justify-content:space-between;align-items:flex-end;gap:12px;flex-wrap:wrap;margin-bottom:16px;">
          <div>
            <span class="eyebrow">How the Enrollment Forecast Works</span>
            <h2 style="margin-bottom:4px;">Five Plain-English Steps Behind Our Projections</h2>
            <p style="margin:0;font-size:14px;">Every parameter runs strictly out-of-sample from public records, separates demographic momentum from new homebuilding, and benchmarks directly against TTSD’s hired demographers.</p>
          </div>
          <a class="btn btn-sm" href="forecast.html#methodology">Inspect Full Model &amp; Charts &rarr;</a>
        </div>

        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px;margin-bottom:18px;">
          <article class="card">
            <span class="badge badge-info">Step 1</span>
            <h3 style="margin-top:8px;">Clean, Strictly Separated Baseline</h3>
            <p style="font-size:13px;margin:0;">Reconciles <code>17</code> years of official <button type="button" class="term-chip" data-term="ODE">ODE</button> Fall Membership workbooks (<code>2009–2025</code>, zero discrepancy) and <button type="button" class="term-chip" data-term="OHA">OHA</button> birth records. Non-neighborhood charters are excluded, and TTSD’s preliminary Nov. 2026 count (<code>4,338</code>) is kept strictly separated.</p>
            <div class="tech-detail">Audited K–5 declined from <code>5,478</code> (2019–20) to <code>4,595</code> (2025–26). Every historical test uses only data up to <code>Fall &le; origin_year</code>.</div>
          </article>

          <article class="card">
            <span class="badge badge-info">Step 2</span>
            <h3 style="margin-top:8px;">Grade-to-Grade Retention (GPR)</h3>
            <p style="font-size:13px;margin:0;">Tracks how students advance from one grade to the next (<code>K&rarr;1</code> through <code>4&rarr;5</code>) at each school, gently pooling small schools toward regional averages so a noisy single year doesn’t skew projections.</p>
            <div class="tech-detail">Hierarchical Empirical Bayes <button type="button" class="term-chip" data-term="GPR">GPRs</button> exclude the <code>2020</code> COVID shock, apply recency weighting (<code>decay=0.75</code>), and enforce <code>2023–24</code> post-split guards for Art Rutkin &amp; Alberta Rider.</div>
          </article>

          <article class="card">
            <span class="badge badge-info">Step 3</span>
            <h3 style="margin-top:8px;">Birth-Lagged Kindergarten</h3>
            <p style="font-size:13px;margin:0;">Ties future Kindergarten classes directly to local county/ZIP births 5 years earlier and recent Kindergarten capture rates—rather than assuming an automatic enrollment rebound.</p>
            <div class="tech-detail">Captures Washington County’s <code>2021</code> birth rebound (<code>6,265</code>) and <code>2024–25</code> stabilization (<code>5,949–6,000</code>), using damped post-split school K-shares.</div>
          </article>

          <article class="card">
            <span class="badge badge-info">Step 4</span>
            <h3 style="margin-top:8px;">Non-Double-Counted Housing</h3>
            <p style="font-size:13px;margin:0;">Estimates students from FLO Analytics’ <code>68</code>-project active development pipeline using real build-out speeds and <button type="button" class="term-chip" data-term="SGR">student yields</button>—then <strong>subtracts</strong> each school’s <code>2016–25</code> homebuilding pace so normal growth isn’t counted twice.</p>
            <div class="tech-detail">Subtracts <code>225.2/yr</code> districtwide SFR baseline (<code>9.5/yr</code> Deer Creek) using FLO absorption (<code>36.9%/yr</code> UC, <code>12.2%/yr</code> approved) &rarr; <code>+211.6</code> net excess K–5 (<code>+176.6</code> Deer Creek, <code>0.0</code> AR).</div>
          </article>

          <article class="card">
            <span class="badge badge-info">Step 5</span>
            <h3 style="margin-top:8px;">Blind Backtest &amp; Uncertainty</h3>
            <p style="font-size:13px;margin:0;">Tests the model blindly across <code>2012–2025</code> against <code>11</code> published PSU PRC and FLO Analytics reports, then sets realistic <code>50%</code> and <code>80%</code> prediction bands directly from actual historical errors.</p>
            <div class="tech-detail">Leave-one-origin-out calibration achieves <code>49.1%</code> realized <code>50%</code> coverage and <code>81.8%</code> realized <code>80%</code> coverage districtwide (<code>47.7% / 78.1%</code> school-level).</div>
          </article>
        </div>

        <div class="callout-v4">
          <strong>Key Forecast Finding — Who Agrees With Whom:</strong> By <code>2028–29</code> and <code>2030–31</code>, <strong>our housing-adjusted forecast (4,223 &rarr; 4,266)</strong> and <strong>FLO Analytics’ Dec. 2025 Middle forecast (4,276 &rarr; 4,285)</strong> largely agree districtwide—and <em>both</em> project strong Deer Creek growth (<code>478</code> vs. <code>457</code> in <code>2030–31</code>). It is TTSD’s <em>unpublished</em> Nov. 2026 figure (<code>3,953</code> in <code>2028–29</code>) that drops sharply below even FLO’s Low scenario (<code>4,168</code>). <a href="forecast.html#flo-comparison" style="font-weight:700;">Compare school-by-school vs. FLO &rarr;</a>
        </div>
      </div>
    </section>

    <section class="band" id="analysis-areas">
      <div class="container">
        <div style="margin-bottom:16px;">
          <span class="eyebrow">Scope of the Audit</span>
          <h2 style="margin-bottom:4px;">The 5 Areas of Analysis &amp; What Each Found</h2>
          <p style="margin:0;font-size:14px;">The work is organized into five cumulative layers—moving from audited enrollment history, to neighborhood housing, to policy options, to street-level busing, to legal and public-meeting fact-checking.</p>
        </div>

        <div class="grid-2">
          <article class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
              <span class="badge badge-info">Area 1 · Historical &amp; Forecast Audit</span>
              <a href="reports/v1_audit_and_baseline.html" style="font-size:12.5px;font-weight:700;">Read v1 Report &rarr;</a>
            </div>
            <h3 style="margin-top:8px;">Why Alberta Rider Dropped &amp; How Past Forecasts Performed</h3>
            <ul style="padding-left:18px;margin:8px 0 0;color:var(--ink-2);font-size:13.5px;">
              <li style="margin-bottom:6px;"><strong>Half of AR’s drop was a boundary change:</strong> Opening Art Rutkin in <code>2023–24</code> carved out <code>109</code> of Alberta Rider’s <code>-219</code> drop (<code>49.8%</code>).</li>
              <li style="margin-bottom:6px;"><strong>Families aren’t fleeing:</strong> Continuing retention is <code>1.0050</code> (&gt;<code>100%</code>) with <code>92.5%</code> capture; small incoming Kindergarten classes replaced larger exiting 5th grades.</li>
              <li><strong>Past demographer bias:</strong> <code>40/40</code> historical PSU/FLO district projections over-predicted enrollment (<code>+507.1</code> bias); our causal model cuts error by <code>40.7%</code>.</li>
            </ul>
            <div class="tech-detail">Milestone 1 (<code>v1</code>): <code>17</code> ODE workbooks reconcile with <code>0.0</code> diff; Figures <code>01–06</code>.</div>
          </article>

          <article class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
              <span class="badge badge-info">Area 2 · Housing, Turnover &amp; GIS</span>
              <a href="reports/v2_housing_gis_report.html" style="font-size:12.5px;font-weight:700;">Read v2 Report &rarr;</a>
            </div>
            <h3 style="margin-top:8px;">Refuting "Frozen Turnover" &amp; Pinpointing Kingston Terrace</h3>
            <ul style="padding-left:18px;margin:8px 0 0;color:var(--ink-2);font-size:13.5px;">
              <li style="margin-bottom:6px;"><strong>Highest home resale rate in TTSD:</strong> Across <code>31,375</code> Metro RLIS taxlots, Alberta Rider ranks <strong>#1 of 11</strong> in both <code>65+</code> householders (<code>47.25%</code>) and 5-year home resales (<code>23.47%</code>).</li>
              <li style="margin-bottom:6px;"><strong>A two-part neighborhood:</strong> King City <code>55+</code> condos/homes (~<code>0</code> K–5 kids) sit alongside Bull Mountain homes built in <code>1990–2009</code> whose families aged out (<code>r = -0.806</code>).</li>
              <li><strong>Localized pipeline surge:</strong> Subtracting baseline building adds <code>+211.6</code> net K–5 students by <code>2031–32</code>—<code>+176.6</code> in Deer Creek (<code>1,577</code> active Kingston Terrace units) vs. <code>0.0</code> in AR.</li>
            </ul>
            <div class="tech-detail">Milestone 2 (<code>v2</code>): <code>59.90 m</code> RMSE georeferenced <code>2026–27</code> polygons + <code>2020</code> DHC / <code>2024</code> ACS crosswalk; Figures <code>07–11</code>.</div>
          </article>

          <article class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
              <span class="badge badge-info">Area 3 · Policy Options &amp; 2036 Outlook</span>
              <a href="reports/01_executive_briefing_memo.html" style="font-size:12.5px;font-weight:700;">Read Executive Memo &rarr;</a>
            </div>
            <h3 style="margin-top:8px;">Testing Options 0–5 &amp; Long-Range West-Side Capacity</h3>
            <ul style="padding-left:18px;margin:8px 0 0;color:var(--ink-2);font-size:13.5px;">
              <li style="margin-bottom:6px;"><strong>Option 0 (TTSD Closure):</strong> Drives Deer Creek to <code>102.7%</code> by <code>2031–32</code> and creates a <code>-74</code> to <code>-401</code> west-side seat shortage by <code>2036–37</code> as River Terrace 2.0 + Kingston Terrace build out.</li>
              <li style="margin-bottom:6px;"><strong>Options 1 &amp; 1b (Keep All 11 Open):</strong> Opt 1 shifts <code>192</code> students (North of Beef Bend + Tualatin East of 99W) without Dual-Language-only conversions to balance Alberta Rider (<code>66.0%</code>), Deer Creek (<code>56.6%</code> &rarr; <code>76.3%</code> in <code>2036–37</code>), and Tualatin (<code>75.5%</code>); Opt 1b tests keeping AR open alongside East <button type="button" class="term-chip" data-term="TWI">TWI</button> hubs.</li>
              <li><strong>Options 2, 4 &amp; 5A:</strong> Opt 2 saves <code>$2.50M</code> as a 2-yr swing host then reopens AR in <code>2030–31</code> (<code>77.6%</code>); Opt 4 (close 1979 Woodward) strands <code>$25M</code> in bond scope; Opt 5A delays until data verify. <code>0</code> grades fall below <code>38</code> students in <code>2031–32</code>.</li>
            </ul>
            <div class="tech-detail">Milestone 3 (<code>v3</code>): <code>10</code> primary variants with exact headcount conservation (<code>max |diff| = 9.09e-13</code>); Figures <code>12–13</code>.</div>
          </article>

          <article class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
              <span class="badge badge-info">Area 4 · Walk Zones &amp; Busing Costs</span>
              <a href="reports/v4_boundaries_and_transportation.html" style="font-size:12.5px;font-weight:700;">Read v4 Transport Report &rarr;</a>
            </div>
            <h3 style="margin-top:8px;">Parcel-Level ORS 327.043 Walk Losses &amp; ORS 327.013 Economics</h3>
            <ul style="padding-left:18px;margin:8px 0 0;color:var(--ink-2);font-size:13.5px;">
              <li style="margin-bottom:6px;"><strong>Walk-zone loss under Opt 0:</strong> Districtwide <button type="button" class="term-chip" data-term="ORS 327.043">&le;1.0 mi</button> walk access drops from <code>66.1%</code> to <code>47.8%</code> (<code>-785</code> kids), led by <code>2,439</code> Metzger &amp; Bridgeport walk lots shifting to TWI-only magnets.</li>
              <li style="margin-bottom:6px;"><strong>Busing wipes out 75% of savings:</strong> Under <button type="button" class="term-chip" data-term="ORS 327.013">ORS 327.013</button>, <code>20.29</code> permanent routes + <code>14</code> swing route-years cost <code>$18.68M</code> gross (<code>$5.60M</code> 30% local), cutting net savings to <code>+$1.84M</code> local (<code>-$11.24M</code> gross).</li>
              <li><strong>Option 1 comparison:</strong> Keeps <code>65.0%</code> walk coverage and needs only <code>0.93</code> extra routes (<code>$0.21M</code> local over 10 years; archived KT Growth Test: <code>0.73</code> routes).</li>
            </ul>
            <div class="tech-detail">Milestone 4 (<code>v4</code>): Digitized <code>2028–29</code> shifts <code>#1–#9</code> (<code>27.9–40.2 m</code> RMSE) joined to <code>26,881</code> parcels across <code>1,696</code> privacy-clean streets; Figures <code>14–15</code>.</div>
          </article>
        </div>

        <article class="card" style="margin-top:16px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
            <span class="badge badge-info">Area 5 · Legal, Bond, Deed &amp; Public-Claim Verification</span>
            <div style="display:flex;gap:12px;flex-wrap:wrap;">
              <a href="factcheck.html" style="font-size:12.5px;font-weight:700;">Open 26-Check Fact-Check Ledger &rarr;</a>
              <a href="reports/nov19_legal_bond_rhetoric_analysis.html" style="font-size:12.5px;font-weight:700;">Read Nov. 19 Legal &amp; Bond Audit &rarr;</a>
            </div>
          </div>
          <h3 style="margin-top:8px;">Fact-Checking TTSD’s Report, Bond Law, Deeds &amp; Nov. 19 Meeting Claims</h3>
          <p style="font-size:13.5px;margin:6px 0 0;">
            Verifies all <code>20</code> quantitative claims in TTSD’s Closure Report and <code>9</code> Nov. 19 meeting claims against Oregon statutes and public records: confirms Alberta Rider’s expired <code>2009</code> life estate and Oregon Goal 5 hearing protection for the 1925 Doriot-Rider Log House (<code>NRHP #08000554</code> on <code>Tax Lot 2S109AC02100</code>, <code>OAR 660-023-0200(8)</code>), documents Measure 34-342’s <code>$25M</code> Mary Woodward bond commitment (<code>$24.15M</code> unspent, <code>ORS 287A.145</code>), and puts Tigard’s <code>CIP 95089</code> Bull Mountain crosswalk in context.
          </p>
        </article>
      </div>
    </section>

    <section class="band band-surface" id="site-tour">
      <div class="container">
        <div style="margin-bottom:16px;">
          <span class="eyebrow">Website Map for Reviewers</span>
          <h2 style="margin-bottom:4px;">Where to Go on This Website</h2>
          <p style="margin:0;font-size:14px;">Each tab in the top bar answers a specific set of review questions. Pick any area below to jump straight to the interactive view you want to verify.</p>
        </div>

        <div class="grid-4">
          <a class="card card-interactive" href="index.html" style="color:inherit;">
            <span class="badge badge-info">Tab 1 · Overview</span>
            <h3 style="margin-top:8px;">Board Overview (Plain Language)</h3>
            <p style="font-size:13px;margin:0;">Start here for the plain-language early 2027 School Board introduction, key takeaways, and briefing roadmap (or check <span style="font-weight:700;">overview_old</span> for the original technical brief).</p>
          </a>

          <a class="card card-interactive" href="forecast.html" style="color:inherit;">
            <span class="badge badge-ok">Tab 2 · Forecast</span>
            <h3 style="margin-top:8px;">Enrollment Forecast &amp; Comparison</h3>
            <p style="font-size:13px;margin:0;">Plain-language guide to how our enrollment forecast works, school-by-school numbers (<code>2015–2037</code>), and a side-by-side comparison with FLO Analytics.</p>
          </a>

          <a class="card card-interactive" href="map.html" style="color:inherit;">
            <span class="badge badge-info">Tab 3 · Maps &amp; Walk Zones</span>
            <h3 style="margin-top:8px;">Neighborhoods &amp; Street Lookup</h3>
            <p style="font-size:13px;margin:0;">See all <code>8</code> proposed shifts, compare King City 55+ vs. Bull Mountain, and search any of <code>1,696</code> streets for <code>1-mile</code> walk zones.</p>
          </a>

          <a class="card card-interactive" href="options.html" style="color:inherit;">
            <span class="badge badge-ok">Tab 4 · Scenario Lab</span>
            <h3 style="margin-top:8px;">Conclusion &amp; Recommendations</h3>
            <p style="font-size:13px;margin:0;">See our recommended keep-open path (<code>Option 1</code> &amp; <code>5A</code>) and stress-test homebuilding pace, room rules, and busing costs.</p>
          </a>

          <a class="card card-interactive" href="factcheck.html" style="color:inherit;">
            <span class="badge badge-warn">Tab 5 · Fact-Check</span>
            <h3 style="margin-top:8px;">26 Public-Record Checks</h3>
            <p style="font-size:13px;margin:0;">Inspect verified vs. missing data across <code>26</code> public-record checks (<code>20</code> Closure Report + <code>6</code> timeline, bond &amp; city checks) and all <code>103</code> source records.</p>
          </a>

          <a class="card card-interactive" href="action.html" style="color:inherit;">
            <span class="badge badge-warn">Tab 6 · FAQ</span>
            <h3 style="margin-top:8px;">18 Board &amp; Community Questions</h3>
            <p style="font-size:13px;margin:0;">Browse <code>18</code> plain-English answers to essential School Board and taxpayer questions (property taxes, home values, split classes, busing, and Mary Woodward).</p>
          </a>

          <a class="card card-interactive" href="reports.html" style="color:inherit;">
            <span class="badge badge-info">Tab 7 · Evidence &amp; Data</span>
            <h3 style="margin-top:8px;">Building Proof, Reports &amp; Files</h3>
            <p style="font-size:13px;margin:0;">Inspect the 2024 building &amp; replacement cost records, <code>9</code> written audit reports, <code>15</code> charts, <code>17</code> CSV/JSON files, and <code>103</code> source files.</p>
          </a>
        </div>
      </div>
    </section>

    <section class="band" id="review-checklist">
      <div class="container">
        <div class="split-layout">
          <div>
            <span class="eyebrow">For Peer Reviewers</span>
            <h2>4 Things Worth Sanity-Checking First</h2>
            <ol style="padding-left:20px;color:var(--ink-2);font-size:14px;">
              <li style="margin-bottom:8px;"><strong>Exact Data Separation &amp; Conservation:</strong> Audited ODE counts (<code>&le;2025–26</code>) are never mixed with preliminary Nov. 2026 headcounts (<code>4,338</code>), and every policy option conserves exact district enrollment (<code>4,282.9</code> in <code>2031–32</code>; <code>max |diff| = 9.09e-13</code>).</li>
              <li style="margin-bottom:8px;"><strong>No Housing Double-Counting:</strong> Verify in <a href="forecast.html">Forecast &amp; FLO</a> how <code>2016–25</code> historical building rates are subtracted from active subdivisions before adding net excess students (<code>+176.6</code> Deer Creek, <code>0.0</code> AR).</li>
              <li style="margin-bottom:8px;"><strong>Walk-Zone &amp; Transport Accounting:</strong> Test in <a href="options.html">Scenario Lab</a> how switching between <em>Exclude Transport</em>, <em>30% Local</em>, and <em>100% Gross</em> changes Option 0’s financial case.</li>
              <li><strong>Open Transparency Gaps:</strong> Review the 5 pre-vote questions on <a href="action.html#questions-before-voting">Q&amp;A</a>, the 26 public checks on <a href="factcheck.html">Fact-Check</a>, and the detailed <a href="reports/04_technical_questions_for_ttsd.html">8 Questions for TTSD</a> report—especially releasing the unpublished Nov. 2026 <code>3,953</code> model, <code>1994/2001</code> deeds, parcel GIS files, and the <code>88%/90%</code> TWI retention formula.</li>
            </ol>
          </div>
          <div class="card">
            <span class="badge badge-info">Reproducibility &amp; Provenance</span>
            <h3 style="margin-top:8px;">Open Data, Code &amp; Verification Status</h3>
            <p style="font-size:13.5px;">All numbers on this site come from SHA-256 checksummed public agency files and reproducible Python pipelines tested via <code>pytest</code> (<code>80/80</code> passing at handoff) plus zero-CDN, zero-PII, and link-integrity crawlers.</p>
            <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;">
              <a class="btn btn-sm" href="reports.html#provenance">Inspect 103-File Manifest</a>
              <a class="btn btn-sm" href="reports.html#datapack">Download 17 CSV/JSON Files</a>
              <a class="btn btn-sm" href="reports/04_technical_questions_for_ttsd.html">8 Questions for TTSD</a>
            </div>
            <div class="tech-detail">
              <strong>Technical Handoff Notes (from <code>ALBERTA_RIDER_SESSION_HANDOFF.md</code>):</strong>
              Pipeline stages <code>pipeline_v1</code>..<code>pipeline_v5</code> generate all <code>15</code> PNGs, <code>9</code> reports, <code>17</code> CSV/JSON files, and <code>docs/</code> pages from <code>src/ttsd_forecast/report/build_website_v5.py</code>. Pending next threads include submitting the <code>8</code> public-record requests, refreshing when Spring 2027 ODE Fall <code>2026–27</code> data lands, and deciding between password-gated Cloudflare Workers preview and public un-gated hosting.
            </div>
          </div>
        </div>
      </div>
    </section>"""
    return _page_shell("Reviewer Handover & Orientation Guide", "handover", body)


def _render_index_html() -> str:
    body = """    <section class="band-hero">
      <div class="container">
        <span class="eyebrow">Independent Review for the Early 2027 School Board Vote</span>
        <h1>Should the District Permanently Close Alberta Rider Elementary School?</h1>
        <p class="standfirst">
          In early 2027, the Tigard-Tualatin School District Board will vote on whether to permanently close Alberta Rider Elementary School starting in the 2028–2029 school year. Closing a school affects families and neighborhoods for decades, so an irreversible decision deserves a careful look. Because the district’s case rests on one report from FLO Analytics—without exploring ways to keep all eleven schools open—this independent study was conducted to offer a second opinion with our own enrollment forecast, busing review, and practical alternatives.
        </p>

        <ul style="padding-left:20px;font-size:14.5px;color:var(--ink-2);margin:14px 0 20px;">
          <li style="margin-bottom:6px;"><strong>What this work examines:</strong> Built from <strong>103 official public records</strong>—17 years of state student counts (2009–2025), Oregon birth records, U.S. Census data, 31,000+ county home records, and TTSD facility files (all open source on <a href="https://github.com/AndrewZurn/alberta-rider-closure-study" target="_blank" rel="noopener noreferrer">GitHub</a>).</li>
          <li style="margin-bottom:6px;"><strong>Why forecast dates matter:</strong> FLO Analytics’ latest published report (<strong>December 2025</strong>) projected <strong>4,276 elementary students</strong> in 2028–29, whereas TTSD’s <strong>November 5, 2026</strong> closure report uses an unpublished update dropping to <strong>3,953</strong> without releasing the math.</li>
          <li><strong>Where both sides agree:</strong> District elementary enrollment fell <strong>16.1%</strong> since 2019 (5,478 down to 4,338 in Nov. 2026), so leaving boundaries untouched leaves Alberta Rider around half full—we do need a better plan than standing still.</li>
        </ul>

        <div class="grid-4">
          <article class="card">
            <span class="badge badge-info">Why Enrollment Fell</span>
            <h3 style="margin-top:8px;">Families Are Staying</h3>
            <p style="font-size:13.5px;margin:0;">
              Nearly half of Alberta Rider’s drop since 2019 (109 students) came from opening Art Rutkin in 2023, and a third of its zone is King City 55+ retirement homes. Once enrolled, students do not leave—staying above 100% from grade to grade (with 92.5% neighborhood capture, above the 90.2% district average).
            </p>
          </article>

          <article class="card card-danger">
            <span class="badge badge-err">New Homes Next Door</span>
            <h3 style="margin-top:8px;">Deer Creek Runs Out of Room</h3>
            <p style="font-size:13.5px;margin:0;">
              With 1,577 active new homes in Deer Creek (1,186 underway at Kingston Terrace), closing Alberta Rider pushes Deer Creek to <strong>102.7% full</strong> by 2031 and leaves the west side 74 to 401 seats short by 2036.
            </p>
          </article>

          <article class="card">
            <span class="badge badge-warn">Cost After Busing</span>
            <h3 style="margin-top:8px;">Savings Disappear on Buses</h3>
            <p style="font-size:13.5px;margin:0;">
              After removing $374k/yr in classroom pay that follows kids, our bus model (~20.3 ongoing routes + 2-yr Durham/Bridgeport shuttles) costs $5.60M locally ($18.68M total)—leaving a net <strong>-$11.24M taxpayer loss</strong>.
            </p>
          </article>

          <article class="card card-featured">
            <span class="badge badge-ok">Better Choices</span>
            <h3 style="margin-top:8px;">Keep All 11 Schools Open</h3>
            <p style="font-size:13.5px;margin:0;">
              Moving homes strictly north of Beef Bend to Alberta Rider (~75 kids) plus Tualatin homes east of Hwy 99W to Tualatin ES (~118 kids) balances all three schools cleanly through 2036–37, skips costly Dual-Language-only hub busing, keeps 65.0% walking, and adds &lt;1 bus route.
            </p>
          </article>
        </div>
      </div>
    </section>

    <section class="band band-surface" id="sec-enrollment">
      <div class="container">
        <span class="eyebrow">Enrollment &amp; Forecasts</span>
        <h2 style="margin-bottom:8px;">Why Enrollment Dropped at Alberta Rider — and Which Forecast to Trust</h2>
        <p style="font-size:15px;">
          District elementary enrollment fell <strong>16.1%</strong> since 2019 (5,478 down to 4,338 in Nov. 2026), pointing to two clear facts behind the closure debate:
        </p>

        <div class="grid-2" style="margin-top:16px;">
          <article class="card">
            <span class="badge badge-info">Why It Shrank</span>
            <h3 style="margin-top:8px;">Alberta Rider Is Not Losing Families — or the Smallest School</h3>
            <ul style="padding-left:18px;font-size:13.5px;color:var(--ink-2);margin:8px 0 0;">
              <li style="margin-bottom:6px;"><strong>Boundary move, not families leaving:</strong> Opening Art Rutkin in 2023 shifted <strong>109 students</strong> out of Alberta Rider (<strong>49.8%</strong> of its drop since 2019).</li>
              <li style="margin-bottom:6px;"><strong>Students stay once enrolled:</strong> Continuing grades hold <strong>above 100%</strong> year to year, with <strong>92.5%</strong> neighborhood capture (above the 90.2% district average).</li>
              <li><strong>More kids than Mary Woodward (290 vs. 285):</strong> Alberta Rider serves <strong>5 more students</strong> than Woodward today. Woodward prints fuller (63% vs. 58%) only because closure rules lower Woodward’s capacity to 450 seats vs. 500 for Alberta Rider (both down 75 seats from their 525 and 575 main buildings in the 2024 plan).</li>
            </ul>
          </article>

          <article class="card card-danger">
            <span class="badge badge-err">Which Forecast Counts?</span>
            <h3 style="margin-top:8px;">The 3,953 Number Conflicts With FLO’s Own Published Report</h3>
            <ul style="padding-left:18px;font-size:13.5px;color:var(--ink-2);margin:8px 0 0;">
              <li style="margin-bottom:6px;"><strong>Two published models agree:</strong> FLO Analytics’ Dec. 2025 report projects <strong>4,276 students</strong> in 2028–29—very close to our <strong>4,223.4</strong> independent forecast.</li>
              <li style="margin-bottom:6px;"><strong>Unpublished 323-student drop:</strong> The Nov. 2026 closure report lowers 2028–29 down to <strong>3,953</strong> without releasing the underlying math.</li>
              <li><strong>Understated county births:</strong> A county birth chart early in the district’s closure report shows about <strong>300 fewer births per year</strong> than official Oregon health records—which leveled off near 6,000 births in 2024–25 instead of falling every year.</li>
            </ul>
          </article>
        </div>

        <p style="margin:14px 0 0;font-size:13.5px;font-weight:700;">
          <a href="forecast.html">Explore School Forecasts &rarr;</a>
        </p>
      </div>
    </section>

    <section class="band" id="sec-neighborhoods">
      <div class="container">
        <span class="eyebrow">Neighborhoods &amp; Approved Growth</span>
        <h2 style="margin-bottom:8px;">Two Different Neighborhoods Inside Alberta Rider — Plus 1,577 New Homes Next Door</h2>
        <p style="font-size:15px;">
          West-side averages mix retirement streets with growing family areas right next to major new home developments:
        </p>

        <div class="grid-2" style="margin-top:16px;">
          <article class="card">
            <span class="badge badge-info">Inside Alberta Rider</span>
            <h3 style="margin-top:8px;">Two Completely Different Areas Mixed Together</h3>
            <ul style="padding-left:18px;font-size:13.5px;color:var(--ink-2);margin:8px 0 0;">
              <li style="margin-bottom:6px;"><strong>King City 55+ retirement core:</strong> 707 retirement houses and 214 condos (~0 elementary kids) pull Alberta Rider’s zone-wide 65+ share up to <strong>47.2%</strong>.</li>
              <li><strong>Bull Mountain family homes:</strong> Right next door sit <strong>1,240 larger houses</strong> mostly built in the 1990s–2000s (~$760k median price), reselling at a normal <strong>19.8%</strong> 5-year pace as original families gradually age out.</li>
            </ul>
          </article>

          <article class="card card-danger">
            <span class="badge badge-err">Next Door at Deer Creek</span>
            <h3 style="margin-top:8px;">New Homes Fill Up Remaining West-Side Schools</h3>
            <ul style="padding-left:18px;font-size:13.5px;color:var(--ink-2);margin:8px 0 0;">
              <li style="margin-bottom:6px;"><strong>1,577 new homes already approved:</strong> Subtracting normal past homebuilding (9.5 homes/year) so nothing is counted twice, active Deer Creek subdivisions (1,186 underway at Kingston Terrace) push Deer Creek to <strong>93.3%</strong> on its own—and <strong>102.7% full by 2031–32</strong> if Alberta Rider closes.</li>
              <li><strong>Running out of space by 2036–37:</strong> Closing Alberta Rider leaves <strong>1,600 west-side seats</strong>, while growth reaches <strong>1,674 to 2,001 students</strong>—with roughly <strong>4,200 planned homes</strong> still unbuilt after 2036.</li>
            </ul>
          </article>
        </div>

        <p style="margin:14px 0 0;font-size:13.5px;font-weight:700;">
          <a href="map.html">Explore Neighborhood Maps &rarr;</a>
        </p>
      </div>
    </section>

    <section class="band band-surface" id="sec-walk-bus">
      <div class="container">
        <span class="eyebrow">Walk Zones, Busing Costs &amp; East-Side Ripple Effects</span>
        <h2 style="margin-bottom:8px;">Closing One Campus Removes 785 Walkers, Reshapes East-Side Schools &amp; Drains Tax Dollars</h2>
        <p style="font-size:15px;">
          To absorb closure across the district, the District’s plan redraws <strong>8 boundary zones</strong> across Tigard, King City, Metzger, and Tualatin. Those boundary shifts reshape daily life far beyond Alberta Rider—especially on east-side campuses and in the transportation budget.
        </p>

        <div class="grid-3" style="margin-top:16px;">
          <article class="card card-danger">
            <span class="badge badge-err">Lost 1-Mile Walk Zones</span>
            <h3 style="margin-top:8px;">785 More Kids Ride Longer Buses</h3>
            <ul style="padding-left:18px;font-size:13.5px;color:var(--ink-2);margin:8px 0 0;">
              <li style="margin-bottom:6px;"><strong>Walk access drops 66.1% &rarr; 47.8%:</strong> Across <strong>215 affected streets</strong>, 785 fewer elementary students live within a 1-mile walk.</li>
              <li><strong>Much longer rides:</strong> Average distance climbs from 0.92 to 1.54 miles—and Bull Mountain homes shifted from Alberta Rider to Art Rutkin nearly triple from 0.61 to 1.62 miles.</li>
            </ul>
          </article>

          <article class="card">
            <span class="badge badge-warn">Overlooked East-Side Effect</span>
            <h3 style="margin-top:8px;">Bridgeport &amp; Metzger Lose Walk-In English Zones</h3>
            <ul style="padding-left:18px;font-size:13.5px;color:var(--ink-2);margin:8px 0 0;">
              <li style="margin-bottom:6px;"><strong>Dual-Language-only switch:</strong> Sending Metzger’s English families to <strong>Charles F. Tigard</strong> and Bridgeport’s to <strong>Tualatin</strong> and <strong>Byrom</strong> takes walkable English access from <strong>2,439 homes</strong>.</li>
              <li><strong>Unpublished guesses:</strong> Relies on unreleased 88% and 90% Dual-Language retention figures starting in 2034–35.</li>
            </ul>
          </article>

          <article class="card card-danger">
            <span class="badge badge-err">Real Bus Math vs. Savings</span>
            <h3 style="margin-top:8px;">$18.68M Busing Wipes Out Taxpayer Savings</h3>
            <ul style="padding-left:18px;font-size:13.5px;color:var(--ink-2);margin:8px 0 0;">
              <li style="margin-bottom:6px;"><strong>True building savings (+$7.44M / 10 yrs):</strong> Removes $374,000/year in teacher pay that follows kids, leaving $720,975/year before buses.</li>
              <li><strong>Added busing erases gains:</strong> Our modeled ~20.3 ongoing routes ($5.21M local / $17.35M total) plus 2-year Durham &amp; Bridgeport shuttles ($0.40M local / $1.33M total) cut net local savings to +$1.84M and leave a net <strong>-$11.24M taxpayer loss</strong>.</li>
            </ul>
          </article>
        </div>

        <p style="margin:14px 0 0;font-size:13.5px;font-weight:700;">
          <a href="map.html#street-lookup">Look Up Your Street &rarr;</a>
        </p>
      </div>
    </section>

    <section class="band" id="sec-buildings">
      <div class="container">
        <span class="eyebrow">Building Health, Bond Promises &amp; Property Taxes</span>
        <h2 style="margin-bottom:8px;">Why Closing 2005 Alberta Rider Risks a $100M+ Replacement Bond</h2>
        <p style="font-size:15px;">
          Giving up a newer 2005 building only to need another school by 2036 puts every local taxpayer on the hook—even households without kids at home.
        </p>

        <div class="grid-3" style="margin:16px 0 18px;">
          <article class="card">
            <span class="badge badge-info">Building Health &amp; Promises</span>
            <h3 style="margin-top:8px;">Newer, Healthier Campus</h3>
            <ul style="padding-left:18px;font-size:13.5px;color:var(--ink-2);margin:8px 0 0;">
              <li style="margin-bottom:6px;"><strong>2005 vs. 1979:</strong> Alberta Rider (2005) is our healthiest pre-2019 elementary school (0 portables; 5/5 sound and air scores)—outscoring 47-year-old <strong>Mary Woodward</strong> (1979, 4 portables, $11.44M repair backlog).</li>
              <li><strong>No legal block:</strong> Expired 1994/2001 land rules and the 1925 historic log cabin do not block keeping Alberta Rider open, honoring May 2025’s <strong>$421.3M voter bond</strong> ($25M for Woodward; $5M for Alberta Rider).</li>
            </ul>
          </article>

          <article class="card card-danger">
            <span class="badge badge-err">Rebuilding Risk</span>
            <h3 style="margin-top:8px;">$100M+ Replacement Cost</h3>
            <ul style="padding-left:18px;font-size:13.5px;color:var(--ink-2);margin:8px 0 0;">
              <li style="margin-bottom:6px;"><strong>Takes ~7 years to replace:</strong> Based on Art Rutkin (~$38M–$41.6M construction; $50M all-in benchmark; see <a href="reports.html#replacement-evidence">replacement cost evidence</a>), replacing lost west-side seats by 2036 projects to <strong>$78.2M–$106.6M</strong>.</li>
              <li><strong>With bond interest:</strong> Borrowing that money brings the full taxpayer cost to roughly <strong>$115M–$145M+</strong>.</li>
            </ul>
          </article>

          <article class="card">
            <span class="badge badge-warn">Taxpayer Impact</span>
            <h3 style="margin-top:8px;">Why All Property Owners Care</h3>
            <ul style="padding-left:18px;font-size:13.5px;color:var(--ink-2);margin:8px 0 0;">
              <li style="margin-bottom:6px;"><strong>Big share of tax bills:</strong> School levies and bonds already make up roughly one-third to over 40% of a typical Tigard property tax bill.</li>
              <li><strong>Everyone pays:</strong> Even though 71.6% of district households have no kids under 18 at home, every homeowner and renter shares the -$11.24M bus loss and future replacement bonds.</li>
            </ul>
          </article>
        </div>

        <p style="margin:14px 0 0;font-size:13.5px;font-weight:700;">
          <a href="factcheck.html">Read Fact-Check Claims &rarr;</a>
          <span class="text-muted" style="margin:0 8px;">&middot;</span>
          <a href="action.html#faq">Read 18 Common Questions (FAQ) &rarr;</a>
          <span class="text-muted" style="margin:0 8px;">&middot;</span>
          <a href="reports.html#facility-evidence">View Building &amp; Bond Table &rarr;</a>
        </p>
      </div>
    </section>

    <section class="band band-surface" id="sec-scenarios">
      <div class="container">
        <span class="eyebrow">5 Core Scenarios Side by Side</span>
        <h2 style="margin-bottom:8px;">What Choices Did We Compare Before Reaching a Conclusion?</h2>
        <p style="font-size:15px;">
          Here are the <strong>5 main Board paths</strong> compared side by side. You can explore <strong>all 10 scenarios we tested</strong>—and test different homebuilding speeds or bus assumptions—in the <a href="options.html">Interactive Scenario Lab &rarr;</a>
        </p>

        <div class="table-wrap"><table id="home-all-options-table"></table></div>
        <div class="card-subtle" style="margin-top:12px;padding:12px 16px;">
          <strong style="display:block;font-size:13px;margin-bottom:6px;">What Years &amp; Columns Show:</strong>
          <ul style="padding-left:18px;margin:0;font-size:13px;color:var(--ink-2);">
            <li style="margin-bottom:4px;"><strong>Kids Moving (2028–29):</strong> Students switched to a new school when lines change (0 for Option 5A, which acts after checking 2028 data).</li>
            <li style="margin-bottom:4px;"><strong>School % Full &amp; Walk Access (2031–32):</strong> Projected building fullness and 1-mile walking share at expected homebuilding (<span class="text-err">red</span> = over 100% full).</li>
            <li style="margin-bottom:4px;"><strong>+Bus Routes:</strong> Extra ongoing bus routes needed (+swing = 2-year construction shuttles for Durham &amp; Bridgeport).</li>
            <li><strong>10-Yr Net (2027–2036):</strong> Local (30% share) vs. Total tax dollars (100%) after busing—excluding any $50M+ future replacement school.</li>
          </ul>
        </div>

        <div class="grid-2" style="margin-top:16px;align-items:stretch;">
          <div class="card" style="display:flex;flex-direction:column;justify-content:space-between;">
            <div>
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
                <span class="eyebrow" style="margin:0;">Interactive Boundary Preview</span>
                <div id="home-map-pills" style="display:flex;gap:6px;flex-wrap:wrap;">
                  <button type="button" class="pill-btn active" data-layer="option0">Option 0 (District Plan)</button>
                  <button type="button" class="pill-btn" data-layer="option1">Option 1 (Keep All 11)</button>
                  <button type="button" class="pill-btn" data-layer="current">Today's Lines</button>
                </div>
              </div>
              <p id="home-map-sub" class="text-muted" style="font-size:13px;margin:8px 0 0;">Closes Alberta Rider; redraws 8 neighborhood zones (1–8) and cuts 785 walk-zone seats.</p>
              <svg id="home-mini-map-svg" viewBox="0 0 760 520" role="img" aria-label="District boundary comparison map" style="width:100%;height:auto;display:block;border-radius:10px;border:1px solid var(--border);margin-top:10px;"></svg>
            </div>
            <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-top:10px;font-size:12px;">
              <div id="home-map-legend" class="text-muted" style="display:flex;gap:10px;flex-wrap:wrap;"></div>
              <a href="map.html" style="font-weight:700;white-space:nowrap;">Open Full Interactive Map &rarr;</a>
            </div>
          </div>

          <div class="card" style="display:flex;flex-direction:column;justify-content:space-between;">
            <div>
              <span class="eyebrow" style="margin:0;">Extra Bus Routes &amp; 1-Mile Walk Share</span>
              <h3 style="margin:6px 0 4px;">Bus Cost &amp; Walk Access Across All 5 Paths</h3>
              <p class="text-muted" style="font-size:13px;margin:0;">10-year taxpayer busing cost and 1-mile walk access side by side. Hover any row for local vs. state shares.</p>
              <svg id="home-bus-svg" viewBox="0 0 540 280" role="img" aria-label="Ten-year busing cost and 1-mile walk access chart" style="width:100%;height:auto;display:block;margin-top:10px;"></svg>
            </div>
            <p class="text-muted" style="font-size:12px;margin:10px 0 0;">
              Oregon reimburses ~70% of busing from the State School Fund and ~30% comes from TTSD's local operating budget—so <strong>taxpayers pay 100% of the total cost</strong>. <a href="options.html" style="font-weight:600;">Explore all 10 scenarios &rarr;</a>
            </p>
          </div>
        </div>
      </div>
    </section>

    <section class="band" id="sec-conclusion">
      <div class="container">
        <span class="eyebrow">Conclusion &amp; Recommendations</span>
        <h2 style="margin-bottom:8px;">Conclusion: Keep All 11 Schools Open</h2>
        <p style="font-size:15px;">
          Putting enrollment forecasts, Kingston Terrace housing, walk zones, building health, and these scenarios together points to one clear conclusion: <strong>closing Alberta Rider hurts neighborhood walkability, crowds Deer Creek, and costs taxpayers more money overall</strong>. Keeping all eleven schools open with small boundary updates balances schools without giving up a newer 2005 building.
        </p>

        <div class="grid-4" style="margin:16px 0 20px;">
          <article class="card card-featured">
            <span class="badge badge-ok">Recommendation #1 · Option 1</span>
            <h3 style="margin-top:8px;">North of Beef Bend + Tualatin E. of 99W</h3>
            <p style="font-size:13.5px;margin:0;">
              Moves strictly north of Beef Bend Rd to Alberta Rider (66%) and Tualatin homes east of 99W to Tualatin ES (76%), skipping Dual-Language-only conversions. Keeps SW 130th Ter &amp; Kingston Terrace in Deer Creek (57% in 2031; 76% in 2036–37 Base), holds <strong>65.0% walking</strong>, and adds &lt;1 bus route ($0.21M local / 10 yrs).
            </p>
          </article>

          <article class="card">
            <span class="badge badge-info">If Pausing · Option 5A</span>
            <h3 style="margin-top:8px;">Delay Vote &amp; Verify 2028 Data</h3>
            <p style="font-size:13.5px;margin:0;">
              Keep all schools open until the district releases the math behind its 3,953 forecast and real 2026–28 Kingston Terrace permits confirm growth—then apply Option 1 lines instead of closing.
            </p>
          </article>

          <article class="card">
            <span class="badge badge-info">If Swing Space Needed · Option 2</span>
            <h3 style="margin-top:8px;">2-Yr Construction Swing + Reopen</h3>
            <p style="font-size:13.5px;margin:0;">
              If TTSD needs Alberta Rider temporarily to house Durham and Bridgeport during construction (saving $2.5M in portables), keep ownership of the 2005 building and reopen it in 2030–31.
            </p>
          </article>

          <article class="card card-danger">
            <span class="badge badge-err">Why Reject Option 0</span>
            <h3 style="margin-top:8px;">District Plan Fails Stress Tests</h3>
            <p style="font-size:13.5px;margin:0;">
              Crowds Deer Creek to <strong>102.7%</strong> by 2031, cuts 785 kids from walk zones (47.8%), adds ~20.3 modeled ongoing bus routes + 2-yr shuttles ($5.60M local / $18.68M total), and triggers a net <strong>-$11.24M taxpayer loss</strong>.
            </p>
          </article>
        </div>

        <p style="margin:14px 0 0;font-size:13.5px;font-weight:700;">
          <a href="options.html">Open Interactive Scenario Lab &rarr;</a>
          <span class="text-muted" style="margin:0 8px;">&middot;</span>
          <a href="action.html#questions-before-voting">Read 5 Questions Before Voting &amp; 18 FAQs &rarr;</a>
        </p>
      </div>
    </section>"""
    return _page_shell("Board Overview — Full Report Summary", "index", body)


def _render_options_html() -> str:
    body = """    <section class="band-hero" style="padding:24px 0;">
      <div class="container">
        <span class="eyebrow">Interactive Scenario Lab</span>
        <h1>Test Scenarios, Homebuilding Speed &amp; Bus Costs</h1>
        <p class="standfirst">
          Test the <strong>5 main scenarios</strong> shown on Overview—plus all <strong>5 other options we tested</strong>—and adjust Kingston Terrace homebuilding speed, building capacity rules, or how bus costs are counted.
        </p>
      </div>
    </section>

    <section class="band band-surface" id="live-lab" style="padding:24px 0;">
      <div class="container">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:8px;">
          <div style="font-size:12px;font-weight:700;color:var(--muted);">5 MAIN SCENARIOS (SAME AS OVERVIEW):</div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
            <button type="button" class="try-btn" id="try-slow-kt">Slower Growth (-25%)</button>
            <button type="button" class="try-btn" id="try-lrfp">2024 Room Sizes (6,425)</button>
            <button type="button" class="btn btn-sm" id="sim-reset-btn">Reset</button>
          </div>
        </div>
        <div id="sim-preset-pills" style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px;"></div>

        <div class="card" style="margin-bottom:16px;">
          <div class="grid-4" style="align-items:end;">
            <div>
              <label for="sim-opt-select" style="display:block;font-size:11.5px;font-weight:700;color:var(--muted);margin-bottom:5px;">CHOOSE ANY SCENARIO (ALL 10)</label>
              <select id="sim-opt-select" style="width:100%;"></select>
            </div>
            <div>
              <div style="display:flex;justify-content:space-between;font-size:11.5px;font-weight:700;margin-bottom:4px;">
                <span class="text-muted">NEW HOME SPEED (KINGSTON TERR.)</span>
                <span id="sim-kt-label" class="text-blue tabular">100%</span>
              </div>
              <input id="sim-kt-slider" type="range" min="0" max="125" step="5" value="100" />
              <div style="font-size:11.5px;color:var(--muted);">0% = zero extra homes · 100% = expected pace</div>
            </div>
            <div>
              <div style="display:flex;justify-content:space-between;font-size:11.5px;font-weight:700;margin-bottom:4px;">
                <span class="text-muted">IF AR CLOSES: ART RUTKIN / DEER CREEK SPLIT</span>
                <span id="sim-split-label" class="text-blue tabular">34.4% / 65.6%</span>
              </div>
              <input id="sim-split-slider" type="range" min="25" max="65" step="0.5" value="34.4" />
              <div id="sim-split-note" style="font-size:11.5px;color:var(--muted);"></div>
            </div>
            <div>
              <div style="font-size:11.5px;font-weight:700;color:var(--muted);margin-bottom:5px;">BUILDING CAPACITY RULE</div>
              <div id="sim-cap-btns" style="display:flex;gap:6px;flex-wrap:wrap;"></div>
            </div>
          </div>

          <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-top:14px;padding-top:12px;border-top:1px solid var(--border-light);">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <span style="font-size:11.5px;font-weight:700;color:var(--muted);">HOW TO COUNT BUS COSTS:</span>
              <div id="sim-trans-btns" style="display:flex;gap:6px;flex-wrap:wrap;"></div>
            </div>
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <span style="font-size:11.5px;font-weight:700;color:var(--muted);">2036–37 BUILDING PACE:</span>
              <div id="sim-lr-btns" style="display:flex;gap:6px;"></div>
            </div>
          </div>
        </div>

        <div id="sim-verdict-banner" class="card" style="margin-bottom:16px;"></div>

        <div class="split-layout">
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:8px;">
              <div>
                <h2 style="margin:0;font-size:1.12rem;">How Full Each School Gets in 2031–32</h2>
                <div style="font-size:12px;color:var(--muted);">Green zone (70%–90%) is healthy · Orange (95%+) is tight · Red (100%+) overflows · Bold = West Side</div>
              </div>
              <div id="sim-dist-badge" style="font-size:13px;font-weight:700;"></div>
            </div>
            <svg id="sim-bars-svg" viewBox="0 0 680 390" style="width:100%;height:auto;display:block;"></svg>
          </div>
          <div style="display:flex;flex-direction:column;gap:14px;">
            <div id="sim-walk-card" class="card"></div>
            <div id="sim-finance-card" class="card"></div>
            <div id="sim-split-card" class="card"></div>
          </div>
        </div>
      </div>
    </section>

    <section class="band" id="scorecard">
      <div class="container">
        <div style="display:flex;justify-content:space-between;align-items:flex-end;gap:14px;flex-wrap:wrap;margin-bottom:14px;">
          <div>
            <span class="eyebrow">5 Main Scenarios (Same as Overview)</span>
            <h2 style="margin-bottom:4px;">Main Scenario Scorecard (Click Any Row to Test)</h2>
            <p style="margin:0;font-size:13.5px;">These are the same five Board paths summarized on Overview. Costs follow whichever bus setting you picked above.</p>
          </div>
          <div id="sim-table-scen-btns" style="display:flex;gap:6px;flex-wrap:wrap;"></div>
        </div>
        <div class="table-wrap"><table id="sim-scorecard-table"></table></div>

        <div id="other-scenarios" style="margin-top:32px;">
          <span class="eyebrow">5 Other Options Evaluated</span>
          <h3 style="margin-bottom:4px;">Other Alternatives &amp; Stress Tests We Looked At</h3>
          <p class="text-muted" style="margin:0 0 12px;font-size:13.5px;">We also tested these five backup paths—every one either adds unnecessary busing, leaves Deer Creek crowded, or strands $25M in voter-approved Mary Woodward bond upgrades. Click any row to load it above.</p>
          <div class="table-wrap"><table id="sim-other-table"></table></div>
        </div>
      </div>
    </section>"""
    return _page_shell("Scenario Lab — Compare All Options", "options", body)


def _render_map_html() -> str:
    body = """    <section class="band-hero">
      <div class="container">
        <span class="eyebrow">Neighborhood Maps, Walk Zones &amp; Street Lookup · 2026–2031</span>
        <h1>How Closing Alberta Rider Redraws Neighborhoods, Walk Zones &amp; Bus Rides</h1>
        <p class="standfirst">
          Closing a neighborhood school redraws attendance lines across the whole district. The District’s plan shifts <strong>8 elementary neighborhoods</strong> in 2028–29, pushing hundreds of students out of 1-mile walk zones and onto longer bus rides.
        </p>

        <ul style="padding-left:20px;font-size:14.5px;color:var(--ink-2);margin:14px 0 20px;">
          <li style="margin-bottom:6px;"><strong>Walk zones shrink sharply:</strong> Closing Alberta Rider cuts 1-mile walking access from <strong>66.1% to 47.8%</strong>—moving <strong>785 more children</strong> onto buses across <strong>215 affected streets</strong>.</li>
          <li style="margin-bottom:6px;"><strong>Why averages mislead:</strong> Alberta Rider looks quieter on paper because <strong>King City’s 55+ retirement homes</strong> (~0 kids) are averaged together with <strong>1,240 family houses</strong> on Bull Mountain that are turning over to young families.</li>
          <li><strong>A calmer alternative:</strong> Keeping Alberta Rider open by moving homes strictly north of Beef Bend Rd to Alberta Rider and Tualatin homes east of Hwy 99W to Tualatin ES (<strong>Option 1</strong>) keeps <strong>65.0% of kids walking</strong> and leaves Kingston Terrace in Deer Creek.</li>
        </ul>

        <div class="grid-4">
          <article class="card card-danger">
            <span class="badge badge-err">Lost Walk Zones</span>
            <h3 style="margin-top:8px;">785 More Kids Need Buses</h3>
            <p style="font-size:13.5px;margin:0;">
              Under the District’s closure plan, the share of elementary students living within a 1-mile walk drops from <strong>66.1% to 47.8%</strong>—moving 785 more children onto buses and adding about 20 permanent bus routes.
            </p>
          </article>

          <article class="card card-danger">
            <span class="badge badge-warn">Longer Daily Trips</span>
            <h3 style="margin-top:8px;">Average Ride Jumps 67%</h3>
            <p style="font-size:13.5px;margin:0;">
              Instead of a <strong>0.92-mile</strong> average trip today, the typical ride climbs to <strong>1.54 miles</strong> under the closure plan—pushing 215 streets in Tigard, King City, Metzger, and Tualatin out of their 1-mile walk zone.
            </p>
          </article>

          <article class="card">
            <span class="badge badge-info">Inside Alberta Rider</span>
            <h3 style="margin-top:8px;">Two Different Zones Mixed</h3>
            <p style="font-size:13.5px;margin:0;">
              Alberta Rider looks smaller on paper only because King City’s 55+ retirement homes (~0 kids) are averaged together with Bull Mountain’s 1,240 larger family houses that are turning over to new families.
            </p>
          </article>

          <article class="card card-featured">
            <span class="badge badge-ok">Better Map Option</span>
            <h3 style="margin-top:8px;">Option 1 Keeps 65.0% Walking</h3>
            <p style="font-size:13.5px;margin:0;">
              Moving north of Beef Bend to Alberta Rider (~75 kids) and Tualatin homes east of Hwy 99W to Tualatin ES (~118 kids, 0 walk loss) keeps <strong>65.0% of kids walking</strong> (0.93-mile average trip), keeps SW 130th Ter &amp; Kingston Terrace in Deer Creek, and adds &lt;1 bus route.
            </p>
          </article>
        </div>
      </div>
    </section>

    <section class="band band-surface" id="interactive-map">
      <div class="container">
        <span class="eyebrow">Interactive District &amp; Neighborhood Map</span>
        <h2 style="margin-bottom:8px;">See Which Neighborhoods Move—and Who Loses Walk Zones</h2>

        <div class="card" style="margin-bottom:16px;">
          <p style="font-size:13.5px;color:var(--ink-2);margin:0 0 12px;padding-bottom:10px;border-bottom:1px solid var(--border-light);">
            <strong>How to read this map:</strong> Switch across the <strong>5 main scenarios</strong>. <strong>Do Nothing</strong> shows today’s 11 lines unchanged; <strong>Option 0</strong> highlights the 8 neighborhoods moved (numbered 1–8); <strong>Option 1</strong> (and <strong>Option 5A</strong> after verifying 2028 builds) shows <strong>Area A</strong> (blue, North of Beef Bend &rarr; AR) and <strong>Area B</strong> (teal, Tualatin East of 99W &rarr; Tualatin ES); <strong>Option 2</strong> shows the East Dual-Language shifts that remain after AR reopens. Small dots = schools; dashed circles = 1-mile walk zones.
          </p>
          <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:10px;">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <span style="font-size:11.5px;font-weight:700;color:var(--muted);">SCENARIO VIEW:</span>
              <div id="map-layer-pills" style="display:flex;gap:6px;flex-wrap:wrap;">
                <button type="button" class="pill-btn" data-layer="current">Do Nothing</button>
                <button type="button" class="pill-btn active" data-layer="option0">Option 0 - District Proposal</button>
                <button type="button" class="pill-btn" data-layer="option1">Option 1 - Recommendation</button>
                <button type="button" class="pill-btn" data-layer="option2">Option 2 - 2-Yr Construction Swing</button>
                <button type="button" class="pill-btn" data-layer="option5a">Option 5A - Pause &amp; Verify</button>
              </div>
            </div>
            <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;font-size:12.5px;">
              <label style="cursor:pointer;"><input type="checkbox" id="map-chk-pins" checked /> Show School Dots (11)</label>
              <label style="cursor:pointer;"><input type="checkbox" id="map-chk-walk" checked /> Show 1-Mile Walk Circles</label>
            </div>
          </div>
          <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
            <div id="map-metric-wrap" class="hidden" style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <label for="map-metric-select" style="font-size:11.5px;font-weight:700;color:var(--muted);">COMPARE NEIGHBORHOODS BY:</label>
              <select id="map-metric-select"></select>
            </div>
            <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
              <span style="font-size:11.5px;font-weight:700;color:var(--muted);">JUMP TO SCHOOL:</span>
              <button type="button" class="pill-btn active" data-quick-school="Alberta Rider">Alberta Rider</button>
              <button type="button" class="pill-btn" data-quick-school="Deer Creek">Deer Creek</button>
              <button type="button" class="pill-btn" data-quick-school="Art Rutkin">Art Rutkin</button>
              <button type="button" class="pill-btn" data-quick-school="Mary Woodward">Mary Woodward</button>
              <button type="button" class="pill-btn" data-quick-school="Metzger">Metzger</button>
              <button type="button" class="pill-btn" data-quick-school="Bridgeport">Bridgeport</button>
            </div>
          </div>
        </div>

        <div class="split-map">
          <div class="card" style="padding:14px;">
            <h3 id="map-view-title" style="margin:0 0 3px;font-size:1.05rem;"></h3>
            <p id="map-view-desc" class="text-muted" style="font-size:12.5px;margin:0 0 10px;"></p>
            <svg id="map-svg" viewBox="0 0 760 520" style="width:100%;height:auto;display:block;border-radius:8px;"></svg>
          </div>
          <div style="display:flex;flex-direction:column;gap:14px;">
            <div id="map-school-profile" class="card"></div>
            <div id="map-shift-card" class="card"></div>
          </div>
        </div>
      </div>
    </section>

    <section class="band" id="ar-paradox">
      <div class="container">
        <span class="eyebrow">What District Averages Hide</span>
        <h2 style="margin-bottom:8px;">Why Alberta Rider Looks Quieter on Paper: Two Neighborhoods Mixed Together</h2>
        <p style="font-size:15px;margin-bottom:16px;">
          If you only look at districtwide averages, Alberta Rider’s attendance zone appears older with fewer elementary children. That is an optical illusion created by averaging <strong>King City’s 55+ retirement communities</strong> together with <strong>Bull Mountain’s family neighborhoods</strong> right next door.
        </p>
        <div id="map-submarket-card" class="grid-2"></div>
      </div>
    </section>

    <section class="band band-surface" id="street-lookup">
      <div class="container">
        <span class="eyebrow">Street-by-Street Walk &amp; Bus Check</span>
        <h2 style="margin-bottom:6px;">Look Up Your Street &amp; Walk Zone (1,696 Streets)</h2>
        <p id="map-street-count" class="text-muted" style="margin:0 0 12px;font-size:13.5px;"></p>

        <div class="card" style="margin-bottom:14px;">
          <p style="font-size:13.5px;color:var(--ink-2);margin:0 0 12px;padding-bottom:10px;border-bottom:1px solid var(--border-light);">
            <strong>How to use this lookup:</strong> Type your street name or city below (no personal names or home addresses are used—only street-level public parcel records), or click one of the quick filters to see the <strong>215 streets losing their 1-mile walk zone</strong>. <strong>Click any street row</strong> below to see a side-by-side comparison and drop a red pin on the map above.
          </p>
          <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;">
            <input id="map-street-search" type="search" placeholder="Type street or city (e.g. Gaarde, Royalty, Kingston, or King City)..." style="min-width:280px;flex:1;" />
            <div id="map-street-filter-pills" style="display:flex;gap:6px;flex-wrap:wrap;">
              <button type="button" class="pill-btn active" data-sf="all">All 1,696 Streets</button>
              <button type="button" class="pill-btn" data-sf="loses_walk">Loses 1-Mi Walk (215 Streets)</button>
              <button type="button" class="pill-btn" data-sf="shift_1">Metzger &rarr; Charles F. Tigard</button>
              <button type="button" class="pill-btn" data-sf="shift_3">Alberta Rider &rarr; Art Rutkin</button>
              <button type="button" class="pill-btn" data-sf="shift_4">Alberta Rider &rarr; Deer Creek</button>
              <button type="button" class="pill-btn" data-sf="shift_7_8">Bridgeport Splits</button>
              <button type="button" class="pill-btn" data-sf="opt1_changed">Changes Under Option 1</button>
            </div>
          </div>
        </div>

        <div id="map-street-selected-card" class="card card-featured hidden" style="margin-bottom:14px;"></div>
        <div class="table-wrap"><table id="map-street-table"></table></div>

        <p class="no-print" style="margin:18px 0 0;font-size:13.5px;font-weight:700;">
          <a href="reports/v4_boundaries_and_transportation.html">Full Boundaries &amp; Busing Report &rarr;</a>
          <span class="text-muted" style="margin:0 8px;">&middot;</span>
          <a href="reports/v2_housing_gis_report.html">Full Housing &amp; Map Report &rarr;</a>
          <span class="text-muted" style="margin:0 8px;">&middot;</span>
          <a href="options.html">Compare Scenarios &rarr;</a>
        </p>
      </div>
    </section>"""
    return _page_shell("Interactive Map & Street Lookup", "map", body)


def _render_forecast_html() -> str:
    body = """    <section class="band-hero">
      <div class="container">
        <span class="eyebrow">Independent Enrollment Forecast · 2015–2037 · Walkthrough &amp; Comparison</span>
        <h1>How We Forecast Student Enrollment — And How It Compares to FLO Analytics</h1>
        <p class="standfirst">
          The school district’s recommendation to permanently close Alberta Rider depends heavily on how many elementary students will fill classrooms over the next ten years. Before an irreversible early 2027 vote, families and Board members deserve a clear look at where the numbers come from, why our model largely agrees with FLO Analytics’ December 2025 report, and why the district’s unpublished November 2026 forecast drops so much lower.
        </p>

        <ul style="padding-left:20px;font-size:14.5px;color:var(--ink-2);margin:14px 0 20px;">
          <li style="margin-bottom:6px;"><strong>Why forecasts matter:</strong> Guessing too low closes a needed campus, crowds schools left open, or later forces <strong>$78M–$107M+</strong> in construction (<strong>$115M–$145M+</strong> with bond interest) to build a new school.</li>
          <li style="margin-bottom:6px;"><strong>Where FLO Dec. 2025 agrees:</strong> Both our forecast (<strong>4,223</strong>) and FLO Analytics’ published Dec. 2025 report (<strong>4,276</strong>) stabilize around ~4,220–4,280 students in 2028–29, with strong growth at Deer Creek.</li>
          <li><strong>Why 3,953 stands out:</strong> Only the district’s unpublished Nov. 2026 update drops to <strong>3,953 students</strong>—without sharing the math or housing numbers behind it.</li>
        </ul>

        <div class="grid-4">
          <article class="card">
            <span class="badge badge-info">Track Record</span>
            <h3 style="margin-top:8px;">40.7% Smaller Past Error</h3>
            <p style="font-size:13.5px;margin:0;">
              Using only data available when past consultant reports came out (2015–2025), we checked 40 real district forecasts against actual attendance. Consultants guessed too high all 40 times (off by 507 kids on average vs. 301 for our model).
            </p>
          </article>

          <article class="card card-featured">
            <span class="badge badge-ok">Matches FLO Dec. 2025</span>
            <h3 style="margin-top:8px;">4,223 vs. 4,276 in 2028–29</h3>
            <p style="font-size:13.5px;margin:0;">
              Our housing-adjusted forecast (4,223) closely matches FLO Analytics’ Dec. 2025 Middle forecast (4,276), and both see Deer Creek growing past 450 students by 2030–31.
            </p>
          </article>

          <article class="card card-danger">
            <span class="badge badge-err">Unpublished Closure Gap</span>
            <h3 style="margin-top:8px;">323 Students Below FLO</h3>
            <p style="font-size:13.5px;margin:0;">
              The Nov. 2026 closure report predicts just 3,953 elementary students in 2028–29—that is 270 below our model, 323 below FLO Middle, and 215 below FLO Low.
            </p>
          </article>

          <article class="card">
            <span class="badge badge-warn">Double-Check on Homes</span>
            <h3 style="margin-top:8px;">+177 Net Kids in Deer Creek</h3>
            <p style="font-size:13.5px;margin:0;">
              After subtracting normal 2016–25 homebuilding first so nothing is counted twice, 1,577 active new homes near Deer Creek add nearly 177 extra elementary kids by 2031.
            </p>
          </article>
        </div>
      </div>
    </section>

    <section class="band band-surface" id="methodology">
      <div class="container">
        <span class="eyebrow">How the Forecast Is Built</span>
        <h2>Five Simple Steps From Official Counts to Future Classrooms</h2>
        <p style="font-size:15px;">
          Every future year combines current students, county births, and approved new homes—checked against real history first.
        </p>
        <div id="fc-method-steps" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(215px,1fr));gap:14px;margin:16px 0 0;"></div>
      </div>
    </section>

    <section class="band" id="interactive-forecast">
      <div class="container">
        <span class="eyebrow">Interactive School-by-School Data</span>
        <h2>Walk Through the Numbers for Any Elementary School</h2>
        <p style="font-size:15px;">
          Pick the whole district or any individual school below to compare real past enrollment alongside our forecast and FLO Analytics’ December 2025 forecast.
        </p>

        <div class="card" style="margin-bottom:16px;">
          <p style="font-size:13.5px;color:var(--ink-2);margin:0 0 12px;padding-bottom:10px;border-bottom:1px solid var(--border-light);">
            <strong>How to read these charts:</strong> On the <strong>left chart</strong>, black is actual history + Nov. 2026 starting count, blue is our forecast with new homes, yellow dotted is FLO Dec. 2025, and the red dot (district view) is the closure report’s 3,953 mark. On the <strong>right chart</strong>, colored bars show why the count shifts by 2031–32 (red/orange = smaller early grades &amp; birth rates, teal = existing home move-ins, green = new home builds).
          </p>
          <div style="display:flex;justify-content:space-between;align-items:center;gap:14px;flex-wrap:wrap;">
            <div>
              <label for="ev-entity-select" style="font-size:12px;font-weight:700;color:var(--muted);margin-right:8px;">CHOOSE DISTRICT OR SCHOOL:</label>
              <select id="ev-entity-select"></select>
            </div>
            <div style="display:flex;gap:14px;flex-wrap:wrap;font-size:13px;">
              <label style="cursor:pointer;"><input type="checkbox" id="ev-chk-pi" checked /> 50% / 80% Likely Range</label>
              <label style="cursor:pointer;"><input type="checkbox" id="ev-chk-v1" checked /> Without New Homes</label>
              <label style="cursor:pointer;"><input type="checkbox" id="ev-chk-flo" checked /> FLO Analytics (Dec. 2025)</label>
              <label id="ev-chk-closure-wrap" style="cursor:pointer;"><input type="checkbox" id="ev-chk-closure" checked /> Closure Report (3,953)</label>
              <label style="cursor:pointer;"><input type="checkbox" id="ev-chk-vint" /> 11 Past Consultant Forecasts</label>
            </div>
          </div>
        </div>

        <div class="split-layout">
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:8px;">
              <h3 id="ev-chart-title" style="margin:0;font-size:1.08rem;"></h3>
              <span id="ev-flo-badge" class="badge badge-warn"></span>
            </div>
            <div id="ev-traj-legend" style="display:flex;gap:14px;flex-wrap:wrap;font-size:12px;margin-bottom:8px;color:var(--ink);"></div>
            <svg id="ev-traj-svg" viewBox="0 0 740 340" style="width:100%;height:auto;display:block;"></svg>
          </div>
          <div class="card">
            <h3 style="margin:0 0 4px;font-size:1.08rem;">What Is Driving Change (2026 to 2031)</h3>
            <p id="ev-decomp-sub" class="text-muted" style="font-size:12.5px;margin-bottom:10px;">Why our forecast moves up or down between November 2026 and 2031–32.</p>
            <svg id="ev-decomp-svg" viewBox="0 0 430 200" style="width:100%;height:auto;display:block;"></svg>
          </div>
        </div>

        <div style="margin-top:18px;">
          <h3 id="ev-traj-kpis-title" style="margin-bottom:8px;font-size:1rem;">Quick Takeaways for This Chart</h3>
          <div id="ev-traj-kpis" class="grid-3"></div>
        </div>
      </div>
    </section>

    <section class="band band-surface" id="flo-comparison">
      <div class="container">
        <span class="eyebrow">Side-by-Side Comparison With FLO Analytics</span>
        <h2 style="margin-bottom:8px;">Our Forecast vs. FLO Analytics &amp; the Closure Report</h2>
        <p style="font-size:15px;margin-bottom:16px;">
          Between 2015 and 2025, 11 published consultant reports from Portland State University and FLO Analytics made 40 district forecasts looking 1 to 5 years ahead—and guessed too high in <strong>all 40 cases</strong> (off by 507 students on average). FLO’s December 2025 report fixed most of that error and lands close to our model—making the district’s unpublished November 2026 drop to <strong>3,953</strong> the outlier.
        </p>

        <div class="table-wrap" style="margin-bottom:22px;"><table id="fc-method-matrix"></table></div>

        <h3 style="margin-bottom:6px;">How Past FLO Reports Missed This Fall (2026–27)</h3>
        <p style="font-size:14px;margin-bottom:12px;">
          All four FLO Analytics reports since 2022–23 predicted more elementary students for Fall 2026 than the <strong>4,338</strong> who actually enrolled:
        </p>

        <div class="card" style="margin-bottom:20px;">
          <div id="fc-flo-track-cards" class="grid-4"></div>
        </div>

        <h3 style="margin-bottom:6px;">School-by-School Outlook (2028–2031)</h3>
        <p style="font-size:14px;margin-bottom:14px;">
          Starting from real Nov. 2026 enrollment (332 at Deer Creek vs. FLO’s 394 estimate), our model still puts <strong>Deer Creek at 478 students</strong> by 2030–31 alongside FLO Analytics’ <strong>457</strong>—confirming rapid growth right next door to Alberta Rider. <em>Click any row to view that school’s chart above.</em>
        </p>
        <div class="table-wrap"><table id="fc-flo-school-table"></table></div>
        <div style="margin-top:8px;text-align:right;" class="no-print">
          <button type="button" class="btn btn-sm" id="fc-flo-detail-btn">Show All 11 Columns (Incl. 2031–32 &amp; 2035–36)</button>
        </div>
      </div>
    </section>

    <section class="band" id="long-range-2036">
      <div class="container">
        <span class="eyebrow">Looking Further Ahead (2031–2037)</span>
        <h2 style="margin-bottom:14px;">Why Keeping Alberta Rider Matters as West-Side Subdivisions Finish</h2>

        <div class="grid-4" style="margin-bottom:18px;">
          <article class="card">
            <span class="badge badge-info">Seat Ceiling (Keep vs. Close)</span>
            <h3 style="margin-top:8px;">2,100 Seats Cut to 1,600</h3>
            <p style="font-size:13.5px;margin:0;">
              Closing Alberta Rider cuts west-side space across Art Rutkin, Deer Creek, and Woodward to 1,600 seats. Even the District’s closure report fills them to <strong>1,361 kids (85.1%)</strong> by 2036–37.
            </p>
          </article>

          <article class="card card-danger">
            <span class="badge badge-err">Expected Pace</span>
            <h3 style="margin-top:8px;">74 Over Capacity</h3>
            <p style="font-size:13.5px;margin:0;">
              West-side enrollment hits <strong>1,674 students</strong> in 2036–37—putting schools at <strong>104.6% full</strong> if closed vs. <strong>79.7% (426 open seats)</strong> if Alberta Rider stays open.
            </p>
          </article>

          <article class="card card-danger">
            <span class="badge badge-warn">Faster Homebuilding</span>
            <h3 style="margin-top:8px;">125.1% Full If Closed</h3>
            <p style="font-size:13.5px;margin:0;">
              Faster homebuilding pushes west-side enrollment to <strong>2,001 students</strong> in 2036–37—<strong>125.1% full</strong> (401 over capacity) if Alberta Rider closes vs. <strong>95.3% (99 open seats)</strong> if it stays open.
            </p>
          </article>

          <article class="card card-featured">
            <span class="badge badge-info">After 2036–37</span>
            <h3 style="margin-top:8px;">4,200 Homes Still Unbuilt</h3>
            <p style="font-size:13.5px;margin:0;">
              Roughly <strong>4,200 planned homes</strong> in River Terrace 2.0 and Kingston Terrace will still remain unbuilt after 2036—risking the need to build a brand-new school later.
            </p>
          </article>
        </div>

        <div class="card" style="margin-bottom:16px;">
          <p style="font-size:13.5px;color:var(--ink-2);margin:0 0 12px;padding-bottom:10px;border-bottom:1px solid var(--border-light);">
            <strong>How to read this chart:</strong> Watch the <strong>solid blue line</strong> against the dashed capacity lines—when it crosses the <strong>red 1,600 line</strong>, three schools cannot fit west-side kids if Alberta Rider closes. Click a pace below to compare (even <strong>Slower Homebuilding</strong> still reaches 1,521 students, or 95.1% full).
          </p>
          <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <span style="font-size:11.5px;font-weight:700;color:var(--muted);">HOMEBUILDING PACE:</span>
              <div id="fc-lr-pacing-btns" style="display:flex;gap:6px;flex-wrap:wrap;">
                <button type="button" class="pill-btn" data-lr="Low">Slower Homebuilding</button>
                <button type="button" class="pill-btn active" data-lr="Base">Expected Pace</button>
                <button type="button" class="pill-btn" data-lr="High">Faster Homebuilding</button>
              </div>
            </div>
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <span style="font-size:11.5px;font-weight:700;color:var(--muted);">SEAT LIMIT:</span>
              <div id="fc-lr-closure-btns" style="display:flex;gap:6px;flex-wrap:wrap;">
                <button type="button" class="pill-btn active" data-keep="1">Keep Alberta Rider (2,100 Seats)</button>
                <button type="button" class="pill-btn" data-keep="0">Close Alberta Rider (1,600 Seats)</button>
              </div>
            </div>
          </div>
        </div>

        <div class="split-layout">
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:8px;">
              <h3 id="fc-lr-chart-title" style="margin:0;font-size:1.05rem;"></h3>
              <span id="fc-lr-status-badge" class="badge"></span>
            </div>
            <div id="fc-lr-legend" style="display:flex;gap:14px;flex-wrap:wrap;font-size:12px;margin-bottom:8px;color:var(--ink);"></div>
            <svg id="fc-lr-svg" viewBox="0 0 720 270" style="width:100%;height:auto;display:block;"></svg>
          </div>
          <div>
            <h3 style="margin:0 0 4px;font-size:1.05rem;">West-Side Breakdown by School (2031–2037)</h3>
            <p class="text-muted" style="font-size:12.5px;margin:0 0 10px;">Updates with the selected pace. District Closure Report skips Alberta Rider because its plan closes it.</p>
            <div class="table-wrap"><table id="fc-lr-table"></table></div>
          </div>
        </div>

        <p class="no-print" style="margin:18px 0 0;font-size:13.5px;font-weight:700;">
          <a href="reports/v1_audit_and_baseline.html">Full Past-Accuracy Report &rarr;</a>
          <span class="text-muted" style="margin:0 8px;">&middot;</span>
          <a href="reports/v2_housing_gis_report.html">Full Housing &amp; Map Report &rarr;</a>
          <span class="text-muted" style="margin:0 8px;">&middot;</span>
          <a href="data/v1_backtest_comparison.csv" download>Download Accuracy CSV &rarr;</a>
          <span class="text-muted" style="margin:0 8px;">&middot;</span>
          <a href="reports.html">All Reports &amp; Data &rarr;</a>
        </p>
      </div>
    </section>"""
    return _page_shell("Enrollment Forecast & FLO Comparison (2015–2037)", "forecast", body)


def _render_factcheck_html() -> str:
    body = """    <section class="band-hero">
      <div class="container">
        <span class="eyebrow">Fact-Check &amp; Public Records · Early 2027 Vote</span>
        <h1>Checking What Matches Public Records — And What Was Never Released</h1>
        <p class="standfirst">
          Every fact-check below ties directly to a linked public source—the District’s 62-page Closure Report, Tigard City Council records, Oregon enrollment and birth files, county property and election records, or the parent petition. Claims without a public link were removed.
        </p>

        <ul style="padding-left:20px;font-size:14.5px;color:var(--ink-2);margin:14px 0 20px;">
          <li style="margin-bottom:6px;"><strong>Where numbers match:</strong> District elementary enrollment fell <strong>16.1%</strong> since 2019 (5,478 down to 4,338), resident births fell 9 straight years before ticking up to 891, and leaving lines alone leaves Alberta Rider ~half full.</li>
          <li style="margin-bottom:6px;"><strong>Where records disagree or are missing:</strong> Page 5’s county birth chart shows roughly 300 fewer births/year than audited state health records (2024–25), while the numbers behind <strong>3,953</strong> students, blended classes, and <strong>$2.5M</strong> swing savings were never published.</li>
          <li><strong>Before voting &amp; FAQs:</strong> Read our <a href="action.html#questions-before-voting"><strong>5 Questions TTSD Should Answer Before Voting</strong></a> and 18 Q&amp;As on <a href="action.html#faq"><strong>FAQ</strong></a>, or jump to <a href="#public-records"><strong>Public Records Used</strong></a> below.</li>
        </ul>

        <div id="fc-summary-cards" class="grid-4"></div>
      </div>
    </section>

    <section class="band band-surface" id="fact-checks">
      <div class="container">
        <div class="card" style="margin-bottom:14px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:10px;">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <span style="font-size:11.5px;font-weight:700;color:var(--muted);">FILTER BY RESULT:</span>
              <div id="fc-r-verdict-pills" style="display:flex;gap:6px;flex-wrap:wrap;"></div>
            </div>
            <input id="fc-r-search" type="search" placeholder="Search all 26 checks (e.g. 3,953, births, Woodward, crosswalk)..." style="min-width:260px;flex:1;" />
          </div>
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding-top:10px;border-top:1px solid var(--border-light);">
            <span style="font-size:11.5px;font-weight:700;color:var(--muted);">SOURCE:</span>
            <div id="fc-r-source-pills" style="display:flex;gap:6px;flex-wrap:wrap;"></div>
          </div>
        </div>
        <div id="fc-report-list" style="display:flex;flex-direction:column;gap:12px;"></div>
      </div>
    </section>

    <section class="band" id="public-records">
      <div class="container">
        <div style="display:flex;justify-content:space-between;align-items:flex-end;gap:12px;flex-wrap:wrap;margin-bottom:14px;">
          <div>
            <span class="eyebrow">Official Sources &amp; Links</span>
            <h2 style="margin-bottom:4px;">Public Records Used</h2>
            <p class="text-muted" style="margin:0;font-size:14px;">Direct links to every District PDF, Oregon agency dataset, city filing, and audit report cited across the site.</p>
          </div>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:14px;">
          <div id="fc-s-cat-pills" style="display:flex;gap:6px;flex-wrap:wrap;"></div>
          <input id="fc-s-search" type="search" placeholder="Search official reports, laws, or PDFs..." style="min-width:250px;" />
        </div>
        <div class="table-wrap"><table id="fc-sources-table"></table></div>

        <p class="no-print" style="margin:20px 0 0;font-size:13.5px;font-weight:700;">
          <a href="action.html#faq">Open 18 Questions &amp; Answers (FAQ) &rarr;</a>
          <span class="text-muted" style="margin:0 8px;">&middot;</span>
          <a href="options.html">Open Scenario Lab &rarr;</a>
          <span class="text-muted" style="margin:0 8px;">&middot;</span>
          <a href="reports.html#facility-evidence">View Building &amp; Bond Data Table &rarr;</a>
        </p>
      </div>
    </section>"""
    return _page_shell("Fact-Check & Public Records", "factcheck", body)


def _render_action_html() -> str:
    body = """    <section class="band-hero" style="padding:26px 0;">
      <div class="container">
        <span class="eyebrow">18 Board &amp; Community Questions (FAQ) · Early 2027 Vote</span>
        <h1>Questions the School Board &amp; Community Should Answer Before Voting</h1>
        <p class="standfirst">
          Clear, data-backed answers to 18 common questions from School Board members, parents, and taxpayers—covering school size, split classrooms, busing costs, Mary Woodward, neighborhood growth, property taxes, and home values.
        </p>

        <div class="card-subtle" id="questions-before-voting" style="margin:18px 0 0;padding:14px 18px;">
          <strong style="display:block;font-size:14px;margin-bottom:8px;">Even If Closure Is Considered: 5 Questions TTSD Should Answer Before Voting</strong>
          <ul style="padding-left:18px;margin:0;font-size:13.5px;color:var(--ink-2);">
            <li style="margin-bottom:5px;"><strong>Publish the 3,953 forecast &amp; fix page 5 births:</strong> Release the unpublished math behind dropping 2028–29 enrollment from FLO’s 4,276 to 3,953—and explain why page 5 shows ~300 fewer county births per year than Oregon health records.</li>
            <li style="margin-bottom:5px;"><strong>Show how Deer Creek handles 1,577 approved homes:</strong> Explain why closing Alberta Rider won’t push Deer Creek past 100% capacity or require portables as Kingston Terrace builds out through 2036.</li>
            <li style="margin-bottom:5px;"><strong>Count full busing &amp; classroom staffing costs:</strong> Show true net savings after removing $374k/year in teacher pay that follows students and adding up to $18.68M ($5.60M local) in added bus routes and construction shuttles.</li>
            <li style="margin-bottom:5px;"><strong>Compare Option 1 side by side:</strong> Explain why smaller boundary updates keeping all 11 schools open—without Dual-Language-only conversions—were not tested before recommending a permanent closure.</li>
            <li><strong>Protect the 2005 building if used as swing space:</strong> Commit in writing to keep District ownership of Alberta Rider if used temporarily during Durham and Bridgeport construction, instead of selling a campus that would cost $100M+ to replace.</li>
          </ul>
          <p style="margin:8px 0 0;font-size:12.5px;color:var(--muted);">
            See the full record-by-record ledger on <a href="factcheck.html"><strong>Fact-Check &amp; Public Records</strong></a> or inspect the detailed staff data requests in <a href="reports/04_technical_questions_for_ttsd.html"><strong>Technical Questions for TTSD</strong></a>.
          </p>
        </div>
      </div>
    </section>

    <section class="band band-surface" id="faq">
      <div class="container">
        <div class="card" style="margin-bottom:14px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;">
            <input id="act-qa-search" type="search" placeholder="Search all 18 questions (e.g. taxes, property, busing, Woodward)..." style="min-width:260px;flex:1;" />
            <button type="button" class="btn btn-sm no-print" id="act-qa-toggle-all">Expand All</button>
          </div>
        </div>
        <div id="act-qa-list"></div>

        <p class="no-print" style="margin:20px 0 0;font-size:13.5px;font-weight:700;">
          <a href="factcheck.html">Read All 26 Fact-Checks &amp; Public Records &rarr;</a>
          <span class="text-muted" style="margin:0 8px;">&middot;</span>
          <a href="options.html">Open Scenario Lab &rarr;</a>
          <span class="text-muted" style="margin:0 8px;">&middot;</span>
          <a href="reports.html">Reports &amp; Data Downloads &rarr;</a>
        </p>
      </div>
    </section>"""
    return _page_shell("Questions for the School Board & Community (FAQ)", "action", body)


def _render_reports_html() -> str:
    body = """    <section class="band-hero" style="padding:24px 0;">
      <div class="container">
        <span class="eyebrow">Building &amp; Capital Evidence</span>
        <h1>Building Records, Replacement Cost &amp; Study Files</h1>
        <p class="standfirst">
          Side-by-side 2024 school building condition and future replacement-school cost math—with optional tabs below to open our public source registry, raw datasets, charts, and written study archive.
        </p>
      </div>
    </section>

    <section class="band band-surface" id="evidence-summary">
      <div class="container">
        <h2 id="facility-evidence" style="margin-bottom:6px;">School Facility &amp; Capital Comparison (2024 Official Records)</h2>
        <p style="font-size:13.5px;margin-bottom:12px;">Comparison of building age, repair need, repair backlog, learning-space scores, May 2025 bond funding, and walk-zone baselines across Alberta Rider, Mary Woodward, and Deer Creek.</p>
        <div class="table-wrap"><table id="home-facility-table"></table></div>

        <div id="replacement-evidence" style="margin-top:28px;">
          <h2 style="margin-bottom:6px;">What Replacing a Closed School by 2036 Would Cost</h2>
          <p style="font-size:14px;margin-bottom:12px;">
            Art Rutkin Elementary took nearly <strong>7 years</strong> from voter bond approval (Nov. 2016) to Fall 2023 opening on ~10 acres, costing roughly <strong>$38M–$41.6M</strong> in construction (about <strong>$50M all-in</strong>, matching peer local builds like Tamarack at $41.1M). Replacing lost west-side seats by 2036 projects to <strong>$78.2M–$106.6M</strong>—or <strong>$115M–$145M+</strong> including land and 20+ years of bond interest, requiring another voter bond around 2030–2032.
          </p>

          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Annual Escalation Assumption</th>
                  <th class="num">From $50M in 2023 (13 yrs to 2036)</th>
                  <th class="num">From $50M in 2026 (10 yrs to 2036)</th>
                  <th class="num">From $41M Construction-Only 2023 Base</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td><strong>3.5% / yr</strong> (Moderate long-run inflation)</td>
                  <td class="num"><strong>$78.2M</strong></td>
                  <td class="num">$70.5M</td>
                  <td class="num">$64.1M</td>
                </tr>
                <tr>
                  <td><strong>4.5% / yr</strong> (Mid-range Oregon school trend)</td>
                  <td class="num"><strong>$88.6M</strong></td>
                  <td class="num">$77.6M</td>
                  <td class="num">$72.7M</td>
                </tr>
                <tr>
                  <td><strong>6.0% / yr</strong> (Recent PNW escalation pace)</td>
                  <td class="num"><strong>$106.6M</strong></td>
                  <td class="num">$89.5M</td>
                  <td class="num">$87.5M</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </section>

    <section class="band" id="library">
      <div class="container">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:14px;">
          <div>
            <h2 style="margin-bottom:4px;">Study Archive &amp; Raw Files</h2>
            <p class="text-muted" style="margin:0;font-size:13.5px;">Select any category below to expand and download files (click again to close).</p>
          </div>
          <div id="ev-lib-pills" style="display:flex;gap:6px;flex-wrap:wrap;"></div>
        </div>

        <div id="ev-panel-provenance" class="hidden">
          <div id="provenance"></div>
          <div class="card" style="margin-bottom:14px;">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:10px;">
              <strong>103 Official Public Source Files (<code>data/manifest.json</code>)</strong>
              <span id="ev-manifest-badge" class="badge badge-ok"></span>
            </div>
            <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;">
              <div id="ev-manifest-cat-pills" style="display:flex;gap:6px;flex-wrap:wrap;"></div>
              <input id="ev-manifest-search" type="search" placeholder="Search 103 raw source files (e.g. RLIS, ODE, OHA, FLO)..." style="min-width:260px;flex:1;" />
            </div>
          </div>
          <div class="table-wrap"><table id="ev-manifest-table"></table></div>
        </div>

        <div id="ev-panel-datapack" class="hidden">
          <div id="datapack"></div>
          <p style="font-size:13.5px;margin-bottom:14px;">Processed CSV &amp; JSON datasets driving the enrollment forecast, backtest, policy scenarios, street lookup, and fact-check.</p>
          <div class="table-wrap"><table id="ev-datapack-table"></table></div>
        </div>

        <div id="ev-panel-figures" class="hidden">
          <div id="figures"></div>
          <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:14px;">
            <p style="margin:0;font-size:13.5px;">Click any figure to enlarge or download the high-resolution PNG.</p>
            <div id="ev-fig-pills" style="display:flex;gap:6px;flex-wrap:wrap;"></div>
          </div>
          <div id="ev-fig-grid" class="grid-3"></div>
        </div>

        <div id="ev-panel-reports" class="hidden">
          <div id="reports"></div>
          <p style="font-size:13.5px;margin-bottom:14px;">Earlier milestone write-ups and standalone handouts (historical reference; current numbers live in the tabs above).</p>
          <div class="table-wrap"><table id="ev-reports-table"></table></div>
        </div>
      </div>
    </section>"""
    return _page_shell("Building Evidence & Archive", "reports", body)


def _build_deploy_md() -> str:
    """Return static hosting & local preview guide for docs/DEPLOY.md."""
    return """# Deploying the TTSD K–5 Public Audit Website (`docs/`)

This `docs/` directory is a **100% static, zero-CDN website** (no external CSS/JS/font requests, no build step required). Every map, simulator, street lookup, figure, report, and CSV/JSON dataset works identically over `https://` static hosts and offline `file://` browsers.

## 1. Local Preview

- **Direct Offline File Access (`file://`):** Open `docs/index.html` directly in Chrome, Firefox, or Safari.
- **Local Static HTTP Server:**
  ```bash
  python3 -m http.server 8000 --directory docs
  ```
  Then open [http://localhost:8000/](http://localhost:8000/).
- **1-File Email / Offline Sharing:** Send `docs/workbench.html` as a single self-contained HTML attachment containing the 5-tab interactive dashboard.

## 2. GitHub Pages

1. Commit and push the repository (including `docs/` and `docs/.nojekyll`) to GitHub.
2. Open **Repository Settings → Pages**.
3. Under **Build and deployment**, set **Source** to **Deploy from a branch**.
4. Select your branch (e.g., `main`) and folder **`/docs`**, then click **Save**.
5. `docs/.nojekyll` ensures GitHub Pages serves `assets/`, `figures/`, `reports/`, and `data/` cleanly without Jekyll filtering.

## 3. Cloudflare Workers & Pages

- **Cloudflare Workers (Password-Protected via `wrangler.jsonc` & `worker/index.js`):**
  1. Copy `.dev.vars.example` to `.dev.vars`, set `SITE_PASSWORD`, and preview locally:
     ```bash
     cp .dev.vars.example .dev.vars
     wrangler dev
     ```
  2. Authenticate once, set the production `SITE_PASSWORD` secret, and deploy (`docs/.assetsignore` excludes `.nojekyll`, `DEPLOY.md`, and `.DS_Store`):
     ```bash
     wrangler login
     wrangler secret put SITE_PASSWORD
     wrangler deploy
     ```
  3. Visit `/__auth/logout` at any time to clear the session cookie and sign out.
- **Cloudflare Pages (Git Integration, unauthenticated static hosting):**
  1. Connect the repository in **Cloudflare Workers & Pages → Create → Pages**.
  2. Set **Build command** to *(blank / none)* and **Build output directory** to `docs`.
  3. Deploy — all assets are already pre-built in `docs/`.

## 4. Netlify

- **Git Deploy:** Set **Base directory** *(blank)*, **Build command** *(blank)*, and **Publish directory** to `docs`.
- **Drag-and-Drop:** Drag the `docs/` folder directly onto Netlify Drop.

## 5. Regenerating `docs/` After Data Updates

```bash
uv run python -m ttsd_forecast.pipeline_v5 --skip-fetch
uv run pytest tests/test_v5_website.py -v
```
"""


def sync_static_assets(
    *,
    raw_dir: Path = RAW_DIR,
    data_dir: Path = DATA_DIR,
    processed_dir: Path = PROCESSED_DIR,
    figures_dir: Path = FIGURES_DIR,
    reports_dir: Path = REPORTS_DIR,
    docs_dir: Path = DOCS_DIR,
    seed_docs_dir: Path = DOCS_DIR,
) -> dict[str, int]:
    """Copy 15 PNGs, 17 CSV/JSON files, workbench.html, .nojekyll, and DEPLOY.md into docs/."""
    _ = raw_dir
    fig_out = docs_dir / "figures"
    data_out = docs_dir / "data"
    fig_out.mkdir(parents=True, exist_ok=True)
    data_out.mkdir(parents=True, exist_ok=True)

    for item in FIGURE_CATALOG:
        src = figures_dir / item["filename"]
        dst = fig_out / item["filename"]
        if not src.exists():
            raise FileNotFoundError(f"Expected figure missing: {src}")
        if src.resolve() != dst.resolve():
            shutil.copy2(src, dst)

    for fname, source_kind, _, _ in DATA_PACK_SPECS:
        if source_kind == "manifest":
            src = data_dir / fname
        else:
            proc_src = processed_dir / fname
            src = proc_src if proc_src.exists() else (seed_docs_dir / "data" / fname)
        dst = data_out / fname
        if not src.exists():
            raise FileNotFoundError(f"Expected data pack file missing: {src}")
        if src.resolve() != dst.resolve():
            shutil.copy2(src, dst)

    workbench_src = reports_dir / "ttsd_interactive_dashboard.html"
    workbench_dst = docs_dir / "workbench.html"
    if not workbench_src.exists():
        raise FileNotFoundError(f"Expected dashboard missing: {workbench_src}")
    if workbench_src.resolve() != workbench_dst.resolve():
        shutil.copy2(workbench_src, workbench_dst)

    (docs_dir / ".nojekyll").write_text("", encoding="utf-8")
    (docs_dir / "DEPLOY.md").write_text(_build_deploy_md(), encoding="utf-8")

    return {"figures": len(FIGURE_CATALOG), "data_files": len(DATA_PACK_SPECS)}


def render_all_reports(
    *,
    reports_dir: Path = REPORTS_DIR,
    docs_dir: Path = DOCS_DIR,
) -> list[Path]:
    """Render all 9 Markdown audit reports to HTML (with sticky TOC & print) and copy raw .md."""
    rep_out = docs_dir / "reports"
    rep_out.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for item in REPORTS_CATALOG:
        src = reports_dir / item["src_rel"]
        if not src.exists():
            raise FileNotFoundError(f"Expected Markdown report missing: {src}")
        raw_name = Path(item["src_rel"]).name
        md_text = src.read_text(encoding="utf-8")
        (rep_out / raw_name).write_text(md_text, encoding="utf-8")
        html_path = rep_out / f"{Path(raw_name).stem}.html"
        html_path.write_text(
            render_markdown_to_report_html(md_text, item["title"], item["tag"], raw_name),
            encoding="utf-8",
        )
        written.append(html_path)
    return written


def write_website_pages(
    *,
    site_data: dict[str, Any],
    docs_dir: Path = DOCS_DIR,
) -> list[Path]:
    """Write assets/styles.css, assets/site.js, assets/site_data.js, and the 9 HTML pages."""
    assets_dir = docs_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    (assets_dir / "styles.css").write_text(_build_styles_css(), encoding="utf-8")
    (assets_dir / "site.js").write_text(_build_site_js(), encoding="utf-8")

    serialized = json.dumps(site_data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    (assets_dir / "site_data.js").write_text(f"window.TTSD_DATA = {serialized};\n", encoding="utf-8")

    (docs_dir / "overview2.html").unlink(missing_ok=True)
    pages: dict[str, str] = {
        "index.html": _render_index_html(),
        "overview_old.html": _render_overview_old_html(),
        "handover.html": _render_handover_html(),
        "options.html": _render_options_html(),
        "map.html": _render_map_html(),
        "forecast.html": _render_forecast_html(),
        "factcheck.html": _render_factcheck_html(),
        "action.html": _render_action_html(),
        "reports.html": _render_reports_html(),
    }
    written: list[Path] = []
    for fname, content in pages.items():
        p = docs_dir / fname
        p.write_text(content, encoding="utf-8")
        written.append(p)
    return written


def build_website(
    *,
    processed_dir: Path = PROCESSED_DIR,
    raw_dir: Path = RAW_DIR,
    data_dir: Path = DATA_DIR,
    figures_dir: Path = FIGURES_DIR,
    reports_dir: Path = REPORTS_DIR,
    docs_dir: Path = DOCS_DIR,
    seed_docs_dir: Path = DOCS_DIR,
) -> dict[str, Any]:
    """Build the complete zero-CDN Milestone 5 static public website under docs/."""
    t0 = time.perf_counter()
    docs_dir.mkdir(parents=True, exist_ok=True)

    site_data = build_site_payload(
        processed_dir=processed_dir,
        raw_dir=raw_dir,
        data_dir=data_dir,
        reports_dir=reports_dir,
        seed_docs_dir=seed_docs_dir,
    )
    sync_counts = sync_static_assets(
        raw_dir=raw_dir,
        data_dir=data_dir,
        processed_dir=processed_dir,
        figures_dir=figures_dir,
        reports_dir=reports_dir,
        docs_dir=docs_dir,
        seed_docs_dir=seed_docs_dir,
    )
    report_paths = render_all_reports(reports_dir=reports_dir, docs_dir=docs_dir)
    page_paths = write_website_pages(site_data=site_data, docs_dir=docs_dir)

    elapsed = time.perf_counter() - t0
    site_data_kb = round((docs_dir / "assets" / "site_data.js").stat().st_size / 1024.0, 1)
    logger.info(
        "Built static website in %s (%.2fs): %d pages + workbench, %d reports, %d figures, %d data files, site_data.js=%.1f KB",
        docs_dir,
        elapsed,
        len(page_paths),
        len(report_paths),
        sync_counts["figures"],
        sync_counts["data_files"],
        site_data_kb,
    )
    return {
        "docs_dir": docs_dir,
        "pages": [*page_paths, docs_dir / "workbench.html"],
        "reports": report_paths,
        "figures_count": sync_counts["figures"],
        "data_files_count": sync_counts["data_files"],
        "site_data_kb": site_data_kb,
        "n_streets": site_data["meta"]["n_streets"],
        "n_shifts": site_data["meta"]["n_shifts"],
        "n_manifest_files": site_data["meta"]["n_manifest_files"],
        "elapsed_seconds": elapsed,
    }


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    res = build_website()
    print(
        f"Website built in {res['docs_dir']} ({res['elapsed_seconds']:.2f}s) | "
        f"Pages: {len(res['pages'])} | Reports: {len(res['reports'])} | "
        f"Figures: {res['figures_count']} | Data Pack: {res['data_files_count']} | "
        f"site_data.js: {res['site_data_kb']} KB"
    )


if __name__ == "__main__":
    main()
