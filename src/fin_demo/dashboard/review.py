"""Rule-based + optional LLM audit (no new numbers in LLM output)."""

from __future__ import annotations

import re
from typing import Any

from fin_demo.dashboard.types import (
    DashboardSpec,
    ReviewResult,
    ReviewStatus,
    TraceEntry,
)
from fin_demo.llm import get_chat_model

MAX_WIDGETS = 6


def rule_review(spec: DashboardSpec, trace: list[TraceEntry]) -> ReviewResult:
    msgs: list[str] = []
    widgets = spec.get("widgets") or []
    if len(widgets) > MAX_WIDGETS:
        msgs.append(f"widget 数 {len(widgets)} 超过上限 {MAX_WIDGETS}")
    if not widgets:
        return {
            "status": "blocked",
            "rule_messages": ["无任何可展示组件"],
            "llm_audit_md": None,
            "llm_audit_skipped": True,
        }
    if not trace:
        msgs.append("trace 为空")
    for bw in widgets:
        if bw.get("trace_ref") is None:
            msgs.append(f"组件缺少 trace_ref: {bw.get('title')}")
    # KPI 应有 trace
    status: ReviewStatus = "pass"
    if msgs:
        status = "pass_with_warnings"
    if not widgets:
        status = "blocked"
    return {
        "status": status,
        "rule_messages": msgs,
        "llm_audit_md": None,
        "llm_audit_skipped": True,
    }


def _allowed_digits_from_trace(trace: list[TraceEntry]) -> set[str]:
    """Rough set of numeric substrings from trace preview for post-check."""
    found: set[str] = set()
    for t in trace:
        for row in t.get("rows_preview") or []:
            for v in row.values():
                s = str(v)
                for m in re.findall(r"-?\d+\.?\d*", s):
                    if len(m) > 4:
                        found.add(m)
    return found


def llm_audit(
    spec: DashboardSpec,
    trace: list[TraceEntry],
    demo_mode: bool,
) -> tuple[str | None, bool]:
    if demo_mode:
        return None, True
    chat = get_chat_model()
    if not chat:
        return None, True
    from langchain_core.messages import HumanMessage, SystemMessage

    import json

    payload = json.dumps(
        {"kpi_summary": spec.get("kpi_summary"), "widget_titles": [w.get("title") for w in spec.get("widgets") or []]},
        ensure_ascii=False,
        indent=2,
    )[:6000]
    msg = chat.invoke(
        [
            SystemMessage(
                content="你是财务内审助理。仅根据给定摘要写 3 条以内的风险提示与口径说明，"
                "不得出现摘要中未给出的新数字。不要 Markdown 标题，用短句列表。"
            ),
            HumanMessage(content=payload),
        ]
    )
    text = str(msg.content).strip()
    allowed = _allowed_digits_from_trace(trace)
    # 若出现长数字串且不在 allowed 近似集，弱化输出
    suspicious = re.findall(r"\d[\d,\.]{5,}", text)
    for s in suspicious:
        norm = s.replace(",", "").split(".")[0]
        if not any(norm[:6] in a or a[:6] in norm for a in allowed):
            return text + "\n\n（系统提示：已生成审核意见，请人工核对是否与 trace 一致）", False
    return text, False


def run_full_review(
    spec: DashboardSpec,
    trace: list[TraceEntry],
    demo_mode: bool,
) -> ReviewResult:
    base = rule_review(spec, trace)
    if base["status"] == "blocked":
        return base
    llm_text, skipped = llm_audit(spec, trace, demo_mode)
    status = base["status"]
    messages = list(base.get("rule_messages") or [])
    if llm_text:
        if status == "pass" and "系统提示" in llm_text:
            status = "pass_with_warnings"
    return {
        "status": status,
        "rule_messages": messages,
        "llm_audit_md": llm_text,
        "llm_audit_skipped": skipped and llm_text is None,
    }


def repair_strip_invalid_widgets(spec: DashboardSpec) -> DashboardSpec:
    """Remove widgets without trace_ref or empty chart/table."""
    keep: list[Any] = []
    for w in spec.get("widgets") or []:
        if w.get("trace_ref") is None:
            continue
        wt = w.get("widget_type")
        if wt == "line_trend" and not w.get("chart_data"):
            continue
        if wt == "bar_top" and not w.get("chart_data"):
            continue
        if wt == "table" and not w.get("table_rows"):
            continue
        keep.append(w)
    new_spec = dict(spec)
    new_spec["widgets"] = keep
    return new_spec  # type: ignore[return-value]
