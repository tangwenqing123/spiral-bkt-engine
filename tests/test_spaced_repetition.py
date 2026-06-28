"""Tests for spaced repetition (reviews table and algorithms)."""
import sys
from pathlib import Path
from datetime import datetime, timedelta

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))

import pytest

from storage import DB_PATH, DB_DIR, _init_tables
from storage import add_or_update_review, get_due_reviews, get_pending_reviews, after_answer_update_review, get_profile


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


def test_add_review():
    """Test adding a new review record."""
    session_id = "test_session_1"
    concept_id = "concept_1"
    concept_name = "测试概念"

    next_review = (datetime.now() + timedelta(days=1)).isoformat()

    add_or_update_review({
        "session_id": session_id,
        "user_id": "test_user",
        "concept_id": concept_id,
        "concept_name": concept_name,
        "next_review_at": next_review,
        "interval_days": 1.0,
    })

    reviews = get_pending_reviews(session_id)
    assert len(reviews) == 1
    assert reviews[0]["concept_id"] == concept_id
    assert reviews[0]["concept_name"] == concept_name
    assert reviews[0]["interval_days"] == 1.0
    assert reviews[0]["review_count"] == 0


def test_update_review_correct():
    """Test that correct answer doubles the interval."""
    session_id = "test_session_2"
    concept_id = "concept_2"

    next_review = (datetime.now() + timedelta(days=1)).isoformat()
    add_or_update_review({
        "session_id": session_id,
        "user_id": "test_user",
        "concept_id": concept_id,
        "concept_name": "测试概念2",
        "next_review_at": next_review,
        "interval_days": 1.0,
        "ease_factor": 2.5,
    })

    after_answer_update_review(session_id, concept_id, "测试概念2", True, "test_user")

    reviews = get_pending_reviews(session_id)
    assert len(reviews) == 1
    assert reviews[0]["interval_days"] == 2.5
    assert reviews[0]["error_streak"] == 0
    assert reviews[0]["review_count"] == 1


def test_update_review_wrong():
    """Test that wrong answer halves the interval and increments error_streak."""
    session_id = "test_session_3"
    concept_id = "concept_3"

    next_review = (datetime.now() + timedelta(days=2)).isoformat()
    add_or_update_review({
        "session_id": session_id,
        "user_id": "test_user",
        "concept_id": concept_id,
        "concept_name": "测试概念3",
        "next_review_at": next_review,
        "interval_days": 2.0,
        "error_streak": 0,
    })

    after_answer_update_review(session_id, concept_id, "测试概念3", False, "test_user")

    reviews = get_pending_reviews(session_id)
    assert len(reviews) == 1
    assert reviews[0]["interval_days"] == 1.0
    assert reviews[0]["error_streak"] == 1
    assert reviews[0]["review_count"] == 1


def test_error_streak_triggers_remedial():
    """Test that 3 consecutive wrong answers mark concept for remedial practice."""
    session_id = "test_session_4"
    concept_id = "concept_4"
    user_id = "test_user_4"

    from storage import create_user, update_profile
    create_user(user_id)
    update_profile(user_id, {"concept_stats": {}})

    next_review = (datetime.now() + timedelta(days=1)).isoformat()
    add_or_update_review({
        "session_id": session_id,
        "user_id": user_id,
        "concept_id": concept_id,
        "concept_name": "测试概念4",
        "next_review_at": next_review,
        "interval_days": 1.0,
        "error_streak": 0,
    })

    after_answer_update_review(session_id, concept_id, "测试概念4", False, user_id)
    after_answer_update_review(session_id, concept_id, "测试概念4", False, user_id)
    after_answer_update_review(session_id, concept_id, "测试概念4", False, user_id)

    reviews = get_pending_reviews(session_id)
    assert reviews[0]["error_streak"] == 3

    profile = get_profile(user_id)
    assert profile is not None
    concept_stats = profile["concept_stats"]
    assert concept_id in concept_stats
    assert concept_stats[concept_id].get("needs_remedial") is True
    assert concept_stats[concept_id].get("error_streak") == 3


def test_get_due_reviews():
    """Test querying due reviews."""
    session_id = "test_session_5"
    concept_id_due = "concept_due"
    concept_id_not_due = "concept_not_due"
    user_id = "test_user_5"

    past_time = (datetime.now() - timedelta(hours=1)).isoformat()
    future_time = (datetime.now() + timedelta(hours=1)).isoformat()

    add_or_update_review({
        "session_id": session_id,
        "user_id": user_id,
        "concept_id": concept_id_due,
        "concept_name": "到期概念",
        "next_review_at": past_time,
        "interval_days": 1.0,
    })

    add_or_update_review({
        "session_id": session_id,
        "user_id": user_id,
        "concept_id": concept_id_not_due,
        "concept_name": "未到期概念",
        "next_review_at": future_time,
        "interval_days": 1.0,
    })

    due_reviews = get_due_reviews(user_id)
    assert len(due_reviews) == 1
    assert due_reviews[0]["concept_id"] == concept_id_due


def test_review_interval_cap():
    """Test that interval doesn't exceed 14 days."""
    session_id = "test_session_6"
    concept_id = "concept_6"
    user_id = "test_user_6"

    next_review = (datetime.now() + timedelta(days=10)).isoformat()
    add_or_update_review({
        "session_id": session_id,
        "user_id": user_id,
        "concept_id": concept_id,
        "concept_name": "测试概念6",
        "next_review_at": next_review,
        "interval_days": 10.0,
        "ease_factor": 2.5,
    })

    after_answer_update_review(session_id, concept_id, "测试概念6", True, user_id)

    reviews = get_pending_reviews(session_id)
    assert len(reviews) == 1
    assert reviews[0]["interval_days"] == 14.0


def test_interval_minimum():
    """Test that interval doesn't go below 0.5 days."""
    session_id = "test_session_7"
    concept_id = "concept_7"
    user_id = "test_user_7"

    next_review = (datetime.now() + timedelta(hours=12)).isoformat()
    add_or_update_review({
        "session_id": session_id,
        "user_id": user_id,
        "concept_id": concept_id,
        "concept_name": "测试概念7",
        "next_review_at": next_review,
        "interval_days": 0.5,
        "error_streak": 0,
    })

    after_answer_update_review(session_id, concept_id, "测试概念7", False, user_id)

    reviews = get_pending_reviews(session_id)
    assert len(reviews) == 1
    assert reviews[0]["interval_days"] == 0.5
    assert reviews[0]["error_streak"] == 1