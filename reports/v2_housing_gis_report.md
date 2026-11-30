# Tigard-Tualatin SD 23J (TTSD) Milestone 2 (v2) Report: GIS Boundaries, Housing Turnover & Pipeline Stress-Test

**Scope**: Independent Milestone 2 spatial-demographic integration (`2026-27` attendance boundaries, `2020` Census DHC block weights, `2024` ACS 5-Year profiles, `31,375` Metro RLIS taxlot parcels, `4`-vintage FLO residential development audit, non-double-counted `2026-27` to `2031-32` v2 forecast, and housing-adjusted capacity stress-test).  
**Tracked Public Dataset**: `103` SHA-256 verified files in [`data/manifest.json`](../data/manifest.json) (`24` new Milestone 2 Census/GIS/RLIS files: `19` Census + `5` GIS/Housing alongside `79` Milestone 1 files).  
**Milestone 1 Baseline**: [`reports/v1_audit_and_baseline.md`](v1_audit_and_baseline.md) (preserved intact).

---

## Executive Summary: How Milestone 2 Changes (and Preserves) Milestone 1 Conclusions

1. **Alberta Rider's Decline Is Driven by Two Distinct Sub-Markets & `1990-2009` Cohort Aging—Not "Frozen" Turnover, and Not Rescued by New Housing**:
   - Alberta Rider ranks **#1 of 11** in `2024` ACS householders age 65+ (**47.25%** vs. TTSD **31.09%**) and **#11 of 11** in households with children under 18 (**18.39%** vs. TTSD **28.40%**), yet ranks **#1 of 11** in 5-year existing-home SFR resale turnover (**23.47%** vs. District **19.89%**).
   - Parcel decomposition resolves that paradox: Alberta Rider mixes **`King City 55+`** (`707` SFR at **$406,250**, **29.84%** 5-yr resale + `214` condos at **38.79%** turnover generating `~0` K–5 students) with **`Bull Mountain`** (`1,240` SFR at **$760,000**, **63.86%** built `1990-2009`, **19.84%** 5-yr resale).
   - Under `v2_Base`, Alberta Rider's `167` active pipeline units yield **8.4** gross K–5 students (`2027-2031`), which falls below its `2016-2025` baseline (`14.7` SFR/yr) for **0.0** incremental excess yield. Status Quo `2031-32` utilization remains **51.1%** (`v1_Base`: **51.1%**; `v2_Aggressive`: **51.8%**; `v2_Base p90`: **57.4%**).

2. **District K–5 Enrollment Stabilizes Much Closer to Flat Once Kingston Terrace Construction Is Layered In—Without Double-Counting Baseline Completions**:
   - In v1 (`v1_Base`), District Neighborhood K–5 declined from `4,338` (`2026-27` prelim) to **4,071.2** (`-266.8`, `-6.1%`).
   - Subtracting each zone's `2016-2025` Metro RLIS annual SFR completion baseline (`225.2` SFR/yr districtwide) from empirical-pace FLO buildouts adds **+211.6** non-double-counted K–5 students (`284.3` gross) in `v2_Base`, lifting `2031-32` District Neighborhood K–5 to **4,282.9** (`-55.1` / `-1.3%`; `80%` PI `[3,631.6, 4,658.8]`), spanning **4,260.8** (`Conservative`) to **4,379.1** (`Aggressive`, incl. `72.9` tagged concept students) and **4,164.2** (`Symmetric Slowdown`).

3. **Critical Policy Reversal on Closure Receiving Capacity: Kingston Terrace Turns Deer Creek into TTSD's Primary Bottleneck**:
   - In v1, Deer Creek appeared comfortably below capacity in Status Quo (**59.7%**) and in `Regime B2` (**69.1%**), peaking only in `Regime B1` (**91.6%**).
   - Once Deer Creek's `1,577` active units (`1,186` Kingston Terrace Town Center UC + `366` approved SF) are modeled against its quiet `9.5` SFR/yr historical baseline (**+176.6** excess K–5 in `v2_Base`), Deer Creek surges by `2031-32` to **93.3%** under `Regime A (Status Quo)` (**100.8%** `Aggressive`), **125.2%** under `Regime B1 (Direct 34/66)`, and **102.7%** under `Regime B2 (Full Cascade)` (with western King City pinned to Deer Creek; `100%` Closure breach at the `55.4th` empirical percentile). Any closure plan must account for Kingston Terrace—either via the eastern `B2` Tualatin offload (already insufficient to prevent `>100%` at Deer Creek in `2031-32` without a second phase boundary) or deeper west-side re-balancing.

| Key Metric | Milestone 1 (v1 Base) | Milestone 2 (v2 Base) | v2 Range / Sensitivity |
| :--- | ---: | ---: | :--- |
| District Neighborhood K-5 (`2031-32`) | 4,071.2 (-266.8) | 4,282.9 (-55.1) | 4,260.8 .. 4,379.1 (Sym: 4,164.2) |
| Alberta Rider Status Quo (`2031-32`, cap 500) | 255.3 (51.1%) | 255.3 (51.1%) | Agg: 51.8% \| p90: 57.4% |
| Deer Creek Status Quo (`2031-32`, cap 525) | 313.4 (59.7%) | 490.0 (93.3%) | Agg: 100.8% \| p90: 105.0% |
| Deer Creek Regime B1 Direct (`2031-32`, cap 525) | 480.8 (91.6%) | 657.4 (125.2%) | Agg: 133.2% \| p90: 140.9% |
| Deer Creek Regime B2 Cascade (`2031-32`, cap 525) | 362.7 (69.1%) | 539.3 (102.7%) | Agg: 110.7% \| Prop. Sens: 90.0% (Tualatin 101.3%) |
| Art Rutkin Regime B1/B2 (`2031-32`, cap 625) | 505.3 (80.8%) | 530.0 (84.8%) | Agg: 91.8% \| p90 pk (`30-31`): 99.4% |

---

## Answers to Milestone 2 Research Questions (Q6 & Q7)

### Q6. Housing Turnover, Home Prices, Cohort Aging-in-Place & the Bimodal Alberta Rider Discovery

* **Question**: *Do Metro RLIS parcel turnover, home prices, housing vintage, and 2024 ACS household demographics explain why Alberta Rider K–5 enrollment fell `-46.0%` (`2019-20` to `2026-27` prelim), and which mechanism—aging-in-place, low turnover ("frozen homes"), price barriers, `1990-2009` cohort maturation, or family outflow—best fits cross-school evidence?*
* **Direct Answer**:
  1. **Aging Concentration Confirmed (`H1: supported`), Low Turnover Refuted (`H2: refuted`)**: Alberta Rider leads all 11 schools in ACS householders age 65+ (**47.25%**, rank `#1`) and age 55+ (**62.19%**, rank `#1`), and ranks last in households with children `<18` (**18.39%**, rank `#11`). Yet Alberta Rider's SFR stock is **not frozen**: it ranks **`#1` of 11** in 5-year existing-home resale turnover (**23.47%** vs. District **19.89%**) and **`#3` of 11** in total 5-year SFR turnover (**25.27%**). Across all 11 schools, 5-year resale turnover correlates *positively* with 65+ share (**Spearman `ρ = +0.855`, `p = 0.0008`**) and fails to predict Kindergarten growth (`n=10`, `r = -0.149`, `p = 0.681`).
  2. **The Bimodal "Two Housing Stocks" Discovery Explains the Price Paradox (`H3: partially_supported`)**: At the zone-wide average, Alberta Rider appears mid-pack in sale price (**$599,000**, rank `#8` vs. District **$630,000**). Disaggregating by city/sub-market reveals two starkly different worlds inside one boundary:
     - **`King City 55+ Senior Core`** (`707` SFR, `36.3%` of AR SFR, median built `1967`, `1,144` sq ft, **$406,250** sale price, **29.84%** 5-yr resale + `214` MFR condos at **$229,000** and **38.79%** 5-yr turnover): rapid senior-to-senior recycling that generates virtually zero K–5 children.
     - **`Bull Mountain (Tigard + Unincorporated)`** (`1,240` SFR, `63.7%` of AR SFR, median built `2002`, `3,020` sq ft, **$760,000** sale price, **63.86%** built `1990-2009`, **19.84%** 5-yr resale): family-eligible homes priced near Art Rutkin (`$800k`) and above Mary Woodward (`$675k`), creating a real affordability barrier for young Kindergarten families once age-restricted King City is separated.
  3. **`1990-2009` Buildout Cohort Aging-Out Is the Strongest Cross-School Predictor (`H4: supported`, `H5: refuted`)**: Across non-Art-Rutkin schools (`n=10`), `% SFR built 1990-2009` strongly predicts steeper `2019-25` Kindergarten decline (**`r = -0.806`, `p = 0.0049`**; **`ρ = -0.794`, `p = 0.0061`**) and post-split `2023-25` K decline (`n=6` boundary-stable **`ρ = -0.943`, `p = 0.0048`**). Meanwhile, chronic enrolled-student outflow (`H5`) remains **refuted**: Alberta Rider's post-split `K4->15` GPR is **1.0050** (`#6` of 11), confirming small incoming K cohorts (`38–50`) replacing graduating Grade 5 classes (`72–77`) rather than mid-elementary attrition.

### Q7. Approved Housing Pipeline, Non-Double-Counting & Cascade Capacity Re-Evaluation

* **Question**: *How many K–5 students will TTSD's `2025-26` residential development pipeline plausibly generate through `2031-32` without double-counting baseline historical construction, and how does housing-adjusted demand reshape Alberta Rider, Deer Creek, Art Rutkin, and the Closure cascade?*
* **Direct Answer**:
  1. **Empirical Realization & SGR Reality Check (`student_generation_rates` + `flo_pipeline_realization_audit`)**: FLO Analytics' `2025-26` list tracks **`4,284`** active remaining units (`3,784` ex-Sears `500`: `1,950` SF, `1,834` MF) plus `2` unannexed concept ranges (`River Terrace 2.0` `3,000–4,500`; `Kingston Terrace` concept `2,000–2,500`). Across 4 audited FLO vintages (`2022-23..2025-26`), empirical realization drops sharply by status: **`under_construction` = 36.87%/yr** (`100%` delivered units), **`approved_permitted` = 12.20%/yr** (`57.9%` delivered; `26.3%` stalled), **`pre_application` = 0.71%/yr** (`6.3%` delivered; `50.0%` stalled/dropped), and **`long_range_concept` = 0.00%/yr**. Meanwhile, `2025-26` empirical K–5 SGRs average **0.18** for detached SF, **0.12** for attached SF, **0.03** for market-rate MF, and **0.18** for income-restricted MF (**0.36** for `2+BR` income-restricted units—`2x` detached SF).
  2. **Non-Double-Counted `2027-2031` K–5 Yield**: Applying empirical status absorption, deducting pre-Fall 2026 completions (`313.5` units / `22.7` K–5, including Spring 2026 `Montage Apartments`), and subtracting each zone's `2016-2025` Metro RLIS SFR baseline (`225.2` SFR/yr) concentrates `v2_Base` incremental K–5 growth almost entirely in **`Deer Creek` (+176.6)**, **`Art Rutkin` (+24.8)**, **`Metzger` (+9.4)**, and **`Edward Byrom` (+0.9)**—while **`Alberta Rider` (`0.0`)** and **`Durham` (`0.0`, `73.9%` pre-app vs `17.9` SFR/yr baseline)** add zero Base excess yield.
  3. **Capacity Shift Under `A`, `B1`, and `B2`**: Housing does not fix Alberta Rider (**51.1%** Base / **51.8%** Aggressive), keeps Art Rutkin below `100%` across all regimes (**70.7%** A, **84.8%** B1/B2 in `2031-32`; **99.4%** p90 peak in `2030-31`), and pushes **Deer Creek** into **`>100%` breach risk across all post-closure options** (**93.3%** Status Quo, **125.2%** `B1`, **102.7%** `B2` with west King City pinned to Deer Creek).

---

## 1. GIS Boundary Georeferencing QC & 2024 ACS 5-Year School Profiles

### Boundary Extraction, Affine Georeferencing & TIGER Omission Audit

* **Source Vector Digitization**: Extracted all 13 filled elementary boundary polygons from `TTSD_Official_2026_27_Elementary_Boundary_Map.pdf`, resolving nested wrappers (`Curve 1137` and `Curve 1215`) cleanly into the 11 canonical `2026-27` attendance zones (`src/ttsd_forecast/spatial/boundaries.py`).
* **Least-Squares Affine Accuracy (`EPSG:2913`)**: Fitted across **`14`** outer-boundary geometric landmarks against `metro_rlis_ttsd_district.geojson`, achieving **`59.90 m` RMSE** (max residual **`93.22 m`**, beating similarity reference `76.70 m` and PDF cartographic schoolhouse icon offsets of `179.48 m`).
* **Authoritative Clip Selection (`Metro RLIS` vs. Census TIGER `4112240`)**: Census TIGER `tl_2024_41_unsd.zip` (`GEOID=4112240`, `62.242 sq km`) omits a **`1.547 sq km` northwest segment containing `Mary Woodward Elementary School` itself** (`nces_inside_census_unsd_4112240 = False`, `99.6 m` outside `4112240`), whereas `metro_rlis_ttsd_district.geojson` (`64.408 sq km`) matches TTSD's official boundary map and contains **all `11/11` NCES elementary schools** (`10/10` Metro RLIS elementary points; `126.0 m–731.8 m` inside borders).
* **Exact Partition Topology**: Pre-clip polygon sum (`62.4985 sq km`) deviated `-2.9647%` from Metro RLIS (`+0.4123%` vs. Census UNSD). After snapping to Metro RLIS via Voronoi gap assignment, post-clip sum is **`64.408014 sq km`** (`0.000000%` diff, total overlap `4.3e-05 sq m`, uncovered gap `1.7e-05 sq m`).

### 2020 DHC Block Crosswalk & 2024 ACS 5-Year School Profiles (with MOE/CV & Edge Sensitivity)

* **2020 DHC Spatial Weighting Guardrail**: `or2020.dhc.zip` Oregon state total was verified at `4,237,256` across `130,807` blocks (`2,164/2,164` TTSD bbox blocks matched). The `block_to_school_crosswalk` contains **`1,378`** block-school rows (`1,139` intersecting blocks, `212` internally split blocks, and `426` unique blocks [`665` rows] within `100 m` of an internal boundary). Per `dhc_2020_usage_note`, 2020 DHC age bands are used strictly for spatial block-population weighting within split block groups, `2020-25` capture benchmarking, and household baselines—**never** as future `2026-32` Kindergarten projections.
* **Tract Fallback & Official TTSD Benchmark**: Block-group suppression in `B19013` (`3` BGs) and `B25077` (`7` BGs; `5` school-zone fallback occurrences) was resolved via tract fallback with zero missing tracts. Official TTSD Census UNSD benchmark (`9700000US4112240`) totals **`85,054 ± 1,602`** (`4,027 ± 429` age 5–9, CV **6.48%**), whereas the 11 Metro RLIS zones sum to **`91,521`** ACS (`92,830` DHC) because Metro RLIS includes NW Mary Woodward and south Tualatin/Byrom neighborhoods omitted by TIGER `4112240`.
* **MOE/CV Reliability Flags (`CV > 30%`) & Edge Sensitivity**: Age 5–9 CV exceeds `30%` in **`Art Rutkin` (49.07%)**—where 2020 DHC weights pre-date River Terrace buildout—and **`Metzger` (30.41%)**, while small sub-bins (`moved 2023+`, `built 2020+`) trigger `CV > 30%` across most zones. Internal boundary-edge sensitivity (`max % shift` across `>=5%` split blocks) is largest in compact/split zones (`Charles F. Tigard` `64.49%`, `Art Rutkin` `64.32%`, `Tualatin` `63.58%`, `Alberta Rider` `62.53%`), motivating exact parcel-point taxlot joins in Section 2.


| Zone / Benchmark | Area (km²) | 2020 DHC Pop | 2024 ACS Pop (±MOE) | Age 5-9 (±MOE) | Age 5-9 CV>30% | HH 65+ | HH 55+ | HH Kids <18 | Owner Occ. | Edge Max Shift |
| :--- | ---: | ---: | ---: | ---: | :---: | ---: | ---: | ---: | ---: | ---: |
| Alberta Rider | 2.96 | 6,516 | 5,953 ± 580 | 266 ± 120 | No (27.5%) | 47.25% | 62.19% | 18.39% | 70.2% | 62.5% |
| Art Rutkin | 4.11 | 1,151 | 1,124 ± 230 | 47 ± 38 | Yes (49.1%) | 13.83% | 38.43% | 40.10% | 86.7% | 64.3% |
| Bridgeport | 7.25 | 9,524 | 8,854 ± 839 | 394 ± 136 | No (21.0%) | 24.67% | 41.61% | 23.21% | 41.3% | 15.1% |
| Charles F. Tigard | 4.97 | 8,661 | 8,615 ± 871 | 437 ± 164 | No (22.8%) | 22.21% | 42.17% | 33.61% | 69.5% | 64.5% |
| Deer Creek | 7.02 | 9,725 | 10,488 ± 1,016 | 641 ± 165 | No (15.7%) | 32.75% | 48.16% | 34.11% | 67.1% | 29.3% |
| Durham | 8.84 | 8,186 | 8,268 ± 687 | 407 ± 157 | No (23.5%) | 30.40% | 44.36% | 28.21% | 58.2% | 39.6% |
| Edward Byrom | 5.56 | 8,519 | 8,861 ± 793 | 434 ± 119 | No (16.7%) | 24.32% | 44.49% | 36.07% | 75.6% | 58.1% |
| James Templeton | 6.05 | 14,006 | 13,371 ± 1,300 | 538 ± 180 | No (20.3%) | 43.53% | 60.01% | 22.02% | 58.5% | 29.4% |
| Mary Woodward | 6.26 | 9,936 | 10,468 ± 937 | 577 ± 123 | No (13.0%) | 20.96% | 43.16% | 37.69% | 80.1% | 42.5% |
| Metzger | 4.95 | 9,606 | 9,216 ± 1,231 | 371 ± 186 | Yes (30.4%) | 27.25% | 40.18% | 27.84% | 62.3% | 34.1% |
| Tualatin | 6.43 | 6,999 | 6,303 ± 623 | 366 ± 101 | No (16.8%) | 22.34% | 37.41% | 29.17% | 53.2% | 63.6% |
| Tigard-Tualatin SD 23J (ACS Benchmark) | 62.24 | 87,667 | 85,054 ± 1,602 | 4,027 ± 429 | No (6.5%) | 31.09% | 47.01% | 28.40% | 60.8% | — |


![Georeferenced 2026-27 Elementary Boundaries, ACS Aging & 1990-2009 Stock](figures/07_attendance_boundaries_and_acs_aging.png)


---

## 2. Metro RLIS Taxlot Stock, Valuation, Turnover & Formal 5-Hypothesis Evaluation

### Spatial Join, Multi-Account Reconciliation & Schema Audit (`housing_stock_and_turnover`)

* **Parcel Spatial Join (`EPSG:2913`)**: From `69,123` bounding-box taxlots, **`31,375`** lie strictly inside the TTSD 11-zone partition (`Washington = 30,614` across all 11 schools; `Clackamas = 761` exclusively in `Bridgeport`; `Multnomah = 0` inside TTSD).
* **Multi-Account Reconciliation & Empty-Tract Filtering**: Excluded **`1,291`** empty zero-value common-area tracts (`BLDGSQFT==0 & TOTALVAL==0 & YEARBUILT==0`), leaving `30,084` valid parcels. Joining `360` inside-TTSD additional records (`301` unique `TLID`s, zero `PRIMACCNUM` overlap with `300` `HAS_MANY` primary rows) recovered **`30`** non-res-to-SFR CLT/exempt parcels (`27 PUB + 2 COM + 1 BLANK`), **`18`** `YEARBUILT` records, and **`5`** arm's-length sales without double-counting—yielding **`24,562` SFR** (`101=24,382`, `191=167`, `707 MHP=13`) and **`2,319` MFR** (`102 condos=2,102`, `701=186`, `232=27`, `781=4`) parcels.
* **`SALEDATE` & Arm's-Length Audit**: `28,404` valid `YYYYMM` dates (`2,970` blank, `0` malformed, `1` out-of-range year clamped); arm's-length sales (`SALEPRICE >= $50,000`) are separated cleanly from `$0`/non-arm's-length transfers (`1,282` SFR total).
* **RLIS vs. 2024 ACS Cross-Validation (`n=11`)**: `median_sale_price_2022_2025` vs. ACS `B25077` (`r = +0.904`, `ρ = +0.927`, `p < 0.001`); `% SFR built 1990-2009` vs. ACS `B25034` (`r = +0.897`, `ρ = +0.936`, `p < 0.001`); 5-yr resale turnover vs. ACS `65+` (`r = +0.811`, `ρ = +0.855`, `p = 0.0008`); ACS `65+` vs. `HH w/ kids <18` (`r = -0.792`, `ρ = -0.782`, `p = 0.0045`).


| Zone | SFR | MFR | Med. YB | 90-09 SFR | 16-25 SFR (Avg/yr) | 20-25 Avg/yr | Med. Mkt Val | 22-25 Sale Price | 5-Yr Total Turn. | 5-Yr Resale Turn. |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Alberta Rider | 1,947 | 220 | 1992 | 41.4% | 147 (14.7/yr) | 8.33 | $638,860 | $599,000 (n=383) | 25.27% | 23.47% |
| Art Rutkin | 734 | 24 | 2022 | 26.2% | 507 (50.7/yr) | 65.83 | $761,050 | $800,000 (n=317) | 46.87% | 12.53% |
| Bridgeport | 1,636 | 318 | 1987 | 30.6% | 115 (11.5/yr) | 5.50 | $671,179 | $725,000 (n=226) | 18.46% | 16.93% |
| Charles F. Tigard | 2,593 | 32 | 1979 | 30.1% | 129 (12.9/yr) | 14.83 | $575,600 | $612,500 (n=373) | 19.67% | 18.36% |
| Deer Creek | 2,425 | 166 | 1994 | 58.9% | 95 (9.5/yr) | 4.17 | $587,700 | $585,000 (n=415) | 23.38% | 23.09% |
| Durham | 2,099 | 205 | 1989 | 37.5% | 179 (17.9/yr) | 9.83 | $558,750 | $600,850 (n=372) | 23.30% | 21.25% |
| Edward Byrom | 2,461 | 139 | 1984 | 38.9% | 5 (0.5/yr) | 0.00 | $583,650 | $631,250 (n=380) | 20.89% | 20.89% |
| James Templeton | 3,098 | 439 | 1978 | 18.5% | 165 (16.5/yr) | 10.33 | $550,320 | $576,000 (n=537) | 22.98% | 21.89% |
| Mary Woodward | 3,728 | 114 | 1997 | 49.3% | 724 (72.4/yr) | 77.17 | $665,610 | $675,000 (n=803) | 27.92% | 17.57% |
| Metzger | 2,475 | 310 | 1977 | 21.5% | 147 (14.7/yr) | 9.67 | $544,390 | $550,000 (n=341) | 19.96% | 18.46% |
| Tualatin | 1,366 | 352 | 1998 | 49.8% | 39 (3.9/yr) | 1.00 | $605,510 | $639,000 (n=198) | 20.42% | 19.99% |
| TTSD District Total | 24,562 | 2,319 | 1990 | 36.9% | 2,252 (225.2/yr) | 206.67 | $592,890 | $630,000 (n=4,345) | 23.39% | 19.89% |


### Alberta Rider Bimodal Housing Stock Decomposition (`King City 55+` vs. `Bull Mountain`)

| Sub-Market / City Slice | SFR (% of AR) | 102 Condos | Med. YB | 90-09 Share | Med. SqFt | Med. Mkt Val | 22-25 Sale Price | 5-Yr Resale Turn. |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Bull Mountain (Tigard + Unincorporated) | 1,240 (63.7%) | 0 | 2002 | 63.86% | 3,020 | $738,725 | $760,000 (n=207) | 19.84% |
| King City (55+ Senior Core) | 707 (36.3%) | 214 | 1967 | 2.12% | 1,144 | $405,250 | $406,250 (n=176) | 29.84% |
| ↳ Bull Mtn (Tigard) | 634 | — | 2005 | 62.46% | 3,164 | $740,365 | $729,000 | 19.40% |
| ↳ Bull Mtn (Unincorporated) | 606 | — | 1992 | 65.33% | 2,832 | $731,760 | $826,731 | 20.30% |


### Formal 5-Hypothesis Evaluation (`turnover_hypothesis_tests.json`)

> **Low Statistical Power & Boundary-Shift Caveat**: Cross-school ecological correlations use n=11 attendance boundaries (or n=10 excluding 2023-opened Art Rutkin; n=6 excluding 2023-25 boundary-shifted zones). With n=10..11, 80% statistical power at alpha=0.05 requires |r| >= ~0.73, so modest correlations (|r| < 0.60) have low power and null p-values do not prove zero effect. Furthermore, Art Rutkin (+306% K change, GPR=1.97) and donors/recipients (Deer Creek, Mary Woodward, Durham, Bridgeport) reflect 2024-25 boundary reassignments in addition to organic housing dynamics.


| Hypothesis ID | Verdict | Key Quantitative Evidence | Interpretation & Caveats |
| :--- | :---: | :--- | :--- |
| `H1_aging_empty_nest_concentration` | **supported** | AR 65+ 47.25% (#1/11), 55+ 62.19% (#1), kids <18 18.39% (#11) | Sub-market spatial decomposition shows this concentration is driven by two compounding factors: 36.31% of AR SFR parcels (707) and 97% of AR MFR condos (214) lie in King City 55+ senior housing (block groups 410670319141/142/143 are 76%-91% 65+ with 0% HH w/ kids <18), alongside aging Bull Mountain empty-nesters (e.g., BG 410670319162 at 58.3% 55+). |
| `H2_low_parcel_turnover_lock_in` | **refuted** | AR 5-yr resale 23.47% (#1/11); 65+ vs resale ρ=+0.855 (p=0.0008); resale vs 19-25 K n=10 r=-0.149 (p=0.681) | Far from being frozen, Alberta Rider ranks #3 of 11 in total 5-yr SFR sales (25.27%) and #1 of 11 in existing-home 5-yr resale turnover (23.47% vs District 19.89%). Across TTSD, 5-yr resale turnover correlates positively with 65+ share (rho=+0.855, p<0.001) because King City 55+ units (29.84% SFR / 38.79% condo 5-yr turnover) recycle within retiree buyers without generating K-5 students, while Bull Mountain resales run near 19.84% / 5 yr. |
| `H3_high_home_price_affordability_barrier` | **partially_supported** | Blended AR $599,000 (#8) mixes KC $406,250 + BM $760,000; total_val vs 19-26 K-5 n=10 ρ=-0.636 (p=0.0479); n=6 stable 23-25 K ρ=-0.771 (p=0.0724) | At the blended zone level, Alberta Rider ranks only #8 on 2022-25 SFR sale price ($599,000 vs District $630,000) and #7 on ACS home value. However, that blend mixes age-restricted King City ($406,250) with family-eligible Bull Mountain ($760,000 median sale price / $738,725 market value), which IS near Art Rutkin ($800k) and above Mary Woodward ($675k). Thus affordable stock in AR is largely age-restricted, leaving family-eligible homes in the top price tier. |
| `H4_cohort_wave_1990_2009_aging_out` | **supported** | 90-09 % vs 19-25 K (n=10): r=-0.806 (p=0.0049), ρ=-0.794 (p=0.0061); vs 23-25 K (n=11 ρ=-0.809; n=6 stable ρ=-0.943) | Strongest cross-sectional predictor across all 11 schools: % SFR built 1990-2009 correlates strongly and negatively with 2019-25 K change (r=-0.806, rho=-0.794, p<0.01) and post-split 2023-25 K change (n=11 rho=-0.809, p=0.003; n=6 boundary-stable rho=-0.943, p=0.005). The four 1990-2009-heavy zones (Deer Creek 58.9%, Tualatin 49.8%, Mary Woodward 49.3%, Alberta Rider 41.4% overall / 63.9% Bull Mountain) all lost 44%-51% of K intake since 2019, versus +2.4% at pre-1990 James Templeton (only 18.5% built 1990-2009). |
| `H5_chronic_family_outflow_vs_k_replacement` | **refuted** | AR post-split K4->15 GPR=1.0050 (#6/11); n=10 GPR vs 65+ r=-0.005 (p=0.989), vs sale price r=+0.074 (p=0.838) | Alberta Rider retains slightly above 100% of enrolled continuing cohorts (post-split K4->15 GPR=1.0050, pre-split 1.0111 / 1.0307 ex-COVID), ranking #6 of 11 and outperforming Edward Byrom (0.9918), James Templeton (0.9934), Durham (0.9550), Deer Creek (0.8955), and Mary Woodward (0.8898). Across non-Art-Rutkin schools (n=10), post-split GPR has near-zero correlation with 65+ share (r=-0.005, p=0.989) and home sale price (r=+0.074, p=0.838). Decline stems from small incoming K classes (38-50) replacing large outgoing Grade 5 cohorts (72-77). |


![Housing Turnover, Cohort Wave Aging-Out & Home Prices](figures/08_housing_turnover_and_prices_by_school.png)


---

## 3. Empirical SGR Evolution & 4-Vintage FLO Pipeline Realization Audit

### Student Generation Rates: River Terrace Assumptions (`2015-21`) vs. FLO Empirical (`2022-26`)

* **Assumption vs. Observed Shift**: Earlier PSU PRC reports (`2015-16` through `2021-22`) assumed `0.25` (small-lot) and `0.35` (medium/large-lot) K–5 students per detached home in River Terrace (`0.45–0.685` K–12). FLO Analytics' empirical district-wide SGR audits across recently built `2013-2024` units show significantly lower single-family yields—falling to **`0.18`** K–5 for detached (`292` students / `1,603` units in `2025-26`) and **`0.17`** blended SF (`353` / `2,119`).
* **Affordable Multifamily Divergence**: While `Market-rate` MF yields just **`0.03`** K–5 (`43` / `1,453`), `Income-restricted` MF climbed from `0.11` (`2022-23`) to **`0.18`** (`2025-26`, `94` / `537`), and **`2+ bedroom income-restricted`** jumped from `0.31` (`2024-25`) to **`0.36`** K–5 (**`0.66`** K–12 across `262` units per FLO p. 4)—double the empirical detached SF K–5 rate.


| Housing Type (FLO Empirical) | 22-23 K-5 | 23-24 K-5 | 24-25 K-5 | 25-26 K-5 | 25-26 K-12 | 25-26 K-5 / Units |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| Single-family | 0.17 | 0.17 | 0.19 | 0.17 | 0.30 | 353 / 2,119 |
| Detached | 0.20 | 0.20 | 0.20 | 0.18 | 0.33 | 292 / 1,603 |
| Attached | 0.08 | 0.09 | 0.12 | 0.12 | 0.22 | 61 / 516 |
| Multifamily | 0.06 | 0.05 | 0.08 | 0.07 | 0.14 | 137 / 1,990 |
| Market-rate | 0.03 | 0.03 | 0.04 | 0.03 | 0.07 | 43 / 1,453 |
| Income-restricted | 0.11 | 0.14 | 0.15 | 0.18 | 0.32 | 94 / 537 |
| 2+ bedroom income-restricted | — | — | 0.31 | 0.36 | 0.66 | p.4 narrative (n=262) |


### `2025-26` Pipeline Totals & 4-Vintage FLO Realization Audit (`2022-23` to `2025-26`)

* **Vintage Methodological Audit**: FLO vintages `2022-23` through `2024-25` printed total buildout units (`Units`), whereas `2025-26` switched to remaining `Units(a)` excluding completed and sold residences; additionally, `2024-25` temporarily omitted all City of Tualatin and Washington County projects before they returned in `2025-26`.
* **Empirical Absorption Findings**: Tracking `68` project trajectories across `4` consecutive vintages (`2022-23..2025-26`) confirms that `under_construction` achieves `100%` completion realization (**`36.87%/yr`** blended; `28.60%/yr` SF, `55.70%/yr` MF), `approved_permitted` slows to **`12.20%/yr`** (`26.3%` stalled/dropped, e.g., `River Terrace Town Center MF 348` static for 3 years), `pre_application` realizes only **`0.71%/yr`** (`1/16` completed any units; `50.0%` stalled/dropped), and `long_range_concept` (`Sears 500`, `River Terrace 2.0`, `Kingston Terrace` concept) remains **`0.00%/yr`**.


| School Zone (2025-26 Vintage) | Under Constr. | Approved / Perm. | Pre-App. | Active Total | Long-Range / Concept Notes |
| :--- | ---: | ---: | ---: | ---: | :--- |
| Alberta Rider | 33 | 0 | 134 | 167 | — |
| Art Rutkin | 385 | 429 | 0 | 814 | River Terrace 2.0 (3,000–4,500) |
| Bridgeport | 12 | 0 | 116 | 128 | — |
| Charles F. Tigard | 17 | 11 | 0 | 28 | — |
| Deer Creek | 1,195 | 366 | 16 | 1,577 | Kingston Terrace-Beef Bend, Central & Rural Character Neighborhoods (2,000–2,500) |
| Durham | 183 | 64 | 698 | 945 | — |
| Edward Byrom | 0 | 0 | 27 | 27 | — |
| James Templeton | 0 | 21 | 14 | 35 | — |
| Mary Woodward | 0 | 0 | 0 | 0 | — |
| Metzger | 63 | 0 | 0 | 63 | Sears Redevelopment (500) |
| Tualatin | 0 | 0 | 0 | 0 | — |
| TTSD Active Total (ex-LR/Concept) | 1,888 | 891 | 1,005 | 3,784 | Sears (500) + Concept midpoints (6,000) |


| FLO Audit Cohort (2022-23..2024-25 -> 2025-26) | Projects | Init. Units | Completed | Annual Pace | % Any Comp. | % Adv./Comp. | % Stalled/Drop |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| SF Under Construction | 9 | 963 | 674 | 28.60% | 100.0% | 100.0% | 0.0% |
| MF Under Construction | 6 | 648 | 577 | 55.70% | 100.0% | 100.0% | 0.0% |
| All Types Under Construction | 15 | 1,611 | 1,251 | 36.87% | 100.0% | 100.0% | 0.0% |
| SF Approved / Permitted | 13 | 1,179 | 264 | 14.18% | 61.5% | 84.6% | 15.4% |
| MF Approved / Permitted | 6 | 576 | 162 | 9.93% | 50.0% | 50.0% | 50.0% |
| All Types Approved / Permitted | 19 | 1,755 | 426 | 12.20% | 57.9% | 73.7% | 26.3% |
| SF Pre-Application | 8 | 163 | 16 | 6.35% | 12.5% | 50.0% | 50.0% |
| MF Pre-Application | 8 | 1,048 | 0 | 0.00% | 0.0% | 50.0% | 50.0% |
| All Types Pre-Application | 16 | 1,211 | 16 | 0.71% | 6.2% | 50.0% | 50.0% |
| Long-Range / Concept | 2 | 900 | 0 | 0.00% | 0.0% | 50.0% | 50.0% |
| Verified 3-Yr Drawdown Cohort | 8 | 898 | 493 | 18.30% | 100.0% | 100.0% | 0.0% |


![Approved Housing Pipeline, FLO Realization & Incremental K-5 Yield](figures/09_approved_housing_pipeline_and_sgr_yield.png)


---

## 4. Non-Double-Counted `2026-2032` v2 Forecast, Source Decomposition & Sensitivity

### Avoiding Double-Counting in v2 (`housing_yield_v2.py`)

1. **Pre-Fall 2026 Absorption Exclusion**: Projects in the October 2025 FLO snapshot that completed or leased prior to October 2026 (`313.5` total units / `22.7` K–5 students districtwide, including `Montage Apartments` `183` units `"Opening Spring 2026"` and `1` empirical year on active subdivisions already reporting prior sales) are deducted before `2027-28..2031-32` incremental forecasting so Art Rutkin's observed `+56` Fall `2026` jump is never counted twice.
2. **Historical `2016-2025` Baseline Subtraction**: Because v1's empirical-Bayes `K-intake` and `GPR` trends already absorb typical `2016-2025` residential infill (`225.2` SFR/yr districtwide), `v2` subtracts each attendance zone's historical annual SFR completion rate (`sfr_avg_annual_2016_2025 * 0.17` K–5/yr) before adding pipeline yield (`annual_incremental_excess_k5_yield = max(0, gross - baseline)`). We also evaluate **`Symmetric Slowdown`** (`gross - baseline` unclipped) where built-out zones like `Mary Woodward` (`72.4` SFR/yr historical vs `0` pipeline -> `-61.5`) and `Alberta Rider` (`14.7` SFR/yr vs `8.4` gross -> `-4.1`) experience completion slowdowns relative to `2016-25`.
3. **`Woodland Hearth` `2+BR` SGR Sensitivity**: Applying FLO p. 4's `0.36` K–5 rule strictly to `Woodland Hearth`'s `40/63` 2+BR income-restricted units yields effective SGR **`0.2286`** (`14.40` K–5 in Metzger), versus `11.34` (`-3.06`) under flat `0.18` or `22.68` (`+8.28`) if all 63 units carried `0.36`.


| Zone | 16-25 SFR/yr | Base Units 27-31 | Base Gross K-5 | Cons. Excess | Base Excess [±30% SGR] | Agg. Excess (Concept) | Sym. Slowdown Net |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Alberta Rider | 14.7 | 50.3 | 8.4 | 0.0 | 0.0 [0.0, 0.0] | +3.8 (Conc: 0.0) | -4.1 |
| Art Rutkin | 50.7 | 495.6 | 57.7 | +17.6 | +24.8 [17.3, 32.2] | +67.0 (Conc: 45.6) | +14.6 |
| Bridgeport | 11.5 | 38.0 | 6.8 | 0.0 | 0.0 [0.0, 0.0] | +4.8 (Conc: 0.0) | -2.9 |
| Charles F. Tigard | 12.9 | 19.9 | 3.6 | 0.0 | 0.0 [0.0, 0.0] | 0.0 (Conc: 0.0) | -7.4 |
| Deer Creek | 9.5 | 1,452.3 | 184.7 | +164.9 | +176.6 [123.6, 229.6] | +215.8 (Conc: 27.3) | +176.6 |
| Durham | 17.9 | 70.3 | 5.3 | 0.0 | 0.0 [0.0, 0.0] | +4.6 (Conc: 0.0) | -9.9 |
| Edward Byrom | 0.5 | 6.9 | 1.2 | 0.0 | +0.9 [0.6, 1.2] | +2.4 (Conc: 0.0) | +0.8 |
| James Templeton | 16.5 | 18.4 | 2.2 | 0.0 | 0.0 [0.0, 0.0] | 0.0 (Conc: 0.0) | -11.8 |
| Mary Woodward | 72.4 | 0.0 | 0.0 | 0.0 | 0.0 [0.0, 0.0] | 0.0 (Conc: 0.0) | -61.5 |
| Metzger | 14.7 | 63.0 | 14.4 | +7.0 | +9.4 [6.6, 12.2] | +9.4 (Conc: 0.0) | +1.9 |
| Tualatin | 3.9 | 0.0 | 0.0 | 0.0 | 0.0 [0.0, 0.0] | 0.0 (Conc: 0.0) | -3.3 |
| District Neighborhood K-5 | 225.2 | 2,214.8 | 284.3 | +189.6 | +211.6 [148.2, 275.1] | +307.8 (Conc: 72.9) | +92.9 |


### `2031-32` Forecast Variants & 4-Component Source Decomposition (Max Identity Error = `0.0e+00`)

| School / Aggregate | 26-27 Prel. | v1 Base | v2 Base [80% PI] | v2 Cons. | v2 Agg. | v2 Sym. Slow. | FLO Mid* | Aging | Births | GPR Mig. | Hsg Yield | v2 Net Chg |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Alberta Rider | 290 | 255.3 | 255.3 [200–287] | 255.3 | 259.1 | 251.3 | 287 | -37.5 | -7.9 | +10.8 | 0.0 | -34.7 |
| Art Rutkin | 419 | 417.4 | 442.1 [346–497] | 435.0 | 484.4 | 432.0 | 395 | -13.7 | -7.7 | +19.7 | +24.8 | +23.1 |
| Bridgeport | 476 | 448.5 | 448.5 [351–504] | 448.5 | 453.3 | 445.5 | 460 | -34.4 | -9.8 | +16.7 | 0.0 | -27.5 |
| Charles F. Tigard | 427 | 406.2 | 406.2 [318–457] | 406.2 | 406.2 | 398.9 | 394 | -24.6 | -11.3 | +15.1 | 0.0 | -20.8 |
| Deer Creek | 332 | 313.4 | 490.0 [384–551] | 478.3 | 529.2 | 490.0 | 457 | -39.1 | +5.7 | +14.8 | +176.6 | +158.0 |
| Durham | 424 | 377.8 | 377.8 [296–425] | 377.8 | 382.4 | 367.8 | 414 | -51.4 | -9.4 | +14.6 | 0.0 | -46.2 |
| Edward Byrom | 318 | 278.4 | 279.3 [219–314] | 278.4 | 280.8 | 279.2 | 283 | -46.7 | -5.9 | +13.0 | +0.9 | -38.7 |
| James Templeton | 485 | 490.7 | 490.7 [384–552] | 490.7 | 490.7 | 478.9 | 487 | -23.8 | +7.2 | +22.3 | 0.0 | +5.7 |
| Mary Woodward | 285 | 259.4 | 259.4 [203–292] | 259.4 | 259.4 | 197.8 | 262 | -30.9 | -7.1 | +12.3 | 0.0 | -25.6 |
| Metzger | 519 | 489.5 | 498.9 [391–561] | 496.6 | 498.9 | 491.5 | 514 | -61.1 | -0.3 | +32.0 | +9.4 | -20.1 |
| Tualatin | 363 | 334.7 | 334.7 [262–376] | 334.7 | 334.7 | 331.4 | 332 | -40.8 | -7.0 | +19.6 | 0.0 | -28.3 |
| Super-Zone: West Side (AR+Art+DC+MW) | 1,326 | 1,245.5 | 1,446.8 [1,307–1,683] | 1,428.0 | 1,532.1 | 1,371.0 | — | -121.2 | -17.0 | +57.6 | +201.3 | +120.8 |
| Super-Zone: Alberta Rider + Art Rutkin | 709 | 672.7 | 697.5 [630–811] | 690.4 | 743.6 | 683.2 | — | -51.2 | -15.6 | +30.6 | +24.8 | -11.5 |
| Super-Zone: Durham + Bridgeport | 900 | 826.2 | 826.2 [746–961] | 826.2 | 835.6 | 813.4 | — | -85.8 | -19.2 | +31.3 | 0.0 | -73.8 |
| District Neighborhood K-5 | 4,338 | 4,071.2 | 4,282.9 [3,632–4,659] | 4,260.8 | 4,379.1 | 4,164.2 | 4,338 (31-32) | -404.1 | -53.4 | +190.7 | +211.6 | -55.1 |

*Note: FLO Dec 2025 Middle prints school-level tables only through `2030-31` and District Total through `2035-36` (`2030-31` shown for schools; `2031-32` `4,338` shown for District).*  

![v2 Enrollment Source Decomposition 2026-27 to 2031-32](figures/10_v2_source_decomposition_2031_32.png)


---

## 5. v1 vs. v2 Housing-Adjusted Capacity Utilization Stress-Test

All utilization ratios conserve total TTSD K–5 headcount across every reassignment regime (`max |diff| = 9.09e-13 < 1e-6`).

* **`Regime_B2_Proportional_Sens` vs. Spatial-Pinned `Regime_B2_Full_Cascade`**: Under `Regime_B2_Full_Cascade`, Kingston Terrace's western King City development (`1,577` active units) is pinned geographically to the retained Deer Creek zone while only Deer Creek's baseline eastern sliver (`77` K–3 students) shifts across Highway 99W to Tualatin. By contrast, a naive proportional flow matrix (`Regime_B2_Proportional_Sens`) leaks `37.7%` (`~67` K–5 students in `2031-32`) of Kingston Terrace growth into Tualatin—artificially depressing **Deer Creek** to **90.0%** (vs. true **102.7%**) while pushing **Tualatin** over capacity to **101.3%** (vs. **90.2%**).
* **Alberta Rider Recovery & Swing Space Reality**: Even under `v2_Aggressive`, Alberta Rider reaches only **51.8%** Status Quo in `2031-32` (`51.1%` `v2_Base`, `57.4%` `v2_Base p90`). Under `Regime B2` closure swing-space hosting (`cap = 500`), vacated Alberta Rider comfortably accommodates **Durham (`2028-29`: 392.2 = 78.4% Base; 78.7% Agg; 86.6% p90)** and **Bridgeport (`2029-30`: 250.6 = 50.1% Base; 50.7% Agg; 57.0% p90)**.


| School | Cap. | A (v1) | A (v2 Base/Agg) | B1 (v1 Base) | B1 (v2 Base) | B2 (v1 Base) | B2 (v2 Base) | B2 Agg | B2 p90 Pk | B2 LRFP |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Alberta Rider | 500 | 51.1% | 51.1% / 51.8% | Closed | Closed | Closed | Closed | Closed | Closed | Closed |
| Art Rutkin | 625 | 66.8% | 70.7% / 77.5% | 505.3 (80.8%) | 530.0 (84.8%) | 505.3 (80.8%) | 530.0 (84.8%) | 91.8% | 99.4% | 88.3% |
| Bridgeport | 450 | 99.7% | 99.7% / 100.7% | 448.5 (99.7%) | 448.5 (99.7%) | 253.4 (56.3%) | 253.4 (56.3%) | 57.4% | 72.8% | 48.3% |
| Charles F. Tigard | 600 | 67.7% | 67.7% / 67.7% | 406.2 (67.7%) | 406.2 (67.7%) | 532.3 (88.7%) | 532.3 (88.7%) | 88.7% | 103.9% | 85.2% |
| Deer Creek | 525 | 59.7% | 93.3% / 100.8% | 480.8 (91.6%) | 657.4 (125.2%) | 362.7 (69.1%) | 539.3 (102.7%) | 110.7% | 117.7% | 98.1% |
| Durham | 475 | 79.5% | 79.5% / 80.5% | 377.8 (79.5%) | 377.8 (79.5%) | 377.8 (79.5%) | 377.8 (79.5%) | 80.5% | 91.2% | 65.7% |
| Edward Byrom | 425 | 65.5% | 65.7% / 66.1% | 278.4 (65.5%) | 279.3 (65.7%) | 384.9 (90.6%) | 385.8 (90.8%) | 91.1% | 105.1% | 73.5% |
| James Templeton | 625 | 78.5% | 78.5% / 78.5% | 490.7 (78.5%) | 490.7 (78.5%) | 490.7 (78.5%) | 490.7 (78.5%) | 78.5% | 91.8% | 75.5% |
| Mary Woodward | 450 | 57.6% | 57.6% / 57.6% | 259.4 (57.6%) | 259.4 (57.6%) | 375.8 (83.5%) | 375.8 (83.5%) | 83.5% | 97.5% | 71.6% |
| Metzger | 575 | 85.1% | 86.8% / 86.8% | 489.5 (85.1%) | 498.9 (86.8%) | 247.1 (43.0%) | 256.5 (44.6%) | 44.6% | 67.5% | 41.0% |
| Tualatin | 600 | 55.8% | 55.8% / 55.8% | 334.7 (55.8%) | 334.7 (55.8%) | 541.3 (90.2%) | 541.3 (90.2%) | 90.2% | 103.5% | 83.3% |


### `v2_Base` Overcrowding Tipping Points & Empirical `100%` Breach Percentiles (Closure Capacity)

| Regime | School | Peak Year | Peak Base / Cap. | 85% Breach (Upside / Pct) | 95% Breach (Upside / Pct) | 100% Breach (Upside / Pct) |
| :--- | :--- | :---: | ---: | ---: | ---: | ---: |
| Regime A (Status Quo) | Art Rutkin | 2030-31 | 444.7 / 625 | +19.5% (92.0 pct) | +33.5% (97.8 pct) | +40.5% (98.4 pct) |
| Regime A (Status Quo) | Deer Creek | 2031-32 | 490.0 / 525 | -8.9% (34.0 pct) | +1.8% (67.2 pct) | +7.1% (77.4 pct) |
| Regime B1 (Direct 34/66) | Art Rutkin | 2030-31 | 533.4 / 625 | -0.4% (57.1 pct) | +11.3% (84.5 pct) | +17.2% (90.5 pct) |
| Regime B1 (Direct 34/66) | Deer Creek | 2031-32 | 657.4 / 525 | -32.1% (1.5 pct) | -24.1% (8.8 pct) | -20.1% (17.0 pct) |
| Regime B2 (Full Cascade) | Art Rutkin | 2030-31 | 533.4 / 625 | -0.4% (57.1 pct) | +11.3% (84.5 pct) | +17.2% (90.5 pct) |
| Regime B2 (Full Cascade) | Charles F. Tigard | 2029-30 | 536.7 / 600 | -5.0% (39.9 pct) | +6.2% (73.6 pct) | +11.8% (84.8 pct) |
| Regime B2 (Full Cascade) | Deer Creek | 2031-32 | 539.3 / 525 | -17.3% (20.7 pct) | -7.5% (36.2 pct) | -2.7% (55.4 pct) |
| Regime B2 (Full Cascade) | Edward Byrom | 2031-32 | 385.8 / 425 | -6.4% (41.9 pct) | +4.6% (74.6 pct) | +10.2% (86.7 pct) |
| Regime B2 (Full Cascade) | Mary Woodward | 2028-29 | 380.9 / 450 | +0.4% (54.8 pct) | +12.2% (93.5 pct) | +18.1% (97.3 pct) |
| Regime B2 (Full Cascade) | Tualatin | 2031-32 | 541.3 / 600 | -5.8% (42.7 pct) | +5.3% (75.8 pct) | +10.8% (87.8 pct) |


![v2 Housing-Adjusted Capacity Stress-Test](figures/11_v2_housing_adjusted_capacity_stress_test.png)


---

## 6. Explicit Public-Data Limitations

1. **Multifamily `701/781/232` Parcel `YEARBUILT=0` Caveat**: Metro RLIS taxlots count parcels/accounts rather than rental apartment units: mfr_parcels_built_2016_2025 captures individually platted condo/townhome taxlots (PROP_CODE=102, n=163 districtwide), while multi-unit apartment parcels (PROP_CODE=701/781/232, n=217) largely lack YEARBUILT (214/217 have YEARBUILT=0) and carry one parcel per complex.
2. **Unpublished Nov 2026 Demographer Update & Unaudited `2026-27` ODE Fall Membership**: The Nov 2026 Closure Report cites an unpublished `2028-29` demographer update (`3,953` K–5) and reports preliminary `2026-27` school totals (`4,338`) without grade-level splits or `MITCH Charter` / `Lifeworks` headcounts until ODE releases the audited `2026-27` workbook in early 2027.
3. **Parcel-Level PDF Vector Digitization vs. Official PRR Shapefiles**: Because TTSD has not published parcel-level attendance polygon shapefiles or parcel reassignment tables, `2026-27` boundaries were affine-georeferenced from `TTSD_Official_2026_27_Elementary_Boundary_Map.pdf` (`59.90 m` RMSE across `14` landmarks; `426` Census blocks within `100 m` of an internal border), and `B1`/`B2` cascade shifts remain anchored to Closure Report headcounts rather than parcel-level re-draws.
4. **Metro RLIS Single-Sale Date Truncation & Low Ecological Power (`n=10/11`)**: Metro RLIS stores only each parcel's single most recent recorded sale (SALEDATE/SALEPRICE). Parcels that sold in 2023-2025 and resold in 2026 roll into 2026, slightly truncating 2023-2025 counts; partial-2026 sensitivity (pct_sfr_turnover_2023_2026) is also reported. Furthermore, cross-school regressions span only `n=10` or `n=11` attendance areas (`80%` power only for `|r| >= ~0.73`), and `2020` DHC allocation weights in fast-growing `Art Rutkin` produce `CV = 49.07%` on `age 5-9`.
5. **Unannexed Long-Range Concepts & Internal Classroom / TWI Operations**: Timing of `River Terrace 2.0` (`3,000–4,500`) and unannexed `Kingston Terrace` (`2,000–2,500`) depends on municipal infrastructure, annexation, and school siting not specified in public records; similarly, classroom section thresholds, portable relocation costs, and TWI backfill policies remain internal district decisions.
