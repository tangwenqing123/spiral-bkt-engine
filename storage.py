"""
Storage - Session Persistence with SQLite

Uses SQLite 5-table design for session management.
Pure Python, uses only standard library.
"""
import json
import os
import sqlite3
import hashlib
from pathlib import Path
from datetime import datetime, timedelta
from typing import Any


# Database path
DB_DIR = Path(__file__).parent / "sessions_db"
DB_PATH = DB_DIR / "tutor.db"

# JSON fields in sessions table that need serialization
SESSION_JSON_FIELDS = {"concepts", "mastery", "teaching_cache"}


def _ensure_dir():
    """Ensure storage directory exists."""
    DB_DIR.mkdir(exist_ok=True)


def _get_connection() -> sqlite3.Connection:
    """Get a database connection with WAL mode and 5s timeout."""
    _ensure_dir()
    conn = sqlite3.connect(str(DB_PATH), timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def _init_tables() -> None:
    """Initialize database tables if they don't exist."""
    conn = _get_connection()
    cursor = conn.cursor()

    cursor.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            user_id         TEXT PRIMARY KEY,
            name            TEXT DEFAULT '',
            password_hash   TEXT DEFAULT '',
            created_at      TEXT NOT NULL,
            updated_at      TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS sessions (
            session_id      TEXT PRIMARY KEY,
            user_id         TEXT DEFAULT 'anonymous',
            topic           TEXT DEFAULT '',
            level           TEXT DEFAULT 'beginner',
            syllabus        TEXT DEFAULT '',
            current_index   INTEGER DEFAULT 0,
            total_concepts  INTEGER DEFAULT 0,
            status          TEXT DEFAULT 'in_progress',
            concepts        TEXT DEFAULT '[]',
            mastery         TEXT DEFAULT '{}',
            teaching_cache  TEXT DEFAULT '{}',
            extra           TEXT DEFAULT '{}',
            created_at      TEXT NOT NULL,
            updated_at      TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS concepts (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id      TEXT NOT NULL,
            concept_id      TEXT NOT NULL,
            name            TEXT DEFAULT '',
            description     TEXT DEFAULT '',
            dependency_ids  TEXT DEFAULT '[]',
            mastery_history TEXT DEFAULT '[]',
            teaching_cache  TEXT DEFAULT '{}'
        );

        CREATE TABLE IF NOT EXISTS answers (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id      TEXT NOT NULL,
            user_id         TEXT DEFAULT 'anonymous',
            concept_id      TEXT NOT NULL,
            question        TEXT DEFAULT '',
            correct_answer  TEXT DEFAULT '',
            user_answer     TEXT DEFAULT '',
            is_correct      INTEGER DEFAULT 0,
            mastery_before  REAL DEFAULT 0.0,
            mastery_after   REAL DEFAULT 0.0,
            answered_at     TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS profiles (
            user_id             TEXT PRIMARY KEY,
            total_concepts      INTEGER DEFAULT 0,
            overall_mastery_avg REAL DEFAULT 0.0,
            concept_stats       TEXT DEFAULT '{}',
            strong_topics       TEXT DEFAULT '[]',
            weak_topics         TEXT DEFAULT '[]',
            learning_speed      REAL DEFAULT 1.0,
            suggested_P_init    REAL DEFAULT 0.3,
            suggested_P_learn   REAL DEFAULT 0.2,
            preferred_level     TEXT DEFAULT 'beginner',
            updated_at          TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS knowledge_graph (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            topic           TEXT NOT NULL,
            source_concept  TEXT NOT NULL,
            target_concept  TEXT NOT NULL,
            created_at      TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS reviews (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id      TEXT NOT NULL,
            user_id         TEXT DEFAULT 'anonymous',
            concept_id      TEXT NOT NULL,
            concept_name    TEXT DEFAULT '',
            last_reviewed   TEXT,
            next_review_at  TEXT NOT NULL,
            interval_days   REAL DEFAULT 1.0,
            ease_factor     REAL DEFAULT 2.5,
            error_streak    INTEGER DEFAULT 0,
            review_count    INTEGER DEFAULT 0,
            UNIQUE(session_id, concept_id)
        );

        CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions(user_id);
        CREATE INDEX IF NOT EXISTS idx_concepts_session_id ON concepts(session_id);
        CREATE INDEX IF NOT EXISTS idx_concepts_concept_id ON concepts(concept_id);
        CREATE INDEX IF NOT EXISTS idx_answers_session_id ON answers(session_id);
        CREATE INDEX IF NOT EXISTS idx_answers_user_id ON answers(user_id);
        CREATE INDEX IF NOT EXISTS idx_answers_concept_id ON answers(concept_id);

        CREATE TABLE IF NOT EXISTS auth_tokens (
            token       TEXT PRIMARY KEY,
            user_id     TEXT NOT NULL,
            username    TEXT NOT NULL,
            created_at  TEXT NOT NULL,
            expires_at  TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_auth_tokens_user_id ON auth_tokens(user_id);
        CREATE INDEX IF NOT EXISTS idx_auth_tokens_expires_at ON auth_tokens(expires_at);
    """)

    conn.commit()
    conn.close()


def _migrate_from_json() -> None:
    """Migrate old JSON files to SQLite if DB doesn't exist yet."""
    if DB_PATH.exists():
        return

    _ensure_dir()
    json_files = list(DB_DIR.glob("*.json"))
    if not json_files:
        return

    _init_tables()
    conn = _get_connection()
    cursor = conn.cursor()

    for file_path in json_files:
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            session_id = data.get("session_id")
            if not session_id:
                continue

            concepts = json.dumps(data.get("concepts", []))
            mastery = json.dumps(data.get("mastery", {}))
            teaching_cache = json.dumps(data.get("teaching_cache", {}))

            now = datetime.now().isoformat()
            created_at = data.get("created_at", now)
            updated_at = data.get("updated_at", now)

            cursor.execute("""
                INSERT OR IGNORE INTO sessions (
                    session_id, user_id, topic, level, syllabus,
                    current_index, total_concepts, status,
                    concepts, mastery, teaching_cache,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                session_id,
                data.get("user_id", "anonymous"),
                data.get("topic", ""),
                data.get("level", "beginner"),
                data.get("syllabus", ""),
                data.get("current_index", 0),
                data.get("total_concepts", 0),
                data.get("status", "in_progress"),
                concepts,
                mastery,
                teaching_cache,
                created_at,
                updated_at,
            ))
        except (json.JSONDecodeError, IOError, Exception):
            continue

    conn.commit()
    conn.close()


_init_tables()
_migrate_from_json()


# ==================== Old API (Backward Compatibility) ====================


SESSION_SCHEMA_FIELDS = {
    "session_id", "user_id", "topic", "level", "syllabus",
    "current_index", "total_concepts", "status",
    "concepts", "mastery", "teaching_cache",
    "created_at", "updated_at", "extra"
}


def save_session(session_data: dict) -> None:
    """
    Save session data with merge strategy.

    Args:
        session_data: Session data dict, must contain 'session_id'
    """
    session_id = session_data.get("session_id")
    if not session_id:
        raise ValueError("session_data must contain 'session_id'")

    existing = load_session(session_id) or {}
    merged = {**existing, **session_data}

    merged["updated_at"] = datetime.now().isoformat()
    if "created_at" not in merged:
        merged["created_at"] = merged["updated_at"]

    extra_fields = {}
    for key in list(merged.keys()):
        if key not in SESSION_SCHEMA_FIELDS:
            extra_fields[key] = merged.pop(key)

    for field in SESSION_JSON_FIELDS:
        if field in merged:
            merged[field] = json.dumps(merged[field])

    merged["extra"] = json.dumps(extra_fields)

    conn = _get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT OR REPLACE INTO sessions (
            session_id, user_id, topic, level, syllabus,
            current_index, total_concepts, status,
            concepts, mastery, teaching_cache,
            extra, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        merged.get("session_id"),
        merged.get("user_id", "anonymous"),
        merged.get("topic", ""),
        merged.get("level", "beginner"),
        merged.get("syllabus", ""),
        merged.get("current_index", 0),
        merged.get("total_concepts", 0),
        merged.get("status", "in_progress"),
        merged.get("concepts", "[]"),
        merged.get("mastery", "{}"),
        merged.get("teaching_cache", "{}"),
        merged.get("extra", "{}"),
        merged.get("created_at"),
        merged.get("updated_at"),
    ))

    conn.commit()
    conn.close()


def load_session(session_id: str) -> dict | None:
    """
    Load session data.

    Args:
        session_id: The session ID to load

    Returns:
        Session data dict, or None if not found
    """
    conn = _get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM sessions WHERE session_id = ?", (session_id,))
    row = cursor.fetchone()

    conn.close()

    if row is None:
        return None

    result = dict(row)

    for field in SESSION_JSON_FIELDS:
        if field in result:
            try:
                result[field] = json.loads(result[field])
            except (json.JSONDecodeError, TypeError):
                result[field] = {} if field == "mastery" or field == "teaching_cache" else []

    extra = result.pop("extra", "{}")
    try:
        extra_data = json.loads(extra)
        result.update(extra_data)
    except (json.JSONDecodeError, TypeError):
        pass

    return result


def list_sessions(user_id: str = None) -> list[dict]:
    """
    List all saved sessions (summary only).

    Args:
        user_id: Optional user ID to filter sessions

    Returns:
        List of session summaries, sorted by updated_at descending
    """
    conn = _get_connection()
    cursor = conn.cursor()

    if user_id:
        cursor.execute("""
            SELECT session_id, topic, level, current_index, total_concepts,
                   status, created_at, updated_at
            FROM sessions WHERE user_id = ? ORDER BY updated_at DESC
        """, (user_id,))
    else:
        cursor.execute("""
            SELECT session_id, topic, level, current_index, total_concepts,
                   status, created_at, updated_at
            FROM sessions ORDER BY updated_at DESC
        """)

    sessions = []
    for row in cursor.fetchall():
        sessions.append({
            "id": row["session_id"],
            "topic": row["topic"],
            "level": row["level"],
            "current_index": row["current_index"],
            "total_concepts": row["total_concepts"],
            "status": row["status"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        })

    conn.close()
    return sessions


def delete_session(session_id: str) -> None:
    """
    Delete a session and related data.

    Args:
        session_id: The session ID to delete
    """
    conn = _get_connection()
    cursor = conn.cursor()

    cursor.execute("DELETE FROM answers WHERE session_id = ?", (session_id,))
    cursor.execute("DELETE FROM concepts WHERE session_id = ?", (session_id,))
    cursor.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))

    conn.commit()
    conn.close()


# ==================== New API - Users ====================


def create_user(user_id: str, name: str = "") -> dict:
    """
    Create a new user.

    Args:
        user_id: Unique user ID
        name: User display name

    Returns:
        Created user data
    """
    now = datetime.now().isoformat()

    conn = _get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT OR REPLACE INTO users (user_id, name, created_at, updated_at)
        VALUES (?, ?, ?, ?)
    """, (user_id, name, now, now))

    conn.commit()
    conn.close()

    return {"user_id": user_id, "name": name, "created_at": now, "updated_at": now}


def get_user(user_id: str) -> dict | None:
    """
    Get user by ID.

    Args:
        user_id: User ID to search

    Returns:
        User dict or None
    """
    conn = _get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()

    conn.close()

    return dict(row) if row else None


def get_user_by_username(username: str) -> dict | None:
    """
    Get user by username.

    Args:
        username: Username to search

    Returns:
        User dict or None
    """
    conn = _get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM users WHERE name = ?", (username,))
    row = cursor.fetchone()

    conn.close()

    return dict(row) if row else None


def hash_password(password: str) -> str:
    """
    Hash password using SHA-256.

    Args:
        password: Plain text password

    Returns:
        Hashed password string
    """
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def create_user_with_password(username: str, password: str) -> str | None:
    """
    Create a new user with password.

    Args:
        username: Username
        password: Password

    Returns:
        user_id if created successfully, None if username already exists
    """
    if get_user_by_username(username):
        return None

    user_id = hashlib.sha256(username.encode("utf-8")).hexdigest()[:16]
    hashed_pwd = hash_password(password)
    now = datetime.now().isoformat()

    conn = _get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO users (user_id, name, password_hash, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?)
    """, (user_id, username, hashed_pwd, now, now))

    conn.commit()
    conn.close()

    return user_id


def verify_password(username: str, password: str) -> str | None:
    """
    Verify username and password.

    Args:
        username: Username
        password: Password

    Returns:
        user_id if valid, None if invalid
    """
    conn = _get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT user_id, password_hash FROM users WHERE name = ?", (username,))
    row = cursor.fetchone()

    conn.close()

    if not row:
        return None

    expected_hash = row["password_hash"]
    actual_hash = hash_password(password)

    return row["user_id"] if actual_hash == expected_hash else None


# ==================== New API - Concepts ====================


def save_concept(session_id: str, concept: dict) -> None:
    """
    Save a concept for a session.

    Args:
        session_id: Session ID
        concept: Concept dict with concept_id, name, description, etc.
    """
    conn = _get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT OR REPLACE INTO concepts (
            session_id, concept_id, name, description,
            dependency_ids, mastery_history, teaching_cache
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        session_id,
        concept.get("concept_id", ""),
        concept.get("name", ""),
        concept.get("description", ""),
        json.dumps(concept.get("dependency_ids", [])),
        json.dumps(concept.get("mastery_history", [])),
        json.dumps(concept.get("teaching_cache", {})),
    ))

    conn.commit()
    conn.close()


def get_session_concepts(session_id: str) -> list[dict]:
    """
    Get all concepts for a session.

    Args:
        session_id: Session ID

    Returns:
        List of concept dicts
    """
    conn = _get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM concepts WHERE session_id = ?", (session_id,))

    concepts = []
    for row in cursor.fetchall():
        concept = dict(row)
        for field in ["dependency_ids", "mastery_history", "teaching_cache"]:
            try:
                concept[field] = json.loads(concept[field])
            except (json.JSONDecodeError, TypeError):
                concept[field] = {} if field == "teaching_cache" else []
        concepts.append(concept)

    conn.close()
    return concepts


def update_concept_mastery(session_id: str, concept_id: str, mastery: float) -> None:
    """
    Update mastery for a concept.

    Args:
        session_id: Session ID
        concept_id: Concept ID
        mastery: New mastery value (0.0-1.0)
    """
    conn = _get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT mastery_history FROM concepts WHERE session_id = ? AND concept_id = ?",
                   (session_id, concept_id))
    row = cursor.fetchone()

    if row:
        try:
            history = json.loads(row["mastery_history"])
        except (json.JSONDecodeError, TypeError):
            history = []
    else:
        history = []

    history.append({
        "timestamp": datetime.now().isoformat(),
        "mastery": mastery,
        "action": "update",
    })

    cursor.execute("""
        UPDATE concepts SET mastery_history = ?
        WHERE session_id = ? AND concept_id = ?
    """, (json.dumps(history), session_id, concept_id))

    conn.commit()
    conn.close()


def append_mastery_history(session_id: str, concept_id: str, entry: dict) -> None:
    """
    Append an entry to concept's mastery history.

    Args:
        session_id: Session ID
        concept_id: Concept ID
        entry: Entry dict with timestamp, mastery, action
    """
    conn = _get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT mastery_history FROM concepts WHERE session_id = ? AND concept_id = ?",
                   (session_id, concept_id))
    row = cursor.fetchone()

    if row:
        try:
            history = json.loads(row["mastery_history"])
        except (json.JSONDecodeError, TypeError):
            history = []
    else:
        history = []

    history.append(entry)

    cursor.execute("""
        UPDATE concepts SET mastery_history = ?
        WHERE session_id = ? AND concept_id = ?
    """, (json.dumps(history), session_id, concept_id))

    conn.commit()
    conn.close()


# ==================== New API - Answers ====================


def record_answer(answer_data: dict) -> None:
    """
    Record an answer.

    Args:
        answer_data: Answer dict with session_id, concept_id, question, answers, etc.
    """
    conn = _get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO answers (
            session_id, user_id, concept_id, question,
            correct_answer, user_answer, is_correct,
            mastery_before, mastery_after, answered_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        answer_data.get("session_id", ""),
        answer_data.get("user_id", "anonymous"),
        answer_data.get("concept_id", ""),
        answer_data.get("question", ""),
        answer_data.get("correct_answer", ""),
        answer_data.get("user_answer", ""),
        1 if answer_data.get("is_correct", False) else 0,
        answer_data.get("mastery_before", 0.0),
        answer_data.get("mastery_after", 0.0),
        answer_data.get("answered_at", datetime.now().isoformat()),
    ))

    conn.commit()
    conn.close()


def get_session_answers(session_id: str) -> list[dict]:
    """
    Get all answers for a session.

    Args:
        session_id: Session ID

    Returns:
        List of answer dicts
    """
    conn = _get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM answers WHERE session_id = ? ORDER BY answered_at DESC",
                   (session_id,))

    answers = []
    for row in cursor.fetchall():
        answer = dict(row)
        answer["is_correct"] = bool(answer["is_correct"])
        answers.append(answer)

    conn.close()
    return answers


def get_user_answers(user_id: str, limit: int = 50) -> list[dict]:
    """
    Get recent answers for a user.

    Args:
        user_id: User ID
        limit: Maximum number of answers to return

    Returns:
        List of answer dicts
    """
    conn = _get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT * FROM answers WHERE user_id = ?
        ORDER BY answered_at DESC LIMIT ?
    """, (user_id, limit))

    answers = []
    for row in cursor.fetchall():
        answer = dict(row)
        answer["is_correct"] = bool(answer["is_correct"])
        answers.append(answer)

    conn.close()
    return answers


# ==================== New API - Profiles ====================


def get_profile(user_id: str) -> dict | None:
    """
    Get user profile.

    Args:
        user_id: User ID

    Returns:
        Profile dict or None
    """
    conn = _get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM profiles WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()

    conn.close()

    if row is None:
        return None

    profile = dict(row)
    for field in ["concept_stats", "strong_topics", "weak_topics"]:
        try:
            profile[field] = json.loads(profile[field])
        except (json.JSONDecodeError, TypeError):
            profile[field] = {} if field == "concept_stats" else []

    return profile


def update_profile(user_id: str, profile_data: dict) -> None:
    """
    Update user profile.

    Args:
        user_id: User ID
        profile_data: Profile data to update
    """
    conn = _get_connection()
    cursor = conn.cursor()

    existing = get_profile(user_id)
    if existing:
        merged = {**existing, **profile_data}
    else:
        merged = profile_data.copy()

    merged["user_id"] = user_id
    merged["updated_at"] = datetime.now().isoformat()

    for field in ["concept_stats", "strong_topics", "weak_topics"]:
        if field in merged:
            merged[field] = json.dumps(merged[field])

    cursor.execute("""
        INSERT OR REPLACE INTO profiles (
            user_id, total_concepts, overall_mastery_avg,
            concept_stats, strong_topics, weak_topics,
            learning_speed, suggested_P_init, suggested_P_learn,
            preferred_level, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        merged.get("user_id"),
        merged.get("total_concepts", 0),
        merged.get("overall_mastery_avg", 0.0),
        merged.get("concept_stats", "{}"),
        merged.get("strong_topics", "[]"),
        merged.get("weak_topics", "[]"),
        merged.get("learning_speed", 1.0),
        merged.get("suggested_P_init", 0.3),
        merged.get("suggested_P_learn", 0.2),
        merged.get("preferred_level", "beginner"),
        merged.get("updated_at"),
    ))

    conn.commit()
    conn.close()


# ==================== New API - Knowledge Graph ====================


def add_knowledge_edge(topic: str, source_concept: str, target_concept: str) -> None:
    """
    Add an edge to the knowledge graph.

    Args:
        topic: Topic name
        source_concept: Source concept ID (prerequisite)
        target_concept: Target concept ID (dependent)
    """
    conn = _get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT OR IGNORE INTO knowledge_graph (
            topic, source_concept, target_concept, created_at
        ) VALUES (?, ?, ?, ?)
    """, (topic, source_concept, target_concept, datetime.now().isoformat()))

    conn.commit()
    conn.close()


def get_knowledge_edges(topic: str) -> list[dict]:
    """
    Get all edges for a topic from the knowledge graph.

    Args:
        topic: Topic name

    Returns:
        List of edge dicts with source_concept, target_concept
    """
    conn = _get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT source_concept, target_concept, created_at
        FROM knowledge_graph WHERE topic = ?
    """, (topic,))

    edges = []
    for row in cursor.fetchall():
        edges.append({
            "source_concept": row["source_concept"],
            "target_concept": row["target_concept"],
            "created_at": row["created_at"],
        })

    conn.close()
    return edges


# ==================== New API - Spaced Repetition ====================


def add_or_update_review(review_data: dict) -> None:
    """
    Add or update a review record (upsert).

    Args:
        review_data: Review data dict with session_id, concept_id, and other fields
    """
    conn = _get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT OR REPLACE INTO reviews (
            session_id, user_id, concept_id, concept_name,
            last_reviewed, next_review_at, interval_days,
            ease_factor, error_streak, review_count
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        review_data.get("session_id"),
        review_data.get("user_id", "anonymous"),
        review_data.get("concept_id"),
        review_data.get("concept_name", ""),
        review_data.get("last_reviewed"),
        review_data.get("next_review_at"),
        review_data.get("interval_days", 1.0),
        review_data.get("ease_factor", 2.5),
        review_data.get("error_streak", 0),
        review_data.get("review_count", 0),
    ))

    conn.commit()
    conn.close()


def get_due_reviews(user_id: str) -> list[dict]:
    """
    Get all due reviews for a user.

    Args:
        user_id: User ID

    Returns:
        List of review dicts where next_review_at <= now
    """
    conn = _get_connection()
    cursor = conn.cursor()

    now = datetime.now().isoformat()

    cursor.execute("""
        SELECT * FROM reviews
        WHERE user_id = ? AND next_review_at <= ?
        ORDER BY next_review_at ASC
    """, (user_id, now))

    reviews = []
    for row in cursor.fetchall():
        reviews.append(dict(row))

    conn.close()
    return reviews


def get_pending_reviews(session_id: str) -> list[dict]:
    """
    Get all pending reviews for a session.

    Args:
        session_id: Session ID

    Returns:
        List of all review dicts for the session
    """
    conn = _get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT * FROM reviews
        WHERE session_id = ?
        ORDER BY next_review_at ASC
    """, (session_id,))

    reviews = []
    for row in cursor.fetchall():
        reviews.append(dict(row))

    conn.close()
    return reviews


def after_answer_update_review(
    session_id: str,
    concept_id: str,
    concept_name: str,
    is_correct: bool,
    user_id: str = "anonymous"
) -> None:
    """
    Update review record after an answer is submitted.

    Implements simplified SM-2 algorithm:
    - If correct: interval *= ease_factor (max 14 days), reset error_streak
    - If wrong: interval *= 0.5 (min 0.5 days), increment error_streak
    - If error_streak >= 3: mark concept as needing remedial practice

    Args:
        session_id: Session ID
        concept_id: Concept ID
        concept_name: Concept name
        is_correct: Whether the answer was correct
        user_id: User ID
    """
    conn = _get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT * FROM reviews
        WHERE session_id = ? AND concept_id = ?
    """, (session_id, concept_id))

    row = cursor.fetchone()

    now = datetime.now()
    now_str = now.isoformat()

    if row:
        review = dict(row)
        interval_days = review.get("interval_days", 1.0)
        ease_factor = review.get("ease_factor", 2.5)
        error_streak = review.get("error_streak", 0)
        review_count = review.get("review_count", 0)
    else:
        interval_days = 1.0
        ease_factor = 2.5
        error_streak = 0
        review_count = 0

    if is_correct:
        error_streak = 0
        interval_days = min(interval_days * ease_factor, 14.0)
    else:
        error_streak += 1
        interval_days = max(interval_days * 0.5, 0.5)

    review_count += 1

    next_review = now + timedelta(days=interval_days)
    next_review_str = next_review.isoformat()

    cursor.execute("""
        INSERT OR REPLACE INTO reviews (
            session_id, user_id, concept_id, concept_name,
            last_reviewed, next_review_at, interval_days,
            ease_factor, error_streak, review_count
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        session_id,
        user_id,
        concept_id,
        concept_name,
        now_str,
        next_review_str,
        interval_days,
        ease_factor,
        error_streak,
        review_count,
    ))

    conn.commit()

    if error_streak >= 3:
        cursor.execute("SELECT * FROM profiles WHERE user_id = ?", (user_id,))
        profile_row = cursor.fetchone()

        if profile_row:
            profile = dict(profile_row)
            try:
                concept_stats = json.loads(profile.get("concept_stats", "{}"))
            except (json.JSONDecodeError, TypeError):
                concept_stats = {}

            if concept_id not in concept_stats:
                concept_stats[concept_id] = {}
            concept_stats[concept_id]["needs_remedial"] = True
            concept_stats[concept_id]["error_streak"] = error_streak

            cursor.execute("""
                UPDATE profiles SET concept_stats = ?, updated_at = ?
                WHERE user_id = ?
            """, (json.dumps(concept_stats), now_str, user_id))

            conn.commit()

    conn.close()


def get_error_streak(session_id: str, concept_id: str) -> int:
    conn = _get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT error_streak FROM reviews
        WHERE session_id = ? AND concept_id = ?
    """, (session_id, concept_id))

    row = cursor.fetchone()
    conn.close()

    return row["error_streak"] if row else 0


def get_high_error_concepts(session_id: str) -> list[dict]:
    conn = _get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT concept_id, concept_name, error_streak
        FROM reviews
        WHERE session_id = ? AND error_streak >= 3
        ORDER BY error_streak DESC
    """, (session_id,))

    results = []
    for row in cursor.fetchall():
        results.append(dict(row))

    conn.close()
    return results


# ==================== New API - Auth Tokens ====================


import random
import string


def _generate_token(length: int = 32) -> str:
    return ''.join(random.choices(string.hexdigits, k=length)).lower()


def create_token(user_id: str, username: str) -> str:
    token = _generate_token(32)
    now = datetime.now()
    created_at = now.isoformat()
    expires_at = (now + timedelta(hours=24)).isoformat()

    conn = _get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO auth_tokens (token, user_id, username, created_at, expires_at)
        VALUES (?, ?, ?, ?, ?)
    """, (token, user_id, username, created_at, expires_at))

    conn.commit()
    conn.close()

    return token


def validate_token(token: str) -> str | None:
    conn = _get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT user_id, expires_at FROM auth_tokens WHERE token = ?
    """, (token,))

    row = cursor.fetchone()
    conn.close()

    if row is None:
        return None

    expires_at = row["expires_at"]
    now = datetime.now()

    try:
        expires_dt = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
    except ValueError:
        return None

    if now > expires_dt:
        return None

    return row["user_id"]


def revoke_token(token: str) -> None:
    conn = _get_connection()
    cursor = conn.cursor()

    cursor.execute("DELETE FROM auth_tokens WHERE token = ?", (token,))

    conn.commit()
    conn.close()


def cleanup_expired_tokens() -> None:
    conn = _get_connection()
    cursor = conn.cursor()

    now = datetime.now().isoformat()
    cursor.execute("DELETE FROM auth_tokens WHERE expires_at < ?", (now,))

    conn.commit()
    conn.close()