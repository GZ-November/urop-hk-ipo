# Hong Kong IPO Research (1994–2026)

[![CI](https://github.com/GZ-November/urop-hk-ipo/actions/workflows/ci.yml/badge.svg)](https://github.com/GZ-November/urop-hk-ipo/actions)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**Language / 语言**: [English](#hong-kong-ipo-research-19942026) | [简体中文概览与全周期指南](#港股-ipo-研究与全周期采集流水线概览) · [2000–2026 Workflow Manual (EN / 中文)](docs/WORKFLOW_2000_2026.md)

An empirical corporate-finance research project and evidence-linked disclosure pipeline studying **Hong Kong Initial Public Offerings (1994–2026)**. The repository combines a reconciled **33-year population census (2,866 ordinary IPOs, HK\$5.66 trillion raised)**, **filing-audited 2025–2026 Main Board microdata ($N = 226$)**, a **2023–2026 cross-cycle retail ballot dataset ($N = 279$)**, and an automated multi-agent pipeline that turns HKEX prospectuses and allotment notices into independently reviewed, 202-variable workbooks.

- **Census Window**: January 10, 1994 – September 30, 2026 (2,289 Main Board + 577 GEM ordinary operating IPOs)
- **Secondary Market Cutoff**: November 12, 2026
- **Institution**: Undergraduate Research Opportunities Program (UROP1100T), The Hong Kong University of Science and Technology (HKUST)

---

## Read the Research

| Document | Format | Scope |
|---|---|---|
| **UROP1100T Submission Report** *(Dec 2026, 12 pp.)* | [PDF](docs/reports/UROP1100T_ZHU%20Jia%20Qi.pdf) · [LaTeX](docs/reports/UROP1100T_ZHU%20Jia%20Qi.tex) | Standalone English academic report covering going-public costs, PN18/Mechanism B, FINI & ballot payoffs, long-run alphas, lifetime skewness, lockups, and Stock Connect |
| **Complete Research Monograph** *(Nov 21, 2026, 120 pp.)* | [PDF](docs/overview_paper/HK_IPO_Financial_History_Master.pdf) · [Markdown](docs/overview_paper/HK_IPO_Financial_History_Master.md) · [LaTeX](docs/overview_paper/HK_IPO_Financial_History_Master.tex) | Full 1891–2026 financial history, 33-year IPO census, issuer & intermediary structure, aftermarket dynamics, case histories, and Appendices A–C |
| **1994–2026 Prospectus Data Blueprint** | [Markdown](docs/PROSPECTUS_DATA_BLUEPRINT_1994_2026.md) | Data-Asset First roadmap covering commercial-database blind spots, 10 primary-filing modules, and quasi-experimental designs |
| **Historical Archive** | [Index](history_documents/README.md) | Superseded drafts, earlier progress snapshots, referee memos, and October 2026 delivery archives |

---

## Key Empirical Findings (Verified through November 12, 2026)

- **Divergent Issuance & Vendor Hygiene**: Pure Main Board first-time IPOs rose 64.3% after 2000 (42.7/yr in 1994–1999 to 70.1/yr in 2000–2025), while cleaning commercial feeds against filings removed 259 non-ordinary admissions, 211 recycled/transferred tickers, 54 unadjusted reverse splits, 999 placeholder zero fees, and 475 unquoted delisting gaps.
- **Fixed Going-Public Cost Regressivity**: Proceeds-weighted underwriting spreads average **2.05%** ($N = 1,758$), avoiding U.S. 7% clustering, yet fixed legal, audit, and sponsor charges lift total direct costs to **17.95%** in the smallest quartile versus **3.26%** in the largest ($N = 215$, 2025Q1–2026Q3).
- **PN18 Clawbacks & August 2025 Mechanism B**: Crossing the PN18 15x cutoff raised retail allocation by +21.87 pp alongside a -0.2612 drop in $\log(P_1/P_0)$ across 213 ex-ante standard-rule deals (with covariate-mix caveats). After August 4, 2025, **98.0% (148/151)** of eligible non-18C issuers adopted Mechanism B (fixed $\ge 10\%$ public tranche, zero mandatory clawback), reducing retail share by -19.28 pp and Day-1 volume-to-offer by -9.82 pp across $N = 226$.
- **Retail Ballot Payoffs Under FINI**: In 2026Q1–Q3 ($N = 113$), rationing and funding drag compress a **+53.15%** mean debut return down to **+1.92%** net on one-lot cash orders (median expected gain HK\$19; 89.22% mean zero-allotment probability) and **-0.065%** applied (**-0.65%** on 10% own cash) on financed Pool B orders — negative across every cycle since 2023.
- **Long-Horizon Returns & Right-Tail Skewness**: Main Board one-year BHAR over an estimated dividend-reinvested Hang Seng benchmark flips from **+4.91%** at offer price to **-4.10%** from first-day close ($N = 1,976$; -5.55% size-matched). Proceeds-weighted Main Board factor alphas span zero while GEM remains deeply negative across all multi-factor models. Through November 2026 ($N = 2,117$), **77.47%** of verified IPOs trade below offer (median -63.20%), yet the top 1% (21 firms) generate **73.77%** of gross gains among appreciating stocks (+HK\$3,705.5B net tranche appreciation).
- **Lockups & Stock Connect**: Day +180 Cayman vs. PRC H-share return gaps (-17.31 pp) reflect persistent issuer-mix drift rather than an isolated unlock shock (confirmed by a -15.43 pp Day +240 placebo). Automatic A+H Connect admission lifts daily trading value (+0.307 log points; +0.638 on archived official effective dates, $N = 39$), yet non-fungibility keeps the H-share discount wide (-28.20% pre vs. -26.51% post, $p = 0.179$).

---

## Repository Layout

```text
urop-hk-ipo/
├── docs/
│   ├── reports/                 Latest UROP1100T submission report (PDF & LaTeX)
│   ├── overview_paper/          Latest 120-page monograph (PDF, MD, TeX, figures, notes)
│   ├── PROSPECTUS_DATA_BLUEPRINT_1994_2026.md
│   └── README.md                Full documentation index & operational guides
├── history_documents/           Archived superseded drafts, referee notes & old ZIPs
├── research_workspace/          English-named symlink index to canonical data & outputs
│   ├── 01_workbooks/            2026 quarterly Excel workbooks (Main Board & GEM)
│   ├── 02_research_inputs/      Clean CSVs, master panel, A+H & margin inputs
│   ├── 03_data_dictionary/      Codebooks, variable registry & terminology
│   ├── 04_reports_and_plans/    Links to latest UROP report, monograph & plans
│   ├── 05_analysis_results/     Generated tables & figures by topic
│   ├── 06_sources_and_audits/   Official listing reports & audit trails
│   └── 07_historical_data/      2025 Q1/Q2 cohorts & cross-year references
├── analysis/                    Econometric scripts, 33-year census & study outputs
├── pipeline/                    202-variable HKEX disclosure pipeline, cohorts & registry
├── config/                      Workspace symlink catalog (research_workspace.json)
├── tools/                       Bootstrap, bundle & workspace maintenance scripts
├── run.py                       Unified CLI entry point (plan/start/work/analysis/bundle)
└── Makefile                     Reproducible checks, workspace validation & analysis targets
```

---

## Quickstart & Reproducibility

### 1. Local Setup & Verification

```bash
git clone https://github.com/GZ-November/urop-hk-ipo.git
cd urop-hk-ipo
python3 tools/bootstrap.py        # installs locked dependencies & hk-ipo-collect skill
make check-code                   # syntax checks, 420 pipeline tests, 73 analysis tests & registry check
make workspace-check              # verifies all research_workspace/ links
```

### 2. Run Empirical Studies

```bash
python3 run.py analysis --list
python3 run.py analysis --study basic
python3 run.py analysis --study underpricing --study ah --study margin
make analysis                     # regenerate registered 2026 analysis outputs
```

### 3. Agent-Driven HKEX Data Collection

Give this repository to a shell-capable coding agent (Claude Code, Codex, or Antigravity) with a listing period:

> Collect Hong Kong IPOs listed in 2025 Q4. / 收集 2025 年第四季度的港股 IPO

Or preview / invoke manually via `run.py`:

```bash
python3 run.py plan 2025Q4
python3 run.py status --config prospectus_pipeline/config_2026q3.yaml
python3 run.py audit --target all --config prospectus_pipeline/config_2026q3.yaml
```

For full operational details, see [docs/AGENT_INSTRUCTIONS.md](docs/AGENT_INSTRUCTIONS.md), [docs/GEM_PIPELINE.md](docs/GEM_PIPELINE.md), [docs/QUICKSTART.md](docs/QUICKSTART.md), and [docs/TEAM_INSTRUCTIONS.pdf](docs/TEAM_INSTRUCTIONS.pdf).

---

## Open the Data & Key Files

| What you need | Path |
|---|---|
| Browse daily research index | [research_workspace/README.md](research_workspace/README.md) |
| 2026 Main Board quarterly workbooks | [Q1](pipeline/cohorts/HKIPO-MB2026Q1.xlsx) · [Q2](pipeline/cohorts/HKIPO-MB2026Q2.xlsx) · [Q3](pipeline/cohorts/HKIPO-MB2026Q3.xlsx) |
| Combined clean master panel | [HKIPO-MB-MASTER_clean.csv](pipeline/exports/HKIPO-MB-MASTER_clean.csv) |
| 33-year census panel (1994–2026Q3) | [hkipo_33y_master_panel_1994_2026_tier1_complete.csv](analysis/out/overview_1994_2026/hkipo_33y_master_panel_1994_2026_tier1_complete.csv) |
| Variable schema & definitions | [Variable Registry (202 vars)](pipeline/registry/HKIPO_Variable_Registry.yaml) · [Q3 Codebook](pipeline/codebooks/HKIPO_2026Q3_Codebook.md) · [Terminology](CONTEXT.md) |
| Empirical tables & statistics | [Basic Statistics](analysis/out/basic_statistics/basic_statistics.md) · [Stylized Facts](analysis/out/module_a/table1_stylized_facts.md) · [Regressions](analysis/out/module_b/table4_regressions.md) · [Retail & Cornerstones](analysis/out/research_frontier/research.md) |
| Architecture & documentation index | [docs/README.md](docs/README.md) · [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · [analysis/README.md](analysis/README.md) |

---

## <a id="港股-ipo-研究与全周期采集流水线概览"></a>港股 IPO 研究与全周期采集流水线概览

本仓库整合了香港交易所 **1994–2026Q3 三十三年普通 IPO 普查（2,866 宗，募资 HK\$5.66 万亿）**、**2025–2026 主板逐宗招股书审计微数据（226 宗）**、**2023–2026 跨周期散户配售收益面板（279 宗）**，以及一套面向 AI 智能体的 **202 字段证据链采集与复核流水线**。

### 核心文档快速入口
- **UROP1100T 正式提交报告（12 页英文版）**：[UROP1100T_ZHU Jia Qi.pdf](docs/reports/UROP1100T_ZHU%20Jia%20Qi.pdf)（[LaTeX 源码](docs/reports/UROP1100T_ZHU%20Jia%20Qi.tex)）
- **120 页完整研究专著总稿（1891–2026）**：[HK_IPO_Financial_History_Master.pdf](docs/overview_paper/HK_IPO_Financial_History_Master.pdf)（[Markdown](docs/overview_paper/HK_IPO_Financial_History_Master.md)）
- **1994–2026 招股书独门数据蓝图**：[docs/PROSPECTUS_DATA_BLUEPRINT_1994_2026.md](docs/PROSPECTUS_DATA_BLUEPRINT_1994_2026.md)
- **历史草稿与过程归档**：[history_documents/README.md](history_documents/README.md)

### 六步端到端采集与校验流程（详情见 [docs/WORKFLOW_2000_2026.md](docs/WORKFLOW_2000_2026.md)）

```text
  [1. 周期拆解]  python3 run.py plan <period>       -> 按 [板块 × 季度] 自动规划
  [2. 官方发现]  python3 run.py start ...           -> 下载招股书/配发表 + 0-Token 原生表格解析 -> Exit 3
  [3. 捆绑抽取]  python3 run.py work next ...       -> 单发行人上下文抽取 + 导师手册 §2.3 会计期标准
  [4. 独立复核]  python3 run.py work next ...       -> 700 字符原文切片双盲核验 + SHA-256 签收
  [5. 门禁回写]  python3 run.py resume ...          -> 哈希门禁写回工作簿 + 行情/HIBOR/HSIC/学术衍生
  [6. 导出交付]  export -> master --derive -> bundle -> 输出纯净 CSV、字典与可复现交付 ZIP
```

---

## Checks, Data Policy & License

- `make check-code` runs Python syntax compilation, pipeline & analysis test suites, and variable-registry consistency checks (shared with GitHub Actions CI and `.githooks/pre-push`).
- `make workspace-check` validates all symlink entries in `config/research_workspace.json`.
- Raw PDF downloads, full-text caches, credentials, and local logs remain untracked (see [.gitignore](.gitignore), [CONTRIBUTING.md](CONTRIBUTING.md), and [SECURITY.md](SECURITY.md)).

Released under the [MIT License](LICENSE).
