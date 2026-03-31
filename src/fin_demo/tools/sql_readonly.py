"""Parameterized, whitelist-only queries over the demo SQLite DB."""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Literal

from langchain_core.tools import tool

from fin_demo.config import DB_PATH
from fin_demo.data.seed import seed


def _conn() -> sqlite3.Connection:
    if not DB_PATH.exists():
        seed()
    return sqlite3.connect(DB_PATH)


ALLOWED_ANALYTICS_TABLES = frozenset(
    {
        "procurement_po_line",
        "procurement_receipt",
        "kingdee_ap_line",
        "huilianyi_expense_line",
        "pl_monthly",
        "dim_project",
        "demo_exceptions",
    }
)

QueryName = Literal[
    "list_demo_exceptions",
    "reconciliation_by_po",
    "pl_compare_months",
    "pl_trend_multi_months",
    "top_cogs_by_cc_project",
    "analytics_table",
]


def run_demo_sql(name: QueryName, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Public entry for graphs; whitelist-only."""
    return _run_query(name, params or {})


def _run_query(name: QueryName, params: dict[str, Any]) -> list[dict[str, Any]]:
    conn = _conn()
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.cursor()
        if name == "list_demo_exceptions":
            cur.execute(
                """SELECT scenario_id, title, severity, related_po, related_claim, ground_truth_summary
                FROM demo_exceptions ORDER BY scenario_id"""
            )
        elif name == "reconciliation_by_po":
            po_id = params.get("po_id", "")
            cur.execute(
                """SELECT p.po_id, p.line_id, p.qty_ordered, p.unit_price, p.project_code AS po_project,
                r.qty_received, k.qty_invoiced, k.invoice_id, k.match_status
                FROM procurement_po_line p
                LEFT JOIN procurement_receipt r ON p.po_id = r.po_id AND p.line_id = r.line_id
                LEFT JOIN kingdee_ap_line k ON p.po_id = k.po_id AND p.line_id = k.line_id
                WHERE p.po_id = ?""",
                (po_id,),
            )
        elif name == "pl_compare_months":
            cur.execute(
                """SELECT period, account_code, account_name, SUM(amount) AS amount
                FROM pl_monthly
                WHERE cost_center = 'ALL' AND project_code = 'ALL'
                GROUP BY period, account_code, account_name
                ORDER BY period, account_code"""
            )
        elif name == "pl_trend_multi_months":
            cur.execute(
                """SELECT period, account_code, account_name, SUM(amount) AS amount
                FROM pl_monthly
                WHERE cost_center = 'ALL' AND project_code = 'ALL'
                GROUP BY period, account_code, account_name
                ORDER BY period, account_code"""
            )
        elif name == "top_cogs_by_cc_project":
            period = params.get("period", "2026-03")
            cur.execute(
                """SELECT cost_center, project_code, SUM(amount) AS cogs
                FROM pl_monthly
                WHERE period = ? AND account_code = '6401' AND NOT (cost_center = 'ALL' AND project_code = 'ALL')
                GROUP BY cost_center, project_code
                ORDER BY cogs DESC LIMIT 10""",
                (period,),
            )
        elif name == "analytics_table":
            table = params.get("table", "")
            if table not in ALLOWED_ANALYTICS_TABLES:
                raise ValueError(f"analytics_table not allowed: {table}")
            try:
                limit = int(params.get("limit", 200))
            except (TypeError, ValueError):
                limit = 200
            limit = min(max(limit, 1), 500)
            cur.execute(f"SELECT * FROM {table} LIMIT ?", (limit,))
        else:
            raise ValueError(f"Unknown query {name}")
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


@tool
def sql_demo_query(
    query_name: QueryName,
    params_json: str = "{}",
) -> str:
    """Run a whitelist demo SQL query. params_json is a JSON object e.g. {\"po_id\":\"PO-1001\"}.

    query_name:
    - list_demo_exceptions: no params
    - reconciliation_by_po: {\"po_id\": \"...\"}
    - pl_compare_months: no params
    - pl_trend_multi_months: no params（集团 ALL/ALL 多期科目趋势）
    - top_cogs_by_cc_project: {\"period\": \"2026-03\"}
    - analytics_table: {\"table\": \"pl_monthly\", \"limit\": 200}  table 须为白名单表名
    """
    params = json.loads(params_json or "{}")
    rows = _run_query(query_name, params)
    return json.dumps(rows, ensure_ascii=False, indent=2)


def sql_demo_tool():
    return sql_demo_query
