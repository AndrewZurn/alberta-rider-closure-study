# Milestone 4 (v4) Technical Audit: Proposed 2028-29 Boundaries, ORS 327.043 Walk Zones & ORS 327.013 Transportation Cost Model

> **Scope & Status Note:** This Milestone 4 (`v4`) technical report digitizes all 8 elementary 2028-29 boundary shifts from `data/raw/ttsd/ClosureBoundaryReport11526.pdf` (Maps A–G, pp. 28–34), evaluates parcel-to-school road distances (`EPSG:2913` feet converted to miles at **`1.28x` Base** circuity, `1.20x` Low / `1.35x` High sensitivity), enforces Oregon **ORS 327.043 / TTSD Policy EEA** `1.0-mile` walk-zone rules, models permanent and swing-site busing demand, and integrates Oregon **ORS 327.013** (`70%` State School Fund reimbursement / `30%` TTSD local share) into the Milestone 3 (`v3`) 10-year financial scorecard (`2027-2036`). All policy projections carry `data_status="scenario_estimate"` and strictly preserve `4,282.9` K-5 students (`max |diff| = 9.09e-13`) across all 10 policy options.

---

## Executive Summary

Digitizing TTSD's proposed 2028-29 boundary maps and joining all **`26,881`** classified residential Metro RLIS taxlots (`24,562` SFR + `2,319` MFR, excluding `924` age-restricted `King City 55+` parcels from K-5 student density weights) reveals a decisive spatial and fiscal gap omitted from the district's closure report:

1. **TTSD's Option 0 (B2 Cascade) Collapses District Walk-Zone Access by `-18.3` Percentage Points (`-785.0` Students):**
   - Under `Status Quo`, **`66.1%`** of TTSD neighborhood K-5 students (`2,832.2` of `4,282.9`) live within a **`<= 1.0 mi`** estimated road walk zone (mean **`0.92 mi`**). At `Alberta Rider` specifically, **`85.7%`** (`218.8` of `255.3` K-5) live within `<= 1.0 mi`.
   - Under **`Option 0 (TTSD Proposed B2)`** (and delayed `Option 5B`), walk-zone coverage falls to **`47.8%`** (`2,047.1` students; mean **`1.54 mi`**), pushing **`+785.0`** net students beyond `1.0 mi`!
   - The single largest walk-zone loss occurs **not on the West Side, but in East Tigard/Tualatin**: converting **`Metzger`** (`#1`, `1,644` parcels / `294.5` SQ students) and **`Bridgeport`** (`#7` + `#8`, `795` parcels / `182.5` SQ students) into TWI-only districtwide magnets strips **100% (`2,439` parcels)** of their walk-zone residential lots of a local English-strand school (`0.92 -> 2.34 mi` in Metzger; `0.74 -> 2.04 mi` in Bridgeport South), while replacing them with cross-district TWI riders (`92.0%` and `96.9%` `> 1.0 mi` from Metzger and Bridgeport).
   - Meanwhile, **`Option 1 (Keep AR + West Redraw)`** and **`Option 5A (Delay -> West Redraw)`** preserve **`65.3%`** walk-zone coverage (`0.93 mi` mean; only `+36.5` bus-eligible students).

2. **Permanent & TWI Hub Busing Consumes `75%` of Option 0's Purported 10-Year Local Savings (`+$7.44M -> +$1.84M`) and Produces a `-$11.24M` Gross Taxpayer Deficit:**
   - At **`50`** students per bus route (`45` High / `55` Low sensitivity) and **`$95,000/route-yr`** (`$80k` Low / `$115k` High), `Option 0` adds **`15.70`** corridor routes plus **`4.59`** cross-district TWI hub shuttle routes (`20.29` total permanent routes = **`$1.93M/yr` Gross** / **`$578,335/yr` Local** after Oregon's `70%` ORS 327.013 reimbursement).
   - Adding 2-year swing shuttles (`14` route-years = **`$1.33M` Gross** / **`$399,000` Local**), Option 0's 10-year incremental transportation cost totals **`$18.68M` Gross** (**`$5.60M` Local**), cutting pre-transport net savings from **`+$7.44M`** down to **`+$1.84M` Local** (**`-$11.24M` Gross** — before `$50.00M` replacement capital risk).
   - **`Option 5B (Delayed Closure)`** swings negative even on a `30%` local basis (**`-$0.15M` Local**, **`-$9.60M` Gross**).
   - **`Option 3b (50/50 AR Split, No East TWI Cascade)`** avoids East TWI transport overload (`$1.77M` Local), preserving **`+$5.67M` Local** (**`+$1.53M` Gross**), though it still exposes Deer Creek to `102.9%` utilization and `$50M` replacement risk.
   - **`Options 1 & 5A (Keep AR Open + West Redraw)`** require just **`0.73`** incremental bus route (`$0.17M` 10-yr Local / `$0.55M` Gross) while preserving all 11 schools, avoiding Deer Creek overcrowding (`65.1%`), and retaining the `$50M` Alberta Rider facility asset.

3. **2-Year Swing Shuttles (`Durham 2028-29` & `Bridgeport 2029-30` -> AR) Offset Only Part of `$2.50M` Bond Savings on a Local Share Basis, But Cost `$1.33M–$1.62M` Gross:**
   - Every Durham (`392.2` K-5, **`2.99 mi`** parcel mean / **`3.30 mi`** school-to-school) and Bridgeport (`250.6` K-5 in Opt 0/2/3a, **`4.59 mi`** parcel mean / **`5.72 mi`** school-to-school) student lives outside AR's `1.0 mi` walk zone (`0.0%` walk eligible), requiring **`14`** temporary shuttle route-years (`8` Durham + `6` Bridgeport; **`17`** in `Option 3b`).
   - Swing shuttles cost **`$1,330,000` Gross** (**`$399,000` Local**), reducing the `$2.50M` portable bond avoidance to **`$1,170,000` Gross** (**`$2,101,000` Local**) — note that general-fund bus operating dollars and capital bond funds come from legally separate budgets, making the gross taxpayer offset (`53.2%` of `$2.50M` in Opt 0/2/3a; `64.6%` in Opt 3b) critical to disclose.

---

## 1. Digitized 2028-29 Boundary Shifts, Georeferencing QC & Option Partitions

Programmatic image extraction (`pypdf`), affine georeferencing against verified NCES school icons and `2026-27` boundary corners (`EPSG:2913`), and morphological color-mask partitioning recovered all 8 elementary boundary shifts (`#1–#4, #6–#9`) cleanly within **`< 60 m`** target RMSE:

| Map View | Verified GCPs | Affine RMSE | Max GCP Residual | Source Raster Size |
| :--- | :--- | ---: | ---: | ---: |
| North | 8 (2 icons + 6 corners) | 40.16 m | 55.12 m | 1470 x 1126 px |
| West | 9 (2 icons + 7 corners) | 27.87 m | 58.71 m | 1470 x 1126 px |
| Southeast | 7 (2 icons + 5 corners) | 36.67 m | 52.67 m | 1470 x 1126 px |

- **Shift #5 Non-Elementary Scope:** Boundary Change `#5` (Map D, `Twality Middle School -> Hazelbrook Middle School`) is a middle-school feeder realignment inside southern Deer Creek Elementary and is tracked separately as non-elementary metadata.
- **Exact Topological Partitioning (`Option 0` & `Option 1`):**
  - `proposed_boundaries_option0_2028_29.geojson` partitions `100%` of Metro RLIS TTSD (`64.408 sq km`) across the **8 open English-strand zones** (`total_overlap = 0.0012 sq m`, `uncovered_gap = 0.1610 sq m`) while explicitly tagging `Metzger` and `Bridgeport` as `twi_only_districtwide`. Inside `2026-27 Alberta Rider`, Shift `#3` (`Art Rutkin`, `622` fam-elig) + Shift `#4` (`Deer Creek`, `621` fam-elig + `924` `King City 55+`) sum exactly to the baseline AR boundary (`< 1e-4 sq km` error).
  - `proposed_boundaries_option1_west_redraw.geojson` (`data_status="scenario_boundary_concept"`) partitions all **11 open schools** (`overlap = 0.0004 sq m`, `11/11` NCES points inside), shifting `135` western King City / Kingston Terrace / Beef Bend residential parcels (`Deer Creek -> Alberta Rider`) and `328` north-edge residential parcels (`Alberta Rider -> Mary Woodward`).

![Figure 14: Proposed 2028-29 Boundary Shifts and Option 1 West Redraw](figures/14_proposed_2028_29_boundaries_and_shifts.png)

---

## 2. Per-Shift Parcel, Census DHC, Distance & Privacy-Clean Street Impact (`#1–#9`)

Evaluating all **`26,881`** residential parcels (`24,562` SFR, `2,319` MFR) and `2020 Census DHC` block overlays across each of the 8 elementary shift polygons yields:

| Shift | Sending -> Receiving | TTSD K-3 Movers | Res. Parcels (Fam-Elig) | 2020 DHC Age 0-9 | Road Mi (Cur -> Opt 0, Delta) | Parcels Lose / Gain <=1 Mi | SQ Students Losing Walk Zone |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| #1 (Map A) | Metzger -> Charles F. Tigard | 74 | 2,785 (2,785 fam) | 1,058.4 | 0.92 -> 2.34 (+1.42) | 1,644 / 0 | 294.5 |
| #2 (Map B) | Charles F. Tigard -> Mary Woodward | 77 | 1,001 (1,001 fam) | 289.2 | 1.06 -> 0.94 (-0.12) | 164 / 274 | 25.4 |
| #3 (Map C) | Alberta Rider -> Art Rutkin | 53 | 622 (622 fam) | 254.6 | 0.61 -> 1.62 (+1.00) | 490 / 23 | 100.7 |
| #4 (Map C) | Alberta Rider -> Deer Creek | 101 | 1,545 (621 fam) | 397.9 | 0.54 -> 0.86 (+0.32) | 215 / 44 | 44.2 |
| #6 (Map E) | Deer Creek -> Tualatin | 77 | 458 (458 fam) | 386.8 | 1.79 -> 1.92 (+0.12) | 0 / 0 | 0.0 |
| #7 (Map F) | Bridgeport -> Tualatin | 61 | 1,473 (1,473 fam) | 913.5 | 1.55 -> 2.16 (+0.61) | 494 / 0 | 113.4 |
| #8 (Map G) | Bridgeport -> Edward Byrom | 21 | 481 (481 fam) | 237.1 | 0.74 -> 2.04 (+1.30) | 301 / 0 | 69.1 |
| #9 (Map G) | Tualatin -> Edward Byrom | 38 | 476 (476 fam) | 151.7 | 1.52 -> 1.28 (-0.25) | 1 / 0 | 0.2 |
| Total (8 Elem. Shifts) | All Option 0 Reassigned Zones | 502 | 8,841 (7,917 fam) | 3,689.1 | — | 3,309 / 341 | 647.4 |

### Key Diagnostic Insights from Per-Shift Audit
- **Metzger (`#1`) & Bridgeport (`#7`, `#8`) Account for `73.7%` of All Walk-Zone Parcel Losses:** Together, Shifts `#1`, `#7`, and `#8` contain **`2,439`** family-eligible residential parcels currently within `<= 1.0 mi` of their neighborhood school (`1,644` Metzger + `494` Bridgeport North + `301` Bridgeport South) that fall to **`0`** walk-zone parcels when reassigned to CFT (`2.34 mi` mean), Tualatin (`2.16 mi` mean), and Byrom (`2.04 mi` mean). Weighting by Status Quo student density yields **`477.0`** Status Quo K-5 students losing walk access (`~225.1` English-strand movers plus `~251.9` seats converted to cross-district TWI access).
- **Alberta Rider Split (`#3` & `#4`) Eliminates `705` Family-Eligible Walk-Zone Parcels (`144.8` Weighted Students):**
  - Shift `#3` (`AR West -> Art Rutkin`) sends **`622`** family-eligible parcels (`0` `King City 55+`, median sale price `$850,000`) from `0.61 mi` mean to **`1.62 mi`** (`+1.00 mi`), causing `490` of `622` parcels (`100.7` weighted K-5) to lose their walk zone (`23` gain walk access near Art Rutkin).
  - Shift `#4` (`AR East -> Deer Creek`) holds all **`924`** `King City 55+` parcels plus `621` family-eligible parcels, raising road distance from `0.54 mi` to `0.86 mi` and causing `215` family-eligible parcels (`44.2` weighted K-5; `325` total residential parcels incl. KC 55+) to lose their `<= 1.0 mi` walk zone (`44` gain).
- **Privacy-Clean Street Lookup (`v4_street_transport_lookup`):** Summarizes all **`1,696`** street segments covering **`26,881`** residential parcels with **zero house numbers, owner names, TLIDs, or raw addresses**. Across street centroids, **`215`** street segments (`3,691`** residential parcels) cross from `<= 1.0 mi` to `> 1.0 mi` under Option 0:

| Normalized Street (Zero PII) | City | Option 0 Shift | Res. Parcels | Cur. Road Mi | Opt 0 Road Mi | Opt 0 Delta | Opt 1 Road Mi |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| SW LOCUST ST | PORTLAND | #1: Metzger -> Charles F. Tigard | 111 | 0.93 mi | 2.40 mi | +1.47 mi | 0.93 mi |
| SW PINE ST | PORTLAND | #1: Metzger -> Charles F. Tigard | 104 | 0.97 mi | 2.21 mi | +1.24 mi | 0.97 mi |
| SW OAK ST | PORTLAND | #1: Metzger -> Charles F. Tigard | 101 | 0.85 mi | 2.20 mi | +1.35 mi | 0.85 mi |
| SW SPRUCE ST | PORTLAND | #1: Metzger -> Charles F. Tigard | 79 | 0.79 mi | 1.98 mi | +1.19 mi | 0.79 mi |
| SW CEDARCREST ST | PORTLAND | #1: Metzger -> Charles F. Tigard | 78 | 0.95 mi | 2.68 mi | +1.73 mi | 0.95 mi |
| SW 80TH AVE | PORTLAND | #1: Metzger -> Charles F. Tigard | 70 | 0.78 mi | 2.37 mi | +1.59 mi | 0.78 mi |
| SW 82ND AVE | PORTLAND | #1: Metzger -> Charles F. Tigard | 69 | 0.60 mi | 2.09 mi | +1.49 mi | 0.60 mi |
| SW MAPLELEAF ST | PORTLAND | #1: Metzger -> Charles F. Tigard | 68 | 0.87 mi | 2.29 mi | +1.41 mi | 0.87 mi |
| SW GREENBURG RD | PORTLAND | #1: Metzger -> Charles F. Tigard | 65 | 0.63 mi | 1.23 mi | +0.60 mi | 0.63 mi |
| SW 90TH AVE | PORTLAND | #1: Metzger -> Charles F. Tigard | 64 | 0.16 mi | 1.94 mi | +1.78 mi | 0.16 mi |
| SW SEQUOIA DR | TUALATIN | #8: Bridgeport -> Edward Byrom | 62 | 0.26 mi | 2.48 mi | +2.22 mi | 0.26 mi |
| SW HALL BLVD | PORTLAND | #1: Metzger -> Charles F. Tigard | 62 | 0.32 mi | 2.00 mi | +1.68 mi | 0.32 mi |
| SW ASPEN RIDGE DR | TIGARD | #4: Alberta Rider -> Deer Creek | 59 | 0.56 mi | 1.08 mi | +0.52 mi | 0.56 mi |
| SW CORAL ST | PORTLAND | #1: Metzger -> Charles F. Tigard | 58 | 0.23 mi | 2.00 mi | +1.77 mi | 0.23 mi |
| SW CROWN DR | TIGARD | #4: Alberta Rider -> Deer Creek | 55 | 0.99 mi | 1.33 mi | +0.33 mi | 0.99 mi |

---

## 3. School-Level & 10-Option Walk-Zone Coverage (`ORS 327.043` 1.0-Mile Rule)

Weighting each open school's family-eligible parcels (`~is_king_city_55_plus`) proportionally so every policy option conserves the exact `2031-32 v2_Base` district enrollment of **`4,282.9`** (`max |diff| = 9.09e-13`), and weighting TWI-only districtwide magnets (`Metzger` & `Bridgeport` in `Options 0, 1b, 2, 3a, 5B`) across all `25,957` districtwide family-eligible parcels, produces the following school-level walk-zone shift:

| School (2031-32 v2_Base) | SQ Headcount | SQ Walk % (Mean Mi) | Opt 0 Headcount | Opt 0 Walk % (Mean Mi) | Opt 1 Headcount | Opt 1 Walk % (Mean Mi) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| Alberta Rider | 255.3 | 85.7% (0.58 mi) | 0.0 [Closed] | — | 352.4 | 79.7% (0.64 mi) |
| Art Rutkin | 442.1 | 98.8% (0.63 mi) | 530.0 [Geo Zone] | 55.9% (1.07 mi) | 442.1 | 98.8% (0.63 mi) |
| Bridgeport | 448.5 | 40.7% (1.35 mi) | 253.4 [TWI Hub] | 3.1% (4.74 mi) | 448.5 | 40.7% (1.35 mi) |
| Charles F. Tigard | 406.2 | 55.2% (0.91 mi) | 532.3 [Geo Zone] | 22.5% (1.78 mi) | 406.2 | 55.2% (0.91 mi) |
| Deer Creek | 490.0 | 77.5% (0.78 mi) | 539.3 [Geo Zone] | 87.6% (0.63 mi) | 341.9 | 80.1% (0.77 mi) |
| Durham | 377.8 | 59.4% (0.91 mi) | 377.8 [Geo Zone] | 59.4% (0.91 mi) | 377.8 | 59.4% (0.91 mi) |
| Edward Byrom | 279.3 | 89.3% (0.64 mi) | 385.8 [Geo Zone] | 65.3% (0.91 mi) | 279.3 | 89.3% (0.64 mi) |
| James Templeton | 490.7 | 76.6% (0.78 mi) | 490.7 [Geo Zone] | 76.6% (0.78 mi) | 490.7 | 76.6% (0.78 mi) |
| Mary Woodward | 259.4 | 27.0% (1.78 mi) | 375.8 [Geo Zone] | 33.1% (1.60 mi) | 310.4 | 24.9% (1.81 mi) |
| Metzger | 498.9 | 59.0% (0.92 mi) | 256.5 [TWI Hub] | 8.0% (4.00 mi) | 498.9 | 59.0% (0.92 mi) |
| Tualatin | 334.7 | 52.7% (0.95 mi) | 541.3 [Geo Zone] | 28.5% (1.57 mi) | 334.7 | 52.7% (0.95 mi) |
| District Neighborhood K-5 | 4,282.9 | 66.1% (0.92 mi) | 4,282.9 | 47.8% (1.54 mi) | 4,282.9 | 65.3% (0.93 mi) |

Across all **10 policy options** evaluated under `1.28x` Base circuity (`1.20x` Low / `1.35x` High sensitivity), `50` bus-eligible students per corridor route (`45` High / `55` Low), a **`+0.50x`** cross-district TWI hub shuttle dispersion factor (`33.3` riders/shuttle across non-local zones), **`$95,000/route-yr`** (`$80k–$115k`), and Oregon **`ORS 327.013`** (`70%` State School Fund / `30%` TTSD local share):

| Policy Option | Walk <=1 Mi (1.35x-1.20x) | Delta Bus Students | Perm. Routes (Corr + TWI) | Swing Rt-Yrs | 10-Yr Gross (100%) | 10-Yr Local (30%) | v3 Net Pre-Trans. | v4 Net After 30% Local | v4 Net After 100% Gross |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Status Quo Baseline | 66.1% (63.4%-69.8%) | 0.0 | 0.00 + 0.00 = 0.00 | 0 | $0.00M | $0.00M | $0.00M | $0.00M | $0.00M |
| Option 0 TTSD Proposed B2 | 47.8% (45.8%-50.7%) | +785.0 | 15.70 + 4.59 = 20.29 | 14 | $18.68M | $5.60M | +$7.44M | +$1.84M | -$11.24M |
| Option 1 Keep AR West Redraw | 65.3% (62.7%-68.6%) | +36.5 | 0.73 + 0.00 = 0.73 | 0 | $0.55M | $0.17M | $0.00M | -$0.17M | -$0.55M |
| Option 1b West Redraw Plus TWI | 53.5% (51.7%-55.6%) | +542.6 | 10.85 + 4.59 = 15.44 | 0 | $11.74M | $3.52M | $0.00M | -$3.52M | -$11.74M |
| Option 2 Mothball Swing Reopen | 53.5% (51.7%-55.6%) | +542.6 | 10.85 + 4.59 = 15.44 | 14 | $15.46M | $4.64M | +$2.05M | -$2.59M | -$13.41M |
| Option 3a With B2 Cascade | 47.5% (45.6%-50.3%) | +796.0 | 15.92 + 4.59 = 20.51 | 14 | $18.87M | $5.66M | +$8.59M | +$2.93M | -$10.28M |
| Option 3b Direct West No Cascade | 60.3% (57.5%-64.3%) | +251.1 | 5.02 + 0.00 = 5.02 | 17 | $5.91M | $1.77M | +$7.44M | +$5.67M | +$1.53M |
| Option 4 Alt Closure Mary Woodward | 62.7% (59.5%-66.8%) | +146.1 | 2.92 + 0.00 = 2.92 | 0 | $2.50M | $0.75M | -$18.51M | -$19.26M | -$21.01M |
| Option 5A Trigger West Redraw | 65.3% (62.7%-68.6%) | +36.5 | 0.73 + 0.00 = 0.73 | 0 | $0.55M | $0.17M | $0.00M | -$0.17M | -$0.55M |
| Option 5B Trigger Closure | 47.8% (45.8%-50.7%) | +785.0 | 15.70 + 4.59 = 20.29 | 0 | $13.49M | $4.05M | +$3.90M | -$0.15M | -$9.60M |

---

## 4. 2-Year Swing-Site Shuttles & `2027-2036` Financial Integration (Sensitivity Matrix)

### 2-Year Swing-Site Shuttle Audit (`2028-29` Durham -> AR & `2029-30` Bridgeport -> AR)
TTSD's closure report estimates **`$2.50M`** in bond portable avoidance by busing Durham (`2028-29`) and Bridgeport (`2029-30`) to the vacated Alberta Rider building. Using exact `EPSG:2913` distances (`1.28x` circuity), **`0.0%`** of Durham or Bridgeport parcels lie within `1.0 mi` of Alberta Rider (`2.99 mi` parcel mean / `3.30 mi` school-to-school for Durham; `4.59 mi` parcel mean / `5.72 mi` school-to-school for Bridgeport):

| Swing Regime | 2028-29 Durham -> AR | 2029-30 Bridgeport -> AR | Total Shuttle Rt-Yrs | Swing Gross (100%) | Swing Local (30%) | Net vs $2.50M Bond (Gross) | Net vs $2.50M Bond (Local) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Options 0, 2, 3a (With East B2 TWI) | 392.2 K-5 (2.99 mi -> 8 rts) | 250.6 K-5 (4.59 mi -> 6 rts) | 14 | $1,330,000 | $399,000 | $1,170,000 | $2,101,000 |
| Option 3b (No East B2 Cascade) | 392.2 K-5 (2.99 mi -> 8 rts) | 443.5 K-5 (4.59 mi -> 9 rts) | 17 | $1,615,000 | $484,500 | $885,000 | $2,015,500 |

### Low / Base / High Transport Sensitivity & `$50M` Capital Replacement Risk (`2027-2036`)
Holding `1.28x` Base walk-zone eligibility while varying bus route capacity (`55` / `50` / `45` students per route) and annual route cost (`$80k` / `$95k` / `$115k`) alongside Milestone 3's `$50.00M` Art Rutkin replacement-school benchmark:

| Policy Option | 10-Yr Local Cost (Low / Base / High) | 10-Yr Gross Cost (Low / Base / High) | $50M AR Repl. Risk | Net Local Incl. $50M Risk | Net Gross Incl. $50M Risk |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Status Quo Baseline | $0.00M / $0.00M / $0.00M | $0.00M / $0.00M / $0.00M | $0.00M | $0.00M | $0.00M |
| Option 0 TTSD Proposed B2 | $4.30M / $5.60M / $7.52M | $14.32M / $18.68M / $25.06M | $50.00M | -$48.16M | -$61.24M |
| Option 1 Keep AR West Redraw | $0.13M / $0.17M / $0.22M | $0.42M / $0.55M / $0.75M | $0.00M | -$0.17M | -$0.55M |
| Option 1b West Redraw Plus TWI | $2.70M / $3.52M / $4.74M | $8.99M / $11.74M / $15.79M | $0.00M | -$3.52M | -$11.74M |
| Option 2 Mothball Swing Reopen | $3.56M / $4.64M / $6.22M | $11.85M / $15.46M / $20.72M | $0.00M | -$2.59M | -$13.41M |
| Option 3a With B2 Cascade | $4.34M / $5.66M / $7.59M | $14.47M / $18.87M / $25.31M | $50.00M | -$47.07M | -$60.28M |
| Option 3b Direct West No Cascade | $1.39M / $1.77M / $2.39M | $4.65M / $5.91M / $7.96M | $50.00M | -$44.33M | -$48.47M |
| Option 4 Alt Closure Mary Woodward | $0.57M / $0.75M / $1.01M | $1.91M / $2.50M / $3.36M | $0.00M | -$19.26M | -$21.01M |
| Option 5A Trigger West Redraw | $0.13M / $0.17M / $0.22M | $0.42M / $0.55M / $0.75M | $0.00M | -$0.17M | -$0.55M |
| Option 5B Trigger Closure | $3.10M / $4.05M / $5.45M | $10.33M / $13.49M / $18.15M | $50.00M | -$50.15M | -$59.60M |

![Figure 15: ORS 327.043 Walk-Zone Loss, Busing Demand and ORS 327.013 Net 10-Year Financial Impact](figures/15_walk_zone_and_transportation_impact.png)

---

## 5. Methodology, Privacy Safeguards & Limitations

1. **Circuity-Adjusted Distance Proxy (`EPSG:2913`):** Straight-line Oregon North State Plane (`EPSG:2913`) feet are converted to miles (`5,280 ft/mi`) and scaled by `1.28x` Base (`1.20x–1.35x`) rather than full street-network Dijkstra routing (`estimated_road_miles`). In hilly or cul-de-sac Bull Mountain and King City neighborhoods, true walk/bus path ratios can exceed `1.35x`, meaning `1.28x` may slightly understate walk-zone losses.
2. **Oregon Statutory Frameworks (`ORS 327.043` & `ORS 327.013`):** Walk zones follow ORS 327.043 / TTSD Policy EEA (`<= 1.0 mi` elementary threshold; note hazardous-route exceptions inside `1.0 mi` are not separately mapped and could add supplemental routes). Transportation cost sharing applies Oregon's standard `70%` State School Fund Transportation Grant (`ORS 327.013`) and `30%` local district net burden (`data_status="scenario_estimate"`), while reporting BOTH `30% Local` and `100% Gross` taxpayer burdens because state transportation grants draw from shared statewide K-12 revenue.
3. **TWI-Only Magnet Weighting & Hub Shuttles:** When Metzger (`256.5` K-5) and Bridgeport (`253.4` K-5) convert to `twi_only_districtwide` schools (`Options 0, 1b, 2, 3a, 5B`), neighborhood English-strand zones shift out via `#1`, `#7`, and `#8` while TWI seats are weighted proportionally across all `25,957` districtwide family-eligible parcels (`92.0%` and `96.9%` `> 1.0 mi`). Because cross-district magnet riders are dispersed across all non-local zones, TWI shuttles incur a transparent `+0.50x` route dispersion factor (`~4.59` hub shuttle routes on top of corridor delta routes).
4. **Option 2 & Delayed Trigger Timing:** `Option 2` reflects `2` B2 closure/swing years (`2028-29` and `2029-30` at Option 0's permanent route rate plus `14` swing shuttle route-years) followed by `7` reopened years (`2030-31..2036-37`) under Option 1b zones; `Options 1/1b/5A` model `8` active operating years and `Option 5B` models `7` active operating years (`0` swing years).
5. **Privacy Guarantee & RLIS Parcel Limits:** `v4_street_lookup.parquet` / `.csv` and `v4_street_transport_lookup.parquet` / `.csv` strip all leading house numbers and contain zero `SITEADDR`, `OWNER1`, `TLID`, or individual lot identifiers (`1,696` aggregated street groups across `26,881` residential parcels). Family-eligible parcel weights exclude the `924` age-restricted `King City 55+` lots (`Alberta Rider & JURIS_CITY == "KING CITY"`) while keeping proportional parcel counts inside each school zone uniform across neighborhoods.
