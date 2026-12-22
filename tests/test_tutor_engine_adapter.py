"""测试 TutorEngine 旧接口 - 在 V3 直连 LLM 实现下验证兼容别名与主流程行为

V3 的 TutorEngine 不再委托 orchestrator（无 _orchestrator 属性），
LLM 依赖收敛为三个缝：generate_syllabus / _extract_concepts / _generate_quiz。
本文件把这三个缝替换为确定性 mock，验证旧接口（start/teach/answer/get_state/resume）
在 mock 后端下的行为契约。
"""
import sys
from pathlib import Path

project_root = Path(__file__).resolve().parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

import pytest

import tutor_engine
from tutor_engine import TutorEngine

# mock 数据：与旧 orchestrator mock 的返回形状一致
MOCK_SYLLABUS = "# Python基础"
MOCK_CONCEPTS = [
    {"concept_id": "var", "name": "变量", "description": "容器", "dependency_ids": []},
    {"concept_id": "type", "name": "数据类型", "description": "分类", "dependency_ids": ["var"]},
]
MOCK_QUIZ = {
    "explanation": "变量是容器",
    "question": "什么是变量？",
    "choices": ["A. 容器", "B. 函数", "C. 类", "D. 模块"],
    "correct_answer": "A",
    "answer_explanation": "选项A正确描述了变量的定义。",
    "hint": "想想盒子",
}


@pytest.fixture
def engine(monkeypatch):
    """把 TutorEngine 的三个 LLM 缝替换为确定性 mock，返回干净引擎实例。"""
    monkeypatch.setattr(tutor_engine, "generate_syllabus", lambda topic, level: MOCK_SYLLABUS)
    monkeypatch.setattr(
        TutorEngine, "_extract_concepts",
        lambda self, topic, level, syllabus: [dict(c) for c in MOCK_CONCEPTS],
    )
    monkeypatch.setattr(
        TutorEngine, "_generate_quiz",
        lambda self, topic, level, concept_name, concept_desc: dict(MOCK_QUIZ),
    )
    # 存储缝 mock：单元测试不落真实 SQLite
    monkeypatch.setattr(tutor_engine, "save_session", lambda session: None)
    monkeypatch.setattr(tutor_engine, "record_answer", lambda answer: None)
    return TutorEngine()


def test_start_session(engine):
    """测试 start_session 旧接口"""
    result = engine.start_session("Python基础", "beginner")

    assert "session_id" in result
    assert isinstance(result["session_id"], str) and result["session_id"]
    assert len(result["concepts"]) == 2
    assert result["syllabus"] == MOCK_SYLLABUS
    assert "mastery" in result


def test_teach(engine):
    """测试 teach 旧接口（teach_concept 的别名）"""
    sid = engine.start_session("Python基础", "beginner")["session_id"]
    result = engine.teach(sid)

    assert result["session_id"] == sid
    assert result["concept_id"] == "var"
    assert result["concept_name"] == "变量"
    assert "explanation" in result
    assert result["question"] == "什么是变量？"
    assert result["correct_answer"] == "A"


def test_answer_correct(engine):
    """测试 answer 答对（evaluate_answer 的别名）：答对后越过阈值并推进进度"""
    sid = engine.start_session("Python基础", "beginner")["session_id"]
    engine.teach(sid)
    result = engine.answer(sid, "var", "A")

    assert result["correct"] is True
    assert result["mastery"] > 0.8
    assert result["is_mastered"] is True
    # V3 引擎契约：答对且已掌握 → 动作=continue 且前进到下一概念（最后一个概念则为 completed）
    assert result["recommended_action"] == "continue"
    assert result["current_index"] == 1


def test_answer_wrong(engine):
    """测试 answer 答错：低掌握度时引擎设计为建议重试"""
    sid = engine.start_session("Python基础", "beginner")["session_id"]
    engine.teach(sid)
    result = engine.answer(sid, "var", "B")

    assert result["correct"] is False
    assert result["mastery"] < 0.8
    assert result["recommended_action"] == "retry"


def test_get_state(engine):
    """测试 get_state 旧接口（get_session_state 的别名）"""
    sid = engine.start_session("Python基础", "beginner")["session_id"]
    result = engine.get_state(sid)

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
    eng = TutorEngine()
    result = eng.get_state("non-existent")

    assert "error" in result
    assert "not found" in result["error"].lower()


# ==================== 2026-12-22 回归：MCP 链路判卷错位与进度不落库 ====================
#
# 实测发现的三层 bug（用户答 B 被判错、掌握度被误扣）：
#   1. evaluate_answer 缓存未命中时静默用默认值 "A" 判卷（tutor_engine.py）
#   2. resume_session 把 _quiz_cache 硬置空，而 MCP 每次答题前都会 resume → 缓存必丢
#   3. _persist 在 current_index 推进之前执行 → 进度永远落不了库
# 三个测试分别钉住这三个缝，修复前必须红，修复后必须绿。


def _mock_seams(monkeypatch, quiz: dict, saved: dict | None = None):
    """按需 mock 三个 LLM 缝与存储缝；saved 传 dict 时捕获 _persist 落库的公开数据。"""
    monkeypatch.setattr(tutor_engine, "generate_syllabus", lambda topic, level: MOCK_SYLLABUS)
    monkeypatch.setattr(
        TutorEngine, "_extract_concepts",
        lambda self, topic, level, syllabus: [dict(c) for c in MOCK_CONCEPTS],
    )
    monkeypatch.setattr(
        TutorEngine, "_generate_quiz",
        lambda self, topic, level, concept_name, concept_desc: dict(quiz),
    )
    if saved is None:
        monkeypatch.setattr(tutor_engine, "save_session", lambda session: None)
    else:
        monkeypatch.setattr(tutor_engine, "save_session", lambda session: saved.update(session))
    monkeypatch.setattr(tutor_engine, "record_answer", lambda answer: None)


QUIZ_ANSWER_B = dict(MOCK_QUIZ, correct_answer="B")  # 正确答案故意非默认值 A


def test_answer_after_resume_grades_persisted_quiz(monkeypatch):
    """回归 bug 1+2：resume（模拟 MCP 答题前从库重读）之后判卷必须用 teach 缓存的真实答案。

    修复前：resume 清空 _quiz_cache → 判卷退回默认 'A' → 答 B 被误判错。
    """
    saved: dict = {}
    _mock_seams(monkeypatch, QUIZ_ANSWER_B, saved)

    eng = TutorEngine()
    sid = eng.start_session("Python基础", "beginner")["session_id"]
    eng.teach(sid)

    # 模拟 MCP 链路：另一个进程/重连后从库重读再 resume
    eng2 = TutorEngine()
    eng2.resume_session(saved)
    result = eng2.answer(sid, "var", "B")

    assert "error" not in result
    assert result["correct"] is True
    assert result["correct_answer"] == "B"


def test_answer_without_teach_returns_error_not_default(monkeypatch):
    """回归 bug 1：没有 quiz 缓存时必须明确报错，绝不静默用默认 'A' 判卷。

    修复前：故意答 A 会被默认值判成"答对"——判卷结果与题目无关。
    """
    _mock_seams(monkeypatch, QUIZ_ANSWER_B)

    eng = TutorEngine()
    sid = eng.start_session("Python基础", "beginner")["session_id"]
    # 不 teach，直接答题（缓存必然为空；故意答 A 以暴露默认值行为）
    result = eng.answer(sid, "var", "A")

    assert "error" in result


def test_current_index_persisted_after_answer(monkeypatch):
    """回归 bug 3：答题推进 current_index 之后必须落库。

    修复前：_persist 在索引推进之前执行，库里永远是旧进度。
    """
    saved: dict = {}
    _mock_seams(monkeypatch, MOCK_QUIZ, saved)

    eng = TutorEngine()
    sid = eng.start_session("Python基础", "beginner")["session_id"]
    eng.teach(sid)
    eng.answer(sid, "var", "A")

    assert saved.get("current_index") == 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
