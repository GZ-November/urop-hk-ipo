# Track 4b Summary (Phase 2): Cash Exit Recovery for 475 Unquoted Delistings, Audit of 274 Excluded IPOs & Post-Delisting Reinvestment Sensitivity

**Script:** `analysis/gap_completion_delist_exits.py`  
**Outputs:** `analysis/out/gap_completion/delist_exits/`
- `roster_475_unquoted_delistings.csv` (475 rows, `HK$331.77B` IPO proceeds, sorted descending by proceeds)
- `roster_274_excluded_ipos_audit.csv` (274 rows, `HK$413.09B` IPO proceeds, sorted descending by proceeds)
- `table8_3_panelB_recomputed.csv` (Table 8.3 Panel B wealth-ratio sensitivity & near-census expansion through `2026-11-12`, under 0% post-delisting cash parking baseline)
- `table8_3_panelB_reinvestment_sensitivity.csv` (Post-delisting cash reinvestment sensitivity across 3 conventions: 0% Cash Parking, 1M HIBOR daily compounding, and HSI-TR reinvestment)

---

## 1. Executive Summary

Using HKEXnews official active/inactive stock rosters (`activestock_sehk_e.json`, `inactivestock_sehk_e.json`), historical HKEXnews issuer announcements/circulars (`.pdf`, `.htm`, `.doc` Rule 3.5 privatization/offer documents, composite scheme documents, Rule 6.01A/liquidation cancellation notices, share-consolidation & bonus circulars), Yahoo Finance HKEX/LSE/SGX/FX series, `market_cache`, and Tencent monthly `qfq`/`hfq` caches (enforcing `_qfq_anchor_ok` and `TR >= Price-Only` with `0` violations across both rosters), we resolve exits and audit exclusions through `2026-11-12`:

1. **475 Unquoted Issuers (`HK$331.77B`)**: Verified return outcomes are recovered for **408 / 475 issuers (85.9%) representing `HK$318.12B` (95.89% of delisted proceeds)** — up from `371 / 475` (`HK$308.21B`, `92.90%`) in Phase 1, cutting unresolved `475` proceeds from `HK$23.56B` to **`HK$13.65B` (`67` issuers, 4.11%)**:
   - **143 / 475 (`HK$98.88B`) are still listed on HKEX** (`130` active trading `HK$89.98B` + `13` suspended `HK$8.90B`, **100% resolved with 0 missing active quotes**; VW price-only loss `-96.31%` / `-96.43%`). Notably, chaining `market_cache` (`1996–2000`) to Yahoo Finance (`2000–2026`) and using HKEXnews first-day `hkex_ir_close_pct` recovers pre-2000 active issuers missing Bloomberg `ir_close_pct` (`0178.HK` Sa Sa `+22.37%` Px / `+320.37%` TR; `1114.HK` Brilliance China `-90.22%` Px / `-53.54%` TR across its 2000 `20:1` split; `0719.HK` Shandong Xinhua `+281.73%` Px / `+640.85%` TR), while `21` unflagged recycled-ticker rows in the original `Still_Listed` bucket are correctly reclassified to their true historical delistings.
   - **171 / 475 (`HK$100.70B`)** are verified compulsory Rule 6.01A / liquidation / insolvency cancellations (`-100%` recovery, adding `1838.HK` China Properties `HK$1.64B`, `1363.HK` CT Environmental `HK$0.54B`, `0153.HK` China Saite `HK$0.41B`, plus China Rongsheng `1101.HK` `HK$14.00B`, Huishan Dairy `6863.HK` `HK$11.63B`, Glorious Property `0845.HK` `HK$10.54B`, Tianhe Chemicals `1619.HK` `HK$5.80B`).
   - **87 / 475 (`HK$110.15B`)** are verified cash privatizations, schemes of arrangement, or general offers (median price-only `-10.28%`, median TR `+16.71%`, VW price-only `-12.10%`, **VW TR `+31.23%`**), adding Phase 2 recoveries including `1589.HK` CNLP (`HK$4.35`, `+33.85%`), `2626.HK` Hunan Nonferrous (`HK$4.20`, `+154.55%` Px / `+157.21%` TR), `1649.HK` IMEEI (`HK$1.80`, `+12.50%`), `1158.HK` Zhejiang New Century Hotel (`HK$18.15`, `+10.00%`), `2387.HK` IDS (`HK$21.00`, `+500.00%` Px / `+684.57%` TR), `1430.HK` Suchuang Gas (`HK$2.50`, `+20.19%` Px / `+26.68%` TR), and `0735.HK` CP Clean Energy (`HK$5.45` with verified `10:1` consolidation -> `HK$0.545` IPO-adj, `-45.50%`).
   - **3 / 475 (`HK$6.49B`)** are share-exchange mergers (`1893.HK` Sinoma, `1389.HK` Ming An, `2277.HK` Huarong Inv; VW TR `+62.91%`), **1 / 475 (`HK$1.60B`)** is a dual-listed HDR withdrawal (`6488.HK` SBI Holdings `+1.71%`), and **3 / 475 (`HK$0.30B`)** are GEM-to-Main-Board transfers whose subsequent Main Board delistings have verified HKEXnews cash exits (`8201.HK` -> `0445.HK` `HK$0.266`, `-33.50%`; `8146.HK` -> `3966.HK` `HK$2.60`, `+642.86%`; `8180.HK` -> `0801.HK`).
   - **Sensitivity-range narrowing (Panel B, `Div_Reinvested_TR`, `N=2,590`, `HK$5,246.17B`):** Recovering `95.89%` of the 475 proceeds narrows the 0%–100% blind Table 8.3 Panel B attrition band by **>93%**:
     - **All IPOs:** `[1.206, 1.239]` (width `0.033`) $\rightarrow$ **`[1.224, 1.225]`** (width `0.001`) vs. HSI TR (and `[2.024, 2.080]` $\rightarrow$ `[2.054, 2.057]` vs. HSI Price).
     - **Excl. Tencent:** `[1.096, 1.129]` (width `0.033`) $\rightarrow$ **`[1.114, 1.115]`** (width `0.001`).
     - **Excl. Tencent & AIA:** `[1.048, 1.083]` (width `0.035`) $\rightarrow$ **`[1.067, 1.068]`** (width `0.001`).

2. **274 Excluded IPOs (`HK$413.09B`)**: Resolved **259 / 274 issuers (94.5%) representing `HK$405.98B` (98.28% of excluded proceeds)** — leaving only `15` issuers (`HK$7.10B`, 1.72%) unresolved:
   - **Unadjusted Consolidations (`54`, `HK$105.79B`)**: **54 / 54 (`HK$105.79B`, 100.00%)** resolved (`37` split-adjusted BBG OTD false flags `HK$102.87B`, `9` Rule 6.01A cancellations `HK$2.12B`, `5` pre-2001 Tencent `qfq`/`YF` active listings `HK$0.52B` incl. `1060.HK`, `1063.HK`, `0993.HK`, `0139.HK`, `0997.HK`, and `3` verified cash privatizations `HK$0.26B` incl. `8236.HK` Powerleader `+250.00%` at `4x`, `0208.HK` Polytec `-92.50%` at `20x`, and `0985.HK` CST `-99.88%` at `800x`).
   - **Unverified Splits (`9`, `HK$2.77B`)**: **9 / 9 (`HK$2.77B`, 100.00%)** resolved (`8` BBG OTD `HK$2.25B` + `1` Tencent `qfq` `2672.HK` `HK$0.52B`).
   - **Recycled or Transferred Tickers (`211`, `HK$304.53B`)**: **196 / 211 (`HK$297.43B`, 97.67%)** resolved across `85` active Chapter 9A transfers (`HK$21.16B`, incl. `8361.HK -> 1736.HK` `-99.45%`), `3` delisted Ch. 9A cash exits (`HK$0.26B`), `60` cash privatizations (`HK$151.63B`), `42` compulsory cancellations (`HK$25.10B`), `3` share-exchange mergers (`HK$21.31B`, adding `0503.HK` China Paradise), `2` dual-listed withdrawals (`HK$77.86B`, adding `6090.HK` Centurion SGX `OU8.SI` alongside `0805.HK` Glencore), and `1` active same-entity listing (`1712.HK` Dragon Mining `+266.50%`).

3. **Near-Census 2,865-IPO Coverage (`99.63%` of Total Proceeds)**: Integrating verified `2,115` + recovered `475` + resolved `274` covers **2,782 IPOs (`HK$5,638.50B`, 99.63% of all `HK$5,659.26B` proceeds)** in `Div_Reinvested_TR` (and `2,783 / 2,865` = `HK$5,638.65B / HK$5,659.40B` = `99.63%` in `Price_Only`). Under the conservative 0% cash-parking baseline, **near-census `WR_vs_HSI_TR` sits within `[1.225, 1.226]` (All), `[1.124, 1.126]` (Excl. Tencent), and `[1.082, 1.084]` (Excl. Tencent & AIA)** across 0%–100% bounds on the remaining `82` unresolved deals (`HK$20.76B`, `0.37%` of total proceeds).

4. **Post-Delisting Cash Reinvestment Sensitivity**: Across all **165 verified positive cash exits (`HK$369.88B`: `94` in `475` `HK$118.55B` + `71` in `274` `HK$251.33B`, 100% with exact exit dates; all compulsory 0% cancellations held fixed at `-100%`)**, compounding exit cash through `2026-11-12` at historical 1M HIBOR raises near-census `WR_vs_HSI_TR` (`UnresAt_0pct`) modestly from `1.225` / `1.124` / `1.082` to **`1.232` / `1.132` / `1.090`**, while reinvesting in HSI-TR raises it to **`1.247` / `1.147` / `1.106`**.

---

## 2. Breakdown of the 475 Unquoted Delistings (`HK$331.77B`)

| Exit Category | N | Resolved N | Total Proceeds (HK$B) | Resolved Proceeds (HK$B) | Median Price-Only Ret | Median Total Ret | VW Price-Only Ret | VW Total Ret |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `Cash_Privatization_Scheme_Offer` | 87 | 87 | 110.15 | 110.15 | -10.28% | +16.71% | -12.10% | +31.23% |
| `Compulsory_Cancellation_Liquidation` | 171 | 171 | 100.70 | 100.70 | -100.00% | -100.00% | -100.00% | -100.00% |
| `Still_Listed_Active_Quote` | 130 | 130 | 89.98 | 89.98 | -99.36% | -98.66% | -96.31% | -78.33% |
| `Still_Listed_Suspended_Quote` | 13 | 13 | 8.90 | 8.90 | -92.70% | -87.07% | -96.43% | -89.67% |
| `Share_Exchange_Merger` | 3 | 3 | 6.49 | 6.49 | +40.96% | +40.96% | +61.05% | +62.91% |
| `Voluntary_Withdrawal_DualListed` | 1 | 1 | 1.60 | 1.60 | +1.71% | +1.71% | +1.71% | +1.71% |
| `GEM_to_MB_Transfer_Cash_Exit` | 3 | 3 | 0.30 | 0.30 | -33.50% | -33.50% | +53.99% | +53.99% |
| `GEM_to_MB_Transfer_Unflagged` | 47 | 0 | 4.44 | 0.00 | — | — | — | — |
| `Unresolved_Residual` | 17 | 0 | 7.83 | 0.00 | — | — | — | — |
| `Unresolved_Pre2007_Recycled` | 1 | 0 | 1.22 | 0.00 | — | — | — | — |
| `Unresolved_Share_Swap_Merger` | 1 | 0 | 0.09 | 0.00 | — | — | — | — |
| `Unresolved_NonCash_SPV_Swap` | 1 | 0 | 0.07 | 0.00 | — | — | — | — |
| **Total (475)** | **475** | **408 (85.9%)** | **331.77** | **318.12 (95.89%)** | — | — | **-64.48%** | **-44.16%** |

### Top 10 Issuers in the 475 Roster by IPO Proceeds
| Code | Issuer | Listing Date | Proceeds (HK$B) | $P_0$ (HK$) | Exit Category | Adjusted Exit (HK$) | Price-Only Ret | Total Ret |
|---|---|---|---:|---:|---|---:|---:|---:|
| `1101.HK` | China Rongsheng Heavy Industries | 2010-11-19 | 14.00 | 8.00 | `Compulsory_Cancellation_Liquidation` | 0.000 | -100.00% | -100.00% |
| `3377.HK` | Sino-Ocean Land Holdings | 2007-09-28 | 13.74 | 7.70 | `Still_Listed_Active_Quote` | 0.036 | -99.53% | -66.86% |
| `6863.HK` | China Huishan Dairy Holdings | 2013-09-27 | 11.63 | 2.67 | `Compulsory_Cancellation_Liquidation` | 0.000 | -100.00% | -100.00% |
| `0845.HK` | Glorious Property Holdings | 2009-10-02 | 10.54 | 4.40 | `Compulsory_Cancellation_Liquidation` | 0.000 | -100.00% | -100.00% |
| `3799.HK` | Dali Foods Group | 2015-11-20 | 8.89 | 5.25 | `Cash_Privatization_Scheme_Offer` | 3.750 | -28.57% | -0.88% |
| `2332.HK` | Hutchison Telecom Int'l | 2004-10-15 | 7.25 | 6.01 | `Cash_Privatization_Scheme_Offer` | 2.200 | -63.39% | +177.37% |
| `0416.HK` | Bank of Jinzhou Co. - H | 2015-12-07 | 7.07 | 4.66 | `Cash_Privatization_Scheme_Offer` | 1.380 | -70.39% | -59.12% |
| `3948.HK` | Inner Mongolia Yitai Coal - H | 2012-07-12 | 7.01 | 43.00 | `Cash_Privatization_Scheme_Offer` | 17.500 | -59.30% | +2.08% |
| `0958.HK` | Huaneng Renewables - H | 2011-06-10 | 6.62 | 2.50 | `Cash_Privatization_Scheme_Offer` | 3.170 | +26.80% | +36.20% |
| `1619.HK` | Tianhe Chemicals Group | 2014-06-20 | 5.80 | 1.80 | `Compulsory_Cancellation_Liquidation` | 0.000 | -100.00% | -100.00% |

---

## 3. Audit of the 274 Excluded IPOs (`HK$413.09B`)

| Exclusion Group | N | Resolved N | Total Proceeds (HK$B) | Resolved Proceeds (HK$B) | Share Resolved | VW Price-Only Ret | VW Total Ret |
|---|---:|---:|---:|---:|---:|---:|---:|
| `Recycled_or_Transfer_211` | 211 | 196 | 304.53 | 297.43 | 97.67% | +4.54% | +14.35% |
| `Unadjusted_Consolidation_54` | 54 | 54 | 105.79 | 105.79 | 100.00% | +176.10% | +671.88% |
| `Unverified_Split_9` | 9 | 9 | 2.77 | 2.77 | 100.00% | +957.36% | +1,044.23% |
| **Total (274)** | **274** | **259 (94.5%)** | **413.09** | **405.98** | **98.28%** | **+55.74%** | **+192.70%** |

Sub-audit details:
- **`Recycled_or_Transfer_211` (`HK$304.53B`)**:
  - `Resolved_Ch9A_Transfer_Active`: `N=85`, `HK$21.16B` (`VW Px +154.83%`, `VW TR +292.74%`)
  - `Resolved_Ch9A_Transfer_Cash_Exit`: `N=3`, `HK$0.26B` (`VW +94.34%`)
  - `Resolved_Delisted_Cash_Privatization`: `N=60`, `HK$151.63B` (`VW -1.56%`; e.g., Dalian Wanda `3699.HK` `+10.00%`, ESR `1821.HK` `-22.62%`, Alibaba.com `1688.HK` `0.00%`)
  - `Resolved_Delisted_Compulsory_0pct`: `N=42`, `HK$25.10B` (`-100.00%`)
  - `Resolved_Share_Exchange_Merger`: `N=3`, `HK$21.31B` (`0906.HK` China Netcom `+108.25%`, `6199.HK` China CNR `+219.15%`, `0503.HK` China Paradise, `VW +156.02%`)
  - `Resolved_Voluntary_Withdrawal_DualListed`: `N=2`, `HK$77.86B` (`0805.HK` Glencore `-32.83%`, `6090.HK` Centurion SGX `OU8.SI`, `VW -32.82%`)
  - `Resolved_Active_Same_Entity`: `N=1`, `HK$0.10B` (`1712.HK` Dragon Mining `+266.50%`)
  - Unresolved (`N=15`, `HK$7.10B`): `6` dual-listed/other withdrawals lacking clear cash price (`HK$2.43B`), `2` unextracted scheme/offer privatizations (`6166.HK` `HK$1.13B`, `0968.HK` `HK$0.78B`), `1` stock swap (`1862.HK` Sino Gold `HK$0.92B`), `3` pre-2002/uncached codes (`1062.HK`, `0987.HK`, `0673.HK` `HK$0.70B`), `2` Ch. 9A transfers missing OTD/chain (`HK$0.65B`), `1` pre-2007 recycled (`0699.HK` Chia Hsin Cement `HK$0.49B`).
- **`Unadjusted_Consolidation_54` (`HK$105.79B`)**: `100.00%` resolved (`37` BBG OTD split-verified false flags `HK$102.87B`, `9` compulsory cancellations `HK$2.12B`, `5` active Tencent `qfq`/Yahoo chains `HK$0.52B`, `3` cash privatizations with verified consolidation/bonus factors `HK$0.26B`: `8236.HK` Powerleader `+250.00%`, `0208.HK` Polytec `-92.50%`, `0985.HK` CST `-99.88%`).
- **`Unverified_Split_9` (`HK$2.77B`)**: `100.00%` resolved (`8` BBG OTD `HK$2.25B` + `1` Tencent `qfq` `2672.HK` `HK$0.52B`).

---

## 4. Table 8.3 Panel B Recomputed & Sensitivity Narrowing (`Div_Reinvested_TR`, `0%` Cash Parking)

| Panel & Scenario | Group | N | Proceeds (HK$B) | IPO Gain (HK$B) | WR vs. HSI Price | WR vs. HSI TR |
|---|---|---:|---:|---:|---:|---:|
| **A. Baseline Original (`Verified_Only_N2115`)** | All | 2,115 | 4,914.40 | 7,035.37 | 2.170 | **1.306** |
| | Excl. Tencent | 2,114 | 4,912.61 | 5,938.91 | 1.972 | **1.187** |
| | Excl. Tencent & AIA | 2,113 | 4,753.53 | 5,321.05 | 1.887 | **1.139** |
| **A. Baseline Blind 475 Bound (`0%–100%`)** | All | 2,590 | 5,246.17 | 6,703.60–7,035.37 | 2.024–2.080 | **1.206–1.239** |
| *(width `0.033–0.035`)* | Excl. Tencent | 2,589 | 5,244.38 | 5,607.15–5,938.91 | 1.839–1.896 | **1.096–1.129** |
| | Excl. Tencent & AIA | 2,588 | 5,085.30 | 4,989.28–5,321.05 | 1.757–1.815 | **1.048–1.083** |
| **A. Orig Obs-363 + Rem-112 (`0%–100%`)** | All | 2,590 | 5,246.17 | 6,919.94–6,944.10 | 2.061–2.065 | **1.227–1.230** |
| *(pre-delisting hfq proxies)* | Excl. Tencent | 2,589 | 5,244.38 | 5,823.48–5,847.64 | 1.876–1.880 | **1.118–1.120** |
| | Excl. Tencent & AIA | 2,588 | 5,085.30 | 5,205.62–5,229.78 | 1.795–1.799 | **1.071–1.073** |
| **B. Updated 475 Recovered Exits (`0%–100%`)** | All | 2,590 | 5,246.17 | 6,881.23–6,894.88 | 2.054–2.057 | **1.224–1.225** |
| *(width `0.001`: >93% narrowing)* | Excl. Tencent | 2,589 | 5,244.38 | 5,784.78–5,798.43 | 1.869–1.872 | **1.114–1.115** |
| | Excl. Tencent & AIA | 2,588 | 5,085.30 | 5,166.91–5,180.56 | 1.788–1.790 | **1.067–1.068** |
| **B. Robustness (`Susp13At0pct_0pctRem`)** | All / Excl T / Excl T&A | 2,590–2,588 | 5,246.17–5,085.30 | 6,880.31–5,165.99 | 2.054–1.788 | **1.223 / 1.114 / 1.067** |
| **C. Expanded Near-Census Resolved Only** | All | 2,782 | 5,638.50 | 7,677.22 | 2.085 | **1.232** |
| *(+274 resolved subset, 99.63% proceeds)* | Excl. Tencent | 2,781 | 5,636.72 | 6,580.76 | 1.914 | **1.131** |
| | Excl. Tencent & AIA | 2,780 | 5,477.64 | 5,962.90 | 1.840 | **1.089** |
| **C. Expanded Near-Census All (`0%–100%`)** | All | 2,864 | 5,659.26 | 7,656.47–7,677.22 | 2.075–2.079 | **1.225–1.226** |
| *(2,864 TR / 2,865 Px; `6802.HK` lacks proc)* | Excl. Tencent | 2,863 | 5,657.47 | 6,560.01–6,580.76 | 1.905–1.909 | **1.124–1.126** |
| | Excl. Tencent & AIA | 2,862 | 5,498.39 | 5,942.15–5,962.90 | 1.831–1.835 | **1.082–1.084** |

*Price-Only bounds (`table8_3_panelB_recomputed.csv`): `B_Updated_475_Recovered_Exits` (`N=2,591`) `WR_vs_HSI_Price` `1.479–1.482` (All), `1.295–1.297` (Excl. Tencent), `1.220–1.222` (Excl. Tencent & AIA); `C_Expanded_NearCensus_2865` (`N=2,865`) `WR_vs_HSI_Price` `1.460–1.463` (All), `1.290–1.293` (Excl. Tencent), `1.221–1.224` (Excl. Tencent & AIA).*

---

## 5. Post-Delisting Cash Reinvestment Sensitivity (`table8_3_panelB_reinvestment_sensitivity.csv`)

For all **165 verified positive cash exits (`HK$369.88B`: `94` in `475` `HK$118.55B` + `71` in `274` `HK$251.33B`)**, we compare three post-exit compounding conventions from `delisting_or_last_ann_date` through `2026-11-12` (keeping all compulsory `0%` cancellations fixed at `0%` recovery / `-100%` return, active 2026 listings at their `2026-11-12` valuations, and unresolved residual IPOs at their `0%–100%` bounds):

- **(A) 0% Cash Parking** (baseline; matches `table8_3_panelB_recomputed.csv` across all 42 rows identically);
- **(B) Risk-Free Compounding at Historical 1M HIBOR** via daily Act/365 compounding of `clean_hkma_hibor_daily_1993_2026.csv`;
- **(C) Reinvestment in Dividend-Reinvested HSI-TR** using the exact same `px_d` + `div_idx` Hang Seng Total Return series used for the benchmark denominator.

| Reinvestment Convention | Panel & Scenario (`Div_Reinvested_TR`) | Group | N | IPO Gain (HK$B) | WR vs. HSI Price | WR vs. HSI TR |
|---|---|---|---:|---:|---:|---:|
| **(A) 0% Cash Parking** | **B. Updated 475 (`VerifiedExits_0pctRem`)** | All | 2,590 | 6,881.23 | 2.054 | **1.224** |
| | | Excl. Tencent | 2,589 | 5,784.78 | 1.869 | **1.114** |
| | | Excl. Tencent & AIA | 2,588 | 5,166.91 | 1.788 | **1.067** |
| | **C. Near-Census (`UnresAt_0pct–100pct`)** | All | 2,864 | 7,656.47–7,677.22 | 2.075–2.079 | **1.225–1.226** |
| | | Excl. Tencent | 2,863 | 6,560.01–6,580.76 | 1.905–1.909 | **1.124–1.126** |
| | | Excl. Tencent & AIA | 2,862 | 5,942.15–5,962.90 | 1.831–1.835 | **1.082–1.084** |
| **(B) 1M HIBOR Compounding** | **B. Updated 475 (`VerifiedExits_0pctRem`)** | All | 2,590 | 6,910.40 | 2.059 | **1.226** |
| | | Excl. Tencent | 2,589 | 5,813.94 | 1.874 | **1.117** |
| | | Excl. Tencent & AIA | 2,588 | 5,196.08 | 1.793 | **1.070** |
| | **C. Near-Census (`UnresAt_0pct–100pct`)** | All | 2,864 | 7,743.02–7,763.77 | 2.089–2.092 | **1.232–1.234** |
| | | Excl. Tencent | 2,863 | 6,646.56–6,667.31 | 1.919–1.922 | **1.132–1.134** |
| | | Excl. Tencent & AIA | 2,862 | 6,028.69–6,049.44 | 1.845–1.849 | **1.090–1.092** |
| **(C) HSI-TR Reinvestment** | **B. Updated 475 (`VerifiedExits_0pctRem`)** | All | 2,590 | 6,960.51 | 2.068 | **1.232** |
| | | Excl. Tencent | 2,589 | 5,864.05 | 1.883 | **1.122** |
| | | Excl. Tencent & AIA | 2,588 | 5,246.18 | 1.802 | **1.075** |
| | **C. Near-Census (`UnresAt_0pct–100pct`)** | All | 2,864 | 7,904.49–7,925.24 | 2.114–2.117 | **1.247–1.249** |
| | | Excl. Tencent | 2,863 | 6,808.03–6,828.78 | 1.944–1.947 | **1.147–1.149** |
| | | Excl. Tencent & AIA | 2,862 | 6,190.16–6,210.92 | 1.871–1.874 | **1.106–1.108** |

---

## 6. Methodology Notes & Caveats

1. **Invariants & Corporate-Action Adjustments:** Both rosters enforce `_qfq_anchor_ok` and `TR >= Price-Only` (`0` violations across `475` and `274`). Verified share consolidations, subdivisions, and bonus issues from HKEXnews circulars are explicitly parameterized in `VERIFIED_CONSOL_FACTORS` (`8231.HK` `20x`, `0073.HK` `20x`, `6488.HK` `0.1x`, `0735.HK` `10x`, `0208.HK` `20x`, `0985.HK` `800x`, `8180.HK` `2x`, `8099.HK` `10x`, `8241.HK` `1/1.5x`, `8277.HK` `0.25x`, `8236.HK` `4x`).
2. **Pre-2007 Archive Cutoff & Non-Cash Swaps:** Pre-2007 recycled codes lacking digital HKEXnews scheme PDFs (`0331.HK` CR Peoples Telephone, `0699.HK` Chia Hsin Cement), non-cash SPV/stock swaps (`0566.HK` Hanergy TFP, `1862.HK` Sino Gold, `8075.HK` Media Asia mixed offer), and `47` unlinked GEM-to-Main-Board transfers (`HK$4.44B`) are explicitly preserved inside the `0%–100%` unresolved sensitivity bounds rather than imputed.
3. **Sample Count Alignment:** Of `2,866` ordinary IPOs (`1994-01` to `2026-11`), `6802.HK` (`2026-09-30`) lacks reported gross proceeds (`N=2,865`, `HK$5,659.40B`), and `1` verified IPO lacks `base_hfq_tr` (`N=2,864`, `HK$5,659.26B` in `Div_Reinvested_TR`).
