# Website Generation Handoff — TTSD / Alberta Rider Public Site (`docs/` & Cloudflare Worker)

**Repository:** `git@github.com:AndrewZurn/alberta-rider-closure-study` (`main`, latest repo commit [`338a9c5`](https://github.com/AndrewZurn/alberta-rider-closure-study/commit/338a9c5))  
**Companion Data/Modeling Handoff:** [`ALBERTA_RIDER_SESSION_HANDOFF.md`](ALBERTA_RIDER_SESSION_HANDOFF.md) (covers Milestones 1–5 research findings, `data/manifest.json` hydration, and full `pipeline_v1`..`v5` reproduction)  
**Purpose of this file:** Capture all editorial/UX requirements, architecture, Cloudflare Worker password-gate details, build/test commands, and gitignored-prototype notes for the public website in [`docs/`](docs/index.html) so website work resumes cleanly on a new computer.

---

## 1. Where Website Generation Stands Right Now

The website began as an interactive Milestone 3 prototype (`site-mockup/`) developed in parallel with the core data audit, and was then unified and expanded into the single-source Milestone 5 generator ([`src/ttsd_forecast/report/build_website_v5.py`](src/ttsd_forecast/report/build_website_v5.py), `5,775` lines) compiled into [`docs/`](docs/index.html) (`18 MB`) and wrapped behind a password-protected Cloudflare Worker ([`worker/index.js`](worker/index.js), `486` lines).

### Status of `site-mockup/` vs. `docs/`
* **`site-mockup/` (`11 MB`, present only on the original Mac, `.gitignore`d):** Obsolete pre-Milestone-5 prototype (`6` HTML pages + `build_mockup.py` using Milestone 3 figures `01–13`). All core UX features requested during prototyping were integrated into [`src/ttsd_forecast/report/build_website_v5.py`](src/ttsd_forecast/report/build_website_v5.py) and `docs/`, so `site-mockup/` will **not** transfer via Git and does not need to be copied to the new machine.
* **`docs/` (committed in `main`, ready offline immediately on `git clone`):** Complete Milestone 5 static output including Milestone 4 (`#1–#9` digitized boundary shifts, `1,696`-street walk-zone lookup, `ORS 327.013` busing cost toggle), `15` PNG figures, `9` rendered HTML + raw `.md` reports, `17` CSV/JSON datasets, [`docs/forecast.html`](docs/forecast.html) 5-step methodology/backtest audit, and `workbench.html`.

---

## 2. Editorial & UX Design Requirements Captured for the Site

Any future edits to [`src/ttsd_forecast/report/build_website_v5.py`](src/ttsd_forecast/report/build_website_v5.py) should preserve these content and audience principles established during site design:

1. **Multi-audience clarity without fluff:** Plain-English headlines and summaries upfront so busy community members/board directors grasp the core problem and preferred alternatives immediately, backed by inspectable technical drill-downs and tables underneath.
2. **Issue & recommendation first, then supporting proof:** Lead with the bottom-line west-side enrollment/Kingston Terrace bottleneck (`Option 1b` / `Option 5A` / `Option 2` vs. `Option 0` overloading Deer Creek) before walking through cohort, housing, and capacity mechanics.
3. **Dual citation discipline (internal + external primary links):** Every claim links both to local audit reports/datasets inside [`docs/reports/`](docs/reports/) / [`docs/data/`](docs/data/) and to the originating public agency/district documents (e.g., TTSD *Closure & Boundary Report* `ClosureBoundaryReport11526.pdf`, `2024 LRFP`, FLO Analytics reports, ODE Fall Membership, OHA births, Measure 34-342, City/state sources) via [`docs/assets/site.js`](docs/assets/site.js) (`openCitePopover`).
4. **Meeting & report fact-check verification page ([`docs/factcheck.html`](docs/factcheck.html)):** Dedicated plain-English verification ledger showing what was verified (`Verified`, `Verified with Caveat`, `Discrepancy`, `Unverifiable Publicly`) across the 20 Closure Report claims and Nov. 19 public-meeting claims.
5. **Interactive scenario explorer + "how to use" guidance ([`docs/options.html`](docs/options.html) & [`docs/map.html`](docs/map.html)):** Lets visitors toggle policy options (`Status Quo`, `Options 0–5`), forecast scenarios (`v1_Base`, `v2_Conservative`, `v2_Base`, `v2_Aggressive`, `v2_Base_p90`), and `ORS 327.013` 30% local vs. 100% gross busing economics, plus look up their street across `1,696` streets without exposing parcel PII.
6. **Accessible terminology & language support ([`docs/assets/site.js`](docs/assets/site.js)):** Built-in terminology glossary drawer (`openGlossaryDrawer` covering ODE, OHA, GPR, WAPE, SGR, RLIS, TWI, `ORS 327.043` / `327.013`, Measure 34-342, etc.) and an integrated Spanish executive summary.
7. **User-friendly structure & visual polish:** Clean, high-legibility CSS design system ([`docs/assets/styles.css`](docs/assets/styles.css), zero external CDNs), 5-step visual forecast audit ([`docs/forecast.html`](docs/forecast.html)), and a 12-slide plain-language briefing walkthrough instead of internal planning jargon ("pillars/milestones").

---

## 3. Website Architecture & File Map

### Single Source of Truth (Edit Here, Never Hand-Edit `docs/`)
| File | Role | Size / Notes |
| :--- | :--- | :--- |
| [`src/ttsd_forecast/report/build_website_v5.py`](src/ttsd_forecast/report/build_website_v5.py) | Generates payload, renders HTML reports, emits CSS/JS and pages | `5,775` lines; builds all generated files in `docs/` |
| [`src/ttsd_forecast/pipeline_v5.py`](src/ttsd_forecast/pipeline_v5.py) | CLI orchestrator (`[1/4]..[4/4]`) calling `build_website_v5` | `107` lines; compiles offline from local `data/processed/` + `reports/` |
| [`tests/test_v5_website.py`](tests/test_v5_website.py) | Crawler, schema, JS syntax, zero-CDN, zero-PII & CLI verification | `6` tests (`345` lines), including `node --check` on emitted JS |

### Internal Anatomy of [`build_website_v5.py`](src/ttsd_forecast/report/build_website_v5.py)
* **Unified JSON & SVG compiler (`lines 927–1740`):** `_build_unified_svg_layers`, `_build_compact_street_lookup` (`1,696` streets, zero-PII), `_parse_12_slides`, `_summarize_manifest` (`103` raw files), `_build_data_pack_catalog` (`17` datasets), `_build_forecast_audit_vs_flo`, and `build_site_payload` -> writes `docs/assets/site_data.js`.
* **Markdown-to-HTML report renderer (`lines 1741–2086`, `render_all_reports` at `5650`):** Converts `9` audit reports to standalone HTML (`docs/reports/*.html` with sticky TOC, print button, raw `.md` link, and zero external CDN tags) alongside raw `.md` copies.
* **Zero-CDN Styles & Runtime (`_build_styles_css` line `2087`, `_build_site_js` line `2738`):** Emits [`docs/assets/styles.css`](docs/assets/styles.css) (`646` lines) and [`docs/assets/site.js`](docs/assets/site.js) (`1,976` lines).
* **Page Renderers (`lines 4719–5610`):**
  * `_render_index_html()` -> [`docs/index.html`](docs/index.html) (`238` lines; Executive Overview)
  * `_render_options_html()` -> [`docs/options.html`](docs/options.html) (`130` lines; Interactive Options `0–5`, Busing & `2036-37` Simulator)
  * `_render_map_html()` -> [`docs/map.html`](docs/map.html) (`98` lines; Boundary Shifts `#1–#9` & `1,696`-Street Walk-Zone Lookup)
  * `_render_forecast_html()` -> [`docs/forecast.html`](docs/forecast.html) (`158` lines; 5-Step Methodology & PSU/FLO Backtest Audit)
  * `_render_factcheck_html()` -> [`docs/factcheck.html`](docs/factcheck.html) (`79` lines; 20 Closure Report Claims + Nov. 19 Meeting Claims)
  * `_render_action_html()` -> [`docs/action.html`](docs/action.html) (`113` lines; Public Comment Guide, Technical Questions & Slide Outline)
  * `_render_reports_html()` -> [`docs/reports.html`](docs/reports.html) (`86` lines; Reports Library, 15 Figures & 17-File Data Pack)
  * `_build_deploy_md()` -> [`docs/DEPLOY.md`](docs/DEPLOY.md) (generated deployment/preview guide)
  * `sync_static_assets()` (`line 5611`) -> copies `15` PNG figures into `docs/figures/`, `17` CSV/JSON datasets into `docs/data/`, [`reports/ttsd_interactive_dashboard.html`](reports/ttsd_interactive_dashboard.html) (`228 KB`) as [`docs/workbench.html`](docs/workbench.html), and creates `docs/.nojekyll`.

---

## 4. Cloudflare Worker Password Gate & Hosting Layer

Committed in [`c1c3c18`](https://github.com/AndrewZurn/alberta-rider-closure-study/commit/c1c3c18) so `./docs` can be hosted safely with password access via Cloudflare Workers (while still allowing unauthenticated GitHub Pages `/docs` or local static HTTP serving):

* [`wrangler.jsonc`](wrangler.jsonc) — Configures Worker `"alberta-rider"` (`main: "worker/index.js"`, `compatibility_date: "2026-06-02"`, `assets: { directory: "./docs", binding: "ASSETS", run_worker_first: true }`).
* [`worker/index.js`](worker/index.js) (`486` lines) — Protects all asset routes behind an HMAC-SHA256 cookie (`site_auth`, 7-day TTL) signed with `SESSION_SECRET` (if set) or `SITE_PASSWORD`, using constant-time `SHA-256` comparison (`crypto.subtle.timingSafeEqual`). Auth routes: `/__auth/login` and `/__auth/logout`.
* [`.dev.vars.example`](.dev.vars.example) — Committed template (`SITE_PASSWORD=change-me-local-dev`, `SESSION_SECRET=`). Copy to gitignored `.dev.vars` locally before running `wrangler dev`.
* [`docs/.assetsignore`](docs/.assetsignore) — Prevents `.nojekyll`, `DEPLOY.md`, and `.DS_Store` from being uploaded as Cloudflare Worker assets.

---

## 5. Regenerating, Previewing & Testing on a New Computer

### Prerequisites
* **Git**, **Python `>=3.12,<3.15`**, and **`uv`**
* **Node.js** (used by `tests/test_v5_website.py` for `node --check`, and required for `wrangler`)
* **Cloudflare `wrangler` CLI** (only if previewing/deploying the Worker password gate)

### Preview the Already-Built Site Immediately (Works on a Fresh Clone With Zero Data Hydration)
```bash
git clone git@github.com:AndrewZurn/alberta-rider-closure-study.git
cd alberta-rider-closure-study

# Static local preview (no password gate)
python3 -m http.server 8000 --directory docs

# Or password-gated Cloudflare Worker preview
cp .dev.vars.example .dev.vars   # set local SITE_PASSWORD
wrangler dev
```

### Rebuild `docs/` After Editing [`build_website_v5.py`](src/ttsd_forecast/report/build_website_v5.py)
Note: `pipeline_v5 --skip-fetch` reads gitignored `data/processed/` (`~22 MB`) and `data/raw/` manifest/sources. On a fresh clone, first restore `data/raw/` (`~356 MB`) and `data/processed/` (`~22 MB`) or run `pipeline_v1`..`v4` as documented in [`ALBERTA_RIDER_SESSION_HANDOFF.md`](ALBERTA_RIDER_SESSION_HANDOFF.md).

```bash
uv sync

# Regenerate docs/ from src/ttsd_forecast/report/build_website_v5.py
uv run python -m ttsd_forecast.pipeline_v5 --skip-fetch

# Website verification suite (6 tests: deliverables, link/CDN crawler, schema/zero-PII, report TOC, README, isolated CLI)
uv run pytest tests/test_v5_website.py -v

# Full repository test suite (80 tests across 20 test modules)
uv run pytest -v
```

### Deploy Updates to Cloudflare Workers
```bash
wrangler login                   # once on the new computer
wrangler secret put SITE_PASSWORD
wrangler deploy                  # serves ./docs behind worker/index.js
```

---

## 6. Guardrails Enforced by [`tests/test_v5_website.py`](tests/test_v5_website.py)

1. **Zero external CDNs:** No `<script src="http...">` or `<link href="http...">` tags in any HTML file inside `docs/` (including `docs/reports/*.html`).
2. **Zero broken links or local path leaks:** Every relative `href`/`src` and same-page/cross-page `#fragment` must resolve inside `docs/`, with zero `file:///` links, zero `"Coming Next"` placeholders on root `docs/*.html` pages, and zero raw `NaN` / `None` / `inf` template leaks.
3. **Strict JS syntax & payload schema:** Both `docs/assets/site.js` and `docs/assets/site_data.js` must pass `node --check`, and `window.TTSD_DATA` must contain exact counts (`11` schools, `10` options, `8` shifts, `1,696` streets, `20` claims, `8` technical questions, `15` figures, `9` reports, `17` data pack files, `103` manifest entries, `12` slides, `5` forecast methodology steps).
4. **Zero PII:** `OWNER1` and `SITEADDR` must never appear anywhere in `docs/assets/site_data.js` (and `v4_street_transport_lookup.csv` excludes owner names, full addresses, `TLID`, and `PRIMACCNUM`).
5. **No manual `docs/` drift:** Always edit [`src/ttsd_forecast/report/build_website_v5.py`](src/ttsd_forecast/report/build_website_v5.py) rather than hand-editing generated HTML/CSS/JS/`DEPLOY.md` files under `docs/`.

---

## 7. Quick Starter Prompt for a Fresh Session

> Read `WEBSITE_GENERATION_HANDOFF.md` and `ALBERTA_RIDER_SESSION_HANDOFF.md` to get full context on `alberta-rider-closure-study`. Check whether `data/raw/` and `data/processed/` are populated before modifying `src/ttsd_forecast/report/build_website_v5.py`, and always rebuild via `uv run python -m ttsd_forecast.pipeline_v5 --skip-fetch && uv run pytest tests/test_v5_website.py -v` before starting on `<describe next website task>`.
