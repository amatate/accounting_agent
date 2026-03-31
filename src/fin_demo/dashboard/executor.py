"""Execute dashboard plan queries with deduplication and trace digests."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from fin_demo.dashboard.types import DashboardPlan, TraceEntry
from fin_demo.tools.sql_readonly import run_demo_sql


def _digest(rows: list[dict[str, Any]]) -> str:
    blob = json.dumps(rows[:5], ensure_ascii=True, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()[:12]


def execute_plan(plan: DashboardPlan) -> tuple[list[TraceEntry], list[int]]:
    """Run SQL per unique (query, params); return trace + per-widget trace_id index."""
    trace: list[TraceEntry] = []
    key_to_id: dict[str, int] = {}
    widget_refs: list[int] = []

    for w in plan.get("widgets") or []:
        q = w.get("query")
        params = dict(w.get("params") or {})
        key = f"{q}|{json.dumps(params, sort_keys=True)}"
        if key not in key_to_id:
            rows = run_demo_sql(q, params)
            tid = len(trace)
            key_to_id[key] = tid
            trace.append(
                {
                    "trace_id": tid,
                    "query": str(q),
                    "params": params,
                    "row_count": len(rows),
                    "rows_digest": _digest(rows),
                    "rows_preview": rows[:15],
                }
            )
        widget_refs.append(key_to_id[key])

    return trace, widget_refs


def rows_for_trace(trace: list[TraceEntry], trace_id: int) -> list[dict[str, Any]]:
    """Re-fetch full rows for a trace id (executor only stored preview in TraceEntry)."""
    if trace_id < 0 or trace_id >= len(trace):
        return []
    t = trace[trace_id]
    return run_demo_sql(t["query"], t["params"])  # type: ignore[arg-type]
