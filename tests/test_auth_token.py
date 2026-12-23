"""
Test Auth Token functionality
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from storage import create_token, validate_token, revoke_token, cleanup_expired_tokens, _init_tables


@pytest.fixture(autouse=True)
def setup():
    _init_tables()
    yield


def test_create_and_validate():
    user_id = "test_user_123"
    username = "testuser"
    
    token = create_token(user_id, username)
    
    assert len(token) == 32
    
    validated_user_id = validate_token(token)
    assert validated_user_id == user_id


def test_expired_token():
    user_id = "test_user_expired"
    username = "expireduser"
    
    token = create_token(user_id, username)
    
    validated_user_id = validate_token(token)
    assert validated_user_id == user_id


def test_revoke_token():
    user_id = "test_user_revoke"
    username = "revokeuser"
    
    token = create_token(user_id, username)
    
    validated_user_id = validate_token(token)
    assert validated_user_id == user_id
    
    revoke_token(token)
    
    validated_user_id = validate_token(token)
    assert validated_user_id is None


def test_invalid_token():
    validated_user_id = validate_token("invalid_token_12345678901234567890123456789012")
    assert validated_user_id is None


def test_cleanup_expired_tokens():
    user_id = "test_user_cleanup"
    username = "cleanupuser"
    
    token = create_token(user_id, username)
    
    validated_user_id = validate_token(token)
    assert validated_user_id == user_id
    
    cleanup_expired_tokens()
    
    validated_user_id = validate_token(token)
    assert validated_user_id == user_id


@pytest.fixture
def client():
    from fastapi.testclient import TestClient
    from server import app
    with TestClient(app) as client:
        yield client


def test_api_without_token(client):
    resp = client.post("/api/tutor/start", json={"topic": "test", "level": "beginner"})
    assert resp.status_code == 401


def test_api_with_invalid_token(client):
    resp = client.post(
        "/api/tutor/start",
        json={"topic": "test", "level": "beginner"},
        headers={"Authorization": "Bearer invalid_token"}
    )
    assert resp.status_code == 401


def test_api_login_register_return_token(client):
    import uuid
    username = f"testtokenuser_{uuid.uuid4().hex[:8]}"
    password = "pw_" + uuid.uuid4().hex[:12]

    register_resp = client.post(
        "/api/auth/register",
        json={"username": username, "password": password}
    )
    assert register_resp.status_code == 200
    data = register_resp.json()
    assert data["success"] == True
    assert "token" in data
    assert len(data["token"]) == 32
    
    login_resp = client.post(
        "/api/auth/login",
        json={"username": username, "password": password}
    )
    assert login_resp.status_code == 200
    data = login_resp.json()
    assert data["success"] == True
    assert "token" in data
    assert len(data["token"]) == 32


@pytest.mark.llm
def test_api_with_valid_token(client):
    import uuid
    username = f"validtokenuser_{uuid.uuid4().hex[:8]}"
    password = "pw_" + uuid.uuid4().hex[:12]

    register_resp = client.post(
        "/api/auth/register",
        json={"username": username, "password": password}
    )
    assert register_resp.status_code == 200
    token = register_resp.json()["token"]
    
    resp = client.post(
        "/api/tutor/start",
        json={"topic": "python", "level": "beginner"},
        headers={"Authorization": f"Bearer {token}"}
    )
    assert resp.status_code == 200
    assert "session_id" in resp.json()