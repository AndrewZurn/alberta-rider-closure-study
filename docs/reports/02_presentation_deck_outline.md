# Board & Community Presentation Deck Outline (12 Slides)

**Purpose:** Plain-language, board-ready 12-slide visual briefing accompanying [`01_executive_briefing_memo.md`](01_executive_briefing_memo.md) ahead of TTSD's expected early-2027 closure vote.

---

## Slide 1: The Core Question Before the TTSD Board
* **Recommended Visual / Table:** Title card + 3-number KPI summary strip (`4,338` Nov `2026-27` K–5; `290` AR vs. `285` Mary Woodward; `1,577` active Kingston Terrace units in Deer Creek).
* **Key Takeaways:**
  * Districtwide elementary enrollment declined `-16.1%` (`2019-20` to `2025-26`), prompting TTSD's Nov 2026 proposal (`Option 0`) to close 2005-built **Alberta Rider** (`290` students, `58%`) in `2028-29`.
  * **Mary Woodward** (`1979`, `285` students) actually serves `5` fewer students than Alberta Rider (`290`), yet reads `63%` vs. `58%` because Closure functional capacity sets Woodward to `450` vs. AR `500`.
  * Before permanently disposing of a `2005` building (`$50M+` replacement value), the Board must stress-test **active King City / River Terrace housing** and evaluate viable alternatives (`Options 1–5`).
* **Speaker Notes:** Thank the Board for tackling hard facility questions. Frame this analysis not as opposing fiscal stewardship, but as an independent public-data audit using ODE Fall Membership, OHA births, Census ACS, Washington/Clackamas RLIS taxlots, and FLO Analytics' own housing tables to test whether closing Alberta Rider solves—or worsens—west-side overcrowding.

---

## Slide 2: Historical Demographer Accuracy & Why Independent Calibration Matters
* **Recommended Visual / Table:** [`../figures/03_psu_vintage_spaghetti_and_bias.png`](../figures/03_psu_vintage_spaghetti_and_bias.png)
* **Key Takeaways:**
  * Across `11` historical PSU/FLO vintages (`40` audited `h=1..5` observations), **`100%` (`40/40`)** over-predicted enrollment (`+470.7` mean bias, `9.37%` WAPE, only `4/25` inside Low–High bands).
  * FLO Analytics cut audited error to **`2.63%` WAPE (`n=6`)**, yet its Dec 2025 forecast missed Nov `2026-27` enrollment (`4,338`) by `+185` (`Middle` `4,523`) and `+131` (`Low` `4,469`).
  * Our strictly causal `gpr_empirical_bayes` model cuts head-to-head ex-COVID error by **`44%`** (`5.31%` vs. `9.44%`) and bias by **`62%`**, with calibrated `50%` / `80%` empirical uncertainty intervals.
* **Speaker Notes:** Historically, demographers assumed growth that did not arrive; now, paradoxically, TTSD's *unpublished* Nov 2026 forecast drops `2028-29` enrollment to `3,953` (`-323` below FLO's Dec 2025 Middle forecast) without publishing its assumptions. Independently calibrated uncertainty bands prevent swinging from chronic over-optimism to irreversible under-building.

---

## Slide 3: Why Alberta Rider Declined—Split Impact vs. Retention (`GPR > 1.0`)
* **Recommended Visual / Table:** [`../figures/02_art_rutkin_superzone_decomposition.png`](../figures/02_art_rutkin_superzone_decomposition.png) & [`../figures/04_alberta_rider_gpr_profile.png`](../figures/04_alberta_rider_gpr_profile.png)
* **Key Takeaways:**
  * **49.8% Boundary Split (`109` of `219` audited loss):** Alberta Rider was the sole `2023-24` Art Rutkin donor; constant-boundary organic decline (`-20.5%`) closely tracked the West-Side Super-Zone (`-17.9%`) and District (`-16.1%`).
  * **No Chronic Family Outflow (`H5: refuted`):** Post-split continuing `K4->15` GPR is **`1.0050`** (pre-split ex-COVID `1.0307`) with **`92.5%` FLO resident capture**—families stay once enrolled.
  * Decline stems from small incoming Kindergarten classes (`38–50`) replacing large pre-split Grade 5 cohorts (`72–77`).
* **Speaker Notes:** Parents often hear that Alberta Rider is "emptying out." Audited ODE grade progression proves the opposite: once children enter Kindergarten at Alberta Rider, cohorts actually *gain* slightly through Grade 5. The drop came half from opening Art Rutkin and half from smaller incoming K cohorts.

---

## Slide 4: Two Housing Markets Inside One Boundary (`King City 55+` vs. `Bull Mountain`)
* **Recommended Visual / Table:** [`../figures/07_attendance_boundaries_and_acs_aging.png`](../figures/07_attendance_boundaries_and_acs_aging.png) & [`../figures/08_housing_turnover_and_prices_by_school.png`](../figures/08_housing_turnover_and_prices_by_school.png)
* **Key Takeaways:**
  * **Not "Frozen" Turnover (`H2: refuted`):** Alberta Rider ranks **`#1` of 11** in 5-yr existing-home resale turnover (`23.47%`) despite ranking `#1` in 65+ householders (`47.25%`).
  * **Bimodal Sub-Markets:** **`King City 55+`** (`707` SFR at `$406,250`, `29.8%` resale + `214` condos at `38.8%`) generates `~0` K–5 kids, while **`Bull Mountain`** (`1,240` SFR at `$760,000`) has **`63.9%`** built `1990-2009`.
  * Across TTSD (`n=10`), `1990-2009` buildout share is the `#1` predictor of K decline (`r = -0.806, p = 0.0049`).
* **Speaker Notes:** Our parcel-level audit of `31,375` Metro RLIS taxlots solves a major local puzzle: homes in Alberta Rider *are* selling briskly, but 36% of single-family homes and 97% of condos sit in age-restricted King City, while Bull Mountain's `1990–2009` homes are priced near `$760k` as original families age into high school and college.

---

## Slide 5: Active Housing Pipeline & Empirical Realization Rates (`2025-26` FLO Audit)
* **Recommended Visual / Table:** [`../figures/09_approved_housing_pipeline_and_sgr_yield.png`](../figures/09_approved_housing_pipeline_and_sgr_yield.png)
* **Key Takeaways:**
  * Tracking `68` FLO projects across 4 vintages (`2022-23..2025-26`) proves realization depends strictly on status: **`under_construction` = `36.87%/yr`** (`100%` delivered), **`approved_permitted` = `12.20%/yr`**, **`pre_application` = `0.71%/yr`**, **`long_range_concept` = `0.00%/yr`**.
  * Empirical `2025-26` FLO K–5 Student Generation Rates: Detached SF **`0.18`**, Market MF **`0.03`**, Income-Restricted MF **`0.18`**, and `2+BR` Income-Restricted **`0.36`** (`2x` SF!).
  * Of `3,784` active units, **`1,577`** sit inside **Deer Creek** (`1,186` Kingston Terrace Town Center UC + `366` approved SF) and **`814`** in **Art Rutkin**—vs. only `167` in Alberta Rider.
* **Speaker Notes:** We do not blindly accept developer concepts or pre-application wishlists. By auditing four years of FLO project tables, we apply proven completion rates and subtract historical `2016–2025` baseline building so we never double-count infill. Almost all real near-term excess growth sits right next door in Deer Creek.

---

## Slide 6: Non-Double-Counted `v2` Forecast (`2026-27` to `2031-32`)
* **Recommended Visual / Table:** [`../figures/10_v2_source_decomposition_2031_32.png`](../figures/10_v2_source_decomposition_2031_32.png)
* **Key Takeaways:**
  * Subtracting each zone's `2016–2025` SFR baseline (`225.2/yr` districtwide) adds **`+211.6`** excess K–5 students in `v2_Base` (`4,282.9` in `2031-32` vs. `v1` `4,071.2`).
  * **Alberta Rider adds `0.0` excess K–5** (remaining at `51.1%` in `v2_Base` Status Quo), confirming boundary adjustments—not waiting for infill—are required to rebalance it.
  * **Deer Creek adds `+176.6` excess K–5** (`332 -> 490.0`, **`93.3%`** in Status Quo; **`100.8%`** Aggressive), flipping the west side from slack to tight.
* **Speaker Notes:** Look at the source decomposition bars: cohort aging pulls district K–5 down by `-404`, while empirical retention (`+191`) and verified pipeline yield (`+212`) nearly offset that contraction—leaving District enrollment almost flat (`4,283`) by `2031-32`, with growth heavily concentrated in Deer Creek.

---

## Slide 7: Why TTSD's Proposed `Option 0 (B2 Cascade)` Fails the Stress Test
* **Recommended Visual / Table:** [`../figures/11_v2_housing_adjusted_capacity_stress_test.png`](../figures/11_v2_housing_adjusted_capacity_stress_test.png)
* **Key Takeaways:**
  * `Option 0 (TTSD B2)` transfers `864.0` gross students in `2028-29` (`8` shifts) and closes Alberta Rider permanently (`34.4%` Art Rutkin / `65.6%` Deer Creek).
  * Because Kingston Terrace sits in western King City (retained by Deer Creek), **Deer Creek breaches capacity across ALL `v2` scenarios: `100.5%` Conservative, `102.7%` Base, `110.7%` Aggressive, `115.5%` `p90`** (`55.4th` percentile breach!).
  * East-side cascade also pushes **Edward Byrom (`90.8%`)**, **Tualatin (`90.2%`)**, and **Charles F. Tigard (`89.4%` peak)** into `>=85%` pressure while dropping TWI-only **Bridgeport (`56.3%`)** and **Metzger (`44.6%`)** below `65%`.
* **Speaker Notes:** Why did TTSD's report show Deer Creek comfortable? First, their unpublished model projects `323` fewer students than FLO Dec 2025; second, routing Kingston Terrace while absorbing 66% of Alberta Rider fills Deer Creek past 100% by 2031, forcing portables or *another* boundary redraw within 3–4 years.

---

## Slide 8: Policy Options `0–5` Head-to-Head Utilization (`2031-32`)
* **Recommended Visual / Table:** [`../figures/12_policy_options_scorecard_2031_36.png`](../figures/12_policy_options_scorecard_2031_36.png) (Panel A)
* **Key Takeaways:**
  * **`Option 1 (West Redraw)`**: Moves just `141.8` students (`0` east shifts), balancing West Side cleanly (`AR 70.5%`, `Art 70.7%`, `DC 65.1%`, `MW 69.0%`).
  * **`Option 1b (+ East TWI Relief)` & `Option 2 (Swing + Reopen)`**: Achieve **`0` schools `>=95%`** and **`0` schools `>=100%`** across the entire 11-school district (`AR 77.6%`, `DC 68.1%`, `Art 70.7%`, `MW 83.5%`, `Byrom 90.8%` peak).
  * **`Option 3a (50/50 + 75 DC Portables + B2)`** leaves Art Rutkin at **`91.2%` (`98.2%` Agg / `102.5%` p90)** and Deer Creek at `95.1%` permanent (`83.3%` w/ portables); **`Option 3b` (no B2)** pushes DC to **`102.9%` even with portables (`117.6%` perm)**.
* **Speaker Notes:** Panel A makes the choice stark: every permanent AR closure option either breaks Deer Creek (`0`, `3b`, `5B`) or pushes both Art Rutkin and Deer Creek into the 90s (`3a`, dependent on portables). Keeping Alberta Rider with a smart west-side redraw keeps all 4 west schools in the 65%–84% sweet spot.

---

## Slide 9: Split-Grade Classroom Reality & Section Efficiency (`2031-32`)
* **Recommended Visual / Table:** [`../figures/13_split_grade_and_long_range_2036.png`](../figures/13_split_grade_and_long_range_2036.png) (Panel A)
* **Key Takeaways:**
  * **Zero small grades `<38` students** occur in `2031-32 v2_Base` under *any* option (`Status Quo` or `Options 0–5`).
  * **`Option 1b` & `Option 2`** require **`200`** single-grade sections (`<=25/class`, mean **`21.41`**)—virtually indistinguishable from `Option 0`'s **`198`** sections (`21.63` avg), while cutting schools over functional rooms from **`2` (`Option 0`: DC +3, Byrom +1) down to `1` (`Byrom +1`)**.
  * Pure `Option 1` (without East TWI relief) avoids East moves but shows higher split-grade pressure (`42.0`, `207` sections) due to `51–62` cohort remainders at 4 smaller schools.
* **Speaker Notes:** A major justification for closing Alberta Rider is avoiding split-grade classes. Yet by 2031-32, not a single school has a sub-38 grade cohort in any option, and Option 1b achieves the exact same ~21.4 average class size as Option 0 with *fewer* classrooms overflowing building capacity.

---

## Slide 10: True 10-Year Site+Bond Economics vs. `$50M+` Replacement Risk
* **Recommended Visual / Table:** [`../figures/12_policy_options_scorecard_2031_36.png`](../figures/12_policy_options_scorecard_2031_36.png) (Panels B1 & B2)
* **Key Takeaways:**
  * **Decomposing TTSD's `$1.095M/yr` (p. 40):** `$374,000/yr` (`34.2%`) is student-following ratio staffing; true site+facility savings are **`$720,975/yr`** (`$522,575` site + `$198,400` facility, offset during 2 swing years).
  * **Net 10-Yr Value Ex-Replacement:** `Option 0` nets **`+$7.44M`** (`$6.09M` op + `$2.50M` swing - `$1.15M` DC portable risk); `Option 3a` nets **`+$8.59M`**; **`Option 2`** nets **`+$2.05M`** after `$1.5M` reopening friction.
  * **Asset Asymmetric Risk:** Permanent disposal risks **`$50.0M+`** replacement capital (`Art Rutkin` build benchmark); **`Option 4` (Close MW)** fails via **`-$25.0M`** stranded 2025 bond exposure (`-$18.51M` net) and `+2` split feeders.
* **Speaker Notes:** Saving `$7.4M` over a decade looks attractive only until you compare it to the `$50M+` cost of replacing a 2005 elementary school when River Terrace 2.0 and Kingston Terrace build out. Meanwhile, Option 2 captures the `$2.5M` portable bond avoidance while keeping the `$50M` building on the district's books.

---

## Slide 11: Extended `2036-37` Outlook (`River Terrace 2.0` + `Kingston Terrace Concept`)
* **Recommended Visual / Table:** [`../figures/13_split_grade_and_long_range_2036.png`](../figures/13_split_grade_and_long_range_2036.png) (Panel B) & [`../figures/12_policy_options_scorecard_2031_36.png`](../figures/12_policy_options_scorecard_2031_36.png) (Panel C)
* **Key Takeaways:**
  * West-Side 4-school enrollment (`RT 2.0` `3,000–4,500` + `KT` `2,000–2,500` at empirical `0.12–0.15` SGR) reaches **`1,521` (`Low`)**, **`1,674` (`Base`)**, and **`2,001` (`High`)** by `2036-37`—vs. TTSD p. 54's `1,361`.
  * **Without Alberta Rider (`1,600` cap):** West Side falls into **`-74` seat deficit (`104.6%`)** in `Base` and **`-401` seat deficit (`125.1%`)** in `High`, with **`4,200` concept units (`~567` K–5)** still unbuilt post-2036!
  * **With Alberta Rider (`2,100` cap):** West Side holds **`+426` (`79.7%`)** headroom in `Base` and **`+99` (`95.3%`)** in `High`, absorbing urban growth cleanly without emergency bond construction.
* **Speaker Notes:** Long-range planning must look past a temporary 2028 trough. Tigard and King City's planned expansion adds `5,000–7,000` more homes beyond today's active pipeline. Closing a `500`-seat `2005` school directly in the growth corridor guarantees a seat deficit before buildout is even halfway done.

---

## Slide 12: Recommended Action Plan & Transparency Checklist Before Early-2027 Vote
* **Recommended Visual / Table:** Decision Matrix (`Option 1b` Primary / `Option 5A` Conditional / `Option 2` Swing-Reopen) + Link to [`04_technical_questions_for_ttsd.md`](04_technical_questions_for_ttsd.md).
* **Key Takeaways:**
  * **Preferred Path (`Option 1b` or `Option 5A -> 1b`):** Keep all 11 schools open; pair `65%–75%` Kingston Terrace routing to Alberta Rider with East-side TWI relief (`0` schools `>=95%`), or delay closure vote to `2029-30` pending actual KT closings & audited `2026-27` ODE counts.
  * **Swing-Bond Option (`Option 2`):** If `$2.5M` portable avoidance is required in `2028–30`, adopt a binding commitment to retain AR ownership and reopen in `2030-31`.
  * **8 Pre-Vote Transparency Requests:** Release unpublished `3,953` / `DC 456` forecast, reconcile p. 5 OHA birth gap (`~300`), publish parcel maps & TWI `88%/90%` rules, and retain AR deed stewardship.
* **Speaker Notes:** We ask the Board to pause permanent closure of Alberta Rider ahead of the early-2027 vote, publish the underlying 2026 forecast and parcel-level assumptions, and adopt either Option 1b (west-side boundary balance + TWI relief) or Option 5A/Option 2 so TTSD preserves its newest west-side facility for the growth already breaking ground.
