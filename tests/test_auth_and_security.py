import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import jwt
import pytest
from fastapi import HTTPException

from app.auth import _load_jwt_secret, checkpass, getkey, hashpass
from app.models import RevokedToken
from app.secops import COOKIE_NAME, create_token, verify_token


def test_bcrypt_password_hashing_and_72_byte_guard():
    hashed = hashpass("ValidPass123!", rounds=4)
    assert checkpass("ValidPass123!", hashed) is True
    assert checkpass("WrongPass123!", hashed) is False
    # bcrypt 5.x raises ValueError above 72 UTF-8 bytes; checkpass must return False instead.
    assert checkpass("A" * 73, hashed) is False
    assert checkpass("\u00e9" * 40, hashed) is False  # 80 UTF-8 bytes

    with pytest.raises(ValueError):
        hashpass("A" * 73, rounds=4)


@pytest.mark.parametrize("bad_secret", ["", "too-short-secret", "x" * 31])
def test_jwt_secret_validation_rejects_missing_or_weak(monkeypatch, bad_secret):
    monkeypatch.setenv("JWT_SECRET", bad_secret)
    with pytest.raises(RuntimeError):
        _load_jwt_secret()


def test_login_oversized_password_returns_invalid_not_500(client):
    resp = client.post(
        "/login",
        json={"username": "someuser", "password": "A" * 100},
        headers={"Origin": "http://testserver", "Sec-Fetch-Site": "same-origin"},
    )
    assert resp.status_code == 200
    assert resp.json() == {"success": False, "message": "Invalid"}


def test_verify_token_accepts_valid_and_rejects_revoked_or_malformed():
    uid = uuid.uuid4()
    token = create_token(uid)

    req = MagicMock()
    req.cookies = {COOKIE_NAME: token}

    db = MagicMock()
    db.get = AsyncMock(return_value=None)
    assert asyncio.run(verify_token(req, db)) == uid

    # Revoked token must raise 401
    db.get = AsyncMock(return_value=RevokedToken(jti="x", expires_at=datetime.now(timezone.utc)))
    with pytest.raises(HTTPException) as exc:
        asyncio.run(verify_token(req, db))
    assert exc.value.status_code == 401

    # Token with non-UUID user_id claim must raise 401
    now = datetime.now(timezone.utc)
    bad_uid_token = jwt.encode(
        {"user_id": "not-a-uuid", "jti": uuid.uuid4().hex, "iat": now, "exp": now + timedelta(hours=1)},
        getkey(),
        algorithm="HS256",
    )
    req.cookies = {COOKIE_NAME: bad_uid_token}
    db.get = AsyncMock(return_value=None)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(verify_token(req, db))
    assert exc.value.status_code == 401


def test_security_headers_and_conditional_hsts(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert resp.headers["x-frame-options"] == "DENY"
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["referrer-policy"] == "no-referrer"
    csp = resp.headers["content-security-policy"]
    assert "script-src 'self'" in csp
    assert "frame-ancestors 'none'" in csp
    assert "strict-transport-security" not in resp.headers

    # Over HTTPS (or reverse proxy forwarding HTTPS), HSTS is set.
    https_resp = client.get("/", headers={"X-Forwarded-Proto": "https"})
    assert "strict-transport-security" in https_resp.headers


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_openapi_docs_disabled_by_default(client, path):
    assert client.get(path).status_code == 404


@pytest.mark.parametrize(
    "headers",
    [
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},
        {"Origin": "https://evil.example"},
        {"Referer": "https://evil.example/attack"},
    ],
)
def test_csrf_middleware_blocks_cross_origin_posts(client, headers):
    resp = client.post("/logout", headers=headers)
    assert resp.status_code == 403


def test_logout_sets_strict_cookie_attributes(client):
    resp = client.post(
        "/logout",
        headers={"Origin": "http://testserver", "Sec-Fetch-Site": "same-origin"},
    )
    assert resp.status_code == 200
    set_cookie = resp.headers.get("set-cookie", "").lower()
    assert "httponly" in set_cookie
    assert "samesite=strict" in set_cookie
