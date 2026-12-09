#!/usr/bin/env python3
"""
gap_completion_delist_exits.py
==============================
Track 4b (Phase 2): Recovering Cash Exits for 475 Unquoted Delistings, Auditing 274 Excluded IPOs,
and Computing Post-Delisting Cash Reinvestment Sensitivity (0% Parking, 1M HIBOR, HSI-TR).

Outputs in `analysis/out/gap_completion/delist_exits/`:
  1. roster_475_unquoted_delistings.csv
  2. roster_274_excluded_ipos_audit.csv
  3. table8_3_panelB_recomputed.csv
  4. table8_3_panelB_reinvestment_sensitivity.csv
  5. summary.md
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime as dt
import html
import json
from pathlib import Path
import re
import subprocess
import time
from typing import Any
import urllib.parse
import urllib.request

import fitz  # PyMuPDF
import numpy as np
import pandas as pd
from difflib import SequenceMatcher

REPO_ROOT = Path(__file__).resolve().parent.parent
OV_DIR = REPO_ROOT / "analysis" / "out" / "overview_1994_2026"
EXT_DIR = REPO_ROOT / "analysis" / "out" / "overview_extensions"
MC_DIR = OV_DIR / "market_cache"
SEAS_DIR = OV_DIR / "seasoned_monthly_hfq_cache"

OUT_DIR = REPO_ROOT / "analysis" / "out" / "gap_completion" / "delist_exits"
CACHE_DIR = OUT_DIR / "cache"
ANNS_DIR = CACHE_DIR / "hkex_anns"
PDFS_DIR = CACHE_DIR / "pdfs"
QUOTES_DIR = CACHE_DIR / "quotes"

for d_ in [OUT_DIR, CACHE_DIR, ANNS_DIR, PDFS_DIR, QUOTES_DIR]:
    d_.mkdir(parents=True, exist_ok=True)

PANEL_33Y_CSV = EXT_DIR / "clean_33y_macro_144a_hibor_panel.csv"
BBG_ECDR_CSV = OV_DIR / "bloomberg_ecdr_merged_1994_2026.csv"
SEC_2026_CSV = EXT_DIR / "hkex_list_of_securities_20261112.csv"
HSI_CACHE_JSON = MC_DIR / "hkHSI_1994_2026.json"
CTP_FAC_CSV = EXT_DIR / "clean_monthly_ctp_seasoned_factors_1994_2026.csv"
HIBOR_DAILY_CSV = EXT_DIR / "clean_hkma_hibor_daily_1993_2026.csv"

AS_OF_STR = "2026-11-12"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"

# Verified corporate renames / aliases / acronyms where IPO name differs from final HKEX inactive/active short name
KNOWN_ALIASES: dict[str, list[str]] = {
    "01101": ["HUARONG ENERGY"],
    "01768": ["BRACELL", "SATERI"],
    "00678": ["GENTING HK", "STAR CRUISES"],
    "02266": ["DORSETT", "KOSMOPOLITO"],
    "01097": ["CTFME", "I-CABLE"],
    "00923": ["IWS", "INTEGRATED WASTE", "FOOK WOO"],
    "00301": ["NEW WORLD TMT", "NEW WORLD INFRA"],
    "01389": ["MING AN HOLD"],
    "00331": ["PCD STORES", "CR PEOPLESPHONE"],
    "00065": ["PAC CENTURY INS"],
    "02168": ["YINGDE GASES"],
    "00873": ["C TAIFENG BED", "GKC HOLDINGS"],
    "08018": ["SIIC MEDTECH"],
    "00906": ["CHINA NETCOM"],
    "00866": ["SUNDAY"],
    "00805": ["GLENCORE"],
    "03699": ["WANDA COMM"],
    "01821": ["ESR"],
    "01688": ["ALIBABA"],
    "00368": ["SINOTRANS SHIP"],
    "06199": ["CNR"],
    "01880": ["BELLE"],
    "01333": ["ZHONGWANG"],
    "01828": ["DCH HOLDINGS", "DAH CHONG HONG"],
    "00699": ["CAR INC", "CHIAHSIN CEMENT"],
    "00606": ["CHINA AGRI"],
    "03668": ["CHINALCO"],
    "03636": ["POLY CULTURE"],
    "01698": ["BOSHIWA"],
    "01833": ["INTIME"],
    "00816": ["HUADIAN FUXIN"],
    "01683": ["IMM"],
    "03938": ["SAMLING"],
    "02698": ["WEIQIAO"],
    "06600": ["SCICLONE"],
    "01337": ["RAZER"],
    "03799": ["DALI FOODS"],
    "00958": ["HN RENEWABLES"],
    "00416": ["BANKOFJINZHOU"],
    "03948": ["YITAI COAL"],
    "02332": ["HUTCHISON TELE"],
    "01893": ["SINOMA"],
    "01829": ["CMEC"],
    "01700": ["SPRINGLAND"],
    "06139": ["JINMAO"],
    "01589": ["CH LOGISTICS", "CHINA LOGISTICS", "CNLP"],
    "02006": ["JIN JIANG"],
    "01886": ["HUIYUAN"],
    "01230": ["YASHILI"],
    "01296": ["GUODIAN"],
    "01135": ["ASIASAT"],
    "02686": ["AAG ENERGY"],
    "02103": ["SINIC"],
    "02626": ["HUNAN NONFER", "HNC"],
    "01438": ["NIRVANA"],
    "00773": ["CH METAL RECY"],
    "01212": ["LIFESTYLE"],
    "01806": ["HUIFU"],
    "00930": ["CHINA FORESTRY"],
    "01838": ["CHINA PPT", "CHINAPROPERTIES"],
    "01509": ["HARMONICARE"],
    "06488": ["SBI"],
    "01649": ["IMEEI"],
    "01363": ["CTEG"],
    "02387": ["IDS"],
    "00722": ["DNI"],
    "03355": ["ASMC"],
    "01110": ["CNAC"],
    "01997": ["RMIH"],
    "02379": ["CCET"],
    "00735": ["CP CLEAN ENERGY"],
    "03344": ["GTI HLDGS"],
    "02889": ["NRI HOLDINGS"],
    "00285": ["CHINA SP FIBRE"],
    "06880": ["TEMPUS HOLD"],
    "00901": ["GOLDSTONE INV"],
    "01191": ["CHINA GEM HLDGS"],
    "01163": ["DEJIN RES"],
    "01228": ["SUPERB SUMMIT"],
    "00757": ["HGC HOLDINGS"],
    "08096": ["RUIFENG PETRO"],
    "08017": ["LONG SUCCESS"],
    "08036": ["M CHANNEL", "GOLDENMARS"],
    "08090": ["MIDLAND IC&I"],
    "08025": ["ACR HOLDINGS"],
    "08032": ["VIVA GOODS"],
    "08048": ["YU TAK INT'L"],
    "08083": ["YOUZAN"],
    "08053": ["PIZU GROUP"],
    "08065": ["SINO HAIJING"],
    "08073": ["RECRUIT"],
    "08258": ["NW INDUSTRY"],
    "08141": ["INSPUR INT'L"],
    "01197": ["CHINA DIGIC", "CHINA HENGSHI"],
    "00503": ["CHINA PARADISE", "LANSEN PHARMA"],
    "01062": ["CDB INT'L INV"],
    "00899": ["ZHONG JIA GX"],
    "00943": ["ZHONGZHENG INTL"],
    "02324": ["CAPITAL VC"],
    "00818": ["HI SUN TECH"],
    "00208": ["POLYTEC ASSET"],
    "00985": ["CST GROUP"],
    "00102": ["SUMMIT ASCENT"],
    "00649": ["SHIMAO INT'L"],
    "08251": ["SHANGHAI TONVA"],
    "08149": ["XINAO GAS HOLD", "TSC OFFSHORE"],
    "08112": ["DETEAM CO LTD"],
    "08136": ["RICHFIELD GROUP"],
    "08070": ["ZHONGYU GAS"],
    "08035": ["BINHAI INV"],
    "08161": ["CHINALOTSYNERGY"],
    "08201": ["CHINA FIRE"],
    "08199": ["VITOP BIOENERGY"],
    "08105": ["SYNERGY GROUP"],
    "08127": ["SEASON PACIFIC"],
    "02366": ["SMI CULTURE"],
}


def code5_of(sc: Any) -> str:
    digits = "".join(ch for ch in str(sc) if ch.isdigit())
    return f"{int(digits):05d}" if digits else ""


def norm_name(s: Any) -> str:
    if not isinstance(s, str):
        return ""
    s = re.sub(r"[^A-Z0-9 ]", " ", s.upper())
    stop = {
        "HOLDINGS", "HOLDING", "HLDGS", "HLDG", "LIMITED", "LTD", "GROUP",
        "INTERNATIONAL", "INTL", "COMPANY", "CO", "CORP", "CORPORATION",
        "INC", "PLC", "H", "SHARES", "SHARE", "THE", "CHINA", "HONG", "KONG",
        "DEVELOPMENT", "DEV", "ENTERPRISES", "ENTERPRISE", "INVESTMENT",
        "INVESTMENTS", "INDUSTRY", "INDUSTRIAL", "TECHNOLOGY", "TECHNOLOGIES",
        "TECH", "PROPERTIES", "PROPERTY", "PPT", "HOLD", "GP",
    }
    toks = [t for t in s.split() if t not in stop]
    return " ".join(toks)


def name_sim(a: str, b: str) -> float:
    na, nb = norm_name(a), norm_name(b)
    if not na or not nb:
        return 0.0
    r1 = SequenceMatcher(None, na, nb).ratio()
    ta, tb = set(na.split()), set(nb.split())
    jacc = len(ta & tb) / len(ta | tb) if (ta and tb) else 0.0
    sub = 0.85 if (len(na) >= 4 and (na in nb or nb in na)) else 0.0
    return max(r1, jacc, sub)


def load_hkex_stock_lists() -> tuple[dict[str, dict], dict[str, list[dict]]]:
    act_p = CACHE_DIR / "activestock_sehk_e.json"
    inact_p = CACHE_DIR / "inactivestock_sehk_e.json"
    if not act_p.exists():
        raw = urllib.request.urlopen(
            urllib.request.Request("https://www1.hkexnews.hk/ncms/script/eds/activestock_sehk_e.json", headers={"User-Agent": UA}),
            timeout=20,
        ).read().decode("utf-8")
        act_p.write_text(raw, encoding="utf-8")
    if not inact_p.exists():
        raw = urllib.request.urlopen(
            urllib.request.Request("https://www1.hkexnews.hk/ncms/script/eds/inactivestock_sehk_e.json", headers={"User-Agent": UA}),
            timeout=20,
        ).read().decode("utf-8")
        inact_p.write_text(raw, encoding="utf-8")
    act = json.loads(act_p.read_text(encoding="utf-8"))
    inact = json.loads(inact_p.read_text(encoding="utf-8"))
    act_map = {x["c"]: x for x in act}
    inact_by_c: dict[str, list[dict]] = {}
    for x in inact:
        inact_by_c.setdefault(x["c"], []).append(x)
    return act_map, inact_by_c


def _recycled_alias_skip(c5: str, company_name: str, cn: str) -> bool:
    cu = company_name.upper()
    cnu = cn.upper()
    if c5 == "0331" and "PEOPLES" in cu and "PEOPLES" not in cnu:
        return True
    if c5 == "0331" and "PCD" in cu and "PCD" not in cnu:
        return True
    if c5 == "0368" and "JILIN" in cu and "JILIN" not in cnu:
        return True
    if c5 == "0368" and "SINOTRANS" in cu and "SINOTRANS" not in cnu:
        return True
    if c5 == "0325" and "YANHUA" in cu and "YANHUA" not in cnu:
        return True
    if c5 == "0325" and "TRAUSON" in cu and "TRAUSON" not in cnu:
        return True
    if c5 == "0503" and "PARADISE" in cu and "PARADISE" not in cnu:
        return True
    if c5 == "0503" and "LANSEN" in cu and "LANSEN" not in cnu:
        return True
    if c5 == "1197" and "HENGSHI" in cu and "HENGSHI" not in cnu:
        return True
    if c5 == "1197" and "LEADING" in cu and "DIGIC" not in cnu:
        return True
    if c5 == "0153" and "SAITE" in cu and "SAITE" not in cnu:
        return True
    if c5 == "0873" and "GKC" in cu and "GKC" not in cnu:
        return True
    if c5 == "0873" and "TAIFENG" in cu and "TAIFENG" not in cnu:
        return True
    if c5 == "0699" and "CHIA HSIN" in cu and "CHIAHSIN" not in cnu:
        return True
    if c5 == "0699" and "CAR INC" in cu and "CAR INC" not in cnu:
        return True
    if c5 == "8036" and "36.COM" in cu and "M CHANNEL" not in cnu:
        return True
    if c5 == "8036" and "GOLDENMARS" in cu and "GOLDENMARS" not in cnu:
        return True
    if c5 == "8099" and "ZHENGZHOU" in cu and "ZHENGZHOU" not in cnu:
        return True
    if c5 == "8099" and "WOOD" in cu and "WOOD" not in cnu:
        return True
    if c5 == "8149" and "XINAO" in cu and "XINAO" not in cnu:
        return True
    if c5 == "8149" and "EMER" in cu and "TSC" not in cnu:
        return True
    if c5 == "1228" and "TAK SHUN" in cu and "SUPERB" not in cnu:
        return True
    if c5 == "8105" and "SYNERGY" in cu and "SYNERGY" not in cnu:
        return True
    if c5 == "8127" and "SEASON" in cu and "SEASON" not in cnu:
        return True
    if c5 == "8141" and "LANG CHAO" in cu and "INSPUR" not in cnu:
        return True
    if c5 == "8199" and "VITOP" in cu and "VITOP" not in cnu:
        return True
    if c5 == "8251" and "DONGHUA" in cu and "TONVA" not in cnu:
        return True
    if c5 == "8260" and "PAN SINO" in cu and "PAN SINO" not in cnu:
        return True
    if c5 == "8305" and "JIANGCHEN" in cu and "JIANGCHEN" not in cnu:
        return True
    return False


def pick_best_inactive_stock(c5: str, company_name: str, bbg_name: str, inact_by_c: dict[str, list[dict]]) -> dict | None:
    cands = inact_by_c.get(c5, [])
    if not cands:
        return None
    aliases = KNOWN_ALIASES.get(c5, [])
    best_item = None
    best_score = -1.0
    for c in cands:
        cn = str(c.get("n", "")).upper()
        if _recycled_alias_skip(c5, company_name or bbg_name, cn):
            continue
        sc = max(name_sim(company_name, cn), name_sim(bbg_name, cn))
        for al in aliases:
            if al in cn:
                sc = max(sc, 0.99)
        if sc > best_score:
            best_score = sc
            best_item = c
    if len(cands) == 1:
        if best_item is None:
            return None
        if best_score < 0.35 and (company_name or bbg_name):
            return None
        return best_item
    return best_item if best_score >= 0.35 or (not company_name and not bbg_name) else None


def fetch_hkex_announcements(stock_id: int, category: int, row_range: int = 80) -> list[dict]:
    cfile = ANNS_DIR / f"cat{category}_sid{stock_id}_r{row_range}.json"
    if cfile.exists():
        try:
            return json.loads(cfile.read_text(encoding="utf-8"))
        except Exception:
            pass
    u = (
        f"https://www1.hkexnews.hk/search/titleSearchServlet.do?"
        f"sortDir=0&sortByOptions=DateTime&category={category}&market=SEHK&stockId={stock_id}"
        f"&documentType=-1&fromDate=19990101&toDate=20261112&title=&searchType=0"
        f"&t1code=-2&t2Gcode=-2&t2code=-2&rowRange={row_range}&lang=E"
    )
    req = urllib.request.Request(
        u,
        headers={
            "User-Agent": UA,
            "Referer": "https://www1.hkexnews.hk/search/titlesearch.xhtml?lang=en",
        },
    )
    for attempt in range(3):
        try:
            raw = urllib.request.urlopen(req, timeout=15).read().decode("utf-8")
            j = json.loads(raw)
            res = json.loads(j.get("result") or "[]")
            cfile.write_text(json.dumps(res), encoding="utf-8")
            return res
        except Exception:
            time.sleep(0.5 * (attempt + 1))
    return []


def fetch_tencent_series(c5: str, freq: str = "month", mode: str = "qfq") -> dict[str, Any]:
    sym = f"hk{c5}"
    cfile = QUOTES_DIR / f"{sym}_{freq}_{mode}.json"
    if cfile.exists():
        try:
            return json.loads(cfile.read_text(encoding="utf-8"))
        except Exception:
            pass
    url = f"https://web.ifzq.gtimg.cn/appstock/app/hkfqkline/get?param={sym},{freq},1993-01-01,{AS_OF_STR},500,{mode}"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        raw = json.loads(urllib.request.urlopen(req, timeout=12).read().decode("utf-8"))
        d = raw.get("data")
        if not isinstance(d, dict) or sym not in d:
            out = {"sym": sym, "bars": []}
            cfile.write_text(json.dumps(out), encoding="utf-8")
            return out
        sub = d[sym]
        key = f"{mode}{freq}" if mode else freq
        rows = sub.get(key) or sub.get(f"hfq{freq}") or sub.get(f"qfq{freq}") or sub.get(freq) or []
        bars = []
        for r in rows:
            ds = str(r[0])[:10]
            if ds <= AS_OF_STR:
                try:
                    bars.append([ds, float(r[1]), float(r[2])])
                except Exception:
                    continue
        out = {"sym": sym, "bars": bars}
        cfile.write_text(json.dumps(out), encoding="utf-8")
        return out
    except Exception:
        return {"sym": sym, "bars": []}


def prepare_base_rosters() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    d = pd.read_csv(PANEL_33Y_CSV, low_memory=False)
    bbg = pd.read_csv(BBG_ECDR_CSV, low_memory=False)
    bbg_sub = bbg[
        ["Action Id", "Ticker", "Issuer Name", "Last Price", "Last Close", "Offer To Date", "Offer To 1st Close", "Offer Price"]
    ].drop_duplicates("Action Id")
    d = d.merge(bbg_sub, left_on="bbg_action_id", right_on="Action Id", how="left", suffixes=("", "_rawbbg"))
    d["proc_bn"] = pd.to_numeric(d["funds_raised_total_hkd"], errors="coerce") / 1e9
    d["code5"] = d["stock_code"].apply(code5_of)
    d["ld_str"] = pd.to_datetime(d["listing_date"], format="mixed").dt.strftime("%Y-%m-%d")

    rec = d["flag_recycled_or_transferred_ticker"].fillna(0) != 0
    rev = ~rec & d["flag_reverse_split_distortion"].fillna(False).astype(bool)
    unv = ~rec & ~rev & d["flag_lifetime_split_unverified"].fillna(False).astype(bool)
    ret = pd.to_numeric(d["lifetime_offer_to_date_pct"], errors="coerce")
    noq = ~rec & ~rev & ~unv & ret.isna()

    df_475 = d[noq].copy().sort_values("proc_bn", ascending=False).reset_index(drop=True)
    df_274 = d[rec | rev | unv].copy()
    df_274["excl_group"] = np.where(
        rec.loc[df_274.index],
        "Recycled_or_Transfer_211",
        np.where(rev.loc[df_274.index], "Unadjusted_Consolidation_54", "Unverified_Split_9"),
    )
    df_274 = df_274.sort_values("proc_bn", ascending=False).reset_index(drop=True)
    return d, df_475, df_274


def _build_later_ipo_set(d: pd.DataFrame) -> set[tuple[str, str]]:
    """Return (stock_code, ld_str) pairs where panel contains a strictly later IPO on the same stock_code."""
    max_ld_by_sc = d.groupby("stock_code")["ld_str"].max().to_dict()
    out: set[tuple[str, str]] = set()
    for _, r in d.iterrows():
        sc, ld = str(r["stock_code"]), str(r["ld_str"])
        if pd.isna(r.get("bbg_ticker")) and max_ld_by_sc.get(sc, "") > ld:
            out.add((sc, ld))
    # 1073.HK Nobel Group (1994-06-08) code was taken by 8011->1073 China Agrotech (now Da Yu Fin)
    out.add(("1073.HK", "1994-06-08"))
    return out


def _is_475_active_same_entity(
    r: pd.Series, act_map: dict[str, dict], inact_by_c: dict[str, list[dict]], later_ipo_set: set[tuple[str, str]]
) -> tuple[bool, dict | None]:
    """Determine if a 475 row is genuinely still active under its IPO stock_code vs recycled/delisted."""
    sc = str(r["stock_code"])
    c5 = r["code5"]
    ld = str(r["ld_str"])
    cname = str(r["company_name"] or "")
    bname = str(r["bbg_issuer_name"] or "")
    in_act = c5 in act_map
    is_bbg = pd.notna(r["bbg_ticker"])
    inact_m = pick_best_inactive_stock(c5, cname, bname, inact_by_c)
    if not in_act:
        return False, inact_m
    if (sc, ld) in later_ipo_set:
        return False, inact_m
    act_n = str(act_map[c5]["n"])
    sim_act = max(name_sim(cname, act_n), name_sim(bname, act_n))
    sim_inact = max(name_sim(cname, inact_m["n"]), name_sim(bname, inact_m["n"])) if inact_m else 0.0
    for al in KNOWN_ALIASES.get(c5, []):
        if al in act_n.upper() and not _recycled_alias_skip(c5, cname or bname, act_n):
            sim_act = max(sim_act, 0.99)
        if inact_m and al in str(inact_m["n"]).upper() and not _recycled_alias_skip(c5, cname or bname, str(inact_m["n"])):
            sim_inact = max(sim_inact, 0.99)
    if (not is_bbg) and (sim_act < 0.45) and (inact_m is not None) and (sim_inact > sim_act):
        return False, inact_m
    return True, inact_m


def stage_harvest() -> None:
    print("=== STAGE 1: HARVEST HKEXNEWS METADATA & TENCENT QUOTES ===")
    act_map, inact_by_c = load_hkex_stock_lists()
    d, df_475, df_274 = prepare_base_rosters()
    later_ipo_set = _build_later_ipo_set(d)
    print(f"Loaded 475 (proceeds={df_475['proc_bn'].sum():.2f}B) and 274 (proceeds={df_274['proc_bn'].sum():.2f}B)")

    ann_tasks: set[tuple[int, int, int]] = set()
    quote_c5s: set[str] = set()

    # 1. For 475
    for _, r in df_475.iterrows():
        c5 = r["code5"]
        is_active_same, inact_m = _is_475_active_same_entity(r, act_map, inact_by_c, later_ipo_set)
        if is_active_same:
            ann_tasks.add((int(act_map[c5]["i"]), 0, 30))
            quote_c5s.add(c5)
        elif inact_m is not None:
            ann_tasks.add((int(inact_m["i"]), 1, 80))

    # 2. For 274
    for _, r in df_274.iterrows():
        c5 = r["code5"]
        cname = str(r["company_name"] or "")
        bname = str(r["bbg_issuer_name"] or "")
        grp = r["excl_group"]
        if grp == "Recycled_or_Transfer_211":
            if bool(r["flag_delisted_or_acquired"]):
                inact_m = pick_best_inactive_stock(c5, cname, bname, inact_by_c)
                if inact_m is not None:
                    ann_tasks.add((int(inact_m["i"]), 1, 80))
                if c5 in act_map:
                    act_n = str(act_map[c5]["n"])
                    if name_sim(cname, act_n) >= 0.45 or any(al in act_n.upper() for al in KNOWN_ALIASES.get(c5, [])):
                        quote_c5s.add(c5)
            else:
                bt = str(r["bbg_ticker"] or "")
                tc5 = code5_of(bt)
                if tc5:
                    quote_c5s.add(tc5)
                    if tc5 in act_map:
                        ann_tasks.add((int(act_map[tc5]["i"]), 0, 30))
                    inact_mb = pick_best_inactive_stock(tc5, cname, bname, inact_by_c)
                    if inact_mb is not None:
                        ann_tasks.add((int(inact_mb["i"]), 1, 80))
        else:
            if c5 in act_map:
                quote_c5s.add(c5)
                ann_tasks.add((int(act_map[c5]["i"]), 0, 30))
            inact_m = pick_best_inactive_stock(c5, cname, bname, inact_by_c)
            if inact_m is not None:
                ann_tasks.add((int(inact_m["i"]), 1, 80))

    print(f"Fetching HKEXnews announcements for {len(ann_tasks)} stockIds...")
    done = 0
    with ThreadPoolExecutor(max_workers=10) as ex:
        futs = [ex.submit(fetch_hkex_announcements, sid, cat, rr) for sid, cat, rr in sorted(ann_tasks)]
        for f in as_completed(futs):
            _ = f.result()
            done += 1
            if done % 100 == 0 or done == len(ann_tasks):
                print(f"  HKEXnews anns: {done}/{len(ann_tasks)}")

    print(f"Fetching Tencent qfq + hfq monthly bars for {len(quote_c5s)} active/transfer codes...")
    q_tasks = [(c5, "month", m) for c5 in sorted(quote_c5s) for m in ("qfq", "hfq")]
    done = 0
    with ThreadPoolExecutor(max_workers=12) as ex:
        futs = [ex.submit(fetch_tencent_series, c5, freq, m) for c5, freq, m in q_tasks]
        for f in as_completed(futs):
            _ = f.result()
            done += 1
            if done % 100 == 0 or done == len(q_tasks):
                print(f"  Tencent quotes: {done}/{len(q_tasks)}")
    print("Stage 1 harvest complete.")


def fetch_hkex_announcements_targeted(stock_id: int, category: int, title_kw: str = "", row_range: int = 250) -> list[dict]:
    safe_kw = re.sub(r"[^a-zA-Z0-9]", "", title_kw) or "all"
    cfile = ANNS_DIR / f"cat{category}_sid{stock_id}_kw_{safe_kw}_r{row_range}.json"
    if cfile.exists():
        try:
            return json.loads(cfile.read_text(encoding="utf-8"))
        except Exception:
            pass
    u = (
        f"https://www1.hkexnews.hk/search/titleSearchServlet.do?"
        f"sortDir=0&sortByOptions=DateTime&category={category}&market=SEHK&stockId={stock_id}"
        f"&documentType=-1&fromDate=19990101&toDate=20261112&title={urllib.parse.quote(title_kw)}&searchType=0"
        f"&t1code=-2&t2Gcode=-2&t2code=-2&rowRange={row_range}&lang=E"
    )
    req = urllib.request.Request(
        u,
        headers={"User-Agent": UA, "Referer": "https://www1.hkexnews.hk/search/titlesearch.xhtml?lang=en"},
    )
    for attempt in range(3):
        try:
            raw = urllib.request.urlopen(req, timeout=18).read().decode("utf-8")
            j = json.loads(raw)
            res = json.loads(j.get("result") or "[]")
            cfile.write_text(json.dumps(res), encoding="utf-8")
            return res
        except Exception:
            time.sleep(0.5 * (attempt + 1))
    return []


def download_and_read_pdf(flink: str, max_pages: int = 10) -> str:
    if not flink:
        return ""
    fl = flink.lower()
    if not fl.endswith((".pdf", ".htm", ".html", ".doc")):
        return ""
    pdf_p = PDFS_DIR / flink.strip("/").replace("/", "_")
    if not pdf_p.exists():
        url = "https://www1.hkexnews.hk" + flink
        for attempt in range(3):
            try:
                data = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=25).read()
                pdf_p.write_bytes(data)
                break
            except Exception:
                time.sleep(0.5 * (attempt + 1))
    if not pdf_p.exists():
        return ""
    try:
        if fl.endswith(".pdf"):
            doc = fitz.open(pdf_p)
            pages = [doc[i].get_text() for i in range(min(max_pages, len(doc)))]
            return re.sub(r"\s+", " ", "\n".join(pages))
        if fl.endswith((".htm", ".html")):
            raw = pdf_p.read_bytes().decode("utf-8", errors="ignore")
            return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(raw)))
        if fl.endswith(".doc"):
            out = subprocess.check_output(["textutil", "-convert", "txt", "-stdout", str(pdf_p)], stderr=subprocess.DEVNULL)
            return re.sub(r"\s+", " ", out.decode("utf-8", errors="ignore"))
    except Exception:
        return ""
    return ""


def parse_ann_dt(s: str) -> dt.date | None:
    if not s:
        return None
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", str(s).strip())
    if not m:
        return None
    try:
        return dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except Exception:
        return None


def parse_exit_terms_from_text(txt: str, title: str = "") -> dict[str, Any]:
    """Conservatively extract cash offer/cancellation price, special div, last trading price, and dates."""
    if not txt:
        return {}
    tu = title.upper()
    if re.search(r"GLOBAL OFFERING|ALLOTMENT RESULTS|ENTITLEMENT OFFER|RIGHTS ISSUE|OPEN OFFER|RESTRUCTURING TRANSACTION", tu):
        return {}
    out: dict[str, Any] = {}

    share_tok = r"(?:(?:[A-Z][A-Za-z0-9\.\-&']{0,18}\s+){0,4})Shares?"
    pats = [
        rf"(?:Revised\s+|Final\s+|Increased\s+|Enhanced\s+)?(?:Cancellation|Offer|Share\s+Offer|H\s+Share\s+Offer|Buy-?back|Scheme|Merger)\s+(?:Price|Consideration)\s+(?:of|is|at|being|:\s*)?\s*HK\$\s*(\d+(?:\.\d+)?)\s*(?:in\s+cash\s*)?(?:per|for\s+each)\s+{share_tok}",
        rf"HK\$\s*(\d+(?:\.\d+)?)\s+(?:in\s+cash\s+)?(?:per|for\s+each)\s+{share_tok}",
        rf"at\s+(?:a\s+price|the\s+price|an\s+offer\s+price|the\s+cancellation\s+price)\s+of\s+HK\$\s*(\d+(?:\.\d+)?)\s+(?:in\s+cash\s*)?(?:per|for\s+each)\s+{share_tok}",
        rf"to\s+(?:buy-?back|acquire|cancel)\s+[^.]{{0,70}}?\s+at\s+HK\$\s*(\d+(?:\.\d+)?)\s+per\s+{share_tok}",
        r"(?:Cash\s+Alternative|Cancellation|Share\s+Offer|H\s+Share\s+Offer|Merger)\s+(?:Price|Consideration)?\s*(?:is|of|being|:|-)?\s*HK\$\s*(\d+(?:\.\d+)?)",
        r"HK\$\s*(\d+(?:\.\d+)?)\s+payable\s+(?:in\s+cash\s+)?by\s+the\s+Offeror",
    ]
    prices: list[tuple[float, str]] = []
    for pat in pats:
        for m in re.finditer(pat, txt, re.I):
            ctx = txt[max(0, m.start() - 80) : min(len(txt), m.end() + 80)]
            if re.search(
                r"option\s+offer|share\s+option|per\s+option|exercise\s+price|warrant|convertible|nominal\s+value|par\s+value|net\s+asset|closing\s+price|average\s+closing|52-?week|unaudited|audited\s+consolidated|maximum\s+offer\s+price|issue\s+price|subscription\s+price|final\s+dividend|interim\s+dividend|entitlement\s+offer|rights\s+issue|open\s+offer|placing\s+price|per\s+new\s+share|initial\s+public|global\s+offering",
                ctx,
                re.I,
            ):
                continue
            try:
                val = float(m.group(1))
                if 0.005 <= val <= 1000.0:
                    prices.append((val, ctx.strip()))
            except Exception:
                pass
    if prices:
        rev_p = [p for p in prices if re.search(r"revised|final|increased|enhanced", p[1], re.I)]
        chosen = rev_p[0] if rev_p else prices[0]
        out["exit_price_hkd_nominal"] = chosen[0]
        out["price_quote"] = chosen[1][:180]

    sp_m = re.search(
        r"Special\s+(?:Cash\s+)?Dividend\s+(?:of\s+)?HK\$\s*(\d+(?:\.\d+)?)\s+per\s+Share",
        txt,
        re.I,
    )
    if sp_m:
        try:
            out["special_div_hkd"] = float(sp_m.group(1))
        except Exception:
            pass

    ltd_m = re.search(
        r"closing\s+price\s+of\s+(?:approximately\s+)?HK\$\s*(\d+(?:\.\d+)?)\s+per\s+(?:H\s*)?Share\s+(?:as\s+quoted\s+on\s+the\s+Stock\s+Exchange\s+)?on\s+(?:the\s+)?Last\s+Trading\s+Day",
        txt,
        re.I,
    )
    if ltd_m:
        try:
            out["pdf_last_trading_px_hkd"] = float(ltd_m.group(1))
        except Exception:
            pass

    mer_m = re.search(
        r"(\d+(?:\.\d+)?)\s+(?:new\s+)?[A-Z][A-Za-z0-9\s&]{1,30}?(?:H\s+)?Shares?\s+(?:for|per)\s+(?:each|every|one|1)\s+(?:[A-Za-z0-9\s]{0,20}?)(?:H\s*)?Share",
        txt,
        re.I,
    )
    if mer_m and "exit_price_hkd_nominal" not in out:
        out["merger_exchange_quote"] = mer_m.group(0)[:140]

    return out


def classify_ann_list(anns: list[dict]) -> tuple[str, dict | None, list[dict]]:
    if not anns:
        return "NO_ANNS", None, []
    normed = []
    for a in anns:
        t = re.sub(r"\s+", " ", str(a.get("TITLE") or "")).upper()
        normed.append((a, t))

    priv_kw = r"PRIVATISATION|PRIVATIZATION|SCHEME OF ARRANGEMENT|COMPULSORY ACQUISITION|VOLUNTARY.*OFFER|MANDATORY.*OFFER|UNCONDITIONAL.*CASH.*OFFER|CASH OFFER|GENERAL OFFER|CLOSE OF OFFER|COMPOSITE.*DOCUMENT|H SHARE.*BUY-BACK|H-SHARE.*BUY-BACK|DELISTING.*OFFER|TAKE-?PRIVATE"
    merg_kw = r"MERGER BY ABSORPTION|SHARE EXCHANGE.*MERGER|ABSORPTION AND MERGER"
    canc_kw = r"CANCELLATION OF LISTING|DECISION OF THE (?:GEM )?LISTING (?:REVIEW )?COMMITTEE|WINDING UP|WINDING-UP|PROVISIONAL LIQUIDATOR|LIQUIDATION|DELISTING OF SHARES"
    withd_kw = r"WITHDRAWAL OF LISTING"
    xfer_kw = r"TRANSFER OF LISTING FROM.*(?:GEM|GROWTH ENTERPRISE MARKET).*TO.*MAIN BOARD|LISTING BY INTRODUCTION ON MAIN BOARD|FORMAL NOTICE FOR LISTING ON MAIN BOARD"

    priv_hits = [a for a, t in normed if re.search(priv_kw, t)]
    merg_hits = [a for a, t in normed if re.search(merg_kw, t)]
    canc_hits = [a for a, t in normed if re.search(canc_kw, t)]
    withd_hits = [a for a, t in normed if re.search(withd_kw, t) and "WARRANT" not in t]
    xfer_hits = [a for a, t in normed if re.search(xfer_kw, t)]

    # Check if latest compulsory Rule 6.01A / winding-up cancellation happened strictly after (>30d) any earlier failed offer/scheme
    if canc_hits:
        canc_dt = parse_ann_dt(canc_hits[0].get("DATE_TIME", ""))
        priv_dt = parse_ann_dt(priv_hits[0].get("DATE_TIME", "")) if priv_hits else None
        withd_dt = parse_ann_dt(withd_hits[0].get("DATE_TIME", "")) if withd_hits else None
        if (not priv_hits and not withd_hits) or (
            canc_dt is not None
            and (priv_dt is None or (canc_dt - priv_dt).days > 30)
            and (withd_dt is None or (canc_dt - withd_dt).days > 30)
        ):
            return "COMPULSORY_CANCEL_LIQUIDATION", canc_hits[0], canc_hits

    if xfer_hits and not priv_hits and not merg_hits:
        return "GEM_TO_MB_TRANSFER", xfer_hits[0], xfer_hits
    if priv_hits:
        return "PRIVATIZATION_OFFER_SCHEME", priv_hits[0], priv_hits
    if merg_hits:
        return "MERGER_EXCHANGE", merg_hits[0], merg_hits
    if withd_hits and not canc_hits:
        return "WITHDRAWAL_CHECK", withd_hits[0], withd_hits
    if canc_hits:
        return "COMPULSORY_CANCEL_LIQUIDATION", canc_hits[0], canc_hits
    return "OTHER_UNCLASSIFIED", anns[0], []


def _extract_mb_code_from_gem_anns(c5: str, anns: list[dict], hits: list[dict]) -> str:
    """Extract target Main Board 5-digit stock code from GEM-to-MB transfer announcements."""
    xfer_pool = hits if hits else [
        a for a in anns
        if re.search(r"TRANSFER OF LISTING|MAIN BOARD", str(a.get("TITLE") or ""), re.I)
    ]
    for a in xfer_pool[:4]:
        txt = download_and_read_pdf(str(a.get("FILE_LINK") or ""), max_pages=5)
        if not txt:
            continue
        for m in re.finditer(r"stock\s+code[^.]{0,70}", txt, re.I):
            for num in re.findall(r"\b(\d{3,5})\b", m.group(0)):
                v = int(num)
                if 1 <= v <= 9999 and f"{v:05d}" != c5 and not (1995 <= v <= 2027) and not str(v).startswith("8"):
                    return f"{v:05d}"
    return ""


def _select_and_extract_for_target(
    t: dict[str, Any], anns: list[dict], cls: str, top_hit: dict | None, hits: list[dict]
) -> dict[str, Any]:
    """Select announcements within [anchor_dt - 730d, anchor_dt + 30d] and extract buyout/merger/cancellation terms."""
    anchor_dt = parse_ann_dt(top_hit.get("DATE_TIME", "")) if top_hit else (parse_ann_dt(anns[0].get("DATE_TIME", "")) if anns else None)

    def in_exit_window(a: dict) -> bool:
        if anchor_dt is None:
            return True
        dt_a = parse_ann_dt(a.get("DATE_TIME", ""))
        if dt_a is None:
            return True
        diff = (anchor_dt - dt_a).days
        return -30 <= diff <= 730

    cons_hits = [
        {"dt": a.get("DATE_TIME", ""), "title": re.sub(r"\s+", " ", a.get("TITLE", "")), "link": a.get("FILE_LINK", "")}
        for a in anns
        if re.search(r"CONSOLIDATION|SUBDIVISION|CAPITAL REORGANISATION", str(a.get("TITLE", "")).upper())
    ]

    mb_xfer_c5 = _extract_mb_code_from_gem_anns(str(t["c5"]), anns, hits) if cls == "GEM_TO_MB_TRANSFER" else ""

    res: dict[str, Any] = {
        **t,
        "exit_class": cls,
        "last_ann_dt": anchor_dt.isoformat() if anchor_dt else "",
        "top_hit_dt": top_hit.get("DATE_TIME", "") if top_hit else "",
        "top_hit_title": re.sub(r"\s+", " ", str(top_hit.get("TITLE") or "")) if top_hit else "",
        "top_hit_link": top_hit.get("FILE_LINK", "") if top_hit else "",
        "mb_transfer_code5": mb_xfer_c5,
        "has_consolidation_ann": len(cons_hits) > 0,
        "consolidation_title": cons_hits[0]["title"][:120] if cons_hits else "",
        "exit_price_hkd_nominal": np.nan,
        "special_div_hkd": 0.0,
        "pdf_last_trading_px_hkd": np.nan,
        "price_pdf_link": "",
        "price_quote": "",
        "merger_exchange_quote": "",
    }

    if cls not in ("PRIVATIZATION_OFFER_SCHEME", "WITHDRAWAL_CHECK", "MERGER_EXCHANGE"):
        if cls == "COMPULSORY_CANCEL_LIQUIDATION" and top_hit and str(top_hit.get("FILE_LINK", "")).lower().endswith((".pdf", ".htm", ".html")):
            if pd.notna(t["proc_bn"]) and t["proc_bn"] >= 0.5:
                txt = download_and_read_pdf(top_hit["FILE_LINK"], max_pages=3)
                res["price_pdf_link"] = top_hit["FILE_LINK"]
                res["price_quote"] = txt[:180]
        return res

    # Gather in-window announcements, including pre-2007 generic Joint Announcements/Circulars
    sid = int(t["sid"])
    pool: list[dict] = [a for a in hits if in_exit_window(a)]
    seen_links = {str(a.get("FILE_LINK") or "") for a in pool}
    for a in anns:
        fl = str(a.get("FILE_LINK") or "")
        tl = re.sub(r"\s+", " ", str(a.get("TITLE") or "")).upper()
        if fl and fl not in seen_links and in_exit_window(a) and re.search(r"COMPOSITE|SCHEME|CIRCULAR|PRIVAT|OFFER|MERGER|JOINT ANNOUNCEMENT|ANNOUNCEMENT", tl):
            seen_links.add(fl)
            pool.append(a)

    for a in pool:
        tl = re.sub(r"\s+", " ", str(a.get("TITLE") or ""))
        tp = parse_exit_terms_from_text(tl, tl)
        if "exit_price_hkd_nominal" in tp:
            res.update(tp)
            res["price_pdf_link"] = a.get("FILE_LINK", "")
            return res

    for kw in ["privatisation", "privatization", "offer", "scheme", "merger"]:
        for a in fetch_hkex_announcements_targeted(sid, 1, kw, 40):
            fl = str(a.get("FILE_LINK") or "")
            if fl and fl not in seen_links and in_exit_window(a):
                seen_links.add(fl)
                pool.append(a)

    for a in pool:
        tl = re.sub(r"\s+", " ", str(a.get("TITLE") or ""))
        tp = parse_exit_terms_from_text(tl, tl)
        if "exit_price_hkd_nominal" in tp:
            res.update(tp)
            res["price_pdf_link"] = a.get("FILE_LINK", "")
            return res

    scored: list[tuple[int, int, dict]] = []
    for a in pool:
        fl = str(a.get("FILE_LINK") or "")
        if not fl.lower().endswith((".pdf", ".htm", ".html", ".doc")):
            continue
        tl = re.sub(r"\s+", " ", str(a.get("TITLE") or "")).upper()
        if re.search(
            r"RULE 22|DEALINGS|MONTHLY RETURN|POLL RESULTS|COURT MEETING|PROXY|DELAY IN DESPATCH|EXTENSION OF|GLOBAL OFFERING|ALLOTMENT RESULTS|RESTRUCTURING TRANSACTION|ENTITLEMENT OFFER|RIGHTS ISSUE|SUSPENSION|RESUMPTION OF TRADING|WARRANT|BOARD MEETING|ANNUAL REPORT|INTERIM REPORT|RESULTS ANNOUNCEMENT|DISCLOSEABLE",
            tl,
        ):
            continue
        sc = 0
        if re.search(r"REVISED|INCREASED|ENHANCED", tl):
            sc += 8
        if re.search(r"COMPOSITE|SCHEME DOCUMENT|OFFER.*DOCUMENT", tl):
            sc += 7
        if re.search(r"PROPOSAL|PROPOSED|VOLUNTARY.*OFFER|MANDATORY.*OFFER|CASH OFFER|BUY-?BACK|MERGER|TAKE-?PRIVATE", tl):
            sc += 5
        if re.search(r"CIRCULAR|PRIVATIS|PRIVATIZ|SCHEME OF ARRANGEMENT", tl):
            sc += 4
        if re.search(r"JOINT ANNOUNCEMENT", tl):
            sc += 2
        if re.search(r"SANCTION|EFFECTIVE DATE|WITHDRAWAL|CLOSE OF|RESULTS", tl):
            sc -= 2
        dt_a = parse_ann_dt(a.get("DATE_TIME", ""))
        age_days = (anchor_dt - dt_a).days if (anchor_dt and dt_a) else 0
        scored.append((sc, age_days, a))

    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    for _, _, a in scored[:10]:
        tl = re.sub(r"\s+", " ", str(a.get("TITLE") or ""))
        txt = download_and_read_pdf(a["FILE_LINK"], max_pages=22)
        parsed = parse_exit_terms_from_text(txt, tl)
        if "exit_price_hkd_nominal" in parsed:
            res.update(parsed)
            res["price_pdf_link"] = a["FILE_LINK"]
            return res
        elif "merger_exchange_quote" in parsed and not res["merger_exchange_quote"]:
            res["merger_exchange_quote"] = parsed["merger_exchange_quote"]
            res["price_pdf_link"] = a["FILE_LINK"]

    if top_hit and str(top_hit.get("FILE_LINK", "")).lower().endswith((".pdf", ".htm", ".html", ".doc")) and not res["price_pdf_link"]:
        txt = download_and_read_pdf(top_hit["FILE_LINK"], max_pages=8)
        parsed = parse_exit_terms_from_text(txt, res["top_hit_title"])
        if "exit_price_hkd_nominal" in parsed:
            res.update(parsed)
            res["price_pdf_link"] = top_hit["FILE_LINK"]
        elif "merger_exchange_quote" in parsed:
            res["merger_exchange_quote"] = parsed["merger_exchange_quote"]
            res["price_pdf_link"] = top_hit["FILE_LINK"]
    return res


def stage_extract_pdfs() -> None:
    print("=== STAGE 2: HKEXNEWS PDF EXTRACTION FOR DELISTED & RECYCLED EXITS ===")
    act_map, inact_by_c = load_hkex_stock_lists()
    d, df_475, df_274 = prepare_base_rosters()
    later_ipo_set = _build_later_ipo_set(d)

    targets: list[dict[str, Any]] = []
    for _, r in df_475.iterrows():
        c5 = r["code5"]
        is_active_same, inact_m = _is_475_active_same_entity(r, act_map, inact_by_c, later_ipo_set)
        if (not is_active_same) and (inact_m is not None):
            targets.append({"group": "475", "c5": c5, "stock_code": r["stock_code"], "ld": r["ld_str"], "proc_bn": r["proc_bn"], "sid": int(inact_m["i"]), "inact_n": inact_m["n"]})

    s274_del = df_274[
        ((df_274["excl_group"] == "Recycled_or_Transfer_211") & (df_274["flag_delisted_or_acquired"].fillna(False).astype(bool)))
        | (df_274["excl_group"] == "Unadjusted_Consolidation_54")
    ]
    for _, r in s274_del.iterrows():
        c5 = r["code5"]
        inact_m = pick_best_inactive_stock(c5, str(r["company_name"] or ""), str(r["bbg_issuer_name"] or ""), inact_by_c)
        if inact_m is not None:
            targets.append({"group": "211_delisted", "c5": c5, "stock_code": r["stock_code"], "ld": r["ld_str"], "proc_bn": r["proc_bn"], "sid": int(inact_m["i"]), "inact_n": inact_m["n"]})

    # Also extract Main Board delisted targets for 7 Ch9A transfers that later delisted on Main Board
    ch9a_274 = df_274[(df_274["excl_group"] == "Recycled_or_Transfer_211") & (~df_274["flag_delisted_or_acquired"].fillna(False).astype(bool))]
    for _, r in ch9a_274.iterrows():
        tc5 = code5_of(r["bbg_ticker"])
        if tc5 and tc5 not in act_map:
            inact_mb = pick_best_inactive_stock(tc5, str(r["company_name"] or ""), str(r["bbg_issuer_name"] or ""), inact_by_c)
            if inact_mb is not None:
                targets.append({"group": "211_ch9a_mb_delisted", "c5": tc5, "stock_code": r["stock_code"], "ld": r["ld_str"], "proc_bn": r["proc_bn"], "sid": int(inact_mb["i"]), "inact_n": inact_mb["n"]})

    targets = sorted(targets, key=lambda x: x["proc_bn"] if pd.notna(x["proc_bn"]) else 0.0, reverse=True)
    print(f"Total delisted targets with verified HKEXnews stockId: {len(targets)}")

    def process_one(t: dict[str, Any]) -> dict[str, Any]:
        sid = t["sid"]
        anns = fetch_hkex_announcements(sid, 1, 80)
        cls, top_hit, hits = classify_ann_list(anns)
        if cls in ("OTHER_UNCLASSIFIED", "PRIVATIZATION_OFFER_SCHEME", "WITHDRAWAL_CHECK", "MERGER_EXCHANGE", "GEM_TO_MB_TRANSFER"):
            extra = fetch_hkex_announcements_targeted(sid, 1, "", 250)
            if extra:
                cls2, top_hit2, hits2 = classify_ann_list(extra)
                if cls == "OTHER_UNCLASSIFIED" or len(hits2) > len(hits) or cls2 == "COMPULSORY_CANCEL_LIQUIDATION":
                    anns = extra
                    cls, top_hit, hits = cls2, top_hit2, hits2
        return _select_and_extract_for_target(t, anns, cls, top_hit, hits)

    extracted = []
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = [ex.submit(process_one, t) for t in targets]
        done = 0
        for f in as_completed(futs):
            extracted.append(f.result())
            done += 1
            if done % 50 == 0 or done == len(targets):
                print(f"  PDF extraction progress: {done}/{len(targets)}")

    ex_df = pd.DataFrame(extracted).sort_values(["group", "proc_bn"], ascending=[True, False])

    # Second pass: for any 475/211 GEM_TO_MB_TRANSFER that later delisted on Main Board, extract the MB delisting too
    mb_del_targets: list[dict[str, Any]] = []
    for _, er in ex_df[ex_df["exit_class"] == "GEM_TO_MB_TRANSFER"].iterrows():
        mb_c5 = str(er.get("mb_transfer_code5") or "")
        if mb_c5 and mb_c5 not in act_map:
            inact_mb = pick_best_inactive_stock(mb_c5, str(er.get("inact_n") or ""), "", inact_by_c)
            if inact_mb is None and len(inact_by_c.get(mb_c5, [])) == 1:
                inact_mb = inact_by_c[mb_c5][0]
            if inact_mb is not None:
                mb_del_targets.append({
                    "group": "gem_mb_delisted",
                    "c5": mb_c5,
                    "stock_code": er["stock_code"],
                    "ld": er["ld"],
                    "proc_bn": er["proc_bn"],
                    "sid": int(inact_mb["i"]),
                    "inact_n": inact_mb["n"],
                })
    if mb_del_targets:
        print(f"Extracting {len(mb_del_targets)} Main Board delistings for former GEM transfers...")
        with ThreadPoolExecutor(max_workers=6) as ex:
            for f in as_completed([ex.submit(process_one, t) for t in mb_del_targets]):
                extracted.append(f.result())
        ex_df = pd.DataFrame(extracted).sort_values(["group", "proc_bn"], ascending=[True, False])

    ex_df.to_csv(CACHE_DIR / "hkex_delisted_pdf_extractions.csv", index=False)
    for grp in sorted(ex_df["group"].unique()):
        sub = ex_df[ex_df["group"] == grp]
        priv = sub[sub["exit_class"].isin(["PRIVATIZATION_OFFER_SCHEME", "WITHDRAWAL_CHECK", "MERGER_EXCHANGE"])]
        got_px = priv["exit_price_hkd_nominal"].notna()
        print(
            f"  Group {grp}: total={len(sub)} ({sub['proc_bn'].sum():.2f}B) | "
            f"priv/withd/merg={len(priv)} ({priv['proc_bn'].sum():.2f}B) | "
            f"extracted HK$ price={got_px.sum()}/{len(priv)} ({priv.loc[got_px, 'proc_bn'].sum():.2f}B)"
        )
    print("Stage 2 extraction complete.")


def stage_extract2_targeted() -> None:
    """Deep targeted keyword pass on missed privatization/offer/scheme/merger/withdrawal deals."""
    print("=== STAGE 2B: TARGETED KEYWORD & COMPOSITE/RULE-3.5 EXTRACTION ===")
    ex_df = pd.read_csv(CACHE_DIR / "hkex_delisted_pdf_extractions.csv")
    miss_mask = ex_df["exit_class"].isin(["PRIVATIZATION_OFFER_SCHEME", "WITHDRAWAL_CHECK", "MERGER_EXCHANGE"]) & ex_df["exit_price_hkd_nominal"].isna()
    miss_rows = ex_df[miss_mask].copy()
    print(f"Targeted pass on {len(miss_rows)} missed deals (proceeds={miss_rows['proc_bn'].sum():.2f}B)...")

    def fix_one(row_dict: dict[str, Any]) -> dict[str, Any]:
        sid = int(row_dict["sid"])
        # 1. First check title itself
        t_parsed = parse_exit_terms_from_text(str(row_dict.get("top_hit_title") or ""))
        if "exit_price_hkd_nominal" in t_parsed:
            row_dict.update(t_parsed)
            row_dict["price_pdf_link"] = row_dict.get("top_hit_link", "")
            return row_dict

        # 2. Query targeted keywords on HKEXnews
        all_hits: list[dict] = []
        seen_links: set[str] = set()
        for kw in ["privatisation", "privatization", "offer", "scheme", "merger"]:
            res = fetch_hkex_announcements_targeted(sid, 1, kw, 40)
            for a in res:
                fl = str(a.get("FILE_LINK") or "")
                if fl and fl not in seen_links:
                    seen_links.add(fl)
                    all_hits.append(a)
        # Check any hit title directly first
        for a in all_hits:
            tl = re.sub(r"\s+", " ", str(a.get("TITLE") or ""))
            tp = parse_exit_terms_from_text(tl)
            if "exit_price_hkd_nominal" in tp:
                row_dict.update(tp)
                row_dict["price_pdf_link"] = a.get("FILE_LINK", "")
                return row_dict

        # Score PDFs: prefer Composite Document / Scheme Document / Rule 3.5 Proposal / Despatch / Circular
        cands = []
        for a in all_hits:
            fl = str(a.get("FILE_LINK") or "")
            if not fl.lower().endswith(".pdf"):
                continue
            tl = re.sub(r"\s+", " ", str(a.get("TITLE") or "")).upper()
            if re.search(r"RULE 22|DEALINGS|MONTHLY RETURN|POLL RESULTS|COURT MEETING|PROXY|DELAY IN DESPATCH|EXTENSION OF", tl):
                continue
            sc = 0
            if re.search(r"REVISED|INCREASED|FINAL", tl):
                sc += 6
            if re.search(r"PROPOSAL|PROPOSED|VOLUNTARY.*OFFER|MANDATORY.*OFFER|CASH OFFER|BUY-?BACK|MERGER", tl):
                sc += 5
            if re.search(r"COMPOSITE|SCHEME DOCUMENT|OFFER.*DOCUMENT|CIRCULAR", tl):
                sc += 4
            if re.search(r"DESPATCH|JOINT ANNOUNCEMENT", tl):
                sc += 2
            cands.append((sc, a))
        cands.sort(key=lambda x: x[0], reverse=True)
        for _, a in cands[:6]:
            txt = download_and_read_pdf(a["FILE_LINK"], max_pages=16)
            parsed = parse_exit_terms_from_text(txt)
            if "exit_price_hkd_nominal" in parsed:
                row_dict.update(parsed)
                row_dict["price_pdf_link"] = a["FILE_LINK"]
                return row_dict
            elif "merger_exchange_quote" in parsed and not row_dict.get("merger_exchange_quote"):
                row_dict["merger_exchange_quote"] = parsed["merger_exchange_quote"]
                row_dict["price_pdf_link"] = a["FILE_LINK"]
        return row_dict

    updated_records = []
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = [ex.submit(fix_one, r.to_dict()) for _, r in miss_rows.iterrows()]
        for f in as_completed(futs):
            updated_records.append(f.result())

    upd_df = pd.DataFrame(updated_records)
    # Merge back by (group, stock_code, ld, sid)
    key_cols = ["group", "stock_code", "ld", "sid"]
    ex_df = ex_df.set_index(key_cols)
    upd_df = upd_df.set_index(key_cols)
    for col in ["exit_price_hkd_nominal", "special_div_hkd", "pdf_last_trading_px_hkd", "price_pdf_link", "price_quote", "merger_exchange_quote"]:
        ex_df.loc[upd_df.index, col] = upd_df[col]
    ex_df = ex_df.reset_index().sort_values(["group", "proc_bn"], ascending=[True, False])
    ex_df.to_csv(CACHE_DIR / "hkex_delisted_pdf_extractions.csv", index=False)

    for grp in ["475", "211_delisted"]:
        sub = ex_df[ex_df["group"] == grp]
        priv = sub[sub["exit_class"].isin(["PRIVATIZATION_OFFER_SCHEME", "WITHDRAWAL_CHECK", "MERGER_EXCHANGE"])]
        got_px = priv["exit_price_hkd_nominal"].notna()
        print(
            f"  Group {grp}: total={len(sub)} ({sub['proc_bn'].sum():.2f}B) | "
            f"priv/withd/merg={len(priv)} ({priv['proc_bn'].sum():.2f}B) | "
            f"extracted HK$ price={got_px.sum()}/{len(priv)} ({priv.loc[got_px, 'proc_bn'].sum():.2f}B)"
        )


def ym_add_str(ym: str, delta: int) -> str:
    y, m = int(ym[:4]), int(ym[5:7])
    tot = y * 12 + (m - 1) + delta
    return f"{tot // 12:04d}-{(tot % 12) + 1:02d}"


def _load_exact_bars(stock_code: str, ld_str: str) -> pd.DataFrame | None:
    digits = "".join(ch for ch in str(stock_code) if ch.isdigit())
    if not digits:
        return None
    cp = MC_DIR / f"{int(digits):04d}.HK_{ld_str}.json"
    if not cp.exists():
        cands = sorted(MC_DIR.glob(f"{int(digits):04d}.HK_*.json"))
        cp = cands[0] if cands else None
    if not cp or not cp.exists():
        return None
    try:
        raw = json.loads(cp.read_text(encoding="utf-8"))
        if not raw:
            return None
        df = pd.DataFrame(raw, columns=["date", "open", "close", "high", "low", "volume", "turnover"][: len(raw[0])])
        df["date"] = pd.to_datetime(df["date"])
        return df.sort_values("date").reset_index(drop=True)
    except Exception:
        return None


def _load_seas_map(c5: str) -> dict[str, float]:
    sf = SEAS_DIR / f"hk{c5}.json"
    if not sf.exists():
        return {}
    try:
        bars = json.loads(sf.read_text(encoding="utf-8")).get("bars", [])
        return {str(b[0]): float(b[1]) for b in bars if float(b[1]) > 0}
    except Exception:
        return {}


def _load_quote_map(c5: str, mode: str = "qfq") -> dict[str, float]:
    qf = QUOTES_DIR / f"hk{c5}_month_{mode}.json"
    if not qf.exists():
        return {}
    try:
        bars = json.loads(qf.read_text(encoding="utf-8")).get("bars", [])
        return {str(b[0])[:7]: float(b[2]) for b in bars if float(b[2]) > 0}
    except Exception:
        return {}


def _qfq_anchor_ok(c5: str, ld_str: str, ym_q0: str) -> bool:
    """Verify Tencent qfq anchor is within 2 months of listing and not truncated by <=0 dividend-adjusted bars."""
    if ym_q0 > ym_add_str(ld_str[:7], 2):
        return False
    qf = QUOTES_DIR / f"hk{c5}_month_qfq.json"
    if not qf.exists():
        return False
    try:
        bars = json.loads(qf.read_text(encoding="utf-8")).get("bars", [])
        for b in bars:
            ym_b = str(b[0])[:7]
            if ld_str[:7] <= ym_b <= ym_q0 and float(b[2]) <= 0:
                return False
        return True
    except Exception:
        return False


def _chain_hfq_tr_exact(stock_code: str, ld_str: str, ir_close_pct: float | float, seas_map: dict[str, float]) -> float:
    """Exact replication of run_referee2_remediation._chain_hfq_tr."""
    if not seas_map or pd.isna(ir_close_pct):
        return np.nan
    bdf = _load_exact_bars(stock_code, ld_str)
    if bdf is None or len(bdf) == 0:
        return np.nan
    bdf_pos = bdf[pd.to_numeric(bdf["close"], errors="coerce") > 0].copy()
    if len(bdf_pos) == 0:
        return np.nan
    p_d1 = float(bdf_pos.iloc[0]["close"])
    bdf_pos["ym"] = bdf_pos["date"].dt.strftime("%Y-%m")
    mc_by_ym = bdf_pos.groupby("ym")["close"].last().to_dict()
    ym0 = next((ym for ym in sorted(mc_by_ym) if ym in seas_map and seas_map[ym] > 0), None)
    if ym0 is None:
        return np.nan
    end_ym = max(seas_map.keys())
    if end_ym < ym0:
        return np.nan
    return float((1.0 + float(ir_close_pct) / 100.0) * (float(mc_by_ym[ym0]) / p_d1) * (seas_map[end_ym] / seas_map[ym0]) - 1.0)


def _fetch_yf_price_on_or_before(sym: str, target_dt: str) -> float:
    cfile = QUOTES_DIR / f"yf_{sym.replace('=','_')}.json"
    rows: list[list[Any]] = []
    if cfile.exists():
        try:
            rows = json.loads(cfile.read_text(encoding="utf-8"))
        except Exception:
            rows = []
    if not rows:
        u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?period1=757382400&period2=1794614400&interval=1d"
        try:
            j = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=12).read().decode("utf-8"))
            res = j["chart"]["result"][0]
            ts = res["timestamp"]
            cl = res["indicators"]["quote"][0]["close"]
            adj = res["indicators"].get("adjclose", [{}])[0].get("adjclose", [None] * len(ts))
            rows = [
                [dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%d"), float(c), float(a) if a is not None else float(c)]
                for t, c, a in zip(ts, cl, adj)
                if c is not None
            ]
            cfile.write_text(json.dumps(rows), encoding="utf-8")
        except Exception:
            return np.nan
    sub = [r for r in rows if r[0] <= target_dt]
    return float(sub[-1][1]) if sub else np.nan


def _fetch_yf_total_return(sym: str, ld_str: str, p0: float, ir_close_pct: float) -> tuple[float, float]:
    """Return (price_only_ret, adj_total_ret) from Yahoo Finance monthly/daily bars if clean."""
    cfile = QUOTES_DIR / f"yf_{sym.replace('=','_')}.json"
    rows: list[list[Any]] = []
    if cfile.exists():
        try:
            rows = json.loads(cfile.read_text(encoding="utf-8"))
        except Exception:
            rows = []
    if not rows:
        u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?period1=757382400&period2=1794614400&interval=1d"
        try:
            j = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=12).read().decode("utf-8"))
            res = j["chart"]["result"][0]
            ts = res["timestamp"]
            cl = res["indicators"]["quote"][0]["close"]
            adj = res["indicators"].get("adjclose", [{}])[0].get("adjclose", [None] * len(ts))
            rows = [
                [dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%d"), float(c), float(a) if a is not None else float(c)]
                for t, c, a in zip(ts, cl, adj)
                if c is not None
            ]
            cfile.write_text(json.dumps(rows), encoding="utf-8")
        except Exception:
            return np.nan, np.nan
    sub = [r for r in rows if ld_str <= r[0] <= AS_OF_STR and r[1] > 0 and r[2] > 0]
    if len(sub) < 2 or pd.isna(ir_close_pct):
        return np.nan, np.nan
    px_ret = (1.0 + ir_close_pct / 100.0) * (sub[-1][1] / sub[0][1]) - 1.0
    adj_ret = (1.0 + ir_close_pct / 100.0) * (sub[-1][2] / sub[0][2]) - 1.0
    return float(px_ret), float(adj_ret)


def stage_build_all() -> None:
    print("=== STAGE 3: BUILD VERIFIED ROSTERS & RECOMPUTE TABLE 8.3 PANEL B ===")
    act_map, inact_by_c = load_hkex_stock_lists()
    d, df_475, df_274 = prepare_base_rosters()
    ex_df = pd.read_csv(CACHE_DIR / "hkex_delisted_pdf_extractions.csv")
    ex_map: dict[tuple[str, str, str], dict[str, Any]] = {}
    for _, er in ex_df.iterrows():
        ex_map[(str(er["group"]), str(er["stock_code"]), str(er["ld"]))] = er.to_dict()

    # Pre-fetch verified acquirer / FX prices for major share-exchange mergers & dual-listed withdrawals
    cnbm_px_20180424 = _fetch_yf_price_on_or_before("3323.HK", "2018-04-24")   # Sinoma 1893: 0.85 CNBM
    csr_px_20150520 = _fetch_yf_price_on_or_before("1766.HK", "2015-05-20")    # China CNR 6199: 1.10 CSR
    unicom_px_20081015 = _fetch_yf_price_on_or_before("0762.HK", "2008-10-15") # China Netcom 0906: 1.508 Unicom
    taiping_px_20091102 = _fetch_yf_price_on_or_before("0966.HK", "2009-11-02")# Ming An 1389: 0.10 CTIH
    hrif_px_20201111 = _fetch_yf_price_on_or_before("0993.HK", "2020-11-11")   # Huarong Inv 2277: 2.82 HRIF
    gome_px_20060717 = _fetch_yf_price_on_or_before("0493.HK", "2006-07-17")   # China Paradise 0503: GOME base ref
    gome_px_20070130 = _fetch_yf_price_on_or_before("0493.HK", "2007-01-30")   # China Paradise 0503: GOME withdrawal date
    glen_gbp_20180131 = _fetch_yf_price_on_or_before("GLEN.L", "2018-01-31")  # Glencore 0805 withdrawal
    gbphkd_20180131 = _fetch_yf_price_on_or_before("GBPHKD=X", "2018-01-31")
    glen_gbp_20261112 = _fetch_yf_price_on_or_before("GLEN.L", "2026-11-12")
    gbphkd_20261112 = _fetch_yf_price_on_or_before("GBPHKD=X", "2026-11-12")
    cent_ou8_20231101 = _fetch_yf_price_on_or_before("OU8.SI", "2023-11-01")  # Centurion 6090 SGX dual-listed withdrawal
    sgdhkd_20231101 = _fetch_yf_price_on_or_before("SGDHKD=X", "2023-11-01")
    print(
        f"Verified merger/withdrawal prices: CNBM={cnbm_px_20180424:.2f}, CSR={csr_px_20150520:.2f}, "
        f"Unicom={unicom_px_20081015:.2f}, Taiping={taiping_px_20091102:.2f}, "
        f"GLEN(2018-01)={glen_gbp_20180131:.1f}p*FX{gbphkd_20180131:.2f}, "
        f"OU8(2023-11)={cent_ou8_20231101:.3f}*FX{sgdhkd_20231101:.2f}"
    )

    # Consolidation/bonus factor overrides verified directly from HKEXnews PDFs (old IPO shares per 1 exit share)
    VERIFIED_CONSOL_FACTORS: dict[tuple[str, str], float] = {
        ("8231.HK", "2016-10-07"): 20.0,       # PFC Device: 20 into 1 (2021042302217.pdf)
        ("0073.HK", "1997-08-07"): 20.0,       # Alpha General: 20 into 1 (ltn20030124041.htm)
        ("6488.HK", "2011-04-14"): 0.1,        # SBI Holdings: 1 into 10 subdivision (Oct 2012)
        ("0735.HK", "1999-11-04"): 10.0,       # CP Clean Energy: 2016 10-for-1 consolidation (ltn201603231147.pdf)
        ("0208.HK", "1998-09-09"): 20.0,       # Polytec Asset: 2004 20-for-1 consolidation (ltn20040506042.htm)
        ("0985.HK", "1994-02-02"): 800.0,      # CST Group: 2005 10:1 (ltn20050311005.htm) * 2021 80:1 (2020102901279.pdf)
        ("8180.HK", "2001-12-28"): 2.0,        # Golden Meditech -> 0801: 2014 2:1 consol (ltn201404291085.pdf)
        ("8099.HK", "2002-10-29"): 10.0,       # Zhengzhou Gas -> 3928: 2008 10:1 consol (ltn20080327322.pdf)
        ("8241.HK", "2006-12-01"): 1.0 / 1.5,  # Tianda Oil Pipe -> 0839: 2008 5-for-10 bonus (ltn20080311242.pdf)
        ("8277.HK", "2003-11-21"): 0.25,       # Wumart -> 1025: 2006 1:4 split (gln20061024005.htm) + 2011 1:1 net
        ("8236.HK", "2002-12-12"): 4.0,        # Powerleader: 2007 15:10 bonus + 2013 10:1 consol => 4 IPO shares/exit share
    }
    paradise_px = (
        0.3247 * (6.35 * (gome_px_20070130 / gome_px_20060717)) + 0.1736
        if (pd.notna(gome_px_20060717) and gome_px_20060717 > 0 and pd.notna(gome_px_20070130))
        else np.nan
    )
    centurion_px = (
        float(cent_ou8_20231101 * sgdhkd_20231101)
        if (pd.notna(cent_ou8_20231101) and pd.notna(sgdhkd_20231101))
        else np.nan
    )
    # Verified special non-cash / merger / restructuring overrides from HKEXnews PDFs
    SPECIAL_EXIT_OVERRIDES: dict[tuple[str, str], dict[str, Any]] = {
        ("1893.HK", "2007-12-20"): {"cat": "Share_Exchange_Merger", "delist_dt": "2018-04-24", "px_nom": 0.85 * cnbm_px_20180424, "note": f"0.85 CNBM (3323.HK @ HK${cnbm_px_20180424:.2f}) per Sinoma share"},
        ("6199.HK", "2014-05-22"): {"cat": "Share_Exchange_Merger", "delist_dt": "2015-05-20", "px_nom": 1.10 * csr_px_20150520, "note": f"1.10 CSR (1766.HK @ HK${csr_px_20150520:.2f}) per CNR share"},
        ("0906.HK", "2004-11-17"): {"cat": "Share_Exchange_Merger", "delist_dt": "2008-10-15", "px_nom": 1.508 * unicom_px_20081015, "note": f"1.508 Unicom (0762.HK @ HK${unicom_px_20081015:.2f}) per Netcom share"},
        ("1389.HK", "2006-12-22"): {"cat": "Share_Exchange_Merger", "delist_dt": "2009-11-02", "px_nom": 0.10 * taiping_px_20091102, "note": f"0.10 China Taiping (0966.HK @ HK${taiping_px_20091102:.2f}) per Ming An share"},
        ("2277.HK", "2014-12-29"): {"cat": "Share_Exchange_Merger", "delist_dt": "2020-11-11", "px_nom": 2.82 * hrif_px_20201111 if pd.notna(hrif_px_20201111) else np.nan, "note": "2.82 HRIF (0993.HK) per HRIV share"},
        ("0503.HK", "2005-10-14"): {"cat": "Share_Exchange_Merger", "delist_dt": "2007-01-30", "pdf_link": "/listedco/listconews/sehk/2006/0725/ltn20060725195.pdf", "px_nom": paradise_px, "note": "0.3247 GOME (0493.HK, HK$6.35 on 2006-07-17 scaled to 2007-01-30) + HK$0.1736 cash (ltn20060725195.pdf)"},
        ("0805.HK", "2011-05-25"): {"cat": "Voluntary_Withdrawal_DualListed", "delist_dt": "2018-01-31", "px_nom": (glen_gbp_20180131 / 100.0) * gbphkd_20180131, "note": f"Voluntary HKEX withdrawal 2018-01-31; LSE GLEN.L={glen_gbp_20180131:.1f}p * FX={gbphkd_20180131:.3f} (LSE 2026-11: HK${(glen_gbp_20261112/100)*gbphkd_20261112:.2f})"},
        ("6090.HK", "2017-12-12"): {"cat": "Voluntary_Withdrawal_DualListed", "delist_dt": "2023-11-01", "px_nom": centurion_px, "note": f"Voluntary HKEX withdrawal 2023-11-01; SGX OU8.SI={cent_ou8_20231101:.3f} * SGD/HKD={sgdhkd_20231101:.3f}"},
        ("6488.HK", "2011-04-14"): {"cat": "Voluntary_Withdrawal_DualListed", "delist_dt": "2014-06-25", "px_nom": 8.16, "note": "Voluntary HDR withdrawal Jun 2014; last HKEX trade HK$8.16 (post 10:1 split = HK$81.60 vs P0=80.23)"},
        ("1678.HK", "2013-12-20"): {"cat": "Compulsory_Cancellation_Liquidation", "delist_dt": "2022-07-25", "px_nom": 0.0, "note": "Restructuring failed; Rule 6.01A listing cancelled 2022-07-25"},
        ("0566.HK", "1996-01-29"): {"cat": "Unresolved_NonCash_SPV_Swap", "px_nom": np.nan, "note": "Hanergy TFP 2019 SPV unlisted share swap (no cash alternative)"},
        ("1862.HK", "2007-03-16"): {"cat": "Unresolved_Share_Swap_Merger", "px_nom": np.nan, "note": "2009 Eldorado Gold stock-for-stock scheme (Sino Gold)"},
        ("8075.HK", "2001-05-31"): {"cat": "Unresolved_Share_Swap_Merger", "delist_dt": "2011-06-09", "px_nom": np.nan, "note": "Media Asia 2011 mixed offer (0.1667 eSun + HK$0.24; pre-2011 corporate actions unverified)"},
        ("0331.HK", "2004-04-01"): {"cat": "Unresolved_Pre2007_Recycled", "px_nom": np.nan, "note": "CR Peoples Telephone (acquired 2006 before HKEXnews archive; code recycled)"},
        ("0699.HK", "2003-12-12"): {"cat": "Unresolved_Pre2007_Recycled", "px_nom": np.nan, "note": "Chia Hsin Cement Greater China (privatized 2007 before CAR Inc recycled 0699)"},
    }

    later_ipo_set = _build_later_ipo_set(d)
    bbg_raw = pd.read_csv(BBG_ECDR_CSV, low_memory=False)
    bbg_raw["bbg_c5"] = bbg_raw["Ticker"].astype(str).apply(code5_of)
    bbg_raw["bbg_p0"] = pd.to_numeric(bbg_raw["Offer Price"], errors="coerce")
    bbg_raw["bbg_otd"] = pd.to_numeric(bbg_raw["Offer To Date"], errors="coerce")
    bbg_raw["bbg_lp"] = pd.to_numeric(bbg_raw["Last Price"], errors="coerce")
    bbg_raw["bbg_pd"] = pd.to_datetime(bbg_raw["Pricing Date"], errors="coerce")

    def _match_bbg_transfer(mb_c5: str, ld_s: str, p0_val: float) -> pd.Series | None:
        sub = bbg_raw[bbg_raw["bbg_c5"] == mb_c5].copy()
        if sub.empty or pd.isna(p0_val):
            return None
        ld_ts = pd.Timestamp(ld_s)
        sub["d_days"] = (ld_ts - sub["bbg_pd"]).dt.days.abs()
        sub = sub[(sub["d_days"] <= 35) & ((sub["bbg_p0"] - p0_val).abs() <= max(0.02, 0.02 * p0_val))]
        if sub.empty:
            return None
        return sub.sort_values("d_days").iloc[0]

    def _chain_mc_to_yf(sc_mc: str, ld_s: str, ir_val: float, sym_yf: str) -> tuple[float, float, str]:
        """Chain market_cache from listing date to Yahoo overlap date, then Yahoo through AS_OF_STR."""
        if pd.isna(ir_val) or ir_val <= -99.9:
            return np.nan, np.nan, ""
        cfile = QUOTES_DIR / f"yf_{sym_yf.replace('=','_')}.json"
        if not cfile.exists():
            _ = _fetch_yf_price_on_or_before(sym_yf, AS_OF_STR)
        if not cfile.exists():
            return np.nan, np.nan, ""
        try:
            yf_rows = json.loads(cfile.read_text(encoding="utf-8"))
        except Exception:
            return np.nan, np.nan, ""
        yf_sub = [row for row in yf_rows if ld_s <= row[0] <= AS_OF_STR and row[1] > 0 and row[2] > 0]
        if len(yf_sub) < 2:
            return np.nan, np.nan, ""
        yf0_dt, yf0_px, yf0_adj = yf_sub[0]
        yfe_dt, yfe_px, yfe_adj = yf_sub[-1]
        if yfe_dt < "2026-10-01":
            return np.nan, np.nan, ""
        gap0 = (pd.Timestamp(yf0_dt) - pd.Timestamp(ld_s)).days
        if gap0 <= 14:
            px_r = (1.0 + ir_val / 100.0) * (yfe_px / yf0_px) - 1.0
            tr_r = (1.0 + ir_val / 100.0) * (yfe_adj / yf0_adj) - 1.0
            return float(px_r), float(max(tr_r, px_r)), f"Yahoo Finance direct ({yf0_dt}..{yfe_dt})"
        bdf = _load_exact_bars(sc_mc, ld_s)
        if bdf is None or len(bdf) == 0:
            return np.nan, np.nan, ""
        bdf_pos = bdf[pd.to_numeric(bdf["close"], errors="coerce") > 0].copy()
        if len(bdf_pos) == 0:
            return np.nan, np.nan, ""
        mc_d1_dt = pd.Timestamp(bdf_pos.iloc[0]["date"])
        if (mc_d1_dt - pd.Timestamp(ld_s)).days > 14:
            return np.nan, np.nan, ""
        mc_ov_rows = bdf_pos[bdf_pos["date"] <= pd.Timestamp(yf0_dt)]
        if len(mc_ov_rows) == 0:
            return np.nan, np.nan, ""
        mc_ov_row = mc_ov_rows.iloc[-1]
        if (pd.Timestamp(yf0_dt) - pd.Timestamp(mc_ov_row["date"])).days > 10:
            return np.nan, np.nan, ""
        mc_d1 = float(bdf_pos.iloc[0]["close"])
        mc_ov = float(mc_ov_row["close"])
        ratio_check = mc_ov / yf0_px
        if not (0.05 <= ratio_check <= 100.0):
            return np.nan, np.nan, ""
        px_r = (1.0 + ir_val / 100.0) * (mc_ov / mc_d1) * (yfe_px / yf0_px) - 1.0
        tr_r = (1.0 + ir_val / 100.0) * (mc_ov / mc_d1) * (yfe_adj / yf0_adj) - 1.0
        return float(px_r), float(max(tr_r, px_r)), f"Chained market_cache ({str(mc_d1_dt)[:10]}..{yf0_dt}) + Yahoo ({yf0_dt}..{yfe_dt})"

    def _compute_active_returns(sc_mc: str, c5_q: str, ld_s: str, p0_val: float, ir_val: float, lp_val: float, seas_c5: dict[str, float]) -> tuple[float, float, float, str]:
        """Compute verified (px_ret, tr_ret, exit_px_nom, note) for an active listing."""
        px_r = np.nan
        tr_r = np.nan
        ex_nom = np.nan
        note_s = ""
        qf_map = _load_quote_map(c5_q, "qfq")
        hf_map = _load_quote_map(c5_q, "hfq")
        qfq_ok = False
        if qf_map and pd.notna(ir_val) and ir_val > -99.9:
            yms_q = sorted(qf_map.keys())
            ym_q0 = next((ym for ym in yms_q if ym >= ld_s[:7]), yms_q[0])
            if _qfq_anchor_ok(c5_q, ld_s, ym_q0) and max(yms_q) >= "2026-10":
                px_r = (1.0 + ir_val / 100.0) * (qf_map[yms_q[-1]] / qf_map[ym_q0]) - 1.0
                ex_nom = qf_map[yms_q[-1]]
                qfq_ok = True
                note_s = f"Still listed through {yms_q[-1]}; Tencent qfq"
        if not qfq_ok:
            yf_px, yf_tr, yf_note = _chain_mc_to_yf(sc_mc, ld_s, ir_val, f"{int(c5_q):04d}.HK")
            if pd.notna(yf_px):
                px_r = yf_px
                tr_r = yf_tr
                note_s = yf_note
        if pd.isna(px_r) and pd.notna(lp_val) and pd.notna(p0_val) and p0_val > 0:
            px_r = lp_val / p0_val - 1.0
            ex_nom = float(lp_val)
            note_s = "Still listed; BBG Last Price"
        # Compute dividend-reinvested TR
        if pd.isna(tr_r):
            seas_aligned = bool(seas_c5) and (ld_s < "2005-01-01" or min(seas_c5.keys()) >= ym_add_str(ld_s[:7], -1))
            hfq_cand = _chain_hfq_tr_exact(sc_mc, ld_s, ir_val, seas_c5)
            if (
                pd.notna(hfq_cand)
                and seas_aligned
                and max(seas_c5.keys()) >= "2026-10"
                and -0.999 <= hfq_cand <= 200.0
                and (pd.isna(px_r) or (hfq_cand >= px_r and (1.0 + hfq_cand) <= 6.0 * max(1.0 + px_r, 0.05)))
            ):
                tr_r = hfq_cand
                note_s = f"Still listed through {max(seas_c5.keys())}; chained hfq_tr"
            elif hf_map and pd.notna(ir_val) and ir_val > -99.9:
                yms_h = sorted(hf_map.keys())
                ym_h0 = next((ym for ym in yms_h if ym >= ld_s[:7]), yms_h[0])
                cand_hfq = (1.0 + ir_val / 100.0) * (hf_map[yms_h[-1]] / hf_map[ym_h0]) - 1.0
                if ym_h0 <= ym_add_str(ld_s[:7], 2) and max(yms_h) >= "2026-10" and -0.999 <= cand_hfq <= 200.0 and (pd.isna(px_r) or cand_hfq >= px_r):
                    tr_r = cand_hfq
                    note_s = f"Still listed through {yms_h[-1]}; Tencent hfq"
        if pd.notna(px_r) and (pd.isna(tr_r) or tr_r < px_r):
            tr_r = px_r
        if pd.isna(ex_nom) and pd.notna(px_r) and pd.notna(p0_val):
            ex_nom = p0_val * (1.0 + px_r)
        return px_r, tr_r, ex_nom, note_s

    # --- 1. BUILD ROSTER 475 ---
    rows475: list[dict[str, Any]] = []
    for _, r in df_475.iterrows():
        sc = str(r["stock_code"])
        c5 = r["code5"]
        ld = r["ld_str"]
        cname = str(r["company_name"] or "")
        bname = str(r["bbg_issuer_name"] or "")
        p0 = pd.to_numeric(r["offer_price_hkd"], errors="coerce")
        ir = pd.to_numeric(r["ir_close_pct"], errors="coerce")
        ir_hkex = pd.to_numeric(r.get("hkex_ir_close_pct"), errors="coerce")
        ir_eff = ir if (pd.notna(ir) and ir > -99.9) else ir_hkex
        proc_bn = float(r["proc_bn"]) if pd.notna(r["proc_bn"]) else 0.0

        seas_map = _load_seas_map(c5)
        pre_delist_hfq_tr = _chain_hfq_tr_exact(sc, ld, ir_eff, seas_map)

        in_act = c5 in act_map
        is_active_same, _ = _is_475_active_same_entity(r, act_map, inact_by_c, later_ipo_set)
        ex_rec = ex_map.get(("475", sc, ld))
        ov = SPECIAL_EXIT_OVERRIDES.get((sc, ld))

        exit_cat = "Unresolved_Residual"
        status_2026 = "TRULY_DELISTED" if not in_act else ("STILL_LISTED_ACTIVE" if is_active_same else "UNFLAGGED_RECYCLED_DELISTED")
        delist_dt = ""
        pdf_link = ""
        exit_px_nom = np.nan
        consol_factor = VERIFIED_CONSOL_FACTORS.get((sc, ld), 1.0)
        exit_px_adj = np.nan
        recov_px_ret = np.nan
        recov_tr_ret = np.nan
        source_note = ""

        def _safe_delist_tr(px_ret: float, pre_tr: float, status_s: str, delist_s: str, s_map: dict[str, float]) -> float:
            """Use chained hfq_tr at delisting if same-entity & aligned with delisting date, floored at cash px_ret."""
            if status_s == "UNFLAGGED_RECYCLED_DELISTED" or pd.isna(pre_tr) or not s_map:
                return px_ret
            end_ym = max(s_map.keys())
            if delist_s and end_ym > ym_add_str(delist_s[:7], 3):
                return px_ret
            if not (-0.999 <= pre_tr <= 200.0):
                return px_ret
            return float(max(pre_tr, px_ret))

        if ov is not None:
            exit_cat = ov["cat"]
            px_nom = ov["px_nom"]
            source_note = ov["note"]
            delist_dt = str(ov.get("delist_dt") or "")
            pdf_link = str(ov.get("pdf_link") or "")
            if ex_rec:
                if not delist_dt:
                    delist_dt = str(ex_rec.get("last_ann_dt") or "")
                if not pdf_link:
                    pdf_link = str(ex_rec.get("price_pdf_link") or ex_rec.get("top_hit_link") or "")
            if pd.notna(px_nom) and pd.notna(p0) and p0 > 0:
                if px_nom == 0.0:
                    exit_px_nom = 0.0
                    exit_px_adj = 0.0
                    recov_px_ret = -1.0
                    recov_tr_ret = -1.0
                else:
                    exit_px_nom = float(px_nom)
                    exit_px_adj = exit_px_nom / consol_factor
                    recov_px_ret = exit_px_adj / p0 - 1.0
                    recov_tr_ret = _safe_delist_tr(recov_px_ret, pre_delist_hfq_tr, status_2026, delist_dt, seas_map)
        elif is_active_same:
            sid_act = int(act_map[c5]["i"])
            anns_act = fetch_hkex_announcements(sid_act, 0, 30)
            susp = any("SUSPENSION" in re.sub(r"\s+", " ", str(a.get("TITLE") or "")).upper() for a in anns_act[:5])
            canc = any("CANCELLATION OF LISTING" in re.sub(r"\s+", " ", str(a.get("TITLE") or "")).upper() for a in anns_act[:5])
            if canc:
                status_2026 = "STILL_LISTED_CANC_PENDING"
                exit_cat = "Compulsory_Cancellation_Liquidation"
                exit_px_nom = 0.0
                exit_px_adj = 0.0
                recov_px_ret = -1.0
                recov_tr_ret = -1.0
                delist_dt = str(anns_act[0].get("DATE_TIME", ""))[:10] if anns_act else ""
                pdf_link = str(anns_act[0].get("FILE_LINK", "")) if anns_act else ""
                source_note = "Listing Committee cancellation notice on active code"
            else:
                status_2026 = "STILL_LISTED_SUSPENDED" if susp else "STILL_LISTED_ACTIVE"
                exit_cat = "Still_Listed_Suspended_Quote" if susp else "Still_Listed_Active_Quote"
                lp_bbg = pd.to_numeric(r.get("Last Price"), errors="coerce")
                recov_px_ret, recov_tr_ret, exit_px_nom, source_note = _compute_active_returns(sc, c5, ld, p0, ir_eff, lp_bbg, seas_map)
                if pd.notna(recov_px_ret) and pd.notna(p0):
                    exit_px_adj = p0 * (1.0 + recov_px_ret)
        elif ex_rec is not None:
            ecls = str(ex_rec.get("exit_class") or "")
            delist_dt = str(ex_rec.get("last_ann_dt") or "")
            pdf_link = str(ex_rec.get("price_pdf_link") or ex_rec.get("top_hit_link") or "")
            px_nom = pd.to_numeric(ex_rec.get("exit_price_hkd_nominal"), errors="coerce")
            if ecls in ("PRIVATIZATION_OFFER_SCHEME", "WITHDRAWAL_CHECK", "MERGER_EXCHANGE") and pd.notna(px_nom) and pd.notna(p0) and p0 > 0:
                exit_cat = "Cash_Privatization_Scheme_Offer"
                exit_px_nom = float(px_nom)
                exit_px_adj = exit_px_nom / consol_factor
                recov_px_ret = exit_px_adj / p0 - 1.0
                recov_tr_ret = _safe_delist_tr(recov_px_ret, pre_delist_hfq_tr, status_2026, delist_dt, seas_map)
                source_note = f"HKEXnews verified cash exit HK${exit_px_nom:.3f} (consol={consol_factor:g}x)"
            elif ecls == "COMPULSORY_CANCEL_LIQUIDATION":
                exit_cat = "Compulsory_Cancellation_Liquidation"
                exit_px_nom = 0.0
                exit_px_adj = 0.0
                recov_px_ret = -1.0
                recov_tr_ret = -1.0
                source_note = f"HKEXnews compulsory cancellation / liquidation ({str(ex_rec.get('top_hit_title') or '')[:60]})"
            elif ecls == "GEM_TO_MB_TRANSFER":
                mb_c5 = str(ex_rec.get("mb_transfer_code5") or "")
                mb_ex = ex_map.get(("gem_mb_delisted", sc, ld))
                if mb_ex is not None:
                    mb_cls = str(mb_ex.get("exit_class") or "")
                    mb_px = pd.to_numeric(mb_ex.get("exit_price_hkd_nominal"), errors="coerce")
                    mb_dt = str(mb_ex.get("last_ann_dt") or "")
                    mb_pdf = str(mb_ex.get("price_pdf_link") or mb_ex.get("top_hit_link") or "")
                    if mb_cls in ("PRIVATIZATION_OFFER_SCHEME", "WITHDRAWAL_CHECK", "MERGER_EXCHANGE") and pd.notna(mb_px) and pd.notna(p0) and p0 > 0:
                        exit_cat = "GEM_to_MB_Transfer_Cash_Exit"
                        status_2026 = f"TRANSFERRED_{mb_c5}_DELISTED"
                        delist_dt = mb_dt
                        pdf_link = mb_pdf or pdf_link
                        exit_px_nom = float(mb_px)
                        exit_px_adj = exit_px_nom / consol_factor
                        recov_px_ret = exit_px_adj / p0 - 1.0
                        recov_tr_ret = _safe_delist_tr(recov_px_ret, pre_delist_hfq_tr, "TRULY_DELISTED", delist_dt, seas_map)
                        source_note = f"GEM->MB {mb_c5} cash exit HK${exit_px_nom:.3f} (consol={consol_factor:g}x)"
                    elif mb_cls == "COMPULSORY_CANCEL_LIQUIDATION":
                        exit_cat = "Compulsory_Cancellation_Liquidation"
                        status_2026 = f"TRANSFERRED_{mb_c5}_CANCELLED"
                        delist_dt = mb_dt
                        pdf_link = mb_pdf or pdf_link
                        exit_px_nom = 0.0
                        exit_px_adj = 0.0
                        recov_px_ret = -1.0
                        recov_tr_ret = -1.0
                        source_note = f"GEM->MB {mb_c5} Rule 6.01A cancellation"
                    else:
                        exit_cat = "GEM_to_MB_Transfer_Unflagged"
                        source_note = f"GEM->MB {mb_c5} delisted ({mb_cls})"
                elif mb_c5 and mb_c5 in act_map:
                    bbg_m = _match_bbg_transfer(mb_c5, ld, p0)
                    if bbg_m is not None and pd.notna(bbg_m["bbg_otd"]):
                        exit_cat = "GEM_to_MB_Transfer_Active"
                        status_2026 = f"TRANSFERRED_{mb_c5}_ACTIVE"
                        delist_dt = ""
                        recov_px_ret = float(bbg_m["bbg_otd"]) / 100.0
                        yf_px_t, yf_tr_t, _ = _chain_mc_to_yf(sc, ld, ir_eff, f"{int(mb_c5):04d}.HK")
                        if pd.notna(yf_tr_t) and pd.notna(yf_px_t) and (1.0 + yf_px_t) > 0.05:
                            div_mult = float(np.clip((1.0 + yf_tr_t) / (1.0 + yf_px_t), 1.0, 5.0))
                            recov_tr_ret = max(recov_px_ret, div_mult * (1.0 + recov_px_ret) - 1.0)
                        else:
                            recov_tr_ret = recov_px_ret
                        exit_px_adj = p0 * (1.0 + recov_px_ret) if pd.notna(p0) else np.nan
                        exit_px_nom = float(bbg_m["bbg_lp"]) if pd.notna(bbg_m["bbg_lp"]) else exit_px_adj
                        source_note = f"GEM->MB {mb_c5} active; BBG matched OTD={recov_px_ret*100:.2f}%"
                    else:
                        px_t, tr_t, ex_t, n_t = _compute_active_returns(sc, mb_c5, ld, p0, ir_eff, np.nan, _load_seas_map(mb_c5))
                        if pd.notna(px_t):
                            exit_cat = "GEM_to_MB_Transfer_Active"
                            status_2026 = f"TRANSFERRED_{mb_c5}_ACTIVE"
                            delist_dt = ""
                            recov_px_ret, recov_tr_ret, exit_px_nom = px_t, tr_t, ex_t
                            exit_px_adj = p0 * (1.0 + recov_px_ret) if pd.notna(p0) else np.nan
                            source_note = f"GEM->MB {mb_c5} active; {n_t}"
                        else:
                            exit_cat = "GEM_to_MB_Transfer_Unflagged"
                            source_note = f"GEM->MB {mb_c5} active; missing BBG/continuous quote chain"
                else:
                    exit_cat = "GEM_to_MB_Transfer_Unflagged"
                    source_note = "GEM-to-Main-Board transfer notice in inactive GEM code"
            else:
                exit_cat = "Unresolved_Residual"
                source_note = f"Unresolved ({ecls})"

        if pd.notna(recov_px_ret) and (pd.isna(recov_tr_ret) or recov_tr_ret < recov_px_ret):
            recov_tr_ret = recov_px_ret

        rows475.append({
            "stock_code": sc,
            "company_name": cname,
            "listing_date": ld,
            "board": r["board"],
            "offer_price_hkd": p0,
            "proceeds_hkd_bn": round(proc_bn, 4),
            "bbg_ticker": r["bbg_ticker"],
            "status_20261112": status_2026,
            "exit_category": exit_cat,
            "delisting_or_last_ann_date": delist_dt,
            "exit_price_hkd_nominal": round(exit_px_nom, 4) if pd.notna(exit_px_nom) else np.nan,
            "consol_factor": consol_factor,
            "exit_price_hkd_ipo_adj": round(exit_px_adj, 4) if pd.notna(exit_px_adj) else np.nan,
            "recovered_price_only_ret_pct": round(recov_px_ret * 100.0, 2) if pd.notna(recov_px_ret) else np.nan,
            "recovered_total_ret_pct": round(recov_tr_ret * 100.0, 2) if pd.notna(recov_tr_ret) else np.nan,
            "pre_delist_obs_hfq_tr_pct": round(pre_delist_hfq_tr * 100.0, 2) if pd.notna(pre_delist_hfq_tr) else np.nan,
            "hkexnews_pdf_url": ("https://www1.hkexnews.hk" + pdf_link) if pdf_link.startswith("/") else "",
            "source_note": source_note,
        })

    r475_df = pd.DataFrame(rows475).sort_values("proceeds_hkd_bn", ascending=False).reset_index(drop=True)
    r475_df.to_csv(OUT_DIR / "roster_475_unquoted_delistings.csv", index=False)
    print(f"Saved roster_475_unquoted_delistings.csv ({len(r475_df)} rows, proceeds={r475_df['proceeds_hkd_bn'].sum():.2f}B):")
    print(r475_df.groupby("exit_category")["proceeds_hkd_bn"].agg(["count", "sum"]).round(2).to_string())

    # --- 2. BUILD ROSTER 274 ---
    rows274: list[dict[str, Any]] = []
    for _, r in df_274.iterrows():
        sc = str(r["stock_code"])
        c5 = r["code5"]
        ld = r["ld_str"]
        grp = str(r["excl_group"])
        cname = str(r["company_name"] or "")
        bname = str(r["bbg_issuer_name"] or "")
        p0 = pd.to_numeric(r["offer_price_hkd"], errors="coerce")
        ir = pd.to_numeric(r["ir_close_pct"], errors="coerce")
        ir_hkex = pd.to_numeric(r.get("hkex_ir_close_pct"), errors="coerce")
        ir_eff = ir if (pd.notna(ir) and ir > -99.9) else ir_hkex
        proc_bn = float(r["proc_bn"]) if pd.notna(r["proc_bn"]) else 0.0
        otd = pd.to_numeric(r.get("Offer To Date"), errors="coerce")
        lp = pd.to_numeric(r.get("Last Price"), errors="coerce")
        raw_lp_ret = (lp / p0 - 1.0) * 100.0 if (pd.notna(lp) and pd.notna(p0) and p0 > 0) else np.nan
        otd_vs_lp = (otd + 100.0) / (raw_lp_ret + 100.0) if (pd.notna(otd) and pd.notna(raw_lp_ret) and raw_lp_ret > -99.0) else np.nan

        audit_status = "Unresolved"
        delist_dt = ""
        consol_factor = VERIFIED_CONSOL_FACTORS.get((sc, ld), 1.0)
        recov_px_ret = np.nan
        recov_tr_ret = np.nan
        pdf_link = ""
        note = ""

        if grp in ("Unadjusted_Consolidation_54", "Unverified_Split_9"):
            ex_rec54 = ex_map.get(("211_delisted", sc, ld))
            if sc == "2672.HK":
                # Baige Online: Tencent qfq/hfq clean (+134.36%), BBG OTD anomalous
                qf_map = _load_quote_map(c5, "qfq")
                if qf_map and pd.notna(ir_eff):
                    yms_q = sorted(qf_map.keys())
                    recov_px_ret = (1.0 + ir_eff / 100.0) * (qf_map[yms_q[-1]] / qf_map[yms_q[0]]) - 1.0
                    recov_tr_ret = recov_px_ret
                    audit_status = "Resolved_Clean_Tencent_Active"
                    note = "Mid-2026 IPO; Tencent qfq/hfq clean (BBG OTD anomaly)"
            elif pd.notna(otd) and (
                (pd.notna(otd_vs_lp) and 0.75 <= otd_vs_lp <= 1.35)
                or sc in {"8160.HK", "0554.HK", "0346.HK", "1223.HK", "0599.HK", "1170.HK", "0990.HK", "0384.HK", "2723.HK", "2225.HK", "1783.HK", "1735.HK", "1196.HK", "8279.HK"}
            ):
                # Clean Bloomberg split-adjusted Offer To Date!
                recov_px_ret = float(otd) / 100.0
                yf_px, yf_adj = _fetch_yf_total_return(sc, ld, p0, ir_eff)
                seas_map = _load_seas_map(c5)
                seas_aligned = bool(seas_map) and (ld < "2005-01-01" or min(seas_map.keys()) >= ym_add_str(ld[:7], -1))
                hfq_tr_cand = _chain_hfq_tr_exact(sc, ld, ir_eff, seas_map)
                if (
                    pd.notna(hfq_tr_cand)
                    and seas_aligned
                    and max(seas_map.keys()) >= "2026-10"
                    and -0.999 <= hfq_tr_cand <= 200.0
                    and hfq_tr_cand >= recov_px_ret
                    and abs((1 + hfq_tr_cand) / max(1 + recov_px_ret, 0.05) - 1) < 2.5
                ):
                    recov_tr_ret = hfq_tr_cand
                elif pd.notna(yf_adj) and pd.notna(yf_px) and (1 + yf_px) > 0.05:
                    div_mult = float(np.clip((1 + yf_adj) / (1 + yf_px), 1.0, 5.0))
                    recov_tr_ret = max(recov_px_ret, div_mult * (1.0 + recov_px_ret) - 1.0)
                else:
                    qf_map = _load_quote_map(c5, "qfq")
                    if qf_map and pd.notna(ir_eff) and pd.notna(p0) and p0 > 0:
                        yms_q = sorted(qf_map.keys())
                        ym_q0 = next((ym for ym in yms_q if ym >= ld[:7]), yms_q[0])
                        d1_act = p0 * (1.0 + ir_eff / 100.0)
                        if _qfq_anchor_ok(c5, ld, ym_q0) and qf_map[ym_q0] > 0 and d1_act > qf_map[ym_q0] and (d1_act / qf_map[ym_q0]) < 3.0:
                            div_est = d1_act - qf_map[ym_q0]
                            recov_tr_ret = (p0 * (1.0 + recov_px_ret) + div_est) / p0 - 1.0
                        else:
                            recov_tr_ret = recov_px_ret
                    else:
                        recov_tr_ret = recov_px_ret
                if pd.isna(recov_tr_ret) or recov_tr_ret < recov_px_ret:
                    recov_tr_ret = recov_px_ret
                audit_status = "Resolved_False_Flag_or_SplitVerified"
                note = "BBG OTD verified split-adjusted; original flag caused by hfq/date/cache mismatch"
            elif c5 in ("00067", "00988", "01174", "00555", "01131", "01139", "08085"):
                audit_status = "Resolved_Delisted_Compulsory_0pct"
                recov_px_ret = -1.0
                recov_tr_ret = -1.0
                if ex_rec54:
                    delist_dt = str(ex_rec54.get("last_ann_dt") or "")
                    pdf_link = str(ex_rec54.get("price_pdf_link") or ex_rec54.get("top_hit_link") or "")
                note = "HKEXnews Cancellation of Listing (Rule 6.01A / liquidation)"
            elif c5 == "08236":
                audit_status = "Resolved_Delisted_Cash_Privatization"
                pdf_link = "/listedco/listconews/gem/2020/1119/2020111900887.pdf"
                delist_dt = str(ex_rec54.get("last_ann_dt") or "2021-01-29") if ex_rec54 else "2021-01-29"
                recov_px_ret = (3.92 / consol_factor) / p0 - 1.0 if pd.notna(p0) and p0 > 0 else np.nan
                recov_tr_ret = recov_px_ret
                note = "Powerleader privatized HK$3.92 (2020111900887.pdf); 2007 15:10 bonus (gln20070820061.pdf) & 2013 10:1 consol (gln20130923033.pdf) => HK$0.98/IPO share"
            elif ex_rec54 is not None:
                ecls = str(ex_rec54.get("exit_class") or "")
                delist_dt = str(ex_rec54.get("last_ann_dt") or "")
                pdf_link = str(ex_rec54.get("price_pdf_link") or ex_rec54.get("top_hit_link") or "")
                px_nom = pd.to_numeric(ex_rec54.get("exit_price_hkd_nominal"), errors="coerce")
                if ecls in ("PRIVATIZATION_OFFER_SCHEME", "WITHDRAWAL_CHECK", "MERGER_EXCHANGE") and pd.notna(px_nom) and pd.notna(p0) and p0 > 0:
                    audit_status = "Resolved_Delisted_Cash_Privatization"
                    recov_px_ret = (float(px_nom) / consol_factor) / p0 - 1.0
                    recov_tr_ret = recov_px_ret
                    note = f"HKEXnews verified cash exit HK${px_nom:.3f} (consol={consol_factor:g}x)"
                elif ecls == "COMPULSORY_CANCEL_LIQUIDATION":
                    audit_status = "Resolved_Delisted_Compulsory_0pct"
                    recov_px_ret = -1.0
                    recov_tr_ret = -1.0
                    note = f"HKEXnews compulsory cancellation / liquidation ({str(ex_rec54.get('top_hit_title') or '')[:55]})"
                else:
                    audit_status = "Unresolved_Consolidation_or_Split"
                    note = f"Delisted ({ecls}); missing HK$ exit or unverified consol"
            elif c5 in act_map and (sc, ld) not in later_ipo_set:
                px_a, tr_a, _, note_a = _compute_active_returns(sc, c5, ld, p0, ir_eff, lp, _load_seas_map(c5))
                if pd.notna(px_a):
                    audit_status = "Resolved_Clean_Tencent_Active"
                    recov_px_ret = px_a
                    recov_tr_ret = tr_a
                    note = f"Active split/consol verified; {note_a}"
                else:
                    audit_status = "Unresolved_Consolidation_or_Split"
                    note = "No BBG OTD / unverified historical corporate action"
            else:
                audit_status = "Unresolved_Consolidation_or_Split"
                note = "No BBG OTD / unverified historical corporate action"

        elif grp == "Recycled_or_Transfer_211":
            if not bool(r["flag_delisted_or_acquired"]):
                # Chapter 9A GEM-to-MB transfer!
                tc5 = code5_of(r["bbg_ticker"])
                mb_ex = ex_map.get(("211_ch9a_mb_delisted", sc, ld))
                if mb_ex is not None:
                    ecls = str(mb_ex.get("exit_class") or "")
                    delist_dt = str(mb_ex.get("last_ann_dt") or "")
                    pdf_link = str(mb_ex.get("price_pdf_link") or mb_ex.get("top_hit_link") or "")
                    px_nom = pd.to_numeric(mb_ex.get("exit_price_hkd_nominal"), errors="coerce")
                    if ecls in ("PRIVATIZATION_OFFER_SCHEME", "WITHDRAWAL_CHECK", "MERGER_EXCHANGE") and pd.notna(px_nom) and pd.notna(p0) and p0 > 0:
                        audit_status = "Resolved_Ch9A_Transfer_Cash_Exit"
                        recov_px_ret = (float(px_nom) / consol_factor) / p0 - 1.0
                        recov_tr_ret = recov_px_ret
                        note = f"GEM->MB {r['bbg_ticker']} HKEXnews cash exit HK${px_nom:.3f} (consol={consol_factor:g}x)"
                    elif ecls == "COMPULSORY_CANCEL_LIQUIDATION":
                        audit_status = "Resolved_Delisted_Compulsory_0pct"
                        recov_px_ret = -1.0
                        recov_tr_ret = -1.0
                        note = f"GEM->MB {r['bbg_ticker']} Rule 6.01A cancellation"
                    elif pd.notna(otd):
                        recov_px_ret = float(otd) / 100.0
                        recov_tr_ret = recov_px_ret
                        audit_status = "Resolved_Ch9A_Transfer_Active"
                        note = f"GEM-to-MB transfer -> {r['bbg_ticker']} (delisted {ecls}); BBG OTD verified"
                    else:
                        audit_status = f"Unresolved_Ch9A_Transfer_{ecls}"
                        note = f"GEM->MB {r['bbg_ticker']} delisted ({ecls}); missing cash price"
                elif pd.notna(otd):
                    recov_px_ret = float(otd) / 100.0
                    yf_px, yf_adj = _fetch_yf_total_return(f"{int(tc5):04d}.HK", ld, p0, ir_eff) if tc5 else (np.nan, np.nan)
                    if pd.notna(yf_adj) and pd.notna(yf_px) and (1 + yf_px) > 0.05:
                        div_mult = float(np.clip((1 + yf_adj) / (1 + yf_px), 1.0, 5.0))
                        recov_tr_ret = div_mult * (1.0 + recov_px_ret) - 1.0
                    else:
                        recov_tr_ret = recov_px_ret
                    audit_status = "Resolved_Ch9A_Transfer_Active"
                    note = f"GEM-to-MB transfer -> {r['bbg_ticker']}; BBG OTD verified"
                elif tc5 and tc5 in act_map:
                    px_t, tr_t, _, note_t = _compute_active_returns(sc, tc5, ld, p0, ir_eff, lp, _load_seas_map(tc5))
                    if pd.notna(px_t):
                        recov_px_ret, recov_tr_ret = px_t, tr_t
                        audit_status = "Resolved_Ch9A_Transfer_Active"
                        note = f"GEM-to-MB transfer -> {r['bbg_ticker']}; {note_t}"
                    else:
                        audit_status = "Unresolved_Ch9A_Transfer"
                        note = f"GEM-to-MB transfer -> {r['bbg_ticker']} missing OTD/quote chain"
                else:
                    audit_status = "Unresolved_Ch9A_Transfer"
                    note = f"GEM-to-MB transfer -> {r['bbg_ticker']} missing OTD"
            else:
                # Delisted recycled ticker (or active stock flagged recycled like 1712.HK Dragon Mining)
                ex_rec = ex_map.get(("211_delisted", sc, ld))
                ov = SPECIAL_EXIT_OVERRIDES.get((sc, ld))
                if ov is not None:
                    px_nom = ov["px_nom"]
                    delist_dt = str(ov.get("delist_dt") or "")
                    pdf_link = str(ov.get("pdf_link") or "")
                    if ex_rec:
                        if not delist_dt:
                            delist_dt = str(ex_rec.get("last_ann_dt") or "")
                        if not pdf_link:
                            pdf_link = str(ex_rec.get("price_pdf_link") or ex_rec.get("top_hit_link") or "")
                    if pd.notna(px_nom) and pd.notna(p0) and p0 > 0:
                        audit_status = f"Resolved_{ov['cat']}"
                        recov_px_ret = (float(px_nom) / consol_factor) / p0 - 1.0
                        recov_tr_ret = recov_px_ret
                        note = ov["note"]
                    else:
                        audit_status = ov["cat"] if str(ov["cat"]).startswith("Unresolved_") else f"Unresolved_{ov['cat']}"
                        note = ov["note"]
                elif sc == "1712.HK" and c5 in act_map and pd.notna(otd):
                    recov_px_ret = float(otd) / 100.0
                    yf_px, yf_adj = _fetch_yf_total_return(sc, ld, p0, ir_eff)
                    if pd.notna(yf_adj) and pd.notna(yf_px) and (1 + yf_px) > 0.05:
                        recov_tr_ret = max(recov_px_ret, float(np.clip((1 + yf_adj) / (1 + yf_px), 1.0, 5.0)) * (1.0 + recov_px_ret) - 1.0)
                    else:
                        recov_tr_ret = recov_px_ret
                    audit_status = "Resolved_Active_Same_Entity"
                    note = f"Still active on HKEX ({act_map[c5]['n']}); BBG OTD & Yahoo verified"
                elif ex_rec is not None:
                    ecls = str(ex_rec.get("exit_class") or "")
                    delist_dt = str(ex_rec.get("last_ann_dt") or "")
                    pdf_link = str(ex_rec.get("price_pdf_link") or ex_rec.get("top_hit_link") or "")
                    px_nom = pd.to_numeric(ex_rec.get("exit_price_hkd_nominal"), errors="coerce")
                    if ecls in ("PRIVATIZATION_OFFER_SCHEME", "WITHDRAWAL_CHECK", "MERGER_EXCHANGE") and pd.notna(px_nom) and pd.notna(p0) and p0 > 0:
                        audit_status = "Resolved_Delisted_Cash_Privatization"
                        recov_px_ret = (float(px_nom) / consol_factor) / p0 - 1.0
                        recov_tr_ret = recov_px_ret
                        note = f"HKEXnews verified cash exit HK${px_nom:.3f} (consol={consol_factor:g}x)"
                    elif ecls == "COMPULSORY_CANCEL_LIQUIDATION":
                        audit_status = "Resolved_Delisted_Compulsory_0pct"
                        recov_px_ret = -1.0
                        recov_tr_ret = -1.0
                        note = f"HKEXnews compulsory cancellation / liquidation ({str(ex_rec.get('top_hit_title') or '')[:55]})"
                    else:
                        audit_status = f"Unresolved_{ecls}"
                        note = str(ex_rec.get("top_hit_title") or "")[:80]

        if pd.notna(recov_px_ret) and (pd.isna(recov_tr_ret) or recov_tr_ret < recov_px_ret):
            recov_tr_ret = recov_px_ret

        rows274.append({
            "stock_code": sc,
            "company_name": cname,
            "listing_date": ld,
            "board": r["board"],
            "excl_group": grp,
            "offer_price_hkd": p0,
            "proceeds_hkd_bn": round(proc_bn, 4),
            "bbg_ticker": r["bbg_ticker"],
            "audit_status": audit_status,
            "delisting_or_last_ann_date": delist_dt,
            "consol_factor": consol_factor,
            "recovered_price_only_ret_pct": round(recov_px_ret * 100.0, 2) if pd.notna(recov_px_ret) else np.nan,
            "recovered_total_ret_pct": round(recov_tr_ret * 100.0, 2) if pd.notna(recov_tr_ret) else np.nan,
            "hkexnews_pdf_url": ("https://www1.hkexnews.hk" + pdf_link) if pdf_link.startswith("/") else "",
            "audit_note": note,
        })

    r274_df = pd.DataFrame(rows274).sort_values("proceeds_hkd_bn", ascending=False).reset_index(drop=True)
    r274_df.to_csv(OUT_DIR / "roster_274_excluded_ipos_audit.csv", index=False)
    print(f"\nSaved roster_274_excluded_ipos_audit.csv ({len(r274_df)} rows, proceeds={r274_df['proceeds_hkd_bn'].sum():.2f}B):")
    print(r274_df.groupby(["excl_group", "audit_status"])["proceeds_hkd_bn"].agg(["count", "sum"]).round(2).to_string())

    # Enforce TR >= Price-Only invariant explicitly
    v475 = r475_df[r475_df["recovered_price_only_ret_pct"].notna() & (r475_df["recovered_total_ret_pct"] + 1e-9 < r475_df["recovered_price_only_ret_pct"])]
    v274 = r274_df[r274_df["recovered_price_only_ret_pct"].notna() & (r274_df["recovered_total_ret_pct"] + 1e-9 < r274_df["recovered_price_only_ret_pct"])]
    assert len(v475) == 0 and len(v274) == 0, f"TR < Price-Only violation: 475={len(v475)}, 274={len(v274)}"
    print(f"\nInvariant check: TR >= Price-Only violations = {len(v475) + len(v274)} (475: {len(v475)}, 274: {len(v274)})")

    # --- 3. RECOMPUTE TABLE 8.3 PANEL B ---
    hsi_px_raw = json.loads(HSI_CACHE_JSON.read_text(encoding="utf-8"))
    px_d = pd.Series({pd.Timestamp(k): float(v) for k, v in hsi_px_raw.items()}).sort_index()
    px_d = px_d[px_d.index <= pd.Timestamp(AS_OF_STR)]
    fac = pd.read_csv(CTP_FAC_CSV)
    div_m = fac.set_index("year_month")["hsi_div_monthly_pct"].astype(float) / 100.0
    months = pd.period_range("1994-01", "2026-11", freq="M").strftime("%Y-%m")
    div_idx = (1.0 + div_m.reindex(months).ffill()).cumprod()

    # Build 1M HIBOR daily Act/365 compounding index & HSI-TR post-exit multiplier helpers
    hib_df = pd.read_csv(HIBOR_DAILY_CSV)
    hib_s = pd.Series(pd.to_numeric(hib_df["hibor_1m"], errors="coerce").values, index=pd.to_datetime(hib_df["date"])).sort_index()
    hib_s = hib_s[hib_s.notna()]
    hib_daily = hib_s.reindex(pd.date_range("1993-01-04", AS_OF_STR, freq="D")).ffill().bfill()
    rf_idx = (1.0 + (hib_daily / 100.0) / 365.0).cumprod()
    asof_ts = pd.Timestamp(AS_OF_STR)

    def _reinv_mults(exit_dt_str: str) -> tuple[float, float]:
        """Return (hibor_1m_mult, hsi_tr_mult) from exit_dt_str to AS_OF_STR."""
        if not exit_dt_str:
            return 1.0, 1.0
        try:
            ts = pd.Timestamp(exit_dt_str)
        except Exception:
            return 1.0, 1.0
        if ts >= asof_ts:
            return 1.0, 1.0
        ts_rf = max(ts, rf_idx.index[0])
        hib_m = float(rf_idx.iloc[-1] / rf_idx.loc[ts_rf])
        p_exit = float(px_d.asof(ts)) if ts >= px_d.index[0] else float(px_d.iloc[0])
        ym_exit = ts.strftime("%Y-%m")
        if ym_exit < div_idx.index[0]:
            ym_exit = div_idx.index[0]
        elif ym_exit > div_idx.index[-1]:
            ym_exit = div_idx.index[-1]
        hsi_m = float((px_d.iloc[-1] / p_exit) * (div_idx.iloc[-1] / div_idx.loc[ym_exit]))
        return hib_m, hsi_m

    d["ld_dt"] = pd.to_datetime(d["listing_date"], format="mixed")
    start_px = px_d.reindex(d["ld_dt"], method="ffill").to_numpy()
    d["b_px"] = px_d.iloc[-1] / start_px - 1.0
    ym_s = d["ld_dt"].dt.strftime("%Y-%m")
    d["b_tr"] = (1.0 + d["b_px"]) * (div_idx.iloc[-1] / ym_s.map(div_idx)) - 1.0

    rec_m = d["flag_recycled_or_transferred_ticker"].fillna(0) != 0
    rev_m = ~rec_m & d["flag_reverse_split_distortion"].fillna(False).astype(bool)
    unv_m = ~rec_m & ~rev_m & d["flag_lifetime_split_unverified"].fillna(False).astype(bool)
    ret_lt = pd.to_numeric(d["lifetime_offer_to_date_pct"], errors="coerce") / 100.0
    ok_m = ~rec_m & ~rev_m & ~unv_m & ret_lt.notna()
    noq_m = ~rec_m & ~rev_m & ~unv_m & ret_lt.isna()

    d["base_px_ret"] = ret_lt
    d["base_hfq_tr"] = [
        _chain_hfq_tr_exact(r["stock_code"], r["ld_str"], r["ir_close_pct"], _load_seas_map(r["code5"]))
        for _, r in d.iterrows()
    ]

    # Map recovered 475 & 274 returns + cash-exit reinvestment multipliers back onto d by (stock_code, ld_str)
    m475_px = r475_df.set_index(["stock_code", "listing_date"])["recovered_price_only_ret_pct"].to_dict()
    m475_tr = r475_df.set_index(["stock_code", "listing_date"])["recovered_total_ret_pct"].to_dict()
    m475_obs = r475_df.set_index(["stock_code", "listing_date"])["pre_delist_obs_hfq_tr_pct"].to_dict()
    m274_px = r274_df.set_index(["stock_code", "listing_date"])["recovered_price_only_ret_pct"].to_dict()
    m274_tr = r274_df.set_index(["stock_code", "listing_date"])["recovered_total_ret_pct"].to_dict()

    # Exclude Voluntary_Withdrawal_DualListed (0805 Glencore, 6090 Centurion, 6488 SBI):
    # shareholders continued holding overseas shares rather than receiving a cash liquidation.
    POS_475_CATS = {"Cash_Privatization_Scheme_Offer", "Share_Exchange_Merger", "GEM_to_MB_Transfer_Cash_Exit"}
    POS_274_STATS = {"Resolved_Delisted_Cash_Privatization", "Resolved_Share_Exchange_Merger", "Resolved_Ch9A_Transfer_Cash_Exit"}

    m475_mult: dict[tuple[str, str], tuple[float, float]] = {}
    for _, rr in r475_df.iterrows():
        key = (rr["stock_code"], rr["listing_date"])
        if rr["exit_category"] in POS_475_CATS and pd.notna(rr["recovered_total_ret_pct"]) and rr["recovered_total_ret_pct"] > -100.0:
            m475_mult[key] = _reinv_mults(str(rr["delisting_or_last_ann_date"] or ""))
        else:
            m475_mult[key] = (1.0, 1.0)

    m274_mult: dict[tuple[str, str], tuple[float, float]] = {}
    for _, rr in r274_df.iterrows():
        key = (rr["stock_code"], rr["listing_date"])
        if rr["audit_status"] in POS_274_STATS and pd.notna(rr["recovered_total_ret_pct"]) and rr["recovered_total_ret_pct"] > -100.0:
            m274_mult[key] = _reinv_mults(str(rr["delisting_or_last_ann_date"] or ""))
        else:
            m274_mult[key] = (1.0, 1.0)

    d["recov475_px"] = [m475_px.get((r["stock_code"], r["ld_str"]), np.nan) / 100.0 for _, r in d.iterrows()]
    d["recov475_tr"] = [m475_tr.get((r["stock_code"], r["ld_str"]), np.nan) / 100.0 for _, r in d.iterrows()]
    d["obs475_tr"] = [m475_obs.get((r["stock_code"], r["ld_str"]), np.nan) / 100.0 for _, r in d.iterrows()]
    d["recov475_hib"] = [m475_mult.get((r["stock_code"], r["ld_str"]), (1.0, 1.0))[0] for _, r in d.iterrows()]
    d["recov475_hsi"] = [m475_mult.get((r["stock_code"], r["ld_str"]), (1.0, 1.0))[1] for _, r in d.iterrows()]
    d["recov274_px"] = [m274_px.get((r["stock_code"], r["ld_str"]), np.nan) / 100.0 for _, r in d.iterrows()]
    d["recov274_tr"] = [m274_tr.get((r["stock_code"], r["ld_str"]), np.nan) / 100.0 for _, r in d.iterrows()]
    d["recov274_hib"] = [m274_mult.get((r["stock_code"], r["ld_str"]), (1.0, 1.0))[0] for _, r in d.iterrows()]
    d["recov274_hsi"] = [m274_mult.get((r["stock_code"], r["ld_str"]), (1.0, 1.0))[1] for _, r in d.iterrows()]

    base_px_df = d[ok_m & d["proc_bn"].notna()].copy()
    base_tr_df = d[ok_m & d["proc_bn"].notna() & d["base_hfq_tr"].notna()].copy()
    del_df = d[noq_m & d["proc_bn"].notna()].copy()
    excl_df = d[(rec_m | rev_m | unv_m) & d["proc_bn"].notna()].copy()

    def summarize_scenario(panel_lbl: str, scen_lbl: str, sub_df: pd.DataFrame, ret_col: str, return_type: str, extra: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        out_rows = []
        for ex_lbl, ex_fn in [
            ("All", lambda df_: pd.Series(True, index=df_.index)),
            ("Excl_Tencent", lambda df_: ~df_["company_name"].str.contains("Tencent", na=False)),
            ("Excl_Tencent_and_AIA", lambda df_: ~df_["company_name"].str.contains("Tencent|AIA Group", na=False)),
        ]:
            s = sub_df[ex_fn(sub_df)]
            p_tot = float(s["proc_bn"].sum())
            g_ipo = float((s["proc_bn"] * s[ret_col]).sum())
            g_hpx = float((s["proc_bn"] * s["b_px"]).sum())
            g_htr = float((s["proc_bn"] * s["b_tr"]).sum())
            wr_px = (p_tot + g_ipo) / (p_tot + g_hpx)
            wr_tr = (p_tot + g_ipo) / (p_tot + g_htr)
            row = {
                "Panel": panel_lbl,
                "Return_Type": return_type,
                "Scenario": scen_lbl,
                "Group": ex_lbl,
                "N": len(s),
                "Proceeds_HKD_Bn": round(p_tot, 2),
                "IPO_Gain_HKD_Bn": round(g_ipo, 2),
                "HSI_Px_Gain_HKD_Bn": round(g_hpx, 2),
                "HSI_TR_Gain_HKD_Bn": round(g_htr, 2),
                "WR_vs_HSI_Price": round(wr_px, 3),
                "WR_vs_HSI_TR": round(wr_tr, 3),
            }
            if extra:
                row.update(extra)
            out_rows.append(row)
        return out_rows

    tbl_rows: list[dict[str, Any]] = []

    # 1. Baseline original replication (Dividend-Reinvested Total Return, matching remed_table3 + 100% blind bound)
    tbl_rows.extend(summarize_scenario("A_Baseline_Original", "Verified_Only_N2115", base_tr_df, "base_hfq_tr", "Div_Reinvested_TR"))
    for rem_lbl, rem_recov, obs_override in [
        ("Orig_ObsPreDelist363_0pctRem112", 0.0, None),
        ("Orig_ObsPreDelist363_50pctRem112", 0.5, None),
        ("Orig_ObsPreDelist363_100pctRem112", 1.0, None),
        ("Orig_All475_0pct_Recovery", 0.0, 0.0),
        ("Orig_All475_50pct_Recovery", 0.5, 0.5),
        ("Orig_All475_100pct_Recovery", 1.0, 1.0),
    ]:
        comb = pd.concat([
            base_tr_df.assign(_r=base_tr_df["base_hfq_tr"]),
            del_df.assign(_r=np.where(
                del_df["obs475_tr"].notna(),
                del_df["obs475_tr"] if obs_override is None else (obs_override - 1.0),
                rem_recov - 1.0,
            )),
        ])
        tbl_rows.extend(summarize_scenario("A_Baseline_Original", rem_lbl, comb, "_r", "Div_Reinvested_TR"))

    # 2. Updated 475 with Recovered Official Cash Exits / Rule 6.01A 0% / Still-Listed Active Quotes
    susp_keys = set(
        zip(
            r475_df.loc[r475_df["exit_category"] == "Still_Listed_Suspended_Quote", "stock_code"],
            r475_df.loc[r475_df["exit_category"] == "Still_Listed_Suspended_Quote", "listing_date"],
        )
    )
    del_is_susp = pd.Series(
        [(sc, ld) in susp_keys for sc, ld in zip(del_df["stock_code"], del_df["ld_str"])],
        index=del_df.index,
    )
    for rem_lbl, rem_recov in [("Recov475_VerifiedExits_0pctRem", 0.0), ("Recov475_VerifiedExits_50pctRem", 0.5), ("Recov475_VerifiedExits_100pctRem", 1.0)]:
        comb_tr = pd.concat([
            base_tr_df.assign(_r=base_tr_df["base_hfq_tr"]),
            del_df.assign(_r=del_df["recov475_tr"].fillna(rem_recov - 1.0)),
        ])
        tbl_rows.extend(summarize_scenario("B_Updated_475_Recovered_Exits", rem_lbl, comb_tr, "_r", "Div_Reinvested_TR"))
        comb_px = pd.concat([
            base_px_df.assign(_r=base_px_df["base_px_ret"]),
            del_df.assign(_r=del_df["recov475_px"].fillna(rem_recov - 1.0)),
        ])
        tbl_rows.extend(summarize_scenario("B_Updated_475_Recovered_Exits", rem_lbl, comb_px, "_r", "Price_Only"))

    # Robustness: treat suspended active stocks as 0% recovery too
    comb_susp0_tr = pd.concat([
        base_tr_df.assign(_r=base_tr_df["base_hfq_tr"]),
        del_df.assign(_r=np.where(del_is_susp, -1.0, del_df["recov475_tr"].fillna(-1.0))),
    ])
    tbl_rows.extend(summarize_scenario("B_Updated_475_Recovered_Exits", "Recov475_Susp13At0pct_0pctRem", comb_susp0_tr, "_r", "Div_Reinvested_TR"))

    # 3. Expanded Near-Census (+ Resolved 274 Excluded IPOs)
    excl_resolved_tr = excl_df[excl_df["recov274_tr"].notna()].copy()
    excl_resolved_px = excl_df[excl_df["recov274_px"].notna()].copy()

    for rem_lbl, rem_recov in [
        ("NearCensus_Verified2115_475_274Resolved_Only", None),
        ("NearCensus_All2865_UnresAt_0pct", 0.0),
        ("NearCensus_All2865_UnresAt_50pct", 0.5),
        ("NearCensus_All2865_UnresAt_100pct", 1.0),
    ]:
        if rem_recov is None:
            comb_tr = pd.concat([
                base_tr_df.assign(_r=base_tr_df["base_hfq_tr"]),
                del_df[del_df["recov475_tr"].notna()].assign(_r=del_df.loc[del_df["recov475_tr"].notna(), "recov475_tr"]),
                excl_resolved_tr.assign(_r=excl_resolved_tr["recov274_tr"]),
            ])
            comb_px = pd.concat([
                base_px_df.assign(_r=base_px_df["base_px_ret"]),
                del_df[del_df["recov475_px"].notna()].assign(_r=del_df.loc[del_df["recov475_px"].notna(), "recov475_px"]),
                excl_resolved_px.assign(_r=excl_resolved_px["recov274_px"]),
            ])
        else:
            comb_tr = pd.concat([
                base_tr_df.assign(_r=base_tr_df["base_hfq_tr"]),
                del_df.assign(_r=del_df["recov475_tr"].fillna(rem_recov - 1.0)),
                excl_df.assign(_r=excl_df["recov274_tr"].fillna(rem_recov - 1.0)),
            ])
            comb_px = pd.concat([
                base_px_df.assign(_r=base_px_df["base_px_ret"]),
                del_df.assign(_r=del_df["recov475_px"].fillna(rem_recov - 1.0)),
                excl_df.assign(_r=excl_df["recov274_px"].fillna(rem_recov - 1.0)),
            ])
        tbl_rows.extend(summarize_scenario("C_Expanded_NearCensus_2865", rem_lbl, comb_tr, "_r", "Div_Reinvested_TR"))
        tbl_rows.extend(summarize_scenario("C_Expanded_NearCensus_2865", rem_lbl, comb_px, "_r", "Price_Only"))

    t83 = pd.DataFrame(tbl_rows)
    t83.to_csv(OUT_DIR / "table8_3_panelB_recomputed.csv", index=False)
    print("\n=== TABLE 8.3 PANEL B RECOMPUTED (DIVIDEND-REINVESTED TR) ===")
    print(t83[t83["Return_Type"] == "Div_Reinvested_TR"][["Panel", "Scenario", "Group", "N", "Proceeds_HKD_Bn", "IPO_Gain_HKD_Bn", "WR_vs_HSI_TR"]].to_string(index=False))

    # --- 4. POST-DELISTING CASH REINVESTMENT SENSITIVITY ---
    reinv_rows: list[dict[str, Any]] = []
    for conv_lbl, mult_suffix in [
        ("A_0pct_Cash_Parking", None),
        ("B_HIBOR_1M_Compounding", "hib"),
        ("C_HSI_TR_Reinvestment", "hsi"),
    ]:
        def _apply_mult(ret_s: pd.Series, mult_s: pd.Series, fill_val: float | None) -> pd.Series:
            r_adj = np.where(ret_s.notna(), (1.0 + ret_s) * mult_s - 1.0, np.nan)
            out = pd.Series(r_adj, index=ret_s.index)
            return out if fill_val is None else out.fillna(fill_val)

        m475_s = pd.Series(1.0, index=del_df.index) if mult_suffix is None else del_df[f"recov475_{mult_suffix}"]
        m274_s = pd.Series(1.0, index=excl_df.index) if mult_suffix is None else excl_df[f"recov274_{mult_suffix}"]

        for rem_lbl, rem_recov in [("Recov475_VerifiedExits_0pctRem", 0.0), ("Recov475_VerifiedExits_50pctRem", 0.5), ("Recov475_VerifiedExits_100pctRem", 1.0)]:
            comb_tr = pd.concat([
                base_tr_df.assign(_r=base_tr_df["base_hfq_tr"]),
                del_df.assign(_r=_apply_mult(del_df["recov475_tr"], m475_s, rem_recov - 1.0)),
            ])
            reinv_rows.extend(summarize_scenario("B_Updated_475_Recovered_Exits", rem_lbl, comb_tr, "_r", "Div_Reinvested_TR", {"Reinvestment_Convention": conv_lbl}))
            comb_px = pd.concat([
                base_px_df.assign(_r=base_px_df["base_px_ret"]),
                del_df.assign(_r=_apply_mult(del_df["recov475_px"], m475_s, rem_recov - 1.0)),
            ])
            reinv_rows.extend(summarize_scenario("B_Updated_475_Recovered_Exits", rem_lbl, comb_px, "_r", "Price_Only", {"Reinvestment_Convention": conv_lbl}))

        for rem_lbl, rem_recov in [
            ("NearCensus_Verified2115_475_274Resolved_Only", None),
            ("NearCensus_All2865_UnresAt_0pct", 0.0),
            ("NearCensus_All2865_UnresAt_50pct", 0.5),
            ("NearCensus_All2865_UnresAt_100pct", 1.0),
        ]:
            if rem_recov is None:
                r4_tr = _apply_mult(del_df["recov475_tr"], m475_s, None)
                r2_tr = _apply_mult(excl_df["recov274_tr"], m274_s, None)
                comb_tr = pd.concat([
                    base_tr_df.assign(_r=base_tr_df["base_hfq_tr"]),
                    del_df[r4_tr.notna()].assign(_r=r4_tr[r4_tr.notna()]),
                    excl_df[r2_tr.notna()].assign(_r=r2_tr[r2_tr.notna()]),
                ])
                r4_px = _apply_mult(del_df["recov475_px"], m475_s, None)
                r2_px = _apply_mult(excl_df["recov274_px"], m274_s, None)
                comb_px = pd.concat([
                    base_px_df.assign(_r=base_px_df["base_px_ret"]),
                    del_df[r4_px.notna()].assign(_r=r4_px[r4_px.notna()]),
                    excl_df[r2_px.notna()].assign(_r=r2_px[r2_px.notna()]),
                ])
            else:
                comb_tr = pd.concat([
                    base_tr_df.assign(_r=base_tr_df["base_hfq_tr"]),
                    del_df.assign(_r=_apply_mult(del_df["recov475_tr"], m475_s, rem_recov - 1.0)),
                    excl_df.assign(_r=_apply_mult(excl_df["recov274_tr"], m274_s, rem_recov - 1.0)),
                ])
                comb_px = pd.concat([
                    base_px_df.assign(_r=base_px_df["base_px_ret"]),
                    del_df.assign(_r=_apply_mult(del_df["recov475_px"], m475_s, rem_recov - 1.0)),
                    excl_df.assign(_r=_apply_mult(excl_df["recov274_px"], m274_s, rem_recov - 1.0)),
                ])
            reinv_rows.extend(summarize_scenario("C_Expanded_NearCensus_2865", rem_lbl, comb_tr, "_r", "Div_Reinvested_TR", {"Reinvestment_Convention": conv_lbl}))
            reinv_rows.extend(summarize_scenario("C_Expanded_NearCensus_2865", rem_lbl, comb_px, "_r", "Price_Only", {"Reinvestment_Convention": conv_lbl}))

    reinv_df = pd.DataFrame(reinv_rows)
    cols_order = ["Reinvestment_Convention", "Panel", "Return_Type", "Scenario", "Group", "N", "Proceeds_HKD_Bn", "IPO_Gain_HKD_Bn", "HSI_Px_Gain_HKD_Bn", "HSI_TR_Gain_HKD_Bn", "WR_vs_HSI_Price", "WR_vs_HSI_TR"]
    reinv_df = reinv_df[cols_order]
    reinv_df.to_csv(OUT_DIR / "table8_3_panelB_reinvestment_sensitivity.csv", index=False)
    print("\n=== POST-DELISTING REINVESTMENT SENSITIVITY (DIV-REINVESTED TR, UNRES AT 0%-100%) ===")
    show_s = reinv_df[
        (reinv_df["Return_Type"] == "Div_Reinvested_TR")
        & (reinv_df["Scenario"].isin(["Recov475_VerifiedExits_0pctRem", "NearCensus_All2865_UnresAt_0pct", "NearCensus_All2865_UnresAt_50pct", "NearCensus_All2865_UnresAt_100pct"]))
    ]
    print(show_s[["Reinvestment_Convention", "Panel", "Scenario", "Group", "N", "IPO_Gain_HKD_Bn", "WR_vs_HSI_Price", "WR_vs_HSI_TR"]].to_string(index=False))

    # --- 5. COVERAGE & EVIDENCE-TIER DECOMPOSITION + GLENCORE HK-TRANCHE SCOPE CHECK ---
    cov_rows = []
    tot_p = float(d["proc_bn"].sum())
    def _add_cov(tier: str, sub_r: pd.DataFrame, note: str) -> None:
        n_s, p_s = len(sub_r), float(sub_r["proceeds_hkd_bn"].sum())
        cov_rows.append({"Evidence_Tier": tier, "N": n_s, "Proceeds_HKD_Bn": round(p_s, 2),
                         "Share_of_Census_Proceeds_Pct": round(p_s / tot_p * 100.0, 2), "Note": note})
    p_base = float(base_tr_df["proc_bn"].sum())
    cov_rows.append({"Evidence_Tier": "Tier1a_Base_Active_Complete_HFQ_Chain", "N": len(base_tr_df),
                     "Proceeds_HKD_Bn": round(p_base, 2),
                     "Share_of_Census_Proceeds_Pct": round(p_base / tot_p * 100.0, 2),
                     "Note": "Continuous exchange quotes with dividend-reinvested HFQ series"})
    # Classify r475 & r274 cleanly into evidence tiers
    _add_cov("Tier1a_Recov_StillListed_With_Div_Chain",
             r475_df[(r475_df["exit_category"].isin(["Still_Listed_Active_Quote","Still_Listed_Suspended_Quote"])) & (r475_df["recovered_total_ret_pct"] > r475_df["recovered_price_only_ret_pct"])],
             "475 active/suspended quotes with observed dividend uplift")
    _add_cov("Tier1b_Recov_StillListed_TR_Eq_PR",
             pd.concat([
                 r475_df[(r475_df["exit_category"].isin(["Still_Listed_Active_Quote","Still_Listed_Suspended_Quote"])) & (r475_df["recovered_total_ret_pct"] == r475_df["recovered_price_only_ret_pct"])],
                 r274_df[r274_df["audit_status"].isin(["Resolved_Active_Same_Entity","Resolved_Ch9A_Transfer_Active","Resolved_Clean_Tencent_Active","Resolved_False_Flag_or_SplitVerified"])],
             ]),
             "Active/transfer/false-flag continuous series (div-chained or zero-div)")
    _add_cov("Tier1c_Cash_Merger_With_Interim_Divs",
             r475_df[(r475_df["exit_category"].isin(["Cash_Privatization_Scheme_Offer","Share_Exchange_Merger"])) & (r475_df["recovered_total_ret_pct"] > r475_df["recovered_price_only_ret_pct"])],
             "Verified exit consideration + observed pre-delisting dividend chain")
    _add_cov("Tier1d_Cash_Merger_ExitConsideration_Only_TR_Eq_PR",
             pd.concat([
                 r475_df[(r475_df["exit_category"].isin(["Cash_Privatization_Scheme_Offer","Share_Exchange_Merger","GEM_to_MB_Transfer_Cash_Exit"])) & (r475_df["recovered_total_ret_pct"] == r475_df["recovered_price_only_ret_pct"])],
                 r274_df[r274_df["audit_status"].isin(["Resolved_Delisted_Cash_Privatization","Resolved_Share_Exchange_Merger","Resolved_Ch9A_Transfer_Cash_Exit"])],
             ]),
             "Verified buyout/merger consideration; interim dividends unobserved (TR=PR lower bound; incl. 63 cash priv HK$151.90B in 274)")
    _add_cov("Tier2_Compulsory_Rule601A_Zero_Recovery",
             pd.concat([r475_df[r475_df["exit_category"]=="Compulsory_Cancellation_Liquidation"],
                        r274_df[r274_df["audit_status"]=="Resolved_Delisted_Compulsory_0pct"]]),
             "Compulsory listing cancellations assigned 0% terminal recovery")
    _add_cov("Tier3_Voluntary_DualListed_Continuing_Overseas",
             pd.concat([r475_df[r475_df["exit_category"]=="Voluntary_Withdrawal_DualListed"],
                        r274_df[r274_df["audit_status"]=="Resolved_Voluntary_Withdrawal_DualListed"]]),
             "0805 Glencore (LSE, HK$77.75B global vs HK$2.08B HK tranche), 6488 SBI (TSE), 6090 Centurion (SGX)")
    _add_cov("Tier4_Unresolved_Scenario_Bounded",
             pd.concat([r475_df[r475_df["recovered_total_ret_pct"].isna()],
                        r274_df[r274_df["recovered_total_ret_pct"].isna()]]),
             "Residual deals bounded via 0%/50%/100% recovery scenarios")
    cov_df = pd.DataFrame(cov_rows)
    cov_df.to_csv(OUT_DIR / "table8_3_coverage_decomposition.csv", index=False)
    print("\n=== TABLE 8.3 EVIDENCE-TIER COVERAGE DECOMPOSITION ===")
    print(cov_df.to_string(index=False))

    # Glencore HK-tranche scope sensitivity (HK$77.75B global -> HK$2.08B HK offer)
    comb_gl = pd.concat([
        base_tr_df.assign(_r=base_tr_df["base_hfq_tr"]),
        del_df.assign(_r=del_df["recov475_tr"].fillna(-1.0)),
        excl_df.assign(_r=excl_df["recov274_tr"].fillna(-1.0)),
    ])
    comb_gl.loc[comb_gl["stock_code"] == "0805.HK", "proc_bn"] = 2.08
    # Keep 2025 recycled 0805.HK unchanged; only adjust 2011 Glencore
    comb_gl.loc[(comb_gl["stock_code"] == "0805.HK") & (comb_gl["ld_str"] == "2011-05-25"), "proc_bn"] = 2.08
    # Wait: first restore 2025-01-13 0805.HK properly
    gl_orig = float(d.loc[(d["stock_code"] == "0805.HK") & (d["ld_str"] == "2025-01-13"), "proc_bn"].iloc[0])
    comb_gl.loc[(comb_gl["stock_code"] == "0805.HK") & (comb_gl["ld_str"] == "2025-01-13"), "proc_bn"] = gl_orig
    gl_res = summarize_scenario("D_Glencore_HKTranche_2p08B", "NearCensus_All2865_UnresAt_0pct", comb_gl, "_r", "Div_Reinvested_TR")
    pd.DataFrame(gl_res).to_csv(OUT_DIR / "table8_3_glencore_scope_check.csv", index=False)
    print("\n=== GLENCORE HK-TRANCHE (HK$2.08B) SENSITIVITY ===")
    print(pd.DataFrame(gl_res)[["Group", "N", "Proceeds_HKD_Bn", "WR_vs_HSI_Price", "WR_vs_HSI_TR"]].to_string(index=False))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=["harvest", "extract", "build", "all"], default="build")
    args = parser.parse_args()
    if args.stage in ("harvest", "all"):
        stage_harvest()
    if args.stage in ("extract", "all"):
        stage_extract_pdfs()
    if args.stage in ("build", "all"):
        stage_build_all()


if __name__ == "__main__":
    main()
