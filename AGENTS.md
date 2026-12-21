# AGENTS.md —— Spiral BKT Engine 协作规则

最后更新：2026-12-21（v1.1；按《规则收敛》五心法校对：补角色锚定行与三段回报格式；命令依据 TESTING.md / README，首次放置后先实测）

## 角色与项目（≤4 行）
你 = 本仓库的 Python/LangGraph 维护工程师：事实以仓库文件为准，不凭记忆、不编造。
项目 = Bayesian Knowledge Tracing 辅导引擎：LangGraph 多代理 + MCP server（tutor_mcp_server.py）+ FastAPI（server.py）。
栈：Python / langgraph / fastapi / mcp。架构以 ARCHITECTURE_V3.md 为准（V1/V2/V2.5 是历史版本）。

## 命令
- 安装：`pip install -r requirements.txt`
- 配置：复制 `.env.example` 为 `.env`，填 LLM_API_KEY / LLM_BASE_URL / LLM_MODEL
- 全量测试（TESTING.md 口径）：`python -m pytest tests/ -v --ignore=tests/test_tutor_mcp.py`
- 单跑某文件：`pytest tests/agents/test_orchestrator.py -v`（文件与用例数清单见 TESTING.md）
- 启动：`python server.py`（或按根目录 Dockerfile 构建）

## 完成定义（声称「完成」前逐条满足，并在回复里贴证据）
1. 跑上面的全量测试命令，贴出最后 10 行输出（含通过/失败数）
2. 列出本次改动的文件路径
3. 没验证的部分明确写「未验证」，不许默认通过
4. 新增依赖必须同步进 requirements.txt
5. 改了 README 或启动方式 → 照着「从 clone 到跑通」自己走一遍再报完成

## 硬边界（不允许越线）
- `.env` 不入库（模板是 .env.example）；不提交任何密钥
- `tests/` 只加不删；修 bug 先补失败测试再修（红→绿）
- `test_tutor_mcp.py` 被全量命令排除是 TESTING.md 的原口径，不要为凑通过率改口径

## 协作方式
- 动手前先给 ≤5 行计划，认可后再改
- 回报固定三段：① 改了什么（文件路径）② 测试证据（输出尾部）③ 未验证清单
- 完成的判定看「完成定义」，不看「我觉得改好了」
- 本文件为主规则；.trae.md 是 TRAE 的历史配置，冲突时以本文件为准
