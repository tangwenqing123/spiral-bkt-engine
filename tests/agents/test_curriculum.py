"""测试 CurriculumDesignAgent"""
import sys
from pathlib import Path
from importlib.util import spec_from_file_location, module_from_spec

# 动态添加项目根目录到 Python 路径
project_root = Path(__file__).resolve().parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

# 尝试导入，失败时使用 importlib 作为后备
try:
    from agents.base_agent import AgentContext
    from agents.curriculum_agent import CurriculumDesignAgent
except ModuleNotFoundError:
    base_agent_path = project_root / "agents" / "base_agent.py"
    spec = spec_from_file_location("agents.base_agent", base_agent_path)
    module = module_from_spec(spec)
    sys.modules["agents.base_agent"] = module
    spec.loader.exec_module(module)
    AgentContext = module.AgentContext

    curriculum_path = project_root / "agents" / "curriculum_agent.py"
    spec2 = spec_from_file_location("agents.curriculum_agent", curriculum_path)
    module2 = module_from_spec(spec2)
    sys.modules["agents.curriculum_agent"] = module2
    spec2.loader.exec_module(module2)
    CurriculumDesignAgent = module2.CurriculumDesignAgent

import json
import pytest
from unittest.mock import MagicMock, patch


def create_mock_response(content: str):
    """创建模拟的 LLM 响应对象（同步）"""
    mock = MagicMock()
    mock.content = content
    return mock


@pytest.fixture
def agent():
    return CurriculumDesignAgent()


@pytest.mark.asyncio
async def test_generate_syllabus_success(agent):
    """测试成功生成大纲并提取知识点"""
    syllabus_md = "# Python Basic\n\n## Chapter 1 Variables"
    concepts_json = json.dumps([
        {"concept_id": "concept_0", "name": "变量", "description": "存储数据的容器"},
        {"concept_id": "concept_1", "name": "数据类型", "description": "数据的分类"},
    ])

    # Mock LLM: 使用 MagicMock（同步）
    mock_llm = MagicMock()
    mock_llm.invoke = MagicMock(side_effect=[
        create_mock_response(syllabus_md),
        create_mock_response(concepts_json)
    ])

    with patch.object(agent, '_get_llm', return_value=mock_llm):
        ctx = AgentContext(
            session_id="test-session",
            request_type="generate_syllabus",
            input_data={"topic": "Python基础", "level": "beginner"},
        )
        result = await agent.process(ctx)

    r = result.agent_results["curriculum"]
    assert "syllabus" in r
    assert "concepts" in r
    assert len(r["concepts"]) == 2
    assert r["topic"] == "Python基础"
    assert r["level"] == "beginner"


@pytest.mark.asyncio
async def test_parse_concepts_success(agent):
    """测试从大纲提取知识点"""
    syllabus_md = "# Machine Learning\n\n## Chapter 1 Linear Regression"
    concepts_json = json.dumps([
        {"concept_id": "linear_regression", "name": "线性回归", "description": "预测连续值"},
    ])

    mock_llm = MagicMock()
    mock_llm.invoke = MagicMock(return_value=create_mock_response(concepts_json))

    with patch.object(agent, '_get_llm', return_value=mock_llm):
        ctx = AgentContext(
            session_id="test-session",
            request_type="parse_concepts",
            input_data={"syllabus": syllabus_md},
        )
        result = await agent.process(ctx)

    r = result.agent_results["curriculum"]
    assert "concepts" in r
    assert len(r["concepts"]) == 1


@pytest.mark.asyncio
async def test_parse_concepts_json_extraction(agent):
    """测试 JSON 解析：带 ```json 标记"""
    concepts_json = """```json
[
    {"concept_id": "var", "name": "变量", "description": "容器"},
    {"concept_id": "type", "name": "类型", "description": "分类"}
]
```"""

    mock_llm = MagicMock()
    mock_llm.invoke = MagicMock(return_value=create_mock_response(concepts_json))

    with patch.object(agent, '_get_llm', return_value=mock_llm):
        ctx = AgentContext(
            session_id="test",
            request_type="parse_concepts",
            input_data={"syllabus": "# Test"},
        )
        result = await agent.process(ctx)

    r = result.agent_results["curriculum"]
    # JSON 解析会返回 2 个概念
    assert len(r["concepts"]) == 2


@pytest.mark.asyncio
async def test_parse_concepts_fallback(agent):
    """测试非JSON响应时的 fallback 逻辑"""
    # LLM 返回非JSON格式，触发 fallback
    mock_llm = MagicMock()
    mock_llm.invoke = MagicMock(return_value=create_mock_response("not json response"))

    syllabus_md = """# Python

## Chapter 1 Variables
## Chapter 2 Data Types
## Chapter 3 Conditions
## Chapter 4 Loops
"""

    with patch.object(agent, '_get_llm', return_value=mock_llm):
        ctx = AgentContext(
            session_id="test",
            request_type="parse_concepts",
            input_data={"syllabus": syllabus_md},
        )
        result = await agent.process(ctx)

    r = result.agent_results["curriculum"]
    # Fallback 解析 markdown 标题：1个标题 + 4个章节 = 5个
    assert len(r["concepts"]) == 5
    # 第一个是主标题
    assert r["concepts"][0]["name"] == "Python"


@pytest.mark.asyncio
async def test_unknown_request_type(agent):
    """测试未知 request_type"""
    ctx = AgentContext(
        session_id="test-session",
        request_type="unknown_action",
        input_data={},
    )
    result = await agent.process(ctx)

    r = result.agent_results["curriculum"]
    assert "error" in r
    assert "Unknown request type" in r["error"]


@pytest.mark.asyncio
async def test_generate_syllabus_minimal_input(agent):
    """测试最小输入（只有 topic）"""
    syllabus_md = "# Test Syllabus"
    concepts_json = json.dumps([
        {"concept_id": "test", "name": "测试", "description": "测试内容"}
    ])

    mock_llm = MagicMock()
    mock_llm.invoke = MagicMock(side_effect=[
        create_mock_response(syllabus_md),
        create_mock_response(concepts_json)
    ])

    with patch.object(agent, '_get_llm', return_value=mock_llm):
        ctx = AgentContext(
            session_id="test-session",
            request_type="generate_syllabus",
            input_data={"topic": "测试"},  # 没有 level
        )
        result = await agent.process(ctx)

    r = result.agent_results["curriculum"]
    assert "syllabus" in r
    assert r["level"] == "beginner"  # 默认值
