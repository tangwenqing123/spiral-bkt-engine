
import pytest
import hashlib
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import storage


@pytest.fixture(autouse=True)
def setup_db():
    original_db_path = storage.DB_PATH
    with tempfile.TemporaryDirectory() as tmpdir:
        storage.DB_PATH = Path(tmpdir) / 'test_tutor.db'
        storage._init_tables()
        yield
        storage.DB_PATH = original_db_path


def test_register():
    user_id = storage.create_user_with_password('test_user', 'test_password123')
    assert user_id is not None
    assert isinstance(user_id, str)
    assert len(user_id) == 16


def test_login_success():
    storage.create_user_with_password('test_login', 'password123')
    user_id = storage.verify_password('test_login', 'password123')
    assert user_id is not None
    assert isinstance(user_id, str)


def test_login_wrong_password():
    storage.create_user_with_password('test_wrong_pwd', 'correct_password')
    user_id = storage.verify_password('test_wrong_pwd', 'wrong_password')
    assert user_id is None


def test_duplicate_username():
    storage.create_user_with_password('duplicate_user', 'password123')
    user_id = storage.create_user_with_password('duplicate_user', 'password456')
    assert user_id is None


def test_create_user_with_password():
    import uuid
    username = 'hash_test_user'
    password = "pw_" + uuid.uuid4().hex[:12]
    user_id = storage.create_user_with_password(username, password)
    
    assert user_id is not None
    
    user = storage.get_user_by_username(username)
    assert user is not None
    assert user['name'] == username
    
    expected_hash = storage.hash_password(password)
    assert user['password_hash'] == expected_hash


def test_hash_password():
    import uuid
    password = "pw_" + uuid.uuid4().hex[:12]
    hashed = storage.hash_password(password)
    expected = hashlib.sha256(password.encode('utf-8')).hexdigest()
    assert hashed == expected
    assert len(hashed) == 64


def test_get_user_by_username():
    storage.create_user_with_password('find_user', 'password123')
    user = storage.get_user_by_username('find_user')
    assert user is not None
    assert user['name'] == 'find_user'
    
    user = storage.get_user_by_username('non_existent_user')
    assert user is None
