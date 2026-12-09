#!/usr/bin/env python3
"""Recompute Table 8.3 Panel B, evidence-tier coverage, and Glencore scope/LSE continuation."""
from __future__ import annotations
import json, sys
from pathlib import Path
import numpy as np
import pandas as pd
import yfinance as yf

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "analysis"))
import gap_completion_delist_exits as gde  # noqa: E402
from sync_dates_and_venues_to_panels import DATE_LISTING_FIXES  # noqa: E402

OV = REPO / "analysis" / "out" / "overview_1994_2026"
EXT = REPO / "analysis" / "out" / "overview_extensions"
DEL_DIR = REPO / "analysis" / "out" / "gap_completion" / "delist_exits"
MASTER = EXT / "clean_33y_macro_144a_hibor_panel.csv"
AS_OF = "2026-11-12"


def _lse_glen_continuous(p0_hkd: float) -> tuple[float, float] | None:
    try:
        g = yf.Ticker("GLEN.L").history(start="2011-05-18", end="2026-11-14", auto_adjust=False)
        fx = yf.Ticker("GBPHKD=X").history(start="2026-11-01", end="2026-11-14")
        g_adj = yf.Ticker("GLEN.L").history(start="2011-05-18", end="2026-11-14", auto_adjust=True)
        if len(g) and len(fx):
            p_end_gbp = float(g["Close"].iloc[-1]) / 100.0
            fx_end = float(fx["Close"].iloc[-1])
            px_ret = (p_end_gbp * fx_end) / p0_hkd - 1.0
            # Total-return ratio from adjusted/unadjusted GLEN.L growth from 2011-05-25
            sub_u = g[g.index >= "2011-05-25"]
            sub_a = g_adj[g_adj.index >= "2011-05-25"]
            tr_mult = (float(sub_a["Close"].iloc[-1]) / float(sub_a["Close"].iloc[0])) / (float(sub_u["Close"].iloc[-1]) / float(sub_u["Close"].iloc[0]))
            tr_ret = (1.0 + px_ret) * tr_mult - 1.0
            return float(px_ret), float(max(px_ret, tr_ret))
    except Exception as e:
        print("GLEN LSE fetch err:", e)
    return None


def main() -> None:
    d = pd.read_csv(MASTER, low_memory=False)
    d["proc_bn"] = pd.to_numeric(d["funds_raised_total_hkd"], errors="coerce") / 1e9
    d["code5"] = d["stock_code"].apply(gde.code5_of)
    d["ld_str"] = pd.to_datetime(d["listing_date"], format="mixed").dt.strftime("%Y-%m-%d")

    r475 = pd.read_csv(DEL_DIR / "roster_475_unquoted_delistings.csv")
    r274 = pd.read_csv(DEL_DIR / "roster_274_excluded_ipos_audit.csv")
    for rdf in (r475, r274):
        for i, rr in rdf.iterrows():
            k = (str(rr["stock_code"]), str(rr["listing_date"])[:10])
            if k in DATE_LISTING_FIXES:
                rdf.at[i, "listing_date"] = DATE_LISTING_FIXES[k]
    r475.to_csv(DEL_DIR / "roster_475_unquoted_delistings.csv", index=False)
    r274.to_csv(DEL_DIR / "roster_274_excluded_ipos_audit.csv", index=False)

    hsi_raw = json.loads((OV / "market_cache" / "hkHSI_1994_2026.json").read_text())
    px_d = pd.Series({pd.Timestamp(k): float(v) for k, v in hsi_raw.items()}).sort_index()
    px_d = px_d[px_d.index <= pd.Timestamp(AS_OF)]
    fac = pd.read_csv(EXT / "clean_monthly_ctp_seasoned_factors_1994_2026.csv")
    div_m = fac.set_index("year_month")["hsi_div_monthly_pct"].astype(float) / 100.0
    months = pd.period_range("1994-01", "2026-11", freq="M").strftime("%Y-%m")
    div_idx = (1.0 + div_m.reindex(months).ffill()).cumprod()

    hib_df = pd.read_csv(EXT / "clean_hkma_hibor_daily_1993_2026.csv")
    hib_s = pd.Series(pd.to_numeric(hib_df["hibor_1m"], errors="coerce").values, index=pd.to_datetime(hib_df["date"])).sort_index().dropna()
    rf_idx = (1.0 + (hib_s.reindex(pd.date_range("1993-01-04", AS_OF, freq="D")).ffill().bfill() / 100.0) / 365.0).cumprod()
    asof_ts = pd.Timestamp(AS_OF)

    def _reinv_mults(exit_dt: str) -> tuple[float, float]:
        if not exit_dt: return 1.0, 1.0
        try: ts = pd.Timestamp(exit_dt)
        except Exception: return 1.0, 1.0
        if ts >= asof_ts: return 1.0, 1.0
        hib_m = float(rf_idx.iloc[-1] / rf_idx.loc[max(ts, rf_idx.index[0])])
        p_exit = float(px_d.asof(ts)) if ts >= px_d.index[0] else float(px_d.iloc[0])
        ym_exit = min(max(ts.strftime("%Y-%m"), div_idx.index[0]), div_idx.index[-1])
        return hib_m, float((px_d.iloc[-1] / p_exit) * (div_idx.iloc[-1] / div_idx.loc[ym_exit]))

def _chain_hfq_tr(sc: str, ld_str: str, ir_val: float, seas_cache: dict) -> float:
    num = int(str(sc).split(".")[0])
    sym = f"hk{num:05d}"
    smap = seas_cache.get(sym)
    if not smap or pd.isna(ir_val):
        return np.nan
    p = OV / "market_cache" / f"{num:04d}.HK_{ld_str}.json"
    if not p.exists():
        return np.nan
    b = pd.DataFrame(json.loads(p.read_text()), columns=["date","open","close","high","low","vol","turn"])
    b["close"] = pd.to_numeric(b["close"], errors="coerce")
    b = b[b["close"] > 0].copy()
    if b.empty:
        return np.nan
    b["ym"] = pd.to_datetime(b["date"]).dt.strftime("%Y-%m")
    mc_by_ym = b.groupby("ym")["close"].last().to_dict()
    ym0 = next((ym for ym in sorted(mc_by_ym) if ym in smap and smap[ym] > 0), None)
    if ym0 is None:
        return np.nan
    end_ym = max(smap.keys())
    if end_ym < ym0:
        return np.nan
    return float((1.0 + float(ir_val) / 100.0) * (float(mc_by_ym[ym0]) / float(b.iloc[0]["close"])) * (smap[end_ym] / smap[ym0]) - 1.0)


def run_all() -> None:
    d = pd.read_csv(MASTER, low_memory=False)
    d["proc_bn"] = pd.to_numeric(d["funds_raised_total_hkd"], errors="coerce") / 1e9
    d["ld_str"] = pd.to_datetime(d["listing_date"], format="mixed").dt.strftime("%Y-%m-%d")

    r475 = pd.read_csv(DEL_DIR / "roster_475_unquoted_delistings.csv")
    r274 = pd.read_csv(DEL_DIR / "roster_274_excluded_ipos_audit.csv")
    for rdf in (r475, r274):
        for i, rr in rdf.iterrows():
            k = (str(rr["stock_code"]), str(rr["listing_date"])[:10])
            if k in DATE_LISTING_FIXES:
                rdf.at[i, "listing_date"] = DATE_LISTING_FIXES[k]
    r475.to_csv(DEL_DIR / "roster_475_unquoted_delistings.csv", index=False)
    r274.to_csv(DEL_DIR / "roster_274_excluded_ipos_audit.csv", index=False)

    seas_cache = {}
    for fp in (OV / "seasoned_monthly_hfq_cache").glob("*.json"):
        try:
            j = json.loads(fp.read_text())
            seas_cache[fp.stem] = {str(b[0])[:7]: float(b[1]) for b in (j.get("bars") or []) if float(b[1]) > 0}
        except Exception:
            pass

    hsi_raw = json.loads((OV / "market_cache" / "hkHSI_1994_2026.json").read_text())
    px_d = pd.Series({pd.Timestamp(k): float(v) for k, v in hsi_raw.items()}).sort_index()
    px_d = px_d[px_d.index <= pd.Timestamp(AS_OF)]
    fac = pd.read_csv(EXT / "clean_monthly_ctp_seasoned_factors_1994_2026.csv")
    div_m = fac.set_index("year_month")["hsi_div_monthly_pct"].astype(float) / 100.0
    months = pd.period_range("1994-01", "2026-11", freq="M").strftime("%Y-%m")
    div_idx = (1.0 + div_m.reindex(months).ffill()).cumprod()

    hib_df = pd.read_csv(EXT / "clean_hkma_hibor_daily_1993_2026.csv")
    hib_s = pd.Series(pd.to_numeric(hib_df["hibor_1m"], errors="coerce").values, index=pd.to_datetime(hib_df["date"])).sort_index().dropna()
    rf_idx = (1.0 + (hib_s.reindex(pd.date_range("1993-01-04", AS_OF, freq="D")).ffill().bfill() / 100.0) / 365.0).cumprod()
    asof_ts = pd.Timestamp(AS_OF)

    def _reinv_mults(exit_dt: str) -> tuple[float, float]:
        if not exit_dt or exit_dt == "nan": return 1.0, 1.0
        try: ts = pd.Timestamp(exit_dt)
        except Exception: return 1.0, 1.0
        if pd.isna(ts) or ts >= asof_ts: return 1.0, 1.0
        hib_m = float(rf_idx.iloc[-1] / rf_idx.loc[max(ts, rf_idx.index[0])])
        p_exit = float(px_d.asof(ts)) if ts >= px_d.index[0] else float(px_d.iloc[0])
        ym_exit = min(max(ts.strftime("%Y-%m"), div_idx.index[0]), div_idx.index[-1])
        return hib_m, float((px_d.iloc[-1] / p_exit) * (div_idx.iloc[-1] / div_idx.loc[ym_exit]))

    d["ld_dt"] = pd.to_datetime(d["listing_date"], format="mixed")
    start_px = px_d.reindex(d["ld_dt"], method="ffill").to_numpy()
    d["b_px"] = px_d.iloc[-1] / start_px - 1.0
    d["b_tr"] = (1.0 + d["b_px"]) * (div_idx.iloc[-1] / d["ld_dt"].dt.strftime("%Y-%m").map(div_idx)) - 1.0
    rec_m = d["flag_recycled_or_transferred_ticker"].fillna(0) != 0
    rev_m = ~rec_m & d["flag_reverse_split_distortion"].fillna(False).astype(bool)
    unv_m = ~rec_m & ~rev_m & d["flag_lifetime_split_unverified"].fillna(False).astype(bool)
    ret_lt = pd.to_numeric(d["lifetime_offer_to_date_pct"], errors="coerce") / 100.0
    ok_m = ~rec_m & ~rev_m & ~unv_m & ret_lt.notna()
    noq_m = ~rec_m & ~rev_m & ~unv_m & ret_lt.isna()
    d["base_px_ret"] = ret_lt
    d["base_hfq_tr"] = [_chain_hfq_tr(r["stock_code"], r["ld_str"], r["ir_close_pct"], seas_cache) for _, r in d.iterrows()]

    m475_px = r475.set_index(["stock_code", "listing_date"])["recovered_price_only_ret_pct"].to_dict()
    m475_tr = r475.set_index(["stock_code", "listing_date"])["recovered_total_ret_pct"].to_dict()
    m274_px = r274.set_index(["stock_code", "listing_date"])["recovered_price_only_ret_pct"].to_dict()
    m274_tr = r274.set_index(["stock_code", "listing_date"])["recovered_total_ret_pct"].to_dict()

    # EXCLUDE Voluntary_Withdrawal_DualListed (Glencore/Centurion/SBI) from cash parking reinvestment
    POS_475_CASH = {"Cash_Privatization_Scheme_Offer", "Share_Exchange_Merger", "GEM_to_MB_Transfer_Cash_Exit"}
    POS_274_CASH = {"Resolved_Delisted_Cash_Privatization", "Resolved_Share_Exchange_Merger", "Resolved_Ch9A_Transfer_Cash_Exit"}
    m475_mult = {(r["stock_code"], r["listing_date"]): _reinv_mults(str(r["delisting_or_last_ann_date"] or ""))
                 if (r["exit_category"] in POS_475_CASH and pd.notna(r["recovered_total_ret_pct"]) and r["recovered_total_ret_pct"] > -100) else (1.0, 1.0)
                 for _, r in r475.iterrows()}
    m274_mult = {(r["stock_code"], r["listing_date"]): _reinv_mults(str(r["delisting_or_last_ann_date"] or ""))
                 if (r["audit_status"] in POS_274_CASH and pd.notna(r["recovered_total_ret_pct"]) and r["recovered_total_ret_pct"] > -100) else (1.0, 1.0)
                 for _, r in r274.iterrows()}

    # Continuous LSE GLEN.L return to Nov 2026 check
    gl_lse = _lse_glen_continuous(66.53)
    print("Glencore LSE Nov 2026 continuous return (px, tr):", gl_lse)

    for prefix, dct_px, dct_tr, dct_m in [("recov475", m475_px, m475_tr, m475_mult), ("recov274", m274_px, m274_tr, m274_mult)]:
        d[f"{prefix}_px"] = [dct_px.get((r["stock_code"], r["ld_str"]), np.nan) / 100.0 for _, r in d.iterrows()]
        d[f"{prefix}_tr"] = [dct_tr.get((r["stock_code"], r["ld_str"]), np.nan) / 100.0 for _, r in d.iterrows()]
        d[f"{prefix}_hib"] = [dct_m.get((r["stock_code"], r["ld_str"]), (1.0, 1.0))[0] for _, r in d.iterrows()]
        d[f"{prefix}_hsi"] = [dct_m.get((r["stock_code"], r["ld_str"]), (1.0, 1.0))[1] for _, r in d.iterrows()]

    base_tr = d[ok_m & d["proc_bn"].notna() & d["base_hfq_tr"].notna()].copy()
    del_df = d[noq_m & d["proc_bn"].notna()].copy()
    excl_df = d[(rec_m | rev_m | unv_m) & d["proc_bn"].notna()].copy()

    def summ(panel: str, scen: str, sub: pd.DataFrame, rcol: str, conv: str = "A_0pct_Cash_Parking") -> list[dict]:
        out = []
        for glbl, gfn in [("All", lambda x: pd.Series(True, index=x.index)),
                          ("Excl_Tencent", lambda x: ~x["company_name"].str.contains("Tencent", na=False)),
                          ("Excl_Tencent_and_AIA", lambda x: ~x["company_name"].str.contains("Tencent|AIA Group", na=False))]:
            s = sub[gfn(sub)]
            p, gi, hp, ht = float(s["proc_bn"].sum()), float((s["proc_bn"]*s[rcol]).sum()), float((s["proc_bn"]*s["b_px"]).sum()), float((s["proc_bn"]*s["b_tr"]).sum())
            out.append({"Reinvestment_Convention": conv, "Panel": panel, "Scenario": scen, "Group": glbl, "N": len(s),
                        "Proceeds_HKD_Bn": round(p, 2), "IPO_Gain_HKD_Bn": round(gi, 2),
                        "WR_vs_HSI_Price": round((p+gi)/(p+hp), 3), "WR_vs_HSI_TR": round((p+gi)/(p+ht), 3)})
        return out

    rows = []
    for conv, msuf in [("A_0pct_Cash_Parking", None), ("B_HIBOR_1M_Compounding", "hib"), ("C_HSI_TR_Reinvestment", "hsi")]:
        def am(s_r, s_m, fv):
            out = pd.Series(np.where(s_r.notna(), (1.0 + s_r) * s_m - 1.0, np.nan), index=s_r.index)
            return out if fv is None else out.fillna(fv)
        m4 = pd.Series(1.0, index=del_df.index) if msuf is None else del_df[f"recov475_{msuf}"]
        m2 = pd.Series(1.0, index=excl_df.index) if msuf is None else excl_df[f"recov274_{msuf}"]
        for sl, fv in [("NearCensus_All2865_UnresAt_0pct", -1.0), ("NearCensus_All2865_UnresAt_50pct", -0.5), ("NearCensus_All2865_UnresAt_100pct", 0.0)]:
            comb = pd.concat([base_tr.assign(_r=base_tr["base_hfq_tr"]),
                              del_df.assign(_r=am(del_df["recov475_tr"], m4, fv)),
                              excl_df.assign(_r=am(excl_df["recov274_tr"], m2, fv))])
            rows.extend(summ("C_Expanded_NearCensus_2865", sl, comb, "_r", conv))
            if sl == "NearCensus_All2865_UnresAt_0pct":
                # Glencore LSE continuous Nov 2026 & HK-tranche HK$2.08B scope checks
                if gl_lse is not None:
                    c_lse = comb.copy()
                    c_lse.loc[(c_lse["stock_code"]=="0805.HK") & (c_lse["ld_str"]=="2011-05-25"), "_r"] = gl_lse[1]
                    rows.extend(summ("D_Glencore_LSE_Nov2026", sl, c_lse, "_r", conv))
                    c_hk2 = c_lse.copy()
                    c_hk2.loc[(c_hk2["stock_code"]=="0805.HK") & (c_hk2["ld_str"]=="2011-05-25"), "proc_bn"] = 2.08
                    rows.extend(summ("E_Glencore_LSE_HKTranche_2p08B", sl, c_hk2, "_r", conv))
    reinv = pd.DataFrame(rows)
    reinv.to_csv(DEL_DIR / "table8_3_scope_and_reinv_revised.csv", index=False)
    print("\n=== REVISED TABLE 8.3 SENSITIVITY (All Deals) ===")
    print(reinv[reinv["Group"] == "All"][["Reinvestment_Convention","Panel","Scenario","N","Proceeds_HKD_Bn","IPO_Gain_HKD_Bn","WR_vs_HSI_Price","WR_vs_HSI_TR"]].to_string(index=False))

    tot_p = float(d["proc_bn"].sum())
    cov = []
    def add_c(t, s_df, n_val=None, p_val=None, note=""):
        nn = len(s_df) if n_val is None else n_val
        pp = float(s_df["proceeds_hkd_bn"].sum()) if p_val is None else p_val
        cov.append({"Evidence_Tier": t, "N": nn, "Proceeds_HKD_Bn": round(pp, 2),
                    "Share_of_Census_Proceeds_Pct": round(pp / tot_p * 100.0, 2), "Note": note})
    add_c("1a_Base_Active_Complete_HFQ_DivChain", base_tr, len(base_tr), float(base_tr["proc_bn"].sum()), "Continuous quotes with dividend-reinvested HFQ return")
    add_c("1b_Recov_StillListed_With_DivChain", r475[(r475["exit_category"].isin(["Still_Listed_Active_Quote","Still_Listed_Suspended_Quote"])) & (r475["recovered_total_ret_pct"] > r475["recovered_price_only_ret_pct"])], note="475 still-listed quotes with observed dividend uplift")
    add_c("1c_Recov_StillListed_TR_Eq_PR", pd.concat([r475[(r475["exit_category"].isin(["Still_Listed_Active_Quote","Still_Listed_Suspended_Quote"])) & (r475["recovered_total_ret_pct"] == r475["recovered_price_only_ret_pct"])], r274[r274["audit_status"].isin(["Resolved_Active_Same_Entity","Resolved_Ch9A_Transfer_Active","Resolved_Clean_Tencent_Active","Resolved_False_Flag_or_SplitVerified"])]]), note="Active/transfer/false-flag continuous series without dividend uplift")
    add_c("1d_CashMerger_With_PreExit_DivChain", r475[(r475["exit_category"].isin(["Cash_Privatization_Scheme_Offer","Share_Exchange_Merger"])) & (r475["recovered_total_ret_pct"] > r475["recovered_price_only_ret_pct"])], note="Buyout/merger + observed pre-delisting dividend chain")
    add_c("2_CashMerger_ExitConsideration_Only_TR_Eq_PR", pd.concat([r475[(r475["exit_category"].isin(["Cash_Privatization_Scheme_Offer","Share_Exchange_Merger","GEM_to_MB_Transfer_Cash_Exit"])) & (r475["recovered_total_ret_pct"] == r475["recovered_price_only_ret_pct"])], r274[r274["audit_status"].isin(["Resolved_Delisted_Cash_Privatization","Resolved_Share_Exchange_Merger","Resolved_Ch9A_Transfer_Cash_Exit"])]]), note="Verified exit consideration lacking interim dividend chain (TR=PR)")
    add_c("3_Compulsory_Rule601A_ZeroRecovery", pd.concat([r475[r475["exit_category"]=="Compulsory_Cancellation_Liquidation"], r274[r274["audit_status"]=="Resolved_Delisted_Compulsory_0pct"]]), note="Compulsory listing cancellations assigned 0% recovery")
    add_c("4_Voluntary_DualListed_Withdrawals", pd.concat([r475[r475["exit_category"]=="Voluntary_Withdrawal_DualListed"], r274[r274["audit_status"]=="Resolved_Voluntary_Withdrawal_DualListed"]]), note="0805 Glencore (HK$77.75B global vs HK$2.08B HK), 6488 SBI, 6090 Centurion")
    add_c("5_Unresolved_Scenario_Bounded", pd.concat([r475[r475["recovered_total_ret_pct"].isna()], r274[r274["recovered_total_ret_pct"].isna()]]), note="Residual deals assigned 0%/50%/100% recovery bounds")
    cdf = pd.DataFrame(cov)
    cdf.to_csv(DEL_DIR / "table8_3_coverage_decomposition.csv", index=False)
    print("\n=== COVERAGE EVIDENCE DECOMPOSITION ===")
    print(cdf.to_string(index=False))

if __name__ == "__main__":
    run_all()
