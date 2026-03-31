"""Demo2: expense compliance pre-check + RAG + optional CrewAI council."""

from __future__ import annotations

import json
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from fin_demo.crew.expense_council import run_expense_council
from fin_demo.llm import get_chat_model
from fin_demo.rag.policy_retrieval import PolicyRetriever


class ExpenseState(TypedDict, total=False):
    claim_id: str
    category: str
    amount: float
    project_code: str
    matched_po: str
    matched_line: str
    receipt_ok: int
    rule_violations: list[str]
    policy_hits: list[dict]
    risk_score: int
    council_output_json: str
    final_markdown: str
    demo_mode: bool
    skip_crew: bool


def _ingest(state: ExpenseState) -> dict:
    return {}


def _rules(state: ExpenseState) -> dict:
    violations: list[str] = []
    cat = state.get("category", "") or ""
    if state.get("amount", 0) > 800 and ("差旅" in cat or cat.strip() == "差旅"):
        violations.append("差旅单笔超过 800 元需部门负责人加批（EXP-001）")
    if not state.get("receipt_ok", 0):
        violations.append("缺少或少于规定附件（EXP-001）")
    if state.get("project_code") == "PRJ-UNKNOWN":
        violations.append("项目代码为待映射项，违反 PRC-010 主数据要求")
    if (
        state.get("matched_po")
        and state.get("project_code") == "PRJ-UNKNOWN"
    ):
        violations.append("已关联 PO 但项目仍为 PRJ-UNKNOWN，命中 PRC-011 灰区")
    risk = 15
    if violations:
        risk += 25
    if state.get("project_code") == "PRJ-UNKNOWN" and state.get("matched_po"):
        risk += 20
    if state.get("amount", 0) > 800:
        risk += 10
    risk = min(100, risk)
    return {"rule_violations": violations, "risk_score": risk}


def _rag(state: ExpenseState) -> dict:
    retriever = PolicyRetriever()
    q = " ".join(
        [
            state.get("category", ""),
            state.get("project_code", ""),
            str(state.get("amount", "")),
            "报销 采购 PO 项目",
        ]
    )
    hits = retriever.retrieve(q, k=3)
    return {"policy_hits": hits}


def _route_after_rag(state: ExpenseState) -> Literal["council", "package"]:
    if state.get("demo_mode") or state.get("skip_crew"):
        return "package"
    r = int(state.get("risk_score", 0))
    if 40 <= r <= 75:
        return "council"
    return "package"


def _council(state: ExpenseState) -> dict:
    payload = {
        "claim_id": state.get("claim_id"),
        "category": state.get("category"),
        "amount": state.get("amount"),
        "project_code": state.get("project_code"),
        "matched_po": state.get("matched_po"),
        "rule_violations": state.get("rule_violations", []),
        "policy_hits": state.get("policy_hits", []),
    }
    out = run_expense_council(payload)
    return {"council_output_json": out}


def _package(state: ExpenseState) -> dict:
    council = {}
    if state.get("council_output_json"):
        try:
            council = json.loads(state["council_output_json"])
        except json.JSONDecodeError:
            council = {"parse_error": state["council_output_json"][:500]}
    violations = state.get("rule_violations", []) or []
    viol_lines = [f"- {v}" for v in violations] if violations else ["- （无）"]
    base = "\n".join(
        [
            f"## 费控预审（{state.get('claim_id')}）",
            f"- **风险分**: {state.get('risk_score')}（0–100，演示用启发式）",
            "",
            "### 规则命中",
            *viol_lines,
            "",
            "### 政策检索引用",
            json.dumps(state.get("policy_hits", []), ensure_ascii=False, indent=2)[:2500],
            "",
            "### 合议输出（如启用）",
            json.dumps(council, ensure_ascii=False, indent=2)[:2500],
        ]
    )
    if state.get("demo_mode"):
        return {"final_markdown": base}
    chat = get_chat_model()
    if not chat:
        return {"final_markdown": base}
    from langchain_core.messages import HumanMessage, SystemMessage

    msg = chat.invoke(
        [
            SystemMessage(
                content="你是费用会计。基于规则与引用政策生成「补件清单」与「协同话术」，不要编造条款编号以外的内容。"
            ),
            HumanMessage(content=base),
        ]
    )
    return {"final_markdown": str(msg.content)}


def _build_graph():
    g = StateGraph(ExpenseState)
    g.add_node("ingest", _ingest)
    g.add_node("rules", _rules)
    g.add_node("rag", _rag)
    g.add_node("council", _council)
    g.add_node("package", _package)
    g.add_edge(START, "ingest")
    g.add_edge("ingest", "rules")
    g.add_edge("rules", "rag")
    g.add_conditional_edges("rag", _route_after_rag, {"council": "council", "package": "package"})
    g.add_edge("council", "package")
    g.add_edge("package", END)
    return g.compile()


_APP = None


def run_expense_graph(
    claim_id: str = "CLM-202603-HY-003312",
    category: str = "差旅费-住宿",
    amount: float = 2860.0,
    project_code: str = "PRJ-UNKNOWN",
    matched_po: str = "PO-1001",
    matched_line: str = "L1",
    receipt_ok: int = 1,
    demo_mode: bool = False,
    skip_crew: bool = False,
) -> ExpenseState:
    global _APP
    if _APP is None:
        _APP = _build_graph()
    return _APP.invoke(
        {
            "claim_id": claim_id,
            "category": category,
            "amount": amount,
            "project_code": project_code,
            "matched_po": matched_po,
            "matched_line": matched_line,
            "receipt_ok": receipt_ok,
            "demo_mode": demo_mode,
            "skip_crew": skip_crew,
        }
    )
