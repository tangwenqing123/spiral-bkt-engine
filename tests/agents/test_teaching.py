"""测试 TeachingAgent"""
import sys
import os
from pathlib import Path

# 添加项目根目录到路径
root = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(root))

from agents.base_agent import AgentContext
from agents.teaching_agent import TeachingAgent

import json
import pytest
from unittest.mock import MagicMock, patch


def create_mock_response(content):
    mock = MagicMock()
    mock.content = content
    return mock


@pytest.fixture
def agent():
    return TeachingAgent()


@pytest.mark.asyncio
async def test_teach_success(agent):
    """测试讲解成功生成"""
    teaching_json = json.dumps({
        "explanation": "变量就像一个盒子，可以存放数据。"
    })

    mock_llm = MagicMock()
    mock_llm.invoke = MagicMock(return_value=create_mock_response(teaching_json))

    with patch.object(agent, '_get_llm', return_value=mock_llm):
        ctx = AgentContext(
            session_id="test",
            request_type="teach",
            input_data={
                "concept": {"name": "变量", "description": "存储数据的容器"},
                "level": "beginner"
            },
        )
        result = await agent.process(ctx)

    r = result.agent_results["teaching"]
    assert "explanation" in r
    assert "变量" in r["explanation"]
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

    r = result.agent_results["teaching"]
    assert "error" in r
    assert "Unknown" in r["error"]
