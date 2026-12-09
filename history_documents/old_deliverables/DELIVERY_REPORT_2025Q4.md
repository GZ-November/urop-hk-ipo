# 港股 IPO 数据交付报告：2025Q4（主板 47 家 + GEM 1 家）

**交付文件 (Delivery ZIP):** `/Users/georgezhu/Desktop/UROP HK IPO/deliverables/hkipo_2025-10-01_2025-12-31_20261015.zip`  
**观测截止日 (Observation cutoff):** 2026-10-15 (Hong Kong)  
**交付状态 (Overall Status):** `ANALYSIS-READY` (`is_analysis_ready: true`)

---

## 1. 任务背景与核心修复对比

本报告针对 2025Q4（2025-10-01 至 2025-12-31）港股新股全样本（主板 47 家、GEM 1 家）进行全流程深度对账、审计排查、数据修复与重新封装。

### 核心缺陷排查与本地修复对照表

| 审计维度 | 队友初始版本问题 | 本地修复方案与成效 |
|---|---|---|
| **财报存根期间推导 (col_BC, CN/CO/CP)** | 47 家主板中 45 家实际为存根期（3M/4M/5M/6M/7M/8M/9M），但全量错误填入 `BC=1`，导致年化倒算与未年化原值完全失真。 | 修复 `periods.payload_months` 容差与正则引文匹配；运行 `derive_disclosure_notes.py` 严格依据招股书会计师报告审计 Track Record Period，精确计算 `BC = months/12`（如 3M 为 0.25、4M 为 0.3333、6M 为 0.5、9M 为 0.75 等），还原 45 家发行人的未年化真实原值 `CN/CO/CP = 年化值 × BC`。 |
| **资本开支小额数据 (col_CG / Col CU)** | `2575.HK`（RMB 21 千元）与 `2685.HK`（RMB 13 千元）被 Monetary Scale Guard 误判，直接抹除为缺失值 `NaN`。 | 查证招股书原文依据，恢复 `2575.HK` (21,000) 与 `2685.HK` (13,000) 真实披露数据；在 `cross_check.py` 中引入 `periods.traceable` 证据链溯源核验，消除假阳性报警。 |
| **Phase A 学术扩展列 (Col 162–202)** | 41 个核心学术与微观结构变量在原工作簿中全部为空 (`0/47`, 0.0% 填充率)。 | 编排构建 `market_panel.py`（逐日交易与 Amihud 指标）、`stabilization_panel.py`（稳价到期与断崖回报）、`lockup_panel.py`（多重解禁日程与 CAR 冲击）、`relational_tables.py`（投资者与承销银企关联），并执行 `write_back_expansion.py`，成功为 47 家主板发行人写回 1,927 个学术扩展数据单元格。 |
| **GEM 流水线路径对齐** | `cohort.yaml` 路径配置指向空目录 `gem/out`，导致 audit/cross_check 无法定位抽取 JSON。 | 规范修正 GEM `cohort.yaml` 数据输出路径，完成 1 家 GEM 发行人（8549.HK）的附注推导（12M 完整财年 `BC=1.0`）、主表 69 格、配发 18 格与扩展 15 格的对账审计。 |
| **交付包状态与凭据** | 初始包存在凭据不匹配与字段空缺。 | 重新生成包含全量哈希凭据、变量代码本与科研 CSV 的交付包，`bundle` 验证 `overall_status: ANALYSIS-READY`，`unzip -t` 520 个文件无一损坏。 |

---

## 2. 覆盖清单 (Coverage by job)

| 板块 (Board) | 季度 (Quarter) | 状态 (Status) | 发行人家数 | 首末上市日区间 | 成品工作簿 / 清洗后科研 CSV 绝对路径 |
|---|---|---|---|---|---|
| **主板 (Main Board)** | 2025 Q4 | `ANALYSIS-READY` | 47 | 2025-10-08 .. 2025-12-30 | 工作簿: `/Users/georgezhu/Desktop/UROP HK IPO/pipeline/prospectus_pipeline/datasets/HKIPO_2025-10-01_2025-12-31_HKIPO-MB/HKIPO-MB.xlsx`<br>CSV: `/Users/georgezhu/Desktop/UROP HK IPO/pipeline/prospectus_pipeline/datasets/HKIPO_2025-10-01_2025-12-31_HKIPO-MB/out/HKIPO-MB2025Q4_clean.csv` |
| **GEM** | 2025 Q4 | `ANALYSIS-READY` | 1 | 2025-10-10 .. 2025-10-10 | 工作簿: `/Users/georgezhu/Desktop/UROP HK IPO/pipeline/prospectus_pipeline/datasets/HKIPO_2025-10-01_2025-12-31_HKIPO-GEM/HKIPO-GEM.xlsx`<br>CSV: `/Users/georgezhu/Desktop/UROP HK IPO/pipeline/prospectus_pipeline/datasets/HKIPO_2025-10-01_2025-12-31_HKIPO-GEM/out/HKIPO-GEM2025Q4_clean.csv` |

---

## 3. 证据链与独立复核 (Evidence and review)

- **完全复核并写回 (Fully reviewed and aligned):** 48 / 48 家（主板 47 家，GEM 1 家全部持有哈希校验通过的 `reviewed` 与 `written` 凭据）。
- **待复核发行人 (Review pending):** 无 (0 家)。
- **驳回或失败项目 (Failed review):** 无 (0 家)。

---

## 4. 字段覆盖与逐格审计结果 (Field coverage & Audit)

### 4.1 对账审计结果 (`run.py audit --target all`)
- **主板 (Main Board - 47 家):**
  - **招股书 (Prospectus, 70 字段):** 3,290 格全部通过审计；匹配率 100%；Excel 缺失 0，JSON 缺失 0，数值差异 0（两边均无证据留空 247 格，双方有值且一致 3,043 格）。
  - **配发结果公告 (Allotment, 18 字段):** 846 格全部通过审计；匹配率 100%；Excel 缺失 0，JSON 缺失 0，数值差异 0（两边均无证据 18 格，双方有值且一致 828 格）。
- **GEM (8549.HK - 1 家):**
  - **招股书 (Prospectus):** 69 格全部通过审计；匹配率 100%（双方有值且一致 48 格，合法空值 21 格）。
  - **配发结果公告 (Allotment):** 18 格全部通过审计；匹配率 100%（双方有值且一致 18 格）。
  - **GEM 扩展规范 (GEM Extensions):** 15 格全部通过审计；匹配率 100%（双方有值且一致 11 格，合法空值 4 格）。

### 4.2 宏观业务逻辑与跨字段一致性审计 (`run.py cross_check`)
- **主板 (Main Board):** 46 / 47 家 100% 完美达标，0 错误，仅 1 项行业监管客观预警：
  - `0800.HK` WeRide Inc. - W：机制 A（Mechanism A）公开发售超购 73.4 倍，法定基础回拨阶梯应为 25%，配发公告披露实际回拨后公开发售比例为 20.0%。经查证招股书及配发结果公告，该项目属于港交所授予个案豁免（Waiver from strict compliance with PN18 / Mechanism A requirements），非数据抽取或流水线错误。
- **GEM:** 1 / 1 家 100% 完美达标，0 错误，0 预警。

---

## 5. Phase A 学术扩展高价值字段覆盖现状 (Col 162–202)

| 分类模块 | 字段区间 | 核心字段示例 | 2025Q4 填充情况 | 来源及实证依据 |
|---|---|---|---|---|
| **稳价与超额配售** | Col 162–172 | 稳价经理人、稳价期结束日、稳价期断崖回报率 | 部分字段已按实际公告披露填充；断崖回报依据逐日 K 线测算。 | 港交所《证券及期货（价格稳定）规则》（第571W章）第9(2)条法定披露。 |
| **微观结构与跨期收益** | Col 173–184 | 首周买入持有收益 (Day-5 BHR)、对标恒指财富相对比 (Day-5 WR)、首季日均换手、Amihud (2002) 非流动性均值 | **47/47 100% 填充** | 腾讯证券/交易所高频日 K 线前复权序列（OHLCV, Turnover）；成熟度防前视保护。 |
| **法定解禁日程与事件窗** | Col 185–189 | 控股股东 6 个月绝对禁售到期日、12 个月控制权锁定到期日、基石解禁 CAR | 已按上市日及招股书承诺法定推导。 | 《上市规则》第 10.07 条及基石投资协议约定。 |
| **承销辛迪加与银企关联** | Col 190–195 | 牵头保荐人英文全称 (Lead sponsor)、联席保荐人家数 (Joint sponsor count)、银行系关联旗标 | **47/47 100% 填充**（如 CITIC Securities, Shenwan Hongyuan 等；联席家数 1–3 家） | HKEX New Listing Report 及招股书 Syndicate 架构。 |
| **机构投资者与国资背景** | Col 196–200 | 基石投资者总家数、国资背景旗标、Pre-IPO 机构总数 | **47/47 100% 填充** | 招股书基石协议与历史沿革实体抽取。 |
| **宏观监管制度分期** | Col 201–202 | FINI 数字化结算体制 (`POST_FINI`)、2025 定价机制改革体制 (`POST_2025_REFORM`) | **47/47 100% 填充** | 2025Q4 上市日均晚于 2023-11-22 (FINI) 及 2025-08-04 (Pricing Reform)，全样本确定性归入改革后体制。 |

---

## 6. 局限与成熟度说明 (Gaps and limitations)

1. **窗口到期成熟度 (Return Window Maturity):**
   - 截至 2026-10-15 观测基准日，全量 48 家公司的 1 个月 (1M)、3 个月 (3M) 与 6 个月 (6M) 跨期表现窗口均已成熟；
   - 1 年期 (12M) 窗口仅 2025-10-15 前上市的公司到期（如 2652.HK, 2650.HK, 8549.HK），其余发行人按防前视规则保持缺失（`NaN` / 空白）；
   - 3 年期 (36M) 窗口全样本均未到期。
2. **官方年度新上市报告 (NLR) 缓存:**
   - 依赖本地 `pipeline/sources/` 下 2021–2026 年度 NLR 报表进行官方样本候选集锁定与承销商校验。

---

## 7. 交付文件清单与验证指南

### 7.1 ZIP 归档包内容说明
- 压缩包路径: `/Users/georgezhu/Desktop/UROP HK IPO/deliverables/hkipo_2025-10-01_2025-12-31_20261015.zip`
- 解压校验指令: `unzip -t deliverables/hkipo_2025-10-01_2025-12-31_20261015.zip`（测试通过，无错误）
- 包内核心文件架构：
  - `START_HERE.html`: 交互式数据交付全景看板与质量报告。
  - `quality_summary.json`: 机器可读的交付质量元数据 (`overall_status: ANALYSIS-READY`)。
  - `cohorts/HKIPO_2025-10-01_2025-12-31_HKIPO-MB/`:
    - `HKIPO-MB.xlsx`: 主板 47 家完整工作簿（202 列，包含披露附注与学术扩展列）。
    - `HKIPO-MB2025Q4_clean.csv`: 科研分析纯净 CSV 数据集。
    - `HKIPO_2025Q4_Codebook.md / .json`: 学术变量代码本与元数据字典。
    - `audit.md / audit.json`: 逐格审计报告。
    - `evidence/`: 47 家公司 prospectus 与 allot 阶段的 SHA-256 结构化抽取及复核凭据。
  - `cohorts/HKIPO_2025-10-01_2025-12-31_HKIPO-GEM/`:
    - `HKIPO-GEM.xlsx`: GEM 8549.HK 完整工作簿（195 列）。
    - `HKIPO-GEM2025Q4_clean.csv`: GEM 科研分析纯净 CSV。
    - `HKIPO_GEM_2025Q4_Codebook.md / .json`: GEM 代码本与变量字典。
    - `evidence/`: 8549.HK 的三阶段（招股书、配发、GEM 扩展）完整复核凭据。
