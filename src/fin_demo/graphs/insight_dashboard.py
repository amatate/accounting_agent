"""经营洞察看板：路由→规划→执行→制作→审核(含一次修复)→叙事→打包。"""

from __future__ import annotations

from typing import Any, Literal, TypedDict, cast

from langgraph.graph import END, START, StateGraph

from fin_demo.dashboard.builder import build_spec
from fin_demo.dashboard.executor import execute_plan
from fin_demo.dashboard.narrate import build_narrative
from fin_demo.dashboard.registry import (
    build_minimal_plan,
    build_template_plan,
    plan_widgets_from_queries,
    validate_plan_widgets,
)
from fin_demo.dashboard.review import repair_strip_invalid_widgets, run_full_review
from fin_demo.dashboard.types import (
    DashboardBundle,
    DashboardPlan,
    DashboardSpec,
    PlanSource,
    ReviewResult,
    TraceEntry,
)
from fin_demo.tools.sql_readonly import QueryName


class DashState(TypedDict, total=False):
    entry: Literal["template", "qa"]
    question: str
    period_a: str
    period_b: str
    demo_mode: bool
    qa_pairs: list[tuple[QueryName, dict[str, Any]]]
    plan: DashboardPlan
    trace: list[TraceEntry]
    widget_refs: list[int]
    spec: DashboardSpec
    build_warnings: list[str]
    review: ReviewResult
    repair_attempted: bool
    narrative_md: str
    bundle: DashboardBundle
    qa_plan_source: PlanSource


def _route_plan(state: DashState) -> dict:
    entry = state.get("entry", "template")
    pa, pb = state.get("period_a", "2026-02"), state.get("period_b", "2026-03")
    if entry == "template":
        plan = build_template_plan(pa, pb)
    else:
        pairs = state.get("qa_pairs") or []
        if not pairs:
            plan = build_minimal_plan(pb)
        else:
            psrc = cast(PlanSource, state.get("qa_plan_source") or "heuristic")
            plan = plan_widgets_from_queries(
                pairs, psrc, title=f"问答看板 · {pb}"
            )
    errs = validate_plan_widgets(plan)
    if errs:
        plan = build_minimal_plan(pb)
    return {"plan": plan}


def _execute(state: DashState) -> dict:
    plan = state.get("plan") or build_minimal_plan(state.get("period_b", "2026-03"))
    trace, widget_refs = execute_plan(plan)
    return {"trace": trace, "widget_refs": widget_refs}


def _build(state: DashState) -> dict:
    plan = state["plan"]
    trace = state["trace"]
    refs = state["widget_refs"]
    pa, pb = state.get("period_a", "2026-02"), state.get("period_b", "2026-03")
    spec, warnings = build_spec(plan, trace, refs, pa, pb)
    return {"spec": spec, "build_warnings": warnings}


def _review_and_repair(state: DashState) -> dict:
    spec = state["spec"]
    trace = state["trace"]
    demo = state.get("demo_mode", False)
    review = run_full_review(spec, trace, demo)
    if review.get("status") == "blocked" and not state.get("repair_attempted"):
        spec2 = repair_strip_invalid_widgets(spec)
        review2 = run_full_review(spec2, trace, demo)
        return {
            "spec": spec2,
            "review": review2,
            "repair_attempted": True,
        }
    return {
        "spec": spec,
        "review": review,
        "repair_attempted": bool(state.get("repair_attempted")),
    }


def _narrate(state: DashState) -> dict:
    spec = state["spec"]
    text = build_narrative(spec, state.get("demo_mode", False))
    return {"narrative_md": text}


def _package(state: DashState) -> dict:
    bundle: DashboardBundle = {
        "plan": state["plan"],
        "trace": state["trace"],
        "spec": state["spec"],
        "review": state.get("review") or {},
        "narrative_md": state.get("narrative_md", ""),
        "build_warnings": state.get("build_warnings") or [],
    }
    return {"bundle": bundle}


def _build_graph():
    g = StateGraph(DashState)
    g.add_node("route_plan", _route_plan)
    g.add_node("execute", _execute)
    g.add_node("build", _build)
    g.add_node("review_gate", _review_and_repair)
    g.add_node("narrate", _narrate)
    g.add_node("package", _package)
    g.add_edge(START, "route_plan")
    g.add_edge("route_plan", "execute")
    g.add_edge("execute", "build")
    g.add_edge("build", "review_gate")
    g.add_edge("review_gate", "narrate")
    g.add_edge("narrate", "package")
    g.add_edge("package", END)
    return g.compile()


_APP = None


def run_insight_dashboard(
    entry: Literal["template", "qa"] = "template",
    period_a: str = "2026-02",
    period_b: str = "2026-03",
    demo_mode: bool = False,
    qa_pairs: list[tuple[QueryName, dict[str, Any]]] | None = None,
    qa_plan_source: PlanSource | None = None,
) -> DashboardBundle:
    global _APP
    if _APP is None:
        _APP = _build_graph()
    result = _APP.invoke(
        {
            "entry": entry,
            "period_a": period_a,
            "period_b": period_b,
            "demo_mode": demo_mode,
            "qa_pairs": qa_pairs or [],
            "qa_plan_source": qa_plan_source or "heuristic",
            "repair_attempted": False,
        }
    )
    return result["bundle"]