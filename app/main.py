from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, update, func, text
from sqlalchemy.exc import IntegrityError
from .database import get_db, engine, Base
from .models import User, Post, Join, RevokedToken
from .auth import MAX_BCRYPT_PASSWORD_BYTES, genuser, genpass, hashpass, checkpass
from .secops import COOKIE_NAME, verify_token, create_token, decode_token, set_auth_cookie, clear_auth_cookie
from .schemas import LoginIn, PostCreate, PostOut
import logging
import os
import secrets
import uuid
from datetime import datetime, timezone
from urllib.parse import urlsplit
from jwt.exceptions import InvalidTokenError

from fastapi.staticfiles import StaticFiles
from fastapi.concurrency import run_in_threadpool
from .ratelimit import signup_limiter, login_limiter, create_post_limiter, action_limiter

# Privacy: never write per-request access logs (IP + path + time links people to posts).
logging.getLogger("uvicorn.access").disabled = True

@asynccontextmanager
async def lifespan(_app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.execute(
            text("CREATE UNIQUE INDEX IF NOT EXISTS uq_post_joins_user_post ON post_joins (user_id, post_id)")
        )
        await conn.execute(
            text("CREATE INDEX IF NOT EXISTS idx_posts_user_id ON posts (user_id)")
        )
    yield
    await engine.dispose()


_ENABLE_DOCS = os.getenv("ENABLE_DOCS", "false").lower() == "true"
app = FastAPI(
    lifespan=lifespan,
    docs_url="/docs" if _ENABLE_DOCS else None,
    redoc_url="/redoc" if _ENABLE_DOCS else None,
    openapi_url="/openapi.json" if _ENABLE_DOCS else None,
)

_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
_CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self'"
)


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    # CSRF defense-in-depth on state-changing requests: verify Fetch Metadata / Origin / Referer.
    if request.method in _UNSAFE_METHODS:
        fetch_site = request.headers.get("sec-fetch-site")
        if fetch_site is not None and fetch_site not in ("same-origin", "none"):
            return JSONResponse(status_code=403, content={"detail": "Cross-origin request blocked."})

        host = (request.headers.get("host") or "").lower()
        origin = request.headers.get("origin")
        referer = request.headers.get("referer")
        if origin is not None:
            if urlsplit(origin).netloc.lower() != host:
                return JSONResponse(status_code=403, content={"detail": "Invalid request origin."})
        elif referer is not None:
            if urlsplit(referer).netloc.lower() != host:
                return JSONResponse(status_code=403, content={"detail": "Invalid request referer."})

    response = await call_next(request)

    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Content-Security-Policy", _CSP_POLICY)
    if request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https":
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")

    return response


# Hash of a random password, compared against when the username doesn't exist.
DUMMY_HASH = hashpass(secrets.token_urlsafe(16))

app.mount("/static", StaticFiles(directory="app/static"), name="static")
@app.get("/")
def read_root():
    return FileResponse("app/static/index.html")

@app.post("/signup", dependencies=[Depends(signup_limiter)])
async def signup(response: Response, db: AsyncSession = Depends(get_db)):
    username = genuser(secrets.randbelow(5)+12)
    password = genpass(secrets.randbelow(5)+12)
    # bcrypt is slow on purpose; run it in a thread so it doesn't block other requests.
    password_hash = (await run_in_threadpool(hashpass, password)).decode()
    new_user = User(
        username = username,
        password_hash = password_hash
    )
    db.add(new_user)
    await db.commit()

    # The plaintext password must never be cached by the browser or a proxy.
    response.headers["Cache-Control"] = "no-store"
    return {"username": username, "password": password}

@app.post("/login", dependencies=[Depends(login_limiter)])
async def login(credentials: LoginIn, response: Response, db: AsyncSession = Depends(get_db)):
    # Reject inputs over bcrypt's 72-byte ceiling before querying the DB
    # so bcrypt 5.x cannot raise ValueError and username existence isn't leaked.
    if len(credentials.password.encode("utf-8")) > MAX_BCRYPT_PASSWORD_BYTES:
        return {"success": False, "message": "Invalid"}

    result = await db.execute(select(User).where(User.username == credentials.username))
    user = result.scalar_one_or_none()

    # Always run bcrypt, even for unknown usernames, so response time doesn't
    # reveal whether an account exists.
    stored_hash = user.password_hash.encode() if user is not None else DUMMY_HASH
    password_ok = await run_in_threadpool(checkpass, credentials.password, stored_hash)

    if user is None or not password_ok:
        return {"success": False, "message": "Invalid"}

    set_auth_cookie(response, create_token(user.user_id))
    response.headers["Cache-Control"] = "no-store"

    return {"success": True}

@app.post("/logout", dependencies=[Depends(action_limiter)])
async def logout(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    token = request.cookies.get(COOKIE_NAME)
    if token is not None:
        try:
            payload = decode_token(token)
        except InvalidTokenError:
            payload = None  # already expired or invalid: nothing to revoke
        if payload is not None:
            now = datetime.now(timezone.utc)
            await db.merge(RevokedToken(
                jti=payload["jti"],
                expires_at=datetime.fromtimestamp(payload["exp"], timezone.utc),
            ))
            # Expired tokens are rejected anyway, so their revocation rows can go.
            await db.execute(delete(RevokedToken).where(RevokedToken.expires_at < now))
            await db.commit()

    clear_auth_cookie(response)
    return {"success": True}

@app.post("/join/{post_id}", dependencies=[Depends(action_limiter)])
async def join_post(post_id: uuid.UUID, user_id: uuid.UUID = Depends(verify_token), db: AsyncSession = Depends(get_db)):
    post_exists = await db.execute(select(Post.post_id).where(Post.post_id == post_id))
    if post_exists.scalar_one_or_none() is None:
        return {"success": False, "message": "Post not found."}

    try:
        db.add(Join(user_id=user_id, post_id=post_id))
        await db.flush()
    except IntegrityError:
        await db.rollback()
        return {"success": False, "message": "Already joined."}

    updated = await db.execute(
        update(Post)
        .where(Post.post_id == post_id)
        .values(joined=Post.joined + 1)
        .returning(Post.joined)
    )
    new_joined = updated.scalar_one_or_none()
    if new_joined is None:
        await db.rollback()
        return {"success": False, "message": "Post not found."}

    await db.commit()

    return {"success": True, "joined": new_joined}

@app.get("/posts/unjoined", response_model=list[PostOut])
async def get_unjoined_posts(
    response: Response,
    limit: int = Query(default=5, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user_id: uuid.UUID = Depends(verify_token),
    db: AsyncSession = Depends(get_db)
):
    response.headers["Cache-Control"] = "no-store"
    joined_subquery = select(Join.post_id).where(Join.user_id == user_id)

    result = await db.execute(
        select(Post)
        .where(Post.post_id.not_in(joined_subquery))
        .order_by(Post.post_id)
        .limit(limit)
        .offset(offset)
    )
    posts = result.scalars().all()

    return posts

@app.get("/posts/joined", response_model=list[PostOut])
async def get_joined_posts(
    response: Response,
    limit: int = Query(default=5, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user_id: uuid.UUID = Depends(verify_token),
    db: AsyncSession = Depends(get_db)
):
    response.headers["Cache-Control"] = "no-store"
    joined_subquery = select(Join.post_id).where(Join.user_id == user_id)

    result = await db.execute(
        select(Post)
        .where(Post.post_id.in_(joined_subquery))
        .order_by(Post.post_id)
        .limit(limit)
        .offset(offset)
    )
    posts = result.scalars().all()

    return posts

@app.post("/leave/{post_id}", dependencies=[Depends(action_limiter)])
async def unjoin_post(post_id: uuid.UUID, user_id: uuid.UUID = Depends(verify_token), db: AsyncSession = Depends(get_db)):
    deleted = await db.execute(
        delete(Join)
        .where(Join.user_id == user_id, Join.post_id == post_id)
        .returning(Join.join_id)
    )
    deleted_rows = deleted.scalars().all()

    if not deleted_rows:
        return {"success": False, "message": "You haven't joined this post yet."}

    updated = await db.execute(
        update(Post)
        .where(Post.post_id == post_id)
        .values(joined=func.greatest(Post.joined - len(deleted_rows), 0))
        .returning(Post.joined)
    )
    new_joined = updated.scalar_one_or_none()
    if new_joined is None:
        await db.rollback()
        return {"success": False, "message": "This post no longer exists."}

    await db.commit()

    return {"success": True, "joined": new_joined}

@app.post("/posts/create", dependencies=[Depends(create_post_limiter)])
async def create_post(data: PostCreate, user_id: uuid.UUID = Depends(verify_token), db: AsyncSession = Depends(get_db)):
    new_post = Post(
        user_id = user_id,
        post = data.post,
        needed = data.needed,
        joined = 0
    )
    db.add(new_post)

    await db.commit()

    return {"success": True, "message": "Post published.", "post_id": str(new_post.post_id)}

@app.get("/posts/your", response_model=list[PostOut])
async def get_your_posts(
    response: Response,
    limit: int = Query(default=5, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user_id: uuid.UUID = Depends(verify_token),
    db: AsyncSession = Depends(get_db)
):
    response.headers["Cache-Control"] = "no-store"
    result = await db.execute(
        select(Post)
        .where(Post.user_id == user_id)
        .order_by(Post.post_id)
        .limit(limit)
        .offset(offset)
    )
    posts = result.scalars().all()
    return posts