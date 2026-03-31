"""Streamlit demo：侧栏模块导航 + 主区源数据 / 工作流 / 输出；经营洞察含数据问答。"""

from __future__ import annotations

import json
import sqlite3
import time
from typing import Literal, cast

import pandas as pd
import streamlit as st

from fin_demo.ab.logger import log_run
from fin_demo.app.render_dashboard import render_dashboard_bundle
from fin_demo.app.workflow_help import workflow_markdown
from fin_demo.config import DB_PATH, PROJECT_ROOT, POLICIES_DIR
from fin_demo.data.seed import seed
from fin_demo.data.table_catalog import (
    TABLE_DISPLAY_ORDER,
    TABLE_META,
    ordered_table_names,
    table_intro,
    tab_title,
)
from fin_demo.graphs.expense import run_expense_graph
from fin_demo.graphs.insight import run_insight_graph
from fin_demo.graphs.insight_dashboard import run_insight_dashboard
from fin_demo.graphs.insight_qa import run_insight_qa
from fin_demo.graphs.reconciliation import run_reconciliation_graph
from fin_demo.llm import is_llm_configured

MODULE_LABELS = [
    "源数据",
    "Demo1 · 对账工作台",
    "Demo2 · 费控预审",
    "Demo3 · 经营洞察",
]

MODULE_KEYS = ["source", "recon", "expense", "insight"]


def _ensure_data():
    seed()


def _control_recon(scenario_id: str) -> tuple[str, int]:
    from fin_demo.tools.sql_readonly import run_demo_sql

    steps = 1
    rows_ex = run_demo_sql("list_demo_exceptions", {})
    row = next((r for r in rows_ex if r["scenario_id"] == scenario_id), rows_ex[0] if rows_ex else {})
    po = (row.get("related_po") or "").strip()
    steps += 1
    recon = run_demo_sql("reconciliation_by_po", {"po_id": po}) if po else []
    text = "\n".join(
        [
            "## 对照组（无编排：原始表合并视图）",
            f"- **场景**: {row.get('scenario_id')} — {row.get('title')}",
            "",
            "### demo_exceptions",
            json.dumps(row, ensure_ascii=False, indent=2),
            "",
            "### reconciliation_by_po",
            json.dumps(recon, ensure_ascii=False, indent=2),
        ]
    )
    return text, steps


def _control_expense(claim_id: str, category: str, amount: float, project_code: str) -> tuple[str, int]:
    steps = 1
    violations: list[str] = []
    if amount > 800 and ("差旅" in category or category.strip() == "差旅"):
        violations.append("差旅单笔超过 800 元需部门负责人加批")
    if project_code == "PRJ-UNKNOWN":
        violations.append("项目代码未映射（关键字规则）")
    viol_lines = [f"- {v}" for v in violations] if violations else ["- （无显式命中）"]
    text = "\n".join(
        [
            "## 对照组（纯关键字/规则）",
            f"- claim={claim_id}, category={category}, amount={amount}, project={project_code}",
            "",
            "### 规则输出",
            *viol_lines,
        ]
    )
    return text, steps


def _control_insight() -> tuple[str, int]:
    from fin_demo.tools.sql_readonly import run_demo_sql

    steps = 1
    rows = run_demo_sql("pl_compare_months", {})
    text = "\n".join(
        [
            "## 对照组（固定BI口径：两张期间汇总表）",
            json.dumps(rows, ensure_ascii=False, indent=2),
        ]
    )
    return text, steps


def _render_source_data():
    st.subheader("源数据文件说明")
    try:
        rel_db = DB_PATH.relative_to(PROJECT_ROOT)
    except ValueError:
        rel_db = DB_PATH
    try:
        rel_pol = POLICIES_DIR.relative_to(PROJECT_ROOT)
    except ValueError:
        rel_pol = POLICIES_DIR
    st.markdown(
        f"- **企业演示数据库（SQLite）**：`{rel_db}`\n"
        f"  - 绝对路径：`{DB_PATH}`\n"
        f"  - 模拟近端：**自研采购 + 金蝶应付 + 汇联易费控 + 管报损益**，字段口径参考中型制造企业财务共享。\n"
        f"- **制度语料（RAG）**：`{rel_pol}` 下 **中文文件名** 的 `*.md`（如《费用报销管理制度-差旅与交通》）。"
    )
    with st.expander("各表中文名与业务含义（与下表 Tab 一致）", expanded=False):
        for k in TABLE_DISPLAY_ORDER:
            zh, desc = TABLE_META.get(k, (k, ""))
            st.markdown(f"**{zh}**（`{k}`）— {desc}")
    conn = sqlite3.connect(DB_PATH)
    try:
        tables = pd.read_sql(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name",
            conn,
        )
        if tables.empty:
            st.warning("数据库中暂无表")
            return
        names = ordered_table_names(list(tables["name"]))
        tab_labels = [tab_title(n) for n in names]
        tabs = st.tabs(tab_labels)
        for tab, tname in zip(tabs, names):
            with tab:
                st.markdown(f"**物理表名**：`{tname}`")
                st.caption(table_intro(tname))
                df = pd.read_sql_query(f"SELECT * FROM {tname}", conn)
                st.caption(f"共 **{len(df)}** 行 · 列数 {len(df.columns)}")
                st.dataframe(df, use_container_width=True, hide_index=True)
    finally:
        conn.close()


def main():
    st.set_page_config(page_title="企业财务智能体 Demo", layout="wide")
    _ensure_data()

    llm_ready = is_llm_configured()
    if llm_ready:
        st.sidebar.success("LLM：已配置 API")
    else:
        st.sidebar.warning("LLM：未配置 — 实验组为模板；问答规划为启发式。")

    demo_mode = st.sidebar.checkbox(
        "离线演示模式（跳过 LLM 润色与问答解读）",
        value=False,
        help="仅执行白名单 SQL + 规则；速度最快。",
    )
    mode = st.sidebar.radio("A/B 模式", ("treatment", "control"), horizontal=True)

    st.sidebar.markdown("---")
    st.sidebar.caption("可选：`pip install -e \".[crew]\"` · 强制跳过合议：`FINANCE_DEMO_SKIP_CREW=1`")

    module_label = st.sidebar.radio(
        "功能模块",
        MODULE_LABELS,
        label_visibility="visible",
    )
    module_key = MODULE_KEYS[MODULE_LABELS.index(module_label)]

    st.title("企业财务智能体 Demo（M0 Mock）")
    st.caption(f"当前模块：**{module_label}**")

    with st.expander("Agent 工作流（当前模块）", expanded=True):
        st.markdown(workflow_markdown(module_key))

    # —— 侧栏：各模块参数 —— #
    scenario = "EXC001"
    claim_id, category, amount, project_code = (
        "CLM-202603-HY-003312",
        "差旅费-住宿",
        2860.0,
        "PRJ-UNKNOWN",
    )
    matched_po, receipt_ok, skip_crew = "PO-1001", True, demo_mode
    pa, pb = "2026-02", "2026-03"

    if module_key == "recon":
        scenario = st.sidebar.selectbox("异常场景", ["EXC001", "EXC002", "EXC003"])
    elif module_key == "expense":
        claim_id = st.sidebar.text_input("claim_id", claim_id)
        category = st.sidebar.text_input("category", category)
        amount = st.sidebar.number_input("amount", value=float(amount))
        project_code = st.sidebar.text_input("project_code", project_code)
        matched_po = st.sidebar.text_input("matched_po", matched_po)
        receipt_ok = st.sidebar.checkbox("receipt_ok", value=True)
        skip_crew = st.sidebar.checkbox("跳过 CrewAI", value=demo_mode)
    elif module_key == "insight":
        pa = st.sidebar.text_input("对比期 A", pa)
        pb = st.sidebar.text_input("对比期 B", pb)

    # —— 主区内容 —— #
    if module_key == "source":
        _render_source_data()
        st.markdown("---")
        st.subheader("政策文件预览")
        if POLICIES_DIR.exists():
            for p in sorted(POLICIES_DIR.glob("*.md")):
                with st.expander(p.name):
                    st.markdown(p.read_text(encoding="utf-8"))

    elif module_key == "recon":
        if st.button("运行对账 Agent", type="primary"):
            t0 = time.perf_counter()
            if mode == "control":
                text, steps = _control_recon(scenario)
                hit = None
            else:
                if not demo_mode and not llm_ready:
                    st.info("未配置 LLM 时使用规则模板输出。")
                res = run_reconciliation_graph(scenario_id=scenario, demo_mode=demo_mode)
                text = res.get("report_markdown", "")
                steps = 5
                hit = scenario in text and (res.get("ground_truth_summary") or "") in text
            dt = time.perf_counter() - t0
            log_run("recon", mode, scenario, dt, steps, hit, {"demo_mode": demo_mode})
            st.markdown(text)
        with st.expander("无 API 时的预生成样例"):
            st.code(
                run_reconciliation_graph(scenario_id=scenario, demo_mode=True).get("report_markdown", ""),
                language="markdown",
            )

    elif module_key == "expense":
        if st.button("运行费控 Agent", type="primary"):
            t0 = time.perf_counter()
            if mode == "control":
                text, steps = _control_expense(claim_id, category, amount, project_code)
                hit = None
            else:
                if not demo_mode and not llm_ready:
                    st.info("未配置 LLM 时终审为模板。")
                res = run_expense_graph(
                    claim_id=claim_id,
                    category=category,
                    amount=amount,
                    project_code=project_code,
                    matched_po=matched_po,
                    receipt_ok=1 if receipt_ok else 0,
                    demo_mode=demo_mode,
                    skip_crew=skip_crew,
                )
                text = res.get("final_markdown", "")
                steps = 6 if res.get("council_output_json") else 4
                hit = "PRJ-UNKNOWN" in text and ("PRC-011" in text or "灰区" in text or "映射" in text)
            dt = time.perf_counter() - t0
            log_run(
                "expense",
                mode,
                claim_id,
                dt,
                steps,
                hit,
                {"demo_mode": demo_mode, "skip_crew": skip_crew},
            )
            st.markdown(text)

    elif module_key == "insight":
        st.subheader("① 周期对比报告（LangGraph）")
        if st.button("生成经营洞察报告", type="primary"):
            t0 = time.perf_counter()
            if mode == "control":
                text, steps = _control_insight()
                hit = None
            else:
                if not demo_mode and not llm_ready:
                    st.info("未配置 LLM 时为结构化模板。")
                res = run_insight_graph(period_a=pa, period_b=pb, demo_mode=demo_mode)
                text = res.get("report_markdown", "")
                steps = 5
                hit = ("6401" in text or "成本" in text) and (pb in text)
            dt = time.perf_counter() - t0
            log_run("insight", mode, f"{pa}_{pb}", dt, steps, hit, {"demo_mode": demo_mode})
            st.markdown(text)

        st.markdown("---")
        st.subheader("② 一键经营看板（黄金模板，可完全离线）")
        st.caption(
            "路由 template → 固定 widget 规划 → 批量白名单 SQL → 确定性绑数 → 规则审核 → 模板叙事。"
            " side 栏对比期 A/B 对此路径生效。"
        )
        if st.button("渲染模板看板", type="primary", key="insight_dash_tpl"):
            if mode == "control":
                st.info("对照组请用上方「周期对比报告」或源数据 Tab 查看原始 JSON。")
            else:
                with st.spinner("执行看板流水线…"):
                    dbundle = run_insight_dashboard(
                        entry="template",
                        period_a=pa,
                        period_b=pb,
                        demo_mode=demo_mode,
                    )
                ps = (dbundle.get("plan") or {}).get("plan_source", "")
                st.caption(f"规划来源：**{ps}**（constants = 黄金模板）")
                render_dashboard_bundle(dbundle)

        st.markdown("---")
        st.subheader("③ 经营数据问答（白名单 SQL + 可选看板并联）")
        st.caption(
            "根据自然语言选择/组合允许的查询；结果仅来自 Demo 库。示例："
            "「3 月和 2 月相比收入和成本怎么变？」「成本按项目拆一下」「有哪些演示异常场景？」"
            "勾选「同时输出看板」可并联同一规划下的 DashboardBundle。"
        )
        qa_output = st.radio(
            "回答形式",
            ("仅文字", "仅看板", "文字 + 看板"),
            horizontal=True,
            key="insight_qa_output",
        )
        output_mode_map = {"仅文字": "text", "仅看板": "dashboard", "文字 + 看板": "both"}
        question = st.text_area("提问", height=100, key="insight_question")
        if st.button("提交问题", key="insight_qa_btn"):
            om = cast(Literal["text", "dashboard", "both"], output_mode_map[qa_output])
            with st.spinner("规划查询并拉数…"):
                out = run_insight_qa(
                    question.strip(),
                    demo_mode=demo_mode,
                    period_a=pa,
                    period_b=pb,
                    output_mode=om,
                )
            st.markdown(out.get("answer_md", ""))
            db = out.get("dashboard_bundle")
            if db:
                st.markdown("---")
                st.subheader("问答驱动的看板")
                render_dashboard_bundle(db)
            with st.expander("执行明细（规划 + 行数）", expanded=False):
                st.json({"plan": out.get("plan"), "used_llm": out.get("used_llm")})
                for block in out.get("trace", []):
                    st.markdown(
                        f"**{block['query']}** · {block['params']} · {block['row_count']} 行"
                    )
                    st.dataframe(
                        pd.DataFrame(block.get("rows", [])),
                        use_container_width=True,
                        hide_index=True,
                    )

    st.markdown("---")
    st.caption("A/B 日志：`ab/runs/runs.jsonl`")


if __name__ == "__main__":
    main()
