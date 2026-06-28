from __future__ import annotations
import json
import pytest
from unittest.mock import patch, MagicMock
from pathlib import Path

from agents.base_agent import AgentContext
from agents.student_profile_agent import StudentProfileAgent
import storage


@pytest.fixture(autouse=True)
def setup_and_teardown(tmp_path):
    """Setup: use temporary database for each test."""
    test_db = tmp_path / "test_tutor.db"
    original_db_path = storage.DB_PATH

    storage.DB_PATH = test_db
    storage.DB_DIR = tmp_path
    storage._init_tables()

    yield

    storage.DB_PATH = original_db_path
    storage.DB_DIR = original_db_path.parent

    if test_db.exists():
        test_db.unlink()


@pytest.mark.asyncio
async def test_analyze_history_empty():
    """测试空会话目录"""
    agent = StudentProfileAgent(sessions_dir="nonexistent_dir")
    context = AgentContext(session_id="test", request_type="analyze_history")
    
    await agent.process(context)
    result = context.agent_results["student_profile"]
    
    assert result["topics_count"] == 0
    assert result["avg_mastery"] == 0.0
    assert result["strong_topics"] == []
    assert result["weak_topics"] == []
    assert result["learning_speed"] == "unknown"
    assert result["total_sessions"] == 0


@pytest.mark.asyncio
async def test_analyze_history_with_data(tmp_path):
    """测试有历史会话数据"""
    session1 = {
        "session_id": "s1",
        "topic": "Python基础",
        "status": "completed",
        "mastery": {
            "concept_a": 0.90,
            "concept_b": 0.85,
            "concept_c": 0.40,
        },
    }
    session2 = {
        "session_id": "s2",
        "topic": "机器学习",
        "status": "completed",
        "mastery": {
            "concept_d": 0.95,
            "concept_e": 0.70,
        },
    }
    
    (tmp_path / "session1.json").write_text(json.dumps(session1))
    (tmp_path / "session2.json").write_text(json.dumps(session2))
    
    agent = StudentProfileAgent(sessions_dir=str(tmp_path))
    context = AgentContext(session_id="test", request_type="analyze_history")
    
    await agent.process(context)
    result = context.agent_results["student_profile"]
    
    assert result["topics_count"] == 2
    assert result["total_sessions"] == 2
    assert 0.75 <= result["avg_mastery"] <= 0.85
    assert len(result["strong_topics"]) == 3
    assert len(result["weak_topics"]) == 1
    assert result["learning_speed"] == "normal"


@pytest.mark.asyncio
async def test_recommend_level_no_history():
    """测试无历史记录时推荐beginner"""
    agent = StudentProfileAgent(sessions_dir="nonexistent_dir")
    context = AgentContext(
        session_id="test",
        request_type="recommend_level",
        input_data={"topic": "线性回归"},
    )
    
    await agent.process(context)
    result = context.agent_results["student_profile"]
    
    assert result["recommended_level"] == "beginner"
    assert "暂无学习历史" in result["reason"]


@pytest.mark.asyncio
async def test_recommend_level_high_mastery(tmp_path):
    """测试高掌握度推荐advanced"""
    session = {
        "session_id": "s1",
        "topic": "Python基础",
        "status": "completed",
        "mastery": {
            "concept_a": 0.90,
            "concept_b": 0.85,
            "concept_c": 0.88,
        },
    }
    
    (tmp_path / "session1.json").write_text(json.dumps(session))
    
    agent = StudentProfileAgent(sessions_dir=str(tmp_path))
    context = AgentContext(
        session_id="test",
        request_type="recommend_level",
        input_data={"topic": "机器学习"},
    )
    
    await agent.process(context)
    result = context.agent_results["student_profile"]
    
    assert result["recommended_level"] == "advanced"
    assert "进阶学习" in result["reason"]


@pytest.mark.asyncio
async def test_recommend_level_medium_mastery(tmp_path):
    """测试中等掌握度推荐intermediate"""
    session = {
        "session_id": "s1",
        "topic": "Python基础",
        "status": "in_progress",
        "mastery": {
            "concept_a": 0.60,
            "concept_b": 0.55,
            "concept_c": 0.45,
        },
    }
    
    (tmp_path / "session1.json").write_text(json.dumps(session))
    
    agent = StudentProfileAgent(sessions_dir=str(tmp_path))
    context = AgentContext(
        session_id="test",
        request_type="recommend_level",
        input_data={"topic": "数据分析"},
    )
    
    await agent.process(context)
    result = context.agent_results["student_profile"]
    
    assert result["recommended_level"] == "intermediate"
    assert "中级学习" in result["reason"]


@pytest.mark.asyncio
async def test_recommend_level_low_mastery(tmp_path):
    """测试低掌握度推荐beginner"""
    session = {
        "session_id": "s1",
        "topic": "Python基础",
        "status": "in_progress",
        "mastery": {
            "concept_a": 0.30,
            "concept_b": 0.25,
            "concept_c": 0.40,
        },
    }
    
    (tmp_path / "session1.json").write_text(json.dumps(session))
    
    agent = StudentProfileAgent(sessions_dir=str(tmp_path))
    context = AgentContext(
        session_id="test",
        request_type="recommend_level",
        input_data={"topic": "深度学习"},
    )
    
    await agent.process(context)
    result = context.agent_results["student_profile"]
    
    assert result["recommended_level"] == "beginner"
    assert "入门学习" in result["reason"]


@pytest.mark.asyncio
async def test_recommend_adjust_no_history():
    """测试无历史记录时返回默认参数"""
    agent = StudentProfileAgent(sessions_dir="nonexistent_dir")
    context = AgentContext(session_id="test", request_type="recommend_adjust")
    
    await agent.process(context)
    result = context.agent_results["student_profile"]
    
    assert result["suggested_P_init"] == 0.30
    assert result["suggested_threshold"] == 0.80
    assert "默认参数" in result["reason"]


@pytest.mark.asyncio
async def test_recommend_adjust_fast_learner(tmp_path):
    """测试快速学习者（1次掌握）"""
    session = {
        "session_id": "s1",
        "topic": "Python基础",
        "status": "completed",
        "mastery": {
            "concept_a": 0.97,
            "concept_b": 0.96,
            "concept_c": 0.98,
        },
    }
    
    (tmp_path / "session1.json").write_text(json.dumps(session))
    
    agent = StudentProfileAgent(sessions_dir=str(tmp_path))
    context = AgentContext(session_id="test", request_type="recommend_adjust")
    
    await agent.process(context)
    result = context.agent_results["student_profile"]
    
    assert result["suggested_P_init"] == 0.40
    assert result["suggested_threshold"] == 0.90
    assert "学习速度快" in result["reason"]


@pytest.mark.asyncio
async def test_recommend_adjust_slow_learner(tmp_path):
    """测试慢速学习者（3次+掌握）"""
    session = {
        "session_id": "s1",
        "topic": "Python基础",
        "status": "in_progress",
        "mastery": {
            "concept_a": 0.35,
            "concept_b": 0.25,
            "concept_c": 0.45,
        },
    }
    
    (tmp_path / "session1.json").write_text(json.dumps(session))
    
    agent = StudentProfileAgent(sessions_dir=str(tmp_path))
    context = AgentContext(session_id="test", request_type="recommend_adjust")
    
    await agent.process(context)
    result = context.agent_results["student_profile"]
    
    assert result["suggested_P_init"] == 0.20
    assert result["suggested_threshold"] == 0.70
    assert "学习速度较慢" in result["reason"]


@pytest.mark.asyncio
async def test_recommend_adjust_normal_learner(tmp_path):
    """测试正常学习者"""
    session = {
        "session_id": "s1",
        "topic": "Python基础",
        "status": "in_progress",
        "mastery": {
            "concept_a": 0.70,
            "concept_b": 0.65,
            "concept_c": 0.75,
        },
    }
    
    (tmp_path / "session1.json").write_text(json.dumps(session))
    
    agent = StudentProfileAgent(sessions_dir=str(tmp_path))
    context = AgentContext(session_id="test", request_type="recommend_adjust")
    
    await agent.process(context)
    result = context.agent_results["student_profile"]
    
    assert result["suggested_P_init"] == 0.30
    assert result["suggested_threshold"] == 0.80
    assert "学习速度正常" in result["reason"]


@pytest.mark.asyncio
async def test_unknown_request_type():
    """测试未知请求类型"""
    agent = StudentProfileAgent(sessions_dir="nonexistent_dir")
    context = AgentContext(session_id="test", request_type="unknown_type")
    
    await agent.process(context)
    result = context.agent_results["student_profile"]
    
    assert "error" in result
    assert "Unknown request type" in result["error"]
