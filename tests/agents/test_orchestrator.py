"""测试 OrchestratorAgent"""
import sys
import os
from pathlib import Path

root = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(root))

from agents.base_agent import AgentContext
from agents.orchestrator_agent import OrchestratorAgent

import pytest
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


@pytest.fixture
def agent():
    return OrchestratorAgent()


@pytest.fixture
def mock_concept():
    return {
        "concept_id": "var",
        "name": "变量",
        "description": "存储数据的容器"
    }


@pytest.mark.asyncio
async def test_start_session(agent):
    """测试 start_session"""
    syllabus = "# Python Basic"
    concepts = [
        {"concept_id": "c1", "name": "变量"},
        {"concept_id": "c2", "name": "数据类型"},
    ]

    async def mock_curriculum_process(ctx):
        ctx.agent_results["curriculum"] = {
            "syllabus": syllabus,
            "concepts": concepts,
            "topic": "Python基础",
            "level": "beginner"
        }
        return ctx

    async def mock_tracker_process(ctx):
        ctx.agent_results["knowledge_tracker"] = {"mastery": {"c1": 0.3, "c2": 0.3}}
        return ctx

    async def mock_profile_process(ctx):
        ctx.agent_results["student_profile"] = {}
        return ctx

    agent._curriculum.process = mock_curriculum_process
    agent._tracker.process = mock_tracker_process
    agent._profile.process = mock_profile_process

    ctx = AgentContext(
        session_id="test",
        request_type="start_session",
        input_data={"topic": "Python基础", "level": "beginner"},
    )
    result = await agent.process(ctx)

    r = result.agent_results["orchestrator"]
    assert "session_id" in r
    assert len(r["concepts"]) == 2
    assert "syllabus" in r


@pytest.mark.asyncio
async def test_start_session_with_profile(agent):
    """测试 start_session 时获取画像参数"""
    syllabus = "# Python Basic"
    concepts = [{"concept_id": "c1", "name": "变量"}]

    storage.update_profile("test-user", {"suggested_P_init": 0.5, "suggested_P_learn": 0.3})

    tracker_inputs = []

    async def mock_curriculum_process(ctx):
        ctx.agent_results["curriculum"] = {
            "syllabus": syllabus,
            "concepts": concepts,
            "topic": "Python基础",
            "level": "beginner"
        }
        return ctx

    async def mock_tracker_process(ctx):
        tracker_inputs.append(ctx.input_data.copy())
        ctx.agent_results["knowledge_tracker"] = {"mastery": {"c1": 0.3}}
        return ctx

    async def mock_profile_process(ctx):
        ctx.agent_results["student_profile"] = {}
        return ctx

    agent._curriculum.process = mock_curriculum_process
    agent._tracker.process = mock_tracker_process
    agent._profile.process = mock_profile_process

    ctx = AgentContext(
        session_id="test",
        request_type="start_session",
        input_data={"topic": "Python基础", "level": "beginner", "user_id": "test-user"},
    )
    result = await agent.process(ctx)

    r = result.agent_results["orchestrator"]
    assert "session_id" in r

    assert len(tracker_inputs) >= 1
    init_input = tracker_inputs[0]
    assert init_input.get("P_init") == 0.5


@pytest.mark.asyncio
async def test_teach(agent, mock_concept):
    """测试 teach"""
    session_id = "test-session-123"
    agent._sessions[session_id] = {
        "session_id": session_id,
        "user_id": "anonymous",
        "topic": "Python",
        "level": "beginner",
        "syllabus": "# Python",
        "concepts": [mock_concept],
        "current_index": 0,
        "status": "in_progress",
        "teaching_cache": {},
    }

    async def mock_teaching_process(ctx):
        ctx.agent_results["teaching"] = {"explanation": "变量是容器", "concept_name": "变量"}
        return ctx

    async def mock_assessment_process(ctx):
        ctx.agent_results["assessment"] = {
            "question": "什么是变量？",
            "choices": ["A. 容器", "B. 函数", "C. 类", "D. 模块"],
            "correct_answer": "A",
            "hint": "想想盒子",
        }
        return ctx

    async def mock_tracker_process(ctx):
        ctx.agent_results["knowledge_tracker"] = {"mastery": {"var": 0.3}}
        return ctx

    agent._teaching.process = mock_teaching_process
    agent._assessment.process = mock_assessment_process
    agent._tracker.process = mock_tracker_process

    ctx = AgentContext(
        session_id=session_id,
        request_type="teach",
        input_data={"session_id": session_id},
    )
    result = await agent.process(ctx)

    r = result.agent_results["orchestrator"]
    assert r["concept_id"] == "var"
    assert "question" in r
    assert "explanation" in r
    assert r["correct_answer"] == "A"


@pytest.mark.asyncio
async def test_answer_correct(agent, mock_concept):
    """测试答对"""
    session_id = "test-session-123"
    agent._sessions[session_id] = {
        "session_id": session_id,
        "user_id": "anonymous",
        "topic": "Python",
        "level": "beginner",
        "syllabus": "# Python",
        "concepts": [mock_concept],
        "current_index": 0,
        "status": "in_progress",
        "teaching_cache": {"var": {"question": "?", "correct_answer": "A", "explanation": "..."}},
    }

    async def mock_evaluation_process(ctx):
        ctx.agent_results["evaluation"] = {"is_correct": True, "feedback": "正确", "correct_answer": "A"}
        return ctx

    async def mock_tracker_process(ctx):
        ctx.agent_results["knowledge_tracker"] = {
            "new_mastery": 0.85,
            "is_mastered": True,
            "recommended_action": "next",
            "mastery": {"var": 0.85},
        }
        return ctx

    async def mock_profile_process(ctx):
        ctx.agent_results["student_profile"] = {}
        return ctx

    agent._evaluation.process = mock_evaluation_process
    agent._tracker.process = mock_tracker_process
    agent._profile.process = mock_profile_process

    ctx = AgentContext(
        session_id=session_id,
        request_type="answer",
        input_data={"session_id": session_id, "concept_id": "var", "answer": "A"},
    )
    result = await agent.process(ctx)

    r = result.agent_results["orchestrator"]
    assert r["correct"] is True
    assert r["mastery"] >= 0.8


@pytest.mark.asyncio
async def test_answer_wrong(agent, mock_concept):
    """测试答错"""
    session_id = "test-session-123"
    agent._sessions[session_id] = {
        "session_id": session_id,
        "user_id": "anonymous",
        "topic": "Python",
        "level": "beginner",
        "syllabus": "# Python",
        "concepts": [mock_concept],
        "current_index": 0,
        "status": "in_progress",
        "teaching_cache": {"var": {"question": "?", "correct_answer": "A", "explanation": "..."}},
    }

    async def mock_evaluation_process(ctx):
        ctx.agent_results["evaluation"] = {"is_correct": False, "feedback": "错误", "correct_answer": "A"}
        return ctx

    async def mock_tracker_process(ctx):
        ctx.agent_results["knowledge_tracker"] = {
            "new_mastery": 0.35,
            "is_mastered": False,
            "recommended_action": "continue",
            "mastery": {"var": 0.35},
        }
        return ctx

    async def mock_profile_process(ctx):
        ctx.agent_results["student_profile"] = {}
        return ctx

    agent._evaluation.process = mock_evaluation_process
    agent._tracker.process = mock_tracker_process
    agent._profile.process = mock_profile_process

    ctx = AgentContext(
        session_id=session_id,
        request_type="answer",
        input_data={"session_id": session_id, "concept_id": "var", "answer": "B"},
    )
    result = await agent.process(ctx)

    r = result.agent_results["orchestrator"]
    assert r["correct"] is False
    assert r["recommended_action"] == "continue"


@pytest.mark.asyncio
async def test_answer_completed(agent, mock_concept):
    """测试全部完成"""
    session_id = "test-session-123"
    agent._sessions[session_id] = {
        "session_id": session_id,
        "user_id": "anonymous",
        "topic": "Python",
        "level": "beginner",
        "syllabus": "# Python",
        "concepts": [mock_concept],
        "current_index": 0,
        "status": "in_progress",
        "teaching_cache": {"var": {"question": "?", "correct_answer": "A", "explanation": "..."}},
    }

    async def mock_evaluation_process(ctx):
        ctx.agent_results["evaluation"] = {"is_correct": True, "correct_answer": "A"}
        return ctx

    async def mock_tracker_process(ctx):
        ctx.agent_results["knowledge_tracker"] = {
            "new_mastery": 0.9,
            "is_mastered": True,
            "recommended_action": "completed",
            "mastery": {"var": 0.9},
        }
        return ctx

    async def mock_profile_process(ctx):
        ctx.agent_results["student_profile"] = {}
        return ctx

    agent._evaluation.process = mock_evaluation_process
    agent._tracker.process = mock_tracker_process
    agent._profile.process = mock_profile_process

    ctx = AgentContext(
        session_id=session_id,
        request_type="answer",
        input_data={"session_id": session_id, "concept_id": "var", "answer": "A"},
    )
    result = await agent.process(ctx)

    r = result.agent_results["orchestrator"]
    assert r["recommended_action"] == "completed"


@pytest.mark.asyncio
async def test_answer_records_answer(agent, mock_concept):
    """测试 answer 后 answers 表有条记录"""
    session_id = "test-session-123"
    user_id = "test-user-answer"
    agent._sessions[session_id] = {
        "session_id": session_id,
        "user_id": user_id,
        "topic": "Python",
        "level": "beginner",
        "syllabus": "# Python",
        "concepts": [mock_concept],
        "current_index": 0,
        "status": "in_progress",
        "teaching_cache": {"var": {"question": "Test question?", "correct_answer": "A", "explanation": "..."}},
    }

    async def mock_evaluation_process(ctx):
        ctx.agent_results["evaluation"] = {"is_correct": True, "feedback": "正确", "correct_answer": "A"}
        return ctx

    async def mock_tracker_process(ctx):
        ctx.agent_results["knowledge_tracker"] = {
            "new_mastery": 0.85,
            "is_mastered": True,
            "recommended_action": "next",
            "mastery": {"var": 0.85},
        }
        return ctx

    async def mock_profile_process(ctx):
        ctx.agent_results["student_profile"] = {}
        return ctx

    agent._evaluation.process = mock_evaluation_process
    agent._tracker.process = mock_tracker_process
    agent._profile.process = mock_profile_process

    ctx = AgentContext(
        session_id=session_id,
        request_type="answer",
        input_data={"session_id": session_id, "concept_id": "var", "answer": "A"},
    )
    result = await agent.process(ctx)

    answers = storage.get_session_answers(session_id)
    assert len(answers) == 1
    answer = answers[0]
    assert answer["concept_id"] == "var"
    assert answer["user_id"] == user_id
    assert answer["is_correct"] is True
    assert answer["question"] == "Test question?"


@pytest.mark.asyncio
async def test_answer_updates_profile(agent, mock_concept):
    """测试 answer 后调用 student_profile.update_stats 更新画像"""
    session_id = "test-session-123"
    user_id = "test-user-profile"
    agent._sessions[session_id] = {
        "session_id": session_id,
        "user_id": user_id,
        "topic": "Python",
        "level": "beginner",
        "syllabus": "# Python",
        "concepts": [mock_concept],
        "current_index": 0,
        "status": "in_progress",
        "teaching_cache": {"var": {"question": "?", "correct_answer": "A", "explanation": "..."}},
    }

    profile_calls = []

    async def mock_evaluation_process(ctx):
        ctx.agent_results["evaluation"] = {"is_correct": True, "feedback": "正确", "correct_answer": "A"}
        return ctx

    async def mock_tracker_process(ctx):
        ctx.agent_results["knowledge_tracker"] = {
            "new_mastery": 0.85,
            "is_mastered": True,
            "recommended_action": "next",
            "mastery": {"var": 0.85},
        }
        return ctx

    async def mock_profile_process(ctx):
        profile_calls.append({"request_type": ctx.request_type, "input_data": ctx.input_data})
        ctx.agent_results["student_profile"] = {
            "strong_topics": ["var"],
            "weak_topics": [],
            "learning_speed": 1.0,
            "suggested_P_init": 0.4,
        }
        return ctx

    agent._evaluation.process = mock_evaluation_process
    agent._tracker.process = mock_tracker_process
    agent._profile.process = mock_profile_process

    ctx = AgentContext(
        session_id=session_id,
        request_type="answer",
        input_data={"session_id": session_id, "concept_id": "var", "answer": "A"},
    )
    result = await agent.process(ctx)

    update_stats_calls = [c for c in profile_calls if c["request_type"] == "update_stats"]
    assert len(update_stats_calls) == 1
    assert update_stats_calls[0]["input_data"]["user_id"] == user_id
    assert update_stats_calls[0]["input_data"]["concept_id"] == "var"
    assert update_stats_calls[0]["input_data"]["is_correct"] is True


@pytest.mark.asyncio
async def test_get_state(agent, mock_concept):
    """测试 get_state"""
    session_id = "test-session-123"
    agent._sessions[session_id] = {
        "session_id": session_id,
        "user_id": "anonymous",
        "topic": "Python基础",
        "level": "beginner",
        "syllabus": "# Python",
        "concepts": [mock_concept],
        "current_index": 0,
        "status": "in_progress",
        "teaching_cache": {},
    }

    async def mock_tracker_process(ctx):
        ctx.agent_results["knowledge_tracker"] = {"mastery": {"var": 0.5}}
        return ctx

    agent._tracker.process = mock_tracker_process

    ctx = AgentContext(
        session_id=session_id,
        request_type="get_state",
        input_data={"session_id": session_id},
    )
    result = await agent.process(ctx)

    r = result.agent_results["orchestrator"]
    assert r["topic"] == "Python基础"
    assert r["status"] == "in_progress"


@pytest.mark.asyncio
async def test_restore_session(agent):
    """测试 restore_session"""
    session_data = {
        "session_id": "restored-session",
        "topic": "Python",
        "level": "beginner",
        "syllabus": "# Python",
        "concepts": [{"concept_id": "c1", "name": "变量"}],
        "current_index": 1,
        "status": "in_progress",
        "mastery": {"c1": 0.75},
    }

    async def mock_tracker_process(ctx):
        ctx.agent_results["knowledge_tracker"] = {"mastery": {"c1": 0.75}}
        return ctx

    agent._tracker.process = mock_tracker_process

    ctx = AgentContext(
        session_id="restored-session",
        request_type="restore_session",
        input_data={"session_data": session_data},
    )
    result = await agent.process(ctx)

    r = result.agent_results["orchestrator"]
    assert r["session_id"] == "restored-session"
    assert r["current_index"] == 1


@pytest.mark.asyncio
async def test_session_not_found(agent):
    """测试不存在的 session"""
    ctx = AgentContext(
        session_id="non-existent",
        request_type="get_state",
        input_data={"session_id": "non-existent"},
    )
    result = await agent.process(ctx)

    r = result.agent_results["orchestrator"]
    assert "error" in r
    assert "not found" in r["error"].lower()


@pytest.mark.asyncio
async def test_unknown_request_type(agent):
    """测试未知 request_type"""
    ctx = AgentContext(
        session_id="test",
        request_type="unknown_action",
        input_data={},
    )
    result = await agent.process(ctx)

    r = result.agent_results["orchestrator"]
    assert "error" in r
    assert "Unknown" in r["error"]


@pytest.mark.asyncio
async def test_teach_cache_hit(agent, mock_concept):
    """测试 teach 缓存命中：第二次 teach 同一概念返回相同内容，不调用 LLM"""
    session_id = "test-session-cache"
    agent._sessions[session_id] = {
        "session_id": session_id,
        "user_id": "anonymous",
        "topic": "Python",
        "level": "beginner",
        "syllabus": "# Python",
        "concepts": [mock_concept],
        "current_index": 0,
        "status": "in_progress",
        "teaching_cache": {},
    }

    teaching_call_count = 0
    assessment_call_count = 0

    async def mock_teaching_process(ctx):
        nonlocal teaching_call_count
        teaching_call_count += 1
        ctx.agent_results["teaching"] = {"explanation": "变量是容器", "concept_name": "变量"}
        return ctx

    async def mock_assessment_process(ctx):
        nonlocal assessment_call_count
        assessment_call_count += 1
        ctx.agent_results["assessment"] = {
            "question": "什么是变量？",
            "choices": ["A. 容器", "B. 函数", "C. 类", "D. 模块"],
            "correct_answer": "A",
            "hint": "想想盒子",
        }
        return ctx

    async def mock_tracker_process(ctx):
        ctx.agent_results["knowledge_tracker"] = {"mastery": {"var": 0.3}}
        return ctx

    agent._teaching.process = mock_teaching_process
    agent._assessment.process = mock_assessment_process
    agent._tracker.process = mock_tracker_process

    ctx1 = AgentContext(
        session_id=session_id,
        request_type="teach",
        input_data={"session_id": session_id},
    )
    result1 = await agent.process(ctx1)
    r1 = result1.agent_results["orchestrator"]

    ctx2 = AgentContext(
        session_id=session_id,
        request_type="teach",
        input_data={"session_id": session_id},
    )
    result2 = await agent.process(ctx2)
    r2 = result2.agent_results["orchestrator"]

    assert r1["explanation"] == r2["explanation"]
    assert r1["question"] == r2["question"]
    assert r1["correct_answer"] == r2["correct_answer"]

    assert teaching_call_count == 1
    assert assessment_call_count == 1


@pytest.mark.asyncio
async def test_teach_cache_miss(agent, mock_concept):
    """测试 teach 缓存未命中：第一次 teach 没有缓存，调用了 LLM"""
    session_id = "test-session-miss"
    agent._sessions[session_id] = {
        "session_id": session_id,
        "user_id": "anonymous",
        "topic": "Python",
        "level": "beginner",
        "syllabus": "# Python",
        "concepts": [mock_concept],
        "current_index": 0,
        "status": "in_progress",
        "teaching_cache": {},
    }

    teaching_call_count = 0
    assessment_call_count = 0

    async def mock_teaching_process(ctx):
        nonlocal teaching_call_count
        teaching_call_count += 1
        ctx.agent_results["teaching"] = {"explanation": "变量是容器", "concept_name": "变量"}
        return ctx

    async def mock_assessment_process(ctx):
        nonlocal assessment_call_count
        assessment_call_count += 1
        ctx.agent_results["assessment"] = {
            "question": "什么是变量？",
            "choices": ["A. 容器", "B. 函数", "C. 类", "D. 模块"],
            "correct_answer": "A",
            "hint": "想想盒子",
        }
        return ctx

    async def mock_tracker_process(ctx):
        ctx.agent_results["knowledge_tracker"] = {"mastery": {"var": 0.3}}
        return ctx

    agent._teaching.process = mock_teaching_process
    agent._assessment.process = mock_assessment_process
    agent._tracker.process = mock_tracker_process

    ctx = AgentContext(
        session_id=session_id,
        request_type="teach",
        input_data={"session_id": session_id},
    )
    result = await agent.process(ctx)

    r = result.agent_results["orchestrator"]
    assert r["concept_id"] == "var"
    assert "question" in r
    assert "explanation" in r

    assert teaching_call_count == 1
    assert assessment_call_count == 1

    assert "var" in agent._sessions[session_id]["teaching_cache"]