"""Create SQLite demo database at fin_demo.config.DB_PATH — 贴近中型制造企业 + 财务共享场景。"""

from __future__ import annotations

import sqlite3

from fin_demo.config import DATA_DIR, DB_PATH


DDL = """
CREATE TABLE IF NOT EXISTS procurement_po_line (
    po_id TEXT NOT NULL,
    line_id TEXT NOT NULL,
    sku TEXT,
    qty_ordered REAL,
    unit_price REAL,
    vendor_id TEXT,
    cost_center TEXT,
    project_code TEXT,
    PRIMARY KEY (po_id, line_id)
);

CREATE TABLE IF NOT EXISTS procurement_receipt (
    grn_id TEXT NOT NULL,
    po_id TEXT NOT NULL,
    line_id TEXT NOT NULL,
    qty_received REAL,
    received_date TEXT,
    PRIMARY KEY (grn_id, po_id, line_id)
);

CREATE TABLE IF NOT EXISTS kingdee_ap_line (
    invoice_id TEXT NOT NULL,
    po_id TEXT NOT NULL,
    line_id TEXT NOT NULL,
    qty_invoiced REAL,
    amount_ex_tax REAL,
    tax_amount REAL,
    gl_account TEXT,
    match_status TEXT,
    PRIMARY KEY (invoice_id, po_id, line_id)
);

CREATE TABLE IF NOT EXISTS huilianyi_expense_line (
    claim_id TEXT NOT NULL,
    line_id TEXT NOT NULL,
    employee TEXT,
    category TEXT,
    amount REAL,
    project_code TEXT,
    cost_center TEXT,
    matched_po_id TEXT,
    matched_line_id TEXT,
    receipt_ok INTEGER,
    PRIMARY KEY (claim_id, line_id)
);

CREATE TABLE IF NOT EXISTS pl_monthly (
    period TEXT NOT NULL,
    account_code TEXT NOT NULL,
    account_name TEXT,
    amount REAL,
    cost_center TEXT,
    project_code TEXT,
    PRIMARY KEY (period, account_code, cost_center, project_code)
);

CREATE TABLE IF NOT EXISTS dim_project (
    project_code TEXT PRIMARY KEY,
    name TEXT,
    owner TEXT
);

CREATE TABLE IF NOT EXISTS demo_exceptions (
    scenario_id TEXT PRIMARY KEY,
    title TEXT,
    severity TEXT,
    related_po TEXT,
    related_claim TEXT,
    ground_truth_summary TEXT
);
"""


def seed() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.executescript(DDL)
        cur = conn.cursor()
        cur.execute("DELETE FROM procurement_po_line")
        cur.execute("DELETE FROM procurement_receipt")
        cur.execute("DELETE FROM kingdee_ap_line")
        cur.execute("DELETE FROM huilianyi_expense_line")
        cur.execute("DELETE FROM pl_monthly")
        cur.execute("DELETE FROM dim_project")
        cur.execute("DELETE FROM demo_exceptions")

        # 项目主数据（映射：内部码仍较短，便于程序引用；名称贴近售前/交付命名）
        projects = [
            (
                "PRJ-2026-SD01",
                "数字化工厂一期丨华东某汽车零部件客户",
                "项目经理-陈思",
            ),
            (
                "PRJ-2026-OP01",
                "集团运营与共享服务优化",
                "交付总监-李峻",
            ),
            (
                "PRJ-UNKNOWN",
                "【主数据待映射】临时项目占位符",
                "—",
            ),
            (
                "PRJ-2026-AM01",
                "年度审计与合规专项",
                "财务BP-周静",
            ),
        ]
        cur.executemany(
            "INSERT INTO dim_project (project_code, name, owner) VALUES (?,?,?)",
            projects,
        )

        # 采购订单行：SKU 带「编码|描述」便于演示阅读
        po_lines = [
            (
                "PO-1001",
                "L1",
                "IT-HW-2288H-V5|2U机架服务器(不含硬盘)",
                100.0,
                3826.0,
                "VND-DELL-CN90813|戴尔(中国)信息处理有限公司",
                "CC-HQ-PROC",
                "PRJ-2026-SD01",
            ),
            (
                "PO-1001",
                "L2",
                "SRV-SSD-NVME-3_84|企业级NVMe固态硬盘3.84TB",
                40.0,
                2890.0,
                "VND-DELL-CN90813|戴尔(中国)信息处理有限公司",
                "CC-HQ-PROC",
                "PRJ-2026-SD01",
            ),
            (
                "PO-1002",
                "L1",
                "CLS-AWS-DED-STD|公有云预留实例-标准算力包(12个月)",
                1.0,
                186_500.0,
                "VND-AWS-DIST-CN221|亚马逊通技术服务(北京)分销",
                "CC-HQ-PROC",
                "PRJ-2026-OP01",
            ),
            (
                "PO-1003",
                "L1",
                "CONS-PMO- Manday|外部项目管理人天-验收阶段",
                120.0,
                2400.0,
                "VND-SH-ZXJT-5521|上海振兴项目管理顾问",
                "CC-HQ-PROC",
                "PRJ-2026-AM01",
            ),
        ]
        cur.executemany(
            """INSERT INTO procurement_po_line
            (po_id, line_id, sku, qty_ordered, unit_price, vendor_id, cost_center, project_code)
            VALUES (?,?,?,?,?,?,?,?)""",
            po_lines,
        )

        receipts = [
            ("GRN-202602-08821", "PO-1001", "L1", 95.0, "2026-02-27"),
            ("GRN-202602-08822", "PO-1001", "L2", 40.0, "2026-02-28"),
            ("GRN-202603-00903", "PO-1002", "L1", 1.0, "2026-03-02"),
            ("GRN-202603-01567", "PO-1003", "L1", 120.0, "2026-03-15"),
        ]
        cur.executemany(
            """INSERT INTO procurement_receipt (grn_id, po_id, line_id, qty_received, received_date)
            VALUES (?,?,?,?,?)""",
            receipts,
        )

        # EXC001: 发票按 100 台开票，实收 95 台 — 经典三单差异
        ap_lines = [
            (
                "AP-INV-202603-008812",
                "PO-1001",
                "L1",
                100.0,
                382_600.0,
                49_738.0,
                "220201",
                "exception",
            ),
            (
                "AP-INV-202603-008813",
                "PO-1001",
                "L2",
                40.0,
                115_600.0,
                15_028.0,
                "220201",
                "matched",
            ),
            (
                "AP-INV-202603-009001",
                "PO-1002",
                "L1",
                1.0,
                186_500.0,
                24_245.0,
                "220201",
                "matched",
            ),
            (
                "AP-INV-202603-010256",
                "PO-1003",
                "L1",
                120.0,
                288_000.0,
                37_440.0,
                "220201",
                "matched",
            ),
        ]
        cur.executemany(
            """INSERT INTO kingdee_ap_line
            (invoice_id, po_id, line_id, qty_invoiced, amount_ex_tax, tax_amount, gl_account, match_status)
            VALUES (?,?,?,?,?,?,?,?)""",
            ap_lines,
        )

        # EXC002: 报销单填了主数据占位码，但与所关联 PO 的项目不一致
        expense_lines = [
            (
                "CLM-202603-HY-003312",
                "L01",
                "张伟丨华东交付二部",
                "差旅费-住宿",
                2860.0,
                "PRJ-UNKNOWN",
                "CC-HQ-FIN",
                "PO-1001",
                "L1",
                1,
            ),
            (
                "CLM-202603-HY-003312",
                "L02",
                "张伟丨华东交付二部",
                "差旅费-城际交通",
                642.5,
                "PRJ-UNKNOWN",
                "CC-HQ-FIN",
                "PO-1001",
                "L1",
                1,
            ),
            (
                "CLM-202603-FIN-001198",
                "L01",
                "韩梅丨财务共享中心",
                "信息技术服务-云资源",
                4280.0,
                "PRJ-2026-OP01",
                "CC-HQ-FIN",
                "PO-1002",
                "L1",
                1,
            ),
            (
                "CLM-202603-ADM-000887",
                "L01",
                "王磊丨行政管理部",
                "办公费-耗材",
                315.0,
                "PRJ-2026-SD01",
                "CC-HQ-FIN",
                "",
                "",
                1,
            ),
            (
                "CLM-202603-ADM-000887",
                "L02",
                "王磊丨行政管理部",
                "员工福利-团建",
                5600.0,
                "PRJ-2026-SD01",
                "CC-HQ-FIN",
                "",
                "",
                0,
            ),
        ]
        cur.executemany(
            """INSERT INTO huilianyi_expense_line
            (claim_id, line_id, employee, category, amount, project_code, cost_center,
             matched_po_id, matched_line_id, receipt_ok)
            VALUES (?,?,?,?,?,?,?,?,?,?)""",
            expense_lines,
        )

        # 管报：集团汇总 + 项目/成本中心 COGS 明细（折线用 ALL/ALL；柱状 Top 用明细行）
        pl_rows = [
            # —— 集团汇总（pl_compare / pl_trend）—— 多期可读趋势
            ("2025-12", "6001", "主营业务收入", -4_600_000.0, "ALL", "ALL"),
            ("2025-12", "6401", "主营业务成本", 2_950_000.0, "ALL", "ALL"),
            ("2025-12", "6602", "管理费用", 398_000.0, "ALL", "ALL"),
            ("2026-01", "6001", "主营业务收入", -4_820_000.0, "ALL", "ALL"),
            ("2026-01", "6401", "主营业务成本", 3_080_000.0, "ALL", "ALL"),
            ("2026-01", "6602", "管理费用", 410_000.0, "ALL", "ALL"),
            ("2026-02", "6001", "主营业务收入", -5_000_000.0, "ALL", "ALL"),
            ("2026-02", "6401", "主营业务成本", 3_200_000.0, "ALL", "ALL"),
            ("2026-02", "6602", "管理费用", 425_000.0, "ALL", "ALL"),
            ("2026-03", "6001", "主营业务收入", -5_200_000.0, "ALL", "ALL"),
            ("2026-03", "6401", "主营业务成本", 3_550_000.0, "ALL", "ALL"),
            ("2026-03", "6602", "管理费用", 438_000.0, "ALL", "ALL"),
            # —— 项目维度 COGS：top_cogs_by_cc_project（每期多条，便于柱状图「像样」）
            ("2026-02", "6401", "主营业务成本", 245_000.0, "CC-HQ-PROC", "PRJ-2026-SD01"),
            ("2026-02", "6401", "主营业务成本", 88_000.0, "CC-HQ-PROC", "PRJ-2026-OP01"),
            ("2026-02", "6401", "主营业务成本", 38_000.0, "CC-HQ-PROC", "PRJ-2026-AM01"),
            ("2026-02", "6401", "主营业务成本", 52_000.0, "CC-HQ-FIN", "PRJ-2026-SD01"),
            ("2026-02", "6401", "主营业务成本", 19_500.0, "CC-HQ-FIN", "PRJ-UNKNOWN"),
            ("2026-03", "6401", "主营业务成本", 268_000.0, "CC-HQ-PROC", "PRJ-2026-SD01"),
            ("2026-03", "6401", "主营业务成本", 95_000.0, "CC-HQ-PROC", "PRJ-2026-OP01"),
            ("2026-03", "6401", "主营业务成本", 42_000.0, "CC-HQ-PROC", "PRJ-2026-AM01"),
            ("2026-03", "6401", "主营业务成本", 61_000.0, "CC-HQ-FIN", "PRJ-2026-SD01"),
            ("2026-03", "6401", "主营业务成本", 28_000.0, "CC-HQ-FIN", "PRJ-2026-OP01"),
            ("2026-03", "6401", "主营业务成本", 14_200.0, "CC-HQ-FIN", "PRJ-UNKNOWN"),
        ]
        cur.executemany(
            """INSERT INTO pl_monthly
            (period, account_code, account_name, amount, cost_center, project_code)
            VALUES (?,?,?,?,?,?)""",
            pl_rows,
        )

        exceptions = [
            (
                "EXC001",
                "三单匹配：采购收货数量与应付发票数量不一致",
                "high",
                "PO-1001",
                "",
                "PO-1001/L1 实收95台，金蝶发票行按100台暂估，需采购与应付协同差异原因（短收/退货未冲/开票过早）。",
            ),
            (
                "EXC002",
                "费控-报销项目代码与关联采购订单项目不一致（主数据灰区）",
                "medium",
                "PO-1001",
                "CLM-202603-HY-003312",
                "报销单使用 PRJ-UNKNOWN 占位，关联 PO-1001 行项目为 PRJ-2026-SD01，命中制度灰区需人工终审与主数据更正。",
            ),
            (
                "EXC003",
                "经营分析-月度毛利率承压的主要驱动",
                "medium",
                "",
                "",
                "2026-03 较 02 月主营业务成本上升幅度高于收入，其中 PRJ-2026-SD01 等项目段 COGS 在明细行中贡献靠前，可结合采购单价与收货复核。",
            ),
        ]
        cur.executemany(
            """INSERT INTO demo_exceptions
            (scenario_id, title, severity, related_po, related_claim, ground_truth_summary)
            VALUES (?,?,?,?,?,?)""",
            exceptions,
        )
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    seed()
    print(f"Seeded {DB_PATH}")
