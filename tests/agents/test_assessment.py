"""测试 AssessmentAgent"""
import sys
import os
from pathlib import Path

# 添加项目根目录到路径
root = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(root))

from agents.base_agent import AgentContext
from agents.assessment_agent import AssessmentAgent

import json
import pytest
from unittest.mock import MagicMock, patch


def create_mock_response(content):
    mock = MagicMock()
    mock.content = content
    return mock


@pytest.fixture
def agent():
    return AssessmentAgent()


@pytest.mark.asyncio
async def test_assess_success(agent):
    """测试出题成功"""
    assessment_json = json.dumps({
        "question": "关于变量，以下说法正确的是？",
        "choices": ["A. 变量是容器", "B. 变量是函数", "C. 变量是类", "D. 变量是模块"],
        "correct_answer": "A",
        "hint": "想想生活中的盒子"
    })

    mock_llm = MagicMock()
    mock_llm.invoke = MagicMock(return_value=create_mock_response(assessment_json))

    with patch.object(agent, '_get_llm', return_value=mock_llm):
        ctx = AgentContext(
            session_id="test",
            request_type="assess",
            input_data={
                "concept": {"name": "变量", "description": "存储数据的容器"},
                "level": "beginner"
            },
        )
        result = await agent.process(ctx)

    r = result.agent_results["assessment"]
    assert "question" in r
    assert len(r["choices"]) == 4
    assert r["correct_answer"] == "A"
    assert "hint" in r
    assert r["concept_name"] == "变量"


@pytest.mark.asyncio
async def test_unknown_request_type(agent):
    """测试未知 request_type"""
    ctx = AgentContext(
        session_id="test",
        request_type="unknown",
        input_data={},
    )
    result = await agent.process(ctx)

    r = result.agent_results["assessment"]
    assert "error" in r
    assert "Unknown" in r["error"]
