# TTSD K–5 Enrollment Forecast & Alberta Rider Closure Audit

Independent, reproducible K–5 enrollment audit, historical demographer accuracy evaluation, baseline & housing-adjusted forecasts (`2026–27` to `2031–32`), GIS/Census boundary analysis, Metro RLIS parcel turnover testing, and closure/capacity stress-test for **Tigard-Tualatin School District 23J (TTSD)** using exclusively public data sources.

> **Milestone 1 Report**: [`reports/v1_audit_and_baseline.md`](reports/v1_audit_and_baseline.md)  
> **Milestone 2 Report**: [`reports/v2_housing_gis_report.md`](reports/v2_housing_gis_report.md)  
> **Milestone 3 Board Executive Memo & Package**: [`reports/board_package/01_executive_briefing_memo.md`](reports/board_package/01_executive_briefing_memo.md)  
> **Milestone 3 Interactive Dashboard (Offline HTML)**: [`reports/ttsd_interactive_dashboard.html`](reports/ttsd_interactive_dashboard.html)  
> **Milestone 4 Report (Boundaries & Transportation)**: [`reports/v4_boundaries_and_transportation.md`](reports/v4_boundaries_and_transportation.md)  
> **Milestone 5 Public Static Website (Zero-CDN)**: [`docs/index.html`](docs/index.html) ([Deployment Guide](docs/DEPLOY.md))  
> **Nov. 19 Legal, Bond & Rhetoric Audit**: [`reports/nov19_legal_bond_rhetoric_analysis.md`](reports/nov19_legal_bond_rhetoric_analysis.md)  
> **Nov. 19 Board Meeting 1-Page Q&A**: [`reports/nov19_board_qa_one_pager.md`](reports/nov19_board_qa_one_pager.md)

---

## Quickstart & Reproduction

Pre-built reports (`reports/`), figures (`reports/figures/`), and the zero-CDN static website (`docs/`) are committed in the repository and ready to view immediately (`open docs/index.html` or `python3 -m http.server 8000 --directory docs`; see [`docs/DEPLOY.md`](docs/DEPLOY.md) for GitHub Pages deployment from `/docs`). Large raw public downloads (`data/raw/`) and regenerated intermediates (`data/processed/`) are gitignored, with full SHA-256 provenance tracked in [`data/manifest.json`](data/manifest.json).

To reproduce the pipelines locally, install Python `>=3.12,<3.15` and [`uv`](https://docs.astral.sh/uv/):

```bash
# 1. Install locked dependencies
uv sync

# 2. On a fresh clone, fetch the 103 public raw files first (network required);
#    once data/raw/ is populated locally, re-run offline with --skip-fetch
# uv run python -m ttsd_forecast.pipeline_v1
# uv run python -m ttsd_forecast.pipeline_v2

# Reproduce all Milestone 1 datasets, figures (01..06), and report offline from local raw files
uv run python -m ttsd_forecast.pipeline_v1 --skip-fetch

# 3. Reproduce all Milestone 2 GIS, Census, housing turnover/pipeline datasets, figures (07..11), and report offline
uv run python -m ttsd_forecast.pipeline_v2 --skip-fetch

# 4. Reproduce all Milestone 3 policy options (0-5), 2036 outlook, figures (12..13), board package & interactive dashboard
uv run python -m ttsd_forecast.pipeline_v3 --skip-fetch

# 5. Reproduce all Milestone 4 digitized 2028-29 boundaries, ORS 327.043 walk zones, ORS 327.013 busing, figures (14..15) & report
uv run python -m ttsd_forecast.pipeline_v4 --skip-fetch

# 6. Build the Milestone 5 zero-CDN static public website (docs/) from all v1-v4 outputs
uv run python -m ttsd_forecast.pipeline_v5 --skip-fetch

# 7. Run the complete verification suite
uv run pytest -v
```

### Individual Stage Entrypoints

* Milestone 1 figures (`01..06` in `reports/figures/`): `uv run python -m ttsd_forecast.report.figures`
* Milestone 1 report (`reports/v1_audit_and_baseline.md`): `uv run python -m ttsd_forecast.report.build_v1`
* Milestone 2 figures (`07..11` in `reports/figures/`): `uv run python -m ttsd_forecast.report.figures_v2`
* Milestone 2 report (`reports/v2_housing_gis_report.md`): `uv run python -m ttsd_forecast.report.build_v2`
* Milestone 3 policy options (`v3_*.parquet/json` in `data/processed/`): `uv run python -m ttsd_forecast.policy.options_v3`
* Milestone 3 figures (`12..13` in `reports/figures/`): `uv run python -m ttsd_forecast.report.figures_v3`
* Milestone 3 board package (`reports/board_package/01..04_*.md`): `uv run python -m ttsd_forecast.report.build_v3_board_package`
* Milestone 3 interactive dashboard (`reports/ttsd_interactive_dashboard.html`): `uv run python -m ttsd_forecast.report.dashboard_v3`
* Milestone 4 digitized proposed boundaries (`proposed_*` & `v4_street_lookup` in `data/processed/`): `uv run python -m ttsd_forecast.spatial.proposed_boundaries`
* Milestone 4 walk zones & transportation (`v4_transportation_*` in `data/processed/`): `uv run python -m ttsd_forecast.policy.transportation_v4`
* Milestone 4 figures (`14..15` in `reports/figures/`): `uv run python -m ttsd_forecast.report.figures_v4`
* Milestone 4 report (`reports/v4_boundaries_and_transportation.md`): `uv run python -m ttsd_forecast.report.build_v4`
* Milestone 5 static public website (`docs/index.html` + 7 pages + 9 HTML reports): `uv run python -m ttsd_forecast.report.build_website_v5`

---

## Repository Directory Layout

```text
alberta-rider/
├── .gitignore                        # Excludes .venv, caches, site-mockup/, data/raw/, and data/processed/
├── pyproject.toml                    # Package metadata, dependencies & pytest configuration
├── uv.lock                           # Locked dependency graph for uv sync
├── data/
│   ├── manifest.json                 # SHA-256, byte size, URL, & magic-byte registry (103 raw files)
│   ├── raw/                          # Untouched public source files (gitignored; fetched locally via pipeline_v1/v2)
│   └── processed/                    # Parquet + CSV/GeoJSON/JSON datasets (gitignored; generated by pipelines)
├── docs/                             # Milestone 5 zero-CDN static public website (GitHub Pages / Cloudflare / Netlify / file://)
│   ├── index.html, options.html, map.html, forecast.html, factcheck.html, action.html, reports.html, workbench.html
│   ├── DEPLOY.md & .nojekyll         # Static hosting guide & Jekyll bypass
│   ├── assets/                       # styles.css, site.js, site_data.js (window.TTSD_DATA)
│   ├── reports/                      # 9 rendered HTML audit reports (w/ TOC & print) + raw .md files
│   ├── figures/                      # All 15 300-DPI PNG figures (01..15)
│   └── data/                         # 17 downloadable public CSV & JSON evidence summaries
├── reports/
│   ├── v1_audit_and_baseline.md      # Milestone 1 audit, 5-layer scorecard & v1 stress-test report
│   ├── v2_housing_gis_report.md      # Milestone 2 GIS/ACS, RLIS turnover, pipeline yield & v2 stress-test report
│   ├── v4_boundaries_and_transportation.md # Milestone 4 digitized shifts, ORS 327.043 walk zones & ORS 327.013 busing report
│   ├── nov19_legal_bond_rhetoric_analysis.md # Nov. 19 legal, bond, crosswalk & public rhetoric audit
│   ├── nov19_board_qa_one_pager.md   # Nov. 19 board meeting 1-page summary & Q&A
│   ├── ttsd_interactive_dashboard.html # Milestone 3 self-contained 5-tab interactive HTML dashboard
│   ├── board_package/                # Milestone 3 board memo, 12-slide outline, Q&A scripts & 8 TTSD questions (01..04)
│   └── figures/                      # 15 publication-ready 300 dpi figures (01..06 v1; 07..11 v2; 12..13 v3; 14..15 v4)
├── src/ttsd_forecast/
│   ├── config.py                     # Canonical paths, 11 elementary schools, K–5 grade order
│   ├── pipeline_v1.py                # End-to-end Milestone 1 orchestrator (--skip-fetch supported)
│   ├── pipeline_v2.py                # End-to-end Milestone 2 orchestrator (--skip-fetch supported)
│   ├── pipeline_v3.py                # End-to-end Milestone 3 orchestrator (--skip-fetch supported)
│   ├── pipeline_v4.py                # End-to-end Milestone 4 orchestrator (--skip-fetch supported)
│   ├── pipeline_v5.py                # End-to-end Milestone 5 static website orchestrator (--skip-fetch supported)
│   ├── fetch/                        # Source downloaders & manifest store (ode, oha, psu, ttsd, census, gis_housing, run_all, run_v2)
│   ├── parse/                        # Parsers for ODE, OHA, PSU/FLO PDFs, Closure Report & 4-vintage FLO SGR/housing pipeline
│   ├── reconcile/                    # School normalization, ODE K–5 reconciliation & boundary super-zones
│   ├── spatial/                      # Georeferencing & parcel spatial joins (boundaries.py, proposed_boundaries.py, census_crosswalk.py, housing_turnover.py)
│   ├── audit/                        # Multi-vintage PSU/FLO accuracy backtest & 20-claim Closure fact-check
│   ├── model/                        # Strictly causal empirical-Bayes v1 model & non-double-counted v2 housing yield model
│   ├── capacity/                     # Status Quo, B1 Direct & B2 Cascade stress-tests (stress_test.py v1; stress_test_v2.py v2)
│   ├── policy/                       # Options 0-5 & 2036 engine (options_v3.py) + ORS 327.043/327.013 transport model (transportation_v4.py)
│   └── report/                       # Figures, reports, board package, dashboard & v5 website (figures.py/build_v1.py, figures_v2.py/build_v2.py, figures_v3.py/build_v3_board_package.py, dashboard_v3.py, figures_v4.py/build_v4.py, build_website_v5.py)
└── tests/                            # Automated manifest & v1-v5 parsing, spatial, model, policy, transport, dashboard, website & pipeline tests
```

---

## Milestone 1 (v1) Summary

* **Audited Data Foundation (`2009-10`–`2025-26`)**: All 17 Oregon Department of Education (ODE) Fall Membership workbooks reconcile exactly (`diff = 0.0`, `0` suppressed K–5 cells) across the 11 neighborhood elementary schools, MITCH Charter, Tigard-Tualatin Virtual Academy (`291` in `2021-22`), and Lifeworks Northwest. Oregon Health Authority (OHA) resident births (`2000–2025`) cover Oregon, Washington County, Clackamas County, and 7 TTSD-area ZIP codes. Preliminary Fall `2026-27` district-reported totals (`4,338` across 11 schools; `ClosureBoundaryReport11526.pdf` p. 8) are kept strictly tagged and separated from audited ODE data.
* **Historical Demographer Accuracy**: Across 11 unique PSU PRC (`2015-16..2021-22`) and FLO Analytics (`2022-23..2025-26`) forecast vintages (`40` audited District `h=1..5` observations), `40/40` errors were positive over-predictions (`+470.7` mean bias, `9.37%` WAPE, `4/25` inside Low–High bands). While FLO Analytics improved to `2.63%` audited WAPE (`n=6`), FLO's Dec 2025 `2026-27` forecast already missed Nov 2026 preliminary enrollment (`4,338`) by `+185` (`Middle`) and `+131` (`Low`).
* **Alberta Rider Diagnosis**: Of Alberta Rider's `-219` (`-40.78%`) audited decline from `2019-20` (`537`) to `2025-26` (`318`), **`109` (`49.77%`)** came directly from opening Art Rutkin (`2023-24`) and **`-110` (`50.23%`)** was constant-boundary organic decline matching the West-Side Super-Zone (`-17.90%`) and District (`-16.12%`). Grade progression ratios (`K4->15`) remained `> 1.0` both pre-split (`1.0307` ex-COVID) and post-split (`1.0050`), refuting chronic outflow and pointing instead to small incoming K classes (`38–50`) replacing large exiting Grade 5 classes (`72–77`).
* **Independent v1 Baseline (`gpr_empirical_bayes`)**: Cuts PSU/FLO head-to-head error by `44%` (`5.31%` vs. `9.44%` ex-COVID WAPE) and bias by `62%`, wins the live `2025-26 -> 2026-27` test (`4.15%` District WAPE), and achieves calibrated Leave-One-Origin-Out coverage (`49.1%` / `81.8%` District; `47.7%` / `78.1%` School). Under `prelim_2026_27_anchor`, District Neighborhood K–5 declines from `4,338` (`2026-27`) to **`4,071.2`** (`2031-32`, `80%` PI `[3,452.1, 4,428.6]`), with Alberta Rider reaching **`255.3`** (`51.1%` of `500` Closure capacity).
* **Closure Stress-Test & Tipping Points**: Under `Regime B1` (`Direct Reassignment` at implied `34.4%/65.6%`), Deer Creek reaches `91.6%` Base (`106.0%` `p90`, breaching `95%` at `+3.7%` upside / `70.3rd` percentile). Under `Regime B2` (`Full Cascade`), Deer Creek drops to `69.1%` while `>=85%` Base utilization shifts to Edward Byrom (`90.6%` Base / `105.0%` `p90`), Tualatin (`90.2%` / `103.5%`), Charles F. Tigard (`89.4%` peak / `103.9%`), and Mary Woodward (`84.6%` peak / `97.5%`), with vacated Alberta Rider hosting Durham (`78.4%` in `2028-29`) and Bridgeport (`50.1%` in `2029-30`) swing spaces.

---

## Milestone 2 (v2) Summary

* **2026-27 Boundary Georeferencing & 2024 ACS School Profiles**: Vector polygons from `TTSD_Official_2026_27_Elementary_Boundary_Map.pdf` georeference in `EPSG:2913` at **`59.90 m` RMSE** (`14` landmarks), contain **`11/11` NCES elementary schools**, and partition `metro_rlis_ttsd_district.geojson` (`64.408 sq km`) with zero gaps or overlaps—avoiding Census TIGER `4112240`'s `1.547 sq km` northwest omission containing Mary Woodward Elementary itself. Aggregating `2024` ACS 5-Year tables via `2020` DHC block weights (`Oregon = 4,237,256` verified) with analytical MOE propagation shows Alberta Rider ranks **`#1` in 65+ householders (`47.25%`)** and **`#11` in households with children `<18` (`18.39%`)**, while flagging `age 5-9` `CV > 30%` in Art Rutkin (`49.07%`) and Metzger (`30.41%`).
* **Metro RLIS Stock, Turnover & Bimodal Alberta Rider Discovery**: Spatial join of `31,375` TTSD primary taxlots + `360` multi-account records (`24,562` SFR + `2,319` MFR) refutes "frozen turnover" (`H2: refuted`: Alberta Rider ranks **`#1` of 11** in 5-year existing-home resale turnover at **`23.47%`**, and resale turnover correlates positively with 65+ share `ρ = +0.855, p = 0.0008`). Instead, Alberta Rider splits into **`King City 55+`** (`707` SFR at `$406k`, `29.84%` 5-yr resale + `214` condos at `38.79%`, generating `~0` K–5 students) and **`Bull Mountain`** (`1,240` SFR at `$760k`, `63.86%` built `1990-2009`, `19.84%` resale). Across TTSD (`n=10`), `% SFR built 1990-2009` is the strongest predictor of `2019-25` K decline (`r = -0.806, p = 0.0049`, `H4: supported`).
* **Empirical FLO Pipeline Audit & Non-Double-Counted v2 Forecast**: Across 4 FLO vintages (`2022-23..2025-26`), annual empirical absorption drops from `36.87%/yr` (`under_construction`) to `12.20%/yr` (`approved_permitted`), `0.71%/yr` (`pre_application`), and `0.00%/yr` (`long_range_concept`), while `2025-26` empirical K–5 SGRs span `0.03` (Market MF), `0.18` (Detached SF & Income-Restricted MF), and `0.36` (`2+BR` Income-Restricted). Subtracting each zone's `2016-2025` RLIS SFR baseline (`225.2/yr` districtwide) plus pre-Fall 2026 completions adds **`+211.6`** non-double-counted K–5 students in `v2_Base` (`2031-32` District **`4,282.9`**, `80%` PI `[3,631.6, 4,658.8]`; `Conservative` `4,260.8`; `Aggressive` `4,379.1`), concentrated in **Deer Creek (`+176.6`)** and **Art Rutkin (`+24.8`)** with **`0.0`** at Alberta Rider.
* **v2 Housing-Adjusted Capacity Stress-Test**: Alberta Rider remains **`51.1%`** utilized (`51.8%` `Aggressive`) in `2031-32` Status Quo, confirming housing pipeline buildout does not resolve its under-utilization. However, Kingston Terrace (`1,577` active units) transforms **Deer Creek** from `59.7%` (v1) to **`93.3%`** in `Regime A (Status Quo)` (`100.8%` `Aggressive`), **`125.2%`** in `Regime B1 (Direct 34/66)`, and **`102.7%`** in `Regime B2 (Full Cascade)` when west King City growth is spatially pinned to Deer Creek (`100%` breach at `55.4th` percentile), while Art Rutkin stays `<100%` (`84.8%` `v2_Base` / `91.8%` `Aggressive` in `B1/B2`).

---

## Milestone 3 (v3) Summary

* **Policy Options `0–5` Quantification (`options_v3.py`, Exact Headcount Conservation `max |diff| = 9.09e-13`)**: Evaluates 12 variants across **Options `0–5`** (`Status_Quo`, `0`, `1` [with `65%/75%/100%` KT sensitivity], `1b`, `2`, `3a`, `3b`, `4`, `5A`, `5B`) through `2031-32` on both `Closure Functional` (`5,850` / `5,350`) and `2024 LRFP` (`6,425` / `6,825`) capacities. Keeping Alberta Rider open via **`Option 1`** (`141.8` moves) balances West-Side schools at `65.1%–70.7%` (`v2_Base`), while **`Option 1b`** (`+ East TWI Relief`) and **`Option 2`** (`2-Yr Durham/Bridgeport Swing` capturing `$2.50M` bond savings + `2030-31` reopen at `384.3` -> `387.8` = `77.6%`) eliminate `>=95%` schools districtwide (`0` schools `>=95%`). Conversely, `Option 0 (TTSD B2)` drives Deer Creek to `102.7%` (`110.7%` `Aggressive`, `115.5%` `p90`), `Option 3a` pushes Art Rutkin to `91.2%` (`98.2%` `Aggressive`), `Option 3b` hits `102.9%` at Deer Creek even with 75 portables (`117.6%` permanent), and `Option 4 (Close Mary Woodward)` strands `$25.0M` of Measure 34-342 bond commitments (`-$18.51M` net) and splits `+2` feeders.
* **Extended `2032-33`–`2036-37` West-Side Outlook**: Modeling phased `River Terrace 2.0` (`3,000–4,500` units) and `Kingston Terrace` concept (`2,000–2,500` units) at empirical `2025-26` FLO SGRs (`0.1215–0.1450`) lifts West-Side 4-school K–5 by `2036-37` to **`1,521.4` (`Low`)**, **`1,674.0` (`Base`)**, and **`2,001.4` (`High`)** (vs. TTSD's unpublished p. 54 `1,361`). Closing Alberta Rider (`1,600` 3-school cap) produces a **`-74.0` seat deficit (`104.6%`)** in `Base` and **`-401.4` (`125.1%`)** in `High` before `4,200` remaining concept units (`~567` K–5) even complete post-2036, whereas retaining Alberta Rider (`2,100` cap) preserves `+426.0` (`79.7%`) headroom in `Base` and `+98.6` (`95.3%`) in `High`.
* **Split-Grade Risk & 10-Year Site+Bond Economics**: In `2031-32 v2_Base`, **`0` grades `<38` students** occur in *any* option (`Option 1b`/`2`: `200` single-grade sections at `21.41` avg class size with only `1` school over functional rooms vs. `Option 0`: `198` sections at `21.63` with `2` schools over rooms). Decomposing TTSD's `$1,094,975/yr` gross estimate separates `$374,000/yr` (`34.2%`) student-following ratio staffing from `$720,975/yr` true site+facility savings (offset in 2 swing host years), showing `Option 0`'s `+$7.44M` 10-yr ex-replacement net value comes at the cost of permanently disposing a `2005` building (`$50.0M+` replacement benchmark).
* **Board Communication Package & Interactive Dashboard**:
  * **Executive Briefing Memo**: [`reports/board_package/01_executive_briefing_memo.md`](reports/board_package/01_executive_briefing_memo.md)
  * **12-Slide Presentation Outline**: [`reports/board_package/02_presentation_deck_outline.md`](reports/board_package/02_presentation_deck_outline.md)
  * **Timed 3-Min & 1-Min Public Comment Scripts + 10-Q Rebuttal Guide**: [`reports/board_package/03_public_comment_and_qa_guide.md`](reports/board_package/03_public_comment_and_qa_guide.md)
  * **Constructive 8-Point Technical Audit Request for TTSD**: [`reports/board_package/04_technical_questions_for_ttsd.md`](reports/board_package/04_technical_questions_for_ttsd.md)
  * **Self-Contained 5-Tab Interactive HTML Dashboard**: [`reports/ttsd_interactive_dashboard.html`](reports/ttsd_interactive_dashboard.html) (plus figures `12..13` in `reports/figures/`)

---

## Milestone 4 (v4) Summary

* **Digitized `2028-29` Boundary Shifts (`proposed_boundaries.py`, `27.9–40.2 m` Affine RMSE)**: Programmatically extracted Maps A–G from `ClosureBoundaryReport11526.pdf`, georeferenced North (`40.16 m`), West (`27.87 m`), and Southeast (`36.67 m`) views against NCES school points and `2026-27` corners (`EPSG:2913`), and partitioned `100%` of TTSD into `8` elementary shifts (`#1–#4, #6–#9`; tracking `#5` Twality->Hazelbrook as non-elementary metadata). `proposed_boundaries_option0_2028_29.geojson` (`8` English-strand partitions + `2` TWI-only districtwide magnets) and `proposed_boundaries_option1_west_redraw.geojson` (`11` open partitions) conserve `64.408 sq km` with zero overlaps.
* **ORS 327.043 Walk-Zone Loss & `1,696`-Street Zero-PII Audit (`transportation_v4.py`)**: Joining `26,881` residential Metro RLIS parcels (`1.28x` Base road circuity; `1.20x–1.35x` sensitivity) across `10` policy options (`4,282.9` conserved K–5) shows `Option 0 (TTSD B2)` cuts `<=1.0 mi` walk-zone coverage from **`66.1%` (`0.92 mi`) to `47.8%` (`1.54 mi`, `-785.0` walk students)**. Shifts `#1` (`Metzger -> CFT`, `1,644` lots) and `#7/#8` (`Bridgeport -> Tualatin/Byrom`, `795` lots) strip `2,439` walk-zone lots of local English schools while `215` streets (`3,691` parcels) cross `>1.0 mi`. Conversely, `Option 1` & `Option 5A` preserve **`65.3%`** walk access (`0.93 mi`).
* **ORS 327.013 Busing Economics & Swing-Site Shuttles (`v4_boundaries_and_transportation.md`, Figures `14..15`)**: At `50` riders/route (`$95k/route-yr`), `Option 0` adds `15.70` corridor routes + `4.59` TWI hub shuttle routes (`20.29` total = `$1.93M/yr` Gross / `$578k/yr` Local at `30%` TTSD share) plus `14` swing shuttle route-years (`$1.33M` Gross / `$0.40M` Local for Durham `2.99 mi` & Bridgeport `4.59 mi`). Total `10`-yr busing (`$18.68M` Gross / `$5.60M` Local) consumes **`75%`** of `Option 0`'s pre-transport savings (`+$7.44M -> +$1.84M` Local; **`-$11.24M`** Gross Taxpayer), whereas `Option 1` needs just `0.73` routes (`$0.17M` Local / `$0.55M` Gross).

---

## Milestone 5 (v5) Website Summary

* **Zero-CDN Static Public Website (`build_website_v5.py`, `pipeline_v5.py`, `docs/`)**: Compiles all v1–v4 models, `8` interactive HTML pages (`index.html`, `options.html`, `map.html`, `forecast.html`, `factcheck.html`, `action.html`, `reports.html`, `workbench.html`), `9` rendered HTML reports (`docs/reports/*.html` w/ sticky TOC, print button & `.md` downloads, including the Nov. 19 legal/bond/crosswalk audit and Board Q&A one-pager), all `15` 300-DPI PNGs (`docs/figures/`), `17` CSV/JSON data pack files (`docs/data/`, including `v1_backtest_comparison.csv` & `psu_vintages.csv`), `.nojekyll`, and `DEPLOY.md` — operating identically under both `file://` and static web hosts (`GitHub Pages` / `Cloudflare Pages` / `Netlify`) with zero external CDNs.
* **Forecast Methodology & FLO Analytics Comparison (`docs/forecast.html`, `docs/index.html`)**: Combines the 5-chapter narrative homepage and inline term glossary with a full walkthrough of our 5-step Empirical Bayes GPR housing forecast and head-to-head `2015–2025` backtest comparison (`40.7%` lower District MAE, `300.9` vs. `507.1`) and 12-school trajectory audit against PSU/FLO Analytics.
* **Unified `760×520` Map, Street Lookup & Transport Cost Basis Simulator**: Projects `2026-27` zones, `Option 0` shifts `#1–#9`, `Option 1` West Redraw, NCES pins, `1.0-mi` (`51.8 px`) walk-zone rings, and `1,696` privacy-clean street centroids in a single `EPSG:2913` SVG frame (`docs/map.html`), alongside a live `Exclude Transport / Net Local 30% / Gross Taxpayer 100%` toggle in `docs/options.html`, timed `3:00`/`1:00` testimony studio + 12-slide preview in `docs/action.html`, and searchable `103`-file provenance in `docs/reports.html`.

---

## Verification Status

All processed datasets, figures, board documents, interactive dashboard modes, static website pages, and report tables are tested against automated checks covering raw manifest integrity, zero-diff ODE reconciliation, super-zone continuity, PSU subtotal fidelity, strict temporal causality, LOO uncertainty calibration, GIS/ACS boundary aggregation, RLIS parcel/hypothesis reproducibility, FLO pipeline realization, non-double-counted v2 forecast identity, exact headcount conservation across Options `0–5`, 2036 outlook & split-grade/finance outputs, digitized 2028-29 boundaries, ORS 327.043/327.013 walk-zone & busing models, offline & artifact-mode dashboard validation, zero-CDN HTML link crawling & PII/JS/JSON website verification (`tests/test_v5_website.py`), board package completeness, and pipeline generation (`uv run pytest -v`).
