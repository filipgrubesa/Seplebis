import os
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, Request
from jwt.exceptions import ExpiredSignatureError, InvalidTokenError
from sqlalchemy.ext.asyncio import AsyncSession

from .auth import getkey  # also loads .env
from .database import get_db
from .models import RevokedToken

COOKIE_NAME = "jwt"
TOKEN_LIFETIME = timedelta(hours=24)
# Secure by default. Set COOKIE_SECURE=false only for local testing in a
# browser that refuses Secure cookies over plain http.
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "true").lower() != "false"
REQUIRED_CLAIMS = ["exp", "iat", "jti", "user_id"]


def create_token(user_id) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "user_id": str(user_id),
        "jti": uuid.uuid4().hex,  # unique per session, so this one token can be revoked
        "iat": now,
        "exp": now + TOKEN_LIFETIME,
    }
    return jwt.encode(payload, getkey(), algorithm="HS256")


def decode_token(token: str) -> dict:
    return jwt.decode(token, getkey(), algorithms=["HS256"], options={"require": REQUIRED_CLAIMS})


def set_auth_cookie(response, token: str) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="strict",
        secure=COOKIE_SECURE,
        max_age=int(TOKEN_LIFETIME.total_seconds()),
        path="/",
    )


def clear_auth_cookie(response) -> None:
    response.delete_cookie(COOKIE_NAME, httponly=True, samesite="strict", secure=COOKIE_SECURE, path="/")


async def verify_token(request: Request, db: AsyncSession = Depends(get_db)) -> uuid.UUID:
    token = request.cookies.get(COOKIE_NAME)
    if token is None:
        raise HTTPException(status_code=401, detail="Not authenticated.")
    try:
        payload = decode_token(token)
        user_id = uuid.UUID(str(payload["user_id"]))
    except ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Session expired, please log in again.")
    except (InvalidTokenError, ValueError, TypeError):
        raise HTTPException(status_code=401, detail="The token is invalid or expired.")

    if await db.get(RevokedToken, payload["jti"]) is not None:
        raise HTTPException(status_code=401, detail="Logged out, please log in again.")

    return user_id
