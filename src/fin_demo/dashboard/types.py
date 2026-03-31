"""Dashboard plan/spec/bundle types (JSON-serializable for UI + download)."""

from __future__ import annotations

from typing import Any, Literal, TypedDict

from fin_demo.tools.sql_readonly import QueryName

WidgetType = Literal["kpi_strip", "line_trend", "bar_top", "table", "waterfall"]

PlanSource = Literal["constants", "heuristic", "llm", "minimal"]


class PlanWidget(TypedDict, total=False):
    widget_id: str
    widget_type: WidgetType
    query: QueryName
    params: dict[str, Any]
    title: str


class DashboardPlan(TypedDict, total=False):
    title: str
    widgets: list[PlanWidget]
    plan_source: PlanSource


class KPIItem(TypedDict, total=False):
    label: str
    value: str
    delta: str | None
    delta_pct: str | None
    trace_ref: int
    help: str


class BuiltWidget(TypedDict, total=False):
    widget_type: WidgetType
    title: str
    trace_ref: int
    kpis: list[KPIItem]
    chart_data: list[dict[str, Any]]
    bar_x: str
    bar_y: str
    table_columns_zh: dict[str, str]
    table_rows: list[dict[str, Any]]
    waterfall_steps: list[dict[str, Any]]


class DashboardSpec(TypedDict, total=False):
    title: str
    period_a: str
    period_b: str
    widgets: list[BuiltWidget]
    kpi_summary: dict[str, Any]


class TraceEntry(TypedDict, total=False):
    trace_id: int
    query: str
    params: dict[str, Any]
    row_count: int
    rows_digest: str
    rows_preview: list[dict[str, Any]]


ReviewStatus = Literal["pass", "pass_with_warnings", "blocked"]


class ReviewResult(TypedDict, total=False):
    status: ReviewStatus
    rule_messages: list[str]
    llm_audit_md: str | None
    llm_audit_skipped: bool


class DashboardBundle(TypedDict, total=False):
    plan: DashboardPlan
    trace: list[TraceEntry]
    spec: DashboardSpec
    review: ReviewResult
    narrative_md: str
    build_warnings: list[str]
