"""测试 EvaluationAgent"""
import sys
import os
from pathlib import Path

# 添加项目根目录到路径
root = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(root))

from agents.base_agent import AgentContext
from agents.evaluation_agent import EvaluationAgent

import pytest


@pytest.fixture
def agent():
    return EvaluationAgent()


@pytest.mark.asyncio
async def test_evaluate_correct(agent):
    """测试答对"""
    ctx = AgentContext(
        session_id="test",
        request_type="evaluate",
        input_data={
            "question": "变量是什么？",
            "correct_answer": "A",
            "user_answer": "A"
        },
    )
    result = await agent.process(ctx)

    r = result.agent_results["evaluation"]
    assert r["is_correct"] is True
    assert "正确" in r["feedback"]


@pytest.mark.asyncio
async def test_evaluate_wrong(agent):
    """测试答错"""
    ctx = AgentContext(
        session_id="test",
        request_type="evaluate",
        input_data={
            "question": "变量是什么？",
            "correct_answer": "A",
            "user_answer": "B"
        },
    )
    result = await agent.process(ctx)

    r = result.agent_results["evaluation"]
    assert r["is_correct"] is False
    assert "错误" in r["feedback"]


@pytest.mark.asyncio
async def test_evaluate_case_insensitive(agent):
    """测试大小写不敏感"""
    ctx = AgentContext(
        session_id="test",
        request_type="evaluate",
        input_data={
            "question": "变量是什么？",
            "correct_answer": "A",
            "user_answer": "a"
        },
    )
    result = await agent.process(ctx)

    r = result.agent_results["evaluation"]
    assert r["is_correct"] is True


@pytest.mark.asyncio
async def test_unknown_request_type(agent):
    """测试未知 request_type"""
    ctx = AgentContext(
        session_id="test",
        request_type="unknown",
        input_data={},
    )
    result = await agent.process(ctx)

    r = result.agent_results["evaluation"]
    assert "error" in r
    assert "Unknown" in r["error"]
