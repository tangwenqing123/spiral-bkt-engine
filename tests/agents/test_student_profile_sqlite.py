"""
Tests for StudentProfileAgent with SQLite storage.

Covers: update_stats, analyze_history from SQLite, profile persistence.
"""
import pytest
from agents.student_profile_agent import StudentProfileAgent
from agents.base_agent import AgentContext
import storage


@pytest.fixture(autouse=True)
def setup_and_teardown(tmp_path):
    test_db = tmp_path / "test_tutor.db"
    original_db_path = storage.DB_PATH
    original_db_dir = storage.DB_DIR
    
    storage.DB_PATH = test_db
    storage.DB_DIR = tmp_path
    storage._init_tables()
    
    yield
    
    storage.DB_PATH = original_db_path
    storage.DB_DIR = original_db_dir
    
    if test_db.exists():
        test_db.unlink()


@pytest.fixture
def agent():
    return StudentProfileAgent()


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
async def test_update_stats_new_user(agent, context_factory):
    """Test first update for a new user - all default values updated correctly."""
    context = context_factory(
        "test_session_1",
        "update_stats",
        input_data={
            "user_id": "test_user_1",
            "session_id": "test_session_1",
            "concept_id": "c1",
            "is_correct": True,
            "mastery_after": 0.6,
        },
    )
    await agent.process(context)
    
    results = context.agent_results["student_profile"]
    assert results["total_concepts"] == 1
    assert results["overall_mastery_avg"] == 1.0
    assert len(results["strong_topics"]) == 1
    assert results["preferred_level"] == "advanced"


@pytest.mark.asyncio
async def test_update_stats_after_correct(agent, context_factory):
    """Test that strong_topics contains mastered concepts after correct answer."""
    for i in range(2):
        context = context_factory(
            "test_session_2",
            "update_stats",
            input_data={
                "user_id": "test_user_2",
                "session_id": "test_session_2",
                "concept_id": "c1",
                "is_correct": True,
                "mastery_after": 0.9 if i == 1 else 0.5,
            },
        )
        await agent.process(context)
    
    results = context.agent_results["student_profile"]
    strong_topics = [t["concept_id"] for t in results["strong_topics"]]
    assert "c1" in strong_topics


@pytest.mark.asyncio
async def test_update_stats_after_wrong(agent, context_factory):
    """Test that concept enters weak_topics after multiple wrong answers."""
    for i in range(3):
        context = context_factory(
            "test_session_3",
            "update_stats",
            input_data={
                "user_id": "test_user_3",
                "session_id": "test_session_3",
                "concept_id": "c1",
                "is_correct": False,
                "mastery_after": 0.2,
            },
        )
        await agent.process(context)
    
    results = context.agent_results["student_profile"]
    weak_topics = [t["concept_id"] for t in results["weak_topics"]]
    assert "c1" in weak_topics


@pytest.mark.asyncio
async def test_update_stats_adjust_P_init(agent, context_factory):
    """Test that learning_speed is fast, P_init is increased."""
    for i in range(2):
        context = context_factory(
            "test_session_4",
            "update_stats",
            input_data={
                "user_id": "test_user_4",
                "session_id": "test_session_4",
                "concept_id": f"c{i+1}",
                "is_correct": True,
                "mastery_after": 0.9,
            },
        )
        await agent.process(context)
    
    results = context.agent_results["student_profile"]
    assert results["suggested_P_init"] > 0.3


@pytest.mark.asyncio
async def test_analyze_history_from_sqlite(agent, context_factory):
    """Test analyze_history reads data from SQLite."""
    storage.save_session({
        "session_id": "test_session_5",
        "user_id": "test_user_5",
        "topic": "math",
        "status": "completed",
    })
    storage.record_answer({
        "session_id": "test_session_5",
        "user_id": "test_user_5",
        "concept_id": "c1",
        "is_correct": True,
        "mastery_after": 0.85,
    })
    
    context = context_factory(
        "test_session_5",
        "analyze_history",
        input_data={"user_id": "test_user_5"},
    )
    await agent.process(context)
    
    results = context.agent_results["student_profile"]
    assert results["total_sessions"] >= 1
    assert results["avg_mastery"] > 0.0


@pytest.mark.asyncio
async def test_update_stats_persistence(agent, context_factory):
    """Test that profile persists after update and re-read."""
    context = context_factory(
        "test_session_6",
        "update_stats",
        input_data={
            "user_id": "test_user_6",
            "session_id": "test_session_6",
            "concept_id": "c1",
            "is_correct": True,
            "mastery_after": 0.8,
        },
    )
    await agent.process(context)
    
    profile = storage.get_profile("test_user_6")
    assert profile is not None
    assert profile["total_concepts"] == 1
    assert profile["overall_mastery_avg"] == 1.0
