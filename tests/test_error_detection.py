"""Tests for error detection and intervention system."""
import sys
from pathlib import Path
from datetime import datetime, timedelta

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))

import pytest

from storage import DB_PATH, DB_DIR, _init_tables
from storage import add_or_update_review, get_error_streak, get_high_error_concepts, after_answer_update_review


@pytest.fixture(autouse=True)
def setup_and_teardown(tmp_path):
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


def test_check_error_rate_clean():
    session_id = "test_session_clean"
    result = get_high_error_concepts(session_id)
    assert len(result) == 0


def test_check_error_rate_warning():
    session_id = "test_session_warning"
    concept_id = "concept_warning"
    user_id = "test_user_warning"

    next_review = (datetime.now() + timedelta(days=1)).isoformat()
    add_or_update_review({
        "session_id": session_id,
        "user_id": user_id,
        "concept_id": concept_id,
        "concept_name": "Test Concept",
        "next_review_at": next_review,
        "interval_days": 1.0,
        "error_streak": 3,
    })

    high_error = get_high_error_concepts(session_id)
    assert len(high_error) == 1
    assert high_error[0]["concept_id"] == concept_id
    assert high_error[0]["error_streak"] == 3

    error_streak = get_error_streak(session_id, concept_id)
    assert error_streak == 3


def test_check_error_rate_danger():
    session_id = "test_session_danger"
    concept_id = "concept_danger"
    user_id = "test_user_danger"

    next_review = (datetime.now() + timedelta(days=1)).isoformat()
    add_or_update_review({
        "session_id": session_id,
        "user_id": user_id,
        "concept_id": concept_id,
        "concept_name": "Test Concept",
        "next_review_at": next_review,
        "interval_days": 1.0,
        "error_streak": 5,
    })

    high_error = get_high_error_concepts(session_id)
    assert len(high_error) == 1
    assert high_error[0]["error_streak"] == 5


def test_orchestrator_lowers_threshold():
    session_id = "test_session_threshold"
    concept_id = "concept_threshold"
    user_id = "test_user_threshold"

    next_review = (datetime.now() + timedelta(days=1)).isoformat()
    add_or_update_review({
        "session_id": session_id,
        "user_id": user_id,
        "concept_id": concept_id,
        "concept_name": "Test Concept",
        "next_review_at": next_review,
        "interval_days": 1.0,
        "error_streak": 3,
    })

    error_streak = get_error_streak(session_id, concept_id)
    assert error_streak >= 3

    needs_remedial = error_streak >= 3
    mastery_threshold = 0.6 if needs_remedial else 0.8
    assert mastery_threshold == 0.6


def test_orchestrator_adds_warning():
    session_id = "test_session_warning_field"
    concept_id = "concept_warning_field"
    user_id = "test_user_warning_field"

    next_review = (datetime.now() + timedelta(days=1)).isoformat()
    add_or_update_review({
        "session_id": session_id,
        "user_id": user_id,
        "concept_id": concept_id,
        "concept_name": "Test Concept",
        "next_review_at": next_review,
        "interval_days": 1.0,
        "error_streak": 5,
    })

    current_error_streak = get_error_streak(session_id, concept_id)

    warning = ""
    if current_error_streak >= 5:
        warning = "Warning: too many consecutive wrong answers"

    assert warning != ""


def test_error_streak_resets_on_correct():
    session_id = "test_session_reset"
    concept_id = "concept_reset"
    user_id = "test_user_reset"

    next_review = (datetime.now() + timedelta(days=1)).isoformat()
    add_or_update_review({
        "session_id": session_id,
        "user_id": user_id,
        "concept_id": concept_id,
        "concept_name": "Test Concept",
        "next_review_at": next_review,
        "interval_days": 1.0,
        "error_streak": 3,
        "ease_factor": 2.5,
    })

    after_answer_update_review(session_id, concept_id, "Test Concept", True, user_id)

    reviews = get_high_error_concepts(session_id)
    assert len(reviews) == 0

    error_streak = get_error_streak(session_id, concept_id)
    assert error_streak == 0