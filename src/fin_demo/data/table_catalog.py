"""SQLite 物理表 → 中文展示名与业务简介（用于 Streamlit 源数据页与文档）。"""

from __future__ import annotations

# 表在界面上的展示顺序（贴近业务链路：主数据 → 采购 → 金蝶 → 费控 → 损益 → 演示异常）
TABLE_DISPLAY_ORDER: list[str] = [
    "dim_project",
    "procurement_po_line",
    "procurement_receipt",
    "kingdee_ap_line",
    "huilianyi_expense_line",
    "pl_monthly",
    "demo_exceptions",
]

# sqlite 表名 -> (中文名, 表格简介)
TABLE_META: dict[str, tuple[str, str]] = {
    "dim_project": (
        "主数据-项目维度表",
        "模拟 MDM/项目主数据：项目编码、中文名称、业务负责人。采购 PO、报销、管报归集均引用此编码。",
    ),
    "procurement_po_line": (
        "自研采购系统-采购订单行",
        "模拟企业自研 SRM 导出的 PO 明细：物料/服务编码、订货量、未税单价、供应商内部码、成本中心、项目编码。",
    ),
    "procurement_receipt": (
        "自研采购系统-收货单行",
        "仓库或项目现场收货过账明细，与采购订单行按 PO+行号关联，构成三单匹配中的「实收数量」来源。",
    ),
    "kingdee_ap_line": (
        "金蝶财务-应付发票匹配行",
        "模拟金蝶应付模块已入账发票行：开票数量、未税金额、税额、总账科目、三单匹配状态（matched/exception）。",
    ),
    "huilianyi_expense_line": (
        "汇联易费控-报销单行",
        "模拟汇联易报销单拆行：员工、费用类型、金额、填写的项目与成本中心、关联的采购订单行、是否有合规附件标记。",
    ),
    "pl_monthly": (
        "管报/损益月度归集",
        "按期间、科目、成本中心、项目汇总的 Demo 损益数据（含集团汇总行 ALL/ALL 与项目明细行），用于经营洞察与毛利率分析。",
    ),
    "demo_exceptions": (
        "演示用-跨系统异常场景清单",
        "产品演示预设的跨系统对账/主数据/分析类异常摘要，与上方各源表数据一一对应，便于 A/B 对照讲解。",
    ),
}


def ordered_table_names(sqlite_names: list[str]) -> list[str]:
    """将 sqlite_master 返回的表名排成业务顺序，未知表名按字母排在最后。"""
    seen = set(sqlite_names)
    head = [n for n in TABLE_DISPLAY_ORDER if n in seen]
    tail = sorted(n for n in sqlite_names if n not in set(head))
    return head + tail


def tab_title(sql_name: str) -> str:
    zh, _ = TABLE_META.get(sql_name, (sql_name, ""))
    return zh


def table_intro(sql_name: str) -> str:
    return TABLE_META.get(sql_name, ("", "未配置简介"))[1]
