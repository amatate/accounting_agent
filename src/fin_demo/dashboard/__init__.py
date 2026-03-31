"""Insight dashboard DSL, registry, and helpers."""

from fin_demo.dashboard.registry import (
    build_template_plan,
    validate_plan_widgets,
)
from fin_demo.dashboard.types import DashboardBundle, DashboardPlan, DashboardSpec

__all__ = [
    "DashboardPlan",
    "DashboardSpec",
    "DashboardBundle",
    "build_template_plan",
    "validate_plan_widgets",
]
