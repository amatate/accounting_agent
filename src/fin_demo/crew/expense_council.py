"""CrewAI multi-agent 'council' for boundary expense cases (Demo2 only)."""

from __future__ import annotations

import json
import os

from fin_demo.llm import get_chat_model


def _fallback_council(payload: dict) -> str:
    return json.dumps(
        {
            "consensus_risk": "medium",
            "notes": [
                "FinanceReviewer：项目映射不一致，建议人工复核成本中心与 PO 归集。",
                "ProcurementPolicy：报销关联 PO 时应与 PO.project_code 对齐（PRC-011）。",
                "TaxContext：票据齐全前提下提示核验专票要素（TAX-020），demo 不作税务结论。",
            ],
            "recommended_actions": [
                "要求提单人更正 project_code 或补充主数据变更单",
                "财务在灰区队列挂起待补件",
            ],
        },
        ensure_ascii=False,
    )


def run_expense_council(payload: dict) -> str:
    """
    payload: structured context for the claim (category, amount, project_code, matched_po, rag_excerpts).
    Returns JSON string.
    """
    if os.getenv("FINANCE_DEMO_SKIP_CREW", "").strip().lower() in {"1", "true", "yes"}:
        return _fallback_council(payload)

    try:
        from crewai import Agent, Crew, Task
    except ImportError:
        return _fallback_council(payload)

    llm = get_chat_model()
    if llm is None:
        return _fallback_council(payload)

    context = json.dumps(payload, ensure_ascii=False, indent=2)[:6000]

    # 单 Agent 合议主席：在描述中要求分别从财务/采购/税务视角产出要点，兼容 CrewAI 1.x Task 模型
    chair = Agent(
        role="FinanceExpenseCouncilChair",
        goal=(
            "分别从费用内控、采购政策、税务核查三方面各写 1-2 句要点，"
            "合并为可执行结论，不得编造未给出的数据。"
        ),
        backstory=(
            "扮演合议主席：FinanceReviewer、ProcurementPolicy、TaxContext "
            "三种视角的综合输出者。"
        ),
        llm=llm,
        allow_delegation=False,
    )

    task = Task(
        description=(
            "基于以下 JSON 上下文，输出**仅一段**有效 JSON（不要 Markdown），字段: "
            "consensus_risk(low|medium|high), notes(字符串数组，按 财务/采购/税务 顺序组织要点), "
            "recommended_actions(字符串数组).\n"
            f"上下文:\n{context}"
        ),
        expected_output="纯 JSON 字符串",
        agent=chair,
    )

    crew = Crew(
        agents=[chair],
        tasks=[task],
        verbose=False,
    )
    try:
        result = crew.kickoff()
        text = str(result.raw if hasattr(result, "raw") else result)
        text = text.strip()
        if not text.startswith("{"):
            start = text.find("{")
            end = text.rfind("}")
            if start != -1 and end != -1:
                text = text[start : end + 1]
        parsed = json.loads(text)
        return json.dumps(parsed, ensure_ascii=False)
    except Exception:
        return _fallback_council(payload)
