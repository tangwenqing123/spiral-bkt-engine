# REPO_GUIDE — 仓库导读

> 目的：一份文件说清这个仓库有什么、怎么串起来、从哪里开始读。
> 更新：2026-12-22 由助手按仓库现状盘点生成；架构以 ARCHITECTURE_V3.md 为权威，本文只是地图。

---

## 一、这是什么项目

**Spiral BKT Engine**（前身 Virtual AI Tutor）：一个基于贝叶斯知识追踪（BKT）的自适应教学引擎。输入「主题 + 水平」，AI 生成教学大纲，然后逐概念「讲解 → 出题 → 判卷 → 更新掌握度」，全程落库、可出学习报告。

三种打开方式（同一套引擎，三个入口）：

| 入口 | 文件 | 用途 |
|---|---|---|
| Web API | `server.py`（FastAPI，端口 8080） | 浏览器/前端走这里 |
| MCP 工具 | `tutor_mcp_server.py` | 把教学能力暴露成 7 个工具给 AI 助手调用 |
| Python 库 | `tutor_engine.py` | `TutorEngine` 类，适配层，上面两个入口都包着它 |

快速开始（照 README）：

```bash
pip install -r requirements.txt
cp .env.example .env   # 填 LLM_API_KEY / LLM_BASE_URL / LLM_MODEL
python server.py       # http://localhost:8080
```

---

## 二、架构总览（V3：6 Agent + 1 Orchestrator）

```
                 ┌────────────────────┐
                 │  OrchestratorAgent  │  路由 / 会话状态 / 顺序协调 / 错误处理
                 └────────────────────┘
   ┌────────┬────────┬────────┬────────┬──────────┬───────────────┐
   ▼        ▼        ▼        ▼        ▼          ▼
Curriculum  Teaching Assessment Evaluation KnowledgeTracker StudentProfile
大纲+知识点  讲解+类比  出题      判卷+反馈   BKT掌握度      跨会话画像
+依赖图     +代码例   +干扰项   +补救建议   +路径推荐      +难度自适应
```

- 调 LLM 的 3 个：Curriculum / Teaching / Assessment（Evaluation 名义上属于此类，当前实现是纯字符串比对，未走 LLM）
- 纯算法的 3 个：KnowledgeTracker（BKT）、StudentProfile（统计）、Evaluation（现状）
- 统一接口：`agents/base_agent.py` 的 `BaseAgent.process(AgentContext)`，结果都写进 `context.agent_results["<agent名>"]`

---

## 三、一次完整教学流程的数据流

以「创建会话 → 讲解 → 答题」为例（对照 `server.py` 与 `agents/orchestrator_agent.py`）：

```
POST /api/tutor/start {topic, level}
  server.py → TutorEngine.start_session() → OrchestratorAgent
    → CurriculumAgent 生成大纲 + 提取知识点 + 构建依赖图
    → 落库 storage.save_session / save_concepts
  返回 session_id + concepts[]

POST /api/tutor/teach {session_id}
  → TeachingAgent 讲解 + AssessmentAgent 出题（可并行）
  返回 explanation + question + choices

POST /api/tutor/answer {session_id, concept_id, answer}
  → EvaluationAgent 判卷 → KnowledgeTrackerAgent 更新掌握度（BKT）
  → storage.record_answer + update_concept_mastery + after_answer_update_review
  返回 is_correct + feedback + new_mastery + next_action
  （答错 3 次 → 阈值降到 0.6；5 次 → 警告）

GET /api/report?session_id=…
  → 从库聚合出 summary / strengths / weaknesses / knowledge_graph
```

---

## 四、文件地图

### 运行时核心（Python）

| 文件 | 行数 | 说明 |
|---|---|---|
| `server.py` | 460 | FastAPI 入口；路由清单见本文第七节 |
| `agents/orchestrator_agent.py` | 604 | 调度中心，核心逻辑都在 start/teach/answer 三条链上 |
| `agents/student_profile_agent.py` | 474 | 跨会话画像 + 自适应难度 |
| `agents/curriculum_agent.py` | 188 | 大纲生成、知识点提取、依赖图 |
| `agents/assessment_agent.py` | 122 | 出题（实际实现：四选一 + 判断两种，无填空/代码题） |
| `agents/teaching_agent.py` | 114 | 讲解、类比、代码示例（讲解由 LLM 生成，含代码示例） |
| `agents/knowledge_tracker_agent.py` | 92 | 包装 `bkt_engine.BKTTracker` 做追踪与推荐 |
| `agents/evaluation_agent.py` | 45 | 判卷 + 反馈（当前实现：答案字符串比对；V3 文档所称「开放题走 LLM」未落地） |
| `agents/base_agent.py` | 29 | `BaseAgent` + `AgentContext` 统一接口 |
| `tutor_engine.py` | 583 | 适配层：`start_session / teach_concept / evaluate_answer / get_session_state / resume_session`（`teach / answer / get_state` 是别名） |
| `storage.py` | 1208 | SQLite 持久化，8 张表，函数式 API（见第六节） |
| `bkt_engine.py` | 129 | BKT 纯算法，零依赖（见第五节） |
| `agent.py` | 171 | V1 遗留：LLM 封装 + 单文件 StateGraph 版 `generate_syllabus / generate_lesson`；`get_llm()` 至今仍被各 Agent 共用 |
| `tutor_mcp_server.py` | 160 | MCP server：7 个 tutor_* 工具 |

### 前端 `static/`

| 文件 | 对应路由 | 内容 |
|---|---|---|
| `login.html` | `/login` | 注册/登录 |
| `index.html` + `script.js` + `style.css` | `/` | 仪表盘（统计卡片、会话列表）+ 教学交互 + 知识图谱 |
| `report.html` + `report.css` | `/report` | 学习报告 + Chart.js 趋势图 |
| `marked.min.js` / `highlight.min.js` / `github-dark.min.css` / `chart.umd.min.js` | — | 第三方库本地副本（Markdown 渲染 / 代码高亮 / 图表） |

### 工程配套

| 文件 | 说明 |
|---|---|
| `requirements.txt` | 运行依赖（langgraph / fastapi / mcp / langchain-openai…）+ 测试依赖（pytest、pytest-asyncio） |
| `.env.example` | LLM 配置模板：`LLM_API_KEY / LLM_BASE_URL / LLM_MODEL`（默认 DeepSeek，模型默认 `deepseek-v4-flash`） |
| `Dockerfile` | `python:3.11-slim`，端口 8080，带 `/health` 健康检查 |
| `.gitignore` | `.env`、`sessions_db/`（数据库不入库）、`__pycache__` |
| `.env` / `sessions_db/` | 本地生成，**不入库**；`sessions_db/.gitkeep` 例外 |

---

## 五、BKT 算法速览（bkt_engine.py）

每个知识点维护一个「已掌握概率」P(L)，四参数：

| 参数 | 默认 | 含义 |
|---|---|---|
| `p_init` | 0.3 | 初始掌握概率 |
| `p_transit` | 0.1 | 每次观测后未掌握→掌握的学习转移 |
| `p_slip` | 0.05 | 已掌握但答错（失误） |
| `p_guess` | 0.1 | 未掌握但猜对（猜测） |

答对/答错各走一条贝叶斯后验更新，再加学习转移，夹在 [0,1]。掌握判定阈值默认 **0.8**（`is_mastered`）。支持按知识点、按次传参覆盖（`{"P_init": …, "P_learn": …, "P_slip": …, "P_guess": …}`，仅本次生效）。

---

## 六、数据层（storage.py，SQLite → sessions_db/tutor.db）

| 表 | 存什么 |
|---|---|
| `users` | 账号：用户名 + 密码哈希 |
| `sessions` | 教学会话：topic、level、current_index、status |
| `concepts` | 会话下的知识点：mastery、mastery_history、依赖关系 |
| `answers` | 每次答题记录：concept_id、is_correct |
| `profiles` | 用户画像：总概念数、平均掌握度、suggested_P_init |
| `knowledge_graph` | 主题内概念依赖边 |
| `reviews` | 间隔复习：interval_days、error_streak |
| `auth_tokens` | 登录态 token（可撤销、可清理过期） |

常用函数按用途分组：会话（`save/load/list/delete_session`）、知识点（`save_concept / update_concept_mastery`）、答题（`record_answer / get_session_answers`）、认证（`create_user_with_password / verify_password / create_token`）、复习（`get_due_reviews / after_answer_update_review`）。

---

## 七、对外接口面

### Web API（server.py）

| 方法 路径 | 用途 |
|---|---|
| `GET /health` | 健康检查 |
| `POST /api/auth/register` `login` `logout`，`GET /api/auth/user` | 账号体系 |
| `POST /api/tutor/start` `teach` `answer`，`GET /api/tutor/state` `sessions`，`POST /api/tutor/resume` | 教学主链路（核心四路由已强制鉴权） |
| `GET /api/report` | 学习报告 |
| `GET /api/reviews/due` `pending` | 间隔复习 |
| `POST /api/syllabus` `lesson` | V1 遗留接口（`agent.py` 直连 LLM，未走多智能体） |
| `GET /` `/login` `/report` | 静态页 |

### MCP 工具（tutor_mcp_server.py）

`tutor_start` / `tutor_teach` / `tutor_answer` / `tutor_state` / `tutor_list_sessions` / `tutor_resume` / `tutor_generate_syllabus`

### 测试口径（TESTING.md）

```bash
python -m pytest tests/ -v --ignore=tests/test_tutor_mcp.py   # 全量（排除口径是 TESTING.md 原文，勿改）
pytest tests/agents/test_orchestrator.py -v                   # 单跑示例
```

21 个测试文件分四层（纯逻辑单测 → mock LLM 集成 → curl 手动 → 浏览器验收，详见 TESTING.md）。**实测口径（2026-12-22）：115 个测试函数全量通过**；TESTING.md 正文里的「55 + 25」是旧分层计数，偏少，以实测为准。

环境注意（2026-12-22 实踩）：async 测试依赖 pytest-asyncio，且本机 `pip` 归 Python 3.11、`python` 归 3.14——装包必须用 `python -m pip`，装错环境会出现「58 failed 全是 async」的假故障。

---

## 八、文档演进史（哪些是现行、哪些是存档）

```
V1 单体（agent.py 单文件 StateGraph）        → ARCHITECTURE.md        + PROMPT_CLAUDE.md
V2                                          → ARCHITECTURE_V2.md     + PROMPT_CLAUDE_V2.md
V2.5                                        → ARCHITECTURE_V2_5.md   + PROMPT_CLAUDE_V2_5.md
V3 多智能体（现行，唯一权威）                 → ARCHITECTURE_V3.md     + PROMPT_CLAUDE_V3_STEP{1,2,3,6}.md
```

| 文档 | 定位 |
|---|---|
| `ARCHITECTURE_V3.md` | **现行架构权威**：为什么拆多智能体、职责矩阵、实施计划 |
| `TESTING.md` | 测试口径权威 |
| `AGENTS.md` | 协作规则（完成定义、硬边界）；`.trae.md` 是 TRAE 历史配置，冲突时以 AGENTS.md 为准 |
| `PROMPT_CLAUDE*.md` ×8 | 当时驱动 Claude Code 写代码的任务提示词，纯过程存档 |
| `IMPLEMENT.md` / `TEMPLATE.md` | 项目起点：参考 `01-web-research-agent` 模板的实施说明 |
| `article_1_architecture.md` | 公众号文章草稿《从单体到 7 智能体》（记的 7 = 6 专业 Agent + Orchestrator，与架构文档口径一致） |

---

## 九、建议阅读路径

**想看懂架构**：`README.md` → `ARCHITECTURE_V3.md` → `AGENTS.md`
**想看懂代码**（按依赖从浅到深）：`bkt_engine.py` → `agents/base_agent.py` → 各专业 Agent → `agents/orchestrator_agent.py` → `tutor_engine.py` → `server.py` → `storage.py`
**想跑起来**：`.env.example` → `server.py` → `TESTING.md` 第三层 curl 清单
**想知道改动规则**：`AGENTS.md`（动手前 ≤5 行计划、完成定义、tests/ 只加不删）
