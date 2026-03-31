"""各模块 LangGraph 工作流说明（展示用）。"""

WORKFLOW_BLOCKS: dict[str, str] = {
    "source": """**源数据**

- 数据文件：`data/demo/finance_demo.sqlite3`（启动时由 `seed` 保障存在）
- 下方表格为各表全量或预览，可与 Agent 引用字段对照。""",
    "recon": """**Demo1 · 跨系统对账（LangGraph）**

```
START
  → resolve_scenario   （从 demo_exceptions 定位 PO/报销单）
  → load_triad         （LangChain Tools：采购 / 金蝶 / 汇联易 Mock 快照）
  → classify           （规则分类异常类型 + 建议动作）
  → finalize           （可选 LLM：协同简报 Markdown）
→ END
```

- **工具**：`fetch_procurement_snapshot`、`fetch_kingdee_payable_snapshot`、`fetch_huilianyi_expense_snapshot`
- **白名单 SQL**：`reconciliation_by_po`、`list_demo_exceptions`""",
    "expense": """**Demo2 · 费控预审（LangGraph）**

```
START
  → ingest
  → rules              （硬规则 + 风险分）
  → rag                （BM25 政策片段）
  → [council]?         （灰区：CrewAI 或 fallback JSON）
  → package            （可选 LLM：补件清单与话术）
→ END
```

- **检索**：`data/policies/*.md`
- **合议**：可选依赖 `pip install -e ".[crew]"`""",
    "insight": """**Demo3 · 经营洞察（LangGraph）**

```
START
  → snapshot           （pl_compare_months）
  → variance           （收入/成本/毛利率变动）
  → drivers            （top_cogs_by_cc_project）
  → finalize           （可选 LLM：管理层叙事）
→ END
```

**数据问答（追加）**

```
用户问题
  → plan               （LLM 选白名单查询 或 启发式）
  → execute            （run_demo_sql，含 analytics_table）
  → answer             （可选 LLM：仅基于查询结果回答）
```
""",
}


def workflow_markdown(module_key: str) -> str:
    return WORKFLOW_BLOCKS.get(module_key, "")
