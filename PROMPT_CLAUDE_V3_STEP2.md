# 给 Claude Code 的指令 — V3 多智能体 Step 2：KnowledgeTrackerAgent

> 前置条件：Step 1 已完成（agents/base_agent.py + AgentContext 已就绪）

## 目标

将现有的 `BKTTracker`（bkt_engine.py）包装为 KnowledgeTrackerAgent，使其符合 BaseAgent 接口，并可独立单元测试。

## 前置阅读

- `agents/base_agent.py` — BaseAgent 接口
- `bkt_engine.py` — BKT 核心算法（不变）

## Step 2.1：创建 agents/knowledge_tracker_agent.py

要求：
- 继承 BaseAgent
- 内部使用 `BKTTracker` 实例
- 无需调 LLM，纯算法
- 管理一组 session 的 BKT 状态

```python
from __future__ import annotations
from typing import Any

from agents.base_agent import BaseAgent, AgentContext
from bkt_engine import BKTTracker


class KnowledgeTrackerAgent(BaseAgent):
    """知识追踪 Agent：BKT 状态管理 + 掌握度计算 + 路径推荐"""
    
    name = "knowledge_tracker"
    description = "管理每个概念的BKT掌握度，推荐下一学习步骤"
    
    def __init__(self):
        # {session_id: BKTTracker}
        self._trackers: dict[str, BKTTracker] = {}
    
    def _get_tracker(self, session_id: str) -> BKTTracker:
        """获取或创建 session 的 BKT tracker"""
        if session_id not in self._trackers:
            self._trackers[session_id] = BKTTracker()
        return self._trackers[session_id]
    
    async def process(self, context: AgentContext) -> AgentContext:
        req = context.request_type
        sid = context.session_id
        tracker = self._get_tracker(sid)
        
        if req == "init_concepts":
            # 初始化概念列表
            concepts = context.input_data.get("concepts", [])
            for c in concepts:
                tracker.init_concept(c["concept_id"])
            context.agent_results[self.name] = {
                "mastery": tracker.get_all_mastery(),
                "concept_count": len(concepts),
            }
        
        elif req == "update_mastery":
            # 更新掌握度
            concept_id = context.input_data["concept_id"]
            is_correct = context.input_data["is_correct"]
            new_mastery = tracker.update(concept_id, is_correct)
            is_mastered = tracker.is_mastered(concept_id)
            
            # 判断是否应该推进
            total_concepts = len(context.state.get("concepts", []))
            current_index = context.state.get("current_index", 0)
            recommended_action = "continue"
            
            if is_mastered or new_mastery >= 0.8:
                if current_index + 1 < total_concepts:
                    recommended_action = "next"
                else:
                    recommended_action = "completed"
            
            context.agent_results[self.name] = {
                "concept_id": concept_id,
                "new_mastery": new_mastery,
                "is_mastered": is_mastered,
                "recommended_action": recommended_action,
                "all_mastery": tracker.get_all_mastery(),
            }
        
        elif req == "get_state":
            context.agent_results[self.name] = {
                "mastery": tracker.get_all_mastery(),
                "is_mastered": {
                    cid: tracker.is_mastered(cid)
                    for cid in tracker.get_all_mastery()
                },
            }
        
        elif req == "restore":
            # 从存储恢复 BKT 状态
            saved_mastery = context.input_data.get("mastery", {})
            concepts = context.input_data.get("concepts", [])
            for c in concepts:
                cid = c["concept_id"]
                # tracker.init_concept(cid) 默认 P_init=0.3
                tracker.init_concept(cid)
                if cid in saved_mastery:
                    tracker._mastery[cid] = saved_mastery[cid]
            context.agent_results[self.name] = {
                "mastery": tracker.get_all_mastery(),
            }
        
        elif req == "reset":
            if sid in self._trackers:
                self._trackers[sid].reset()
            context.agent_results[self.name] = {"status": "reset"}
        
        return context
```

## Step 2.2：写单元测试

创建 `tests/agents/test_knowledge_tracker.py`：

```python
"""测试 KnowledgeTrackerAgent"""
import pytest
from agents.base_agent import AgentContext
from agents.knowledge_tracker_agent import KnowledgeTrackerAgent


@pytest.fixture
def tracker():
    return KnowledgeTrackerAgent()


@pytest.fixture
def sample_context():
    return AgentContext(
        session_id="test-session",
        request_type="init_concepts",
        input_data={
            "concepts": [
                {"concept_id": "c1", "name": "变量"},
                {"concept_id": "c2", "name": "数据类型"},
                {"concept_id": "c3", "name": "函数"},
            ]
        },
        state={"current_index": 0, "concepts": ["c1", "c2", "c3"]},
    )


@pytest.mark.asyncio
async def test_init_concepts(tracker, sample_context):
    result = await tracker.process(sample_context)
    r = result.agent_results["knowledge_tracker"]
    assert r["concept_count"] == 3
    # 初始掌握度应为 0.3
    assert r["mastery"]["c1"] == 0.3
    assert r["mastery"]["c2"] == 0.3
    assert r["mastery"]["c3"] == 0.3


@pytest.mark.asyncio
async def test_update_mastery_correct(tracker, sample_context):
    # 先初始化
    await tracker.process(sample_context)
    
    # 答对
    ctx = AgentContext(
        session_id="test-session",
        request_type="update_mastery",
        input_data={"concept_id": "c1", "is_correct": True},
        state={"current_index": 0, "concepts": ["c1", "c2", "c3"]},
    )
    result = await tracker.process(ctx)
    r = result.agent_results["knowledge_tracker"]
    
    # 答对后掌握度应上升
    assert r["new_mastery"] > 0.3
    assert r["recommended_action"] == "continue"  # 一次答对不够到0.8


@pytest.mark.asyncio
async def test_update_mastery_wrong(tracker, sample_context):
    await tracker.process(sample_context)
    
    ctx = AgentContext(
        session_id="test-session",
        request_type="update_mastery",
        input_data={"concept_id": "c2", "is_correct": False},
        state={"current_index": 0, "concepts": ["c1", "c2", "c3"]},
    )
    result = await tracker.process(ctx)
    r = result.agent_results["knowledge_tracker"]
    
    # 答错应下降或保持不变
    # BKT: 答错可能因为slip, mastery 变化不大
    assert r["new_mastery"] >= 0  # 不会负


@pytest.mark.asyncio
async def test_get_state(tracker, sample_context):
    await tracker.process(sample_context)
    
    ctx = AgentContext(session_id="test-session", request_type="get_state")
    result = await tracker.process(ctx)
    r = result.agent_results["knowledge_tracker"]
    
    assert "mastery" in r
    assert "is_mastered" in r


@pytest.mark.asyncio
async def test_restore_session(tracker):
    """从已保存的数据恢复 BKT 状态"""
    ctx = AgentContext(
        session_id="restore-session",
        request_type="restore",
        input_data={
            "concepts": [{"concept_id": "c1", "name": "变量"}],
            "mastery": {"c1": 0.75},
        },
    )
    result = await tracker.process(ctx)
    r = result.agent_results["knowledge_tracker"]
    assert r["mastery"]["c1"] == 0.75


@pytest.mark.asyncio
async def test_reset(tracker, sample_context):
    await tracker.process(sample_context)
    
    ctx = AgentContext(session_id="test-session", request_type="reset")
    await tracker.process(ctx)
    
    # 重置后再 get_state 应为空
    ctx2 = AgentContext(session_id="test-session", request_type="get_state")
    result = await tracker.process(ctx2)
    r = result.agent_results["knowledge_tracker"]
    assert r["mastery"] == {}


@pytest.mark.asyncio
async def test_multiple_sessions_independent(tracker):
    """不同 session 的 BKT 状态应隔离"""
    # Session A
    ctx_a = AgentContext(
        session_id="session-a",
        request_type="init_concepts",
        input_data={"concepts": [{"concept_id": "c1", "name": "概念A"}]},
    )
    await tracker.process(ctx_a)
    
    # Session B
    ctx_b = AgentContext(
        session_id="session-b",
        request_type="init_concepts",
        input_data={"concepts": [{"concept_id": "c2", "name": "概念B"}]},
    )
    await tracker.process(ctx_b)
    
    # 验证隔离
    get_a = AgentContext(session_id="session-a", request_type="get_state")
    r_a = await tracker.process(get_a)
    assert "c1" in r_a.agent_results["knowledge_tracker"]["mastery"]
    assert "c2" not in r_a.agent_results["knowledge_tracker"]["mastery"]
```

## 验收标准

1. 新建文件：`agents/knowledge_tracker_agent.py`
2. 新建测试：`tests/agents/test_knowledge_tracker.py`
3. 运行 `python -m pytest tests/agents/test_knowledge_tracker.py -v` 全部 PASS
4. 不修改任何已有文件

## 不能做的

- 不要改 bkt_engine.py
- 不要改任何已有文件
- 不要加 pip 依赖
