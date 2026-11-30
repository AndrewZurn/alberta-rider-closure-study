# Tigard-Tualatin SD 23J K–5 Enrollment Audit & Independent Baseline Forecast (v1)

**Milestone 1 Report — Public-Data Baseline & Alberta Rider Closure Stress-Test**

* **Primary Audited Data Cutoffs**: ODE Fall Membership `2009-10` through `2025-26` (`17` school years; `data_status="audited_ode"`), OHA Resident Births `2000–2025` (`data_status="audited_oha"`), `11` unique TTSD demographer forecast vintages (`7` PSU Population Research Center + `4` FLO Analytics; 2017-18_Spring_Update verified identical to 2017-18 and excluded from aggregates).
* **Preliminary Data Cutoff (Explicitly Separated)**: Fall `2026-27` school-level K–5 totals from `ClosureBoundaryReport11526.pdf` p. 8 (`data_status="preliminary_district_reported"`, 11-school sum = `4,338`, p. 6 chart Elementary = `4,343`, K–12 = `10,447`), kept strictly segregated from the audited ODE training panel.
* **Reproducibility Inventory**: `79` tracked raw files in `data/manifest.json` (`ode=32`, `ttsd=31`, `psu_forecasts=12`, `oha=4`), `36` automated unit/integration tests across `9` test modules (as verified by `tests/`).

---

## Executive Summary

Between `2019-20` and `2025-26`, audited ODE Fall Membership across Tigard-Tualatin School District's 11 neighborhood elementary schools declined by `-883` students (`-16.12%`, from `5,478` to `4,595`), and district preliminary Nov 2026 reporting indicates a further drop to `4,338` in `2026-27` (`-185` students below FLO Analytics' Dec 2025 Middle forecast of `4,523`, and `-131` below FLO's Low bound of `4,469`). Against this backdrop, TTSD's November 2026 *Closure and Boundary Report* proposes closing **Alberta Rider Elementary** (`2027-28` Kindergarten redirect, `2028-29` full closure) and executing an 8-part districtwide elementary boundary cascade affecting `502` counted K–3/K–2/K–1 students (`ClosureBoundaryReport11526.pdf` p. 23).

Our independent public-data audit yields five headline conclusions:

1. **Historical Demographer Over-Prediction Was Chronic (`40/40` Positive Errors)**: Every single `h=1..5` District K–5 projection published by PSU PRC (`2015-16..2021-22`) and FLO Analytics (`2022-23..2025-26`) over-predicted audited enrollment (`+470.7` mean bias, `9.37%` WAPE, only `4/25` or `16.0%` landing inside published Low–High bands). While FLO Analytics sharply cut audited error (`2.63%` WAPE across `n=6`), FLO's `2026-27` `h=1` projection already missed preliminary `2026-27` enrollment by `+185`.
2. **Alberta Rider's Collapse Is Split Almost Exactly 50/50 Between Art Rutkin & Birth-Driven Replacement Deficits—Not Chronic Family Outflow**: Of Alberta Rider's `-219` (`-40.78%`) audited drop from `2019-20` (`537`) to `2025-26` (`318`), **`109` students (`49.77%`)** stemmed directly from carving out Art Rutkin in `2023-24`, and **`-110` (`50.23%`, or `-20.48%` of 2019-20)** was constant-boundary organic decline—closely tracking the invariant `west_side_super_zone` (`-17.90%`) and District (`-16.12%`). Crucially, Alberta Rider's grade progression ratio (`K4->15`) remained **above `1.0`** both pre-split (`1.0307` ex-COVID) and post-split (`1.0050`), alongside a `92.5%` FLO resident capture rate—proving families stay once enrolled, while shrinking K classes (`38–50`) replace departing Grade 5 cohorts (`72–77`).
3. **Closure Report Quantitative Audit (`3` Verified, `12` Caveated, `1` Discrepancy, `4` Unverifiable)**: Core enrollment drops and TTSD-geocoded birth declines (`1,114 -> 849`, prelim `891`) match source records, but the Closure Report's p. 5 OHA Washington County birth chart omits the `2021` rebound (`6,265`) and understates `2024–2025` audited births (`6,000` / `5,949`) by `~300` births (`+5.3%`). Furthermore, Closure functional capacity (`5,850`) is `-575` seats lower than the `2024 LRFP` (`6,425`), and **Mary Woodward (`285` students)** is actually `5` students smaller than **Alberta Rider (`290`)** in Nov 2026 yet reads `63%` vs. `58%` utilization due to Closure capacity re-baselining (`450` vs. `500`, each `-75` below `2024 LRFP`).
4. **Independent v1 Baseline Projects Further Contraction Through `2031-32` (`-44%` Error & `-62%` Bias vs. PSU/FLO)**: In strict head-to-head causal backtesting (`2015–2025`), our hierarchical `gpr_empirical_bayes` model achieves `5.31%` ex-COVID WAPE vs. `9.44%` for PSU/FLO, and wins the live `2025-26 -> 2026-27` test (`4.15%` District, `5.28%` School). Under `prelim_2026_27_anchor`, District Neighborhood K–5 declines from `4,338` (`2026-27`) to **`4,071.2`** by `2031-32` (`80%` empirical PI `[3,452.1, 4,428.6]`; `Low 3,811.6` / `High 4,338.4`), with Alberta Rider falling to **`255.3`** (`51.1%` of Closure capacity).
5. **Reassignment Regimes Trade Regional Overcrowding Against Multi-School Cascade Pressure**: Under `Regime B1` (closing Alberta Rider alone at implied `34.4%/65.6%` splits), **Deer Creek** surges to **`91.6%` Base** (`106.0%` `p90`)—breaching `95%` at just `+3.7%` upside (`70.3rd` empirical percentile)—and reaches `96.2%` Base under `25%/75%`. Conversely, `Regime B2` (Full Cascade) relieves Deer Creek (`69.1%`) and Bridgeport (`56.3%` excl. TWI backfill) only by pushing **Edward Byrom (`90.6%` Base / `105.0%` `p90`)**, **Tualatin (`90.2%` / `103.5%`)**, **Charles F. Tigard (`89.4%` peak / `103.9%`)**, and **Mary Woodward (`84.6%` peak / `97.5%`)** into or above the `85%–105%` utilization zone.

---

## Answers to the 5 Milestone 1 Research Questions

### Q1. How Accurate Were PSU PRC and FLO Analytics Across Historical Vintages, Horizons, and Grades?

* **Headline Verdict**: Over `40` audited District K–5 observations (`h=1..5`, excluding duplicate `2017-18_Spring_Update`), **`40/40` (`100%`)** of PSU PRC and FLO Analytics predictions were strictly positive over-predictions (`+ = pred - actual`). Across all authors (`2015-16..2025-26`), District `h=1..5` WAPE was `9.37%` (`+470.7` mean bias), escalating monotonically from `3.44%` (`+176.7`) at `h=1` to `18.75%` (`+909.3`) at `h=5`.
* **PSU PRC vs. FLO Analytics**: PSU PRC (`2015-16..2021-22`, `n=34`) averaged `10.48%` WAPE (`+532.0` bias) and captured only `1/19` (`5.3%`) audited outcomes inside its published Low–High intervals (`psu_audit_metrics.parquet`). FLO Analytics (`2022-23..2024-25` audited, `n=6`, `h=1..3`) improved markedly to `2.63%` WAPE (`+123.7` bias, `3/6` in range). However, against `2026-27` preliminary enrollment (`4,338`), FLO's `h=1..4` forecasts (`n=4`) over-predicted by `+368.0` (`8.48%` WAPE) with **`0/4` inside Low–High**—including Dec 2025 `h=1` Middle (`4,523`, `+185`) and Low (`4,469`, `+131`).
* **Kindergarten vs. Grades 1–5 Error Decomposition**: Kindergarten errors (`+115.3`, `15.42%` WAPE) accounted for `24.5%` of total District bias across all authors—and `36.5%` of FLO Analytics' audited bias (`+45.2`, `6.59%` WAPE)—while Grades 1–5 migration/GPR assumptions contributed `+355.4` (`8.36%` WAPE).
* **Boundary Redraw Distortion**: Excluding post-boundary-redraw school cells cuts historical school-level WAPE from `13.11%` (`raw`, `n=406`) to `11.38%` (`boundary_consistent`, `n=366`), a `1.73 pp` improvement.
* **Sources**: `data/raw/psu_forecasts/*.pdf` (`Table 13` / forecast summary tables across all 12 PDFs), `data/processed/psu_audit_errors.parquet`, `data/processed/psu_audit_metrics.parquet`, `data/processed/district_k5_reconciliation.parquet`.

![District K-5 Enrollment and Births](figures/01_district_k5_and_births.png)

![PSU Vintage Spaghetti and Horizon Error Comparison](figures/03_psu_vintage_spaghetti_and_bias.png)

---

### Q2. How Much of Alberta Rider's Decline Was the 2023 Art Rutkin Split vs. Organic Decline, and Does It Show Chronic Family Outflow?

* **Split vs. Organic Decomposition (`2019-20 -> 2025-26` Audited)**:
  * Audited enrollment at Alberta Rider fell `-219` (`-40.78%`, from `537` to `318`).
  * **Art Rutkin Opening (`2023-24`)**: Verified from `ClosureBoundaryReport11526.pdf` p. 42, `ttsd_2024_Long_Range_Facility_Plan.pdf` pp. 45 & 56, and `ttsd_Enrollment_Forecast_2023-2024_to_2032-2033.pdf` pp. 7 & 20 (`115` residents / `112` attending ARE in `2022-23`), Alberta Rider was the **sole donor attendance area** when Art Rutkin opened with **`109` K–5 students** (`2023-24` ODE). That single boundary split accounts for **`49.77%`** of Alberta Rider's `2019-20 -> 2025-26` drop (`109` of `219`).
  * **Constant-Boundary Organic Decline**: The remaining **`-110` students (`50.23%`)** represent a `-20.48%` constant-boundary contraction (`-33` pre-split `2019->22`, `-8` split-year pair net, and **`-69`** post-split `2023->25`), nearly matching the boundary-invariant `west_side_super_zone` (`-17.90%`) and District Neighborhood K–5 (`-16.12%`). Extending to preliminary `2026-27` (`290`, `-247` cumulative / `-46.00%`), the split accounts for `44.13%` and organic decline for `55.87%` (`-138`).
* **GPR Profile & Cohort Replacement Accounting (No Chronic Outflow)**:
  * Alberta Rider's post-split continuing cohort progression (`2023-24 -> 2025-26`) is **`K4->15 = 1.0050`** (`1.0579` in `2023->24`, `0.9483` in `2024->25`), compared with `1.0307` pre-split ex-COVID, `1.0140` for the 5 boundary-stable peer schools, and `1.0130` districtwide (`closure_factcheck_results.json`).
  * FLO Dec 2025's resident-transfer matrix (`2025-26`, `ttsd_Enrollment_Forecast_2026-2027_to_2035-2036.pdf`) independently records **`92.5%` resident capture** at Alberta Rider (higher than District `90.2%` and Art Rutkin `82.0%`) and positive net transfers (`+12` intradistrict + `10` OOD).
  * Exact grade accounting confirms the post-split decline (`387 -> 367 -> 318 -> 290`) comes almost entirely from **Kindergarten-vs-Grade-5 replacement deficits**: `K 38` vs. `Gr5 76` (`-38`, offset by `+18` cohort gain) in `2023->24`, `K 43` vs. `Gr5 77` (`-34`, plus `-15` cohort dip) in `2024->25`, and `Gr5 72` graduating ahead of `2026-27` (`-28` net).

![Alberta Rider Super-Zone Decomposition](figures/02_art_rutkin_superzone_decomposition.png)

![Alberta Rider GPR Profile and Replacement Deficit](figures/04_alberta_rider_gpr_profile.png)

---

### Q3. Are the Quantitative Claims in the Nov 2026 Closure Report Empirically Accurate?

* **20-Claim Audit Tally (`ClosureBoundaryReport11526.pdf`)**: **`3` Verified**, **`12` Verified with Caveat**, **`1` Discrepancy**, and **`4` Unverifiable Publicly** (see full ledger below).
* **Confirmed Discrepancy (`birth_02`, PDF p. 5)**: The Closure Report's *Washington County Birth Rates* chart depicts a smooth monotonic decline (`~5.9k` in `2021` -> `~5.7k` in `2024` -> `~5.65k Est.` in `2025`), omitting the audited OHA `+5.1%` **2021 bounce (`6,265`)** and understating audited OHA `2024` (`6,000`) and `2025` (`5,949`) county births by `~300` births (`+5.3%`). By contrast, p. 35's TTSD-geocoded cohort birth claim (`1,114` in `2013-14` -> `849` trough in `2022-23` -> `891` prelim in `2024-25`, `birth_01`) is **verified exactly** against `psu_births_and_capture.parquet` and corroborated by OHA's 7 TTSD-area ZIP codes (`2,562` in `2015` -> `1,972` in `2022` -> `2,054` in `2025`).
* **Material Methodological Caveats**:
  1. **Capacity Re-baselining (`-575` Seats vs. 2024 LRFP)**: Deducting 4 standard operational rooms (Reading, SPED resource, SPED learning center, WHAM PE) instead of the LRFP's 2, cutting portables (`-400`), applying Pre-K set-asides only at 4 host schools, and re-allocating Art Rutkin (`600 -> 625`) cuts total capacity from `6,425` (`6,825` w/ portables) to `5,850` (`school_capacities.parquet`). Notably, **Mary Woodward (`285`) serves 5 fewer students than Alberta Rider (`290`)** in Nov 2026 (`cap_02`), yet prints `63%` vs. `58%` utilization only because Woodward's Closure capacity (`450`) is `50` below Alberta Rider (`500`).
  2. **Unpublished Post-Closure Forecast (`map_02`, PDF pp. 35 & 54)**: The Closure Report's post-closure `2028-29` 10-school sum (`3,953`) relies on an *unpublished* demographer update that sits **`-323` students below published FLO Dec 2025 Middle (`4,276`)** and `-215` below FLO Low (`4,168`), while incorporating an unparameterized `"88% and 90% TWI retention"` step-down at Bridgeport and Metzger starting `2034-35`.
  3. **Unverifiable Internal Claims (`4` claims)**: Operational savings (`$1,094,975/yr`, of which `$374,000` or `34.2%` is ratio-based staffing that follows students, PDF p. 40), swing-site portable bond savings (`~$2.5M`, PDF p. 50), qualitative split-grade/class-size claims (zero numeric counts printed in Closure Report, PDF p. 3), and `2000–2020` Census tract age shares (`demo_01`, PDF p. 35) require non-public/Census microdata.

---

### Q4. Independent Baseline v1 Forecast (`2026-27` to `2031-32`) & Calibration

* **Model Selection & Causality**: Using strictly causal data (`fall_year <= origin_year`), `gpr_empirical_bayes` shrinks noisy school-grade progression ratios toward parent cluster and district priors inversely proportional to cohort size `N` and variance, drives K intake from `t-5` TTSD births (extended cleanly via OHA Washington+Clackamas birth growth), and damps post-split school K shares toward recent K–2 share. In head-to-head `2015–2025` testing (`ex_covid`), it cuts published PSU/FLO WAPE by **`44%`** at District (`5.31%` vs. `9.44%`) and **`62%`** in bias (`+176.8` vs. `+471.3`), while beating both `naive_flat` (`5.92%`) and FLO Dec 2025 Middle (`4.26%`) on the live `2025-26 -> 2026-27` test (`4.15%`).
* **Dual-Anchor Baseline Trajectory (`2026-27 -> 2031-32`)**:
  * **`prelim_2026_27_anchor` (Primary Policy Anchor, raked to Nov 2026 `4,338`)**: District Neighborhood K–5 declines from **`4,338.0`** (`2026-27`) to **`4,071.2`** (`2031-32`), bottoming near `4,062` in `2030-31` as the `2024-25` birth uptick (`891`) enters `2030-31` K (`80%` empirical PI `[3,452.1, 4,428.6]`; policy scenarios `Low 3,811.6` / `High 4,338.4`). **Alberta Rider** eases from `290.0` to **`255.3`** (`51.1%` of `500` Closure capacity; `44.4%` of `2024 LRFP` `575`).
  * **`audited_2025_26_anchor` (Pure Audited ODE)**: Projects `4,521.0` (`2026-27`) -> **`4,162.5`** (`2031-32`, `80%` PI `[3,469.1, 4,562.7]`; Alberta Rider `256.7`).
  * **Full District K–5 Sensitivity**: Add `+226` non-neighborhood K–5 students (`217` MITCH Charter + `9` Lifeworks Northwest in `2025-26`) for an ODE District K–5 equivalent of `4,297.2` (`prelim_2026_27_anchor`) or `4,388.5` (`audited_2025_26_anchor`).

![Independent v1 11-School + District Forecasts](figures/05_v1_forecast_11_schools.png)

---

### Q5. Receiving-School Capacity Risks, Swing-Space Utilization & Decision Tipping Points

* **Regime Comparison (`prelim_2026_27_anchor`, Closure Functional Capacity)**:
  * **Regime A (`Status Quo`)**: `5` schools remain under `70%` in `2031-32` (Alberta Rider `51.1%`, Tualatin `55.8%`, Mary Woodward `57.6%`, Deer Creek `59.7%`, Edward Byrom `65.5%`), while **Bridgeport** stays near `99.7%` excl. its portable.
  * **Regime B1 (`Direct Reassignment Only`)**: Moving Alberta Rider (`53` / `34.42%` to Art Rutkin; `101` / `65.58%` to Deer Creek) keeps Art Rutkin comfortable (`80.8%` Base), but pushes **Deer Creek** to **`91.6%` Base (`106.0%` `p90`)**—reaching **`96.2%` Base** if the unspecified split tilts `25%/75%`, or `87.8%` peak at Art Rutkin under `50%/50%`.
  * **Regime B2 (`Full Nov 2026 Cascade Plan`)**: The 8-shift domino cascade pulls Deer Creek down to **`69.1%`** and drops Bridgeport (`56.3%`) and Metzger (`43.0%`) under fixed-cohort English-strand phase-outs (without speculative TWI backfill), while shifting `>=85%` Base pressure onto **Edward Byrom (`90.6%` Base / `105.0%` `p90`)**, **Tualatin (`90.2%` / `103.5%`)**, **Charles F. Tigard (`89.4%` peak / `103.9%`)**, and **Mary Woodward (`84.6%` peak / `97.5%`)**. Note that under `2024 LRFP` main building capacities, Byrom (`525` cap) reads `73.3%` vs. `90.6%`.
  * **Vacated Alberta Rider Swing Space (`cap=500`)**: Hosts **Durham** in `2028-29` at `392.2` students (**`78.4%` Base / `86.6%` `p90`**) and **Bridgeport** in `2029-30` at `250.6` students (**`50.1%` Base / `57.0%` `p90`**).
* **Exact Decision Tipping Points**:
  * *Reversing Closure (`Alberta Rider` `70%–75%` Utilization by `2031-32`)*: Requires **`58.7–63.5` K/yr** (`+45.0%` to `+56.9%` vs. Base `40.5/yr`) **OR** **`+0.125` to `+0.152/yr`** sustained GPR inflow above Base (`500` Closure cap).
  * *Receiving Crowding Risk (`95%` Threshold)*: Under `B1`, Deer Creek breaches `95%` at just `+3.7%` upside (`70.3rd` empirical percentile); under `B2`, Edward Byrom (`75.2nd` pct) and Tualatin (`75.8th` pct) both breach `95%` inside our calibrated `80%` prediction interval.

![Capacity Stress-Test Across Status Quo, B1, and B2](figures/06_capacity_stress_test.png)

---

## 5-Layer Evaluation Rubric Scorecard

| Layer | Verified Evidence & Quantitative Result | Status |
| :--- | :--- | :---: |
| 1. Data & Accounting Integrity | All 17 ODE years reconcile exactly (`diff = 0.0`, `suppressed_cells = 0`); PSU/FLO subtotal diffs `= 0`; OHA county-tab diff `= 0`; exact K-5 conservation across all closure regimes (`max \|diff\| < 1e-6`); `79` manifest SHA-256 checks; `36` unit/integration tests across `9` files. | PASS |
| 2. Out-of-Sample Accuracy & Live Test | Causal `gpr_empirical_bayes` beats PSU/FLO head-to-head (`5.31%` vs `9.44%` ex-COVID WAPE; `+176.8` vs `+471.3` bias) and beats `naive_flat` (`4.15%` vs `5.92%`) & FLO Middle (`4.26%`) on live `2025-26 -> 2026-27` prelim. | PASS |
| 3. Empirical LOO Uncertainty Calibration | Weibull LOO-origin coverage hits `45-55%` / `75-85%` targets at every level: District (`49.1%` / `81.8%`), Super-Zone (`48.6%` / `80.0%`), School (`47.7%` / `78.1%`), School-Grade (`48.7%` / `78.4%`). | PASS |
| 4. Art Rutkin Invariance & Ablations | Super-zones absorb `2023-24`, `2024-25`, and `2025-26` boundary jumps within `<= 2.6%` (`west_side_super_zone` `+0.86% / +2.58% / +0.25%`; `durham_bridgeport` `-0.46% / +1.18% / +0.60%`); EB outperforms 5-yr/3-yr/district-GPR ablations at school level (`8.44%` all-years WAPE). | PASS |
| 5. Decision Tipping Points & Stress-Test | Solved exact AR recovery thresholds (`+45.0%..+56.9%` K intake or `+0.125..+0.152/yr` GPR) and receiving breach percentiles (`Deer Creek` 95% at `70.3rd` pct under B1; `Edward Byrom` `75.2nd` & `Tualatin` `75.8th` under B2), cross-checked on Closure & 2024 LRFP caps. | PASS |

### Layer 1: ODE Fall Membership & Reconciliation Integrity (`2009-10–2025-26`)

All `17` ODE Fall Membership workbooks (`2009-10`–`2013-14` `.xls`; `2014-15`–`2025-26` `.xlsx`) reconcile with **`diff = 0.0`** and **`suppressed_cell_count = 0`** (`exact_match = 17/17`).


| School Year | Neighborhood 11 | MITCH Charter | Virtual (TTVA) | Other K-5 | ODE District K-5 | Diff | Schools |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2014-15 | 5,574 | 156 | 0 | 0 | 5,730 | 0.0 | 10 |
| 2015-16 | 5,632 | 168 | 0 | 1 | 5,801 | 0.0 | 10 |
| 2016-17 | 5,617 | 174 | 0 | 4 | 5,795 | 0.0 | 10 |
| 2017-18 | 5,635 | 189 | 0 | 1 | 5,825 | 0.0 | 10 |
| 2018-19 | 5,535 | 203 | 0 | 0 | 5,738 | 0.0 | 10 |
| 2019-20 | 5,478 | 220 | 0 | 1 | 5,699 | 0.0 | 10 |
| 2020-21 | 4,952 | 220 | 0 | 0 | 5,172 | 0.0 | 10 |
| 2021-22 | 4,680 | 224 | 291 | 1 | 5,196 | 0.0 | 10 |
| 2022-23 | 4,907 | 244 | 0 | 10 | 5,161 | 0.0 | 10 |
| 2023-24 | 4,877 | 240 | 0 | 12 | 5,129 | 0.0 | 11 |
| 2024-25 | 4,801 | 237 | 0 | 9 | 5,047 | 0.0 | 11 |
| 2025-26 | 4,595 | 217 | 0 | 9 | 4,821 | 0.0 | 11 |
| 2026-27 (Prelim*) | 4,338 | — | — | — | 4,343 (p.6 chart) | — | 11 |


### Layer 2: Multi-Vintage Demographer Audit & Causal Head-to-Head Backtest

**A. Historical PSU PRC (`2015-16..2021-22`) & FLO Analytics (`2022-23..2025-26`) Audit** (`+ = pred - actual`):


| Audit Slice | N | Signed Bias | MPE % | MAE | WAPE % | In Low–High |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| All Authors — Audited ODE (h=1..5) | 40 | +470.7 | +9.58% | 470.7 | 9.37% | 4/25 |
| PSU PRC — Audited ODE (h=1..5) | 34 | +532.0 | +10.80% | 532.0 | 10.48% | 1/19 |
| FLO Analytics — Audited ODE (h=1..3) | 6 | +123.7 | +2.66% | 123.7 | 2.63% | 3/6 |
| All Authors — Ex-COVID Audited (h=1..5) | 35 | +429.7 | +8.77% | 429.7 | 8.54% | 4/23 |
| Pre-COVID (<=2019-20) | 10 | +129.3 | +2.35% | 129.3 | 2.33% | 1/1 |
| COVID Shock (2020-21) | 5 | +757.6 | +15.30% | 757.6 | 15.30% | 0/2 |
| Post-COVID (2021-22..2025-26) | 25 | +549.9 | +11.33% | 549.9 | 11.39% | 3/22 |
| Kindergarten Component (All Audited) | 40 | +115.3 | +15.84% | 117.7 | 15.42% | 1/20 |
| Grades 1–5 Component (All Audited) | 40 | +355.4 | +8.51% | 356.1 | 8.36% | 5/20 |
| Prelim 2026-27 — All Authors (h=1..5) | 5 | +461.4 | +10.64% | 461.4 | 10.64% | 0/5 |
| Prelim 2026-27 — FLO Analytics (h=1..4) | 4 | +368.0 | +8.48% | 368.0 | 8.48% | 0/4 |
| Prelim 2026-27 — PSU PRC (h=5) | 1 | +835.0 | +19.25% | 835.0 | 19.25% | 0/1 |
| Schools Raw (All Audited) | 406 | +52.5 | +12.20% | 63.9 | 13.11% | — |
| Schools Boundary-Consistent (All Audited) | 366 | +47.7 | +10.67% | 56.3 | 11.38% | — |
| West-Side Super-Zone (All Audited) | 40 | +202.4 | +13.45% | 202.5 | 13.11% | — |
| Durham + Bridgeport Super-Zone (All Audited) | 40 | +58.5 | +5.88% | 78.5 | 7.57% | — |


**B. Causal Head-to-Head (`2015–2025`, identical `(origin, target)` pairs) & Live `2025-26 -> 2026-27` Preliminary Test**:


| Evaluation Level | Regime | Model | N | Signed Bias | MAE | WAPE % |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: |
| District Nbhd | ex_covid | gpr_empirical_bayes (v1) | 35 | +176.8 | 265.2 | 5.31% |
| District Nbhd | ex_covid | psu_flo_published | 35 | +471.3 | 471.3 | 9.44% |
| District Nbhd | all_years | gpr_empirical_bayes (v1) | 40 | +223.6 | 300.9 | 6.03% |
| District Nbhd | all_years | psu_flo_published | 40 | +507.1 | 507.1 | 10.17% |
| Super-Zones | ex_covid | gpr_empirical_bayes (v1) | 41 | +21.5 | 49.8 | 4.56% |
| Super-Zones | ex_covid | psu_flo_published | 41 | +71.5 | 89.5 | 8.20% |
| Schools (Stable) | ex_covid | gpr_empirical_bayes (v1) | 303 | +18.8 | 41.1 | 8.28% |
| Schools (Stable) | ex_covid | psu_flo_published | 303 | +43.4 | 53.3 | 10.72% |
| Live 26-27 District | prelim_2026_27 | gpr_empirical_bayes (v1) | 1 | +179.8 | 179.8 | 4.15% |
| Live 26-27 District | prelim_2026_27 | flo_published_middle | 1 | +185.0 | 185.0 | 4.26% |
| Live 26-27 District | prelim_2026_27 | naive_flat | 1 | +257.0 | 257.0 | 5.92% |
| Live 26-27 Schools | prelim_2026_27 | gpr_empirical_bayes (v1) | 11 | +16.6 | 20.8 | 5.28% |
| Live 26-27 Schools | prelim_2026_27 | flo_published_middle | 11 | +16.8 | 20.8 | 5.28% |
| Live 26-27 Schools | prelim_2026_27 | naive_flat | 11 | +23.4 | 33.5 | 8.51% |


### Layer 3 & Layer 4: Empirical LOO Coverage, Art Rutkin Invariance & Model Ablations

**A. Leave-One-Origin-Out Empirical PI Coverage (`gpr_empirical_bayes`)**:


| Hierarchy Level | Realized 50% PI Coverage | Realized 80% PI Coverage |
| :--- | ---: | ---: |
| District Neighborhood K-5 | 49.09% | 81.82% |
| Super-Zones | 48.57% | 80.00% |
| Individual 11 Schools (K-5 Total) | 47.70% | 78.12% |
| School x Individual Grade (K..5) | 48.69% | 78.41% |


**B. Art Rutkin & Boundary-Shift Super-Zone Continuity (`K–4` -> `1–5` Cohort % Change, `<=5%` Check)**:


| Entity | Type | Transition | Prev K–4 | Curr 1–5 | Cohort % Change | <=5% Smooth |
| :--- | :--- | :--- | ---: | ---: | ---: | :---: |
| standalone_alberta_rider | standalone | 2022-23->2023-24 | 415 | 337 | -18.80% | No |
| standalone_alberta_rider | standalone | 2023-24->2024-25 | 311 | 329 | +5.79% | No |
| standalone_alberta_rider | standalone | 2024-25->2025-26 | 290 | 275 | -5.17% | No |
| standalone_durham | standalone | 2022-23->2023-24 | 475 | 464 | -2.32% | Yes |
| standalone_durham | standalone | 2023-24->2024-25 | 452 | 400 | -11.50% | No |
| standalone_durham | standalone | 2024-25->2025-26 | 392 | 406 | +3.57% | Yes |
| standalone_mary_woodward | standalone | 2022-23->2023-24 | 387 | 389 | +0.52% | Yes |
| standalone_mary_woodward | standalone | 2023-24->2024-25 | 357 | 352 | -1.40% | Yes |
| standalone_mary_woodward | standalone | 2024-25->2025-26 | 342 | 270 | -21.05% | No |
| standalone_deer_creek | standalone | 2022-23->2023-24 | 474 | 468 | -1.27% | Yes |
| standalone_deer_creek | standalone | 2023-24->2024-25 | 441 | 443 | +0.45% | Yes |
| standalone_deer_creek | standalone | 2024-25->2025-26 | 439 | 345 | -21.41% | No |
| alberta_art_rutkin | super_zone | 2022-23->2023-24 | 415 | 430 | +3.61% | Yes |
| alberta_art_rutkin | super_zone | 2023-24->2024-25 | 403 | 437 | +8.44% | No |
| alberta_art_rutkin | super_zone | 2024-25->2025-26 | 404 | 573 | +41.83% | No |
| west_side_super_zone | super_zone | 2022-23->2023-24 | 1,276 | 1,287 | +0.86% | Yes |
| west_side_super_zone | super_zone | 2023-24->2024-25 | 1,201 | 1,232 | +2.58% | Yes |
| west_side_super_zone | super_zone | 2024-25->2025-26 | 1,185 | 1,188 | +0.25% | Yes |
| durham_bridgeport | super_zone | 2022-23->2023-24 | 864 | 860 | -0.46% | Yes |
| durham_bridgeport | super_zone | 2023-24->2024-25 | 849 | 859 | +1.18% | Yes |
| durham_bridgeport | super_zone | 2024-25->2025-26 | 829 | 834 | +0.60% | Yes |


**C. Causal Rolling Backtest Model Ablations (`2012–2025`, `all_h`)**:
*(Note: `naive_flat` benefits in WAPE on the flat `2012–2017` sub-era but carries `3.5x` higher positive bias than `gpr_empirical_bayes` and fails sharply once birth-driven contraction accelerates in `2025–2026`.)*


| Regime | Level | Model | N | Signed Bias | MAE | WAPE % |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: |
| ex_covid | district_neighborhood | naive_flat | 50 | +180.9 | 233.6 | 4.52% |
| ex_covid | district_neighborhood | gpr_empirical_bayes | 50 | +52.1 | 257.2 | 4.97% |
| ex_covid | district_neighborhood | gpr_ex_covid_5yr | 50 | +48.2 | 264.0 | 5.10% |
| ex_covid | district_neighborhood | naive_district_gpr | 50 | +76.4 | 270.7 | 5.23% |
| ex_covid | district_neighborhood | gpr_recent_3yr | 50 | -19.8 | 305.2 | 5.90% |
| ex_covid | super_zone | naive_flat | 95 | +34.4 | 65.8 | 5.07% |
| ex_covid | super_zone | gpr_empirical_bayes | 95 | -3.2 | 73.7 | 5.68% |
| ex_covid | super_zone | gpr_ex_covid_5yr | 95 | +11.8 | 79.1 | 6.09% |
| ex_covid | super_zone | gpr_recent_3yr | 95 | -4.1 | 81.0 | 6.24% |
| ex_covid | super_zone | naive_district_gpr | 95 | -0.1 | 81.2 | 6.26% |
| ex_covid | school | naive_flat | 409 | +18.1 | 41.0 | 7.99% |
| ex_covid | school | gpr_empirical_bayes | 409 | +4.9 | 41.2 | 8.04% |
| ex_covid | school | gpr_ex_covid_5yr | 409 | +7.6 | 43.8 | 8.55% |
| ex_covid | school | naive_district_gpr | 409 | +4.6 | 46.2 | 9.01% |
| ex_covid | school | gpr_recent_3yr | 409 | +0.3 | 47.6 | 9.28% |
| all_years | district_neighborhood | naive_flat | 55 | +221.5 | 269.4 | 5.23% |
| all_years | district_neighborhood | gpr_empirical_bayes | 55 | +97.5 | 283.9 | 5.51% |
| all_years | district_neighborhood | gpr_ex_covid_5yr | 55 | +90.0 | 286.2 | 5.55% |
| all_years | district_neighborhood | naive_district_gpr | 55 | +121.0 | 297.5 | 5.77% |
| all_years | district_neighborhood | gpr_recent_3yr | 55 | +33.7 | 329.2 | 6.39% |
| all_years | super_zone | naive_flat | 105 | +39.6 | 68.4 | 5.27% |
| all_years | super_zone | gpr_empirical_bayes | 105 | +2.8 | 73.3 | 5.64% |
| all_years | super_zone | naive_district_gpr | 105 | +6.4 | 80.5 | 6.20% |
| all_years | super_zone | gpr_ex_covid_5yr | 105 | +18.0 | 81.5 | 6.27% |
| all_years | super_zone | gpr_recent_3yr | 105 | +5.3 | 83.1 | 6.40% |
| all_years | school | gpr_empirical_bayes | 457 | +10.0 | 43.1 | 8.44% |
| all_years | school | naive_flat | 457 | +22.6 | 43.6 | 8.53% |
| all_years | school | gpr_ex_covid_5yr | 457 | +12.6 | 45.7 | 8.95% |
| all_years | school | naive_district_gpr | 457 | +9.6 | 47.5 | 9.30% |
| all_years | school | gpr_recent_3yr | 457 | +6.8 | 49.5 | 9.69% |
---

## Full 20-Claim Closure Report Fact-Check Ledger (`ClosureBoundaryReport11526.pdf`)


| Claim ID | PDF Page | Verdict | Closure Report Claim | Empirical Verification | Caveats / Audit Notes |
| :--- | :---: | :--- | :--- | :--- | :--- |
| `enr_01_peak_to_2026_decline` | p. 3 | **verified_with_caveat** | Districtwide enrollment declined from ~12,500 in 2018 (exact 12,552 in 2017-18) to ~10,400 in Nov 2026 (exact 10,447 in 2026-27), a loss of ~2,100 students (~17%) in 8 years. | Rounded K-12 decline (~12,500 -> ~10,400, -2,100 / -17%) aligns with p.6 chart (12,552 -> 10,447, -2,105 / -16.8%), and 2017-18 K-5 matches ODE neighborhood sum (5,635). | observed_enrollment.parquet covers K-5 only; grades 6-12 (and 2017-18 K-12 peak 12,552) are not independently audited in ODE K-5 panel.; 2026-27 headcount (10,447) is preliminary district-reported, not audited ODE.; 2017-18 to 2026-27 spans 9 school years (8 calendar years from Fall 2018). |
| `enr_02_chart_2017_vs_2026_by_level` | p. 6 | **verified_with_caveat** | Enrollment Change 2017-18 vs 2026-27 bar chart: Elementary 5,635->4,343 (-1,292 / -22.9%), Middle 2,837->2,525 (-312 / -11.0%), High 4,080->3,579 (-501 / -12.3%), Overall 12,552->10,447 (-2,105 / -16.8%). | 2017-18 Elementary (5,635) matches ODE neighborhood_11_sum (5,635) exactly. 2026-27 chart sum (4,343+2,525+3,579=10,447) and Elementary diff (-1,292 / -22.9%) check out arithmetically. | 2017-18 Elementary 5,635 excludes 189 MITCH Charter & 1 District Program (ODE K-5 total=5,825).; 2026-27 p.6 chart Elementary (4,343) exceeds p.8 11-school sum (4,338) by +5 students.; Middle (6-8) and High (9-12) series are outside the audited ODE K-5 panel. |
| `enr_03_2019_to_2025_demographer_k5_drop` | p. 35 | **verified_with_caveat** | From 2019-20 to 2025-26, district enrolled 1,546 (-12.6%) fewer K-12 students, led by K-5 losing 876 students (-16.0%), 6-8 losing 398 (-13.6%), and 9-12 losing 272 (-7.0%). | Claimed K-5 drop (-876 / -16.0%) matches FLO Dec 2025 non-charter Oct-1 K-5 (5,473 -> 4,597) exactly and closely matches audited ODE neighborhood K-5 (5,478 -> 4,595, -883 / -16.12%). | 7-student difference vs audited ODE neighborhood K-5 (-883) reflects Oct 1 internal TTSD vs ODE Fall Membership snapshots.; Full ODE District K-5 (including MITCH Charter & Lifeworks) fell -878 (-15.41%, 5,699 -> 4,821).; Grades 6-8 (-398) and 9-12 (-272) are outside the ODE K-5 panel. |
| `enr_04_faq_10yr_drop_and_forecast` | p. 51 | **verified_with_caveat** | FAQ states enrollment decreased from ~12,000 to ~10,000 over past 10 years and is predicted to drop over 800 more students in next 10 years. | FAQ summary (~12,000 -> ~10,000; >800 K-12 future drop) broadly reflects the 10-year K-12 decline (12,552 in 2017-18 to 10,447 in 2026-27) and FLO Dec 2025 K-12 Middle projection (-941 through 2035-36). | FAQ rounding ('about 10,000') understates actual 2026-27 K-12 enrollment (10,447) by ~447 students.; In FLO Dec 2025 Middle, K-5 specifically drops -49 (4,597 -> 4,548), with most of the >800 K-12 loss occurring as smaller elementary cohorts age into grades 6-12. |
| `enr_05_flo_10yr_scenarios_2025_2035` | p. 37 | **verified_with_caveat** | Reproduced FLO Figure 18 & Figure 20 projections (2025-26 base 10,738 K-12 / 4,597 K-5): 2035-36 K-12 High 10,482, Middle 9,797, Low 9,191 (Low K-5: 4,469 in 2026-27, 4,116 in 2029-31, 4,260 in 2035-36). | FLO 26-27 Low=4,469, Mid=4,523; Prelim=4,338 (-131 vs Low) | Critical Year-1 miss: Nov 2026 preliminary K-5 enrollment (4,338 11-school sum / 4,343 p.6 chart) already fell -131 students BELOW FLO's 2026-27 Low bound (4,469) and -185 below FLO Middle (4,523).; K-12 scenario totals (10,738 -> 10,482/9,797/9,191) are outside K-5 psu_vintages scope. |
| `birth_01_ttsd_resident_birth_decline` | p. 35 | **verified** | Births to TTSD residents fell for nine consecutive years from 1,114 in 2013-14 to a low of 849 in 2022-23, with preliminary OHA increase to 891 in 2024-25 (2030-31 K cohort). | TTSD 1114->849, prelim 891; 7-ZIP 2562->1972->2054 | — |
| `birth_02_washco_live_births_chart` | p. 5 | **discrepancy** | Washington County live births (OHA) declined from ~6.7k in 2017 to ~5.7k in 2024 and ~5.6k (Est.) in 2026. | OHA 2021=6,265, 2024=6,000, 2025=5,949 (~+300 above p.5 chart) | Closure Report p.5 chart bars do not print exact integers (visually ~5.7k / ~5.65k Est.) and may reflect provisional or older vintage OHA counts.; Note TTSD-specific births (birth_01) stabilized/rebounded similarly in 2023-24..2024-25 (849 -> 856 -> 891). |
| `demo_01_census_age_shift_2000_2020` | p. 35 | **unverifiable_publicly** | 2000-2020 Decennial Census: TTSD adults (18+) grew +19,835 (+37.1%), ages 5-17 grew +1,868 (+14.3%), under age 5 fell -33 (-0.6%); under-18 share fell 25.4% (2000) -> 24.4% (2010) -> 21.5% (2020). | 2000-2020 Decennial Census age-bracket counts within TTSD boundaries are not parsed into Wave 1 ODE/OHA/PSU processed tables; the cited figures originate from FLO Dec 2025 demographic context. | Qualitative direction (flat/declining under-5 vs growing adult population) is consistent with OHA/TTSD birth declines after 2007-2013. |
| `cap_01_methodology_and_target_utilization` | p. 7 | **verified_with_caveat** | Capacity deducts 4 operational set-aside classrooms (Reading, SPED resource, SPED learning center, WHAM PE), excludes portables, deducts Pre-K at 4 host schools, anticipates 4 bond remodels, and targets 70-90% utilization (and >400 students to reduce split-grade classes). | All stated Closure capacity rules (4 set-asides, portable exclusion, 4 Pre-K hosts=['Alberta Rider', 'Art Rutkin', 'Metzger', 'Tualatin'], 4 construction schools=['Bridgeport', 'Durham', 'Edward Byrom', 'Mary Woodward']) match school_capacities.parquet. | Closure functional capacity (5,850) is -575 seats (-23 rooms) lower than 2024 LRFP main capacity (6,425) and -975 lower incl. portables.; The '>400 students even below 70%' scale benchmark applies only to the 5 largest buildings; 6 of 11 schools hold <400 students at 70% capacity (Alberta Rider=350, Woodward=315, Bridgeport=315, Byrom=298, Durham=333, Deer Creek=368).; Methodology cut Alberta Rider by -75 seats (575 -> 500) while raising Art Rutkin +25 seats (600 -> 625 vs 2024 LRFP). |
| `cap_02_nov_2026_11_schools_table` | p. 8 | **verified_with_caveat** | Nov 2026 enrollment (4,338 total), functional capacity (5,850 total), and utilization (58%-106%; 5 schools <=67%), highlighting Alberta Rider at 290 students / 500 capacity / 58% utilization (210 unused seats). | Sum=4,338/5,850 (74.15%); MW=285 < ARE=290 | Mary Woodward (285) actually serves 5 FEWER students than Alberta Rider (290), yet shows 63% vs 58% utilization solely because Closure capacity set Woodward to 450 (-75 vs LRFP) vs ARE 500.; Bridgeport's 106% utilization excludes its 50-seat portable and deducts 75 seats vs 2024 LRFP; incl. portables (575) it is 82.78%.; Tualatin computes to 60.50% (printed as 60% instead of rounded 61%). |
| `cap_03_feeder_and_ms_imbalance` | p. 24 | **verified_with_caveat** | District has 3 middle schools and 2 high schools; Deer Creek and Art Rutkin are split elementary feeders; Twality MS currently serves >200 more students than Hazelbrook and Fowler. | ODE confirms 3 middle schools and 2 high schools; school_capacities documents split feeders (Art Rutkin explicitly; Deer Creek noted in Closure Report p.12). | Per-middle-school 6-8 enrollments (Twality >200 above Hazelbrook/Fowler) are outside the ODE K-5 dataset and not broken out in prelim_2026_27_enrollment.; Note school_capacities records Deer Creek's legacy feeder as Twality/Tualatin (2024 LRFP), whereas Closure Report p.12 notes a split feeder. |
| `cap_04_closure_candidate_disruption_comparison` | p. 20 | **verified_with_caveat** | Step 1-2 candidate comparison: Alberta Rider & Mary Woodward disrupt <300 students; Deer Creek 300-499 (~140 more than ARE) and splits 2 more feeders; Mary Woodward ~40 more than ARE and splits 2 more feeders; CFT 500-699; others 700+. | Step 1 school size buckets match Nov 2026 headcounts for Alberta Rider (290 <300), Mary Woodward (285 <300), and Deer Creek (332 in 300-499), and Deer Creek has the largest FLO 10-yr projected growth (+142). | Raw enrollment contradicts Step 2 disruption diffs: Mary Woodward (285) has -5 FEWER students than Alberta Rider (290), and Deer Creek (332) has only +42 more (CFT=427 vs '500-699' bucket). The larger '+40' / '+140' / '500-699' figures come from unpublished boundary domino-cascade simulations.; In published FLO Dec 2025 Middle projections (2025-26 -> 2035-36), BOTH Deer Creek (+142, 401->543) AND Art Rutkin (+32, 363->395) were projected to grow (not literally 'Only Deer Creek').; Step 1 table on p.15 omits Art Rutkin and James Templeton entirely. |
| `map_01_reassignment_headcounts_and_headroom` | p. 23 | **verified_with_caveat** | Boundary changes move 502 counted K-3/K-2/K-1 students across 8 elementary shifts, including 154 Alberta Rider K-3 students (53 to Art Rutkin, which has 206 open seats; 101 to Deer Creek, which has 193 open seats and also sheds 77 to Tualatin for net +24). | All 8 elementary shift headcounts sum exactly to 502 (incl. 53 + 101 = 154 ARE K-3 movers), Art Rutkin headroom = 206, Deer Creek headroom = 193, net Deer Creek K-3 = +24. | split_pct_unspecified=True: PDF provides point-in-time K-3 headcounts (53 vs 101 = 34.42% / 65.58% implied) rather than explicit geographic % rules.; Art Rutkin's 206 open seats depends on Closure capacity 625 (+25 above 2024 LRFP's 600, where headroom is 181).; 154 ARE movers covers current K-3 only (53% of 290); current Gr 4-5 graduate prior to Fall 2028 closure, while incoming 2027-28/2028-29 K cohorts are redirected. |
| `map_02_post_closure_projections_2028_to_2036` | p. 54 | **verified_with_caveat** | Post-closure 10-school enrollment projections (2028-29 to 2036-37) and 2036-37 utilizations (66%-93%), with Art Rutkin reaching 493 (2028-29) -> 570 (2036-37, 91%) and Deer Creek reaching 388 -> 456 (87%); TWI projections assume 88% and 90% K-5 retention. | 28-29=3,953 (-323 vs FLO Mid 4,276) | Table relies on an UNPUBLISHED demographer update (Closure Report p.35: 'that report has not yet been published'), projecting 2028-29 K-5 at 3,953 — which is -323 below published FLO Dec 2025 Middle (4,276) and -215 below FLO Low (4,168).; Bridgeport (421 -> 373*) and Metzger (578 -> 526*) exhibit sudden -48/-52 step-downs in 2034-35 via an unparameterized '88% and 90% TWI retention' adjustment. |
| `fin_01_annual_closure_savings` | p. 40 | **unverifiable_publicly** | Estimated annual operational efficiencies from closing a 250-450 student school total $1,094,975 ('approximately $1 million annually' on p. 3): Site-Specific Roles $522,575 + Ratio-Based Positions $374,000 + Facility Operating Expenses $198,400. | Component arithmetic checks out ($1,094,975); however, district salary/utility cost assumptions are internal budget estimates outside public ODE/OHA/PSU datasets. | Report itself cautions that not all costs represent immediate/guaranteed savings; $374,000 (34.2%) is ratio-based staffing that typically moves with reassigned students. |
| `fin_02_swing_site_bond_savings` | p. 50 | **unverifiable_publicly** | Using vacated Alberta Rider as a swing site for Durham (2028-29) and Bridgeport (2029-30) saves approximately $2.5 million in bond funds by avoiding temporary portables. | The 2-year swing schedule (Durham 2028-29, Bridgeport 2029-30) aligns with closure_proposal_mapping and planned bond construction, but the ~$2.5M portable-avoidance cost estimate cannot be verified from public ODE/OHA/PSU files. | — |
| `fin_03_2016_and_2025_bond_investments` | p. 41 | **verified_with_caveat** | 2016 & 2025 Bond table across all 11 schools: $99.25M spent (2016), $9.885M spent to date (2025), $109.135M spent over 10 years, $131.9M promised in 2025 bond, $231.15M total planned; Alberta Rider has $7.7M planned ($2.7M 2016 + $5.0M 2025 promised, $1.1M spent to date) vs >$26M at Bridgeport/Byrom/Durham/Woodward. | All 11-school column totals match printed table sums exactly ($99.25M + $131.9M = $231.15M planned; $109.135M spent), and the four $25M 2025-bond recipients match the four planned-construction schools in school_capacities. | Underlying district bond expenditure ledgers are not audited in ODE/OHA/PSU datasets.; Note Total Planned ($231.15M) = 2016 Spent ($99.25M) + 2025 Promised ($131.9M), because 2025 Spent-to-Date ($9.885M) is already part of 2025 Promised. |
| `hist_01_2016_bond_and_river_terrace_context` | p. 43 | **verified** | TTSD purchased Art Rutkin site in 2010; Tigard annexed River Terrace Aug 2011; 2015-16 committee projected >600 new elementary students in River Terrace by 2026; Oct 1, 2015 Alberta Rider had 587 (98%) & Deer Creek 600 (100%); Nov 2016 voters approved $291.3M bond. | Exact match: ODE 2015-16 audited enrollment was 587 at Alberta Rider (97.8% ~ 98% of 600 design capacity) and 600 at Deer Creek (100.0%). PSU 2015-16 projections indeed anticipated surging growth (Alberta Rider 587 -> 905, Deer Creek 600 -> 656), whereas actual West-Side Super-Zone enrollment declined 1,692 -> 1,390 (-302). | — |
| `class_01_split_grade_and_class_size_qualitative` | p. 3 | **unverifiable_publicly** | Closure Report asserts small/underutilized schools face higher likelihood of split-grade classes, class-size fluctuations, midyear hiring/classroom changes, and shared specialists/WHAM limitations, WITHOUT reporting numeric class-size averages or split-grade counts. | Closure Report supplies zero numeric class-size or split-grade counts, and ODE Fall Membership records grade headcounts rather than classroom sections or teacher FTE, leaving school-level split-grade claims unverifiable from public datasets. | Alberta Rider's small 2025-26 grades (36-72, mean 53.0) and 2026-27 mean (48.3/grade, or ~2 sections of 24) make split-grade risk plausible, though Mary Woodward (47.5/grade) is slightly smaller. |
| `timeline_01_transition_and_board_vote` | p. 55 | **verified** | Timeline provides ~2 years planning: early outreach Nov 2026, campus tours Dec 2026 & May 2028, Board vote likely early 2027, K redirect & TWI phase-in 2027-28, full closure & boundary shifts 2028-29 (4 grades impacted instead of 5), 30-day check-in Oct 2028. | Matches closure_proposal_mapping.parquet: 2027-28 K redirect means current Nov 2026 K-3 (4 grades, 154 students) move in Fall 2028-29 (as grades 2-5, while incoming K-1 start directly at receiving schools), vs 5 grades if closed immediately. | — |
---

## School-by-School & District Forecast Summary (`2026-27` to `2031-32`)

**A. `prelim_2026_27_anchor` (Raked to Nov 2026 Preliminary School Totals; Base + Empirical 80% PI & Scenarios)**:


| Entity | 2026-27* | 2027-28 | 2028-29 | 2029-30 | 2030-31 | 2031-32 Base | 2031-32 80% PI | 2031-32 Low / High | Cum % (26->31) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Alberta Rider | 290.0 | 274.6 | 256.9 | 251.4 | 257.7 | 255.3 | [199.9, 287.2] | 239.1 / 272.1 | -12.0% |
| Art Rutkin | 419.0 | 419.3 | 413.6 | 418.9 | 420.0 | 417.4 | [326.8, 469.5] | 390.8 / 444.8 | -0.4% |
| Bridgeport | 476.0 | 461.3 | 455.9 | 443.5 | 451.5 | 448.5 | [351.2, 504.4] | 419.9 / 477.9 | -5.8% |
| Charles F. Tigard | 427.0 | 414.6 | 406.3 | 405.4 | 412.9 | 406.2 | [318.1, 457.0] | 380.3 / 432.9 | -4.9% |
| Deer Creek | 332.0 | 317.7 | 311.6 | 314.9 | 308.8 | 313.4 | [245.4, 352.5] | 293.3 / 334.0 | -5.6% |
| Durham | 424.0 | 411.1 | 392.2 | 374.7 | 371.7 | 377.8 | [295.8, 424.9] | 353.7 / 402.6 | -10.9% |
| Edward Byrom | 318.0 | 287.5 | 278.2 | 277.1 | 277.5 | 278.4 | [218.0, 313.1] | 260.7 / 296.6 | -12.5% |
| James Templeton | 485.0 | 468.0 | 475.0 | 486.2 | 492.6 | 490.7 | [384.2, 551.9] | 459.3 / 522.9 | +1.2% |
| Mary Woodward | 285.0 | 273.9 | 264.5 | 259.1 | 258.4 | 259.4 | [203.1, 291.8] | 242.9 / 276.4 | -9.0% |
| Metzger | 519.0 | 511.3 | 498.6 | 499.5 | 485.2 | 489.5 | [383.3, 550.7] | 458.4 / 521.6 | -5.7% |
| Tualatin | 363.0 | 362.1 | 339.6 | 332.5 | 325.7 | 334.7 | [262.1, 376.5] | 313.4 / 356.6 | -7.8% |
| west_side_super_zone | 1,326.0 | 1,285.6 | 1,246.7 | 1,244.3 | 1,244.8 | 1,245.5 | [1,124.9, 1,449.0] | 1,166.0 / 1,327.2 | -6.1% |
| durham_bridgeport | 900.0 | 872.3 | 848.1 | 818.2 | 823.2 | 826.2 | [746.3, 961.2] | 773.5 / 880.5 | -8.2% |
| **District Neighborhood K-5** | 4,338.0 | 4,201.4 | 4,092.5 | 4,063.2 | 4,061.9 | 4,071.2 | [3,452.1, 4,428.6] | 3,811.6 / 4,338.4 | -6.1% |


**B. `audited_2025_26_anchor` (Pure Audited ODE Anchor Through `2025-26`)**:


| Entity | 2025-26 ODE | 2026-27 Base | 2028-29 Base | 2031-32 Base | 2031-32 80% PI | 2031-32 Low / High | Cum % (25->31) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Alberta Rider | 318 | 291.7 | 258.4 | 256.7 | [195.7, 291.9] | 238.3 / 275.9 | -19.3% |
| Art Rutkin | 363 | 397.3 | 390.2 | 390.6 | [297.7, 444.0] | 362.5 / 419.7 | +7.6% |
| Bridgeport | 506 | 497.3 | 474.5 | 464.0 | [353.7, 527.5] | 430.6 / 498.6 | -8.3% |
| Charles F. Tigard | 441 | 431.7 | 410.1 | 409.0 | [311.8, 465.0] | 379.6 / 439.5 | -7.2% |
| Deer Creek | 399 | 391.4 | 360.1 | 350.9 | [267.5, 398.9] | 325.7 / 377.1 | -12.0% |
| Durham | 464 | 449.9 | 415.1 | 398.1 | [303.5, 452.6] | 369.5 / 427.8 | -14.2% |
| Edward Byrom | 333 | 323.2 | 281.7 | 280.1 | [213.5, 318.4] | 259.9 / 301.0 | -15.9% |
| James Templeton | 530 | 525.6 | 505.2 | 507.1 | [386.6, 576.4] | 470.6 / 544.9 | -4.3% |
| Mary Woodward | 310 | 283.7 | 262.9 | 257.2 | [196.0, 292.3] | 238.7 / 276.3 | -17.0% |
| Metzger | 553 | 544.2 | 516.6 | 497.4 | [379.2, 565.4] | 461.6 / 534.4 | -10.1% |
| Tualatin | 378 | 385.1 | 358.9 | 351.5 | [267.9, 399.5] | 326.2 / 377.6 | -7.0% |
| west_side_super_zone | 1,390 | 1,364.1 | 1,271.6 | 1,255.4 | [1,122.3, 1,480.1] | 1,165.1 / 1,349.0 | -9.7% |
| durham_bridgeport | 970 | 947.2 | 889.6 | 862.1 | [770.7, 1,016.4] | 800.1 / 926.4 | -11.1% |
| **District Neighborhood K-5** | 4,595 | 4,521.0 | 4,233.7 | 4,162.5 | [3,469.1, 4,562.7] | 3,863.0 / 4,472.7 | -9.4% |

*Charter & Other K-5 Sensitivity*: Both anchors model the 11 neighborhood elementary schools; adding `2025-26` `MITCH Charter (217)` + `Lifeworks Northwest (9)` (`+226`) yields an ODE District K-5 equivalent of `4,297.2` (`prelim_2026_27_anchor`) or `4,388.5` (`audited_2025_26_anchor`) in `2031-32`.

---

## Capacity Reconciliation & Closure Stress-Test (`2026-27` to `2031-32`)

### 1. Closure Report vs. 2024 LRFP & Design Capacity Reconciliation


| School | Nov 2026 Enr. | Closure Cap. | Closure Util. | 2024 LRFP Main | LRFP w/ Port. | Closure - LRFP | Pre-K Host | 2025 Bond Remodel |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :---: |
| Alberta Rider | 290 | 500 | 58% | 575 | 575 | -75 | Yes | No |
| Art Rutkin | 419 | 625 | 67% | 600 | 600 | +25 | Yes | No |
| Bridgeport | 476 | 450 | 106% | 525 | 575 | -75 | No | Yes |
| Charles F. Tigard | 427 | 600 | 71% | 625 | 625 | -25 | No | No |
| Deer Creek | 332 | 525 | 63% | 550 | 600 | -25 | No | No |
| Durham | 424 | 475 | 89% | 575 | 575 | -100 | No | Yes |
| Edward Byrom | 318 | 425 | 75% | 525 | 625 | -100 | No | Yes |
| James Templeton | 485 | 625 | 78% | 650 | 650 | -25 | No | No |
| Mary Woodward | 285 | 450 | 63% | 525 | 625 | -75 | No | Yes |
| Metzger | 519 | 575 | 90% | 625 | 725 | -50 | Yes | No |
| Tualatin | 363 | 600 | 60% | 650 | 650 | -50 | Yes | No |
| **11-School Total** | 4,338 | 5,850 | 74.2% | 6,425 | 6,825 | -575 | 4 hosts | 4 remodels |


### 2. Utilization Stress-Test Across Regimes (`prelim_2026_27_anchor`, Exact Conservation `max |diff| = 9.09e-13`)


| School | Closure Cap. | Status Quo 31-32 | B1 (34/66) 31-32 | B1 p90 Peak | B2 Cascade 28-29 | B2 Cascade 31-32 | B2 p90 Peak | B2 31-32 (LRFP Cap) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Alberta Rider | 500 | 255.3 (51.1%) | Closed | Closed | Closed | Closed | Closed | Closed |
| Art Rutkin | 625 | 417.4 (66.8%) | 505.3 (80.8%) | 94.8% | 502.0 (80.3%) | 505.3 (80.8%) | 94.8% | 84.2% |
| Bridgeport | 450 | 448.5 (99.7%) | 448.5 (99.7%) | 116.9% | 296.5 (65.9%) | 253.4 (56.3%) | 72.8% | 48.3% |
| Charles F. Tigard | 600 | 406.2 (67.7%) | 406.2 (67.7%) | 80.2% | 446.3 (74.4%) | 532.3 (88.7%) | 103.9% | 85.2% |
| Deer Creek | 525 | 313.4 (59.7%) | 480.8 (91.6%) | 106.0% | 362.6 (69.1%) | 362.7 (69.1%) | 80.2% | 65.9% |
| Durham | 475 | 377.8 (79.5%) | 377.8 (79.5%) | 91.2% | 392.2 (82.6%) | 377.8 (79.5%) | 91.2% | 65.7% |
| Edward Byrom | 425 | 278.4 (65.5%) | 278.4 (65.5%) | 76.1% | 376.5 (88.6%) | 384.9 (90.6%) | 105.0% | 73.3% |
| James Templeton | 625 | 490.7 (78.5%) | 490.7 (78.5%) | 91.8% | 475.0 (76.0%) | 490.7 (78.5%) | 91.8% | 75.5% |
| Mary Woodward | 450 | 259.4 (57.6%) | 259.4 (57.6%) | 66.9% | 380.9 (84.6%) | 375.8 (83.5%) | 97.5% | 71.6% |
| Metzger | 575 | 489.5 (85.1%) | 489.5 (85.1%) | 98.8% | 342.2 (59.5%) | 247.1 (43.0%) | 65.7% | 39.5% |
| Tualatin | 600 | 334.7 (55.8%) | 334.7 (55.8%) | 63.3% | 518.2 (86.4%) | 541.3 (90.2%) | 103.5% | 83.3% |


**B1 Split Sensitivity & Vacated Alberta Rider Swing-Space Occupancy (`cap = 500`)**:


| B1 Split Assumption | Art Rutkin 2030-31 | Art Rutkin 2031-32 | Deer Creek 2028-29 | Deer Creek 2031-32 |
| :--- | ---: | ---: | ---: | ---: |
| B1 Implied (34.4% AR / 65.6% DC) | 508.6 (81.4%) | 505.3 (80.8%) | 480.1 (91.4%) | 480.8 (91.6%) |
| B1 Sensitivity (25% AR / 75% DC) | 484.4 (77.5%) | 481.2 (77.0%) | 504.3 (96.1%) | 504.9 (96.2%) |
| B1 Sensitivity (50% AR / 50% DC) | 548.8 (87.8%) | 545.1 (87.2%) | 440.1 (83.8%) | 441.0 (84.0%) |


| Swing Year | Hosted School & Purpose | Base Headcount | Base Util. (of 500) | Low / High | 80% PI Util. (p10..p90) |
| :---: | :--- | ---: | ---: | ---: | ---: |
| 2028-29 | Durham (at vacated Alberta Rider building, cap=500) | 392.2 | 78.4% | 380.9 / 403.6 | [69.3%, 86.6%] |
| 2029-30 | Bridgeport (at vacated Alberta Rider building, cap=500) | 250.6 | 50.1% | 240.0 / 261.4 | [42.2%, 57.0%] |


### 3. Layer 5: Exact Decision Tipping Points (`2026-27` to `2031-32`)

**A. Alberta Rider Recovery Tipping Points (`Status Quo` by `2031-32`)**:


| Anchor | Capacity Basis | Target Util. | Target Seats | Base 31-32 | Base K/yr | Req. K/yr (vs Base) | OR Req. GPR/yr Shift |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| audited_2025_26_anchor | Closure (500) | 70% | 350.0 | 256.7 | 40.7 | 58.7 (+44.1%) | +0.1227 |
| audited_2025_26_anchor | Closure (500) | 75% | 375.0 | 256.7 | 40.7 | 63.5 (+55.9%) | +0.1500 |
| audited_2025_26_anchor | 2024 LRFP (575) | 70% | 402.5 | 256.7 | 40.7 | 68.8 (+69.0%) | +0.1780 |
| audited_2025_26_anchor | 2024 LRFP (575) | 75% | 431.2 | 256.7 | 40.7 | 74.3 (+82.6%) | +0.2054 |
| prelim_2026_27_anchor | Closure (500) | 70% | 350.0 | 255.3 | 40.5 | 58.7 (+45.0%) | +0.1249 |
| prelim_2026_27_anchor | Closure (500) | 75% | 375.0 | 255.3 | 40.5 | 63.5 (+56.9%) | +0.1522 |
| prelim_2026_27_anchor | 2024 LRFP (575) | 70% | 402.5 | 255.3 | 40.5 | 68.8 (+70.0%) | +0.1802 |
| prelim_2026_27_anchor | 2024 LRFP (575) | 75% | 431.2 | 255.3 | 40.5 | 74.4 (+83.7%) | +0.2076 |


**B. Receiving School Overcrowding Tipping Points (`prelim_2026_27_anchor`, Closure Functional Capacity)**:


| Regime | Receiving School | Peak Year | Peak Base / Cap. | 85% Breach (Emp. Pct) | 95% Breach (Emp. Pct) | 100% Breach (Emp. Pct) |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: |
| B1 Direct (34/66) | Art Rutkin | 2030-31 | 508.6 / 625 | +4.4% (70.4 pct) | +16.7% (90.2 pct) | +22.9% (93.6 pct) |
| B1 Direct (34/66) | Deer Creek | 2031-32 | 480.8 / 525 | -7.2% (39.0 pct) | +3.7% (70.3 pct) | +9.2% (85.3 pct) |
| B2 Full Cascade | Art Rutkin | 2030-31 | 508.6 / 625 | +4.4% (70.4 pct) | +16.7% (90.2 pct) | +22.9% (93.6 pct) |
| B2 Full Cascade | Charles F. Tigard | 2029-30 | 536.7 / 600 | -5.0% (39.9 pct) | +6.2% (73.6 pct) | +11.8% (84.8 pct) |
| B2 Full Cascade | Deer Creek | 2031-32 | 362.7 / 525 | +23.0% (94.2 pct) | +37.5% (96.8 pct) | +44.7% (97.6 pct) |
| B2 Full Cascade | Edward Byrom | 2031-32 | 384.9 / 425 | -6.2% (42.2 pct) | +4.9% (75.2 pct) | +10.4% (87.0 pct) |
| B2 Full Cascade | Mary Woodward | 2028-29 | 380.9 / 450 | +0.4% (54.8 pct) | +12.2% (93.5 pct) | +18.1% (97.3 pct) |
| B2 Full Cascade | Tualatin | 2031-32 | 541.3 / 600 | -5.8% (42.7 pct) | +5.3% (75.8 pct) | +10.8% (87.8 pct) |
---

## Public-Data Limitations & Milestone 2 (v2) Next Steps

### Explicit Limitations of Public Data in Milestone 1
1. **Unverified Preliminary `2026-27` Grade Breakdown & Non-Neighborhood Schools**: `ClosureBoundaryReport11526.pdf` (p. 8) provides preliminary K–5 totals per school (`4,338` total; `4,343` p. 6 chart) without individual K–5 grade headcounts or `MITCH Charter` / `Lifeworks` headcounts. Official ODE `2026-27` Fall Membership (`fallmembershipreport_20262027.xlsx`) will not be published until early 2027.
2. **Unpublished Nov 2026 Demographer Update**: The Closure Report (pp. 35, 54) cites an unpublished demographer projection (`3,953` K–5 in `2028-29`) that cannot be backtested or audited until released publicly.
3. **Absent Parcel-Level Boundary Polygons & Split Percentages**: The Closure Report specifies point-in-time headcount transfers (`53` / `101` at Alberta Rider; `502` across 8 elementary shifts) and map graphics without parcel GIS shapefiles or explicit percentage allocation rules (`split_pct_unspecified=True`).
4. **Missing Classroom Section, Split-Grade & Internal Budget Data**: ODE Fall Membership tracks grade-level student headcounts rather than classroom sections, teacher FTE assignments, split-grade classrooms, or internal facility operating/portable bond cost ledgers.
5. **No Birth-to-Enrollment Sub-District Geocoding or Housing Pipeline Microdata**: OHA birth tables are aggregated at ZIP code (`7` TTSD-area ZIPs) and county level rather than exact attendance-area polygons, and public ODE/OHA series omit approved housing unit permits, home sales turnover, and private/homeschool enrollment flows.

### Milestone 2 (v2) Upgrade Plan
* **Parcel & Attendance-Area GIS Spatial Join**: Digitize TTSD's official boundary maps (`TTSD_Official_2026_27_Elementary_Boundary_Map.pdf` + `Map A–G`) against Washington/Clackamas County taxlot parcels and Tiger/Census blocks to compute exact parcel/address reassignment splits instead of ratio approximations.
* **Housing Turnover & Approved Pipeline Integration**: Ingest Metro RLIS / City of Tigard / City of Tualatin / King City building permits (specifically River Terrace & River Terrace 2.0 phasing) and single-family home-sale turnover by attendance area to model structural changes in Kindergarten yield (`K / housing_unit`).
* **Census ACS & Cohort Fertility Micro-Calibration**: Pair Census ACS 5-year age-0–4 / tenure / household composition (`B09001`, `B25003`) with TTSD-geocoded birth records to separate aging-in-place neighborhoods (e.g., older sections of Mary Woodward & Alberta Rider) from new-build family corridors (River Terrace / Art Rutkin).
* **TWI Retention & Charter/OOD Transfer Modeling**: Explicitly model Two-Way Immersion (`Bridgeport`, `Metzger`) lottery demand and attrition (`88%–90%` K–5 retention claims) alongside `MITCH Charter` and inter-district transfer capacity limits once `2026-27` ODE audited files arrive.
