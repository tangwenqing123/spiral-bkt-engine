# 从单体到7智能体：我用3周把一个教学系统重构成了多Agent架构

> 一个人用AI干一个团队的活 · 星辰

---

## 一、故事背景

我有一个人项目叫 Virtual AI Tutor，输入"Python基础"、"beginner"水平，AI 自动生成教学大纲，然后逐概念教学、出题、判卷、追踪掌握度。

最开始，它长这样：

```python
# tutor_engine.py — 一个文件干完所有事
def teach(self, session_id):
    call_llm("生成讲解")          # 教学
    call_llm("出一道题")          # 出题
    update_bkt()                  # 知识追踪
    save_to_json()                # 持久化
    return result
```

一个 Python 类，300行，把教学、出题、判卷、知识追踪、持久化全塞在一起。

**当时没觉得有什么问题**——项目小嘛，能跑就行。

直到有一天我想加一个新功能："根据学生历史错题自动调整教学难度"。

我打开 `tutor_engine.py`，看着那个 300 行的 `start_session()` 方法，愣了半天不知道从哪里下手。因为：

- 加难度调整 → 要改判卷逻辑
- 改判卷逻辑 → 怕改崩教学流程
- 教学流程和出题共用一个 LLM prompt → 改了教学就影响出题

**一个2000行的小项目，已经出现了大架构病。**

---

## 二、为什么拆成多智能体？

当时我有几个选择：

| 方案 | 成本 | 风险 |
|------|------|------|
| 继续往里塞 | 0 | 代码最终变成屎山 |
| 微服务拆进程 | 高 | 一个人扛不住 |
| **多Agent拆类** | **低** | **低** |

我选了第三个。核心思路很简单：

> 把一个大系统，切成几个互不依赖的小系统。每个小系统只回答一个问题。

问题是这么切的：

```
整个教学系统 = 几个独立问题

问题A：怎么设计课程？      → CurriculumDesignAgent
问题B：怎么讲解知识点？    → TeachingAgent
问题C：怎么出题考你？      → AssessmentAgent
问题D：怎么判卷给反馈？    → EvaluationAgent
问题E：怎么追踪掌握度？    → KnowledgeTrackerAgent
问题F：怎么了解学生？      → StudentProfileAgent
问题G：怎么调度上面6个？   → OrchestratorAgent
```

**每个 Agent 是一个 Python 文件，实现同一个接口。**

---

## 三、统一接口设计

```python
@dataclass
class AgentContext:
    session_id: str          # 会话ID
    request_type: str        # "teach" | "assess" | "evaluate" | ...
    input_data: dict         # 请求参数
    agent_results: dict      # {agent_name: result}，只累加不覆盖
    state: dict              # 会话状态

class BaseAgent(ABC):
    @abstractmethod
    async def process(self, context: AgentContext) -> AgentContext:
        """处理请求，写结果到 context.agent_results，返回 context"""
```

这个设计借鉴了 **Actor 模型**的思路——每个 Agent 是独立的 Actor，通过统一的 Context 通信，互不感知对方存在。

好处：

```
✅ 可替换：KnowledgeTrackerAgent 可以换成深度知识追踪 DKT，接口不变
✅ 可编排：Orchestrator 不需要知道 Agent 内部细节
✅ 可测试：每个 Agent 的测试都一样 → 构造输入 → 调 process → 验证输出
```

---

## 四、Orchestrator 怎么调度？

```python
# Orchestrator 路由表

"start_session"  →  CurriculumAgent       → 生成大纲、提取知识点
                    KnowledgeTrackerAgent  → 初始化BKT

"teach"          →  TeachingAgent          → 生成讲解
                    AssessmentAgent        → 生成题目

"answer"         →  EvaluationAgent       → 判卷
                    KnowledgeTrackerAgent  → 更新BKT、推进进度

"get_state"      →  KnowledgeTrackerAgent  → 返回当前掌握度
```

每个请求进来，Orchestrator 按顺序调对应的 Agent，把结果聚合返回。**Agent 之间不直接调用，只通过 Context 传数据。**

---

## 五、拆完后发生了什么变化？

### 1. 可测试性从0到100

```
拆之前：测试=启动服务器+curl，一次完整测试25秒
拆之后：
  纯逻辑Agent（BKT/判卷） → 0.03秒跑完7个测试
  mock LLM的Agent          → 0.8秒跑完6个测试
  完整编排                  → 1.15秒跑完12个测试
```

每改一行代码，10秒内就能得到反馈。

### 2. 每个Agent的prompt独立优化

```
TeachingAgent:     "你是一位善于用生活类比解释复杂概念的导师..."
AssessmentAgent:   "你是一位考试出题专家，擅长设计不同难度梯度的选择题..."
CurriculumAgent:   "你是一位顶级课程设计专家..."
```

不再共享一个 SystemMessage。

### 3. 加新功能不再恐惧

想加"间隔复习" → 新建一个 `reviews` 表 + 改 `after_answer_update_review()` 函数。
想加"错误率检测" → 在 `StudentProfileAgent` 加一个 `check_error_rate` 方法。

**不需要动任何已有 Agent。**

---

## 六、一些踩过的坑

### 坑1：Agent 粒度切太细

一开始我想把 TeachingAgent 再拆成 "举例Agent"、"类比Agent"、"代码生成Agent"。

后来发现：
- LLM 一次调用就能完成所有教学任务
- 拆太细反而多了多次 API 调用
- 每个 Agent 多一次网络开销（5-15秒）

**结论：粒度以"一次 LLM 调用"为单位，不是以"一个功能点"为单位。**

### 坑2：测试不要依赖真实 LLM

一开始测试里直接调 DeepSeek API，结果：
- 跑一次测试等 30 秒
- API key 用完限流
- 网络波动导致测试不稳定

**解决方案：所有调 LLM 的测试都用 `unittest.mock`，只测编排逻辑，不测 LLM 输出质量。**

---

## 七、最终成果

| 指标 | 拆前 | 拆后 |
|------|------|------|
| 核心代码量 | 1个文件 300行 | 8个文件 1500行 |
| 测试数 | 0 | 107 |
| 单次测试耗时 | 25s | 0.2-8s |
| 功能数 | 4 | 14+ |
| 架构耦合度 | 高 | 低 |
| 加新功能成本 | 高（怕改崩） | 低（加Agent即可） |

---

## 八、总结

多智能体架构不是银弹，但它解决了一个真实问题：**让你的代码在变大的过程中，仍然可控。**

核心原则：
1. **按职责切分，不是按功能切分**
2. **统一通信接口，Agent互不感知**
3. **纯逻辑部分单独测试，LLM部分mock测试**
4. **编排层只路由不包含业务逻辑**

这个项目完整代码在：[github.com/tangwenqing123/virtual-ai-tutor](https://github.com/tangwenqing123/virtual-ai-tutor)

---

*关注「蓝桉已遇释怀」，后续还有 BKT算法详解、间隔复习实战、一个人项目管理的真实记录。*
