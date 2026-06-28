"""测试 KnowledgeTrackerAgent"""
import sys
import os
from pathlib import Path
from importlib.util import spec_from_file_location, module_from_spec

# 动态添加项目根目录到 Python 路径
project_root = Path(__file__).resolve().parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

# 尝试导入，失败时使用 importlib 作为后备
try:
    from agents.base_agent import AgentContext
    from agents.knowledge_tracker_agent import KnowledgeTrackerAgent
except ModuleNotFoundError:
    # 直接加载模块文件
    base_agent_path = project_root / "agents" / "base_agent.py"
    spec = spec_from_file_location("agents.base_agent", base_agent_path)
    module = module_from_spec(spec)
    sys.modules["agents.base_agent"] = module
    spec.loader.exec_module(module)
    AgentContext = module.AgentContext

    tracker_agent_path = project_root / "agents" / "knowledge_tracker_agent.py"
    spec2 = spec_from_file_location("agents.knowledge_tracker_agent", tracker_agent_path)
    module2 = module_from_spec(spec2)
    sys.modules["agents.knowledge_tracker_agent"] = module2
    spec2.loader.exec_module(module2)
    KnowledgeTrackerAgent = module2.KnowledgeTrackerAgent

import pytest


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
    assert r["mastery"]["c1"] == 0.3


@pytest.mark.asyncio
async def test_update_mastery_correct(tracker, sample_context):
    await tracker.process(sample_context)
    ctx = AgentContext(
        session_id="test-session",
        request_type="update_mastery",
        input_data={"concept_id": "c1", "is_correct": True},
        state={"current_index": 0, "concepts": ["c1", "c2", "c3"]},
    )
    result = await tracker.process(ctx)
    r = result.agent_results["knowledge_tracker"]
    assert r["new_mastery"] > 0.3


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
    assert r["new_mastery"] >= 0


@pytest.mark.asyncio
async def test_get_state(tracker, sample_context):
    await tracker.process(sample_context)
    ctx = AgentContext(session_id="test-session", request_type="get_state")
    result = await tracker.process(ctx)
    r = result.agent_results["knowledge_tracker"]
    assert "mastery" in r


@pytest.mark.asyncio
async def test_restore_session(tracker):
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
    ctx2 = AgentContext(session_id="test-session", request_type="get_state")
    result = await tracker.process(ctx2)
    r = result.agent_results["knowledge_tracker"]
    assert r["mastery"] == {}


@pytest.mark.asyncio
async def test_multiple_sessions_independent(tracker):
    ctx_a = AgentContext(
        session_id="session-a",
        request_type="init_concepts",
        input_data={"concepts": [{"concept_id": "c1", "name": "概念A"}]},
    )
    await tracker.process(ctx_a)
    ctx_b = AgentContext(
        session_id="session-b",
        request_type="init_concepts",
        input_data={"concepts": [{"concept_id": "c2", "name": "概念B"}]},
    )
    await tracker.process(ctx_b)
    get_a = AgentContext(session_id="session-a", request_type="get_state")
    r_a = await tracker.process(get_a)
    assert "c1" in r_a.agent_results["knowledge_tracker"]["mastery"]
    assert "c2" not in r_a.agent_results["knowledge_tracker"]["mastery"]
