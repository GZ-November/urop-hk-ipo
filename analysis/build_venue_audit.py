#!/usr/bin/env python3
"""Build authoritative first-listing-venue audit across all 2,866 HKEX ordinary IPOs."""
from __future__ import annotations
import re
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "analysis" / "out" / "overview_1994_2026"
MASTER = OUT / "hkipo_33y_master_panel_1994_2026_tier1_complete.csv"
EM_REG = OUT / "tmp_em_ah_registry.csv"

# Keyed by (stock_code, listing_date_hk) to avoid recycled-ticker collisions:
# (venue, first_trading_date, ticker, is_simultaneous)
OVERSEAS_MAP: dict[tuple[str, str], tuple[str, str, str, bool]] = {
    ("2888.HK", "2002-10-31"): ("LSE", "1988-07-01", "STAN.L", False),
    ("1862.HK", "2007-03-16"): ("ASX", "2002-12-03", "SGX.AX", False),
    ("0486.HK", "2010-01-27"): ("Euronext", "2010-01-27", "RUSAL", True),
    ("1878.HK", "2010-01-29"): ("TSX", "2003-12-01", "SGQ.TO", False),
    ("1021.HK", "2010-10-06"): ("SGX", "2004-02-23", "5EN.SI", False),
    ("2099.HK", "2010-12-01"): ("TSX", "2003-10-09", "CGG.TO", False),
    ("1085.HK", "2010-12-23"): ("SGX", "2006-05-11", "I85.SI", False),
    ("6488.HK", "2011-04-14"): ("TSE", "2001-01-04", "8473.T", False),
    ("0805.HK", "2011-05-25"): ("LSE", "2011-05-19", "GLEN.L", True),
    ("1656.HK", "2017-01-12"): ("SGX", "2005-11-24", "I07.SI", False),
    ("6090.HK", "2017-12-12"): ("SGX", "2000-01-03", "OU8.SI", False),
    ("1730.HK", "2017-12-29"): ("SGX", "2015-04-13", "41O.SI", False),
    ("6160.HK", "2018-08-08"): ("NASDAQ", "2016-02-03", "ONC", False),
    ("1712.HK", "2018-11-05"): ("ASX", "1990-09-19", "DRA.AX", False),
    ("3668.HK", "2018-12-06"): ("ASX", "2012-06-28", "YAL.AX", False),
    ("9988.HK", "2019-11-26"): ("NYSE", "2014-09-19", "BABA", False),
    ("9999.HK", "2020-06-11"): ("NASDAQ", "2000-06-30", "NTES", False),
    ("9618.HK", "2020-06-18"): ("NASDAQ", "2014-05-22", "JD", False),
    ("1156.HK", "2020-07-15"): ("AIM", "2011-05-23", "CNEL.L", False),
    ("9987.HK", "2020-09-10"): ("NYSE", "2016-10-17", "YUMC", False),
    ("1179.HK", "2020-09-22"): ("NASDAQ", "2010-03-26", "HTHT", False),
    ("9688.HK", "2020-09-28"): ("NASDAQ", "2017-09-20", "ZLAB", False),
    ("9991.HK", "2020-09-29"): ("NASDAQ", "2015-05-20", "BZUN", False),
    ("2057.HK", "2020-09-29"): ("NYSE", "2016-10-27", "ZTO", False),
    ("9698.HK", "2020-11-02"): ("NASDAQ", "2016-11-02", "GDS", False),
    ("9901.HK", "2020-11-09"): ("NYSE", "2006-09-15", "EDU", False),
    ("2518.HK", "2021-03-15"): ("NYSE", "2013-12-11", "ATHM", False),
    ("9888.HK", "2021-03-23"): ("NASDAQ", "2005-08-05", "BIDU", False),
    ("9626.HK", "2021-03-29"): ("NASDAQ", "2018-03-28", "BILI", False),
    ("9961.HK", "2021-04-19"): ("NASDAQ", "2003-12-09", "TCOM", False),
    ("0013.HK", "2021-06-30"): ("AIM", "2006-05-19", "HCM", False),
    ("9868.HK", "2021-07-07"): ("NYSE", "2020-08-27", "XPEV", False),
    ("2015.HK", "2021-08-12"): ("NASDAQ", "2020-07-30", "LI", False),
    ("9898.HK", "2021-12-08"): ("NASDAQ", "2014-04-17", "WB", False),
    ("2390.HK", "2022-04-22"): ("NYSE", "2021-03-26", "ZH", False),
    ("2391.HK", "2022-07-05"): ("NYSE", "2021-03-19", "TUYA", False),
    ("6686.HK", "2022-07-13"): ("NYSE", "2010-11-10", "NOAH", False),
    ("9896.HK", "2022-07-13"): ("NYSE", "2020-10-15", "MNSO", False),
    ("3660.HK", "2022-11-29"): ("NASDAQ", "2018-12-14", "QFIN", False),
    ("2525.HK", "2025-09-16"): ("NASDAQ", "2023-02-09", "HSAI", False),
    ("2026.HK", "2025-11-06"): ("NASDAQ", "2024-11-27", "PONY", False),
    ("0800.HK", "2025-11-06"): ("NASDAQ", "2024-10-25", "WRD", False),
    ("6228.HK", "2026-06-26"): ("IDX", "2025-09-23", "EMAS.JK", False),
}

# Verified onshore B-share or legacy A-share keyed by (stock_code, listing_date_hk)
EXTRA_ONSHORE: dict[tuple[str, str], tuple[str, str, str]] = {
    ("3948.HK", "2012-07-12"): ("900948.SH", "SSE (B-Share)", "1997-08-08"),
    ("0350.HK", "1996-02-02"): ("000666.SZ", "SZSE", "1996-12-10"),
    ("6116.HK", "2014-10-09"): ("603157.SH", "SSE", "2017-09-25"),
    ("1533.HK", "2015-10-15"): ("002910.SZ", "SZSE", "2017-10-31"),
    ("1839.HK", "2019-07-11"): ("301039.SZ", "SZSE", "2021-07-08"),
    ("0719.HK", "1996-12-31"): ("000756.SZ", "SZSE", "1997-08-06"),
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


def build_audit() -> pd.DataFrame:
    df = pd.read_csv(MASTER, low_memory=False)
    reg = pd.read_csv(EM_REG, dtype=str)
    reg["hk4"] = reg["SECURITY_CODE_hk"].astype(int).map(lambda x: f"{x:04d}.HK")
    reg["suf"] = reg["SECUCODE_a"].fillna("").str.split(".").str[-1]
    reg_a = reg[reg["suf"].isin(["SH", "SZ", "BJ"]) & reg["LISTING_DATE_a"].notna()].copy()
    reg_nq = reg[reg["suf"] == "NQ"].set_index("hk4")
    reg_a = reg_a.drop_duplicates("hk4").set_index("hk4")

    out_rows = []
    for _, r in df.iterrows():
        sc = str(r["stock_code"]).strip()
        ld_raw = str(r["listing_date"]).strip()[:10]
        ld = DATE_LISTING_FIXES.get((sc, ld_raw), ld_raw)
        name = str(r.get("company_name", "") or "")
        isin = str(r.get("bbg_isin", "") or "")
        bbg_ot = str(r.get("bbg_offer_type_raw", "") or "")
        is_prc_h = bool(
            isin.startswith("CN")
            or re.search(r"\bh\s*-?\s*shares?\b", name, re.I)
            or ("HongKong H Share" in bbg_ot and not isin.startswith("KY"))
        )
        # Note 0520.HK (Xiabuxiabu) is Cayman ordinary shares mislabeled in 2014 NLR
        if sc == "0520.HK":
            is_prc_h = False

        on_code, on_exch, on_date, otc_venue = "", "", "", ""
        if sc in reg_a.index:
            ar = reg_a.loc[sc]
            hk_em_dt = str(ar.get("LISTING_DATE_hk", "") or "")[:10]
            if not hk_em_dt or abs((pd.Timestamp(hk_em_dt) - pd.Timestamp(ld)).days) <= 15:
                on_code = str(ar["SECUCODE_a"])
                on_exch = {"SH": "SSE", "SZ": "SZSE", "BJ": "BSE"}.get(ar["suf"], ar["suf"])
                on_date = str(ar["LISTING_DATE_a"])[:10]
        elif (sc, ld) in EXTRA_ONSHORE:
            on_code, on_exch, on_date = EXTRA_ONSHORE[(sc, ld)]
        if sc in reg_nq.index:
            nq_row = reg_nq.loc[sc]
            if isinstance(nq_row, pd.DataFrame):
                nq_row = nq_row.iloc[0]
            otc_venue = f"NEEQ ({nq_row['SECUCODE_a']})"

        ov_venue, ov_date, ov_ticker, ov_sim = "", "", "", False
        if (sc, ld) in OVERSEAS_MAP:
            ov_venue, ov_date, ov_ticker, ov_sim = OVERSEAS_MAP[(sc, ld)]

        candidates = []
        existing = []
        if on_date:
            diff_a = (pd.Timestamp(ld) - pd.Timestamp(on_date)).days
            if diff_a > 10:
                existing.append(on_exch)
                candidates.append((on_date, on_exch))
            elif abs(diff_a) <= 10:
                candidates.append((min(on_date, ld), f"HKEX+{on_exch} (Simultaneous)"))
            else:
                candidates.append((ld, "HKEX"))
        if ov_date:
            diff_o = (pd.Timestamp(ld) - pd.Timestamp(ov_date)).days
            if (not ov_sim) and diff_o > 10:
                existing.append(ov_venue)
                candidates.append((ov_date, ov_venue))
            elif ov_sim or abs(diff_o) <= 10:
                candidates.append((min(ov_date, ld), f"HKEX+{ov_venue} (Simultaneous)"))

        if existing:
            candidates.sort(key=lambda x: x[0])
            first_date, first_venue = candidates[0]
            prior_listed = True
            prior_status = "Prior_A_Share" if on_exch in existing else "Prior_Overseas"
        elif any("Simultaneous" in c[1] for c in candidates):
            sim_c = [c for c in candidates if "Simultaneous" in c[1]][0]
            first_date, first_venue = sim_c
            prior_listed = False
            prior_status = "Simultaneous_Dual_IPO"
        else:
            first_date, first_venue = ld, "HKEX"
            prior_listed = False
            prior_status = "FirstTime_HK_IPO"

        ah_verified = bool(on_date and not on_exch.endswith("(B-Share)"))
        ah_prior = bool(ah_verified and on_exch in existing)
        ah_sim = bool(ah_verified and abs((pd.Timestamp(ld) - pd.Timestamp(on_date)).days) <= 10)
        out_rows.append({
            "board": r["board"], "cohort_year": int(pd.Timestamp(ld).year),
            "stock_code": sc, "listing_date_hk": ld, "company_name": name,
            "is_prc_h_share": is_prc_h, "onshore_code": on_code, "onshore_exchange": on_exch,
            "onshore_list_date": on_date, "overseas_ticker": ov_ticker,
            "overseas_venue": ov_venue, "overseas_list_date": ov_date,
            "prior_otc_venue": otc_venue, "first_listing_venue": first_venue,
            "first_trading_date": first_date,
            "existing_venues_at_hk_offer": ";".join(existing),
            "is_prior_listed_anywhere": prior_listed, "is_first_time_ipo": not prior_listed,
            "prior_listing_status": prior_status, "is_ah_verified": ah_verified,
            "is_ah_prior_at_hk_offer": ah_prior, "is_ah_simultaneous": ah_sim,
        })
    res = pd.DataFrame(out_rows)
    res.to_csv(OUT / "mb_first_listing_venue_audit_2866.csv", index=False)
    mb = res[res["board"] == "Main Board"]
    print("Audit built:", len(res), "MB:", len(mb))
    print("MB prior_listing_status:\n", mb["prior_listing_status"].value_counts().to_string())
    print("MB PRC H-share H-only vs Simultaneous vs A-then-H:",
          int((mb["is_prc_h_share"] & ~mb["is_ah_verified"]).sum()),
          int(mb["is_ah_simultaneous"].sum()),
          int(mb["is_ah_prior_at_hk_offer"].sum()))
    return res


if __name__ == "__main__":
    build_audit()
