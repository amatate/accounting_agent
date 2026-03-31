"""Demo3: management insight KPI drill-down."""

from __future__ import annotations

import json
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from fin_demo.llm import get_chat_model
from fin_demo.tools.sql_readonly import run_demo_sql


class InsightState(TypedDict, total=False):
    period_a: str
    period_b: str
    pl_summary: list[dict[str, Any]]
    revenue_delta: float
    cogs_delta: float
    margin_a: float
    margin_b: float
    evidence: list[dict[str, Any]]
    hypotheses: list[str]
    actions: list[str]
    report_markdown: str
    demo_mode: bool


def _snapshot(state: InsightState) -> dict:
    rows = run_demo_sql("pl_compare_months", {})
    return {"pl_summary": rows}


def _variance(state: InsightState) -> dict:
    a, b = state.get("period_a", "2026-02"), state.get("period_b", "2026-03")
    rows = state.get("pl_summary", [])
    def net(code: str, period: str) -> float:
        vals = [r["amount"] for r in rows if r["account_code"] == code and r["period"] == period]
        return float(sum(vals)) if vals else 0.0

    rev_a, rev_b = net("6001", a), net("6001", b)
    cogs_a, cogs_b = net("6401", a), net("6401", b)
    margin_a = (abs(rev_a) - cogs_a) / abs(rev_a) if rev_a else 0.0
    margin_b = (abs(rev_b) - cogs_b) / abs(rev_b) if rev_b else 0.0
    return {
        "revenue_delta": round(rev_b - rev_a, 2),
        "cogs_delta": round(cogs_b - cogs_a, 2),
        "margin_a": round(margin_a, 4),
        "margin_b": round(margin_b, 4),
    }


def _drivers(state: InsightState) -> dict:
    period_b = state.get("period_b", "2026-03")
    top = run_demo_sql("top_cogs_by_cc_project", {"period": period_b})
    hyps = []
    if state.get("cogs_delta", 0) > 0:
        hyps.append("主营业务成本上升压低毛利率，需要定位项目/成本中心贡献")
    if top:
        hyps.append(
            f"本期 Top COGS 段: {top[0].get('cost_center')}/{top[0].get('project_code')} "
            f"金额 {top[0].get('cogs')}"
        )
    actions = [
        "与采购核对 PRJ-2026-SD01 相关单价/收货是否异常",
        "让业务在经营会中解释对应项目成本偏差",
        "滚动预测中单独跟踪该类项目毛利",
    ]
    evidence = [{"top_cogs_slice": top, "period": period_b}]
    return {"hypotheses": hyps, "actions": actions, "evidence": evidence}


def _finalize(state: InsightState) -> dict:
    base = "\n".join(
        [
            f"## 经营洞察（{state.get('period_a')} → {state.get('period_b')}）",
            f"- **收入变化**: {state.get('revenue_delta')}",
            f"- **成本变化**: {state.get('cogs_delta')}",
            f"- **毛利率（近似）**: {state.get('margin_a')} → {state.get('margin_b')}",
            "",
            "### 假设与证据",
            *[f"- {h}" for h in state.get("hypotheses", [])],
            "",
            json.dumps(state.get("evidence", []), ensure_ascii=False, indent=2)[:2000],
            "",
            "### 建议动作",
            *[f"- {x}" for x in state.get("actions", [])],
        ]
    )
    if state.get("demo_mode"):
        return {"report_markdown": base}
    chat = get_chat_model()
    if not chat:
        return {"report_markdown": base}
    from langchain_core.messages import HumanMessage, SystemMessage

    msg = chat.invoke(
        [
            SystemMessage(
                content="你是财务BP助手。基于给定数据写简短管理层可读结论，不得编造未提供数字。"
            ),
            HumanMessage(content=base),
        ]
    )
    return {"report_markdown": str(msg.content)}


def _build_graph():
    g = StateGraph(InsightState)
    g.add_node("snapshot", _snapshot)
    g.add_node("variance", _variance)
    g.add_node("drivers", _drivers)
    g.add_node("finalize", _finalize)
    g.add_edge(START, "snapshot")
    g.add_edge("snapshot", "variance")
    g.add_edge("variance", "drivers")
    g.add_edge("drivers", "finalize")
    g.add_edge("finalize", END)
    return g.compile()


_APP = None


def run_insight_graph(
    period_a: str = "2026-02",
    period_b: str = "2026-03",
    demo_mode: bool = False,
) -> InsightState:
    global _APP
    if _APP is None:
        _APP = _build_graph()
    return _APP.invoke(
        {"period_a": period_a, "period_b": period_b, "demo_mode": demo_mode}
    )
