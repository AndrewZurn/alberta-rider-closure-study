# Session Handoff — TTSD K–5 Enrollment Forecast & Alberta Rider Closure Audit

**Repository:** `git@github.com:AndrewZurn/alberta-rider-closure-study` (branch `main`, base commit `c1c3c18`)  
**Scope:** Independent, reproducible public-data audit of Tigard-Tualatin School District 23J (TTSD) elementary enrollment (`2009-10`–`2036-37`), demographer accuracy (PSU PRC / FLO Analytics / TTSD Nov. 2026), GIS boundaries & Census/RLIS housing dynamics, closure/policy options (`Options 0–5`), `ORS 327.043` walk-zone & `ORS 327.013` busing economics, static web publishing (`docs/`), and password-gated Cloudflare Worker hosting (`worker/index.js`).  
**Purpose of this file:** Commit `ALBERTA_RIDER_SESSION_HANDOFF.md` before switching computers, pull `main` on the new machine, and point a fresh session directly to `ALBERTA_RIDER_SESSION_HANDOFF.md` + `README.md` so work resumes without redoing completed pipelines or rediscovering constraints.

---

## 1. Where the Project Stands Right Now

All five analytical milestones (`v1`–`v5`), the Nov. 19 legal/bond/crosswalk follow-up reports, the unified zero-CDN static website ([`docs/index.html`](docs/index.html)), and the Cloudflare Worker password-protection layer (`c1c3c18`) are **complete, pushed to `origin/main`, and verified (`80/80` `pytest` tests passing)**.

### What Was Delivered Across Milestones

| Stage | Core Deliverable | Highlights Verified in Output Files |
| :--- | :--- | :--- |
| **Milestone 1 (`v1`)** | Audited ODE/OHA baseline, PSU/FLO vintage audit, 20-claim Closure fact-check, `gpr_empirical_bayes` forecast (`2026-27`–`2031-32`), `v1` stress-test, Figures `01–06`, [`reports/v1_audit_and_baseline.md`](reports/v1_audit_and_baseline.md) | `17` ODE workbooks reconcile with `0.0` diff (`5,478` in `2019-20` → `4,595` in `2025-26`; Nov. 2026 prelim `4,338` kept strictly separate). `49.77%` (`109` of `-219`) of Alberta Rider's `2019-25` drop came from carving out Art Rutkin in `2023-24`; post-split `K4->15` retention is `1.0050` (`92.5%` capture). Across `40` matched historical District observations (`11` PSU/FLO vintages), PSU/FLO over-predicted `40/40` times (`507.1` MAE / `+507.1` bias); `gpr_empirical_bayes` cuts District MAE by **`40.7%`** (`300.9`, `-43.9%` at `h=5`, `-43.7%` ex-COVID, `-22.7%` school-level) with calibrated LOO coverage (`49.1%` / `81.8%` District). |
| **Milestone 2 (`v2`)** | `2026-27` PDF boundary georeferencing (`59.90 m` RMSE), `2020` DHC / `2024` ACS school profiles, `31,375`-taxlot Metro RLIS turnover join, `4`-vintage FLO pipeline & SGR audit, non-double-counted `v2` yield forecast & stress-test, Figures `07–11`, [`reports/v2_housing_gis_report.md`](reports/v2_housing_gis_report.md) | Refutes "frozen turnover": Alberta Rider ranks `#1` of `11` in both `65+` householders (`47.25%`) and 5-year home resales (`23.47%`), driven by King City `55+` condos/SFR recycling alongside `1990-2009` Bull Mountain cohort aging (`r = -0.806`). Subtracting `2016-25` historical SFR completions (`225.2/yr` districtwide; `9.5/yr` Deer Creek) from active subdivisions adds `+211.6` excess K–5 (`4,282.9` District in `2031-32`), concentrated **`+176.6` at Deer Creek** (`1,577` active Kingston Terrace units) and `0.0` at Alberta Rider — pushing Deer Creek to **`102.7%`** under `Option 0 (TTSD B2)` (`100%` breach at `55.4th` percentile). |
| **Milestone 3 (`v3`)** | Options `0–5` solver (`10` primary variants, exact conservation `max \|diff\| = 9.09e-13`), `2032-37` RT 2.0 + KT outlook, split-grade & 10-yr finance tables, Figures `12–13`, 4-doc [`reports/board_package/`](reports/board_package/01_executive_briefing_memo.md), offline [`reports/ttsd_interactive_dashboard.html`](reports/ttsd_interactive_dashboard.html) | `Option 1` (`141.8` moves) and `Option 1b` (+ East TWI relief) keep all `11` schools open (`65%–84%` west-side, `0` schools `>=95%` under `Option 1b`) and protect the `2005` campus (`$50.0M+` replacement benchmark) ahead of a `-74` to `-401` west-side seat deficit by `2036-37`. `Option 2` captures `$2.50M` in `2028–30` Durham/Bridgeport swing portable savings then reopens AR in `2030-31` (`77.6%`, `+$2.05M` net ex-replacement). `Option 4` (Close 1979 Mary Woodward) strands `$25.0M` Measure 34-342 bond scope (`-$18.51M` net). `0` grades `<38` occur across all `11` schools in `2031-32`. |
| **Milestone 4 (`v4`)** | Digitized `2028-29` shifts (`#1–#9`, `27.9–40.2 m` RMSE), `26,881`-parcel `ORS 327.043` walk-zone & `ORS 327.013` busing economics (`1,696`-street zero-PII lookup), Figures `14–15`, [`reports/v4_boundaries_and_transportation.md`](reports/v4_boundaries_and_transportation.md) | `Option 0` cuts `<=1.0 mi` walk-zone coverage from `66.1%` (`0.92 mi`) to `47.8%` (`1.54 mi`, `-785.0` walk students; `2,439` Metzger & Bridgeport walk lots shifted to TWI-only magnets) and adds `20.29` permanent routes + `14` swing shuttle route-years (`$18.68M` gross / `$5.60M` 30% local over 10 years), shrinking `Option 0`'s net savings from `+$7.44M` to **`+$1.84M` local (`-$11.24M` gross taxpayer)**. `Option 1` retains `65.3%` walk coverage (`0.73` routes, `$0.17M` local). |
| **Nov. 19 Supplement** | [`reports/nov19_legal_bond_rhetoric_analysis.md`](reports/nov19_legal_bond_rhetoric_analysis.md), [`reports/nov19_board_qa_one_pager.md`](reports/nov19_board_qa_one_pager.md) | Public-record audit of AR deed/land-sale constraints (`Tax Lot 2S109AC02100`, NRHP `#08000554` Doriot-Rider Log House under `OAR 660-023-0200(8)`), Measure 34-342 (`$421.3M` / `$25M` Mary Woodward scope), Tigard Council `CIP 95089` Bull Mountain crosswalk context, and 9 Nov. 19 meeting claims. |
| **Milestone 5 (`v5`) & Hosting** | [`src/ttsd_forecast/report/build_website_v5.py`](src/ttsd_forecast/report/build_website_v5.py), [`src/ttsd_forecast/pipeline_v5.py`](src/ttsd_forecast/pipeline_v5.py), [`docs/`](docs/index.html), [`worker/index.js`](worker/index.js), [`wrangler.jsonc`](wrangler.jsonc) | Compiles the unified zero-CDN site into `docs/` (`8` HTML pages incl. [`docs/forecast.html`](docs/forecast.html) 5-step methodology & interactive FLO backtest/school comparison; `9` rendered HTML + raw `.md` reports; `15` PNG figures; `17` CSV/JSON datasets; `workbench.html`; `DEPLOY.md`; `.nojekyll`). Wrapped by [`worker/index.js`](worker/index.js) + [`wrangler.jsonc`](wrangler.jsonc) + [`docs/.assetsignore`](docs/.assetsignore) for password-protected Cloudflare Workers deployment (`/__auth/login`, `/__auth/logout`). |

---

## 2. Git Tracked vs. Ignored Files (Critical for Moving to a New Computer)

Check [`.gitignore`](.gitignore) before expecting tests or pipelines to run on a fresh clone:

### Committed in `main` (Available Immediately on `git clone` / `git pull`)
* `src/ttsd_forecast/` — All fetchers, parsers, reconcilers, spatial/housing joins, forecasting models, policy/transport engines, and figure/report/website builders
* `tests/` — Full `80`-test suite (`pytest`)
* `data/manifest.json` — SHA-256, byte-size, and public `https://` source URL registry for all `103` raw files (`355.7 MB` total)
* `docs/` — Pre-built zero-CDN static public website (`18 MB`: `8` HTML pages, `9` rendered reports + `.md`, `15` PNGs, `17` CSV/JSON data pack files, `assets/site_data.js`, `DEPLOY.md`, `.nojekyll`, `.assetsignore`)
* `reports/` — Pre-built Markdown audit reports, `15` 300-DPI PNG figures, board package (`01..04`), and standalone `ttsd_interactive_dashboard.html` (`12 MB`)
* `worker/index.js`, `wrangler.jsonc`, `.dev.vars.example` — Password-gated Cloudflare Worker wrapper for `./docs`
* `pyproject.toml`, `uv.lock`, `README.md`, `ALBERTA_RIDER_SESSION_HANDOFF.md`

### Gitignored (NOT in GitHub — Must Restore or Regenerate on New Machine)
* `data/raw/` (`~356 MB`, `103` public source files) — **Required** to run `pipeline_v1 --skip-fetch`, `pipeline_v2 --skip-fetch`, `pipeline_v4 --skip-fetch`, and some tests
* `data/processed/` (`~21 MB` parquet/CSV/GeoJSON/JSON tables) — **Required** to run `pipeline_v3..v5 --skip-fetch` and `uv run pytest -v`
* `.venv/` — Recreated with `uv sync`
* `.dev.vars` and `.wrangler/` — Local Cloudflare Worker secret (`SITE_PASSWORD`) & Wrangler state; recreate via `cp .dev.vars.example .dev.vars`
* `site-mockup/` (`11 MB`, present only on the original Mac) — Obsolete pre-Milestone-5 mockup whose content/design were merged into [`docs/`](docs/index.html); safe to delete (`rm -rf site-mockup`) once comfortable

---

## 3. Setup Checklist on the New Computer

### Prerequisites
* **Git**, **Python `>=3.12,<3.15`**, and **`uv`**
* **Node.js** (used by `tests/test_v5_website.py` for `node --check` JS syntax verification, and required if running `wrangler`)
* **Cloudflare `wrangler` CLI** (only needed if running `wrangler dev` / `wrangler deploy`)

### Option A — Rehydrate Everything Cleanly from Git + Public URLs (No File Transfer Needed)
All `103` raw entries in [`data/manifest.json`](data/manifest.json) have unauthenticated `https://` URLs (ODE, OHA, PSU PDXScholar, TTSD, US Census TIGER/DHC/2024 ACS, Metro RLIS, NCES; zero API keys required). *(Note: if any upstream agency URL changes after Nov. 2026, fall back to Option B or check `data/manifest.json`.)*

```bash
git clone git@github.com:AndrewZurn/alberta-rider-closure-study.git
cd alberta-rider-closure-study

# 1. Install locked Python environment (>=3.12,<3.15)
uv sync

# 2. Fetch the 103 public raw files & rebuild Milestones 1 and 2 from scratch
uv run python -m ttsd_forecast.pipeline_v1
uv run python -m ttsd_forecast.pipeline_v2

# 3. Rebuild Milestones 3, 4, and 5 (website docs/) offline from local data
uv run python -m ttsd_forecast.pipeline_v3 --skip-fetch
uv run python -m ttsd_forecast.pipeline_v4 --skip-fetch
uv run python -m ttsd_forecast.pipeline_v5 --skip-fetch

# 4. Run full 80-test verification suite
uv run pytest -v
```

### Option B — Exact Byte-for-Byte Snapshot Copy (Fastest & Immune to Upstream Link Rot)
If you want an exact copy of the Nov. 2026 raw downloads without hitting external servers:
1. Copy `data/raw/` (`356 MB`) and `data/processed/` (`21 MB`) from the old Mac (via AirDrop/tarball/rsync/external drive) into the new clone's `data/` directory. *(Optionally copy `.dev.vars` too for local `wrangler dev`.)*
2. Run:
   ```bash
   uv sync
   uv run pytest -v
   ```
3. To rebuild offline any time later, add `--skip-fetch` to all five stages (`pipeline_v1` through `pipeline_v5`).

---

## 4. Previewing & Deploying the Website

* **Pure static local preview (no password gate):**
  ```bash
  python3 -m http.server 8000 --directory docs
  ```
* **Password-protected Cloudflare Worker local preview & deploy:**
  ```bash
  cp .dev.vars.example .dev.vars   # edit SITE_PASSWORD locally
  wrangler dev                     # local preview with /__auth/login gate
  wrangler login                   # once on the new computer
  wrangler secret put SITE_PASSWORD
  wrangler deploy                  # serves ./docs via worker/index.js & wrangler.jsonc
  ```
  Notes on the Worker (`c1c3c18`):
  * [`worker/index.js`](worker/index.js) protects all routes behind an HMAC-SHA256 cookie (`site_auth`, 7-day TTL) signed from `SESSION_SECRET` (if set) or `SITE_PASSWORD`, using constant-time `SHA-256` comparison (`crypto.subtle.timingSafeEqual`). Login lives at `/__auth/login` and logout at `/__auth/logout`.
  * [`docs/.assetsignore`](docs/.assetsignore) prevents `.nojekyll`, `DEPLOY.md`, and `.DS_Store` from being uploaded as Cloudflare Worker assets.
  * Re-running `uv run python -m ttsd_forecast.pipeline_v5 --skip-fetch` updates `docs/` pages/reports/data cleanly while leaving `worker/index.js`, `wrangler.jsonc`, and `docs/.assetsignore` intact. Note: if you run `pipeline_v5 --skip-fetch`, double-check `git diff docs/DEPLOY.md` afterward to confirm [`src/ttsd_forecast/report/build_website_v5.py`](src/ttsd_forecast/report/build_website_v5.py) stays aligned with any manual `DEPLOY.md` edits.

---

## 5. Key Code Map

| Area | Files | Notes |
| :--- | :--- | :--- |
| **Config & Schools** | [`src/ttsd_forecast/config.py`](src/ttsd_forecast/config.py) | Canonical 11 elementary schools, K–5 grades, repo paths |
| **Fetchers & Manifest** | `src/ttsd_forecast/fetch/{ode,oha,psu,ttsd,census,gis_housing,manifest,run_all,run_v2}.py` | Public downloaders + SHA-256 registry (`data/manifest.json`) |
| **Parsers & Reconcile** | `src/ttsd_forecast/parse/{ode,oha,psu_pdfs,closure_report,housing_pipeline}.py`, `reconcile/{schools,art_rutkin}.py` | Zero-diff ODE totals, 11-vintage PSU/FLO extraction, Closure Report (`ClosureBoundaryReport11526.pdf`), Art Rutkin Super-Zone |
| **Audits & Causal Model** | `src/ttsd_forecast/audit/{vintage_backtest,closure_factcheck}.py`, `model/{cohort_v1,housing_yield_v2,backtest}.py` | Strictly causal (`Fall <= origin_year`) rolling backtest vs. PSU/FLO, 20-claim fact-check, non-double-counted `v2` housing yields |
| **Spatial & Policy Engines** | `src/ttsd_forecast/spatial/{boundaries,census_crosswalk,housing_turnover,proposed_boundaries}.py`, `capacity/{stress_test,stress_test_v2}.py`, `policy/{options_v3,transportation_v4}.py` | `59.90 m` georef, 2020 DHC / 2024 ACS weighted profiles, 31,375 RLIS parcels, digitized `2028-29` shifts (`#1–#9`), `Options 0–5` & `2036-37`, `ORS 327.043` walk zones & `ORS 327.013` busing |
| **Reports & Website** | `src/ttsd_forecast/report/{figures,figures_v2,figures_v3,figures_v4,build_v1,build_v2,build_v3_board_package,dashboard_v3,build_v4,build_website_v5}.py` | Figures `01–15`, Markdown reports, offline dashboard, and single-source-of-truth generator for `docs/` |
| **Worker Auth** | [`worker/index.js`](worker/index.js), [`wrangler.jsonc`](wrangler.jsonc), [`.dev.vars.example`](.dev.vars.example), [`docs/.assetsignore`](docs/.assetsignore) | Password gate for Cloudflare Workers hosting of `./docs` |
| **Verification Suite** | `tests/test_*.py` (`20` test files, `80` tests) | Covers manifest, ODE, PSU, causality/calibration, fact-check, spatial, turnover, `v2` yields, `Options 0–5`, `v4` shifts/transport, `v5` link/zero-CDN/zero-PII crawler |

---

## 6. Guardrails & Next Work Ideas

### Guardrails Already Enforced by `tests/` (Do Not Regress)
1. **Strict data-status separation:** Never mix audited ODE Fall Membership (`<=2025-26`) with TTSD Nov. 2026 preliminary headcounts (`4,338`) or scenario projections without explicit tagging.
2. **Exact headcount conservation:** Any policy/boundary modification across all 11 schools / options must conserve districtwide K–5 (`4,282.9` in `2031-32 v2_Base`, `max |diff| <= 1e-10`).
3. **Zero PII & zero leaks:** Street lookup tables (`docs/data/v4_street_transport_lookup.csv` & `docs/assets/site_data.js`) must never leak owner names (`OWNER1`), full street addresses (`SITEADDR`), or house numbers; root pages, `site_data.js`, `README.md`, and rendered HTML must stay free of external CDNs, `file:///` links, `"Coming Next"` placeholders, and literal `NaN` / `None` / `inf` leaks.
4. **Update generator first, then build `docs/`:** Always edit [`src/ttsd_forecast/report/build_website_v5.py`](src/ttsd_forecast/report/build_website_v5.py) rather than hand-editing generated `docs/*.html` / `docs/assets/site.js` / `docs/assets/site_data.js`, then run `uv run python -m ttsd_forecast.pipeline_v5 --skip-fetch && uv run pytest -v`.

### Open Threads Ready to Pick Up Next
1. **Track & submit formal public-record / transparency requests** using [`reports/board_package/04_technical_questions_for_ttsd.md`](reports/board_package/04_technical_questions_for_ttsd.md) (especially releasing TTSD's unpublished Nov. 2026 `3,953` forecast, `1994`/`2001` recorded AR deeds, parcel-level `B1`/`B2` GIS files, and the `88%/90%` TWI retention formula).
2. **Refresh model & website when Spring 2027 ODE Fall `2026-27` official data lands** (replacing the Nov. 2026 prelim anchor cleanly once ODE publishes `2026-27` Fall Membership workbooks, plus any revised TTSD boundary/closure proposals).
3. **Public un-gating / sharing workflow:** Decide whether to keep `wrangler.jsonc` / `worker/index.js` password-protected for previewing, open it publicly (or host unauthenticated via GitHub Pages `/docs` / Cloudflare Pages), and distribute [`docs/reports/nov19_board_qa_one_pager.html`](docs/reports/nov19_board_qa_one_pager.html) or [`reports/board_package/03_public_comment_and_qa_guide.md`](reports/board_package/03_public_comment_and_qa_guide.md) ahead of Board meetings.

---

## 7. Quick Starter Prompt for a Fresh Session

Copy and paste this into a new session on the new computer after running setup (Option A or Option B):

> Read `ALBERTA_RIDER_SESSION_HANDOFF.md` and `README.md` to get full context on this repo (`alberta-rider-closure-study`). Verify `git status` and check whether `data/raw/` and `data/processed/` are populated, then run `uv run pytest -v` (or run `pipeline_v1`..`pipeline_v5` first if `data/` hasn't been restored yet) before starting on `<describe next task>`.
