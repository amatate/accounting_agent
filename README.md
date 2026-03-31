# 企业财务智能体 Demo

面向产品演示的 **M0 Mock 数据** 方案：LangGraph 主编排、LangChain Tools / 政策检索、费控灰区场景下 CrewAI 多角色合议。

## 快速开始

```bash
cd /path/to/accounting_agent
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e .
cp .env.example .env
# 填入 API：`OPENAI_API_KEY` 或 `LLM_API_KEY`；兼容网关请设置 `OPENAI_BASE_URL`（或 `LLM_BASE_URL`）。
# 默认 Streamlit **启用** LLM（不勾选「离线演示模式」时，Demo1/2/3 的实验组均会调用模型润色）。
# 未配置 Key 时实验组自动降级为规则模板，侧边栏会有提示。
#
# 可选合议（CrewAI 依赖较重，默认不安装；失败时请仅使用默认 fallback）：
#   pip install -e ".[crew]"
#
# 强制跳过 Crew 调用（即使已安装）：
#   export FINANCE_DEMO_SKIP_CREW=1

streamlit run src/fin_demo/app/streamlit_app.py
```

浏览器打开 Streamlit 提示的地址。若现场无网或 API 限流，可勾选侧栏 **离线演示模式** 跳过一切 LLM。

## 仓库结构

- `data/demo/`：SQLite 种子与说明
- `data/policies/`：费控制度片段（**中文文件名** `.md`，RAG）
- `src/fin_demo/graphs/`：三条 LangGraph 工作流
- `src/fin_demo/tools/`：Mock 采购 / 金蝶 / 汇联易 + 只读 SQL
- `ab/runs/`：A/B 记录（jsonl，默认 gitignore）

## 文档

- [docs/PRD.md](docs/PRD.md)
- [docs/demo-script.md](docs/demo-script.md)

## 阶段说明

- **M0（本仓库）**：Mock 数据与预置异常，不连接生产系统。
- **M1**：对接自研采购、金蝶、汇联易只读接口或日文件，仍人工终审。
