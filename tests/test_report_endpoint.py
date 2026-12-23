"""Tests for /api/report endpoint with auth."""
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))

import pytest
from fastapi.testclient import TestClient

from server import app
from storage import DB_PATH, DB_DIR, _init_tables, create_user, create_token

client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_and_teardown(tmp_path):
    """Setup: use temporary database for each test."""
    test_db = tmp_path / "test_tutor.db"
    original_db_path = DB_PATH

    import storage
    storage.DB_PATH = test_db
    storage.DB_DIR = tmp_path
    storage._init_tables()

    yield

    storage.DB_PATH = original_db_path
    storage.DB_DIR = original_db_path.parent

    if test_db.exists():
        test_db.unlink()


@pytest.fixture
def auth_headers():
    """Create a test user and return auth headers."""
    create_user("test_user", "test_user")
    token = create_token("test_user", "test_user")
    return {"Authorization": f"Bearer {token}"}


def test_report_nonexistent_session(auth_headers):
    """Test that non-existent session returns error."""
    response = client.get("/api/report?session_id=nonexistent_session", headers=auth_headers)
    data = response.json()
    assert "error" in data
    assert "会话不存在" in data["error"]


@pytest.mark.llm
def test_report_summary_fields(auth_headers):
    """Test report returns complete summary fields after session + teach + answer."""
    start_response = client.post(
        "/api/tutor/start",
        json={"topic": "Python基础", "level": "beginner"},
        headers=auth_headers,
    )
    start_data = start_response.json()
    session_id = start_data["session_id"]

    teach_response = client.post(
        "/api/tutor/teach",
        json={"session_id": session_id},
        headers=auth_headers,
    )
    teach_data = teach_response.json()
    concept_id = teach_data["concept_id"]

    answer_response = client.post(
        "/api/tutor/answer",
        json={"session_id": session_id, "concept_id": concept_id, "answer": "A"},
        headers=auth_headers,
    )

    report_response = client.get(
        f"/api/report?session_id={session_id}",
        headers=auth_headers,
    )
    report_data = report_response.json()

    assert "summary" in report_data
    summary = report_data["summary"]
    assert "topic" in summary
    assert summary["topic"] == "Python基础"
    assert "level" in summary
    assert "status" in summary
    assert "total_concepts" in summary
    assert summary["total_concepts"] > 0
    assert "mastered_count" in summary
    assert "completion_rate" in summary
    assert "overall_mastery_avg" in summary
    assert "created_at" in summary
    assert "updated_at" in summary
    assert "duration" in summary

    assert "concept_breakdown" in report_data
    assert len(report_data["concept_breakdown"]) > 0

    assert "strengths" in report_data
    assert "weaknesses" in report_data
    assert "knowledge_graph" in report_data
    assert "nodes" in report_data["knowledge_graph"]
    assert "edges" in report_data["knowledge_graph"]
    assert "recommendations" in report_data


@pytest.mark.llm
def test_report_weaknesses(auth_headers):
    """Test that weaknesses are detected after wrong answers."""
    start_response = client.post(
        "/api/tutor/start",
        json={"topic": "Python基础", "level": "beginner"},
        headers=auth_headers,
    )
    start_data = start_response.json()
    session_id = start_data["session_id"]

    for _ in range(3):
        teach_response = client.post(
            "/api/tutor/teach",
            json={"session_id": session_id},
            headers=auth_headers,
        )
        if "error" in teach_response.json():
            break
        teach_data = teach_response.json()
        concept_id = teach_data["concept_id"]

        client.post(
            "/api/tutor/answer",
            json={"session_id": session_id, "concept_id": concept_id, "answer": "Z"},
            headers=auth_headers,
        )

    report_response = client.get(
        f"/api/report?session_id={session_id}",
        headers=auth_headers,
    )
    report_data = report_response.json()

    assert "weaknesses" in report_data
    assert len(report_data["weaknesses"]) > 0

    assert "recommendations" in report_data
    assert len(report_data["recommendations"]) > 0


@pytest.mark.llm
def test_report_knowledge_graph(auth_headers):
    """Test that knowledge graph contains nodes and edges."""
    start_response = client.post(
        "/api/tutor/start",
        json={"topic": "Python基础", "level": "beginner"},
        headers=auth_headers,
    )
    start_data = start_response.json()
    session_id = start_data["session_id"]

    report_response = client.get(
        f"/api/report?session_id={session_id}",
        headers=auth_headers,
    )
    report_data = report_response.json()

    kg = report_data["knowledge_graph"]
    assert "nodes" in kg
    assert len(kg["nodes"]) > 0
    assert "edges" in kg
