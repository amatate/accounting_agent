"""Demo1: cross-system exception / tri-match workbench."""

from __future__ import annotations

import json
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from fin_demo.llm import get_chat_model
from fin_demo.tools.mock_connectors import (
    fetch_huilianyi_expense_snapshot,
    fetch_kingdee_payable_snapshot,
    fetch_procurement_snapshot,
)
from fin_demo.tools.sql_readonly import run_demo_sql


def _tool_payload(result: object) -> dict:
    if isinstance(result, str):
        return json.loads(result)
    if isinstance(result, dict):
        return result
    return json.loads(str(result))


class ReconState(TypedDict, total=False):
    scenario_id: str
    po_id: str
    claim_id: str
    exception_title: str
    ground_truth_summary: str
    triad_json: str
    exception_type: str
    actions: list[str]
    citations: list[dict]
    report_markdown: str
    demo_mode: bool


def _resolve_scenario(state: ReconState) -> dict:
    sid = state.get("scenario_id", "EXC001")
    rows = run_demo_sql("list_demo_exceptions", {})
    row = next((r for r in rows if r["scenario_id"] == sid), rows[0] if rows else {})
    return {
        "scenario_id": row.get("scenario_id", sid),
        "po_id": (row.get("related_po") or "").strip(),
        "claim_id": (row.get("related_claim") or "").strip(),
        "exception_title": row.get("title") or "",
        "ground_truth_summary": row.get("ground_truth_summary") or "",
    }


def _load_triad(state: ReconState) -> dict:
    po_id = state.get("po_id", "")
    pro = _tool_payload(fetch_procurement_snapshot.invoke({"po_id": po_id}))
    ap = _tool_payload(fetch_kingdee_payable_snapshot.invoke({"po_id": po_id}))
    cid = (state.get("claim_id") or "").strip()
    exp_raw = fetch_huilianyi_expense_snapshot.invoke({"claim_id": cid or ""})
    exp = _tool_payload(exp_raw)
    triad = {"procurement": pro, "kingdee": ap, "huilianyi_sample": exp}
    recon_rows = (
        run_demo_sql("reconciliation_by_po", {"po_id": po_id}) if po_id else []
    )
    citations = [
        {"table": "reconciliation_by_po", "rows": recon_rows},
        {"table": "procurement_po_line", "note": "见 procurement.po_lines"},
    ]
    return {"triad_json": json.dumps(triad, ensure_ascii=False, indent=2), "citations": citations}


def _classify(state: ReconState) -> dict:
    sid = state.get("scenario_id", "")
    po_id = state.get("po_id", "")
    triad = json.loads(state.get("triad_json", "{}"))
    actions: list[str] = []
    exc_type = "unknown"

    if sid == "EXC001":
        exc_type = "qty_mismatch_grn_vs_invoice"
        actions = [
            "联系供应商核对开票数量与最终结算依据",
            "在金蝶暂挂差异行并冻结付款直至匹配完成",
            "采购在自研系统中补充短收/退货说明附件",
        ]
    elif sid == "EXC002":
        exc_type = "project_mapping_mismatch_expense_vs_po"
        actions = [
            "主数据团队核对 PRJ-UNKNOWN 与 PRJ-2026-SD01（PO 侧项目）映射",
            "要求业务在汇联易更正项目代码后重新提单",
            "财务复核关联 PO 的成本归集科目",
        ]
    elif sid == "EXC003":
        exc_type = "analytics_gross_margin_driver"
        actions = [
            "本场景主结论在「经营分析」Demo 中展开（毛利率驱动）",
            "此处可继续做跨系统引用校验，但无单一 PO 闭环",
        ]
    else:
        rows = triad.get("kingdee", {}).get("ap_lines", [])
        if rows:
            exc_type = "generic_ap_exception" if any(
                r.get("match_status") == "exception" for r in rows
            ) else "matched"
        actions = ["按金蝶匹配状态执行：exception 进入异常清单由采购与应付协同处理"]

    if not po_id:
        exc_type = "missing_po"
        actions = ["补齐 PO 引用以便三单匹配"]

    return {"exception_type": exc_type, "actions": actions}


def _finalize_report(state: ReconState) -> dict:
    base = "\n".join(
        [
            f"## 异常结论（{state.get('scenario_id')}）",
            f"- **标题**: {state.get('exception_title') or '—'}",
            f"- **类型**: {state.get('exception_type')}",
            f"- **关联 PO**: {state.get('po_id') or '—'}",
            f"- **关联报销单**: {state.get('claim_id') or '—'}",
            f"- **标准答案摘要（演示对照）**: {state.get('ground_truth_summary') or '—'}",
            "",
            "### 建议动作",
            *[f"- {a}" for a in state.get("actions", [])],
            "",
            "### 引用",
            json.dumps(state.get("citations", []), ensure_ascii=False, indent=2)[:2000],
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
                content="你是企业财务协同助手。基于给定结构化结论写出简洁中文简报，保留要点，不编造数字。"
            ),
            HumanMessage(
                content=base + "\n\n输出 Markdown，可加简短「协同话术」段落。"
            ),
        ]
    )
    text = getattr(msg, "content", str(msg))
    return {"report_markdown": str(text)}


def _build_graph():
    g = StateGraph(ReconState)
    g.add_node("resolve_scenario", _resolve_scenario)
    g.add_node("load_triad", _load_triad)
    g.add_node("classify", _classify)
    g.add_node("finalize", _finalize_report)
    g.add_edge(START, "resolve_scenario")
    g.add_edge("resolve_scenario", "load_triad")
    g.add_edge("load_triad", "classify")
    g.add_edge("classify", "finalize")
    g.add_edge("finalize", END)
    return g.compile()


_APP = None


def run_reconciliation_graph(
    scenario_id: str = "EXC001",
    demo_mode: bool = False,
) -> ReconState:
    global _APP
    if _APP is None:
        _APP = _build_graph()
    result: ReconState = _APP.invoke(
        {"scenario_id": scenario_id, "demo_mode": demo_mode}
    )
    return result
