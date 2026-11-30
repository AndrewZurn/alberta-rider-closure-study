# Constructive 8-Point Technical Audit & Transparency Request for TTSD

**Addressed to:** TTSD Board of Directors, District Facilities & Boundary Team, and Demographer (FLO Analytics)  
**Purpose:** Resolve verifiable data gaps and methodological discrepancies documented in our independent audit of [`ClosureBoundaryReport11526.pdf`](../../data/raw/ttsd/ClosureBoundaryReport11526.pdf) **before** the Board's expected early-2027 closure vote.

---

## Summary Table of Public-Record Audit Requests

| # | Technical Item & Report Reference | Observed Gap / Discrepancy | Specific Data / Decision Request |
| :---: | :--- | :--- | :--- |
| **1** | **Unpublished Nov 2026 Forecast** (`p. 35, p. 54`) | `2028-29` K–5 drops to **`3,953`** (`-323` below FLO Dec 2025 Middle `4,276`, `-215` below FLO Low `4,168`); Deer Creek reaches only `456` (`2036-37`). | Publish the complete Nov 2026 demographer report, school-by-grade assumptions, and scenario bands. |
| **2** | **OHA Washington County Birth Chart** (`p. 5`) | Smooth monotonic chart (`~5.9k` 2021 -> `~5.7k` 2024 -> `~5.65k` Est. 2025) omits audited OHA `2021` rebound (`6,265`) and understates `2024–25` by **`~300` births (`+5.3%`)**. | Reconcile p. 5 chart against audited OHA tables (`6,265` / `6,000` / `5,949`) and clarify birth series used in `3,953`. |
| **3** | **Kingston Terrace & RT 2.0 Absorption / SGRs** (`p. 43–44, p. 54`) | FLO `2025-26` lists `1,577` active units in Deer Creek (`1,186` KT Town Center UC + `366` approved SF) + `5,000–7,000` RT 2.0 / KT concept units, yet `p. 54` keeps DC at `456` (`87%`). | Disclose parcel/subdivision pacing, product mix (`0.03` vs `0.18` vs `0.36` `2+BR` affordable), and concept triggers. |
| **4** | **Parcel-Level GIS Boundaries & Split Rules** (`p. 23, maps`) | `53` (`34.42%`) AR->Art Rutkin and `101` (`65.58%`) AR->Deer Creek K–3 movers + `77` DC->Tualatin lack public shapefiles or parcel rules (`426` Census blocks sit `<100 m` from borders). | Publish `2026-27` and proposed `2028-29` GIS boundary shapefiles and exact parcel reassignment lookup rules. |
| **5** | **`88%/90%` TWI Retention & Phase-Out Backfill** (`p. 23, p. 54`) | Bridgeport (`421 -> 373*`) and Metzger (`578 -> 526*`) drop `-48/-52` in `2034-35` under `"88% and 90% TWI retention"`; post-phase-out utilization falls to `56.3%` / `44.6%` ex-backfill. | Publish the cohort-level TWI retention model and clarify whether TWI seats will expand to fill Bridgeport & Metzger. |
| **6** | **Capacity Re-Baselines (`5,850` vs. `6,425` LRFP)** (`p. 7–8`) | Functional capacity deducts `4` set-aside rooms, excludes portables, and re-scales AR (`575 -> 500`) & MW (`525 -> 450`) vs. `Art Rutkin` (`600 -> 625`), making `290` AR read `58%` vs. `285` MW `63%`. | Standardize all options across both `5,850` Closure functional seats and `6,425` / `6,825` 2024 LRFP capacities. |
| **7** | **Split-Grade Counts & Net-of-Busing Financials** (`p. 3, p. 40–41`) | Report cites split-grade risk with zero numeric counts (`0` grades `<38` in `2031-32`); `$1.095M/yr` includes `34.2%` (`$374k`) ratio staffing; no busing cost or `20-yr` lifecycle NPV (`$24.15M` MW vs `2005` AR). | Publish school-grade section counts, net savings excluding student-following staffing & added busing, and lifecycle NPV. |
| **8** | **Stewardship of `2005` AR Campus & `1925` Cabin** (`p. 39, p. 50`) | Permanent disposal sacrifices `$50M+` replacement capacity ahead of `-74` to `-401` west-side `2036-37` deficit; consolidated parcel `2S109AC02100` holds NRHP `#08000554` cabin (`OAR 660-023-0200(8)`). | Commit to retaining public ownership of AR (or `2030-31` reopen trigger under `Option 2`), release `1994/2001` deeds, and protect the NRHP cabin. |

---

## Detailed Technical Audit Questions

### 1. Release the Unpublished November 2026 Demographer Forecast (`3,953` in `2028-29`)
* **Evidence Gap:** Closure Report p. 35 notes an updated forecast was used for planning (*"that report has not yet been published"*), and p. 54 prints `2028-29` 10-school K–5 at **`3,953`** rising to **`4,198`** in `2036-37`—**`323` students below FLO's published Dec 2025 Middle forecast (`4,276`)** and **`215` below FLO Low (`4,168`)**.
* **Question:** Will TTSD and FLO Analytics publish the full Nov 2026 technical report—including grade-level K–5 projections, `2026-27` actual Oct. 1 grade breakdowns (before ODE's Spring 2027 release), and the exact assumptions driving the `-323` downward shift?

### 2. Reconcile the Page 5 OHA Washington County Birth Chart (`~300`-Birth Gap)
* **Evidence Gap:** Our fact-check flagged **`birth_02_washco_live_births_chart`** as a confirmed **`discrepancy`**: Closure Report p. 5 depicts a smooth decline from `~5.9k` (`2021`) to `~5.7k` (`2024`) and `~5.65k Est.` (`2025`), whereas audited Oregon Health Authority (OHA) tables record **`6,265`** in `2021` (`+365`), **`6,000`** in `2024` (`+300`), and **`5,949`** in `2025` (`+299`, `+5.3%`), matching the documented TTSD-geocoded rebound (`849` in `2022-23` -> `891` in `2024-25`).
* **Question:** Which vintage or provisional OHA table produced the p. 5 visual, and does the unpublished Nov 2026 forecast incorporate the audited `2024–2025` birth stabilization (`891` TTSD / `5,949–6,000` Washington County)?

### 3. Disclose Kingston Terrace & River Terrace 2.0 Absorption, SGRs, and `2036-37` Capacity
* **Evidence Gap:** FLO's `2025-26` pipeline lists **`1,577` active units in Deer Creek** (`1,186` Kingston Terrace Town Center UC + `366` approved SF) plus **`2,000–2,500` KT concept units** and **`3,000–4,500` River Terrace 2.0 units** (`Art Rutkin`). Applying FLO's empirical absorption (`36.87%/yr` UC, `12.20%/yr` approved) and `2025-26` SGRs (`0.18` SF, `0.03` Market MF, `0.18` Income-Restricted MF, `0.36` `2+BR` Income-Restricted) yields **`539.3` (`102.7%`)** at Deer Creek in `2031-32` under `Option 0` and **`1,674`–`2,001`** West-Side K–5 in `2036-37` (`-74` to `-401` seat deficit without AR).
* **Question:** What annual absorption schedule and K–5 SGRs did the unpublished model apply to `Kingston Terrace Town Center` (`1,186` units) and `River Terrace 2.0`, and why does p. 54 hold Deer Creek at just `456` (`87%`) through `2036-37`?

### 4. Publish Parcel-Level GIS Boundaries and Exact `B1`/`B2` Reassignment Splits
* **Evidence Gap:** Closure Report p. 23 prints only point-in-time K–3 headcounts (`53` AR->Art Rutkin = `34.42%`, `101` AR->Deer Creek = `65.58%`, `77` DC->Tualatin) without GIS polygon shapefiles or parcel rules. Georeferencing the official PDF map (`59.90 m` RMSE) shows `426` Census blocks (`665` rows) lie within `100 m` of an internal boundary.
* **Question:** Will TTSD release downloadable GeoJSON/shapefiles for both current `2026-27` and proposed `2028-29` attendance zones—plus parcel/street definitions confirming which Kingston Terrace and Bull Mountain blocks route to Deer Creek, Art Rutkin, or Tualatin?

### 5. Document the `"88% and 90% TWI Retention"` Adjustment & Post-Phase-Out Backfill
* **Evidence Gap:** On p. 54 (`map_02`), Bridgeport drops `-48` (`421 -> 373*`) and Metzger drops `-52` (`578 -> 526*`) in a single year (`2034-35`) via footnote `"*Adjusted based on 88% and 90% TWI retention K-5."` Under fixed-cohort English phase-out without TWI backfill, Bridgeport (`56.3%`) and Metzger (`44.6%`) fall well below `65%` in `2031-32`.
* **Question:** What exact cohort formula produces the `2034-35` step-down, and does TTSD intend to add TWI sections at Bridgeport and Metzger (`Option 1b` vs. `Option 0`) or accept `<60%` utilization there?

### 6. Standardize Functional Capacity Definitions (`5,850` vs. `6,425` 2024 LRFP)
* **Evidence Gap:** Closure capacity (`5,850`) deducts `4` operational set-asides and all `400` portable seats (`-575` main / `-975` w/ portables vs. `2024 LRFP`), while shifting Art Rutkin (`600 -> 625`) and cutting Alberta Rider (`575 -> 500`) and Mary Woodward (`525 -> 450`)—causing **Mary Woodward (`285`, `63.3%`)** to appear more utilized than **Alberta Rider (`290`, `58.0%`)** despite serving `5` fewer children.
* **Question:** Will TTSD present all boundary options (`Options 0–5`) side-by-side on **both** `5,850` Closure functional capacity and `6,425` / `6,825` `2024 LRFP` capacity, and disclose whether `4` set-asides reflect a permanent districtwide room standard?

### 7. Publish Actual Split-Grade Counts, Net Operating Savings & 20-Year Lifecycle NPV
* **Evidence Gap:** Closure Report p. 3 emphasizes split-grade risk without a single numeric count (`class_01`, unverifiable publicly); our grade-level simulation projects `0` grade cohorts `<38` across all 11 schools in `2031-32`. Meanwhile, p. 40's `$1,094,975/yr` efficiency table includes **`$374,000/yr` (`34.2%`) in student-following ratio staffing** and omits added busing costs and a 20-year lifecycle NPV comparing `$24.15M` unspent 2025 bond capital at `1979` Mary Woodward against maintaining `2005` Alberta Rider (`0.116` FCI, `4.61` EA).
* **Question:** Will TTSD publish current `2026-27` split-grade section counts by school, net operating savings *excluding* ratio staffing and *after* added transportation, and a 20-year capital lifecycle comparison across `Options 0–5`?

### 8. Commit to Public Ownership of the `2005` AR Campus & Protection of the NRHP Cabin
* **Evidence Gap:** Retaining the `2005` building (`$50M+` replacement benchmark) eliminates `-74` to `-401` west-side seat deficits in `2036-37`, and `Option 2` captures `$2.50M` in `2028–30` Durham/Bridgeport swing-site bond avoidance while reopening AR in `2030-31`. Furthermore, consolidated parcel `2S109AC02100` (`9.24` ac) holds the National Register-listed **Doriot-Rider Log House** (`NRHP #08000554`, protected under `OAR 660-023-0200(8)`), while the `1994` and May `2001` deeds remain offline at Washington County Recording.
* **Question:** If Alberta Rider is ever closed or used as swing space, will the Board adopt a binding resolution **retaining public ownership** (barring property sale before `RT 2.0 + KT` buildout), obtain and publish the `1994` and `2001` recorded deeds, and formalize long-term preservation stewardship for the Doriot-Rider Log House?
