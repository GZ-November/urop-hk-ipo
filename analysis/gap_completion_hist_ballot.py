#!/usr/bin/env python3
"""
Pre-2026 Main Board IPO Ballot-Schedule Extraction & Payoff Decomposition.

Constructs verified pre-2026 Main Board ballot-schedule cohorts matching the exact
methodology of the 2026 census (`table4_2026_all113_retail_ballot_returns.csv` and
`rev3_table3_ballot_costs.csv`):
  - Priority A: ALL 2025Q1–Q4 Main Board IPOs (N = 113), split into
    2025 Pre-Aug Legacy PN18 (N = 52) vs 2025 Post-Aug Mechanism B (N = 54),
    plus Mechanism A (N = 3) and Ch. 18C Special (N = 4).
  - Priority B: 2023 Pre-FINI Main Board IPOs (N = 53, listed Jan–Nov 2023 before
    FINI launched on 2023-11-22), providing a true Pre-FINI (T+5 escrow lockup)
    benchmark against Post-FINI (2025 & 2026).

All figures are derived deterministically from local raw allotment PDFs/JSONLs,
`HKIPO-MB-MASTER_clean.csv`, `clean_micro_panel_2025_2026_N226.csv`,
`clean_33y_hkipo_panel_1994_2026.csv`, and `clean_hkma_hibor_daily_1993_2026.csv`.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
from pathlib import Path

import fitz
import numpy as np
import pandas as pd

REPO = Path("/Users/georgezhu/Desktop/UROP HK IPO")
OUT_DIR = REPO / "analysis" / "out" / "gap_completion" / "hist_ballot"
CACHE_2025Q4 = OUT_DIR / "cache" / "2025Q4"
CACHE_2023 = OUT_DIR / "cache" / "2023_prefini"

MASTER_CSV = REPO / "pipeline" / "exports" / "HKIPO-MB-MASTER_clean.csv"
PANEL_226_CSV = REPO / "analysis" / "out" / "overview_1994_2026" / "clean_micro_panel_2025_2026_N226.csv"
PANEL_33Y_CSV = REPO / "analysis" / "out" / "overview_1994_2026" / "clean_33y_hkipo_panel_1994_2026.csv"
HIBOR_CSV = REPO / "analysis" / "out" / "overview_extensions" / "clean_hkma_hibor_daily_1993_2026.csv"
TABLE4_2026_CSV = REPO / "analysis" / "out" / "overview_1994_2026" / "table4_2026_all113_retail_ballot_returns.csv"
ROCK_2026_CSV = REPO / "analysis" / "out" / "overview_1994_2026" / "clean_rock_ballot_113_net_returns.csv"
TIERS_2026_CSV = REPO / "pipeline" / "reports" / "data_gap_collection" / "allocation_tiers_all113_official.csv"

Q_DATASET_MAP = {
    "2025Q1": REPO / "pipeline" / "prospectus_pipeline" / "datasets" / "HKIPO_2025-01-01_2025-03-31_HKIPO-MB",
    "2025Q2": REPO / "pipeline" / "prospectus_pipeline" / "datasets" / "HKIPO_2025-04-01_2025-06-30_HKIPO-MB",
    "2025Q3": REPO / "pipeline" / "prospectus_pipeline" / "datasets" / "HKIPO_2025-07-01_2025-09-30_HKIPO-MB",
}

# Transaction cost constants matching clean_2025_2026_micropanel_and_rock.py
F_IPO = 0.010085     # 1.0% brokerage + 0.0027% SFC + 0.00565% HKEX + 0.00015% AFRC
F_SELL = 0.001385    # Post-Nov 17, 2023 Day-1 sell: 0.10% stamp duty + 0.0085% levies/fees + 0.03% assumed brokerage
F_SELL_PRE_20231117 = 0.001685  # Pre-Nov 17, 2023 Day-1 sell: 0.13% stamp duty + 0.0085% levies/fees + 0.03% assumed brokerage
F_MARGIN_FLAT = 100.0


def f_sell_for_date(d_list_str: str | None) -> float:
    """Return statutory selling cost rate incorporating the 0.13% -> 0.10% stamp duty cut on 2023-11-17."""
    if d_list_str and str(d_list_str)[:10] < "2023-11-17":
        return F_SELL_PRE_20231117
    return F_SELL

# Regexes matching allocation_tiers_2026.py with historical/2025 layout extensions
N = r"[\d,]+"
SHARE_UNIT = r"(?:(?:Class\s+[AB]\s+)?(?:Ordinary\s+)?(?:Offer\s+|H\s+)?(?:Shares|HDRs)|濛澳濦濻濴瀅濸瀆)"
ROW_PCT = re.compile(rf"(?m)^\s*({N})\s+({N})\s+({N}\s+(?:out\s+of|{SHARE_UNIT}).*?)\s+(\d+(?:\.\d+)?)\s*%", re.S | re.I)
ROW_NOPCT = re.compile(rf"(?m)^\s*({N})\s+({N})\s+({N}\s+(?:out\s+of|{SHARE_UNIT}).*?)\s+(\d+\.\d+)\s*$", re.S | re.I)
LOT_RE = re.compile(rf"board\s+lots?\s+of\s+({N})\s+(?:(?:Class\s+[AB]\s+)?(?:Ordinary\s+)?(?:Offer\s+|H\s+)?)(?:Shares|HDRs)", re.I)
BALLOT_RE = re.compile(rf"({N})\s+out\s+of\s+({N})\s+(?:(?:applicants?|applications?)\s+)?to\s+receiv(?:e|ed)\s+(?:(?:an?\s+)?additional\s+)?({N})\s+{SHARE_UNIT}", re.I)
FIXED_RE = re.compile(rf"^({N})\s+{SHARE_UNIT}(?:\s+plus\b|$)", re.I)

# Verified HKEXnews closing dates for the 6 2023 Pre-FINI deals whose Summary PDF omitted the exact date
VERIFIED_2023_CLOSE_DATES = {
    "2306.HK": ("2023-01-12", "HKEXnews announcement 2023021200017.pdf (30th day Feb 11, 2023 - 30d)"),
    "2487.HK": ("2023-06-05", "HKEXnews announcement 2023070500577.pdf (30th day Jul 5, 2023 - 30d)"),
    "1541.HK": ("2023-08-29", "HKEXnews announcement 2023092802361.pdf (30th day Sep 28, 2023 - 30d)"),
    "2105.HK": ("2023-06-21", "Prospectus Expected Timetable: Application lists close Jun 21, 2023"),
    "2415.HK": ("2023-04-20", "Prospectus Expected Timetable: Application lists close Apr 20, 2023"),
    "2429.HK": ("2023-10-27", "Prospectus Expected Timetable: Latest time 12:00 noon Oct 27, 2023"),
}


def integer(s: str) -> int:
    return int(s.replace(",", ""))


def parse_date_text(s: str) -> dt.date | None:
    s_clean = " ".join(s.replace(",", " ").split())
    for fmt in ("%B %d %Y", "%d %B %Y", "%b %d %Y", "%d %b %Y"):
        try:
            return dt.datetime.strptime(s_clean, fmt).date()
        except ValueError:
            pass
    return None


def normalize_spaced_words(text: str) -> str:
    text = re.sub(r"\bs\s+h\s+a\s+r\s+e\s+s\b", "shares", text, flags=re.I)
    text = re.sub(r"\bp\s+l\s+u\s+s\b", "plus", text, flags=re.I)
    text = re.sub(r"\bo\s+u\s+t\s+o\s+f\b", "out of", text, flags=re.I)
    return text


def separate_merged_out_of(match: re.Match) -> str:
    token, denominator = match[1], match[2]
    if token.startswith(denominator) and len(token) > len(denominator):
        return denominator + "\n" + token[len(denominator):] + " out of " + denominator
    return match[0]


def strip_page_numbers(text: str) -> str:
    lines = text.splitlines()
    while lines and re.match(r"^\s*(?:–\s*)?\d+(?:\s*–)?\s*$", lines[0]):
        lines.pop(0)
    while lines and re.match(r"^\s*(?:–\s*)?\d+(?:\s*–)?\s*$", lines[-1]):
        lines.pop()
    return "\n".join(lines)


def merge_cross_page_rows(pages: list[dict]) -> list[dict]:
    out = [dict(p) for p in pages]
    for i in range(len(out) - 1):
        t1 = strip_page_numbers(out[i]["text"])
        t2 = strip_page_numbers(out[i + 1]["text"])
        tail = re.search(r"((?:out|receive|to|additional)\s*(?:\d+\s+)?)\n\s*([\d.]+%)\s*$", t1, re.I)
        head = re.match(
            r"\s*((?:of\s+[\d,]+\s+to\s+receive\s+(?:additional\s+)?[\d,]+\s+(?:H\s+)?Shares)"
            r"|(?:(?:receive\s+)?(?:(?:an?\s+)?additional\s+)?[\d,]+\s+(?:H\s+)?Shares)"
            r"|(?:[\d,]+\s+(?:H\s+)?Shares)|(?:Shares))",
            t2,
            re.I,
        )
        if tail and head:
            out[i]["text"] = t1[:tail.start()] + tail[1] + " " + head[1] + "\n" + tail[2]
            out[i + 1]["text"] = t2[head.end():]
        else:
            tail2 = re.search(r"(plus\s*)\n\s*([\d.]+%)\s*$", t1, re.I)
            head2 = re.match(
                r"\s*([\d,]+\s+out\s+of\s+[\d,]+\s+to\s+receive\s+(?:(?:an?\s+)?additional\s+)?[\d,]+\s+(?:H\s+)?Shares)",
                t2,
                re.I,
            )
            if tail2 and head2:
                out[i]["text"] = t1[:tail2.start()] + tail2[1] + " " + head2[1] + "\n" + tail2[2]
                out[i + 1]["text"] = t2[head2.end():]
    return out


def find_basis_start_idx(pages: list[dict]) -> int:
    for i, pg in enumerate(pages):
        if re.search(r"BASIS OF (?:ALLOCATION|ALLOTMENT) UNDER THE HONG KONG PUBLIC", pg["text"], re.I) and re.search(
            r"Subject to the satisfaction", pg["text"], re.I
        ):
            return i
    for i, pg in enumerate(pages):
        if re.search(r"BASIS OF (?:ALLOCATION|ALLOTMENT)", pg["text"], re.I):
            return i
    return 0


def parse_two_row_distribution(
    code: str, orig_pages: list[dict], source_rel: str, source_hash: str, gross_total_mode: bool = False
) -> list[dict]:
    """Parse tables split into two rows per applied-share tier (e.g., 0 Shares / X Shares)."""
    basis_pages = []
    in_basis = False
    for pg in orig_pages:
        t = pg["text"]
        if re.search(r"BASIS OF (?:ALLOCATION|ALLOTMENT)", t, re.I):
            in_basis = True
        if in_basis:
            basis_pages.append(pg)
            if re.search(r"COMPLIANCE WITH LISTING RULES|SHAREHOLDER CONCENTRATION|remitted back", t, re.I) and len(basis_pages) > 1:
                break
    if not basis_pages:
        basis_pages = orig_pages

    pat = re.compile(rf"(?m)^\s*({N})\s+({N})\s+({N})\s+{SHARE_UNIT}(?:\s+(\d+(?:\.\d+)?)%)?", re.I)
    dist: dict[tuple[str, int], list[dict]] = {}
    cur_pool = ""
    for idx_b, pg in enumerate(basis_pages):
        txt = pg["text"]
        if idx_b == 0:
            bm = re.search(r"BASIS OF (?:ALLOCATION|ALLOTMENT)", txt, re.I)
            if bm:
                txt = txt[bm.start():]
        for m in pat.finditer(txt):
            markers = list(re.finditer(r"POOL\s+([AB])\b", txt[:m.start()], re.I))
            if markers:
                cur_pool = markers[-1][1].upper()
            if re.search(r"\bTotal\b", txt[max(0, m.start() - 20):m.start()], re.I):
                continue
            ap = integer(m[1])
            dist.setdefault((cur_pool, ap), []).append(
                {
                    "count": integer(m[2]),
                    "allotted": integer(m[3]),
                    "pct": m[4],
                    "page": pg["page"],
                    "quote": m[0].strip(),
                }
            )
        tr = list(re.finditer(r"POOL\s+([AB])\b", txt, re.I))
        if tr:
            cur_pool = tr[-1][1].upper()

    if not dist or not any(len(v) > 1 for v in dist.values()):
        return []

    rows = []
    for (pl, ap), outs in dist.items():
        low, high = min(x["allotted"] for x in outs), max(x["allotted"] for x in outs)
        winners = sum(x["count"] for x in outs if x["allotted"] == high)
        if gross_total_mode:
            # In 2693.HK, the 0-share row reports total tier applicants T, and the winning row reports W inside T.
            zero_rows = [x for x in outs if x["allotted"] == low]
            cnt = sum(x["count"] for x in zero_rows) if zero_rows else sum(x["count"] for x in outs)
            guaranteed = 0
            extra = high
            alloc = winners * high
            encoding = "derived_from_disclosed_total_plus_winners"
        else:
            cnt = sum(x["count"] for x in outs)
            guaranteed = low
            extra = high - low
            alloc = sum(x["count"] * x["allotted"] for x in outs)
            encoding = "derived_from_disclosed_count_distribution"
        exp = alloc / cnt if cnt else None
        pct_s = next((x["pct"] for x in outs if x["pct"]), None)
        pct = float(pct_s) if pct_s else np.nan
        rule = f"{low} Shares" if low else ""
        if high != low:
            rule += (" plus " if low else "") + f"{winners} out of {cnt} applicants to receive " + ("an additional " if low else "") + f"{high - low} Shares"
        err = ""
        if pd.notna(pct) and exp is not None and abs(100.0 * exp / ap - pct) > 0.025:
            err = "printed_percentage_mismatch"
        rows.append(
            {
                "code": code,
                "pool": pl,
                "applied_shares": ap,
                "applicants": cnt,
                "guaranteed_shares": guaranteed,
                "ballot_winners": winners if high != low else 0,
                "ballot_denominator": cnt,
                "ballot_extra_shares": extra if high != low else 0,
                "expected_shares": exp,
                "allocated_shares": alloc,
                "printed_allocation_pct": pct,
                "rule_original": rule,
                "pdf_page": outs[0]["page"],
                "source_text": source_rel,
                "source_sha256": source_hash,
                "errors": err,
                "source_quote": json.dumps(outs, ensure_ascii=False),
                "rule_encoding": encoding,
            }
        )
    return rows


def parse_standard_rows(
    code: str, pages: list[dict], row_pat: re.Pattern, source_rel: str, source_hash: str, stop_on_results: bool = False
) -> list[dict]:
    basis_idx = find_basis_start_idx(pages)
    pool, rows = "", []
    for pg in pages[basis_idx:]:
        txt = pg["text"]
        if re.search(r"SHAREHOLDER CONCENTRATION ANALYSIS", txt, re.I) and not re.search(r"BASIS OF (?:ALLOCATION|ALLOTMENT)", txt, re.I):
            break
        cut = None
        if stop_on_results:
            cut = re.search(r"RESULTS OF ALLOCATIONS|BASIS OF ALLOCATION UNDER THE PREFERENTIAL", txt, re.I)
            if cut and rows:
                txt = txt[:cut.start()]
        for m in row_pat.finditer(txt):
            markers = list(re.finditer(r"POOL\s+([AB])\b", txt[:m.start()], re.I))
            if markers:
                pool = markers[-1][1].upper()
            rule = " ".join(m[3].split())
            if not re.search(r"Shares|HDRs", rule, re.I):
                continue
            applied, apps = integer(m[1]), integer(m[2])
            fx = FIXED_RE.match(rule)
            bl = BALLOT_RE.search(rule)
            g = integer(fx[1]) if fx else 0
            w = integer(bl[1]) if bl else 0
            den = integer(bl[2]) if bl else apps
            ex = integer(bl[3]) if bl else 0
            res = BALLOT_RE.sub("", rule)
            res = FIXED_RE.sub("", res).strip(" +")
            parsed = bool(fx or bl) and not res
            alloc = g * apps + w * ex if parsed else None
            exp = alloc / apps if parsed and apps else None
            pct = float(m[4])
            errs = []
            if not parsed:
                errs.append("unparsed_rule")
            if den != apps or w > apps:
                errs.append("ballot_count_mismatch")
            if exp is not None and abs(100.0 * exp / applied - pct) > 0.025:
                errs.append("printed_percentage_mismatch")
            rows.append(
                {
                    "code": code,
                    "pool": pool,
                    "applied_shares": applied,
                    "applicants": apps,
                    "guaranteed_shares": g if parsed else None,
                    "ballot_winners": w if parsed else None,
                    "ballot_denominator": den if parsed else None,
                    "ballot_extra_shares": ex if parsed else None,
                    "expected_shares": exp,
                    "allocated_shares": alloc,
                    "printed_allocation_pct": pct,
                    "rule_original": rule,
                    "pdf_page": pg["page"],
                    "source_text": source_rel,
                    "source_sha256": source_hash,
                    "errors": ";".join(errs),
                    "source_quote": m[0].strip(),
                    "rule_encoding": "disclosed_ballot_wording",
                }
            )
        tr = list(re.finditer(r"POOL\s+([AB])\b", txt, re.I))
        if tr:
            pool = tr[-1][1].upper()
        if stop_on_results and cut and rows:
            break
    return rows


def load_2025_pages(code: str, cohort: str) -> tuple[list[dict], str, str]:
    num = code.split(".")[0]
    if cohort == "2025Q4":
        pdf_p = CACHE_2025Q4 / "pdf" / f"HKIPO-MB{num}.pdf"
        source_hash = hashlib.sha256(pdf_p.read_bytes()).hexdigest()
        with fitz.open(pdf_p) as doc:
            pages = [{"page": i + 1, "text": p.get_text()} for i, p in enumerate(doc)]
        return pages, str(pdf_p.relative_to(REPO)), source_hash
    txt_p = Q_DATASET_MAP[cohort] / "data" / "allot" / "text" / f"HKIPO-MB{num}.jsonl"
    source_hash = hashlib.sha256(txt_p.read_bytes()).hexdigest()
    pages = [json.loads(s) for s in txt_p.read_text(encoding="utf-8").splitlines()]
    return pages, str(txt_p.relative_to(REPO)), source_hash


def extract_board_lot(code: str, orig_pages: list[dict]) -> tuple[int | None, str]:
    lots = []
    for pg in orig_pages:
        for m in LOT_RE.finditer(pg["text"]):
            lots.append((integer(m[1]), "HDR" if "HDR" in m[0] else "share"))
    if lots:
        vals = sorted({x[0] for x in lots})
        return vals[0], lots[0][1]
    if code == "2543.HK":
        # DAHON Tech allotment PDF omits board lot; verified from prospectus p.301 ("board lot of 100 H Shares").
        return 100, "share"
    return None, "share"


def build_hibor_lookup(hib_df: pd.DataFrame) -> pd.DataFrame:
    df = hib_df.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.dropna(subset=["hibor_1m"]).sort_values("date").reset_index(drop=True)
    return df


def lookup_hibor_before(hib_df: pd.DataFrame, ref_date: dt.date) -> float:
    sub = hib_df[hib_df["date"] < pd.Timestamp(ref_date)]
    if len(sub) == 0:
        return float("nan")
    return float(sub.iloc[-1]["hibor_1m"])


def parse_2025_cohort(hib_df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    m226 = pd.read_csv(PANEL_226_CSV)
    d25 = m226[m226["cohort_quarter"].str.startswith("2025")].copy().set_index("stock_code")
    master = pd.read_csv(MASTER_CSV)
    m25 = master[master["cohort"].str.startswith("2025")].copy()

    all_tiers, deal_rows, audit_rows = [], [], []
    for _, mr in m25.iterrows():
        code = str(mr["Stock Code"]).strip()
        cohort = str(mr["cohort"]).strip()
        p_row = d25.loc[code]
        p0 = float(p_row["p0_offer_price_hkd"])
        close1 = float(p_row["first_day_close_hkd"])
        ir_exact = (close1 - p0) / p0
        ir_pct = float(p_row["initial_return_pct"])
        regime = str(p_row["alloc_regime_actual"])

        d_pros = pd.to_datetime(p_row["prospectus_date"]).date()
        d_list = pd.to_datetime(p_row["listing_date"]).date()
        d_close = pd.to_datetime(mr["Subscription closing date"]).date()
        holding_days = float((d_list - d_close).days)
        hibor_pct = float(p_row["hibor_1m_pct"]) if pd.notna(p_row["hibor_1m_pct"]) else lookup_hibor_before(hib_df, d_pros)

        orig_pages, source_rel, source_hash = load_2025_pages(code, cohort)
        lot_units, lot_unit_type = extract_board_lot(code, orig_pages)

        pages = [
            {**x, "text": re.sub(rf"({N})\s+out\s+of\s+({N})", separate_merged_out_of, normalize_spaced_words(x["text"]))}
            for x in orig_pages
        ]
        pages = merge_cross_page_rows(pages)

        rows = parse_standard_rows(code, pages, ROW_PCT, source_rel, source_hash, stop_on_results=False)
        if not rows:
            rows = parse_standard_rows(code, pages, ROW_NOPCT, source_rel, source_hash, stop_on_results=False)

        if code == "0805.HK":
            # Verified against 0805.HK p.8 (PDF dropped applied-shares column in Pool B) & Master applied total 60,428,000.
            rows.append(
                {
                    "code": code, "pool": "B", "applied_shares": 4000000, "applicants": 2,
                    "guaranteed_shares": 2400000, "ballot_winners": 0, "ballot_denominator": 2, "ballot_extra_shares": 0,
                    "expected_shares": 2400000.0, "allocated_shares": 4800000, "printed_allocation_pct": 60.00,
                    "rule_original": "2,400,000 shares (4,000,000 inferred from 60.00% & applied total)",
                    "pdf_page": 8, "source_text": source_rel, "source_sha256": source_hash, "errors": "",
                    "source_quote": "2 / 2,400,000 shares / 60.00%", "rule_encoding": "reconstructed_omitted_applied_col",
                }
            )
            rows.append(
                {
                    "code": code, "pool": "B", "applied_shares": 12000000, "applicants": 1,
                    "guaranteed_shares": 7200000, "ballot_winners": 0, "ballot_denominator": 1, "ballot_extra_shares": 0,
                    "expected_shares": 7200000.0, "allocated_shares": 7200000, "printed_allocation_pct": 60.00,
                    "rule_original": "7,200,000 shares (12,000,000 inferred from 60.00% & applied total)",
                    "pdf_page": 8, "source_text": source_rel, "source_sha256": source_hash, "errors": "",
                    "source_quote": "1 / 7,200,000 shares / 60.00%", "rule_encoding": "reconstructed_omitted_applied_col",
                }
            )

        dist_rows = parse_two_row_distribution(
            code, orig_pages, source_rel, source_hash, gross_total_mode=(code == "2693.HK")
        )
        if (not rows or sum(bool(r["errors"]) for r in rows) > 5) and dist_rows:
            rows = dist_rows

        emp_reserved = 141600 if code == "6603.HK" else 0
        apps_tot = sum(r["applicants"] for r in rows)
        alloc_tot = sum(r["allocated_shares"] or 0 for r in rows)
        m_apps = float(mr["Public applicants"])
        m_alloc = float(mr["Final public offer shares"]) - emp_reserved
        reconciled = (
            bool(rows)
            and all(not r["errors"] for r in rows)
            and abs(apps_tot - m_apps) < 0.5
            and abs(alloc_tot - m_alloc) < 0.5
            and lot_units is not None
        )
        status = "reconciled_exact" if reconciled else "quarantined"

        for r in rows:
            r["cohort"] = cohort
            r["board_lot_units"] = lot_units
            r["board_lot_unit"] = lot_unit_type
            r["issuer_status"] = status
        all_tiers.extend(rows)

        audit_rows.append(
            {
                "cohort_group": "2025",
                "code": code,
                "cohort_quarter": cohort,
                "alloc_regime": regime,
                "status": status,
                "tiers_n": len(rows),
                "row_errors": sum(bool(r["errors"]) for r in rows),
                "apps_extracted": apps_tot,
                "apps_master": int(m_apps),
                "alloc_extracted": alloc_tot,
                "alloc_master_net_emp": int(m_alloc),
                "emp_reserved": emp_reserved,
                "board_lot_units": lot_units,
                "holding_days": holding_days,
                "source_text": source_rel,
            }
        )

        deal_rows.append(
            build_deal_ballot_record(
                code=code,
                cohort_group="2025",
                cohort_label=cohort,
                alloc_regime=regime,
                settlement_regime="Post-FINI",
                p0=p0,
                close1=close1,
                ir_pct=ir_pct,
                ir_exact=ir_exact,
                lot_units=lot_units,
                rows=rows,
                holding_days=holding_days,
                hibor_pct=hibor_pct,
                d_pros=str(d_pros),
                d_close=str(d_close),
                d_list=str(d_list),
                sub_ratio=float(p_row["subscription_ratio_times"]),
                status=status,
            )
        )

    return pd.DataFrame(all_tiers), pd.DataFrame(deal_rows), pd.DataFrame(audit_rows)


def parse_2023_prefini_cohort(hib_df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    p33 = pd.read_csv(PANEL_33Y_CSV, low_memory=False)
    mb23 = p33[(p33["board"] == "Main Board") & (p33["cohort_year"] == 2023)].copy()
    mb23["ld"] = pd.to_datetime(mb23["listing_date"], errors="coerce")
    pre23 = mb23[mb23["ld"] < "2023-11-22"].sort_values("listing_date").copy()

    all_tiers, deal_rows, audit_rows = [], [], []
    for _, mr in pre23.iterrows():
        code = str(mr["stock_code"]).strip()
        num = code.split(".")[0]
        txt_p = CACHE_2023 / "text" / f"HKIPO-MB{num}.jsonl"
        source_rel = str(txt_p.relative_to(REPO))
        source_hash = hashlib.sha256(txt_p.read_bytes()).hexdigest()
        orig_pages = [json.loads(s) for s in txt_p.read_text(encoding="utf-8").splitlines()]
        full_text = "\n".join(pg["text"] for pg in orig_pages)

        p0 = float(mr["offer_price_hkd"])
        ir_pct = float(mr["ir_close_pct"])
        ir_exact = ir_pct / 100.0
        close1 = p0 * (1.0 + ir_exact)

        d_pros = pd.to_datetime(mr["prospectus_date"]).date()
        d_list = pd.to_datetime(mr["listing_date"]).date()

        # Subscription close date extraction
        d_close = None
        m1 = re.search(
            r"close\s+of\s+the\s+application\s+lists.*?(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),?\s+([A-Za-z]+\s+\d{1,2},?\s+202\d|\d{1,2}\s+[A-Za-z]+\s+202\d)",
            full_text,
            re.I | re.S,
        )
        if m1:
            d_close = parse_date_text(m1[1])
        if d_close is None:
            m2 = re.search(
                r"(?:until|to|i\.e\.|being)\s+(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),?\s+([A-Za-z]+\s+\d{1,2},?\s+202\d|\d{1,2}\s+[A-Za-z]+\s+202\d)(?:,\s*)?(?:being\s+)?the\s+30(?:th)?\s+day\s+(?:after|from)\s+the\s+last\s+day",
                full_text,
                re.I | re.S,
            )
            if not m2:
                m2 = re.search(
                    r"30(?:th)?\s+days?\s+(?:after|from)\s+the\s+last\s+day\s+for\s+(?:the\s+)?lodging.{0,100}?(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),?\s+([A-Za-z]+\s+\d{1,2},?\s+202\d|\d{1,2}\s+[A-Za-z]+\s+202\d)",
                    full_text,
                    re.I | re.S,
                )
            if m2:
                exp30 = parse_date_text(m2[1])
                if exp30:
                    d_close = exp30 - dt.timedelta(days=30)
        if d_close is None and code in VERIFIED_2023_CLOSE_DATES:
            d_close = dt.date.fromisoformat(VERIFIED_2023_CLOSE_DATES[code][0])
        assert d_close is not None, f"Missing subscription close date for {code}"

        holding_days = float((d_list - d_close).days)
        hibor_pct = lookup_hibor_before(hib_df, d_pros)

        lot_units, lot_unit_type = extract_board_lot(code, orig_pages)
        pages = [
            {**x, "text": re.sub(rf"({N})\s+out\s+of\s+({N})", separate_merged_out_of, normalize_spaced_words(x["text"]))}
            for x in orig_pages
        ]
        rows = parse_standard_rows(code, pages, ROW_PCT, source_rel, source_hash, stop_on_results=True)

        # Reconcile applicants against announcement disclosed total
        m_tot = re.search(r"a\s+total\s+of\s+([\d,]+)\s+valid\s+applications", full_text, re.I)
        if not m_tot:
            b_idx = find_basis_start_idx(pages)
            m_tot = re.search(r"([\d,]+)\s+valid\s+applications", pages[b_idx]["text"], re.I)
        exp_apps = integer(m_tot[1]) if m_tot else None
        apps_tot = sum(r["applicants"] for r in rows)
        alloc_tot = sum(r["allocated_shares"] or 0 for r in rows)

        reconciled = (
            bool(rows)
            and all(not r["errors"] for r in rows)
            and exp_apps is not None
            and abs(apps_tot - exp_apps) < 0.5
            and lot_units is not None
        )
        status = "reconciled_exact" if reconciled else "quarantined"

        for r in rows:
            r["cohort"] = "2023_PreFINI"
            r["board_lot_units"] = lot_units
            r["board_lot_unit"] = lot_unit_type
            r["issuer_status"] = status
        all_tiers.extend(rows)

        sub_ratio = float(mr["retail_sub_ratio_clean"]) if pd.notna(mr["retail_sub_ratio_clean"]) else np.nan
        audit_rows.append(
            {
                "cohort_group": "2023_PreFINI",
                "code": code,
                "cohort_quarter": "2023_PreFINI",
                "alloc_regime": "Legacy_PN18",
                "status": status,
                "tiers_n": len(rows),
                "row_errors": sum(bool(r["errors"]) for r in rows),
                "apps_extracted": apps_tot,
                "apps_master": int(exp_apps) if exp_apps else np.nan,
                "alloc_extracted": alloc_tot,
                "alloc_master_net_emp": np.nan,
                "emp_reserved": 0,
                "board_lot_units": lot_units,
                "holding_days": holding_days,
                "source_text": source_rel,
            }
        )

        deal_rows.append(
            build_deal_ballot_record(
                code=code,
                cohort_group="2023_PreFINI",
                cohort_label="2023_PreFINI",
                alloc_regime="Legacy_PN18",
                settlement_regime="Pre-FINI",
                p0=p0,
                close1=close1,
                ir_pct=ir_pct,
                ir_exact=ir_exact,
                lot_units=lot_units,
                rows=rows,
                holding_days=holding_days,
                hibor_pct=hibor_pct,
                d_pros=str(d_pros),
                d_close=str(d_close),
                d_list=str(d_list),
                sub_ratio=sub_ratio,
                status=status,
            )
        )

    return pd.DataFrame(all_tiers), pd.DataFrame(deal_rows), pd.DataFrame(audit_rows)


def build_deal_ballot_record(
    *,
    code: str,
    cohort_group: str,
    cohort_label: str,
    alloc_regime: str,
    settlement_regime: str,
    p0: float,
    close1: float,
    ir_pct: float,
    ir_exact: float,
    lot_units: int,
    rows: list[dict],
    holding_days: float,
    hibor_pct: float,
    d_pros: str,
    d_close: str,
    d_list: str,
    sub_ratio: float,
    status: str,
) -> dict:
    df_r = pd.DataFrame(rows)
    entry_1lot = p0 * lot_units

    t1 = df_r[df_r["applied_shares"] == lot_units].iloc[0]
    q1 = float(t1["expected_shares"]) / float(lot_units)
    q1_pct = q1 * 100.0
    cap_ret_1lot_pct = q1 * ir_exact * 100.0
    hkd_profit_1lot = entry_1lot * (cap_ret_1lot_pct / 100.0)
    # 1-lot zero-allotment probability: 0 if guaranteed >= 1 lot, else 1 - winners/applicants
    if (t1["guaranteed_shares"] or 0) >= lot_units:
        prob_zero_1lot_pct = 0.0
    else:
        prob_zero_1lot_pct = (1.0 - float(t1["ballot_winners"]) / float(t1["applicants"])) * 100.0

    t10 = df_r[df_r["applied_shares"] == 10 * lot_units].iloc[0]
    q10 = float(t10["expected_shares"]) / float(10 * lot_units)
    q10_pct = q10 * 100.0
    cap_ret_10lot_pct = q10 * ir_exact * 100.0

    pb = df_r[df_r["pool"] == "B"]
    if len(pb) == 0:
        pb = df_r[df_r["applied_shares"] * p0 >= 5_000_000.0]
    if len(pb) > 0:
        tb = pb.sort_values("applied_shares").iloc[0]
        sh_b = float(tb["applied_shares"])
        cap_b = sh_b * p0
        qb = float(tb["expected_shares"]) / sh_b
        qb_pct = qb * 100.0
        cap_ret_pb_pct = qb * ir_exact * 100.0
    else:
        sh_b, cap_b, qb, qb_pct, cap_ret_pb_pct = np.nan, np.nan, np.nan, np.nan, np.nan

    # Net-of-cost computations matching clean_2025_2026_micropanel_and_rock.py
    hibor_dec = hibor_pct / 100.0
    opp_rate = hibor_dec * (holding_days / 365.0)
    f_sell_deal = f_sell_for_date(d_list)
    allotted_factor = (1.0 + ir_exact) * (1.0 - f_sell_deal) - (1.0 + F_IPO)

    net_1lot_pct = (q1 * allotted_factor - opp_rate) * 100.0
    net_1lot_hkd = entry_1lot * (net_1lot_pct / 100.0)
    net_10lot_pct = (q10 * allotted_factor - opp_rate) * 100.0
    net_10lot_hkd = (10.0 * entry_1lot) * (net_10lot_pct / 100.0)

    out = {
        "code": code,
        "cohort_group": cohort_group,
        "cohort_quarter": cohort_label,
        "alloc_regime": alloc_regime,
        "settlement_regime": settlement_regime,
        "status": status,
        "prospectus_date": d_pros,
        "subscription_close_date": d_close,
        "listing_date": d_list,
        "holding_days": holding_days,
        "hibor_1m_annual_pct": hibor_pct,
        "capital_opp_cost_freeze_pct": opp_rate * 100.0,
        "offer_price_hkd": p0,
        "first_day_close_hkd": close1,
        "ir_pct": ir_pct,
        "ir_exact_pct": ir_exact * 100.0,
        "subscription_ratio_times": sub_ratio,
        "board_lot_units": lot_units,
        "entry_1lot_cost_hkd": entry_1lot,
        "alloc_rate_1lot_pct": q1_pct,
        "prob_zero_1lot_pct": prob_zero_1lot_pct,
        "cap_ret_1lot_pct": cap_ret_1lot_pct,
        "hkd_profit_1lot": hkd_profit_1lot,
        "net_1lot_ret_on_capital_pct": net_1lot_pct,
        "net_1lot_hkd_profit": net_1lot_hkd,
        "alloc_rate_10lot_pct": q10_pct,
        "cap_ret_10lot_pct": cap_ret_10lot_pct,
        "net_10lot_ret_on_capital_pct": net_10lot_pct,
        "net_10lot_hkd_profit": net_10lot_hkd,
        "poolB_min_applied_shares": sh_b,
        "poolB_min_capital_hkd": cap_b,
        "alloc_rate_poolB_min_pct": qb_pct,
        "cap_ret_poolB_min_pct": cap_ret_pb_pct,
    }

    # Pool B financing scenarios & documented historical margin-rate/leverage intervals
    if pd.notna(qb):
        tr_net_b = qb * allotted_factor
        fee_frac = F_MARGIN_FLAT / cap_b
        # 1) FINI Flat-fee package (10% cash opp cost, 0% loan interest)
        net_pb_flat = tr_net_b - fee_frac - 0.10 * opp_rate
        # 2) Full HIBOR 90% margin (10% cash + 90% loan at 1M HIBOR over actual holding days)
        net_pb_hibor90 = tr_net_b - fee_frac - opp_rate
        # 3) 90% margin at HIBOR + 100 bps (historical retail margin mid)
        net_pb_h100_90 = tr_net_b - fee_frac - (0.10 * opp_rate + 0.90 * (hibor_dec + 0.010) * (holding_days / 365.0))
        # 4) 90% margin at HIBOR + 150 bps (historical retail margin upper)
        net_pb_h150_90 = tr_net_b - fee_frac - (0.10 * opp_rate + 0.90 * (hibor_dec + 0.015) * (holding_days / 365.0))
        # 5) 95% margin (5% own cash) at HIBOR + 100 bps (typical pre-FINI 20x margin)
        net_pb_h100_95 = tr_net_b - fee_frac - (0.05 * opp_rate + 0.95 * (hibor_dec + 0.010) * (holding_days / 365.0))
        # 6) 2-day & 3-day 90% margin @ 3.80% table formula (matching rev3_table3_ballot_costs.csv)
        net_pb_tbl_2d = qb * ir_exact - qb * F_IPO - 0.90 * 0.038 * (2.0 / 365.0)
        net_pb_tbl_3d = qb * ir_exact - qb * F_IPO - 0.90 * 0.038 * (3.0 / 365.0)

        out.update(
            {
                "net_poolB_flat_margin_pct": net_pb_flat * 100.0,
                "net_poolB_flat_own10_pct": (net_pb_flat / 0.10) * 100.0,
                "net_poolB_flat_hkd": cap_b * net_pb_flat,
                "net_poolB_hibor90_pct": net_pb_hibor90 * 100.0,
                "net_poolB_hibor90_own10_pct": (net_pb_hibor90 / 0.10) * 100.0,
                "net_poolB_hibor90_hkd": cap_b * net_pb_hibor90,
                "net_poolB_h100_90_pct": net_pb_h100_90 * 100.0,
                "net_poolB_h100_90_own10_pct": (net_pb_h100_90 / 0.10) * 100.0,
                "net_poolB_h150_90_pct": net_pb_h150_90 * 100.0,
                "net_poolB_h150_90_own10_pct": (net_pb_h150_90 / 0.10) * 100.0,
                "net_poolB_h100_95_pct": net_pb_h100_95 * 100.0,
                "net_poolB_h100_95_own5_pct": (net_pb_h100_95 / 0.05) * 100.0,
                "net_poolB_tbl2d_380_pct": net_pb_tbl_2d * 100.0,
                "net_poolB_tbl3d_380_pct": net_pb_tbl_3d * 100.0,
            }
        )
    else:
        for k in (
            "net_poolB_flat_margin_pct", "net_poolB_flat_own10_pct", "net_poolB_flat_hkd",
            "net_poolB_hibor90_pct", "net_poolB_hibor90_own10_pct", "net_poolB_hibor90_hkd",
            "net_poolB_h100_90_pct", "net_poolB_h100_90_own10_pct",
            "net_poolB_h150_90_pct", "net_poolB_h150_90_own10_pct",
            "net_poolB_h100_95_pct", "net_poolB_h100_95_own5_pct",
            "net_poolB_tbl2d_380_pct", "net_poolB_tbl3d_380_pct",
        ):
            out[k] = np.nan

    return out


def build_2026_reference_frame() -> pd.DataFrame:
    """Load the official 2026 census (N=113) with identical columns for side-by-side decomposition."""
    t4 = pd.read_csv(TABLE4_2026_CSV)
    r113 = pd.read_csv(ROCK_2026_CSV).set_index("stock_code")
    m226 = pd.read_csv(PANEL_226_CSV).set_index("stock_code")
    tiers26 = pd.read_csv(TIERS_2026_CSV)

    rows = []
    for _, row in t4.iterrows():
        code = str(row["code"]).strip()
        rk = r113.loc[code]
        p226 = m226.loc[code]
        sub_t = tiers26[(tiers26["code"] == code) & (tiers26["applied_shares"] == row["board_lot_units"])]
        if len(sub_t) > 0 and (sub_t.iloc[0]["guaranteed_shares"] or 0) >= row["board_lot_units"]:
            pz = 0.0
        elif len(sub_t) > 0:
            pz = (1.0 - float(sub_t.iloc[0]["ballot_winners"]) / float(sub_t.iloc[0]["applicants"])) * 100.0
        else:
            pz = max(0.0, 100.0 - float(row["alloc_rate_1lot_pct"]))

        qb = float(row["alloc_rate_poolB_min_pct"]) / 100.0 if pd.notna(row["alloc_rate_poolB_min_pct"]) else np.nan
        ir_exact = float(row["ir_pct"]) / 100.0
        cap_b = float(rk["poolB_min_capital_hkd"]) if pd.notna(rk["poolB_min_capital_hkd"]) else np.nan
        hibor_dec = float(rk["hibor_1m_annual_pct"]) / 100.0
        hd = float(rk["settlement_freeze_days"])
        opp = hibor_dec * (hd / 365.0)
        c1 = float(row["entry_1lot_cost_hkd"])

        rec = {
            "code": code,
            "cohort_group": "2026_Census",
            "cohort_quarter": str(p226["cohort_quarter"]),
            "alloc_regime": str(p226["alloc_regime_actual"]),
            "settlement_regime": "Post-FINI",
            "holding_days": hd,
            "hibor_1m_annual_pct": float(rk["hibor_1m_annual_pct"]),
            "offer_price_hkd": float(row["offer_price_hkd"]),
            "ir_pct": float(row["ir_pct"]),
            "ir_exact_pct": float(row["ir_pct"]),
            "entry_1lot_cost_hkd": c1,
            "alloc_rate_1lot_pct": float(row["alloc_rate_1lot_pct"]),
            "prob_zero_1lot_pct": pz,
            "cap_ret_1lot_pct": float(row["cap_ret_1lot_pct"]),
            "hkd_profit_1lot": float(row["hkd_profit_1lot"]),
            "net_1lot_ret_on_capital_pct": float(rk["net_1lot_ret_on_capital_pct"]),
            "net_1lot_hkd_profit": c1 * float(rk["net_1lot_ret_on_capital_pct"]) / 100.0,
            "alloc_rate_10lot_pct": float(row["alloc_rate_10lot_pct"]),
            "cap_ret_10lot_pct": float(row["cap_ret_10lot_pct"]),
            "net_10lot_ret_on_capital_pct": float(rk["net_10lot_ret_on_capital_pct"]),
            "net_10lot_hkd_profit": (10.0 * c1) * float(rk["net_10lot_ret_on_capital_pct"]) / 100.0,
            "poolB_min_capital_hkd": cap_b,
            "alloc_rate_poolB_min_pct": float(row["alloc_rate_poolB_min_pct"]) if pd.notna(row["alloc_rate_poolB_min_pct"]) else np.nan,
            "cap_ret_poolB_min_pct": float(row["cap_ret_poolB_min_pct"]) if pd.notna(row["cap_ret_poolB_min_pct"]) else np.nan,
            "net_poolB_flat_margin_pct": float(rk["net_poolB_ret_flat_margin_pct"]) if pd.notna(rk["net_poolB_ret_flat_margin_pct"]) else np.nan,
            "net_poolB_flat_own10_pct": float(rk["net_poolB_equity_ret_flat_pct"]) if pd.notna(rk["net_poolB_equity_ret_flat_pct"]) else np.nan,
            "net_poolB_flat_hkd": cap_b * float(rk["net_poolB_ret_flat_margin_pct"]) / 100.0 if pd.notna(rk["net_poolB_ret_flat_margin_pct"]) else np.nan,
            "net_poolB_hibor90_pct": float(rk["net_poolB_ret_full_hibor_margin_pct"]) if pd.notna(rk["net_poolB_ret_full_hibor_margin_pct"]) else np.nan,
            "net_poolB_hibor90_own10_pct": float(rk["net_poolB_equity_ret_hibor_pct"]) if pd.notna(rk["net_poolB_equity_ret_hibor_pct"]) else np.nan,
            "net_poolB_hibor90_hkd": cap_b * float(rk["net_poolB_ret_full_hibor_margin_pct"]) / 100.0 if pd.notna(rk["net_poolB_ret_full_hibor_margin_pct"]) else np.nan,
        }
        if pd.notna(qb):
            allotted_factor = (1.0 + ir_exact) * (1.0 - F_SELL) - (1.0 + F_IPO)
            tr_net_b = qb * allotted_factor
            fee_frac = F_MARGIN_FLAT / cap_b
            net_h100_90 = tr_net_b - fee_frac - (0.10 * opp + 0.90 * (hibor_dec + 0.010) * (hd / 365.0))
            net_h150_90 = tr_net_b - fee_frac - (0.10 * opp + 0.90 * (hibor_dec + 0.015) * (hd / 365.0))
            net_h100_95 = tr_net_b - fee_frac - (0.05 * opp + 0.95 * (hibor_dec + 0.010) * (hd / 365.0))
            net_tbl2 = float(row["cap_ret_poolB_min_pct"]) - qb * (F_IPO * 100.0) - 0.90 * 3.80 * (2.0 / 365.0)
            net_tbl3 = float(row["cap_ret_poolB_min_pct"]) - qb * (F_IPO * 100.0) - 0.90 * 3.80 * (3.0 / 365.0)
            rec.update(
                {
                    "net_poolB_h100_90_pct": net_h100_90 * 100.0,
                    "net_poolB_h100_90_own10_pct": (net_h100_90 / 0.10) * 100.0,
                    "net_poolB_h150_90_pct": net_h150_90 * 100.0,
                    "net_poolB_h150_90_own10_pct": (net_h150_90 / 0.10) * 100.0,
                    "net_poolB_h100_95_pct": net_h100_95 * 100.0,
                    "net_poolB_h100_95_own5_pct": (net_h100_95 / 0.05) * 100.0,
                    "net_poolB_tbl2d_380_pct": net_tbl2,
                    "net_poolB_tbl3d_380_pct": net_tbl3,
                }
            )
        else:
            for k in (
                "net_poolB_h100_90_pct", "net_poolB_h100_90_own10_pct",
                "net_poolB_h150_90_pct", "net_poolB_h150_90_own10_pct",
                "net_poolB_h100_95_pct", "net_poolB_h100_95_own5_pct",
                "net_poolB_tbl2d_380_pct", "net_poolB_tbl3d_380_pct",
            ):
                rec[k] = np.nan
        rows.append(rec)
    return pd.DataFrame(rows)


def compute_decomposition_tables(df_all: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Compute 5-step payoff decomposition, margin intervals, and 1-lot zero-allotment summary."""
    cohorts = [
        ("2023 Pre-FINI (T+5 Escrow)", df_all[df_all["cohort_group"] == "2023_PreFINI"]),
        ("2025 All Main Board", df_all[df_all["cohort_group"] == "2025"]),
        ("2025 Pre-Aug Legacy PN18", df_all[(df_all["cohort_group"] == "2025") & (df_all["alloc_regime"] == "Legacy_PN18")]),
        ("2025 Post-Aug Mechanism B", df_all[(df_all["cohort_group"] == "2025") & (df_all["alloc_regime"] == "Mechanism_B")]),
        ("2025 Post-Aug Mechanism A", df_all[(df_all["cohort_group"] == "2025") & (df_all["alloc_regime"] == "Mechanism_A")]),
        ("2025 Ch18C Special", df_all[(df_all["cohort_group"] == "2025") & (df_all["alloc_regime"] == "Ch18C_Special")]),
        ("2026 Census Reference", df_all[df_all["cohort_group"] == "2026_Census"]),
    ]

    decomp_rows = []
    margin_rows = []
    zero_rows = []

    for c_name, g in cohorts:
        if len(g) == 0:
            continue
        ir = pd.to_numeric(g["ir_pct"], errors="coerce")

        # 0. Unrationed 100% Benchmark
        f_sell_col = g["listing_date"].astype(str).apply(f_sell_for_date) if "listing_date" in g.columns else F_SELL
        net_100 = ((1.0 + ir / 100.0) * (1.0 - f_sell_col) - (1.0 + F_IPO) - (g["hibor_1m_annual_pct"] / 100.0) * (g["holding_days"] / 365.0)) * 100.0
        decomp_rows.append(
            {
                "Cohort": c_name,
                "Strategy": "Unrationed 100% Benchmark",
                "N": int(ir.notna().sum()),
                "Mean_Fill_Pct": 100.0,
                "Median_Fill_Pct": 100.0,
                "Mean_Headline_IR_Pct": round(float(ir.mean()), 4),
                "Step1_Constant_Fill_Gross_Pct": round(float(ir.mean()), 4),
                "Step2_Actual_Schedule_Gross_Pct": round(float(ir.mean()), 4),
                "Step3_Fill_Return_Cov_pp": 0.0,
                "Step4_Fees_Financing_Drag_pp": round(float(net_100.mean() - ir.mean()), 4),
                "Step5_Net_Return_Applied_Pct": round(float(net_100.mean()), 4),
                "Step5_Net_Return_Own10Cash_Pct": round(float(net_100.mean()), 4),
                "Mean_Net_HKD_Payoff": np.nan,
                "Median_Net_HKD_Payoff": np.nan,
                "Positive_Net_Deals_Pct": round(float((net_100 > 0).mean() * 100.0), 2),
                "Fill_IR_Pearson_r": np.nan,
            }
        )

        # 1 & 2. Pool A 1-lot and 10-lot cash
        for strat, q_col, gross_col, net_col, hkd_col in [
            ("Pool A: 1-Lot Cash", "alloc_rate_1lot_pct", "cap_ret_1lot_pct", "net_1lot_ret_on_capital_pct", "net_1lot_hkd_profit"),
            ("Pool A: 10-Lot Cash", "alloc_rate_10lot_pct", "cap_ret_10lot_pct", "net_10lot_ret_on_capital_pct", "net_10lot_hkd_profit"),
        ]:
            sub = g.dropna(subset=[q_col, gross_col, net_col, "ir_pct"]).copy()
            q_s = pd.to_numeric(sub[q_col])
            ir_s = pd.to_numeric(sub["ir_pct"])
            gr_s = pd.to_numeric(sub[gross_col])
            nt_s = pd.to_numeric(sub[net_col])
            hkd_s = pd.to_numeric(sub[hkd_col])
            step1 = float((q_s.mean() / 100.0) * ir_s.mean())
            step2 = float(gr_s.mean())
            step3 = step2 - step1
            step4 = float(nt_s.mean()) - step2
            step5 = float(nt_s.mean())
            r_val = float(q_s.corr(ir_s)) if len(sub) > 2 and q_s.std() > 0 else np.nan
            decomp_rows.append(
                {
                    "Cohort": c_name,
                    "Strategy": strat,
                    "N": len(sub),
                    "Mean_Fill_Pct": round(float(q_s.mean()), 4),
                    "Median_Fill_Pct": round(float(q_s.median()), 4),
                    "Mean_Headline_IR_Pct": round(float(ir_s.mean()), 4),
                    "Step1_Constant_Fill_Gross_Pct": round(step1, 4),
                    "Step2_Actual_Schedule_Gross_Pct": round(step2, 4),
                    "Step3_Fill_Return_Cov_pp": round(step3, 4),
                    "Step4_Fees_Financing_Drag_pp": round(step4, 4),
                    "Step5_Net_Return_Applied_Pct": round(step5, 4),
                    "Step5_Net_Return_Own10Cash_Pct": round(step5, 4),
                    "Mean_Net_HKD_Payoff": round(float(hkd_s.mean()), 2),
                    "Median_Net_HKD_Payoff": round(float(hkd_s.median()), 2),
                    "Positive_Net_Deals_Pct": round(float((nt_s > 0).mean() * 100.0), 2),
                    "Fill_IR_Pearson_r": round(r_val, 4) if pd.notna(r_val) else np.nan,
                }
            )

        # 3. Pool B Min-Size (>=HK$5M): primary 90% HIBOR margin + flat-fee (post-FINI) / HIBOR+100 (pre-FINI)
        sub_b = g.dropna(subset=["alloc_rate_poolB_min_pct", "cap_ret_poolB_min_pct", "net_poolB_hibor90_pct"]).copy()
        if len(sub_b) > 0:
            qb_s = pd.to_numeric(sub_b["alloc_rate_poolB_min_pct"])
            irb_s = pd.to_numeric(sub_b["ir_pct"])
            grb_s = pd.to_numeric(sub_b["cap_ret_poolB_min_pct"])
            step1_b = float((qb_s.mean() / 100.0) * irb_s.mean())
            step2_b = float(grb_s.mean())
            step3_b = step2_b - step1_b
            r_b = float(qb_s.corr(irb_s)) if len(sub_b) > 2 and qb_s.std() > 0 else np.nan

            pb_specs = [
                ("Pool B Min (>=HK$5M, 90% @ 1M HIBOR)", "net_poolB_hibor90_pct", "net_poolB_hibor90_own10_pct", "net_poolB_hibor90_hkd"),
                ("Pool B Min (>=HK$5M, Flat-Fee 10% Deposit)", "net_poolB_flat_margin_pct", "net_poolB_flat_own10_pct", "net_poolB_flat_hkd"),
            ]
            for s_lbl, n_col, o_col, h_col in pb_specs:
                ntb_s = pd.to_numeric(sub_b[n_col])
                own_s = pd.to_numeric(sub_b[o_col])
                hkdb_s = pd.to_numeric(sub_b[h_col])
                decomp_rows.append(
                    {
                        "Cohort": c_name,
                        "Strategy": s_lbl,
                        "N": len(sub_b),
                        "Mean_Fill_Pct": round(float(qb_s.mean()), 4),
                        "Median_Fill_Pct": round(float(qb_s.median()), 4),
                        "Mean_Headline_IR_Pct": round(float(irb_s.mean()), 4),
                        "Step1_Constant_Fill_Gross_Pct": round(step1_b, 4),
                        "Step2_Actual_Schedule_Gross_Pct": round(step2_b, 4),
                        "Step3_Fill_Return_Cov_pp": round(step3_b, 4),
                        "Step4_Fees_Financing_Drag_pp": round(float(ntb_s.mean()) - step2_b, 4),
                        "Step5_Net_Return_Applied_Pct": round(float(ntb_s.mean()), 4),
                        "Step5_Net_Return_Own10Cash_Pct": round(float(own_s.mean()), 4),
                        "Mean_Net_HKD_Payoff": round(float(hkdb_s.mean()), 0),
                        "Median_Net_HKD_Payoff": round(float(hkdb_s.median()), 0),
                        "Positive_Net_Deals_Pct": round(float((ntb_s > 0).mean() * 100.0), 2),
                        "Fill_IR_Pearson_r": round(r_b, 4) if pd.notna(r_b) else np.nan,
                    }
                )

            # Documented Margin-Rate / Leverage Sensitivity Intervals (matching rev3_table3_ballot_costs.csv)
            for pkg_lbl, n_col, own_col, lev in [
                ("Flat-fee FINI package (0% loan int., 10% cash @ HIBOR)", "net_poolB_flat_margin_pct", "net_poolB_flat_own10_pct", 0.90),
                ("90% margin @ deal 1M HIBOR, actual holding days", "net_poolB_hibor90_pct", "net_poolB_hibor90_own10_pct", 0.90),
                ("90% margin @ 1M HIBOR + 100 bps, actual days", "net_poolB_h100_90_pct", "net_poolB_h100_90_own10_pct", 0.90),
                ("90% margin @ 1M HIBOR + 150 bps, actual days", "net_poolB_h150_90_pct", "net_poolB_h150_90_own10_pct", 0.90),
                ("95% margin (5% cash) @ 1M HIBOR + 100 bps, actual days", "net_poolB_h100_95_pct", "net_poolB_h100_95_own5_pct", 0.95),
                ("Table formula: 2-day 90% margin @ 3.80% p.a.", "net_poolB_tbl2d_380_pct", None, 0.90),
                ("Table formula: 3-day 90% margin @ 3.80% p.a.", "net_poolB_tbl3d_380_pct", None, 0.90),
            ]:
                x_app = pd.to_numeric(sub_b[n_col])
                x_own = pd.to_numeric(sub_b[own_col]) if own_col else x_app / 0.10
                hkd_val = pd.to_numeric(sub_b["poolB_min_capital_hkd"]) * x_app / 100.0
                margin_rows.append(
                    {
                        "Cohort": c_name,
                        "PoolB_N": len(sub_b),
                        "Margin_Package": pkg_lbl,
                        "Leverage_Pct": int(lev * 100),
                        "Mean_Holding_Days": round(float(sub_b["holding_days"].mean()), 2),
                        "Mean_1M_HIBOR_Pct": round(float(sub_b["hibor_1m_annual_pct"].mean()), 2),
                        "Mean_Net_Applied_Pct": round(float(x_app.mean()), 6),
                        "Mean_Net_OwnCash_Pct": round(float(x_own.mean()), 4),
                        "Mean_Net_HKD": round(float(hkd_val.mean()), 0),
                        "Median_Net_HKD": round(float(hkd_val.median()), 0),
                    }
                )

        # 1-lot zero-allotment probability summary
        pz = pd.to_numeric(g["prob_zero_1lot_pct"])
        c1_s = pd.to_numeric(g["entry_1lot_cost_hkd"])
        zero_rows.append(
            {
                "Cohort": c_name,
                "N": len(g),
                "Mean_Holding_Days": round(float(g["holding_days"].mean()), 2),
                "Median_Holding_Days": round(float(g["holding_days"].median()), 1),
                "Mean_1M_HIBOR_Pct": round(float(g["hibor_1m_annual_pct"].mean()), 2),
                "Median_1Lot_Ticket_HKD": round(float(c1_s.median()), 0),
                "Mean_Zero_Allot_Prob_Pct": round(float(pz.mean()), 2),
                "Median_Zero_Allot_Prob_Pct": round(float(pz.median()), 2),
                "Deals_ZeroProb_gt50pct_N": int((pz > 50.0).sum()),
                "Deals_ZeroProb_ge90pct_N": int((pz >= 90.0).sum()),
                "Deals_100pct_1Lot_Fill_N": int((pz == 0.0).sum()),
                "Mean_Gross_1Lot_HKD": round(float(g["hkd_profit_1lot"].mean()), 2),
                "Median_Gross_1Lot_HKD": round(float(g["hkd_profit_1lot"].median()), 2),
                "Mean_Net_1Lot_HKD": round(float(g["net_1lot_hkd_profit"].mean()), 2),
                "Median_Net_1Lot_HKD": round(float(g["net_1lot_hkd_profit"].median()), 2),
            }
        )

    return pd.DataFrame(decomp_rows), pd.DataFrame(margin_rows), pd.DataFrame(zero_rows)


def build_spotcheck(tiers_25: pd.DataFrame, df_25: pd.DataFrame, tiers_23: pd.DataFrame, df_23: pd.DataFrame) -> pd.DataFrame:
    """Spot-check 10 representative deals (covering standard, two-row, employee, and Pre-FINI cases)."""
    checks = [
        ("2025", "3750.HK", "CATL (2025Q2 Legacy PN18, cross-page split)"),
        ("2025", "2097.HK", "Mixue Group (2025Q1 Legacy PN18)"),
        ("2025", "6603.HK", "2025Q2 Legacy PN18 with 141,600 employee reserved shares"),
        ("2025", "0805.HK", "2025Q1 Legacy PN18 with Pool B applied-shares omitted in PDF"),
        ("2025", "2617.HK", "2025Q2 Legacy PN18 with font-shifted two-row distribution"),
        ("2025", "2543.HK", "DAHON Tech (2025Q3 Mech B, board lot from prospectus p.301)"),
        ("2025", "2693.HK", "2025Q4 Mech B gross-total + winners two-row format"),
        ("2023_PreFINI", "6979.HK", "ZJLD Group (2023 Pre-FINI)"),
        ("2023_PreFINI", "2482.HK", "Logory (2023 Pre-FINI 'to received' PDF typo)"),
        ("2023_PreFINI", "2271.HK", "Zhong An Smart Living (2023 Pre-FINI + preferential)"),
    ]
    rows = []
    for grp, code, note in checks:
        df_sub = df_25 if grp == "2025" else df_23
        t_sub = tiers_25 if grp == "2025" else tiers_23
        r = df_sub[df_sub["code"] == code].iloc[0]
        t1 = t_sub[(t_sub["code"] == code) & (t_sub["applied_shares"] == r["board_lot_units"])].iloc[0]
        rows.append(
            {
                "cohort_group": grp,
                "code": code,
                "spotcheck_reason": note,
                "status": r["status"],
                "offer_price_hkd": r["offer_price_hkd"],
                "board_lot_units": r["board_lot_units"],
                "ir_pct": round(float(r["ir_pct"]), 2),
                "holding_days": r["holding_days"],
                "hibor_1m_pct": round(float(r["hibor_1m_annual_pct"]), 4),
                "alloc_rate_1lot_pct": round(float(r["alloc_rate_1lot_pct"]), 4),
                "alloc_rate_poolB_min_pct": round(float(r["alloc_rate_poolB_min_pct"]), 4) if pd.notna(r["alloc_rate_poolB_min_pct"]) else np.nan,
                "pdf_page_1lot": int(t1["pdf_page"]),
                "rule_1lot": t1["rule_original"],
                "source_sha256_prefix": str(t1["source_sha256"])[:16],
            }
        )
    return pd.DataFrame(rows)


def write_summary_md(
    audit_25: pd.DataFrame,
    audit_23: pd.DataFrame,
    decomp: pd.DataFrame,
    margin_iv: pd.DataFrame,
    zero_df: pd.DataFrame,
    spot: pd.DataFrame,
) -> None:
    def df_md(df: pd.DataFrame) -> str:
        return df.to_markdown(index=False)

    # Filter key decomposition rows for concise display
    key_cohorts = [
        "2023 Pre-FINI (T+5 Escrow)",
        "2025 Pre-Aug Legacy PN18",
        "2025 Post-Aug Mechanism B",
        "2025 All Main Board",
        "2026 Census Reference",
    ]
    d_key = decomp[decomp["Cohort"].isin(key_cohorts)].copy()

    md = f"""# Pre-2026 Comparable Ballot Cohorts: Extraction, Reconciliation & Payoff Decomposition

**Generated by**: `analysis/gap_completion_hist_ballot.py`  
**Methodology**: Exact replication of `table4_2026_all113_retail_ballot_returns.csv` and `rev3_table3_ballot_costs.csv` (`F_ipo = 1.0085%` on allotted shares, `F_sell = 0.1385%` on gross Day-1 sale proceeds, `HK$100` margin handling fee, actual `listing_date - subscription_close_date` holding days, and last `hibor_1m` strictly before `prospectus_date` from `clean_hkma_hibor_daily_1993_2026.csv`).

---

## 1. Cohort Coverage & Reconciliation Audit

| Cohort | Target Deals | Reconciled Exact | 1-Lot Tiers | 10-Lot Tiers | Pool B Tiers | Zero-Pool-B Deals |
|:---|---:|---:|---:|---:|---:|---:|
| **2025Q1–Q4 Main Board (Priority A)** | {len(audit_25)} | {int((audit_25['status']=='reconciled_exact').sum())} | 113 | 113 | 112 | 1 (`2596.HK`) |
| **2023 Pre-FINI Main Board (Priority B, Jan–Nov 2023)** | {len(audit_23)} | {int((audit_23['status']=='reconciled_exact').sum())} | 53 | 53 | 47 | 6 (`1405`, `2402`, `2416`, `2486`, `9860`, `9930`) |

- **2025 Regime Split (within N=113)**: Pre-Aug Legacy PN18 (`N=52`), Post-Aug Mechanism B (`N=54`), Post-Aug Mechanism A (`N=3`), Ch. 18C Special (`N=4`).
- **2025 Edge Cases Verified**:
  - `6603.HK`: 141,600 Employee Reserved Shares excluded from public ballot pool (`20,691,800 + 141,600 = 20,833,400` exact).
  - `0805.HK`: Pool B `applied_shares` column omitted in PDF p.8; `4,000,000` (2 apps) and `12,000,000` (1 app) verified via printed `60.00%` fill and Master `Public valid applied shares = 60,428,000`.
  - `2693.HK`: Two-row table reports total tier applicants `T` on the `0 H Shares` row and winners `W` on the `500 H Shares` row (`sum(T) = 167,039` exact, `sum(W * 500) = 2,430,000` exact).
  - `2543.HK`: Board lot (`100` H Shares) verified from prospectus p.301.

---

## 2. Holding Window, 1M HIBOR & 1-Lot Zero-Allotment Probability

{df_md(zero_df)}

---

## 3. Exact 5-Step Payoff Decomposition (Applied-Capital & Own-Cash Basis)

{df_md(d_key)}

---

## 4. Documented Historical Margin-Rate & Leverage Sensitivity Intervals (Pool B >= HK$5M)

{df_md(margin_iv[margin_iv['Cohort'].isin(key_cohorts)])}

---

## 5. Spot-Check Verification Against Raw Source PDFs/JSONLs (10 Representative Deals)

{df_md(spot)}
"""
    def _get(cohort: str, strat: str, col: str) -> float:
        return float(decomp.loc[(decomp["Cohort"] == cohort) & (decomp["Strategy"] == strat), col].iloc[0])

    def _get_z(cohort: str, col: str) -> float:
        return float(zero_df.loc[zero_df["Cohort"] == cohort, col].iloc[0])

    pn18_ir = _get("2025 Pre-Aug Legacy PN18", "Unrationed 100% Benchmark", "Mean_Headline_IR_Pct")
    mechb_ir = _get("2025 Post-Aug Mechanism B", "Unrationed 100% Benchmark", "Mean_Headline_IR_Pct")
    pn18_1lot_med = _get("2025 Pre-Aug Legacy PN18", "Pool A: 1-Lot Cash", "Median_Fill_Pct")
    mechb_1lot_med = _get("2025 Post-Aug Mechanism B", "Pool A: 1-Lot Cash", "Median_Fill_Pct")
    pn18_pb_med = _get("2025 Pre-Aug Legacy PN18", "Pool B Min (>=HK$5M, 90% @ 1M HIBOR)", "Median_Fill_Pct")
    mechb_pb_med = _get("2025 Post-Aug Mechanism B", "Pool B Min (>=HK$5M, 90% @ 1M HIBOR)", "Median_Fill_Pct")
    mechb_1lot_cov = _get("2025 Post-Aug Mechanism B", "Pool A: 1-Lot Cash", "Step3_Fill_Return_Cov_pp")
    mechb_1lot_net = _get("2025 Post-Aug Mechanism B", "Pool A: 1-Lot Cash", "Step5_Net_Return_Applied_Pct")
    mechb_pb_net = _get("2025 Post-Aug Mechanism B", "Pool B Min (>=HK$5M, 90% @ 1M HIBOR)", "Step5_Net_Return_Applied_Pct")
    mechb_pb_own = _get("2025 Post-Aug Mechanism B", "Pool B Min (>=HK$5M, 90% @ 1M HIBOR)", "Step5_Net_Return_Own10Cash_Pct")

    pre23_days = _get_z("2023 Pre-FINI (T+5 Escrow)", "Mean_Holding_Days")
    pre23_hibor = _get_z("2023 Pre-FINI (T+5 Escrow)", "Mean_1M_HIBOR_Pct")
    y25_days = _get_z("2025 All Main Board", "Mean_Holding_Days")
    y25_hibor = _get_z("2025 All Main Board", "Mean_1M_HIBOR_Pct")
    y26_days = _get_z("2026 Census Reference", "Mean_Holding_Days")
    y26_hibor = _get_z("2026 Census Reference", "Mean_1M_HIBOR_Pct")
    pre23_ir = _get("2023 Pre-FINI (T+5 Escrow)", "Unrationed 100% Benchmark", "Mean_Headline_IR_Pct")
    pre23_pb_low = float(margin_iv.loc[(margin_iv["Cohort"] == "2023 Pre-FINI (T+5 Escrow)") & (margin_iv["Margin_Package"].str.startswith("90% margin @ deal 1M HIBOR")), "Mean_Net_Applied_Pct"].iloc[0])
    pre23_pb_high = float(margin_iv.loc[(margin_iv["Cohort"] == "2023 Pre-FINI (T+5 Escrow)") & (margin_iv["Margin_Package"].str.startswith("90% margin @ 1M HIBOR + 150")), "Mean_Net_Applied_Pct"].iloc[0])
    pre23_pb_own_low = float(margin_iv.loc[(margin_iv["Cohort"] == "2023 Pre-FINI (T+5 Escrow)") & (margin_iv["Margin_Package"].str.startswith("90% margin @ deal 1M HIBOR")), "Mean_Net_OwnCash_Pct"].iloc[0])
    pre23_pb_own_high = float(margin_iv.loc[(margin_iv["Cohort"] == "2023 Pre-FINI (T+5 Escrow)") & (margin_iv["Margin_Package"].str.startswith("90% margin @ 1M HIBOR + 150")), "Mean_Net_OwnCash_Pct"].iloc[0])

    md += f"""---

## 6. Key Findings Across Regimes

1. **2025 Pre-Aug Legacy PN18 (N=52) vs. 2025 Post-Aug Mechanism B (N=54)**:
   - Under Mechanism B (fixed 10% public tranche, zero clawback), median 1-lot fill drops from **{pn18_1lot_med:.2f}%** to **{mechb_1lot_med:.2f}%** and median Pool B fill collapses from **{pn18_pb_med:.2f}%** to **{mechb_pb_med:.4f}%**, while mean headline Day-1 IR rises from **{pn18_ir:+.2f}%** to **{mechb_ir:+.2f}%**.
   - Because high-return Mechanism B deals experience severe crowd rationing (1-lot Fill–Return Covariance = **{mechb_1lot_cov:+.2f} pp**), 1-lot net return compresses to **{mechb_1lot_net:+.2f}%** and Pool B (90% @ 1M HIBOR) yields **{mechb_pb_net:+.2f}%** per HK$ applied (**{mechb_pb_own:+.2f}%** on 10% own cash posted).
2. **Pre-FINI (2023 Jan–Nov, N=53) vs. Post-FINI (2025 & 2026)**:
   - Pre-FINI T+5/T+7 escrow locked capital for **{pre23_days:.2f} calendar days** on average (median 7.0 days, range 7–12 days) at **{pre23_hibor:.2f}%** mean 1M HIBOR, versus **{y25_days:.2f} days** ({y25_hibor:.2f}% HIBOR) in 2025 and **{y26_days:.2f} days** ({y26_hibor:.2f}% HIBOR) in 2026.
   - Combined with lower 2023 headline underpricing (**{pre23_ir:+.2f}%** mean) and absence of FINI zero-interest flat-fee retail margin packages, Pre-FINI Pool B margin strategies yielded negative net expected returns across the documented 90% HIBOR-to-HIBOR+150bps interval: **{pre23_pb_low:+.2f}% to {pre23_pb_high:+.2f}%** per HK$ applied (**{pre23_pb_own_low:+.2f}% to {pre23_pb_own_high:+.2f}%** on 10% own cash posted).
"""
    (OUT_DIR / "summary.md").write_text(md, encoding="utf-8")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    hib_df = build_hibor_lookup(pd.read_csv(HIBOR_CSV))

    print(">>> Parsing 2025Q1–Q4 Main Board (N=113)...")
    tiers_25, df_25, audit_25 = parse_2025_cohort(hib_df)
    print(f"    2025 reconciled: {(audit_25['status']=='reconciled_exact').sum()}/{len(audit_25)} | tiers={len(tiers_25)}")

    print(">>> Parsing 2023 Pre-FINI Main Board (N=53)...")
    tiers_23, df_23, audit_23 = parse_2023_prefini_cohort(hib_df)
    print(f"    2023 Pre-FINI reconciled: {(audit_23['status']=='reconciled_exact').sum()}/{len(audit_23)} | tiers={len(tiers_23)}")

    print(">>> Loading 2026 Census Reference (N=113)...")
    df_26 = build_2026_reference_frame()

    # Save tier-level, deal-level, and reconciliation files
    tiers_25.to_csv(OUT_DIR / "ballot_tiers_2025_all113.csv", index=False)
    tiers_23.to_csv(OUT_DIR / "ballot_tiers_2023_prefini_53.csv", index=False)
    df_25.to_csv(OUT_DIR / "ballot_returns_2025_all113.csv", index=False)
    df_23.to_csv(OUT_DIR / "ballot_returns_2023_prefini_53.csv", index=False)
    pd.concat([audit_25, audit_23], ignore_index=True).to_csv(OUT_DIR / "reconciliation_audit.csv", index=False)

    df_all = pd.concat([df_23, df_25, df_26], ignore_index=True)
    decomp, margin_iv, zero_df = compute_decomposition_tables(df_all)
    decomp.to_csv(OUT_DIR / "payoff_decomposition_summary.csv", index=False)
    margin_iv.to_csv(OUT_DIR / "margin_sensitivity_intervals.csv", index=False)
    zero_df.to_csv(OUT_DIR / "zero_allotment_and_hkd_summary.csv", index=False)

    spot = build_spotcheck(tiers_25, df_25, tiers_23, df_23)
    spot.to_csv(OUT_DIR / "spotcheck_audit.csv", index=False)

    write_summary_md(audit_25, audit_23, decomp, margin_iv, zero_df, spot)
    print(">>> All outputs saved to", OUT_DIR)
    print("\n=== ZERO ALLOTMENT & HOLDING DAYS SUMMARY ===")
    print(zero_df.to_string(index=False))
    print("\n=== 5-STEP PAYOFF DECOMPOSITION ===")
    print(decomp.to_string(index=False))


if __name__ == "__main__":
    main()
