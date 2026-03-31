from fin_demo.tools.mock_connectors import mock_tools
from fin_demo.tools.sql_readonly import sql_demo_tool

__all__ = ["mock_tools", "sql_demo_tool", "all_tools"]

ALL_TOOL_NAMES = frozenset(
    {
        "fetch_procurement_snapshot",
        "fetch_kingdee_payable_snapshot",
        "fetch_huilianyi_expense_snapshot",
        "sql_demo_query",
    }
)


def all_tools():
    return [*mock_tools(), sql_demo_tool()]
