#!/usr/bin/env python3
"""Sync fixed HKEX dates, market metrics, HSI windows, and venue columns across panels."""
from __future__ import annotations
import datetime as dt
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "analysis"))
sys.path.insert(0, str(REPO / "pipeline" / "prospectus_pipeline" / "src"))

import overview_1994_2026_builder as ob  # noqa: E402
from build_longrun_benchmarks_and_factors import HSI_DIV_YIELD_PA  # noqa: E402

OV = REPO / "analysis" / "out" / "overview_1994_2026"
EXT = REPO / "analysis" / "out" / "overview_extensions"
HSI_JSON = OV / "market_cache" / "hkHSI_1994_2026.json"
VENUE_CSV = OV / "mb_first_listing_venue_audit_2866.csv"

VENUE_COLS = [
    "is_prc_h_share", "onshore_code", "onshore_exchange", "onshore_list_date",
    "overseas_ticker", "overseas_venue", "overseas_list_date", "prior_otc_venue",
    "first_listing_venue", "first_trading_date", "existing_venues_at_hk_offer",
    "is_prior_listed_anywhere", "is_first_time_ipo", "prior_listing_status",
    "is_ah_verified", "is_ah_prior_at_hk_offer", "is_ah_simultaneous",
]

DATE_PROSPECTUS_FIXES = {
    ("0768.HK", "2000-04-01"): "2000-01-04",
    ("0692.HK", "2000-06-01"): "2000-01-06",
    ("0866.HK", "2000-06-03"): "2000-03-06",
    ("0399.HK", "2000-11-08"): "2000-08-11",
    ("0386.HK", "2000-09-10"): "2000-10-09",
    ("0682.HK", "2000-05-12"): "2000-12-05",
    ("0274.HK", "2000-05-12"): "2000-12-05",
    ("0361.HK", "2000-11-12"): "2000-12-11",
    ("6866.HK", "2015-12-30"): "2014-12-30",
    ("6837.HK", "2011-12-05"): "2012-04-17",
    ("3669.HK", "2012-05-18"): "2012-06-29",
    ("1699.HK", "2012-02-29"): "2012-06-28",
    ("1339.HK", "2012-11-26"): "2012-11-28",
    ("1680.HK", "2013-06-17"): "2013-06-26",
    ("1771.HK", "2014-02-28"): "2014-04-30",
    ("1321.HK", "2014-06-17"): "2014-06-30",
    ("1253.HK", "2014-06-30"): "2014-07-14",
    ("1790.HK", "2018-10-31"): "2018-11-14",
    ("1743.HK", "2018-06-28"): "2018-12-19",
    ("1821.HK", "2019-06-06"): "2019-10-22",
    ("1691.HK", "2019-10-22"): "2019-12-09",
}

DATE_LISTING_FIXES = {
    ("0694.HK", "2000-01-02"): "2000-02-01",
    ("0702.HK", "2000-09-02"): "2000-02-09",
    ("0997.HK", "2000-10-03"): "2000-03-10",
    ("0857.HK", "2000-07-04"): "2000-04-07",
    ("0751.HK", "2000-07-04"): "2000-04-07",
    ("0927.HK", "2000-11-04"): "2000-04-11",
    ("0599.HK", "2000-12-04"): "2000-04-12",
    ("0724.HK", "2000-03-07"): "2000-07-03",
    ("0111.HK", "2000-01-08"): "2000-08-01",
    ("0007.HK", "2000-08-09"): "2000-09-08",
    ("0015.HK", "2000-08-09"): "2000-09-08",
    ("0066.HK", "2000-05-10"): "2000-10-05",
    ("2348.HK", "2003-11-07"): "2003-07-11",
}

def load_hsi() -> pd.Series:
    raw = json.loads(HSI_JSON.read_text(encoding="utf-8"))
    s = pd.Series({pd.Timestamp(k): float(v) for k, v in raw.items()}).sort_index()
    return s


def hsi_tr_1y(hsi: pd.Series, ld_ts: pd.Timestamp) -> float:
    p1 = hsi[hsi.index <= ld_ts].iloc[-1]
    p2 = hsi[hsi.index <= ld_ts + pd.Timedelta(days=365)].iloc[-1]
    px_r = p2 / p1 - 1.0
    y1, y2 = ld_ts.year, (ld_ts + pd.Timedelta(days=365)).year
    div_sum = 0.0
    for d in pd.date_range(ld_ts, ld_ts + pd.Timedelta(days=365), freq="ME"):
        div_sum += HSI_DIV_YIELD_PA.get(d.year, 3.5) / 100.0 / 12.0
    return (1.0 + px_r) * (1.0 + div_sum) - 1.0


def recompute_listing_metrics(sc: str, ld_s: str, pd_s: str, p0: float, funds: float, hsi: pd.Series) -> dict:
    ld_dt = dt.date.fromisoformat(ld_s)
    pd_dt = dt.date.fromisoformat(pd_s) if pd_s else None
    bars = ob.fetch_issuer_window(sc, ld_dt)
    hsi_map = {ts.strftime("%Y-%m-%d"): float(val) for ts, val in hsi.items()}
    one = pd.DataFrame([{
        "stock_code": sc, "listing_date": ld_dt, "offer_price_hkd": p0,
        "funds_raised_total_hkd": funds,
    }])
    mkt_df = ob.compute_market_metrics(one, hsi_map) if bars else pd.DataFrame()
    mkt = mkt_df.iloc[0].to_dict() if len(mkt_df) else {}
    ld_ts = pd.Timestamp(ld_s)
    sub_d1 = hsi[hsi.index <= ld_ts]
    hsi_d1 = float(sub_d1.iloc[-1])
    res = {"listing_date": ld_s, "prospectus_date": pd_s, "hsi_close_d1": hsi_d1,
           "bars_count": len(bars)}
    if pd.notna(mkt.get("ir_close")):
        res["ir_close_pct"] = float(mkt["ir_close"]) * 100.0
        res["hkex_ir_close_pct"] = res["ir_close_pct"]
        res["ir_close"] = float(mkt["ir_close"])
        for k in ("d1_open","d1_close","d1_volume","d1_turnover_hkd","first_bar_date","first_bar_gap_days","money_left_on_table_hkd_m"):
            if pd.notna(mkt.get(k)):
                res[k] = mkt[k]
    if pd.notna(mkt.get("ir_open")):
        res["ir_open_pct"] = float(mkt["ir_open"]) * 100.0
        res["hkex_ir_open_pct"] = res["ir_open_pct"]
        res["ir_open"] = float(mkt["ir_open"])
        if "ir_close_pct" in res:
            res["ir_intraday_pct"] = ((1 + res["ir_close_pct"]/100)/(1 + res["ir_open_pct"]/100) - 1) * 100.0
    for h_lbl, d_off, t_idx in [("1w", 7, 5), ("1m", 30, 21), ("3m", 91, 63), ("6m", 182, 126), ("1y", 365, 252)]:
        h_ret = hsi[hsi.index <= ld_ts + pd.Timedelta(days=d_off)].iloc[-1] / hsi_d1 - 1.0
        res[f"hsi_ret_{h_lbl}"] = float(h_ret)
        if bars and p0 > 0 and len(bars) > t_idx and bars[0][2] > 0:
            c_t = float(bars[t_idx][2])
            bhr = (c_t / float(bars[0][2]) - 1.0) * 100.0
            res[f"bhr_{h_lbl}"] = bhr / 100.0
            res[f"bhar_{h_lbl}"] = bhr / 100.0 - float(h_ret)
            res[f"wr_{h_lbl}"] = (1.0 + bhr/100.0) / (1.0 + float(h_ret))
            res[f"after_bhr_{h_lbl}_pct"] = bhr
            res[f"after_bhar_{h_lbl}_pct"] = bhr - float(h_ret) * 100.0
            res[f"after_wr_{h_lbl}"] = res[f"wr_{h_lbl}"]
            if h_lbl == "1y":
                res["offer_to_1y_pct"] = (c_t / p0 - 1.0) * 100.0
                res["after_bhar_1y_hsi_tr_pct"] = bhr - hsi_tr_1y(hsi, ld_ts) * 100.0
    if pd_dt:
        p_t = hsi[hsi.index <= pd.Timestamp(pd_s)].iloc[-1]
        p_pre = hsi[hsi.index < ld_ts].iloc[-1]
        res["hsi_ret_sub_window_pct"] = float((p_pre / p_t - 1.0) * 100.0)
        pos = hsi.index.searchsorted(pd.Timestamp(pd_s), side="right") - 1
        res["hsi_ret_pre30td_pct"] = float((p_t / hsi.iloc[max(0, pos - 30)] - 1.0) * 100.0)
    return res

def main() -> None:
    hsi = load_hsi()
    ven = pd.read_csv(VENUE_CSV, dtype=str)
    for bcol in ["is_prc_h_share", "is_prior_listed_anywhere", "is_first_time_ipo",
                 "is_ah_verified", "is_ah_prior_at_hk_offer", "is_ah_simultaneous"]:
        ven[bcol] = ven[bcol].str.lower() == "true"

    # Recompute metrics once for every affected row
    master_p = OV / "hkipo_33y_master_panel_1994_2026_tier1_complete.csv"
    m_df = pd.read_csv(master_p, low_memory=False)
    updates: dict[tuple[str, str], dict] = {}
    for idx, r in m_df.iterrows():
        sc = str(r["stock_code"]).strip()
        ld_old = str(r["listing_date"]).strip()[:10]
        pd_old = str(r["prospectus_date"]).strip()[:10] if pd.notna(r["prospectus_date"]) else ""
        ld_new = DATE_LISTING_FIXES.get((sc, ld_old), ld_old)
        pd_new = DATE_PROSPECTUS_FIXES.get((sc, pd_old), pd_old)
        if ld_new != ld_old or pd_new != pd_old:
            p0 = float(r["offer_price_hkd"]) if pd.notna(r.get("offer_price_hkd")) else np.nan
            funds = float(r["funds_raised_total_hkd"]) if pd.notna(r.get("funds_raised_total_hkd")) else np.nan
            if ld_new != ld_old:
                upd = recompute_listing_metrics(sc, ld_new, pd_new, p0, funds, hsi)
            else:
                upd = {"prospectus_date": pd_new}
                if pd_new:
                    p_t = hsi[hsi.index <= pd.Timestamp(pd_new)].iloc[-1]
                    p_pre = hsi[hsi.index < pd.Timestamp(ld_new)].iloc[-1]
                    upd["hsi_ret_sub_window_pct"] = (p_pre / p_t - 1.0) * 100.0
                    pos = hsi.index.searchsorted(pd.Timestamp(pd_new), side="right") - 1
                    upd["hsi_ret_pre30td_pct"] = (p_t / hsi.iloc[max(0, pos - 30)] - 1.0) * 100.0
            updates[(sc, ld_old)] = upd
            print(f"Updated {sc} {ld_old}->{ld_new} / p={pd_old}->{pd_new}: IR={upd.get('ir_close_pct', 'kept')}")

    # Patch hkex_all_candidates directly from builder (date fixes already in sample_builder/builder)
    all_c = ob.build_all_nlr_candidates()
    all_c.to_csv(OV / "hkex_all_candidates_1994_2026.csv", index=False)

    # Patch each panel losslessly
    targets = [
        OV / "hkex_ordinary_ipos_market_1994_2026.csv",
        OV / "clean_33y_hkipo_panel_1994_2026.csv",
        OV / "clean_33y_hkipo_panel_1994_2026_enriched.csv",
        OV / "hkipo_33y_master_panel_1994_2026_tier1_complete.csv",
        EXT / "clean_33y_macro_144a_hibor_panel.csv",
    ]
    for path in targets:
        df = pd.read_csv(path, low_memory=False)
        for i, r in df.iterrows():
            key = (str(r["stock_code"]).strip(), str(r["listing_date"]).strip()[:10])
            if key in updates:
                for col, val in updates[key].items():
                    if col in df.columns:
                        df.at[i, col] = val
                if "prospectus_to_listing_days" in df.columns and pd.notna(df.at[i, "prospectus_date"]):
                    df.at[i, "prospectus_to_listing_days"] = (
                        pd.Timestamp(df.at[i, "listing_date"]) - pd.Timestamp(df.at[i, "prospectus_date"])
                    ).days
        # Merge verified venue columns cleanly (drop old copy first)
        drop_c = [c for c in VENUE_COLS if c in df.columns]
        if drop_c:
            df = df.drop(columns=drop_c)
        df["_ld_key"] = df["listing_date"].astype(str).str[:10]
        df = df.merge(
            ven[["stock_code", "listing_date_hk"] + VENUE_COLS],
            left_on=["stock_code", "_ld_key"],
            right_on=["stock_code", "listing_date_hk"],
            how="left",
        ).drop(columns=["_ld_key", "listing_date_hk"])
        df.to_csv(path, index=False)
        print(f"Synced {path.name}: {len(df)} rows, nonnull venue={df['first_listing_venue'].notna().sum()}")


if __name__ == "__main__":
    main()
