import asyncio
import ssl
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from app.database import _build_database_config
from app.ratelimit import RateLimiter


def test_database_tls_local_default_has_no_ssl(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/seplebis")
    url, connect_args = _build_database_config()
    assert url == "postgresql+asyncpg://u:p@localhost:5432/seplebis"
    assert connect_args == {}


def test_database_tls_remote_and_sslmode_enforces_verify_full(monkeypatch):
    # Neon URL with sslmode and extra query parameter
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://u:p@ep-example.neon.tech/seplebis?sslmode=require&application_name=seplebis",
    )
    url, connect_args = _build_database_config()
    assert url == "postgresql+asyncpg://u:p@ep-example.neon.tech/seplebis?application_name=seplebis"
    assert isinstance(connect_args["ssl"], ssl.SSLContext)
    assert connect_args["ssl"].check_hostname is True
    assert connect_args["ssl"].verify_mode == ssl.CERT_REQUIRED

    # Non-Neon remote host without explicit sslmode still enforces verified TLS
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@db.example.com:5432/seplebis")
    _, connect_args = _build_database_config()
    assert isinstance(connect_args["ssl"], ssl.SSLContext)
    assert connect_args["ssl"].check_hostname is True


def test_database_tls_explicit_disable(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@db.example.com:5432/seplebis?sslmode=disable")
    url, connect_args = _build_database_config()
    assert "sslmode" not in url
    assert connect_args == {}


def test_database_missing_url_raises_runtime_error(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError):
        _build_database_config()


def _fake_request(ip: str):
    req = MagicMock()
    req.client = MagicMock()
    req.client.host = ip
    return req


def test_rate_limiter_enforces_per_client_and_global_limits():
    limiter = RateLimiter(limit=2, window=60, global_limit=3)

    asyncio.run(limiter(_fake_request("1.1.1.1")))
    asyncio.run(limiter(_fake_request("1.1.1.1")))

    # Third hit from same IP hits per-client limit with Retry-After header
    with pytest.raises(HTTPException) as exc:
        asyncio.run(limiter(_fake_request("1.1.1.1")))
    assert exc.value.status_code == 429
    assert "Retry-After" in exc.value.headers

    # Different IP uses the remaining global slot
    asyncio.run(limiter(_fake_request("2.2.2.2")))

    # Fourth total hit from a third IP hits global_limit
    with pytest.raises(HTTPException) as exc:
        asyncio.run(limiter(_fake_request("3.3.3.3")))
    assert exc.value.status_code == 429
