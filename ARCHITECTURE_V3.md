# Virtual AI Tutor — Stage 3：多智能体架构升级

> 目标：将单体 TutorEngine 拆解为 6 个专业 Agent + 1 个 Orchestrator，实现职责分离、独立可测、可并行执行、可扩展的多智能体教学系统。

---

## 一、为什么升级为多智能体？

| 问题 | 现在（单体） | 升级后（多智能体） |
|------|-------------|-------------------|
| 职责耦合 | `TutorEngine` 身兼课程设计、教学、出题、判卷、追踪 | 每个 Agent 一个职责，单一，可独立测试 |
| Prompt 混杂 | 教学、出题、判卷共享 SystemMessage | 每个 Agent 有自己的专业 Prompt |
| 无法并行 | 生成大纲→提取知识点→教学→出题，全串行 | CurriculumAgent 可先跑，Teaching+Assessment 可并行 |
| 扩展性差 | 加"代码演示"或"举例子"要改核心类 | 加新 Agent 只需注册到 Orchestrator |
| 测试困难 | 测教学必须连带 BKT 初始化 | 每个 Agent 可 mock 输入独立测试 |

---

## 二、最终架构（6 Agent + 1 Orchestrator）

```
┌─────────────────────────────────────────────────────┐
│                    OrchestratorAgent                 │
│  • 路由请求到对应 Agent                              │
│  • 维护会话状态（session_id ↔ agents_data）           │
│  • 协调 Agent 执行顺序                                │
│  • 错误处理 / 重试 / 超时                             │
└──┬───────┬───────┬───────┬───────┬───────┬─────────┘
   │       │       │       │       │       │
   ▼       ▼       ▼       ▼       ▼       ▼
┌─────┐ ┌─────┐ ┌─────┐ ┌─────┐ ┌─────┐ ┌─────────┐
│课程  │ │教学  │ │出题  │ │判卷  │ │知识  │ │学生画像 │
│设计  │ │讲解  │ │评估  │ │反馈  │ │追踪  │ │Profile  │
│Agent │ │Agent │ │Agent │ │Agent │ │Agent │ │Agent    │
└─────┘ └─────┘ └─────┘ └─────┘ └─────┘ └─────────┘
```

### Agent 职责矩阵

| Agent | 职责 | 输入 | 输出 | 是否调用 LLM |
|-------|------|------|------|-------------|
| **CurriculumDesignAgent** | 生成教学大纲、提取知识点、构建概念依赖图 | `topic`, `level` | `syllabus`, `concepts[]`, `dependency_graph` | ✅ |
| **TeachingAgent** | 生成概念讲解内容、生活类比、代码示例 | `concept`, `level`, `history` | `explanation`, `analogy`, `code_example` | ✅ |
| **AssessmentAgent** | 生成考题（选择/判断/填空）、正确答案、干扰项、难度标签 | `concept`, `level`, `previous_performance` | `question`, `choices[]`, `correct_answer`, `difficulty` | ✅ |
| **EvaluationAgent** | 判卷（含开放性答案评估）、生成个性化反馈、补救建议 | `question`, `correct_answer`, `user_answer` | `is_correct`, `feedback`, `remedial_suggestion` | ✅（开放性） |
| **KnowledgeTrackerAgent** | BKT 状态管理、掌握度计算、推荐下一知识点、学习路径优化 | `concept_id`, `is_correct`, `current_mastery` | `new_mastery`, `is_mastered`, `next_action`, `recommended_concept` | ❌ 纯算法 |
| **StudentProfileAgent** | 学习偏好建模、跨会话历史分析、自适应难度调整 | `session_history[]`, `performance_pattern` | `profile`, `recommended_level`, `learning_style` | ❌ 统计为主 |

### 统一 Agent 接口

```python
class BaseAgent(ABC):
    """所有 Agent 的基类"""
    
    name: str                     # Agent 名称，如 "curriculum_design"
    description: str              # 功能描述
    
    @abstractmethod
    async def process(self, context: AgentContext) -> AgentContext:
        """处理请求，返回更新后的 context"""
        pass

    def get_capabilities(self) -> list[str]:
        """返回该 Agent 的能力标识列表"""
        return [self.name]
```

### 统一通信格式

```python
@dataclass
class AgentContext:
    session_id: str               # 会话ID
    request_type: str             # 请求类型，如 "generate_syllabus" | "teach" | "assess" | ...
    input_data: dict              # 具体请求参数
    agent_results: dict[str, Any] # {agent_name: result}，各 Agent 的输出汇集到这里
    state: dict                   # 会话状态（current_index, concepts, mastery 等）
    metadata: dict                # 追踪/日志信息
```

### Agent 间调用流程

```
用户请求 "教线性回归"

Orchestrator:
  1. CurriculumDesignAgent.process(context)
     → context.agent_results["curriculum"] = {syllabus, concepts[]}
  
  2. TeachingAgent.process(context)
     → context.agent_results["teaching"] = {explanation, examples}
  
  3. AssessmentAgent.process(context)    ← 可并行 with teaching
     → context.agent_results["assessment"] = {question, choices}
  
  4. 聚合结果返回给用户

用户提交答案:
  Orchestrator:
    5. EvaluationAgent.process(context)
       → context.agent_results["evaluation"] = {is_correct, feedback}
    
    6. KnowledgeTrackerAgent.process(context)
       → context.agent_results["tracker"] = {new_mastery, next_action}
```

---

## 三、分阶段实施计划

### 阶段1：基础设施 + 4 Agent（核心功能提取）

**目标**：不改变功能，只重构结构。确保现有 MCP/Web/测试全部能跑。

**改动清单**：

```
virtual-ai-tutor/
├── agents/                          ← 新增
│   ├── __init__.py                  ← Agent 注册
│   ├── base_agent.py               ← BaseAgent + AgentContext
│   ├── curriculum_agent.py         ← CurriculumDesignAgent
│   ├── teaching_assessment_agent.py ← TeachingAssessmentAgent（合并）
│   ├── knowledge_tracker_agent.py  ← KnowledgeTrackerAgent
│   └── orchestrator_agent.py       ← OrchestratorAgent
├── tutor_engine.py                 ← 重写为 Orchestrator 的封装
├── bkt_engine.py                   ← 保持不变
├── storage.py                      ← 保持不变
├── server.py                       ← 不动（用 tutor_engine 的接口）
├── tutor_mcp_server.py             ← 不动
├── agent.py                        ← 不动（保留原函数供过渡）
├── tests/
│   ├── test_base_agent.py          ← 新增
│   ├── test_curriculum_agent.py    ← 新增
│   ├── test_teaching_assessment.py ← 新增
│   ├── test_knowledge_tracker.py   ← 新增
│   └── test_orchestrator.py        ← 新增
├── ARCHITECTURE_V3.md              ← 本文档
└── PROMPT_CLAUDE_V3_*.md           ← 给Claude Code的提示词
```

### 阶段2：分拆为 5 Agent

- TeachingAssessmentAgent → TeachingAgent + AssessmentAgent + EvaluationAgent
- 每个 Agent 独立 Prompt

### 阶段3：增加 StudentProfileAgent

- 跨会话学习分析
- 自适应难度
- 学习风格推荐

---

## 四、逆向兼容保证

升级过程中保证：
1. `server.py` 对外 API 不变（所有现有端点保持响应格式）
2. `tutor_mcp_server.py` 的 MCP 工具不变
3. `storage.py` 的 JSON 格式不变
4. `bkt_engine.py` 的 BKT 计算不变
5. 前端 `static/` 完全不动

---

## 五、测试策略

| 层级 | 测试方式 | 示例 |
|------|---------|------|
| **单元测试** | 每个 Agent 独立测试，mock LLM | `test_curriculum_agent.py: test_parse_concepts()` |
| **集成测试** | Agent 间通信测试 | `test_orchestrator.py: test_full_session_flow()` |
| **逆向兼容** | 旧接口不变 | `test_tutor_mcp.py` 保持通过 |
| **人工验证** | 启动 server.py 手动测试 | Web 界面操作 + curl |

每个 Agent 的单元测试模式：
```python
# 不调 LLM，用 mock 或固定输入
def test_curriculum_parse_concepts():
    agent = CurriculumDesignAgent()
    context = AgentContext(session_id="test", ...)
    result = agent.process(context)
    assert "concepts" in result.agent_results["curriculum"]
```

---

## 六、项目目录最终结构

```
virtual-ai-tutor/
├── agents/                    # 多智能体核心
│   ├── __init__.py
│   ├── base_agent.py
│   ├── orchestrator_agent.py
│   ├── curriculum_agent.py
│   ├── teaching_agent.py           # 阶段2拆分
│   ├── assessment_agent.py         # 阶段2拆分
│   ├── evaluation_agent.py         # 阶段2拆分
│   ├── knowledge_tracker_agent.py
│   └── student_profile_agent.py    # 阶段3
├── agent.py                   # LLM 封装（可保留或搬进 agents/）
├── tutor_engine.py            # 过渡用，最终可简化
├── bkt_engine.py              # 不变
├── storage.py                 # 不变
├── server.py                  # 不变
├── tutor_mcp_server.py        # 不变
├── static/                    # 不变
├── tests/
│   ├── test_bkt_engine.py
│   ├── test_storage.py
│   ├── test_tutor_mcp.py
│   ├── test_agents/              # 新增
│   │   ├── test_base_agent.py
│   │   ├── test_curriculum.py
│   │   ├── test_teaching_assessment.py
│   │   ├── test_knowledge_tracker.py
│   │   └── test_orchestrator.py
│   └── conftest.py               # mock LLM fixtures
├── .env
├── requirements.txt
└── ARCHITECTURE_V3.md
```
