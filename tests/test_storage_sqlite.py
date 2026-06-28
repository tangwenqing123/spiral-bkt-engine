"""
Tests for SQLite storage implementation.

Covers: table creation, save_session merge strategy, load_session,
list_sessions, delete_session, record_answer, update_profile.
"""
import json
import pytest
import sqlite3
import sys
from pathlib import Path
from unittest import mock

import storage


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


def test_tables_created():
    """Test that all 5 tables are created."""
    conn = sqlite3.connect(str(storage.DB_PATH))
    cursor = conn.cursor()

    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = [row[0] for row in cursor.fetchall()]

    assert "users" in tables
    assert "sessions" in tables
    assert "concepts" in tables
    assert "answers" in tables
    assert "profiles" in tables

    conn.close()


def test_save_session_create():
    """Test creating a new session."""
    session_data = {
        "session_id": "test-session-1",
        "topic": "Python Basics",
        "level": "beginner",
        "current_index": 0,
        "total_concepts": 5,
        "status": "in_progress",
        "concepts": ["variables", "functions"],
        "mastery": {"variables": 0.5, "functions": 0.3},
    }

    storage.save_session(session_data)

    loaded = storage.load_session("test-session-1")
    assert loaded is not None
    assert loaded["session_id"] == "test-session-1"
    assert loaded["topic"] == "Python Basics"
    assert loaded["level"] == "beginner"
    assert loaded["current_index"] == 0
    assert loaded["concepts"] == ["variables", "functions"]
    assert loaded["mastery"] == {"variables": 0.5, "functions": 0.3}
    assert "created_at" in loaded
    assert "updated_at" in loaded


def test_save_session_merge_strategy():
    """Test that save_session uses merge strategy (new fields overwrite, old fields preserved)."""
    storage.save_session({
        "session_id": "test-session-2",
        "topic": "Original Topic",
        "level": "beginner",
        "custom_field": "original_value",
    })

    storage.save_session({
        "session_id": "test-session-2",
        "topic": "Updated Topic",
        "current_index": 2,
    })

    loaded = storage.load_session("test-session-2")
    assert loaded["topic"] == "Updated Topic"
    assert loaded["level"] == "beginner"
    assert loaded["current_index"] == 2
    assert loaded["custom_field"] == "original_value"


def test_load_session_nonexistent():
    """Test loading a non-existent session returns None."""
    loaded = storage.load_session("nonexistent-session")
    assert loaded is None


def test_list_sessions():
    """Test listing sessions."""
    storage.save_session({"session_id": "session-1", "topic": "Topic A", "level": "beginner"})
    storage.save_session({"session_id": "session-2", "topic": "Topic B", "level": "intermediate"})

    sessions = storage.list_sessions()

    assert len(sessions) == 2
    session_ids = [s["id"] for s in sessions]
    assert "session-1" in session_ids
    assert "session-2" in session_ids


def test_delete_session():
    """Test deleting a session removes it and related data."""
    storage.save_session({"session_id": "session-to-delete", "topic": "Test"})

    assert storage.load_session("session-to-delete") is not None

    storage.delete_session("session-to-delete")

    assert storage.load_session("session-to-delete") is None


def test_record_answer():
    """Test recording an answer."""
    answer_data = {
        "session_id": "answer-test-session",
        "user_id": "user-1",
        "concept_id": "concept-1",
        "question": "What is 2+2?",
        "correct_answer": "4",
        "user_answer": "4",
        "is_correct": True,
        "mastery_before": 0.5,
        "mastery_after": 0.7,
    }

    storage.record_answer(answer_data)

    answers = storage.get_session_answers("answer-test-session")
    assert len(answers) == 1
    answer = answers[0]
    assert answer["concept_id"] == "concept-1"
    assert answer["is_correct"] is True
    assert answer["mastery_before"] == 0.5
    assert answer["mastery_after"] == 0.7


def test_get_user_answers():
    """Test getting answers for a user."""
    storage.record_answer({
        "session_id": "user-answers-session",
        "user_id": "test-user",
        "concept_id": "c1",
        "is_correct": True,
    })
    storage.record_answer({
        "session_id": "user-answers-session",
        "user_id": "test-user",
        "concept_id": "c2",
        "is_correct": False,
    })

    answers = storage.get_user_answers("test-user")
    assert len(answers) == 2


def test_update_profile():
    """Test updating user profile."""
    profile_data = {
        "total_concepts": 10,
        "overall_mastery_avg": 0.75,
        "strong_topics": ["python", "math"],
        "weak_topics": ["physics"],
        "learning_speed": 1.2,
        "suggested_P_init": 0.4,
    }

    storage.update_profile("profile-user", profile_data)

    profile = storage.get_profile("profile-user")
    assert profile is not None
    assert profile["total_concepts"] == 10
    assert profile["overall_mastery_avg"] == 0.75
    assert profile["strong_topics"] == ["python", "math"]
    assert profile["weak_topics"] == ["physics"]
    assert profile["learning_speed"] == 1.2


def test_get_profile_nonexistent():
    """Test getting a non-existent profile returns None."""
    profile = storage.get_profile("nonexistent-user")
    assert profile is None


def test_create_and_get_user():
    """Test creating and getting a user."""
    user = storage.create_user("test-user-1", "Test User")

    assert user["user_id"] == "test-user-1"
    assert user["name"] == "Test User"

    retrieved = storage.get_user("test-user-1")
    assert retrieved is not None
    assert retrieved["user_id"] == "test-user-1"
    assert retrieved["name"] == "Test User"


def test_save_and_get_concept():
    """Test saving and getting a concept."""
    concept = {
        "concept_id": "concept-abc",
        "name": "Variables",
        "description": "Containers for storing data",
        "dependency_ids": [],
        "mastery_history": [{"timestamp": "2024-01-01", "mastery": 0.5}],
        "teaching_cache": {"content": "explanation"},
    }

    storage.save_concept("session-concept", concept)

    concepts = storage.get_session_concepts("session-concept")
    assert len(concepts) == 1
    c = concepts[0]
    assert c["concept_id"] == "concept-abc"
    assert c["name"] == "Variables"
    assert c["mastery_history"] == [{"timestamp": "2024-01-01", "mastery": 0.5}]


def test_update_concept_mastery():
    """Test updating concept mastery."""
    storage.save_concept("session-m mastery", {"concept_id": "mastery-test"})

    storage.update_concept_mastery("session-m mastery", "mastery-test", 0.8)

    concepts = storage.get_session_concepts("session-m mastery")
    assert len(concepts) == 1
    history = concepts[0]["mastery_history"]
    assert len(history) == 1
    assert history[0]["mastery"] == 0.8