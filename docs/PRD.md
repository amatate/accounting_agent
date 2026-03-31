# PRD：企业财务智能体（M0 Demo → M1 试点）

**版本**：0.1（M0 演示）  
**日期**：2026-03-31  
**目标读者**：产品、研发、财务信息化负责人  

## 1. 背景与痛点

企业财务链条跨越多个系统：**自研采购**、**金蝶（核算/应付等）**、**汇联易（费控报销）**，并可能存在其他外围系统。典型问题包括：

- 主数据与单据口径在多系统间**不一致**，对账与异常定位高度依赖人肉。
- **月结、对账、费用合规初审**消耗大量重复劳动；跨部门协同（财务—采购—业务）沟通成本高。
- 管理层需要「**从指标到行动**」的叙事，但现有 BI 看板多停留在展示层，缺少可审计的推导链。

本 PRD 描述 **M0：本地 Mock 演示** 已实现的范围，以及 **M1：试点对接** 的建议边界，用于争取研发与数据资源。

## 2. 目标与非目标

### 2.1 目标（M0）

- 用 **LangGraph** 编排 3 条可点击演示路径，证明「智能体 + 工具 + 政策检索 (+ 可选合议)」可服务真实财务场景。
- 所有外部系统以 **Mock Tools / SQLite Demo 库** 代替，便于明日演示与离线复现。
- 内置 **A/B 对照**（control vs treatment）与 **jsonl 运行日志**，便于向管理层展示「效率与可解释性」叙事。

### 2.2 非目标（M0）

- 不连接生产金蝶 / 汇联易 / 采购 API；**不**声称已自动完成会计过账或税务申报结论。
- 不替代财务最终审批与合规裁决；所有结论以 **引用证据 + 人工终审** 为准。

### 2.3 M1 试点（建议）

- 只读对接：采购开放清单、金蝶应付/凭证导出、汇联易报销行（API 或日文件）。
- 增加 **评估集**（50–200 条标注异常）与线上 **灰度队列**（人工一键采纳/驳回建议）。

## 3. 用户与场景

| 角色 | 诉求 |
|------|------|
| 财务运营 / 应付 | 快速处理三单匹配异常、减少 Excel 透视 |
| 费用会计 | 规则命中 + 政策引用 + 灰区合议 |
| 财务 BP / 管理层 | 毛利率等指标变动的可解释路径与行动建议 |

## 4. 产品功能（与 Demo 映射）

### 4.1 Demo1 — 跨系统「异常与对账工作台」

- **用户故事**：从待办场景（EXCxxx）进入，系统拉齐采购收货、金蝶发票行与相关报销侧样本，输出异常类型、建议动作、可转发协同话术。
- **已实现**：LangGraph 节点 `resolve → load_triad → classify → finalize`；工具 `fetch_procurement_snapshot` / `fetch_kingdee_payable_snapshot` / `fetch_huilianyi_expense_snapshot`；引用 `reconciliation_by_po` 白名单查询。
- **人工审核点**：付款释放、差异核销仍由财务确认。

### 4.2 Demo2 — 费控「合规预审」+ 可选 CrewAI 合议

- **用户故事**：录入报销行关键字段（金额、项目、关联 PO 等），系统给出规则命中、BM25 政策摘录；**风险分处于灰区**时触发 CrewAI「合议主席」角色（单 Agent 多视角提示，或安装可选 `crew` 额外依赖后调用真实 Crew）。
- **已实现**：LangGraph `rules → rag → (council?) → package`；`PolicyRetriever`（rank_bm25）；`run_expense_council` 与三条 Demo 共用 OpenAI 兼容客户端（`OPENAI_API_KEY` 或 `LLM_API_KEY`，可选 `OPENAI_BASE_URL`）；可选 extras：`[crew]`。
- **人工审核点**：高风险与税务相关始终人工终审。

### 4.3 Demo3 — 经营洞察「从指标到行动」

- **用户故事**：对比两个会计期间，拆解收入/成本变动，列出 Top 成本段并给出业务跟进动作；**一键看板**用于管理层首屏；**问答**可仅文字、仅看板或并联输出。
- **已实现**：
  - **周期报告（并列）**：白名单 SQL `pl_compare_months` / `top_cogs_by_cc_project`；LangGraph `snapshot → variance → drivers → finalize`（`insight.py`）。
  - **经营看板流水线**：LangGraph 节点 `route_plan → execute → build → review_gate → narrate → package`（`insight_dashboard.py`）。路由 **template** 走黄金模板（零 LLM）；**qa** 仅使用 `WidgetQueryRegistry` 允许的 `(widget_type, query)` 组合；执行层批量 `run_demo_sql` 并写入 **trace**（行数、摘要 digest）；制作层 **禁止 LLM**，确定性绑数；审核层规则校验（widget 上限、trace_ref、空组件拦截）+ 可选 LLM 内审（不出现新数字）；**blocked** 时 **一次修复**：剔除无数据/缺 trace 的组件后再审。
  - **问答融合**：`run_insight_qa(..., output_mode=text|dashboard|both)`；`both` 在文本解读之外附加同一规划下的 `DashboardBundle`，trace 与看板同源展示逻辑一致。
  - **可选视觉**：`pip install -e ".[viz]"`（Plotly）用于毛利瀑布单卡；未安装时回退 Streamlit 条形图。

## 5. 技术方案概述

- **编排**：LangGraph（每条 Demo 独立 StateGraph）。
- **工具与数据**：LangChain `@tool`；统一 Demo SQLite（`data/demo/finance_demo.sqlite3`，由 `fin_demo.data.seed` 生成）。
- **检索**：本地政策 Markdown + BM25（`data/policies/*.md`）。
- **合议（可选）**：CrewAI 通过可选依赖 `pip install -e ".[crew]"`；默认环境使用**结构化 fallback JSON**，演示不中断。
- **UI**：Streamlit 单页多 Tab；侧边栏 **A/B 模式** 切换。

### 5.1 架构示意（逻辑）

```text
Streamlit
  ├─ LangGraph /reconciliation
  ├─ LangGraph /expense  ─→ RAG ─→ (optional CrewAI)
  └─ LangGraph /insight（周期报告）
     LangGraph /insight_dashboard（看板：route→plan→exec→build→review→narrate）
     insight_qa ─→ SQL whitelist + 可选并联 insight_dashboard
         └─ LangChain Tools (mock procurement / kingdee / huilianyi)
```

## 6. 数据、安全与合规

- M0 数据为虚构；禁止在演示环境上传真实发票影像与个人隐私。
- 日志：本地 `ab/runs/runs.jsonl`（默认 gitignore）；不含密钥。
- 生产扩展需补齐：**脱敏、字段级权限、模型调用审计、追溯 ID**。

## 7. A/B 方案（用于争取资源）

| Demo | 对照组 A | 实验组 B | 建议指标 |
|------|-----------|-----------|-----------|
| Demo1 | 静态表合并展示 | LangGraph 工作流 + 叙事 | 完成任务步数↓、首屏定位时间↓ |
| Demo2 | 纯关键字/规则 | 规则 + RAG +（灰区）合议 | 灰区一次补件齐全率↑ |
| Demo3 | 固定汇总表导出 | 交互式假设树 + 证据 | 管理层问题闭环时间↓ |

**达标示例阈值（试点期可调整）**：相对对照组，处理时长降低 **≥30%**；严重漏判率 **不高于** 基线（由评估集衡量）。

## 8. 里程碑与资源

| 阶段 | 周期（建议） | 产出 | 依赖 |
|------|----------------|------|------|
| M0 | 已完成 | 本仓库 + Streamlit | 本地 Python 3.11+ |
| M1 PoC | 2–4 周 | 只读对接 1–2 系统 + 20 条真实脱敏样本 | 接口人、防火墙策略 |
| M2 扩大试点 | 6–8 周 | 评估集 + 线上队列 + 审计 | 主数据治理、标注工时 |

## 9. 风险与缓解

| 风险 | 缓解 |
|------|------|
| 大模型幻觉 | 强制引用工具/SQL/政策片段；未知项显式标「待核实」；看板叙事以 **kpi_summary 模板槽位** 为准，可选润色后做数字一致性扫描 |
| 合议耗时 | 默认跳过；`risk_score` 灰区才触发；`FINANCE_DEMO_SKIP_CREW=1` |
| 依赖冲突（CrewAI 重型依赖） | 默认不安装 CrewAI；可选 extras |

## 10. 验收标准（M0）

- `pip install -e .` 后，配置 API 则实验组默认走 **LLM 润色与合议**；无 Key 时可勾选侧栏「离线演示模式」或依赖规则模板降级。
- `streamlit run src/fin_demo/app/streamlit_app.py` 可演示三 Tab；A/B 产生 `ab/runs/runs.jsonl` 记录。
- PRD 与演示脚本可供产品直接使用。
