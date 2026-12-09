# Cross-Cycle Track 3: Informed Bidding vs. Mechanical Rationing (2023 Pre-FINI Cold Market + 2025 Transition + 2026 Boom, N = 279)

## 1. 2023 Pre-FINI Extraction & Reconciliation Audit (`micro_allot_panel_2023_53.csv`)
- **Sample**: **53 / 53 (100.0%)** Pre-FINI Main Board IPOs (listed Jan–Nov 2023, prior to FINI launch on 2023-11-22).
- **Exact Tier & Applicant Reconciliation**:
  - `app_diff == 0`: **52 / 53** exact match between extracted Pool A + Pool B (+7 Employee Preferential in `1284.HK`) applicants and disclosed total valid applicants.
  - `alloc_rel_diff == 0`: **52 / 53** exact share reconciliation against `public_shares_final` (`col_CT`).
  - **Audit fixes applied from raw PDF inspection**: (i) `2402.HK` omitted the `POOL A` table header because it had 0 Pool B applications (max application HK\$3.04M at max price); assigned to Pool A; (ii) `1284.HK` had 7 Employee Preferential Offering applications (1,500,000 shares) printed after Pool B on PDF p. 14; separated from Pool B (`30` Pool B applicants, `191,250,000` Pool B shares); (iii) `2439.HK` International Offering was disclosed as under-subscribed with `200,000,000` final International shares allocated out of `225,000,000` initial (`intl_sub_ratio = 0.8889x`).
- **Zero-Pool-B Abstention in 2023**: **6 / 53 (11.3%)** cold 2023 deals had **0 Pool B applications** (`2402.HK, 1405.HK, 2486.HK, 2416.HK, 9930.HK, 9860.HK`), directly demonstrating Pool B abstention in weak deals (mean IR of those 6 deals: **-7.46%**, break rate **66.7%**).
- **International Offering & Placee Concentration**: **53 / 53 (100.0%)** parsed with `intl_sub_ratio`, `intl_placees_n`, and `Top 1 / 5 / 10 / 25` placee shares; **53 / 53 (100.0%)** strictly monotonic (`Top 1 <= Top 5 <= Top 10 <= Top 25`).

## 2. Three-Regime Cross-Cycle Architecture (`micro_allot_panel_cross_cycle_279.csv`, N = 279)
| Regime | N | Mean IR (%) | Break Rate (%) | Med Pub Sub (x) | Mean Pool B Demand Share (%) | Zero-Pool-B Deals | Med Intl Sub (x) | Mean Pool B Min Fill (%) |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| `2023_PreFINI_Cold` | 53 | +4.57% | 35.8% | 6.33x | 32.12% | 6 (11.3%) | 1.41x | 44.49% |
| `2025_Transition` | 113 | +33.49% | 31.0% | 317.54x | 57.07% | 1 (0.9%) | 5.46x | 6.72% |
| `2026_Boom` | 113 | +53.15% | 23.0% | 1073.37x | 69.16% | 0 (0.0%) | 9.02x | 1.98% |
| `Pooled_CrossCycle` | 279 | +35.96% | 28.7% | 274.44x | 57.23% | 7 (2.5%) | 4.20x | 11.28% |

## 3. Winner vs. Loser Pool B Asymmetry & Abstention (`table_cross_cycle_asymmetry.csv`)
- **2023 Pre-FINI (`N=53`)**:
  - **Losers (IR < 0%, N=19)** vs. **Winners (IR >= 0%, N=34)**:
    - Mean Pool B Demand Share: **25.35%** vs. **35.91%** (Welch $t=+2.01$, $p=0.0514$).
    - Zero-Pool-B Abstention Rate: **4/19 (21.1%)** in losers vs. **2/34 (5.9%)** in winners.
- **Pooled Cross-Cycle (`N=279`)**:
  - **Losers (IR < 0%, N=80)** vs. **Winners (IR >= 0%, N=199)**:
    - Mean Pool B Demand Share: **47.08%** vs. **61.31%** (Welch $t=+5.10$, $p=1.11e-06$).
    - Zero-Pool-B Abstention Rate: **5/80 (6.2%)** in losers vs. **2/199 (1.0%)** in winners.

## 4. Selectivity Regressions (`table_cross_cycle_selectivity_regs.csv`)
- **2023 Pre-FINI (`N=53`, HC3 & Month-Clustered SEs + Webb WCR Bootstrap)**:
  - Horse-Race IR (`2023_M5a`): `poolB_share_pub_demand_pct` = **+0.182** ($t_{\text{HC3}}=+0.93$, $p=0.3532$, $p_{\text{WCR}}=0.2156$); `log_intl_sub` = **-6.21** ($t_{\text{HC3}}=-0.23$, $p=0.8209$).
  - Break LPM (`2023_M8a`): `log_intl_sub` = **+0.0652** ($t_{\text{HC3}}=+0.25$, $p=0.8015$, $p_{\text{WCR}}=0.8729$).
- **Pooled Cross-Cycle (`N=279`, with Regime FE & Month-Clustered SEs + Webb WCR Bootstrap)**:
  - Horse-Race IR (`Pooled279_M5a` / `M5b`): `poolB_share_pub_demand_pct` = **+0.314** ($p_{\text{HC3}}=0.3650$, $p_{\text{WCR}}=0.4307$); `log_poolB_to_poolA` = **-0.72** ($p_{\text{HC3}}=0.5062$); `log_intl_sub` = **-2.58** ($t_{\text{HC3}}=-0.35$, $p=0.7291$, $p_{\text{WCR}}=0.6948$); `log_pub_sub` = **+11.68** ($p_{\text{HC3}}=0.0024$).
  - Break Avoidance (`is_break`: IR < 0%):
    - LPM (`Pooled279_M8a`): `log_intl_sub` = **-0.0385** ($t_{\text{HC3}}=-0.82$, $p_{\text{HC3}}=0.4126$, $t_{\text{MonthClust}}=-0.76$, $p_{\text{WCR}}=0.4877$).
    - Logit AME (`Pooled279_M10a`): `log_intl_sub` AME = **-0.0589** ($p_{\text{HC3}}=0.2137$).

## 5. Within-Strata Fill–Return Correlations & Pool-A-Parity Covariance Decomposition (`table_cross_cycle_cov_decomposition.csv`)
### Panel B: Structural Pool-A-Parity Counterfactual (`Pool B Min`)
| Sample | N | Total Cov(q_B, IR) (pp) | Mechanical Pool-A-Parity Crowd (pp / %) | Pool B Differential Selectivity Wedge (pp / %) |
|:---|---:|---:|---:|---:|
| `2023_PreFINI` | 47 | -4.134 | -1.985 (48.0%) | -2.149 (52.0%) |
| `2025_Transition` | 112 | -2.830 | -1.222 (43.2%) | -1.608 (56.8%) |
| `2026_Boom` | 113 | -1.058 | -1.112 (105.0%) | +0.053 (-5.0%) |
| `Pooled_CrossCycle` | 272 | -4.656 | -2.578 (55.4%) | -2.078 (44.6%) |

### Within Institutional & Retail Heat Terciles (Pool B Min, Pooled N=272 positive-Pool-B deals & 2023 N=47)
- **Pooled Institutional Terciles**:
  - T1_Cold_Intl (N=86): Mean IR=+18.96%, Break=32.6%, Cov=-6.767 pp, r=-0.336 (p=0.0015)
  - T2_Warm_Intl (N=93): Mean IR=+42.77%, Break=39.8%, Cov=-2.515 pp, r=-0.200 (p=0.0551)
  - T3_Hot_Intl (N=93): Mean IR=+48.10%, Break=10.8%, Cov=-0.517 pp, r=-0.241 (p=0.0201)
- **Pooled Retail Heat Terciles**:
  - T1_Cold_Retail (N=86): Mean IR=+2.58%, Break=41.9%, Cov=-2.570 pp, r=-0.321 (p=0.0026)
  - T2_Warm_Retail (N=93): Mean IR=+20.52%, Break=32.3%, Cov=-0.151 pp, r=-0.120 (p=0.2505)
  - T3_Hot_Retail (N=93): Mean IR=+85.49%, Break=9.7%, Cov=-0.009 pp, r=-0.205 (p=0.0490)
- **2023 Pre-FINI Institutional Terciles**:
  - T1_Cold_Intl (N=16): Mean IR=+12.91%, Break=31.2%, Cov=-8.469 pp, r=-0.587 (p=0.0169)
  - T2_Warm_Intl (N=16): Mean IR=+1.45%, Break=43.8%, Cov=-1.917 pp, r=-0.314 (p=0.2357)
  - T3_Hot_Intl (N=15): Mean IR=+3.82%, Break=20.0%, Cov=-2.067 pp, r=-0.296 (p=0.2845)

## 6. Explicit Identification Boundary (Preserved Across All 3 Regimes)
- **Observable from public disclosures**: Pool A (<HK\$5M) vs. Pool B (>=HK\$5M) valid applicant counts, shares applied for, exact ballot fill rates, and International Offering oversubscription / placee counts / Top-1/5/10/25 concentration.
- **Strictly unobservable without private account-level IDs**: Account-level order timing, cross-deal bidder persistence across sequential IPOs, within-pool heterogeneity (HNWI vs. syndicate vs. broker-split retail accounts), and bookbuilder discretionary client-level allocation in the international tranche (especially pre-FINI where CCASS/paper multi-account splitting was less constrained than post-FINI HKID deduplication).
