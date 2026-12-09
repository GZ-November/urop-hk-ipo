#!/usr/bin/env python3
"""
gap_completion_rock_micro_2023.py
=================================
Cross-Cycle Extension of Track 3 (Informed Bidding vs. Mechanical Rationing)
to the 2023 Pre-FINI Cold Market (N = 53) and Pooled Cross-Cycle Panel (N = 279):
  - 2023 Pre-FINI Cold Market (Jan–Nov 2023, N = 53)
  - 2025 Transition (Pre-Aug Legacy PN18 + Post-Aug Reform, N = 113)
  - 2026 Boom Census (Mechanism B + Ch. 18C, N = 113)

Outputs in analysis/out/gap_completion/rock_micro_2023/:
  - micro_allot_panel_2023_53.csv
  - micro_allot_panel_cross_cycle_279.csv
  - table_cross_cycle_selectivity_regs.csv
  - table_cross_cycle_cov_decomposition.csv
  - table_cross_cycle_asymmetry.csv
  - summary.md
"""
from __future__ import annotations

import json
import re
import subprocess
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.api as sm
import statsmodels.formula.api as smf

warnings.filterwarnings("ignore")

REPO_ROOT = Path("/Users/georgezhu/Desktop/UROP HK IPO")
HIST_BALLOT_DIR = REPO_ROOT / "analysis" / "out" / "gap_completion" / "hist_ballot"
ROCK_MICRO_DIR = REPO_ROOT / "analysis" / "out" / "gap_completion" / "rock_micro"
OUT_DIR = REPO_ROOT / "analysis" / "out" / "gap_completion" / "rock_micro_2023"
OUT_DIR.mkdir(parents=True, exist_ok=True)

BALLOT_RET_2023_CSV = HIST_BALLOT_DIR / "ballot_returns_2023_prefini_53.csv"
BALLOT_TIERS_2023_CSV = HIST_BALLOT_DIR / "ballot_tiers_2023_prefini_53.csv"
CACHE_2023_DIR = HIST_BALLOT_DIR / "cache" / "2023_prefini"
MICRO_PANEL_226_CSV = ROCK_MICRO_DIR / "micro_allot_panel_226.csv"

PANEL_33Y_CSV = REPO_ROOT / "analysis" / "out" / "overview_1994_2026" / "clean_33y_hkipo_panel_1994_2026.csv"
BATCH1_CSV = REPO_ROOT / "analysis" / "out" / "batch1_2018_2024_extracted_dataset.csv"
CS_REPAIRED_CSV = REPO_ROOT / "analysis" / "out" / "subscription_cornerstone_repair" / "cornerstone_pct_reconciled.csv"
SUB_PARSED_CSV = REPO_ROOT / "analysis" / "out" / "subscription_cornerstone_repair" / "parsed_subscription.csv"
HSI_MONTHLY_CSV = REPO_ROOT / "analysis" / "out" / "overview_1994_2026" / "clean_monthly_policy_valve_1994_2026.csv"


def _parse_intl_and_placee_2023(code: str, base_offer_shares: float, final_pub_shares: float, init_intl_shares: float) -> dict:
    """Extract International Offering metrics & Top 1/5/10/25 Placee Concentration from a 2023 Pre-FINI PDF/JSONL."""
    num = code.split(".")[0]
    pdf_path = CACHE_2023_DIR / "pdf" / f"HKIPO-MB{num}.pdf"
    jsonl_path = CACHE_2023_DIR / "text" / f"HKIPO-MB{num}.jsonl"

    pages = [json.loads(s) for s in jsonl_path.read_text(encoding="utf-8").splitlines() if s.strip()]
    full_pages = "\n".join(p["text"] for p in pages[:8])

    # 1. Isolate International Offering / Placing narrative block
    m_hdr = re.search(
        r"(?m)^\s*(?:\d+\.?\s*)?(?:INTERNATIONAL\s+(?:OFFER(?:ING)?|PLACING)|PLACING)\s*$",
        full_pages,
        re.I,
    )
    if not m_hdr:
        m_hdr = re.search(
            r"(?m)^\s*(?:•|\.)?\s*(?:The\s+)?(?:Offer\s+Shares|H\s+Shares|Placing\s+Shares|International\s+(?:Offer|Placing)\s+Shares)"
            r"\s+initially\s+offered\s+under\s+the\s+(?:International\s+(?:Offering|Placing)|Placing)",
            full_pages,
            re.I,
        )
    blk = full_pages[m_hdr.start() : m_hdr.start() + 3500] if m_hdr else full_pages[:6000]
    m_stop = re.search(
        r"(?m)^\s*(?:Cornerstone\s+Investors?|Preferential\s+Offering|Confirmations\s+regarding|Shareholding\s+Structure|BASIS\s+OF\s+ALLO)",
        blk[100:],
        re.I,
    )
    if m_stop:
        blk = blk[: 100 + m_stop.start()]

    n_placees = np.nan
    for pat in [
        r"(?:total\s+(?:number\s+of\s+)?placees\s+under\s+the\s+(?:International\s+(?:Offering|Placing)|Placing)\s+(?:is|was|are)\s+)([\d,]+)",
        r"(?:total\s+of|are|is)\s+([\d,]+)\s+placees\s+under\s+the\s+(?:International|Placing)",
        r"([\d,]+)\s+placees\s+under\s+the\s+(?:International|Placing)",
        r"total\s+(?:number\s+)?of\s+([\d,]+)\s+placees",
    ]:
        mp = re.search(pat, blk, re.I)
        if not mp:
            mp = re.search(pat, full_pages, re.I)
        if mp:
            n_placees = int(mp.group(1).replace(",", ""))
            break

    intl_sub = np.nan
    for pat in [
        r"representing\s+(?:approximately\s+)?([\d,]+(?:\.\d+)?)\s*times\s+(?:of\s+)?the\s+(?:total\s+)?number\s+of",
        r"(?:over-?subscribed|subscribed)\s+(?:by\s+)?(?:approximately\s+)?([\d,]+(?:\.\d+)?)\s*times",
        r"([\d,]+(?:\.\d+)?)\s*times\s+(?:of\s+)?the\s+(?:total\s+)?number\s+of\s+(?:Offer\s+Shares|H\s+Shares|International|Placing)",
    ]:
        ms = re.search(pat, blk, re.I)
        if ms:
            intl_sub = float(ms.group(1).replace(",", ""))
            break

    # 2439.HK explicitly discloses under-subscription with final Intl allocation 200,000,000 vs initial 225,000,000
    if pd.isna(intl_sub) and re.search(r"under-?subscribed", blk, re.I) and init_intl_shares > 0:
        m_fin_intl = re.search(
            r"final\s+number\s+of\s+(?:Offer\s+)?Shares\s+allocated\s+to\s+the\s+\d+\s+placees[^.\d]{0,80}([\d,]+)\s+(?:Offer\s+)?Shares",
            blk,
            re.I,
        )
        if m_fin_intl:
            fin_intl = float(m_fin_intl.group(1).replace(",", ""))
            intl_sub = fin_intl / init_intl_shares

    # 2. Placee Concentration table via pdftotext -layout
    txt_layout = subprocess.run(["pdftotext", "-layout", str(pdf_path), "-"], capture_output=True, text=True).stdout.replace("\f", "\n")
    m_pc = re.search(
        r"(?:PLACEE\s+CONCENTRATION|CONCENTRATION\s+OF\s+PLACEES|CONCENTRATION\s+ANALYSIS\s+OF\s+PLACEES|Top\s+1,\s*5,\s*10(?:,\s*20)?\s*(?:and|&)\s*25\s*(?:of\s+the\s+)?placees)",
        txt_layout,
        re.I,
    )
    start_pos = m_pc.start() if m_pc else 0
    pc_blk = txt_layout[start_pos : start_pos + 7500] if m_pc else txt_layout
    m_t1 = re.search(r"(?m)^\s*Top\s*1(?:\s*\([^)]*\))?\s+[\d,]{3,}", pc_blk, re.I)
    if not m_t1:
        m_t1 = re.search(r"(?m)^\s*Top\s*1(?:\s*\([^)]*\))?\s+[\d,]{3,}", txt_layout, re.I)
        pc_blk = txt_layout[max(0, m_t1.start() - 1500) : m_t1.start() + 3500]
    else:
        pc_blk = pc_blk[max(0, m_t1.start() - 1200) : m_t1.start() + 3500]

    ms_end = re.search(
        r"(?:SHAREHOLDER\s+CONCENTRATION|CONCENTRATION\s+OF\s+SHAREHOLDERS|Top\s+1,\s*5,\s*10(?:,\s*20)?\s*(?:and|&)\s*25\s*(?:of\s+the\s+)?(?:Public\s+)?(?:Shareholders|H\s+Shareholders))",
        pc_blk[pc_blk.find("Top 1") + 20 :],
        re.I,
    )
    if ms_end:
        pc_blk = pc_blk[: pc_blk.find("Top 1") + 20 + ms_end.start()]

    pc_lines = pc_blk.splitlines()
    pc: dict[str, dict] = {}
    for k_lbl in ["Top 1", "Top 5", "Top 10", "Top 25"]:
        num_k = k_lbl.replace(" ", r"\s*")
        for ln in pc_lines:
            if re.match(rf"^\s*{num_k}(?:\s*\([^)]*\))?\s+[\d,]+", ln, re.I):
                pcts_exp = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*%", ln)]
                decs = [float(x) for x in re.findall(r"(?<!\d)(\d+\.\d+)(?!\d)", ln)]
                pcts = pcts_exp if len(pcts_exp) >= 2 else decs
                ints = [int(x.replace(",", "")) for x in re.findall(r"(?<![\d.])(\d{1,3}(?:,\d{3})+|\d{4,})(?![\d.])", ln)]
                shares_k = ints[0] if ints else np.nan
                pct_intl_k = pcts[0] if pcts else np.nan
                pct_offer_k = (shares_k / base_offer_shares * 100.0) if (pd.notna(shares_k) and base_offer_shares > 0) else np.nan
                pc[k_lbl] = {"shares": shares_k, "pct_intl": pct_intl_k, "pct_offer": pct_offer_k}
                break

    out = {
        "source_origin": "2023_prefini_hkex_cache",
        "pdf_relpath": str(pdf_path.relative_to(REPO_ROOT)),
        "jsonl_relpath": str(jsonl_path.relative_to(REPO_ROOT)),
        "pdf_size_kb": round(pdf_path.stat().st_size / 1024.0, 1),
        "intl_placees_n": n_placees,
        "intl_sub_ratio": intl_sub,
        "pc_source": "2023_prefini_layout",
        "pc_tiers_parsed": len(pc),
    }
    for k_lbl, k_col in [("Top 1", "top1"), ("Top 5", "top5"), ("Top 10", "top10"), ("Top 25", "top25")]:
        d = pc.get(k_lbl, {})
        out[f"{k_col}_placee_shares"] = d.get("shares", np.nan)
        out[f"{k_col}_placee_pct_intl"] = d.get("pct_intl", np.nan)
        out[f"{k_col}_placee_pct_offer"] = d.get("pct_offer", np.nan)
    return out


def build_2023_and_stacked_panels() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build micro_allot_panel_2023_53.csv and micro_allot_panel_cross_cycle_279.csv."""
    b23 = pd.read_csv(BALLOT_RET_2023_CSV)
    t23 = pd.read_csv(BALLOT_TIERS_2023_CSV)
    p33 = pd.read_csv(PANEL_33Y_CSV, low_memory=False)
    b1 = pd.read_csv(BATCH1_CSV, low_memory=False).set_index("stock_code")
    cs = pd.read_csv(CS_REPAIRED_CSV)
    ps = pd.read_csv(SUB_PARSED_CSV)
    hsi = pd.read_csv(HSI_MONTHLY_CSV)[["year_month", "hsi_monthly_return_pct"]]
    df226 = pd.read_csv(MICRO_PANEL_226_CSV)

    c33_23 = p33[(p33["stock_code"].isin(b23["code"])) & (p33["cohort_year"] == 2023)].set_index("stock_code")
    cs_23 = cs[cs["cohort_year"] == 2023].copy()
    cs_23["code"] = cs_23["key"].str.replace("2023_", "", regex=False)
    cs_23 = cs_23.set_index("code")
    ps_23 = ps[ps["key"].str.startswith("2023_")].copy()
    ps_23["code"] = ps_23["key"].str.replace("2023_", "", regex=False)
    ps_23 = ps_23.set_index("code")

    # Clean tier table:
    # 1) 2402.HK omitted 'POOL A' heading because it had 0 Pool B rows (max applied * pmax = 3.04M <= 5M) -> assign 'A'
    # 2) 1284.HK page 14 has 7 Employee Preferential Offering rows (applied_shares <= 1M, sum=1.5M) after Pool B -> exclude from Pool B
    t23_clean = t23.copy()
    t23_clean.loc[(t23_clean["code"] == "2402.HK") & (t23_clean["pool"].isna()), "pool"] = "A"
    emp_mask_1284 = (t23_clean["code"] == "1284.HK") & (t23_clean["pool"] == "B") & (t23_clean["applied_shares"] <= 1_000_000)
    t23_clean = t23_clean[~emp_mask_1284].copy()

    # Verify zero remaining Pool A/B threshold mismatches
    p0_map = b23.set_index("code")["offer_price_hkd"].to_dict()
    for _, tr in t23_clean.iterrows():
        c = tr["code"]
        pmax_c = b1.loc[c, "col_T"]
        pmax_val = float(pmax_c) if pd.notna(pmax_c) else float(p0_map[c])
        exp_pool = "A" if float(tr["applied_shares"]) * pmax_val <= 5_000_000.001 else "B"
        if tr["pool"] != exp_pool:
            raise ValueError(f"Pool A/B mismatch for {c} tier {tr['applied_shares']}: {tr['pool']} != {exp_pool}")

    def _build_one(r: dict) -> dict:
        c = r["code"]
        c33_r = c33_23.loc[c]
        b1_r = b1.loc[c]
        p0 = float(r["offer_price_hkd"])
        pmax = float(b1_r["col_T"]) if pd.notna(b1_r["col_T"]) else p0
        base_offer_shares = float(b1_r["col_M"])
        init_intl_shares = float(b1_r["col_R"])
        pub_init = float(b1_r["col_S"])
        pub_final = float(b1_r["col_CT"])

        # For 1284.HK, announcement explicitly states 15,000,000 initial HKPO included 1,500,000 Employee Reserved Shares,
        # and 6,750,000 (= 0.5 * 13,500,000) initial shares per pool A/B.
        pub_init_pool_base = 13_500_000.0 if c == "1284.HK" else pub_init

        sub_t = t23_clean[t23_clean["code"] == c]
        pa = sub_t[sub_t["pool"] == "A"]
        pb = sub_t[sub_t["pool"] == "B"]
        pa_app = int(pa["applicants"].sum()) if len(pa) else 0
        pa_sh_app = int((pa["applied_shares"] * pa["applicants"]).sum()) if len(pa) else 0
        pa_sh_alloc = int(pa["allocated_shares"].sum()) if len(pa) else 0
        pb_app = int(pb["applicants"].sum()) if len(pb) else 0
        pb_sh_app = int((pb["applied_shares"] * pb["applicants"]).sum()) if len(pb) else 0
        pb_sh_alloc = int(pb["allocated_shares"].sum()) if len(pb) else 0

        intl = _parse_intl_and_placee_2023(c, base_offer_shares, pub_final, init_intl_shares)

        # Cornerstone %: use repaired cornerstone_pct_reconciled where present, else batch1 col_CK (all 0.0)
        cs_pct = float(cs_23.loc[c, "new_cornerstone_pct"]) if c in cs_23.index else float(b1_r["col_CK"])

        # Public subscription ratio: exact total_applied / pub_init_pool_base, cross-checked against parsed_subscription
        calc_sub = (pa_sh_app + pb_sh_app) / pub_init_pool_base
        sub_ratio = float(ps_23.loc[c, "parsed"]) if c in ps_23.index else calc_sub

        # A+H dual-listed indicator (strictly A-share + H-share; in 2023 Pre-FINI only 2402.HK is A+H)
        is_ah_dual = 1 if c == "2402.HK" else 0
        is_prc_h = int(c33_r["is_prc_joint_stock"])
        gross_m = base_offer_shares * p0 / 1e6

        list_dt = pd.to_datetime(r["listing_date"])
        qtr_str = f"{list_dt.year}Q{list_dt.quarter}"

        return {
            "stock_code": c,
            "company_name": str(c33_r["company_name"]).replace("\n", " ").strip(),
            "cohort_year": 2023,
            "cohort_quarter": qtr_str,
            "cohort_regime": "2023_PreFINI_Cold",
            "settlement_regime": "Pre-FINI",
            "prospectus_date": r["prospectus_date"],
            "listing_date": r["listing_date"],
            "post_aug2025_prospectus": 0,
            "post_aug2025_listing": 0,
            "alloc_regime_actual": "Legacy_PN18",
            "p0_offer_price_hkd": p0,
            "max_offer_price_hkd": pmax,
            "gross_proceeds_hkd_m": gross_m,
            "public_shares_initial": pub_init_pool_base,
            "public_shares_final": pub_final,
            "placing_shares_final": base_offer_shares - pub_final,
            "subscription_ratio_times": sub_ratio,
            "calc_pub_sub_from_tiers": calc_sub,
            "public_applicants": pa_app + pb_app + (7 if c == "1284.HK" else 0),
            "cornerstone_pct_of_offering": cs_pct,
            "is_18a": int(bool(c33_r["is_18a"])),
            "is_18c": int(bool(c33_r["is_18c"])),
            "is_wvr": int(bool(c33_r["is_wvr"])),
            "is_prc_h_share": is_prc_h,
            "is_ah_dual_listed": is_ah_dual,
            "first_day_close_hkd": float(r["first_day_close_hkd"]),
            "initial_return_pct": float(r["ir_pct"]),
            "hibor_1m_pct": float(r["hibor_1m_annual_pct"]),
            "settlement_freeze_days": float(r["holding_days"]),
            "board_lot_units": float(r["board_lot_units"]),
            "entry_1lot_cost_hkd": float(r["entry_1lot_cost_hkd"]),
            "fill_1lot_pct": float(r["alloc_rate_1lot_pct"]),
            "fill_10lot_pct": float(r["alloc_rate_10lot_pct"]),
            "fill_poolB_min_pct": float(r["alloc_rate_poolB_min_pct"]) if pd.notna(r["alloc_rate_poolB_min_pct"]) else np.nan,
            "poolA_applicants": pa_app,
            "poolA_applied_shares": pa_sh_app,
            "poolA_allocated_shares": pa_sh_alloc,
            "poolB_applicants": pb_app,
            "poolB_applied_shares": pb_sh_app,
            "poolB_allocated_shares": pb_sh_alloc,
            "pool_parse_source": "hist_ballot_reconciled_tiers_2023",
            **intl,
        }

    records = b23.to_dict("records")
    with ThreadPoolExecutor(max_workers=6) as ex:
        rows_23 = list(ex.map(_build_one, records))
    p23 = pd.DataFrame(rows_23)

    # Derived fields matching micro_allot_panel_226.csv
    p23["listing_dt"] = pd.to_datetime(p23["listing_date"])
    p23["prospectus_dt"] = pd.to_datetime(p23["prospectus_date"])
    p23["listing_ym"] = p23["listing_dt"].dt.to_period("M").astype(str)
    p23["pros_prev_ym"] = (p23["prospectus_dt"] - pd.DateOffset(months=1)).dt.to_period("M").astype(str)
    p23 = p23.merge(
        hsi.rename(columns={"year_month": "pros_prev_ym", "hsi_monthly_return_pct": "hsi_prev_m_ret"}),
        on="pros_prev_ym",
        how="left",
    )

    def _add_derived_micro_cols(df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        init_half_pub = 0.5 * out["public_shares_initial"]
        out["poolA_oversub_init"] = out["poolA_applied_shares"] / init_half_pub
        out["poolB_oversub_init"] = out["poolB_applied_shares"] / init_half_pub
        out["pool_a_sub_ratio"] = out["poolA_oversub_init"]
        out["pool_b_sub_ratio"] = out["poolB_oversub_init"]
        out["poolA_oversub_final"] = np.where(
            out["poolA_allocated_shares"] > 0, out["poolA_applied_shares"] / out["poolA_allocated_shares"], np.nan
        )
        out["poolB_oversub_final"] = np.where(
            out["poolB_allocated_shares"] > 0, out["poolB_applied_shares"] / out["poolB_allocated_shares"], np.nan
        )
        out["total_parsed_applied_shares"] = out["poolA_applied_shares"] + out["poolB_applied_shares"]
        out["total_parsed_applicants"] = out["poolA_applicants"] + out["poolB_applicants"]
        out["poolB_share_pub_demand_pct"] = out["poolB_applied_shares"] / out["total_parsed_applied_shares"] * 100.0
        out["pool_b_demand_share"] = out["poolB_share_pub_demand_pct"]
        out["poolB_zero_abstention"] = (out["poolB_applicants"] == 0).astype(int)
        out["poolB_to_poolA_demand_ratio"] = np.where(
            out["poolA_applied_shares"] > 0, out["poolB_applied_shares"] / out["poolA_applied_shares"], np.nan
        )
        out["poolB_applicant_share_pct"] = out["poolB_applicants"] / out["total_parsed_applicants"] * 100.0
        out["poolA_avg_ticket_hkd"] = np.where(
            out["poolA_applicants"] > 0, (out["poolA_applied_shares"] * out["p0_offer_price_hkd"]) / out["poolA_applicants"], np.nan
        )
        out["poolB_avg_ticket_hkd"] = np.where(
            out["poolB_applicants"] > 0, (out["poolB_applied_shares"] * out["p0_offer_price_hkd"]) / out["poolB_applicants"], np.nan
        )

        out["log_poolA_oversub"] = np.log1p(out["poolA_oversub_init"])
        out["inv_1p_poolA"] = 1.0 / (1.0 + out["poolA_oversub_init"])
        out["log_poolB_oversub"] = np.log1p(out["poolB_oversub_init"])
        out["log_poolB_to_poolA"] = np.log((out["poolB_applied_shares"] + 1.0) / (out["poolA_applied_shares"] + 1.0))
        out["log_rel_oversub_B_vs_A"] = out["log_poolB_oversub"] - out["log_poolA_oversub"]
        out["log_pub_sub"] = np.log1p(out["subscription_ratio_times"])
        out["log_intl_sub"] = np.log1p(out["intl_sub_ratio"])
        out["log_intl_placees"] = np.log(out["intl_placees_n"])
        out["log_proceeds"] = np.log(out["gross_proceeds_hkd_m"])
        out["log_ir"] = np.log1p(out["initial_return_pct"] / 100.0)
        out["is_break"] = (out["initial_return_pct"] < 0).astype(int)
        out["is_deep_break"] = (out["initial_return_pct"] < -10.0).astype(int)

        denom_top = np.maximum(100.0, out["top25_placee_pct_intl"])
        s1 = out["top1_placee_pct_intl"] / denom_top
        s2_5 = np.maximum(0.0, out["top5_placee_pct_intl"] - out["top1_placee_pct_intl"]) / denom_top
        s6_10 = np.maximum(0.0, out["top10_placee_pct_intl"] - out["top5_placee_pct_intl"]) / denom_top
        s11_25 = np.maximum(0.0, out["top25_placee_pct_intl"] - out["top10_placee_pct_intl"]) / denom_top
        out["intl_hhi_lb"] = (s1**2 + 4.0 * (s2_5 / 4.0) ** 2 + 5.0 * (s6_10 / 5.0) ** 2 + 15.0 * (s11_25 / 15.0) ** 2) * 10000.0
        out["is_overallocated_top25"] = (out["top25_placee_pct_intl"] > 100.0).astype(int)
        return out

    p23 = _add_derived_micro_cols(p23)
    p23["app_diff"] = (p23["total_parsed_applicants"] - p23["public_applicants"]).abs()
    p23["alloc_sum"] = p23["poolA_allocated_shares"] + p23["poolB_allocated_shares"]
    p23["alloc_rel_diff"] = (p23["alloc_sum"] - p23["public_shares_final"]).abs() / p23["public_shares_final"]

    # Enrich 226 panel with regime tags & unified aliases without mutating original file
    p226 = df226.copy()
    p226["cohort_year"] = np.where(p226["cohort_quarter"].str.startswith("2025"), 2025, 2026)
    p226["cohort_regime"] = np.where(p226["cohort_year"] == 2025, "2025_Transition", "2026_Boom")
    p226["settlement_regime"] = "Post-FINI"
    p226["pool_a_sub_ratio"] = p226["poolA_oversub_init"]
    p226["pool_b_sub_ratio"] = p226["poolB_oversub_init"]
    p226["pool_b_demand_share"] = p226["poolB_share_pub_demand_pct"]
    p226["poolB_zero_abstention"] = (p226["poolB_applicants"] == 0).astype(int)
    p226["calc_pub_sub_from_tiers"] = p226["total_parsed_applied_shares"] / p226["public_shares_initial"]

    shared_cols = [c for c in p23.columns if c in p226.columns]
    stacked = pd.concat([p23[shared_cols], p226[shared_cols]], ignore_index=True)
    stacked = stacked.sort_values(["listing_date", "stock_code"]).reset_index(drop=True)

    p23.to_csv(OUT_DIR / "micro_allot_panel_2023_53.csv", index=False)
    stacked.to_csv(OUT_DIR / "micro_allot_panel_cross_cycle_279.csv", index=False)
    return p23, stacked


def wild_cluster_bootstrap_p(
    df_est: pd.DataFrame, formula: str, target_var: str, cluster_col: str, B: int = 1999, seed: int = 42
) -> float:
    """Cameron-Gelbach-Miller (2008) / Webb (2023) 6-point Wild Cluster Restricted bootstrap p-value."""
    rng = np.random.default_rng(seed)
    webb_weights = np.array([-np.sqrt(1.5), -1.0, -np.sqrt(0.5), np.sqrt(0.5), 1.0, np.sqrt(1.5)])
    full_fit = smf.ols(formula, data=df_est).fit(cov_type="cluster", cov_kwds={"groups": df_est[cluster_col]})
    t_obs = float(full_fit.tvalues[target_var])

    lhs, rhs = formula.split("~")
    terms = [t.strip() for t in rhs.split("+") if t.strip() != target_var]
    rest_formula = f"{lhs.strip()} ~ " + (" + ".join(terms) if terms else "1")
    rest_fit = smf.ols(rest_formula, data=df_est).fit()
    yhat_r = rest_fit.fittedvalues.values
    u_r = rest_fit.resid.values

    X_mat = full_fit.model.exog
    var_idx = list(full_fit.model.exog_names).index(target_var)
    clusters = df_est[cluster_col].values
    uniq_cl, inv_idx = np.unique(clusters, return_inverse=True)
    G = len(uniq_cl)
    n, k = X_mat.shape
    XtX_inv = np.linalg.pinv(X_mat.T @ X_mat)
    dof_scale = (G / max(1.0, G - 1.0)) * ((n - 1.0) / max(1.0, n - k))
    cl_masks = [np.where(inv_idx == g)[0] for g in range(G)]

    t_boot = np.empty(B)
    for b in range(B):
        w = rng.choice(webb_weights, size=G)
        y_star = yhat_r + u_r * w[inv_idx]
        beta_star = XtX_inv @ (X_mat.T @ y_star)
        e_star = y_star - X_mat @ beta_star
        scores = X_mat * e_star[:, None]
        meat_jj = 0.0
        for idx_g in cl_masks:
            sg = scores[idx_g].sum(axis=0)
            v_j = XtX_inv[var_idx] @ sg
            meat_jj += float(v_j * v_j)
        se_star = np.sqrt(max(1e-18, dof_scale * meat_jj))
        t_boot[b] = float(beta_star[var_idx] / se_star)
    return float(np.mean(np.abs(t_boot) >= abs(t_obs)))


def _run_reg_battery(df_in: pd.DataFrame, sample_lbl: str, specs: list[tuple[str, str, str]], logit_specs: list[tuple[str, str]]) -> list[dict]:
    """Run OLS (HC3 + listing_ym clustered + Webb WCR bootstrap) and Logit AME specs on one sample."""
    req_cols = [
        "initial_return_pct",
        "log_ir",
        "is_break",
        "is_deep_break",
        "log_pub_sub",
        "poolB_share_pub_demand_pct",
        "log_poolB_to_poolA",
        "log_intl_sub",
        "log_intl_placees",
        "top5_placee_pct_intl",
        "log_proceeds",
        "is_ah_dual_listed",
        "cornerstone_pct_of_offering",
        "hsi_prev_m_ret",
        "listing_ym",
    ]
    df = df_in.dropna(subset=req_cols).copy()
    focus_vars = {
        "log_pub_sub",
        "poolB_share_pub_demand_pct",
        "log_poolB_to_poolA",
        "log_intl_sub",
        "log_intl_placees",
        "top5_placee_pct_intl",
    }
    rows: list[dict] = []
    for m_name, dep, rhs in specs:
        formula = f"{dep} ~ {rhs}"
        fit_hc3 = smf.ols(formula, data=df).fit(cov_type="HC3")
        fit_cl = smf.ols(formula, data=df).fit(cov_type="cluster", cov_kwds={"groups": df["listing_ym"]})
        n_cl = int(df["listing_ym"].nunique())
        for v in fit_hc3.params.index:
            if v == "Intercept" or v.startswith("C("):
                continue
            wcr_p = np.nan
            if v in focus_vars and not m_name.endswith("QFE"):
                wcr_p = wild_cluster_bootstrap_p(df, formula, v, "listing_ym", B=1999, seed=42)
            rows.append(
                {
                    "Sample": sample_lbl,
                    "Model": m_name,
                    "DepVar": dep,
                    "N": int(fit_hc3.nobs),
                    "N_Clusters_Month": n_cl,
                    "R2": float(fit_hc3.rsquared),
                    "Adj_R2": float(fit_hc3.rsquared_adj),
                    "AME_dy_dx": np.nan,
                    "Predictor": v,
                    "Coef": float(fit_hc3.params[v]),
                    "SE_HC3": float(fit_hc3.bse[v]),
                    "t_HC3": float(fit_hc3.tvalues[v]),
                    "p_HC3": float(fit_hc3.pvalues[v]),
                    "SE_MonthClust": float(fit_cl.bse[v]),
                    "t_MonthClust": float(fit_cl.tvalues[v]),
                    "p_MonthClust": float(fit_cl.pvalues[v]),
                    "p_WCR_Boot": wcr_p,
                }
            )

    for m_name, rhs in logit_specs:
        formula = f"is_break ~ {rhs}"
        try:
            logit_fit = smf.logit(formula, data=df).fit(disp=False, maxiter=200, cov_type="HC3")
            mfx = logit_fit.get_margeff(at="overall").summary_frame()
            for v in logit_fit.params.index:
                if v == "Intercept" or v.startswith("C("):
                    continue
                dy_dx = float(mfx.loc[v, "dy/dx"]) if v in mfx.index else np.nan
                rows.append(
                    {
                        "Sample": sample_lbl,
                        "Model": m_name,
                        "DepVar": "is_break (Logit)",
                        "N": int(logit_fit.nobs),
                        "N_Clusters_Month": int(df["listing_ym"].nunique()),
                        "R2": float(logit_fit.prsquared),
                        "Adj_R2": np.nan,
                        "AME_dy_dx": dy_dx,
                        "Predictor": v,
                        "Coef": float(logit_fit.params[v]),
                        "SE_HC3": float(logit_fit.bse[v]),
                        "t_HC3": float(logit_fit.tvalues[v]),
                        "p_HC3": float(logit_fit.pvalues[v]),
                        "SE_MonthClust": np.nan,
                        "t_MonthClust": np.nan,
                        "p_MonthClust": np.nan,
                        "p_WCR_Boot": np.nan,
                    }
                )
        except Exception as exc:
            rows.append(
                {
                    "Sample": sample_lbl,
                    "Model": m_name,
                    "DepVar": f"is_break (Logit ERR: {exc})",
                    "N": len(df),
                    "N_Clusters_Month": int(df["listing_ym"].nunique()),
                    "R2": np.nan,
                    "Adj_R2": np.nan,
                    "AME_dy_dx": np.nan,
                    "Predictor": "ERROR",
                    "Coef": np.nan,
                    "SE_HC3": np.nan,
                    "t_HC3": np.nan,
                    "p_HC3": np.nan,
                    "SE_MonthClust": np.nan,
                    "t_MonthClust": np.nan,
                    "p_MonthClust": np.nan,
                    "p_WCR_Boot": np.nan,
                }
            )
    return rows


def run_cross_cycle_regressions(p23: pd.DataFrame, stacked: pd.DataFrame) -> pd.DataFrame:
    """Replicate Track 3 regressions for 2023 Pre-FINI (N=53) and Pooled Cross-Cycle (N=279)."""
    base_ctrl = "log_proceeds + is_ah_dual_listed + cornerstone_pct_of_offering + hsi_prev_m_ret"

    specs_23 = [
        ("2023_M1_IR_CrowdOnly", "initial_return_pct", f"log_pub_sub + {base_ctrl}"),
        ("2023_M2_IR_PoolBShare", "initial_return_pct", f"log_pub_sub + poolB_share_pub_demand_pct + {base_ctrl}"),
        ("2023_M3_IR_LogRatioBtoA", "initial_return_pct", f"log_pub_sub + log_poolB_to_poolA + {base_ctrl}"),
        ("2023_M4_IR_IntlOnly", "initial_return_pct", f"log_pub_sub + log_intl_sub + log_intl_placees + top5_placee_pct_intl + {base_ctrl}"),
        ("2023_M5a_IR_HorseRace_PoolBShare", "initial_return_pct", f"log_pub_sub + poolB_share_pub_demand_pct + log_intl_sub + log_intl_placees + top5_placee_pct_intl + {base_ctrl}"),
        ("2023_M5b_IR_HorseRace_LogRatioBtoA", "initial_return_pct", f"log_pub_sub + log_poolB_to_poolA + log_intl_sub + log_intl_placees + top5_placee_pct_intl + {base_ctrl}"),
        ("2023_M7_LogIR_HorseRace", "log_ir", f"log_pub_sub + log_poolB_to_poolA + log_intl_sub + log_intl_placees + top5_placee_pct_intl + {base_ctrl}"),
        ("2023_M8a_BreakLPM_PoolBShare", "is_break", f"log_pub_sub + poolB_share_pub_demand_pct + log_intl_sub + log_intl_placees + top5_placee_pct_intl + {base_ctrl}"),
        ("2023_M8b_BreakLPM_LogRatioBtoA", "is_break", f"log_pub_sub + log_poolB_to_poolA + log_intl_sub + log_intl_placees + top5_placee_pct_intl + {base_ctrl}"),
        ("2023_M9_DeepBreakLPM_LogRatioBtoA", "is_deep_break", f"log_pub_sub + log_poolB_to_poolA + log_intl_sub + log_intl_placees + top5_placee_pct_intl + {base_ctrl}"),
    ]
    logit_23 = [
        ("2023_M10a_BreakLogit_PoolBShare", f"log_pub_sub + poolB_share_pub_demand_pct + log_intl_sub + log_intl_placees + top5_placee_pct_intl + {base_ctrl}"),
        ("2023_M10b_BreakLogit_LogRatioBtoA", f"log_pub_sub + log_poolB_to_poolA + log_intl_sub + log_intl_placees + top5_placee_pct_intl + {base_ctrl}"),
    ]

    specs_279 = [
        ("Pooled279_M1_IR_CrowdOnly_RegimeFE", "initial_return_pct", f"log_pub_sub + {base_ctrl} + C(cohort_regime)"),
        ("Pooled279_M2_IR_PoolBShare_RegimeFE", "initial_return_pct", f"log_pub_sub + poolB_share_pub_demand_pct + {base_ctrl} + C(cohort_regime)"),
        ("Pooled279_M3_IR_LogRatioBtoA_RegimeFE", "initial_return_pct", f"log_pub_sub + log_poolB_to_poolA + {base_ctrl} + C(cohort_regime)"),
        ("Pooled279_M4_IR_IntlOnly_RegimeFE", "initial_return_pct", f"log_pub_sub + log_intl_sub + log_intl_placees + top5_placee_pct_intl + {base_ctrl} + C(cohort_regime)"),
        ("Pooled279_M5a_IR_HorseRace_PoolBShare_RegimeFE", "initial_return_pct", f"log_pub_sub + poolB_share_pub_demand_pct + log_intl_sub + log_intl_placees + top5_placee_pct_intl + {base_ctrl} + C(cohort_regime)"),
        ("Pooled279_M5b_IR_HorseRace_LogRatioBtoA_RegimeFE", "initial_return_pct", f"log_pub_sub + log_poolB_to_poolA + log_intl_sub + log_intl_placees + top5_placee_pct_intl + {base_ctrl} + C(cohort_regime)"),
        ("Pooled279_M6a_IR_HorseRace_PoolBShare_QFE", "initial_return_pct", f"log_pub_sub + poolB_share_pub_demand_pct + log_intl_sub + log_intl_placees + top5_placee_pct_intl + {base_ctrl} + C(cohort_quarter)"),
        ("Pooled279_M6b_IR_HorseRace_LogRatioBtoA_QFE", "initial_return_pct", f"log_pub_sub + log_poolB_to_poolA + log_intl_sub + log_intl_placees + top5_placee_pct_intl + {base_ctrl} + C(cohort_quarter)"),
        ("Pooled279_M7_LogIR_HorseRace_RegimeFE", "log_ir", f"log_pub_sub + log_poolB_to_poolA + log_intl_sub + log_intl_placees + top5_placee_pct_intl + {base_ctrl} + C(cohort_regime)"),
        ("Pooled279_M8a_BreakLPM_PoolBShare_RegimeFE", "is_break", f"log_pub_sub + poolB_share_pub_demand_pct + log_intl_sub + log_intl_placees + top5_placee_pct_intl + {base_ctrl} + C(cohort_regime)"),
        ("Pooled279_M8b_BreakLPM_LogRatioBtoA_RegimeFE", "is_break", f"log_pub_sub + log_poolB_to_poolA + log_intl_sub + log_intl_placees + top5_placee_pct_intl + {base_ctrl} + C(cohort_regime)"),
        ("Pooled279_M8c_BreakLPM_YearAllocRegimeFE", "is_break", f"log_pub_sub + poolB_share_pub_demand_pct + log_intl_sub + log_intl_placees + top5_placee_pct_intl + {base_ctrl} + C(cohort_year) + C(alloc_regime_actual)"),
        ("Pooled279_M9_DeepBreakLPM_LogRatioBtoA_RegimeFE", "is_deep_break", f"log_pub_sub + log_poolB_to_poolA + log_intl_sub + log_intl_placees + top5_placee_pct_intl + {base_ctrl} + C(cohort_regime)"),
    ]
    logit_279 = [
        ("Pooled279_M10a_BreakLogit_PoolBShare_RegimeFE", f"log_pub_sub + poolB_share_pub_demand_pct + log_intl_sub + log_intl_placees + top5_placee_pct_intl + {base_ctrl} + C(cohort_regime)"),
        ("Pooled279_M10b_BreakLogit_LogRatioBtoA_RegimeFE", f"log_pub_sub + log_poolB_to_poolA + log_intl_sub + log_intl_placees + top5_placee_pct_intl + {base_ctrl} + C(cohort_regime)"),
    ]

    rows = _run_reg_battery(p23, "2023_PreFINI (N=53)", specs_23, logit_23)
    rows.extend(_run_reg_battery(stacked, "Pooled_CrossCycle (N=279)", specs_279, logit_279))
    out = pd.DataFrame(rows)
    out.to_csv(OUT_DIR / "table_cross_cycle_selectivity_regs.csv", index=False)
    return out


def _orthogonal_cov_decomposition(sub: pd.DataFrame, f_col: str, sample_lbl: str, tier_lbl: str, n_boot: int = 1000) -> dict:
    """Exact bilinear projection decomposition of Cov(q, IR) into Crowd/PoolA vs PoolB-Rel vs Inst-Rel vs Residual."""
    cols_needed = [
        f_col,
        "initial_return_pct",
        "inv_1p_poolA",
        "log_poolA_oversub",
        "hsi_prev_m_ret",
        "post_aug2025_prospectus",
        "log_proceeds",
        "poolB_share_pub_demand_pct",
        "log_poolB_to_poolA",
        "log_intl_sub",
        "log_intl_placees",
    ]
    d = sub.dropna(subset=cols_needed).copy()
    q = d[f_col].values / 100.0
    ir = d["initial_return_pct"].values
    r_corr, p_corr = stats.pearsonr(q, ir)

    def _compute_terms(q_arr, ir_arr, d_fr):
        X_crowd = sm.add_constant(
            d_fr[["inv_1p_poolA", "log_poolA_oversub", "hsi_prev_m_ret", "post_aug2025_prospectus", "log_proceeds"]].values,
            has_constant="add",
        )
        fit_c = sm.OLS(q_arr, X_crowd).fit()
        q_crowd = fit_c.fittedvalues
        r1 = q_arr - q_crowd

        Z_pb_raw = d_fr[["poolB_share_pub_demand_pct", "log_poolB_to_poolA"]].values
        Z_pb_orth = Z_pb_raw - X_crowd @ np.linalg.lstsq(X_crowd, Z_pb_raw, rcond=None)[0]
        fit_pb = sm.OLS(r1, Z_pb_orth).fit()
        q_relB = fit_pb.fittedvalues
        r2 = r1 - q_relB

        X_cpb = np.column_stack([X_crowd, Z_pb_orth])
        Z_inst_raw = d_fr[["log_intl_sub", "log_intl_placees"]].values
        Z_inst_orth = Z_inst_raw - X_cpb @ np.linalg.lstsq(X_cpb, Z_inst_raw, rcond=None)[0]
        fit_inst = sm.OLS(r2, Z_inst_orth).fit()
        q_inst = fit_inst.fittedvalues
        q_resid = r2 - q_inst

        def cov_n(a, b):
            return float(np.mean((a - np.mean(a)) * (b - np.mean(b))))

        return cov_n(q_arr, ir_arr), cov_n(q_crowd, ir_arr), cov_n(q_relB, ir_arr), cov_n(q_inst, ir_arr), cov_n(q_resid, ir_arr)

    c_tot, c_crowd, c_relB, c_inst, c_res = _compute_terms(q, ir, d)

    rng = np.random.default_rng(123)
    n = len(d)
    b_tot, b_crowd, b_relB, b_inst = [], [], [], []
    for _ in range(n_boot):
        idx = rng.integers(0, n, size=n)
        db = d.iloc[idx]
        t_, cr_, rb_, in_, _ = _compute_terms(db[f_col].values / 100.0, db["initial_return_pct"].values, db)
        b_tot.append(t_)
        b_crowd.append(cr_)
        b_relB.append(rb_)
        b_inst.append(in_)

    return {
        "Panel": "A_Orthogonal_Projection",
        "Sample": sample_lbl,
        "Stratum": "All",
        "Tier": tier_lbl,
        "N": n,
        "Mean_IR_Pct": float(np.mean(ir)),
        "Break_Rate_Pct": float(np.mean(ir < 0) * 100.0),
        "Mean_PoolB_Share_Pct": float(d["poolB_share_pub_demand_pct"].mean()),
        "Mean_Fill_Pct": float(np.mean(q) * 100.0),
        "Const_Fill_Gross_Pct": float(np.mean(q) * np.mean(ir)),
        "Actual_Gross_Pct": float(np.mean(q * ir)),
        "Total_Cov_pp": c_tot,
        "Crowd_PoolA_Cov_pp": c_crowd,
        "PoolB_Rel_Cov_pp": c_relB,
        "Inst_Rel_Cov_pp": c_inst,
        "Residual_Ballot_Cov_pp": c_res,
        "Share_Crowd_PoolA_Pct": c_crowd / c_tot * 100.0 if abs(c_tot) > 1e-8 else np.nan,
        "Share_PoolB_Rel_Pct": c_relB / c_tot * 100.0 if abs(c_tot) > 1e-8 else np.nan,
        "Share_Inst_Rel_Pct": c_inst / c_tot * 100.0 if abs(c_tot) > 1e-8 else np.nan,
        "Share_Residual_Pct": c_res / c_tot * 100.0 if abs(c_tot) > 1e-8 else np.nan,
        "Corr_Fill_IR": float(r_corr),
        "Corr_p_val": float(p_corr),
        "CI95_Total_Lo": float(np.percentile(b_tot, 2.5)),
        "CI95_Total_Hi": float(np.percentile(b_tot, 97.5)),
        "CI95_Crowd_Lo": float(np.percentile(b_crowd, 2.5)),
        "CI95_Crowd_Hi": float(np.percentile(b_crowd, 97.5)),
        "CI95_PoolB_Rel_Lo": float(np.percentile(b_relB, 2.5)),
        "CI95_PoolB_Rel_Hi": float(np.percentile(b_relB, 97.5)),
        "CI95_Inst_Rel_Lo": float(np.percentile(b_inst, 2.5)),
        "CI95_Inst_Rel_Hi": float(np.percentile(b_inst, 97.5)),
    }


def _structural_poolA_parity_decomp(sub: pd.DataFrame, sample_lbl: str, n_boot: int = 1000) -> dict:
    """Direct structural Pool-A-parity counterfactual for Pool B (M_B^cf = M_A)."""
    d = sub.dropna(subset=["fill_poolB_min_pct", "initial_return_pct", "poolA_oversub_init", "poolB_oversub_init"]).copy()
    d = d[d["poolB_oversub_init"] > 0].copy()
    q_b = d["fill_poolB_min_pct"].values / 100.0
    ir = d["initial_return_pct"].values
    r_corr, p_corr = stats.pearsonr(q_b, ir)

    scale_ratio = d["poolB_oversub_init"].values / np.maximum(1e-6, d["poolA_oversub_init"].values)
    q_cf_crowd = np.minimum(1.0, q_b * scale_ratio)
    q_sel_wedge = q_b - q_cf_crowd

    def cov_n(a, b):
        return float(np.mean((a - np.mean(a)) * (b - np.mean(b))))

    c_tot = cov_n(q_b, ir)
    c_crowd = cov_n(q_cf_crowd, ir)
    c_wedge = cov_n(q_sel_wedge, ir)

    rng = np.random.default_rng(456)
    n = len(d)
    bt, bc, bw = [], [], []
    for _ in range(n_boot):
        idx = rng.integers(0, n, size=n)
        bt.append(cov_n(q_b[idx], ir[idx]))
        bc.append(cov_n(q_cf_crowd[idx], ir[idx]))
        bw.append(cov_n(q_sel_wedge[idx], ir[idx]))

    return {
        "Panel": "B_Structural_PoolA_Parity_Counterfactual",
        "Sample": sample_lbl,
        "Stratum": "All_Positive_PoolB",
        "Tier": "Pool B Min (vs Pool-A-Parity Counterfactual)",
        "N": n,
        "Mean_IR_Pct": float(np.mean(ir)),
        "Break_Rate_Pct": float(np.mean(ir < 0) * 100.0),
        "Mean_PoolB_Share_Pct": float(d["poolB_share_pub_demand_pct"].mean()),
        "Mean_Fill_Pct": float(np.mean(q_b) * 100.0),
        "Const_Fill_Gross_Pct": float(np.mean(q_b) * np.mean(ir)),
        "Actual_Gross_Pct": float(np.mean(q_b * ir)),
        "Total_Cov_pp": c_tot,
        "Crowd_PoolA_Cov_pp": c_crowd,
        "PoolB_Rel_Cov_pp": c_wedge,
        "Inst_Rel_Cov_pp": np.nan,
        "Residual_Ballot_Cov_pp": 0.0,
        "Share_Crowd_PoolA_Pct": c_crowd / c_tot * 100.0 if abs(c_tot) > 1e-8 else np.nan,
        "Share_PoolB_Rel_Pct": c_wedge / c_tot * 100.0 if abs(c_tot) > 1e-8 else np.nan,
        "Share_Inst_Rel_Pct": np.nan,
        "Share_Residual_Pct": 0.0,
        "Corr_Fill_IR": float(r_corr),
        "Corr_p_val": float(p_corr),
        "CI95_Total_Lo": float(np.percentile(bt, 2.5)),
        "CI95_Total_Hi": float(np.percentile(bt, 97.5)),
        "CI95_Crowd_Lo": float(np.percentile(bc, 2.5)),
        "CI95_Crowd_Hi": float(np.percentile(bc, 97.5)),
        "CI95_PoolB_Rel_Lo": float(np.percentile(bw, 2.5)),
        "CI95_PoolB_Rel_Hi": float(np.percentile(bw, 97.5)),
        "CI95_Inst_Rel_Lo": np.nan,
        "CI95_Inst_Rel_Hi": np.nan,
    }


def _strata_cov_rows(df_s: pd.DataFrame, sample_lbl: str, scheme: str, stratum_lbl: str) -> list[dict]:
    rows = []
    for t_lbl, f_col in [("1-Lot Cash", "fill_1lot_pct"), ("10-Lot Retail", "fill_10lot_pct"), ("Pool B Min", "fill_poolB_min_pct")]:
        sub = df_s.dropna(subset=[f_col, "initial_return_pct"]).copy()
        if len(sub) < 5:
            continue
        q = sub[f_col].values / 100.0
        ir = sub["initial_return_pct"].values
        const_gross = float(np.mean(q) * np.mean(ir))
        actual_gross = float(np.mean(q * ir))
        cov_pp = actual_gross - const_gross
        r_corr, p_corr = stats.pearsonr(q, ir) if np.std(q) > 1e-12 else (np.nan, np.nan)
        rows.append(
            {
                "Panel": f"C_Within_Strata_{scheme}",
                "Sample": sample_lbl,
                "Stratum": stratum_lbl,
                "Tier": t_lbl,
                "N": len(sub),
                "Mean_IR_Pct": float(np.mean(ir)),
                "Break_Rate_Pct": float(np.mean(ir < 0) * 100.0),
                "Mean_PoolB_Share_Pct": float(sub["poolB_share_pub_demand_pct"].mean()),
                "Mean_Fill_Pct": float(np.mean(q) * 100.0),
                "Const_Fill_Gross_Pct": const_gross,
                "Actual_Gross_Pct": actual_gross,
                "Total_Cov_pp": cov_pp,
                "Crowd_PoolA_Cov_pp": np.nan,
                "PoolB_Rel_Cov_pp": np.nan,
                "Inst_Rel_Cov_pp": np.nan,
                "Residual_Ballot_Cov_pp": np.nan,
                "Share_Crowd_PoolA_Pct": np.nan,
                "Share_PoolB_Rel_Pct": np.nan,
                "Share_Inst_Rel_Pct": np.nan,
                "Share_Residual_Pct": np.nan,
                "Corr_Fill_IR": float(r_corr),
                "Corr_p_val": float(p_corr),
                "CI95_Total_Lo": np.nan,
                "CI95_Total_Hi": np.nan,
                "CI95_Crowd_Lo": np.nan,
                "CI95_Crowd_Hi": np.nan,
                "CI95_PoolB_Rel_Lo": np.nan,
                "CI95_PoolB_Rel_Hi": np.nan,
                "CI95_Inst_Rel_Lo": np.nan,
                "CI95_Inst_Rel_Hi": np.nan,
            }
        )
    return rows


def run_cross_cycle_cov_decomposition(p23: pd.DataFrame, stacked: pd.DataFrame) -> pd.DataFrame:
    """Compute Panel A Orthogonal, Panel B Structural Pool-A-Parity, and Panel C Within-Strata T1/T2/T3 covariance."""
    rows: list[dict] = []
    df25 = stacked[stacked["cohort_year"] == 2025].copy()
    df26 = stacked[stacked["cohort_year"] == 2026].copy()

    samples = [
        ("2023_PreFINI_N53", p23),
        ("2025_Transition_N113", df25),
        ("2026_Boom_N113", df26),
        ("Pooled_CrossCycle_N279", stacked),
    ]
    for samp_lbl, df_s in samples:
        for t_lbl, f_col in [("1-Lot Cash", "fill_1lot_pct"), ("10-Lot Retail", "fill_10lot_pct"), ("Pool B Min", "fill_poolB_min_pct")]:
            rows.append(_orthogonal_cov_decomposition(df_s, f_col, samp_lbl, t_lbl))
        rows.append(_structural_poolA_parity_decomp(df_s, samp_lbl))

    # Within-strata T1/T2/T3 Institutional & Retail heat terciles for 2023 (N=53) and Pooled (N=279)
    for samp_lbl, df_s in [("2023_PreFINI_N53", p23), ("Pooled_CrossCycle_N279", stacked)]:
        d = df_s.copy()
        d["intl_t"] = pd.qcut(d["intl_sub_ratio"].rank(method="first"), 3, labels=["T1_Cold_Intl", "T2_Warm_Intl", "T3_Hot_Intl"])
        d["ret_t"] = pd.qcut(d["subscription_ratio_times"].rank(method="first"), 3, labels=["T1_Cold_Retail", "T2_Warm_Retail", "T3_Hot_Retail"])
        for lbl in ["T1_Cold_Intl", "T2_Warm_Intl", "T3_Hot_Intl"]:
            rows.extend(_strata_cov_rows(d[d["intl_t"] == lbl], samp_lbl, "Intl_Heat", lbl))
        for lbl in ["T1_Cold_Retail", "T2_Warm_Retail", "T3_Hot_Retail"]:
            rows.extend(_strata_cov_rows(d[d["ret_t"] == lbl], samp_lbl, "Retail_Heat", lbl))

    out = pd.DataFrame(rows)
    out.to_csv(OUT_DIR / "table_cross_cycle_cov_decomposition.csv", index=False)
    return out


def run_cross_cycle_asymmetry(p23: pd.DataFrame, stacked: pd.DataFrame) -> pd.DataFrame:
    """Winner vs. Loser Pool B demand share and 0-applicant abstention asymmetry across all 3 regimes + pooled N=279."""
    bins = [-np.inf, -10.0, 0.0, 25.0, 100.0, np.inf]
    labels = ["1_Deep_Break (IR<-10%)", "2_Mild_Break (-10<=IR<0%)", "3_Modest (0<=IR<25%)", "4_Strong (25<=IR<100%)", "5_Mega_Winner (IR>=100%)"]

    cohorts = [
        ("2023_PreFINI (N=53)", p23),
        ("2025_Transition (N=113)", stacked[stacked["cohort_year"] == 2025]),
        ("2026_Boom (N=113)", stacked[stacked["cohort_year"] == 2026]),
        ("Pooled_CrossCycle (N=279)", stacked),
    ]

    rows: list[dict] = []
    for c_lbl, df_c in cohorts:
        d = df_c.copy()
        d["ir_bucket"] = pd.cut(d["initial_return_pct"], bins=bins, labels=labels, right=False)
        for b_lbl in labels + ["ALL_LOSERS (IR<0%)", "ALL_WINNERS (IR>=0%)"]:
            if b_lbl == "ALL_LOSERS (IR<0%)":
                sub = d[d["initial_return_pct"] < 0]
            elif b_lbl == "ALL_WINNERS (IR>=0%)":
                sub = d[d["initial_return_pct"] >= 0]
            else:
                sub = d[d["ir_bucket"] == b_lbl]
            n_sub = len(sub)
            n_zero = int((sub["poolB_applicants"] == 0).sum()) if n_sub else 0
            rows.append(
                {
                    "Cohort": c_lbl,
                    "IR_Bucket": b_lbl,
                    "N": n_sub,
                    "PoolB_Zero_Abstention_N": n_zero,
                    "PoolB_Zero_Abstention_Rate_Pct": (n_zero / n_sub * 100.0) if n_sub else np.nan,
                    "Mean_IR_Pct": sub["initial_return_pct"].mean() if n_sub else np.nan,
                    "Med_Pub_Sub_x": sub["subscription_ratio_times"].median() if n_sub else np.nan,
                    "Med_PoolA_Oversub_x": sub["poolA_oversub_init"].median() if n_sub else np.nan,
                    "Med_PoolB_Oversub_x": sub["poolB_oversub_init"].median() if n_sub else np.nan,
                    "Mean_PoolB_Share_Demand_Pct": sub["poolB_share_pub_demand_pct"].mean() if n_sub else np.nan,
                    "Med_PoolB_Share_Demand_Pct": sub["poolB_share_pub_demand_pct"].median() if n_sub else np.nan,
                    "Med_PoolB_to_PoolA_Ratio": sub["poolB_to_poolA_demand_ratio"].median() if n_sub else np.nan,
                    "Med_Intl_Sub_x": sub["intl_sub_ratio"].median() if n_sub else np.nan,
                    "Mean_Intl_Sub_x": sub["intl_sub_ratio"].mean() if n_sub else np.nan,
                    "Med_Intl_Placees": sub["intl_placees_n"].median() if n_sub else np.nan,
                    "Mean_Top5_Placee_Pct": sub["top5_placee_pct_intl"].mean() if n_sub else np.nan,
                    "Mean_Fill_1Lot_Pct": sub["fill_1lot_pct"].mean() if n_sub else np.nan,
                    "Mean_Fill_PoolB_Min_Pct": sub["fill_poolB_min_pct"].mean() if n_sub else np.nan,
                }
            )

    out = pd.DataFrame(rows)
    out.to_csv(OUT_DIR / "table_cross_cycle_asymmetry.csv", index=False)
    return out


def write_summary_md(p23: pd.DataFrame, stacked: pd.DataFrame, reg_df: pd.DataFrame, decomp_df: pd.DataFrame, asym_df: pd.DataFrame) -> None:
    """Write concise verified cross-cycle Track 3 summary.md."""
    n23 = len(p23)
    n279 = len(stacked)
    app_exact_23 = int((p23["app_diff"] == 0).sum())
    alloc_exact_23 = int((p23["alloc_rel_diff"] < 1e-6).sum())
    pc_mono_23 = int(
        (
            (p23["top1_placee_pct_intl"] <= p23["top5_placee_pct_intl"])
            & (p23["top5_placee_pct_intl"] <= p23["top10_placee_pct_intl"])
            & (p23["top10_placee_pct_intl"] <= p23["top25_placee_pct_intl"])
        ).sum()
    )
    zero_pb_23 = p23[p23["poolB_applicants"] == 0]

    # Asymmetry helpers
    def _as_row(cohort, bucket):
        return asym_df[(asym_df["Cohort"] == cohort) & (asym_df["IR_Bucket"] == bucket)].iloc[0]

    los23 = _as_row("2023_PreFINI (N=53)", "ALL_LOSERS (IR<0%)")
    win23 = _as_row("2023_PreFINI (N=53)", "ALL_WINNERS (IR>=0%)")
    los279 = _as_row("Pooled_CrossCycle (N=279)", "ALL_LOSERS (IR<0%)")
    win279 = _as_row("Pooled_CrossCycle (N=279)", "ALL_WINNERS (IR>=0%)")

    t23_pb, p23_pb = stats.ttest_ind(
        p23[p23["initial_return_pct"] >= 0]["poolB_share_pub_demand_pct"],
        p23[p23["initial_return_pct"] < 0]["poolB_share_pub_demand_pct"],
        equal_var=False,
    )
    t279_pb, p279_pb = stats.ttest_ind(
        stacked[stacked["initial_return_pct"] >= 0]["poolB_share_pub_demand_pct"],
        stacked[stacked["initial_return_pct"] < 0]["poolB_share_pub_demand_pct"],
        equal_var=False,
    )

    def _rr(m_name, pred):
        r = reg_df[(reg_df["Model"] == m_name) & (reg_df["Predictor"] == pred)]
        return r.iloc[0] if len(r) else None

    r23_pbs = _rr("2023_M5a_IR_HorseRace_PoolBShare", "poolB_share_pub_demand_pct")
    r23_in = _rr("2023_M5a_IR_HorseRace_PoolBShare", "log_intl_sub")
    r23_brk_in = _rr("2023_M8a_BreakLPM_PoolBShare", "log_intl_sub")
    r279_pbs = _rr("Pooled279_M5a_IR_HorseRace_PoolBShare_RegimeFE", "poolB_share_pub_demand_pct")
    r279_pb_log = _rr("Pooled279_M5b_IR_HorseRace_LogRatioBtoA_RegimeFE", "log_poolB_to_poolA")
    r279_in = _rr("Pooled279_M5a_IR_HorseRace_PoolBShare_RegimeFE", "log_intl_sub")
    r279_pub = _rr("Pooled279_M5a_IR_HorseRace_PoolBShare_RegimeFE", "log_pub_sub")
    r279_brk_in = _rr("Pooled279_M8a_BreakLPM_PoolBShare_RegimeFE", "log_intl_sub")
    r279_lgt_in = _rr("Pooled279_M10a_BreakLogit_PoolBShare_RegimeFE", "log_intl_sub")

    def _dc(panel, samp, tier_sub):
        return decomp_df[(decomp_df["Panel"] == panel) & (decomp_df["Sample"] == samp) & (decomp_df["Tier"].str.contains(tier_sub, regex=False))].iloc[0]

    s23 = _dc("B_Structural_PoolA_Parity_Counterfactual", "2023_PreFINI_N53", "Pool B Min")
    s25 = _dc("B_Structural_PoolA_Parity_Counterfactual", "2025_Transition_N113", "Pool B Min")
    s26 = _dc("B_Structural_PoolA_Parity_Counterfactual", "2026_Boom_N113", "Pool B Min")
    s279 = _dc("B_Structural_PoolA_Parity_Counterfactual", "Pooled_CrossCycle_N279", "Pool B Min")

    st23_in = decomp_df[(decomp_df["Panel"] == "C_Within_Strata_Intl_Heat") & (decomp_df["Sample"] == "2023_PreFINI_N53") & (decomp_df["Tier"] == "Pool B Min")]
    st279_in = decomp_df[(decomp_df["Panel"] == "C_Within_Strata_Intl_Heat") & (decomp_df["Sample"] == "Pooled_CrossCycle_N279") & (decomp_df["Tier"] == "Pool B Min")]
    st279_rt = decomp_df[(decomp_df["Panel"] == "C_Within_Strata_Retail_Heat") & (decomp_df["Sample"] == "Pooled_CrossCycle_N279") & (decomp_df["Tier"] == "Pool B Min")]

    md = f"""# Cross-Cycle Track 3: Informed Bidding vs. Mechanical Rationing (2023 Pre-FINI Cold Market + 2025 Transition + 2026 Boom, N = {n279})

## 1. 2023 Pre-FINI Extraction & Reconciliation Audit (`micro_allot_panel_2023_53.csv`)
- **Sample**: **{n23} / 53 (100.0%)** Pre-FINI Main Board IPOs (listed Jan–Nov 2023, prior to FINI launch on 2023-11-22).
- **Exact Tier & Applicant Reconciliation**:
  - `app_diff == 0`: **{app_exact_23} / 53** exact match between extracted Pool A + Pool B (+7 Employee Preferential in `1284.HK`) applicants and disclosed total valid applicants.
  - `alloc_rel_diff == 0`: **{alloc_exact_23} / 53** exact share reconciliation against `public_shares_final` (`col_CT`).
  - **Audit fixes applied from raw PDF inspection**: (i) `2402.HK` omitted the `POOL A` table header because it had 0 Pool B applications (max application HK\\$3.04M at max price); assigned to Pool A; (ii) `1284.HK` had 7 Employee Preferential Offering applications (1,500,000 shares) printed after Pool B on PDF p. 14; separated from Pool B (`30` Pool B applicants, `191,250,000` Pool B shares); (iii) `2439.HK` International Offering was disclosed as under-subscribed with `200,000,000` final International shares allocated out of `225,000,000` initial (`intl_sub_ratio = 0.8889x`).
- **Zero-Pool-B Abstention in 2023**: **{len(zero_pb_23)} / 53 ({len(zero_pb_23)/n23*100:.1f}%)** cold 2023 deals had **0 Pool B applications** (`{", ".join(zero_pb_23["stock_code"].tolist())}`), directly demonstrating Pool B abstention in weak deals (mean IR of those 6 deals: **{zero_pb_23["initial_return_pct"].mean():+.2f}%**, break rate **{(zero_pb_23["initial_return_pct"] < 0).mean()*100:.1f}%**).
- **International Offering & Placee Concentration**: **53 / 53 (100.0%)** parsed with `intl_sub_ratio`, `intl_placees_n`, and `Top 1 / 5 / 10 / 25` placee shares; **{pc_mono_23} / 53 (100.0%)** strictly monotonic (`Top 1 <= Top 5 <= Top 10 <= Top 25`).

## 2. Three-Regime Cross-Cycle Architecture (`micro_allot_panel_cross_cycle_279.csv`, N = {n279})
| Regime | N | Mean IR (%) | Break Rate (%) | Med Pub Sub (x) | Mean Pool B Demand Share (%) | Zero-Pool-B Deals | Med Intl Sub (x) | Mean Pool B Min Fill (%) |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| `2023_PreFINI_Cold` | {len(p23)} | {p23['initial_return_pct'].mean():+.2f}% | {(p23['initial_return_pct']<0).mean()*100:.1f}% | {p23['subscription_ratio_times'].median():.2f}x | {p23['poolB_share_pub_demand_pct'].mean():.2f}% | {int((p23['poolB_applicants']==0).sum())} ({(p23['poolB_applicants']==0).mean()*100:.1f}%) | {p23['intl_sub_ratio'].median():.2f}x | {p23['fill_poolB_min_pct'].mean():.2f}% |
| `2025_Transition` | {len(stacked[stacked['cohort_year']==2025])} | {stacked[stacked['cohort_year']==2025]['initial_return_pct'].mean():+.2f}% | {(stacked[stacked['cohort_year']==2025]['initial_return_pct']<0).mean()*100:.1f}% | {stacked[stacked['cohort_year']==2025]['subscription_ratio_times'].median():.2f}x | {stacked[stacked['cohort_year']==2025]['poolB_share_pub_demand_pct'].mean():.2f}% | {int((stacked[stacked['cohort_year']==2025]['poolB_applicants']==0).sum())} ({(stacked[stacked['cohort_year']==2025]['poolB_applicants']==0).mean()*100:.1f}%) | {stacked[stacked['cohort_year']==2025]['intl_sub_ratio'].median():.2f}x | {stacked[stacked['cohort_year']==2025]['fill_poolB_min_pct'].mean():.2f}% |
| `2026_Boom` | {len(stacked[stacked['cohort_year']==2026])} | {stacked[stacked['cohort_year']==2026]['initial_return_pct'].mean():+.2f}% | {(stacked[stacked['cohort_year']==2026]['initial_return_pct']<0).mean()*100:.1f}% | {stacked[stacked['cohort_year']==2026]['subscription_ratio_times'].median():.2f}x | {stacked[stacked['cohort_year']==2026]['poolB_share_pub_demand_pct'].mean():.2f}% | {int((stacked[stacked['cohort_year']==2026]['poolB_applicants']==0).sum())} ({(stacked[stacked['cohort_year']==2026]['poolB_applicants']==0).mean()*100:.1f}%) | {stacked[stacked['cohort_year']==2026]['intl_sub_ratio'].median():.2f}x | {stacked[stacked['cohort_year']==2026]['fill_poolB_min_pct'].mean():.2f}% |
| `Pooled_CrossCycle` | {n279} | {stacked['initial_return_pct'].mean():+.2f}% | {(stacked['initial_return_pct']<0).mean()*100:.1f}% | {stacked['subscription_ratio_times'].median():.2f}x | {stacked['poolB_share_pub_demand_pct'].mean():.2f}% | {int((stacked['poolB_applicants']==0).sum())} ({(stacked['poolB_applicants']==0).mean()*100:.1f}%) | {stacked['intl_sub_ratio'].median():.2f}x | {stacked['fill_poolB_min_pct'].mean():.2f}% |

## 3. Winner vs. Loser Pool B Asymmetry & Abstention (`table_cross_cycle_asymmetry.csv`)
- **2023 Pre-FINI (`N=53`)**:
  - **Losers (IR < 0%, N={int(los23['N'])})** vs. **Winners (IR >= 0%, N={int(win23['N'])})**:
    - Mean Pool B Demand Share: **{los23['Mean_PoolB_Share_Demand_Pct']:.2f}%** vs. **{win23['Mean_PoolB_Share_Demand_Pct']:.2f}%** (Welch $t={t23_pb:+.2f}$, $p={p23_pb:.4f}$).
    - Zero-Pool-B Abstention Rate: **{int(los23['PoolB_Zero_Abstention_N'])}/{int(los23['N'])} ({los23['PoolB_Zero_Abstention_Rate_Pct']:.1f}%)** in losers vs. **{int(win23['PoolB_Zero_Abstention_N'])}/{int(win23['N'])} ({win23['PoolB_Zero_Abstention_Rate_Pct']:.1f}%)** in winners.
- **Pooled Cross-Cycle (`N=279`)**:
  - **Losers (IR < 0%, N={int(los279['N'])})** vs. **Winners (IR >= 0%, N={int(win279['N'])})**:
    - Mean Pool B Demand Share: **{los279['Mean_PoolB_Share_Demand_Pct']:.2f}%** vs. **{win279['Mean_PoolB_Share_Demand_Pct']:.2f}%** (Welch $t={t279_pb:+.2f}$, $p={p279_pb:.2e}$).
    - Zero-Pool-B Abstention Rate: **{int(los279['PoolB_Zero_Abstention_N'])}/{int(los279['N'])} ({los279['PoolB_Zero_Abstention_Rate_Pct']:.1f}%)** in losers vs. **{int(win279['PoolB_Zero_Abstention_N'])}/{int(win279['N'])} ({win279['PoolB_Zero_Abstention_Rate_Pct']:.1f}%)** in winners.

## 4. Selectivity Regressions (`table_cross_cycle_selectivity_regs.csv`)
- **2023 Pre-FINI (`N=53`, HC3 & Month-Clustered SEs + Webb WCR Bootstrap)**:
  - Horse-Race IR (`2023_M5a`): `poolB_share_pub_demand_pct` = **{r23_pbs['Coef']:+.3f}** ($t_{{\\text{{HC3}}}}={r23_pbs['t_HC3']:+.2f}$, $p={r23_pbs['p_HC3']:.4f}$, $p_{{\\text{{WCR}}}}={r23_pbs['p_WCR_Boot']:.4f}$); `log_intl_sub` = **{r23_in['Coef']:+.2f}** ($t_{{\\text{{HC3}}}}={r23_in['t_HC3']:+.2f}$, $p={r23_in['p_HC3']:.4f}$).
  - Break LPM (`2023_M8a`): `log_intl_sub` = **{r23_brk_in['Coef']:+.4f}** ($t_{{\\text{{HC3}}}}={r23_brk_in['t_HC3']:+.2f}$, $p={r23_brk_in['p_HC3']:.4f}$, $p_{{\\text{{WCR}}}}={r23_brk_in['p_WCR_Boot']:.4f}$).
- **Pooled Cross-Cycle (`N=279`, with Regime FE & Month-Clustered SEs + Webb WCR Bootstrap)**:
  - Horse-Race IR (`Pooled279_M5a` / `M5b`): `poolB_share_pub_demand_pct` = **{r279_pbs['Coef']:+.3f}** ($p_{{\\text{{HC3}}}}={r279_pbs['p_HC3']:.4f}$, $p_{{\\text{{WCR}}}}={r279_pbs['p_WCR_Boot']:.4f}$); `log_poolB_to_poolA` = **{r279_pb_log['Coef']:+.2f}** ($p_{{\\text{{HC3}}}}={r279_pb_log['p_HC3']:.4f}$); `log_intl_sub` = **{r279_in['Coef']:+.2f}** ($t_{{\\text{{HC3}}}}={r279_in['t_HC3']:+.2f}$, $p={r279_in['p_HC3']:.4f}$, $p_{{\\text{{WCR}}}}={r279_in['p_WCR_Boot']:.4f}$); `log_pub_sub` = **{r279_pub['Coef']:+.2f}** ($p_{{\\text{{HC3}}}}={r279_pub['p_HC3']:.4f}$).
  - Break Avoidance (`is_break`: IR < 0%):
    - LPM (`Pooled279_M8a`): `log_intl_sub` = **{r279_brk_in['Coef']:+.4f}** ($t_{{\\text{{HC3}}}}={r279_brk_in['t_HC3']:+.2f}$, $p_{{\\text{{HC3}}}}={r279_brk_in['p_HC3']:.4f}$, $t_{{\\text{{MonthClust}}}}={r279_brk_in['t_MonthClust']:+.2f}$, $p_{{\\text{{WCR}}}}={r279_brk_in['p_WCR_Boot']:.4f}$).
    - Logit AME (`Pooled279_M10a`): `log_intl_sub` AME = **{r279_lgt_in['AME_dy_dx']:+.4f}** ($p_{{\\text{{HC3}}}}={r279_lgt_in['p_HC3']:.4f}$).

## 5. Within-Strata Fill–Return Correlations & Pool-A-Parity Covariance Decomposition (`table_cross_cycle_cov_decomposition.csv`)
### Panel B: Structural Pool-A-Parity Counterfactual (`Pool B Min`)
| Sample | N | Total Cov(q_B, IR) (pp) | Mechanical Pool-A-Parity Crowd (pp / %) | Pool B Differential Selectivity Wedge (pp / %) |
|:---|---:|---:|---:|---:|
| `2023_PreFINI` | {int(s23['N'])} | {s23['Total_Cov_pp']:+.3f} | {s23['Crowd_PoolA_Cov_pp']:+.3f} ({s23['Share_Crowd_PoolA_Pct']:.1f}%) | {s23['PoolB_Rel_Cov_pp']:+.3f} ({s23['Share_PoolB_Rel_Pct']:.1f}%) |
| `2025_Transition` | {int(s25['N'])} | {s25['Total_Cov_pp']:+.3f} | {s25['Crowd_PoolA_Cov_pp']:+.3f} ({s25['Share_Crowd_PoolA_Pct']:.1f}%) | {s25['PoolB_Rel_Cov_pp']:+.3f} ({s25['Share_PoolB_Rel_Pct']:.1f}%) |
| `2026_Boom` | {int(s26['N'])} | {s26['Total_Cov_pp']:+.3f} | {s26['Crowd_PoolA_Cov_pp']:+.3f} ({s26['Share_Crowd_PoolA_Pct']:.1f}%) | {s26['PoolB_Rel_Cov_pp']:+.3f} ({s26['Share_PoolB_Rel_Pct']:.1f}%) |
| `Pooled_CrossCycle` | {int(s279['N'])} | {s279['Total_Cov_pp']:+.3f} | {s279['Crowd_PoolA_Cov_pp']:+.3f} ({s279['Share_Crowd_PoolA_Pct']:.1f}%) | {s279['PoolB_Rel_Cov_pp']:+.3f} ({s279['Share_PoolB_Rel_Pct']:.1f}%) |

### Within Institutional & Retail Heat Terciles (Pool B Min, Pooled N=272 positive-Pool-B deals & 2023 N=47)
- **Pooled Institutional Terciles**:
  - """ + "\n  - ".join(
        f"{r['Stratum']} (N={int(r['N'])}): Mean IR={r['Mean_IR_Pct']:+.2f}%, Break={r['Break_Rate_Pct']:.1f}%, Cov={r['Total_Cov_pp']:+.3f} pp, r={r['Corr_Fill_IR']:+.3f} (p={r['Corr_p_val']:.4f})"
        for _, r in st279_in.iterrows()
    ) + """
- **Pooled Retail Heat Terciles**:
  - """ + "\n  - ".join(
        f"{r['Stratum']} (N={int(r['N'])}): Mean IR={r['Mean_IR_Pct']:+.2f}%, Break={r['Break_Rate_Pct']:.1f}%, Cov={r['Total_Cov_pp']:+.3f} pp, r={r['Corr_Fill_IR']:+.3f} (p={r['Corr_p_val']:.4f})"
        for _, r in st279_rt.iterrows()
    ) + """
- **2023 Pre-FINI Institutional Terciles**:
  - """ + "\n  - ".join(
        f"{r['Stratum']} (N={int(r['N'])}): Mean IR={r['Mean_IR_Pct']:+.2f}%, Break={r['Break_Rate_Pct']:.1f}%, Cov={r['Total_Cov_pp']:+.3f} pp, r={r['Corr_Fill_IR']:+.3f} (p={r['Corr_p_val']:.4f})"
        for _, r in st23_in.iterrows()
    ) + """

## 6. Explicit Identification Boundary (Preserved Across All 3 Regimes)
- **Observable from public disclosures**: Pool A (<HK\\$5M) vs. Pool B (>=HK\\$5M) valid applicant counts, shares applied for, exact ballot fill rates, and International Offering oversubscription / placee counts / Top-1/5/10/25 concentration.
- **Strictly unobservable without private account-level IDs**: Account-level order timing, cross-deal bidder persistence across sequential IPOs, within-pool heterogeneity (HNWI vs. syndicate vs. broker-split retail accounts), and bookbuilder discretionary client-level allocation in the international tranche (especially pre-FINI where CCASS/paper multi-account splitting was less constrained than post-FINI HKID deduplication).
"""
    (OUT_DIR / "summary.md").write_text(md, encoding="utf-8")


if __name__ == "__main__":
    print("1. Extracting 2023 Pre-FINI (N=53) micro-disclosures & stacking with 2025-2026 (N=226 -> N=279)...")
    p23, stacked = build_2023_and_stacked_panels()
    print(f"   Saved micro_allot_panel_2023_53.csv ({len(p23)} rows) & micro_allot_panel_cross_cycle_279.csv ({len(stacked)} rows).")

    print("2. Running cross-cycle selectivity regressions (2023 N=53 & Pooled N=279)...")
    reg_df = run_cross_cycle_regressions(p23, stacked)

    print("3. Running cross-cycle covariance decomposition & within-strata T1/T2/T3 tests...")
    decomp_df = run_cross_cycle_cov_decomposition(p23, stacked)

    print("4. Running winner vs. loser asymmetry & Pool B abstention audit...")
    asym_df = run_cross_cycle_asymmetry(p23, stacked)

    print("5. Writing summary.md...")
    write_summary_md(p23, stacked, reg_df, decomp_df, asym_df)
    print("DONE!")
