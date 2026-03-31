"""Template-first narrative from kpi_summary (optional LLM polish)."""

from __future__ import annotations

import re

from fin_demo.dashboard.types import DashboardSpec
from fin_demo.llm import get_chat_model


def build_narrative(spec: DashboardSpec, demo_mode: bool) -> str:
    ks = spec.get("kpi_summary") or {}
    pa, pb = ks.get("period_a", ""), ks.get("period_b", "")
    rdp = ks.get("rev_delta_pct")
    cdp = ks.get("cogs_delta_pct")
    mdpp = ks.get("margin_delta_pp")
    lines = [
        "## 管理层摘要（自动生成）",
        f"- **对比区间**：{pa} → {pb}",
        f"- **收入同比期变动（示意）**：{rdp:.2f}%" if isinstance(rdp, (int, float)) else "",
        f"- **成本同比期变动（示意）**：{cdp:.2f}%" if isinstance(cdp, (int, float)) else "",
        f"- **毛利率变动（百分点）**：{mdpp:+.2f} pp" if isinstance(mdpp, (int, float)) else "",
        "",
        "详细数字见上方 KPI 与图表，口径为 Demo 库集团汇总行（ALL/ALL）。",
    ]
    base = "\n".join(x for x in lines if x)

    if demo_mode:
        return base
    chat = get_chat_model()
    if not chat:
        return base
    from langchain_core.messages import HumanMessage, SystemMessage

    msg = chat.invoke(
        [
            SystemMessage(
                content="将用户给出的要点改写为更顺畅的 3～4 条中文 bullet，不得新增数字，不得删减已有数字。"
            ),
            HumanMessage(content=base),
        ]
    )
    polished = str(msg.content).strip()
    nums_new = set(re.findall(r"-?\d+\.?\d+", polished))
    nums_old = set(re.findall(r"-?\d+\.?\d+", base))
    if nums_new - nums_old:
        return base
    return polished
