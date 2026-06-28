"""测试 TutorEngine 适配器 - 验证旧接口在新实现下正常工作"""
import sys
from pathlib import Path
from importlib.util import spec_from_file_location, module_from_spec

# 动态添加项目根目录到 Python 路径
project_root = Path(__file__).resolve().parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

# 手动加载所有依赖模块（按正确顺序）
def load_agent_module(name: str, path: Path):
    if name in sys.modules:
        return sys.modules[name]
    spec = spec_from_file_location(name, path)
    module = module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module

# 加载基础模块（按依赖顺序）
load_agent_module("agents.base_agent", project_root / "agents" / "base_agent.py")
load_agent_module("bkt_engine", project_root / "bkt_engine.py")
load_agent_module("agents.knowledge_tracker_agent", project_root / "agents" / "knowledge_tracker_agent.py")
load_agent_module("agents.curriculum_agent", project_root / "agents" / "curriculum_agent.py")
# 加载新的 5 个 agent（代替旧的 teaching_assessment_agent）
load_agent_module("agents.teaching_agent", project_root / "agents" / "teaching_agent.py")
load_agent_module("agents.assessment_agent", project_root / "agents" / "assessment_agent.py")
load_agent_module("agents.evaluation_agent", project_root / "agents" / "evaluation_agent.py")
# 最后加载 orchestrator（依赖上述所有 agent）
load_agent_module("agents.orchestrator_agent", project_root / "agents" / "orchestrator_agent.py")

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

# 现在导入
from tutor_engine import TutorEngine


@pytest.fixture
def mock_orchestrator():
    """创建 mock 的 orchestrator"""
    mock = MagicMock()

    # Mock start_session
    async def mock_start_session(ctx):
        ctx.agent_results["orchestrator"] = {
            "session_id": "test-session-001",
            "concepts": [
                {"concept_id": "var", "name": "变量", "description": "容器"},
                {"concept_id": "type", "name": "数据类型", "description": "分类"},
            ],
            "mastery": {"var": 0.3, "type": 0.3},
            "syllabus": "# Python基础",
        }
        return ctx

    # Mock teach
    async def mock_teach(ctx):
        ctx.agent_results["orchestrator"] = {
            "session_id": ctx.input_data.get("session_id"),
            "concept_id": "var",
            "concept_name": "变量",
            "explanation": "变量是容器",
            "question": "什么是变量？",
            "choices": ["A. 容器", "B. 函数", "C. 类", "D. 模块"],
            "correct_answer": "A",
            "hint": "想想盒子",
            "mastery": 0.3,
            "current_index": 0,
            "total_concepts": 2,
        }
        return ctx

    # Mock answer
    async def mock_answer(ctx):
        answer = ctx.input_data.get("answer")
        ctx.agent_results["orchestrator"] = {
            "session_id": ctx.input_data.get("session_id"),
            "concept_id": ctx.input_data.get("concept_id"),
            "correct": answer == "A",
            "correct_answer": "A",
            "feedback": "正确！" if answer == "A" else "错误",
            "mastery": 0.85 if answer == "A" else 0.35,
            "is_mastered": answer == "A",
            "recommended_action": "next" if answer == "A" else "continue",
            "current_index": 1 if answer == "A" else 0,
            "total_concepts": 2,
            "all_mastery": {"var": 0.85, "type": 0.3},
        }
        return ctx

    # Mock get_state
    async def mock_get_state(ctx):
        ctx.agent_results["orchestrator"] = {
            "session_id": ctx.input_data.get("session_id"),
            "topic": "Python基础",
            "level": "beginner",
            "status": "in_progress",
            "current_index": 0,
            "total_concepts": 2,
            "concepts": [
                {"concept_id": "var", "name": "变量", "mastery": 0.3},
                {"concept_id": "type", "name": "数据类型", "mastery": 0.3},
            ],
            "mastery": {"var": 0.3, "type": 0.3},
        }
        return ctx

    # Mock restore_session
    async def mock_restore(ctx):
        session_data = ctx.input_data.get("session_data", {})
        ctx.agent_results["orchestrator"] = {
            "session_id": session_data.get("session_id"),
            "concepts": session_data.get("concepts", []),
            "mastery": session_data.get("mastery", {}),
            "current_index": session_data.get("current_index", 0),
            "total_concepts": len(session_data.get("concepts", [])),
            "status": session_data.get("status", "in_progress"),
        }
        return ctx

    # Mock process to dispatch based on request_type
    async def mock_process(ctx):
        if ctx.request_type == "start_session":
            return await mock_start_session(ctx)
        elif ctx.request_type == "teach":
            return await mock_teach(ctx)
        elif ctx.request_type == "answer":
            return await mock_answer(ctx)
        elif ctx.request_type == "get_state":
            return await mock_get_state(ctx)
        elif ctx.request_type == "restore_session":
            return await mock_restore(ctx)
        else:
            ctx.agent_results["orchestrator"] = {"error": "Unknown request"}
            return ctx

    mock.process = mock_process
    return mock


@pytest.fixture
def engine(mock_orchestrator):
    """创建带 mock 的 engine"""
    eng = TutorEngine()
    eng._orchestrator = mock_orchestrator
    return eng


def test_start_session(engine):
    """测试 start_session 旧接口"""
    with patch("tutor_engine.save_session"):
        result = engine.start_session("Python基础", "beginner")

    assert "session_id" in result
    assert result["session_id"] == "test-session-001"
    assert len(result["concepts"]) == 2
    assert "syllabus" in result
    assert "mastery" in result


def test_teach(engine):
    """测试 teach 旧接口"""
    with patch("tutor_engine.save_session"):
        result = engine.teach("test-session-001")

    assert result["session_id"] == "test-session-001"
    assert result["concept_id"] == "var"
    assert result["concept_name"] == "变量"
    assert "explanation" in result
    assert "question" in result
    assert result["correct_answer"] == "A"


def test_answer_correct(engine):
    """测试 answer 答对"""
    with patch("tutor_engine.save_session"):
        result = engine.answer("test-session-001", "var", "A")

    assert result["correct"] is True
    assert result["mastery"] == 0.85
    assert result["is_mastered"] is True
    assert result["recommended_action"] == "next"


def test_answer_wrong(engine):
    """测试 answer 答错"""
    with patch("tutor_engine.save_session"):
        result = engine.answer("test-session-001", "var", "B")

    assert result["correct"] is False
    assert result["mastery"] < 0.8
    assert result["recommended_action"] == "continue"


def test_get_state(engine):
    """测试 get_state 旧接口"""
    result = engine.get_state("test-session-001")

    assert result["topic"] == "Python基础"
    assert result["level"] == "beginner"
    assert result["status"] == "in_progress"
    assert len(result["concepts"]) == 2
    assert "mastery" in result


def test_resume_session(engine):
    """测试 resume_session 旧接口"""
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

    result = engine.resume_session(session_data)

    assert result["session_id"] == "restored-session"
    assert result["current_index"] == 1
    assert result["status"] == "in_progress"


def test_session_not_found():
    """测试不存在的 session"""

    # Create a mock that returns error
    mock = MagicMock()

    async def mock_not_found(ctx):
        ctx.agent_results["orchestrator"] = {"error": "Session not found"}
        return ctx

    mock.process = mock_not_found

    eng = TutorEngine()
    eng._orchestrator = mock
    result = eng.get_state("non-existent")

    assert "error" in result
    assert "not found" in result["error"].lower()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
