# Track 3: Informed Bidding vs. Mechanical Rationing Using Public FINI Micro-Disclosures (2025Q1–2026Q3, N = 226)

## 1. Allotment PDF Inventory & FINI Micro-Disclosure Architecture

### 1.1 Source Coverage (`inventory_allot_pdfs_226.csv`)
- **2025Q1–2025Q3 on disk** (`pipeline/prospectus_pipeline/datasets/HKIPO_2025-*/data/allot/`): **66 / 66** PDFs & JSONL page texts (2025Q1 = 15, 2025Q2 = 27, 2025Q3 = 24).
- **2025Q4 official HKEXnews cache** (`analysis/out/gap_completion/rock_micro/q4_allot_cache/`, retrieved directly from `allotment_index.json` official HKEXnews URLs): **47 / 47** PDFs & JSONLs.
- **2026Q1–2026Q3 on disk** (`pipeline/prospectus_pipeline/data/allot/` + audited `allocation_tiers_all113_official.csv` + `table4_2026_all113_retail_ballot_returns.csv`): **113 / 113** PDFs & JSONLs (2026Q1 = 38, 2026Q2 = 45, 2026Q3 = 30).
- **Total Verified Census**: **226 / 226 (100.0%)** Main Board IPOs.

### 1.2 Extraction & Reconciliation Audit
- **International Offering & Placee Concentration**: **226 / 226 (100.0%)** extracted with `intl_placees_n`, `intl_sub_ratio`, and all 4 Placee Concentration tiers (`Top 1`, `Top 5`, `Top 10`, `Top 25`) strictly monotonic (`Top 1 <= Top 5 <= Top 10 <= Top 25`, 0 violations).
- **Pool A (<HK$5M) vs. Pool B (>=HK$5M) Tier Demand**: **223 / 226** exact match (`app_diff <= 1`) against master `public_applicants`, and **222 / 226** within 1% of master `public_shares_final` (the 2026 exceptions `2476.HK` and `1377.HK` match `app_diff == 0` exactly and differ on `alloc_sum` by their exact Employee Preferential shares `482,000` and `60,300`; three 2025 wrapped-table PDFs `3750.HK`, `2592.HK`, `2693.HK` match within 0.5–2.9%).
- **Statutory Pool Cutoff Verification**: Across 4,502 labeled 2026 tier rows, HKEX assigns Pool A vs. Pool B strictly via `applied_shares * max_offer_price_hkd <= HK$5,000,000` (excluding 1.0085% brokerage/levies) with **0 mismatches out of 4,502 rows**.

### 1.3 Descriptive Micro-Structure (`table_allot_disclosure_summary_226.csv`)
| Micro-Metric (N = 226) | Mean | SD | P25 | Median | P75 |
|:---|---:|---:|---:|---:|---:|
| Pool A Applicants | 128,996 | 91,700 | 44,822 | 123,720 | 193,106 |
| Pool B Applicants | 9,586 | 10,286 | 666 | 6,750 | 16,325 |
| Pool A Oversubscription (Init x) | 944.7 | 1,264.3 | 94.1 | 342.2 | 1,336.6 |
| Pool B Oversubscription (Init x) | 2,649.6 | 3,577.1 | 122.8 | 792.5 | 4,013.3 |
| Pool B Share of Public Demand (%) | 63.12% | 17.35% | 54.71% | 67.82% | 75.84% |
| Pool B / Pool A Demand Ratio | 2.28 | 1.44 | 1.21 | 2.11 | 3.14 |
| Intl Institutional Oversub (x) | 10.05x | 9.78x | 2.53x | 7.12x | 14.63x |
| Intl Number of Placees | 143.4 | 86.8 | 95 | 120 | 162 |
| Top-5 Placee Share (% Intl) | 57.55% | 19.60% | 41.90% | 55.25% | 70.68% |
| Top-25 Placee Share (% Intl) | 97.37% | 11.68% | 90.07% | 99.16% | 103.83% |

---

## 2. Econometric Test 1: Sophisticated/Large-Bidder Selectivity vs. Total Retail Crowd Heat (`table_reg_selectivity_predicts_ir.csv`)

Holding **total public oversubscription** (`log_pub_sub`) plus `log_proceeds`, `is_ah_dual_listed`, `cornerstone_pct_of_offering`, `post_aug2025_prospectus`, and prior-month `hsi_prev_m_ret` constant (N = 226, HC3 and 21-month-clustered SEs):

- **Pool B Relative Demand (`log_poolB_to_poolA`) alone (M3)**:
  - Coefficient on `initial_return_pct`: **+1.50** (t_HC3 = +0.10, p = 0.9187; t_MonthClust = +0.46, p_WCR = 0.7447).
- **Full Horse-Race (M5: Pool B/A Ratio + Institutional Oversub + Placees + Top-5 Concentration + Total Public Sub)**:
  - `log_poolB_to_poolA`: **+1.13** (t_HC3 = +0.09, p = 0.9316; p_WCR = 0.7578).
  - `log_intl_sub` (Institutional Oversub): **-0.83** (t_HC3 = -0.10, p = 0.9222; p_WCR = 0.8889).
  - `log_intl_placees` (Placee Breadth): **+1.34** (t_HC3 = +0.08, p = 0.9362).
  - `log_pub_sub` (Total Public Crowd Heat): **+13.01** (t_HC3 = +2.51, p = 0.0121).
- **Negative-Return / Break-Rate Avoidance (`is_break`: IR < 0%, M8 LPM)**:
  - `log_poolB_to_poolA`: **-0.0249** (t_HC3 = -0.33, p = 0.7391; p_WCR = 0.2042).
  - `log_intl_sub`: **-0.0916** (t_HC3 = -1.90, p = 0.0569; t_MonthClust = -2.53, p = 0.0113, p_WCR = 0.0190).

---

## 3. Econometric Test 2: Within-Strata Survival of Fill–Return Covariance (`table_strata_fill_return_cov.csv`)

### Within Institutional Demand Terciles (N = 226, Pool B Min Tier)
| Institutional Demand Stratum | N | Mean IR (%) | Break Rate (%) | Mean Pool B Share (%) | Mean Fill (%) | Const-Fill Gross (%) | Actual Gross (%) | Fill–Return Cov (pp) | Corr(q, IR) | p-val |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| T1_Cold_Intl | 75 | +36.31% | 34.7% | 49.97% | 10.09% | +3.662% | -0.904% | -4.566 | -0.276 | 0.0164 |
| T2_Warm_Intl | 75 | +42.19% | 38.7% | 66.86% | 2.52% | +1.062% | -0.069% | -1.131 | -0.243 | 0.0357 |
| T3_Hot_Intl | 75 | +52.09% | 6.7% | 73.35% | 0.42% | +0.217% | +0.134% | -0.083 | -0.166 | 0.1535 |

### Within Retail Crowd Heat Terciles (N = 226, Pool B Min Tier)
| Retail Heat Stratum | N | Mean IR (%) | Break Rate (%) | Mean Pool B Share (%) | Mean Fill (%) | Const-Fill Gross (%) | Actual Gross (%) | Fill–Return Cov (pp) | Corr(q, IR) | p-val |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| T1_Cold_Retail | 75 | +8.72% | 40.0% | 47.14% | 12.54% | +1.093% | -0.912% | -2.005 | -0.204 | 0.0791 |
| T2_Warm_Retail | 75 | +33.08% | 28.0% | 68.71% | 0.44% | +0.144% | +0.038% | -0.106 | -0.246 | 0.0333 |
| T3_Hot_Retail | 75 | +88.79% | 12.0% | 74.34% | 0.05% | +0.044% | +0.035% | -0.009 | -0.226 | 0.0516 |

---

## 4. Econometric Test 3: Formal Fill–Return Covariance Decomposition (`table_cov_decomposition.csv`)

### Panel A: Exact Orthogonal Projection Decomposition
Decomposing $\text{Cov}(q_{i,k}, IR_i) \equiv \text{Cov}(\hat{q}^{\text{crowd}}_{i,k}, IR_i) + \text{Cov}(\hat{q}^{\text{relB}}_{i,k}, IR_i) + \text{Cov}(\hat{q}^{\text{inst}}_{i,k}, IR_i) + \text{Cov}(\hat{\varepsilon}_{i,k}, IR_i)$:

- **2026 Audited Census — 1-Lot Cash (N = 113)**:
  - Const-Fill Gross = **+5.729%**, Actual Gross = **+2.083%**, Total $\text{Cov}(q, IR)$ = **-3.646 pp**
  - Common-Heat / Pool A Crowd: **-3.511 pp (96.3%)**
  - Pool B Relative Selectivity: **-0.286 pp (7.8%)**
  - Institutional Selectivity: **+0.051 pp (-1.4%)**
  - Ballot-Rule Residual: **+0.101 pp (-2.8%)**
- **2026 Audited Census — Pool B Min (N = 113)**:
  - Const-Fill Gross = **+1.053%**, Actual Gross = **-0.005%**, Total $\text{Cov}(q, IR)$ = **-1.058 pp**
  - Common-Heat / Pool A Crowd: **-0.996 pp (94.1%)**
  - Pool B Relative Selectivity: **-0.162 pp (15.3%)**
  - Institutional Selectivity: **-0.001 pp (0.1%)**
  - Ballot-Rule Residual: **+0.100 pp (-9.5%)**
- **Full 2025–2026 Panel — Pool B Min (N = 225)**:
  - Const-Fill Gross = **+1.889%**, Actual Gross = **-0.280%**, Total $\text{Cov}(q, IR)$ = **-2.169 pp**
  - Common-Heat / Pool A Crowd: **-1.986 pp (91.6%)**
  - Pool B Relative Selectivity: **-0.314 pp (14.5%)**
  - Institutional Selectivity: **-0.014 pp (0.7%)**
  - Ballot-Rule Residual: **+0.145 pp (-6.7%)**

### Panel B: Direct Structural Pool-A-Parity Counterfactual (Pool B Min)
- **2026 Census (N = 113)**: Total $\text{Cov}(q_B, IR)$ = **-1.058 pp** = Mechanical Pool-A-Parity Crowd (**-1.112 pp**, 105.0%) + Pool B Differential Selectivity Wedge (**+0.053 pp**, -5.0%).
- **2025 Cohort (N = 112)**: Total $\text{Cov}(q_B, IR)$ = **-2.830 pp** = Mechanical Pool-A-Parity Crowd (**-1.222 pp**, 43.2%) + Pool B Differential Selectivity Wedge (**-1.608 pp**, 56.8%).
- **Full 2025–2026 (N = 225)**: Total $\text{Cov}(q_B, IR)$ = **-2.169 pp** = Mechanical Pool-A-Parity Crowd (**-1.217 pp**, 56.1%) + Pool B Differential Selectivity Wedge (**-0.952 pp**, 43.9%).

*Key Synthesis*: Across the full 2025–2026 panel ($N=225$), 43.9% of Pool B's negative fill–return covariance (and 56.8% in 2025, which spans colder Pre-Reform PN18 offerings) stems from Pool B bidders differentially pulling back from weak deals relative to Pool A; by 2026, when every deal is heavily oversubscribed under Mechanism B, 94%–105% of Pool B's fill–return covariance reflects common-heat mechanical rationing while institutional oversubscription (`log_intl_sub`, $p_{\text{WCR}}=0.019$) carries the independent downside break-avoidance signal.

---

## 5. Behavioral Asymmetry: Winners vs. Losers (`table_asymmetry_winners_vs_losers.csv`)
- **Losers (IR < 0%, N = 61)** vs. **Winners (IR >= 0%, N = 165)**:
  - Pool B Share of Public Demand: **53.86%** (Losers) vs. **66.54%** (Winners), Welch $t = +4.91$ ($p = 3.66e-06$).
  - Median Pool B / Pool A Demand Ratio: **1.36** (Losers) vs. **2.65** (Winners).
  - Median Institutional Oversubscription: **3.88x** (Losers) vs. **9.54x** (Winners), Mann–Whitney $p = 0.0001$.
  - Mean Pool B Min Fill Rate: **9.39%** (Losers) vs. **2.51%** (Winners).

---

## 6. Explicit Identification Boundary: What Public Micro-Disclosures Can vs. Cannot Identify

| Dimension | Identifiable from Public Pool A / Pool B / Institutional Microdata? | Strictly Unidentifiable Without Private Account-Level IDs |
|:---|:---|:---|
| **Ticket-Size Selectivity** | **Yes.** Exact valid applicant counts and shares applied for in every order-size bracket (`Pool A < HK$5M` vs. `Pool B >= HK$5M`) identify whether large-ticket bidders withdraw from weak deals and pile into strong deals beyond small-ticket retail crowd heat. | **Within-pool heterogeneity:** Whether a Pool B application reflects one informed HNWI, a family office, or a syndicate, and whether Pool A contains sophisticated small-ticket momentum accounts. |
| **Institutional Informed Demand** | **Yes.** `International Offering` oversubscription multiple, `No. of placees`, and `Top-1 / 5 / 10 / 25` concentration shares measure institutional book depth and concentration directly. | **Bookbuilder discretion & client identity:** Which specific institutional accounts received allocations in hot vs. cold deals (except disclosed connected clients / size-based double-dippers), and whether anchor orders had private price limits in the book. |
| **Rationing Mechanism Decomposition** | **Yes.** Exact ballot-schedule fill rates and Pool A / Pool B oversubscription ratios let us decompose the Rock (1986) fill–return covariance into mechanical common-crowd rationing vs. Pool B relative selectivity. | **Order timing & cross-deal persistence:** Whether the *same* accounts repeatedly avoid losers across sequential IPOs (skill/learning vs. changing marginal entrants) and intra-offer day-by-day margin-book cascades. |
| **Multi-Account Splitting** | **Partially (post-FINI).** FINI enforces unique HKID/passport deduplication across Pool A & Pool B, curbing retail multi-account splitting compared to pre-FINI paper/CCASS regimes. | **Nominee/beneficial-owner splitting:** Related parties or corporate nominees using distinct legal entity IDs across brokers in Pool B or institutional sub-allocations. |
