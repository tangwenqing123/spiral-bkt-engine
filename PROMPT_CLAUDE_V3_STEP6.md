# 给 Claude Code 的指令 — V3 多智能体 Step 6：接入现有系统

> 前置条件：Step 1-5 已完成，OrchestratorAgent 可运行

## 目标

将现有的 `tutor_engine.py` 改造为 OrchestratorAgent 的封装层。不改动 `server.py` 和 `tutor_mcp_server.py`，确保所有现有 API 端点和 MCP 工具保持原样。

## 设计原则

`tutor_engine.py` 的对外接口**不能变**。所有现有 API 调用的方法名、参数、返回值必须完全一致。

## 要求

### 1. 改造 tutor_engine.py

原有方法调用关系保持不变，但内部实现改为走 Orchestrator：

```
旧实现：TutorEngine.xxx() → 直接调 LLM + BKT
新实现：TutorEngine.xxx() → 构造 AgentContext → orchestrator.process(ctx) → 取结果返回
```

| 旧方法 | 新实现 |
|--------|--------|
| `start_session(topic, level)` | → 调 orchestrator `"start_session"` → 返回 session_id, concepts, mastery, syllabus |
| `teach(session_id)` | → 调 orchestrator `"teach"` → 返回 concept_id, concept_name, explanation, question, choices, correct_answer, hint, mastery, current_index, total_concepts |
| `answer(session_id, concept_id, answer)` | → 调 orchestrator `"answer"` → 返回 correct, correct_answer, feedback, mastery, is_mastered, recommended_action, next_concept, current_index, total_concepts |
| `get_state(session_id)` | → 调 orchestrator `"get_state"` → 返回 session_id, topic, level, status, current_index, total_concepts, concepts[], mastery |
| `resume_session(session_data)` | → 调 orchestrator `"restore_session"` → 返回 session_id, concepts, mastery, current_index, total_concepts, status |

### 2. 保持的契约（不能改）

- 所有方法的**参数名、类型、顺序**不变
- 所有方法的**返回 dict 的字段名**不变（前端 script.js 依赖这些字段名）
- `$tutor_engine` 模块变量（engine = TutorEngine()）保持不变
- `tutor_mcp_server.py` 不需要任何修改
- `server.py` 不需要任何修改

### 3. 新建 tests/test_tutor_engine_adapter.py

验证 tutor_engine.py 的旧接口在新实现下是否正常工作：

- test_start_session → 返回格式正确
- test_teach → 返回格式正确
- test_answer_correct → 答对反馈
- test_answer_wrong → 答错反馈
- test_get_state → 状态格式
- test_resume_session → 恢复后状态正确
- test_session_not_found → 错误处理

用 mock 代理到 orchestrator，不调真实 LLM。

### 4. 验证方式

```bash
# 1. 单元测试
python -m pytest tests/test_tutor_engine_adapter.py -v

# 2. 旧测试仍通过（如果 test_tutor_mcp.py 存在且不依赖真实 LLM）
python -m pytest tests/test_tutor_mcp.py -v

# 3. 全部 Agent 测试仍通过
python -m pytest tests/agents/ -v
```

## 不能做的

- 不要改 server.py、tutor_mcp_server.py、agent.py
- 不要改 static/ 下的文件
- 不要改 storage.py、bkt_engine.py
