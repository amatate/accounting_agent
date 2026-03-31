"""Mock external systems backed by the same demo SQLite for consistency."""

from __future__ import annotations

import json
import sqlite3

from langchain_core.tools import tool

from fin_demo.config import DB_PATH
from fin_demo.data.seed import seed


def _conn() -> sqlite3.Connection:
    if not DB_PATH.exists():
        seed()
    return sqlite3.connect(DB_PATH)


def _rows(cur) -> list[dict]:
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


@tool
def fetch_procurement_snapshot(po_id: str = "") -> str:
    """Mock 自研采购系统：按 po_id 返回 PO 行与收货；po_id 为空则返回全部 PO 行。"""
    conn = _conn()
    try:
        cur = conn.cursor()
        if po_id:
            cur.execute(
                """SELECT * FROM procurement_po_line WHERE po_id = ? ORDER BY line_id""",
                (po_id,),
            )
            po_lines = _rows(cur)
            cur.execute(
                """SELECT * FROM procurement_receipt WHERE po_id = ? ORDER BY line_id""",
                (po_id,),
            )
            receipts = _rows(cur)
        else:
            cur.execute("SELECT * FROM procurement_po_line ORDER BY po_id, line_id")
            po_lines = _rows(cur)
            cur.execute("SELECT * FROM procurement_receipt ORDER BY po_id, line_id")
            receipts = _rows(cur)
        return json.dumps(
            {"source": "self_dev_procurement", "po_lines": po_lines, "receipts": receipts},
            ensure_ascii=False,
            indent=2,
        )
    finally:
        conn.close()


@tool
def fetch_kingdee_payable_snapshot(po_id: str = "") -> str:
    """Mock 金蝶应付：按 po_id 返回发票行；po_id 为空返回全部。"""
    conn = _conn()
    try:
        cur = conn.cursor()
        if po_id:
            cur.execute(
                """SELECT * FROM kingdee_ap_line WHERE po_id = ? ORDER BY invoice_id, line_id""",
                (po_id,),
            )
        else:
            cur.execute("SELECT * FROM kingdee_ap_line ORDER BY po_id, invoice_id, line_id")
        lines = _rows(cur)
        return json.dumps({"source": "kingdee_ap", "ap_lines": lines}, ensure_ascii=False, indent=2)
    finally:
        conn.close()


@tool
def fetch_huilianyi_expense_snapshot(claim_id: str = "") -> str:
    """Mock 汇联易报销：按 claim_id 返回费用行；claim_id 为空返回全部。"""
    conn = _conn()
    try:
        cur = conn.cursor()
        if claim_id:
            cur.execute(
                """SELECT * FROM huilianyi_expense_line WHERE claim_id = ? ORDER BY line_id""",
                (claim_id,),
            )
        else:
            cur.execute("SELECT * FROM huilianyi_expense_line ORDER BY claim_id, line_id")
        lines = _rows(cur)
        return json.dumps({"source": "huilianyi", "expense_lines": lines}, ensure_ascii=False, indent=2)
    finally:
        conn.close()


def mock_tools():
    return [fetch_procurement_snapshot, fetch_kingdee_payable_snapshot, fetch_huilianyi_expense_snapshot]
