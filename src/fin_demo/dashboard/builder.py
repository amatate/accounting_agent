"""Deterministic: trace rows → DashboardSpec (no LLM)."""

from __future__ import annotations

from typing import Any

from fin_demo.dashboard.executor import rows_for_trace
from fin_demo.dashboard.types import (
    BuiltWidget,
    DashboardPlan,
    DashboardSpec,
    KPIItem,
    TraceEntry,
)


def _net_pl(rows: list[dict[str, Any]], account_code: str, period: str) -> float:
    vals = [
        float(r["amount"])
        for r in rows
        if r.get("account_code") == account_code and r.get("period") == period
    ]
    return float(sum(vals)) if vals else 0.0


def _build_kpi_strip(
    rows: list[dict[str, Any]],
    trace_ref: int,
    period_a: str,
    period_b: str,
) -> BuiltWidget:
    rev_a, rev_b = _net_pl(rows, "6001", period_a), _net_pl(rows, "6001", period_b)
    cogs_a, cogs_b = _net_pl(rows, "6401", period_a), _net_pl(rows, "6401", period_b)
    ar, br = abs(rev_a) if rev_a else 0.0, abs(rev_b) if rev_b else 0.0
    margin_a = (ar - cogs_a) / ar if ar else 0.0
    margin_b = (br - cogs_b) / br if br else 0.0
    d_rev = br - ar
    d_cogs = cogs_b - cogs_a
    d_mar_pp = (margin_b - margin_a) * 100

    def pct(cur: float, prev: float) -> str | None:
        if prev == 0:
            return None
        return f"{(cur - prev) / abs(prev) * 100:.2f}%"

    kpis: list[KPIItem] = [
        {
            "label": "营业收入（期间 B）",
            "value": f"{br:,.0f}",
            "delta": f"{d_rev:+,.0f}",
            "delta_pct": pct(br, ar),
            "trace_ref": trace_ref,
            "help": "科目 6001，集团汇总",
        },
        {
            "label": "营业成本（期间 B）",
            "value": f"{cogs_b:,.0f}",
            "delta": f"{d_cogs:+,.0f}",
            "delta_pct": pct(cogs_b, cogs_a),
            "trace_ref": trace_ref,
            "help": "科目 6401，集团汇总",
        },
        {
            "label": "毛利率（近似）",
            "value": f"{margin_b * 100:.2f}%",
            "delta": f"{d_mar_pp:+.2f} pp",
            "delta_pct": None,
            "trace_ref": trace_ref,
            "help": "(收入-成本)/收入",
        },
    ]
    return {
        "widget_type": "kpi_strip",
        "title": "核心 KPI",
        "trace_ref": trace_ref,
        "kpis": kpis,
    }


def _build_line_trend(rows: list[dict[str, Any]], trace_ref: int, title: str) -> BuiltWidget:
    # long → chart_data list {period, account_code, account_name, amount}
    # Streamlit line_chart: prefer wide on period, each account_name as column
    by_p: dict[str, dict[str, float]] = {}
    accounts: set[str] = set()
    for r in rows:
        p = str(r.get("period", ""))
        name = str(r.get("account_name") or r.get("account_code", ""))
        accounts.add(name)
        amt = float(r.get("amount") or 0)
        # 注意：不能把 setdefault 与 RHS 并写在一行——CPython 会先算 RHS，此时 p 桶尚未创建会 KeyError
        bucket = by_p.setdefault(p, {})
        bucket[name] = bucket.get(name, 0.0) + amt
    periods = sorted(by_p.keys())
    chart: list[dict[str, Any]] = []
    for p in periods:
        row: dict[str, Any] = {"period": p}
        for a in sorted(accounts):
            row[a] = by_p[p].get(a, 0.0)
        chart.append(row)
    return {
        "widget_type": "line_trend",
        "title": title,
        "trace_ref": trace_ref,
        "chart_data": chart,
    }


def _build_bar_top(rows: list[dict[str, Any]], trace_ref: int, title: str) -> BuiltWidget:
    chart: list[dict[str, Any]] = []
    for r in rows:
        cc = r.get("cost_center", "")
        pj = r.get("project_code", "")
        chart.append(
            {
                "segment": f"{cc}/{pj}",
                "cogs": float(r.get("cogs") or 0),
            }
        )
    return {
        "widget_type": "bar_top",
        "title": title,
        "trace_ref": trace_ref,
        "chart_data": chart,
        "bar_x": "segment",
        "bar_y": "cogs",
    }


def _build_table(rows: list[dict[str, Any]], trace_ref: int, title: str) -> BuiltWidget:
    return {
        "widget_type": "table",
        "title": title,
        "trace_ref": trace_ref,
        "table_rows": rows[:200],
    }


def _build_waterfall(
    rows: list[dict[str, Any]], trace_ref: int, period_b: str
) -> BuiltWidget:
    br = abs(_net_pl(rows, "6001", period_b))
    cogs_b = _net_pl(rows, "6401", period_b)
    gross = br - cogs_b
    steps = [
        {"name": "营业收入", "value": br, "measure": "relative"},
        {"name": "营业成本", "value": -cogs_b, "measure": "relative"},
        {"name": "毛利（推算）", "value": gross, "measure": "total"},
    ]
    return {
        "widget_type": "waterfall",
        "title": "毛利结构（期间 B）",
        "trace_ref": trace_ref,
        "waterfall_steps": steps,
    }


def build_spec(
    plan: DashboardPlan,
    trace: list[TraceEntry],
    widget_trace_idx: list[int],
    period_a: str,
    period_b: str,
) -> tuple[DashboardSpec, list[str]]:
    warnings: list[str] = []
    built: list[BuiltWidget] = []
    kpi_summary: dict[str, Any] = {}

    widgets = plan.get("widgets") or []
    for i, w in enumerate(widgets):
        if i >= len(widget_trace_idx):
            warnings.append(f"widget[{i}] 缺少 trace 映射")
            continue
        tid = widget_trace_idx[i]
        rows = rows_for_trace(trace, tid)
        wt = w.get("widget_type", "")
        title = w.get("title") or wt

        if not rows and wt != "kpi_strip":
            warnings.append(f"{title}: 无数据，跳过渲染")
            continue

        try:
            if wt == "kpi_strip":
                bw = _build_kpi_strip(rows, tid, period_a, period_b)
                built.append(bw)
                rev_a = abs(_net_pl(rows, "6001", period_a))
                rev_b = abs(_net_pl(rows, "6001", period_b))
                cogs_a = _net_pl(rows, "6401", period_a)
                cogs_b = _net_pl(rows, "6401", period_b)
                ma = (rev_a - cogs_a) / rev_a if rev_a else 0
                mb = (rev_b - cogs_b) / rev_b if rev_b else 0
                kpi_summary = {
                    "period_a": period_a,
                    "period_b": period_b,
                    "revenue_a": rev_a,
                    "revenue_b": rev_b,
                    "cogs_a": cogs_a,
                    "cogs_b": cogs_b,
                    "margin_a": ma,
                    "margin_b": mb,
                    "rev_delta_pct": ((rev_b - rev_a) / rev_a * 100) if rev_a else 0,
                    "cogs_delta_pct": ((cogs_b - cogs_a) / cogs_a * 100) if cogs_a else 0,
                    "margin_delta_pp": (mb - ma) * 100,
                }
            elif wt == "line_trend":
                built.append(_build_line_trend(rows, tid, title))
            elif wt == "bar_top":
                built.append(_build_bar_top(rows, tid, title))
            elif wt == "table":
                built.append(_build_table(rows, tid, title))
            elif wt == "waterfall":
                built.append(_build_waterfall(rows, tid, period_b))
            else:
                warnings.append(f"未知 widget 类型 {wt}")
        except Exception as e:  # noqa: BLE001
            warnings.append(f"{title}: 构建失败 {e}")

    spec: DashboardSpec = {
        "title": plan.get("title") or "经营洞察看板",
        "period_a": period_a,
        "period_b": period_b,
        "widgets": built,
        "kpi_summary": kpi_summary,
    }
    return spec, warnings
