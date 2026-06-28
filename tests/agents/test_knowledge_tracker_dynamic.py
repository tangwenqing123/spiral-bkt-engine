"""
Tests for dynamic BKT parameters in KnowledgeTrackerAgent.

Covers: custom P_init, default P_init, custom params, default params.
"""
import pytest
from agents.knowledge_tracker_agent import KnowledgeTrackerAgent
from agents.base_agent import AgentContext


@pytest.fixture
def agent():
    return KnowledgeTrackerAgent()


@pytest.fixture
def context_factory():
    def make_context(session_id, request_type, input_data=None, state=None):
        return AgentContext(
            session_id=session_id,
            request_type=request_type,
            input_data=input_data or {},
            state=state or {},
        )
    return make_context


@pytest.mark.asyncio
async def test_init_with_custom_P_init(agent, context_factory):
    """Test that init_concepts respects custom P_init."""
    context = context_factory(
        "test-session-1",
        "init_concepts",
        input_data={
            "concepts": [{"concept_id": "c1"}],
            "P_init": 0.5,
        },
    )
    await agent.process(context)
    
    results = context.agent_results["knowledge_tracker"]
    assert results["mastery"]["c1"] == 0.5


@pytest.mark.asyncio
async def test_init_with_default(agent, context_factory):
    """Test that init_concepts uses default P_init=0.3 when not specified."""
    context = context_factory(
        "test-session-2",
        "init_concepts",
        input_data={
            "concepts": [{"concept_id": "c1"}],
        },
    )
    await agent.process(context)
    
    results = context.agent_results["knowledge_tracker"]
    assert results["mastery"]["c1"] == 0.3


@pytest.mark.asyncio
async def test_update_with_custom_params(agent, context_factory):
    """Test that update_mastery respects custom params (P_learn)."""
    init_context = context_factory(
        "test-session-3",
        "init_concepts",
        input_data={"concepts": [{"concept_id": "c1"}]},
    )
    await agent.process(init_context)
    
    context = context_factory(
        "test-session-3",
        "update_mastery",
        input_data={
            "concept_id": "c1",
            "is_correct": True,
            "params": {
                    "P_init": 0.3,
                    "P_learn": 0.5,
                    "P_guess": 0.1,
                    "P_slip": 0.1,
                },
        },
        state={"concepts": [{"concept_id": "c1"}], "current_index": 0},
    )
    await agent.process(context)
    
    results = context.agent_results["knowledge_tracker"]
    new_mastery = results["new_mastery"]
    assert new_mastery > 0.3


@pytest.mark.asyncio
async def test_update_without_params(agent, context_factory):
    """Test that update_mastery uses default params when not specified."""
    init_context = context_factory(
        "test-session-4",
        "init_concepts",
        input_data={"concepts": [{"concept_id": "c1"}]},
    )
    await agent.process(init_context)
    
    context = context_factory(
        "test-session-4",
        "update_mastery",
        input_data={
            "concept_id": "c1",
            "is_correct": True,
        },
        state={"concepts": [{"concept_id": "c1"}], "current_index": 0},
    )
    await agent.process(context)
    
    results = context.agent_results["knowledge_tracker"]
    assert "new_mastery" in results
    assert results["new_mastery"] > 0.3
