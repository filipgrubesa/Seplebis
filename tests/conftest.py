import os
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

# Ensure CI / clean environments without a .env file can import the app safely.
os.environ.setdefault("DATABASE_URL", "postgresql://test:test@localhost:5432/seplebis_test")
os.environ.setdefault("JWT_SECRET", "0" * 64)

from app.database import get_db
from app.main import app
from app.ratelimit import action_limiter, create_post_limiter, login_limiter, signup_limiter
from app.secops import verify_token


def _reset_limiters() -> None:
    for limiter in (signup_limiter, login_limiter, create_post_limiter, action_limiter):
        limiter._hits.clear()
        limiter._global_hits.clear()


@pytest.fixture(autouse=True)
def reset_state():
    """Keep tests isolated: clear rate-limiter counters and dependency overrides."""
    _reset_limiters()
    app.dependency_overrides.clear()
    yield
    _reset_limiters()
    app.dependency_overrides.clear()


@pytest.fixture
def mock_db():
    db = MagicMock()
    db.execute = AsyncMock()
    db.get = AsyncMock(return_value=None)
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()
    db.merge = AsyncMock()
    return db


@pytest.fixture
def client(mock_db):
    app.dependency_overrides[get_db] = lambda: mock_db
    return TestClient(app)


@pytest.fixture
def auth_user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def auth_client(mock_db, auth_user_id):
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[verify_token] = lambda: auth_user_id
    return TestClient(app)
