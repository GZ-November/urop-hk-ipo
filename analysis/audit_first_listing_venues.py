#!/usr/bin/env python3
"""Audit first listing venue, first trading date, and pre-existing listings at HK offer."""
from __future__ import annotations
import json, time, urllib.parse, urllib.request
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "analysis" / "out" / "overview_1994_2026"
MASTER = OUT / "hkipo_33y_master_panel_1994_2026_tier1_complete.csv"
HEADERS = {"User-Agent": "HKIPO-Research/1.0"}
EM_BASE = "https://datacenter.eastmoney.com/securities/api/data/v1/get"


def em_query(report: str, columns: str, filt: str, page_size: int = 200) -> list[dict]:
    rows, page = [], 1
    while True:
        q = urllib.parse.urlencode({
            "reportName": report, "columns": columns, "filter": filt,
            "pageSize": page_size, "pageNumber": page,
        })
        req = urllib.request.Request(f"{EM_BASE}?{q}", headers=HEADERS)
        with urllib.request.urlopen(req, timeout=12) as r:
            d = json.loads(r.read().decode("utf-8"))
        res = d.get("result") or {}
        batch = res.get("data") or []
        rows.extend(batch)
        if not batch or page >= int(res.get("pages") or 1):
            break
        page += 1
    return rows


def fetch_ah_registry(codes: list[str]) -> pd.DataFrame:
    hk_meta = []
    for i in range(0, len(codes), 40):
        chunk = codes[i:i + 40]
        flt = "(SECUCODE in (" + ",".join(f'"{c}"' for c in chunk) + "))"
        try:
            hk_meta.extend(em_query(
                "RPT_HKF10_INFO_ORGPROFILE",
                "SECUCODE,SECURITY_CODE,ORG_CODE,SECURITY_NAME_ABBR,ORG_NAME,ISIN_CODE,LISTING_DATE",
                flt,
            ))
        except Exception as e:
            print(f"HK chunk {i} err: {e}")
        time.sleep(0.05)

    hk_df = pd.DataFrame(hk_meta).drop_duplicates(subset=["SECUCODE"])
    org_codes = [str(x) for x in hk_df["ORG_CODE"].dropna().unique()] if len(hk_df) else []
    a_meta = []
    for i in range(0, len(org_codes), 40):
        chunk = org_codes[i:i + 40]
        flt = "(ORG_CODE in (" + ",".join(f'"{o}"' for o in chunk) + "))"
        try:
            a_meta.extend(em_query(
                "RPT_F10_BASIC_ORGINFO",
                "SECUCODE,SECURITY_CODE,ORG_CODE,ORG_NAME,ORG_NAME_EN,STR_CODEA,STR_CODEH,LISTING_DATE",
                flt,
            ))
        except Exception as e:
            print(f"A chunk {i} err: {e}")
        time.sleep(0.05)

    a_df = pd.DataFrame(a_meta).drop_duplicates(subset=["ORG_CODE"]) if a_meta else pd.DataFrame()
    if len(hk_df) and len(a_df):
        merged = hk_df.merge(a_df, on="ORG_CODE", how="left", suffixes=("_hk", "_a"))
    else:
        merged = hk_df
    return merged


def main() -> None:
    df = pd.read_csv(MASTER, low_memory=False)
    h_mask = (
        df["is_ah"].fillna(False).astype(bool)
        | df["bbg_isin"].fillna("").str.startswith("CN")
        | df["company_name"].fillna("").str.contains(r"h\s*-?\s*shares?", case=False, regex=True)
        | df["bbg_offer_type_raw"].fillna("").str.contains("H Share", case=False)
    )
    h_codes = []
    for c in df.loc[h_mask, "stock_code"].dropna().unique():
        num = int(str(c).split(".")[0])
        h_codes.append(f"{num:05d}.HK")
    print(f"Querying {len(h_codes)} HK codes in Eastmoney F10...")
    reg = fetch_ah_registry(sorted(set(h_codes)))
    reg.to_csv(OUT / "tmp_em_ah_registry.csv", index=False)
    print(f"Saved {len(reg)} HK profiles, A-share matches: {reg['LISTING_DATE_a'].notna().sum() if 'LISTING_DATE_a' in reg else 0}")


if __name__ == "__main__":
    main()
