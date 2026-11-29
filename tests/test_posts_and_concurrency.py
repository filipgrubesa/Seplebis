import asyncio
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from app.main import join_post, unjoin_post
from app.models import Join, Post
from app.schemas import LoginIn, PostCreate


@pytest.mark.parametrize(
    "payload",
    [
        {"post": "", "needed": 5},
        {"post": "   \n\t  ", "needed": 5},
        {"post": "x" * 2001, "needed": 5},
        {"post": "Valid", "needed": 0},
        {"post": "Valid", "needed": -10},
        {"post": "Valid", "needed": 1_000_001},
    ],
)
def test_post_create_schema_rejects_invalid_inputs(payload):
    with pytest.raises(ValidationError):
        PostCreate(**payload)


def test_post_create_schema_strips_whitespace():
    parsed = PostCreate(post="  Meet at the square  ", needed=100)
    assert parsed.post == "Meet at the square"


def test_login_schema_enforces_length_bounds():
    with pytest.raises(ValidationError):
        LoginIn(username="", password="abc")
    with pytest.raises(ValidationError):
        LoginIn(username="u" * 129, password="abc")
    with pytest.raises(ValidationError):
        LoginIn(username="user", password="p" * 129)


@pytest.mark.parametrize(
    "path",
    [
        "/posts/unjoined?limit=101",
        "/posts/unjoined?limit=0",
        "/posts/joined?offset=-1",
        "/posts/your?limit=-5",
    ],
)
def test_pagination_bounds_return_422(auth_client, path):
    assert auth_client.get(path).status_code == 422


def test_posts_endpoints_set_no_store_cache_header(auth_client, mock_db):
    res = MagicMock()
    res.scalars.return_value.all.return_value = []
    mock_db.execute = AsyncMock(return_value=res)

    resp = auth_client.get("/posts/your?limit=10&offset=0")
    assert resp.status_code == 200
    assert resp.headers.get("cache-control") == "no-store"


@pytest.mark.parametrize("endpoint", ["/join/not-a-uuid", "/leave/not-a-uuid"])
def test_non_uuid_post_id_returns_422(auth_client, endpoint):
    resp = auth_client.post(
        endpoint,
        headers={"Origin": "http://testserver", "Sec-Fetch-Site": "same-origin"},
    )
    assert resp.status_code == 422


def test_join_post_handles_duplicate_integrity_error_atomically():
    pid = uuid.uuid4()
    uid = uuid.uuid4()

    # First join succeeds and commits
    db = MagicMock()
    post_res = MagicMock()
    post_res.scalar_one_or_none.return_value = pid
    upd_res = MagicMock()
    upd_res.scalar_one_or_none.return_value = 1
    db.execute = AsyncMock(side_effect=[post_res, upd_res])
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()

    assert asyncio.run(join_post(pid, user_id=uid, db=db)) == {"success": True, "joined": 1}
    db.commit.assert_awaited_once()

    # Concurrent duplicate join triggers IntegrityError -> rollback, no double-count
    db_dup = MagicMock()
    db_dup.execute = AsyncMock(return_value=post_res)
    db_dup.flush = AsyncMock(side_effect=IntegrityError("duplicate", {}, None))
    db_dup.rollback = AsyncMock()
    db_dup.commit = AsyncMock()

    assert asyncio.run(join_post(pid, user_id=uid, db=db_dup)) == {
        "success": False,
        "message": "Already joined.",
    }
    db_dup.rollback.assert_awaited_once()
    db_dup.commit.assert_not_awaited()


def test_unjoin_post_handles_concurrent_leave_safely():
    pid = uuid.uuid4()
    uid = uuid.uuid4()

    # Normal leave deletes row and decrements once
    db = MagicMock()
    del_res = MagicMock()
    del_res.scalars.return_value.all.return_value = [uuid.uuid4()]
    upd_res = MagicMock()
    upd_res.scalar_one_or_none.return_value = 0
    db.execute = AsyncMock(side_effect=[del_res, upd_res])
    db.commit = AsyncMock()
    db.rollback = AsyncMock()

    assert asyncio.run(unjoin_post(pid, user_id=uid, db=db)) == {"success": True, "joined": 0}
    db.commit.assert_awaited_once()

    # Concurrent second leave sees 0 deleted rows -> no decrement
    db_empty = MagicMock()
    empty_del = MagicMock()
    empty_del.scalars.return_value.all.return_value = []
    db_empty.execute = AsyncMock(return_value=empty_del)
    db_empty.commit = AsyncMock()

    assert asyncio.run(unjoin_post(pid, user_id=uid, db=db_empty)) == {
        "success": False,
        "message": "You haven't joined this post yet.",
    }
    db_empty.commit.assert_not_awaited()


def test_models_define_integrity_constraints_and_indexes():
    join_constraints = {c.name for c in Join.__table__.constraints}
    post_constraints = {c.name for c in Post.__table__.constraints}
    assert "uq_post_joins_user_post" in join_constraints
    assert "ck_posts_joined_nonnegative" in post_constraints
    assert "ck_posts_needed_positive" in post_constraints
    assert Post.__table__.c.user_id.index is True
