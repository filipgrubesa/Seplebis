import os
import ssl
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker, declarative_base
from dotenv import load_dotenv

load_dotenv()

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def _build_database_config() -> tuple[str, dict]:
    raw_url = os.getenv("DATABASE_URL")
    if not raw_url:
        raise RuntimeError("DATABASE_URL environment variable is not set.")

    parsed = urlsplit(raw_url)
    scheme = parsed.scheme
    if scheme in ("postgresql", "postgres"):
        scheme = "postgresql+asyncpg"

    query_params = parse_qsl(parsed.query, keep_blank_values=True)
    sslmode = None
    filtered_params = []
    for key, value in query_params:
        if key.lower() == "sslmode":
            sslmode = value.lower()
        else:
            filtered_params.append((key, value))

    clean_url = urlunsplit((
        scheme,
        parsed.netloc,
        parsed.path,
        urlencode(filtered_params),
        parsed.fragment,
    ))

    is_local = (parsed.hostname or "").lower() in _LOCAL_HOSTS
    connect_args: dict = {}
    if sslmode == "disable":
        connect_args = {}
    elif sslmode is not None or not is_local:
        # Enforce full TLS certificate and hostname verification (verify-full).
        connect_args = {"ssl": ssl.create_default_context()}

    return clean_url, connect_args


DATABASE_URL, connect_args = _build_database_config()
engine = create_async_engine(DATABASE_URL, echo=False, hide_parameters=True, connect_args=connect_args)

SessionLocal = sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

Base = declarative_base()

async def get_db():
    async with SessionLocal() as session:
        yield session