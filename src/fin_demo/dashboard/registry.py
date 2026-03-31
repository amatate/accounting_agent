"""Widget ↔ query registry and template plan (golden path, no LLM)."""

from __future__ import annotations

from typing import Any

from fin_demo.dashboard.types import DashboardPlan, PlanWidget, PlanSource, WidgetType
from fin_demo.tools.sql_readonly import QueryName

# widget_type -> allowed queries (first match in plan wins per widget)
WIDGET_QUERY_ALLOW: dict[str, tuple[QueryName, ...]] = {
    "kpi_strip": ("pl_compare_months",),
    "line_trend": ("pl_trend_multi_months",),
    "bar_top": ("top_cogs_by_cc_project",),
    "table": (
        "list_demo_exceptions",
        "pl_compare_months",
        "analytics_table",
        "reconciliation_by_po",
    ),
    "waterfall": ("pl_compare_months",),  # binding same trace as kpi; builder computes steps
}

MAX_WIDGETS = 6


def _wid(i: int, t: str) -> str:
    return f"w{i}_{t}"


def build_template_plan(period_a: str, period_b: str) -> DashboardPlan:
    """Golden template: KPI → 趋势 → Top 成本 → 瀑布(占位) → 异常表。"""
    pb = period_b
    widgets: list[PlanWidget] = [
        {
            "widget_id": _wid(0, "kpi"),
            "widget_type": "kpi_strip",
            "query": "pl_compare_months",
            "params": {},
            "title": "核心 KPI（对比所选期间）",
        },
        {
            "widget_id": _wid(1, "line"),
            "widget_type": "line_trend",
            "query": "pl_trend_multi_months",
            "params": {},
            "title": "损益关键科目多期趋势（集团汇总）",
        },
        {
            "widget_id": _wid(2, "bar"),
            "widget_type": "bar_top",
            "query": "top_cogs_by_cc_project",
            "params": {"period": pb},
            "title": f"主营业务成本 Top 段（{pb}，按项目/成本中心）",
        },
        {
            "widget_id": _wid(3, "wf"),
            "widget_type": "waterfall",
            "query": "pl_compare_months",
            "params": {},
            "title": "毛利瀑布（由损益汇总推算，仅展示结构）",
        },
        {
            "widget_id": _wid(4, "tbl"),
            "widget_type": "table",
            "query": "list_demo_exceptions",
            "params": {},
            "title": "演示异常场景清单",
        },
    ]
    return {
        "title": f"经营洞察看板 · {period_a} → {period_b}",
        "widgets": widgets[:MAX_WIDGETS],
        "plan_source": "constants",
    }


def build_minimal_plan(period_b: str) -> DashboardPlan:
    return {
        "title": "经营洞察看板（最小集）",
        "widgets": [
            {
                "widget_id": _wid(0, "kpi"),
                "widget_type": "kpi_strip",
                "query": "pl_compare_months",
                "params": {},
                "title": "核心 KPI",
            },
            {
                "widget_id": _wid(1, "bar"),
                "widget_type": "bar_top",
                "query": "top_cogs_by_cc_project",
                "params": {"period": period_b},
                "title": "成本 Top 段",
            },
        ],
        "plan_source": "minimal",
    }


def validate_plan_widgets(plan: DashboardPlan) -> list[str]:
    errors: list[str] = []
    widgets = plan.get("widgets") or []
    if len(widgets) > MAX_WIDGETS:
        errors.append(f"widget 数量超过上限 {MAX_WIDGETS}")
    for i, w in enumerate(widgets):
        wt = w.get("widget_type", "")
        q = w.get("query", "")
        if wt not in WIDGET_QUERY_ALLOW:
            errors.append(f"widget[{i}] 未知类型 {wt}")
            continue
        allowed = WIDGET_QUERY_ALLOW[wt]
        if q not in allowed:
            errors.append(f"widget[{i}] 类型 {wt} 不允许查询 {q}，允许: {allowed}")
    return errors


def plan_widgets_from_queries(
    pairs: list[tuple[QueryName, dict[str, Any]]],
    plan_source: PlanSource,
    title: str = "问答驱动看板",
) -> DashboardPlan:
    """Heuristic: map query list to a small widget set (<=6)."""
    pb = "2026-03"
    for q, p in pairs:
        if q == "top_cogs_by_cc_project":
            pb = str(p.get("period") or pb)
            break

    widgets: list[PlanWidget] = []
    had_kpi = False
    had_line = False
    had_bar = False
    had_wf = False
    idx = 0
    for qname, params in pairs:
        if idx >= MAX_WIDGETS:
            break
        params = dict(params)
        if qname == "pl_compare_months" and not had_kpi:
            wt: WidgetType = "kpi_strip"
            had_kpi = True
        elif qname == "pl_compare_months" and had_kpi and not had_wf:
            wt = "waterfall"
            had_wf = True
        elif qname == "pl_trend_multi_months" and not had_line:
            wt = "line_trend"
            had_line = True
        elif qname == "top_cogs_by_cc_project" and not had_bar:
            wt = "bar_top"
            had_bar = True
        else:
            wt = "table"
        widgets.append(
            {
                "widget_id": _wid(idx, wt),
                "widget_type": wt,
                "query": qname,
                "params": params,
                "title": f"{qname}",
            }
        )
        idx += 1

    if not widgets:
        return build_minimal_plan(pb)
    return {"title": title, "widgets": widgets, "plan_source": plan_source}
