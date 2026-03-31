"""经营洞察：自然语言提问 → 白名单 SQL 规划 → 结果解读（可选 LLM）；可并联看板。"""

from __future__ import annotations

import json
import re
from typing import Any, Literal, cast

from fin_demo.dashboard.types import PlanSource
from fin_demo.llm import get_chat_model
from fin_demo.tools.sql_readonly import (
    ALLOWED_ANALYTICS_TABLES,
    QueryName,
    run_demo_sql,
)


def _strip_json_fence(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z]*\n?", "", t)
        t = re.sub(r"\n?```$", "", t)
    return t.strip()


def _validate_plan(plans: list[Any]) -> list[tuple[QueryName, dict[str, Any]]]:
    out: list[tuple[QueryName, dict[str, Any]]] = []
    allowed_names: set[str] = {
        "list_demo_exceptions",
        "reconciliation_by_po",
        "pl_compare_months",
        "pl_trend_multi_months",
        "top_cogs_by_cc_project",
        "analytics_table",
    }
    for item in plans[:4]:
        if not isinstance(item, dict):
            continue
        q = str(item.get("query", "")).strip()
        params = item.get("params") if isinstance(item.get("params"), dict) else {}
        if q not in allowed_names:
            continue
        if q == "analytics_table":
            tbl = str(params.get("table", "")).strip()
            if tbl not in ALLOWED_ANALYTICS_TABLES:
                continue
        out.append((cast(QueryName, q), params))
    return out


def _heuristic_plan(question: str, period_b: str) -> list[tuple[QueryName, dict[str, Any]]]:
    q = question.strip()
    plan: list[tuple[QueryName, dict[str, Any]]] = []
    if any(k in q for k in ("异常", "EXC", "exc", "场景清单")):
        plan.append(("list_demo_exceptions", {}))
    if any(k in q for k in ("利润表", "科目", "6001", "6401", "收入", "毛利", "对比", "环比")):
        plan.append(("pl_compare_months", {}))
    # 多月走势：显式问趋势，或「A 月和 B 月比 / 怎么变」类经营对比（不配模型也能出折线）
    if any(k in q for k in ("趋势", "多期", "走势", "逐月")):
        plan.append(("pl_trend_multi_months", {}))
    elif any(k in q for k in ("怎么变", "变动", "相比", "对比分析")) and any(
        k in q for k in ("收入", "成本", "毛利", "损益", "利润", "经营")
    ):
        plan.append(("pl_trend_multi_months", {}))
    if any(k in q for k in ("成本", "COGS", "cogs", "项目成本", "成本中心")):
        plan.append(("top_cogs_by_cc_project", {"period": period_b}))
    if any(k in q for k in ("PO", "采购", "订单", "收货", "对账", "三单")):
        plan.append(("reconciliation_by_po", {"po_id": "PO-1001"}))
    if any(k in q for k in ("报销", "汇联易", "费用", "claim")):
        plan.append(("analytics_table", {"table": "huilianyi_expense_line", "limit": 100}))
    if any(k in q for k in ("项目", "主数据", "dim")):
        plan.append(("analytics_table", {"table": "dim_project", "limit": 50}))
    if not plan:
        plan = [
            ("pl_compare_months", {}),
            ("top_cogs_by_cc_project", {"period": period_b}),
        ]
    dedup: list[tuple[QueryName, dict[str, Any]]] = []
    seen = set()
    for item in plan:
        key = (item[0], json.dumps(item[1], sort_keys=True))
        if key not in seen:
            seen.add(key)
            dedup.append(item)
    return dedup[:4]


def _llm_plan(question: str) -> list[tuple[QueryName, dict[str, Any]]] | None:
    chat = get_chat_model()
    if not chat:
        return None
    from langchain_core.messages import HumanMessage, SystemMessage

    spec = f"""你是 Demo 财经数据分析规划器。用户会提问，你只输出 **JSON 对象**，格式如下（不要 Markdown）：
{{"plans":[{{"query":"查询名","params":{{}}}}]}}

**允许的 query 与 params**：
- list_demo_exceptions — params {{}}
- pl_compare_months — {{}}
- pl_trend_multi_months — {{}}（多期集团汇总趋势，用于「走势/逐月」类问题）
- top_cogs_by_cc_project — {{"period":"2026-02"}} 或 {{"period":"2026-03"}}
- reconciliation_by_po — {{"po_id":"PO-1001"}}（仅当问题明确涉及某张 PO 时）
- analytics_table — {{"table":"表名","limit":200}}  
  **table 只能是**：{', '.join(sorted(ALLOWED_ANALYTICS_TABLES))}

规则：最多 4 条查询；只选择与用户问题相关的项；不要编造表中不存在的字段。
"""
    try:
        msg = chat.invoke(
            [
                SystemMessage(content=spec),
                HumanMessage(content=question),
            ]
        )
        text = _strip_json_fence(str(msg.content))
        data = json.loads(text)
        plans = data.get("plans") if isinstance(data, dict) else None
        if not isinstance(plans, list):
            return None
        validated = _validate_plan(plans)
        return validated if validated else None
    except Exception:
        return None


def resolve_insight_qa_plan(
    question: str, demo_mode: bool, period_b: str
) -> tuple[list[tuple[QueryName, dict[str, Any]]], bool]:
    """返回 (查询计划, 是否经 LLM 规划)。"""
    used_llm = False
    if demo_mode:
        plan = _heuristic_plan(question, period_b)
    else:
        plan_opt = _llm_plan(question)
        if plan_opt:
            plan = plan_opt
            used_llm = True
        else:
            plan = _heuristic_plan(question, period_b)
    return plan, used_llm


def _trace_from_dashboard_bundle(bundle: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for t in bundle.get("trace") or []:
        prev = t.get("rows_preview") or []
        out.append(
            {
                "query": t.get("query"),
                "params": t.get("params") or {},
                "row_count": t.get("row_count", 0),
                "rows": list(prev)[:80],
            }
        )
    return out


def run_insight_qa(
    question: str,
    demo_mode: bool = False,
    period_a: str = "2026-02",
    period_b: str = "2026-03",
    output_mode: Literal["text", "dashboard", "both"] = "text",
) -> dict[str, Any]:
    """
    返回 dict：answer_md, trace, plan, used_llm；
    output_mode 含看板时额外包含 dashboard_bundle（结构与 DashboardBundle 一致）。
    """
    if not question.strip():
        return {
            "answer_md": "请输入问题。",
            "trace": [],
            "plan": [],
            "used_llm": False,
        }

    plan, used_llm = resolve_insight_qa_plan(
        question.strip(), demo_mode, period_b
    )
    plan_rows = [{"query": p[0], "params": p[1]} for p in plan]

    qa_plan_source: PlanSource = "llm" if used_llm else "heuristic"

    if output_mode == "dashboard":
        from fin_demo.graphs.insight_dashboard import run_insight_dashboard

        bundle = run_insight_dashboard(
            entry="qa",
            period_a=period_a,
            period_b=period_b,
            demo_mode=demo_mode,
            qa_pairs=plan,
            qa_plan_source=qa_plan_source,
        )
        return {
            "answer_md": (bundle.get("narrative_md") or "")
            + "\n\n*（看板模式：图表与 JSON 见下方区块。）*",
            "trace": _trace_from_dashboard_bundle(bundle),
            "plan": plan_rows,
            "used_llm": used_llm,
            "dashboard_bundle": bundle,
        }

    trace: list[dict[str, Any]] = []
    bundle_parts: list[str] = []
    for qname, params in plan:
        rows = run_demo_sql(qname, params)
        trace.append(
            {
                "query": qname,
                "params": params,
                "row_count": len(rows),
                "rows": rows[:80],
            }
        )
        bundle_parts.append(
            f"### {qname} {json.dumps(params, ensure_ascii=False)}\n"
            + json.dumps(rows[:30], ensure_ascii=False, indent=2)
        )

    bundle_text = "\n\n".join(bundle_parts)[:12000]

    dashboard_bundle: dict[str, Any] | None = None
    if output_mode == "both":
        from fin_demo.graphs.insight_dashboard import run_insight_dashboard

        dashboard_bundle = run_insight_dashboard(
            entry="qa",
            period_a=period_a,
            period_b=period_b,
            demo_mode=demo_mode,
            qa_pairs=plan,
            qa_plan_source=qa_plan_source,
        )

    chat = get_chat_model()
    if demo_mode or chat is None:
        summary = [
            "## 数据问答（规则/离线模式）",
            f"- **规划查询**: {len(plan)} 条",
            f"- **是否经 LLM 规划**: {'是' if used_llm else '否（启发式）'}",
            "",
            "以下为依据白名单查询截取的数据摘要；展开「执行明细」可查看表格。",
        ]
        answer_md = "\n".join(summary) + "\n\n" + bundle_text[:4000]
        result: dict[str, Any] = {
            "answer_md": answer_md,
            "trace": trace,
            "plan": plan_rows,
            "used_llm": used_llm,
        }
        if dashboard_bundle is not None:
            result["dashboard_bundle"] = dashboard_bundle
        return result

    from langchain_core.messages import HumanMessage, SystemMessage

    msg = chat.invoke(
        [
            SystemMessage(
                content=(
                    "你是财务BP数据分析助手。仅根据用户问题与下方**查询结果 JSON**作答，"
                    "用中文 Markdown，条目清晰；禁止编造未出现在数据中的数字或实体。"
                    "若数据不足以回答，明确说明缺什么表或什么口径。"
                )
            ),
            HumanMessage(content=f"用户问题：{question}\n\n查询结果：\n{bundle_text}"),
        ]
    )
    result = {
        "answer_md": str(msg.content),
        "trace": trace,
        "plan": plan_rows,
        "used_llm": used_llm or True,
    }
    if dashboard_bundle is not None:
        result["dashboard_bundle"] = dashboard_bundle
    return result
