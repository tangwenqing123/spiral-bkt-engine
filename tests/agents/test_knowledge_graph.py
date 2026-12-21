"""Tests for knowledge graph functionality."""
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(root))

import pytest
import storage

from agents.base_agent import AgentContext
from agents.curriculum_agent import CurriculumDesignAgent, _parse_concepts_from_syllabus
from agents.orchestrator_agent import OrchestratorAgent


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
async def test_dependency_ids_in_generate():
    """Test that mock LLM returns concepts with dependency_ids."""
    concepts = [
        {
            "concept_id": "variable",
            "name": "变量",
            "description": "存储数据的容器",
            "dependency_ids": [],
        },
        {
            "concept_id": "data_type",
            "name": "数据类型",
            "description": "数据的分类",
            "dependency_ids": ["variable"],
        },
        {
            "concept_id": "function",
            "name": "函数",
            "description": "可复用的代码块",
            "dependency_ids": ["variable", "data_type"],
        },
    ]

    agent = CurriculumDesignAgent()

    async def mock_extract_concepts(syllabus, llm):
        return concepts

    agent._extract_concepts = mock_extract_concepts
    # _parse_concepts 在调用 _extract_concepts 前会先取 LLM，这里一并 mock 避免依赖真实 key
    agent._get_llm = lambda: None

    ctx = AgentContext(
        session_id="test",
        request_type="parse_concepts",
        input_data={"syllabus": "# Test Syllabus"},
    )
    await agent.process(ctx)

    result = ctx.agent_results.get("curriculum", {})
    extracted_concepts = result.get("concepts", [])

    assert len(extracted_concepts) == 3
    assert extracted_concepts[0]["concept_id"] == "variable"
    assert extracted_concepts[0]["dependency_ids"] == []
    assert extracted_concepts[1]["concept_id"] == "data_type"
    assert extracted_concepts[1]["dependency_ids"] == ["variable"]
    assert extracted_concepts[2]["concept_id"] == "function"
    assert extracted_concepts[2]["dependency_ids"] == ["variable", "data_type"]


def test_dependency_fallback():
    """Test fallback: dependencies inferred from chapter order."""
    syllabus = """# 第一章：变量
介绍变量的基本概念

# 第二章：数据类型
不同类型的数据

# 第三章：函数
可复用的代码块"""

    concepts = _parse_concepts_from_syllabus(syllabus)

    assert len(concepts) == 3
    assert concepts[0]["dependency_ids"] == []
    assert concepts[1]["dependency_ids"] == [concepts[0]["concept_id"]]
    assert concepts[2]["dependency_ids"] == [concepts[1]["concept_id"]]


@pytest.mark.asyncio
async def test_orchestrator_saves_edges():
    """Test that orchestrator saves dependency edges to knowledge_graph table."""
    concepts = [
        {
            "concept_id": "variable",
            "name": "变量",
            "description": "存储数据的容器",
            "dependency_ids": [],
        },
        {
            "concept_id": "data_type",
            "name": "数据类型",
            "description": "数据的分类",
            "dependency_ids": ["variable"],
        },
        {
            "concept_id": "function",
            "name": "函数",
            "description": "可复用的代码块",
            "dependency_ids": ["variable", "data_type"],
        },
    ]

    agent = OrchestratorAgent()

    async def mock_curriculum_process(ctx):
        ctx.agent_results["curriculum"] = {
            "syllabus": "# Test Syllabus",
            "concepts": concepts,
            "topic": "Python基础",
            "level": "beginner",
        }
        return ctx

    async def mock_tracker_process(ctx):
        ctx.agent_results["knowledge_tracker"] = {
            "mastery": {"variable": 0.3, "data_type": 0.3, "function": 0.3}
        }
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
    await agent.process(ctx)

    edges = storage.get_knowledge_edges("Python基础")
    assert len(edges) == 3

    edge_pairs = [(e["source_concept"], e["target_concept"]) for e in edges]
    assert ("variable", "data_type") in edge_pairs
    assert ("variable", "function") in edge_pairs
    assert ("data_type", "function") in edge_pairs


def test_knowledge_graph_storage():
    """Test add_knowledge_edge and get_knowledge_edges directly."""
    storage.add_knowledge_edge("Python", "variable", "data_type")
    storage.add_knowledge_edge("Python", "data_type", "function")
    storage.add_knowledge_edge("Math", "addition", "multiplication")

    python_edges = storage.get_knowledge_edges("Python")
    assert len(python_edges) == 2

    edge_pairs = [(e["source_concept"], e["target_concept"]) for e in python_edges]
    assert ("variable", "data_type") in edge_pairs
    assert ("data_type", "function") in edge_pairs

    math_edges = storage.get_knowledge_edges("Math")
    assert len(math_edges) == 1
    assert math_edges[0]["source_concept"] == "addition"
    assert math_edges[0]["target_concept"] == "multiplication"

    empty_edges = storage.get_knowledge_edges("Nonexistent")
    assert len(empty_edges) == 0