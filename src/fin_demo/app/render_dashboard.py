"""Streamlit 渲染 DashboardBundle：指标、图表、溯源与可选 Plotly 瀑布图。"""

from __future__ import annotations

import json
from typing import Any

import pandas as pd
import streamlit as st

from fin_demo.dashboard.types import BuiltWidget, DashboardBundle, TraceEntry


def _bundle_json_serializable(bundle: DashboardBundle) -> dict[str, Any]:
    return json.loads(json.dumps(bundle, default=str))


def render_dashboard_bundle(bundle: DashboardBundle) -> None:
    """渲染看板：审核状态、摘要、组件、trace、下载。"""
    spec = bundle.get("spec") or {}
    review = bundle.get("review") or {}
    trace = bundle.get("trace") or []
    warnings = bundle.get("build_warnings") or []

    status = review.get("status", "pass")
    if status == "blocked":
        st.error(
            "审核未通过："
            + "；".join(review.get("rule_messages") or ["见下方 trace"])
        )
    elif status == "pass_with_warnings":
        st.warning("审核通过（有提示）：" + "；".join(review.get("rule_messages") or []))
    else:
        st.success("审核：通过")

    if warnings:
        with st.expander("构建警告", expanded=False):
            for w in warnings:
                st.caption(w)

    st.markdown(bundle.get("narrative_md") or "")

    if review.get("llm_audit_md"):
        st.markdown("**内审提示（可选 LLM）**")
        st.markdown(review["llm_audit_md"])

    widgets = spec.get("widgets") or []
    for w in widgets:
        _render_widget(w)

    st.markdown("---")
    st.subheader("数据溯源（trace）")
    _render_trace(trace)

    raw = json.dumps(_bundle_json_serializable(bundle), ensure_ascii=False, indent=2)
    st.download_button(
        "下载看板 bundle JSON",
        data=raw,
        file_name="insight_dashboard_bundle.json",
        mime="application/json",
    )


def _render_widget(w: BuiltWidget) -> None:
    wt = w.get("widget_type", "")
    title = w.get("title") or wt
    tr = w.get("trace_ref")
    cap = f"溯源 trace #{tr}" if tr is not None else "溯源：—"
    st.markdown(f"#### {title}")
    st.caption(cap)

    if wt == "kpi_strip":
        kpis = w.get("kpis") or []
        cols = st.columns(min(len(kpis), 4) or 1)
        for i, k in enumerate(kpis):
            with cols[i % len(cols)]:
                delta = k.get("delta_pct") or k.get("delta")
                st.metric(
                    k.get("label", ""),
                    k.get("value", ""),
                    delta=delta,
                    help=k.get("help"),
                )
        st.markdown("")

    elif wt == "line_trend":
        chart = w.get("chart_data") or []
        if not chart:
            st.info("暂无趋势数据")
            return
        df = pd.DataFrame(chart)
        if "period" in df.columns:
            df = df.set_index("period")
        st.line_chart(df, height=280)

    elif wt == "bar_top":
        chart = w.get("chart_data") or []
        if not chart:
            st.info("暂无柱状数据")
            return
        bx, by = w.get("bar_x", "segment"), w.get("bar_y", "cogs")
        df = pd.DataFrame(chart)
        if bx in df.columns and by in df.columns:
            st.bar_chart(df.set_index(bx)[by], height=260)
        else:
            st.bar_chart(df, height=260)

    elif wt == "table":
        rows = w.get("table_rows") or []
        if not rows:
            st.info("暂无表格数据")
            return
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    elif wt == "waterfall":
        steps = w.get("waterfall_steps") or []
        _render_waterfall(steps, title)


def _render_waterfall(steps: list[dict[str, Any]], title: str) -> None:
    if not steps:
        st.info("暂无瀑布图数据")
        return
    try:
        import plotly.graph_objects as go  # type: ignore[import-not-found]
    except ImportError:
        df = pd.DataFrame(
            [{"环节": s.get("name"), "金额": float(s.get("value") or 0)} for s in steps]
        )
        st.caption("未安装 plotly，已回退为条形图（`pip install plotly` 或 `pip install -e \".[viz]\"`）")
        st.bar_chart(df.set_index("环节")["金额"], height=260)
        return

    xs = [str(s.get("name", "")) for s in steps]
    ys = [float(s.get("value") or 0) for s in steps]
    measures = [str(s.get("measure", "relative")) for s in steps]
    fig = go.Figure(
        go.Waterfall(
            name=title,
            orientation="v",
            measure=measures,
            x=xs,
            y=ys,
            connector={"line": {"color": "rgb(160, 160, 160)"}},
        )
    )
    fig.update_layout(title=title, height=360, margin=dict(l=20, r=20, t=50, b=80))
    st.plotly_chart(fig, use_container_width=True)


def _render_trace(trace: list[TraceEntry]) -> None:
    with st.expander("SQL 执行 trace（可审计）", expanded=False):
        for t in trace:
            tid = t.get("trace_id")
            st.markdown(
                f"**#{tid}** `{t.get('query')}` · params `{t.get('params')}` · "
                f"{t.get('row_count', 0)} 行 · digest `{t.get('rows_digest','')}`"
            )
            prev = t.get("rows_preview") or []
            if prev:
                st.dataframe(
                    pd.DataFrame(prev),
                    use_container_width=True,
                    hide_index=True,
                )
