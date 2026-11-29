# Seplebis

**Live Demo:** [seplebis.com](https://seplebis.com)

Seplebis (from Latin *secessio plebis*) is a privacy-first, anonymous platform for threshold-based protest and collective event coordination. Users create proposals with a required participant threshold and anonymously commit to attending — events move forward once enough people have joined.

## How It Works

- **Zero-PII Accounts:** Accounts are generated on demand with cryptographically random usernames and passwords — no email, name, or personal profile data is collected or stored.
- **Deliberate, Anti-Doomscrolling UX:** Instead of an infinite feed, proposals are shown one at a time and navigated purely through buttons — a deliberate pushback against modern doomscrolling. Tapping cycles to the next proposal, while joining, leaving, and publishing require a 2-second press-and-hold gesture (with desktop and mobile pointer support) to ensure intentional commitment.
- **Three Views:** Browse open proposals (`Posts`), manage proposals you've joined (`Others`), and publish or track your own (`You`).

## Tech Stack

- **Backend:** FastAPI, Uvicorn, Pydantic v2
- **Database:** PostgreSQL, SQLAlchemy 2.0 (async), `asyncpg`
- **Auth & Security:** PyJWT (HS256), `bcrypt`, custom in-memory HMAC rate limiter
- **Frontend:** Vanilla HTML, CSS, and JavaScript (no external CDNs or third-party assets)

## Security & Privacy Architecture

Because the platform is designed around anonymous civic coordination, privacy and defense-in-depth are built into the backend:

- **Privacy by Default**
  - Per-request Uvicorn access logs are disabled so client IPs, timestamps, and paths are never written to disk.
  - SQLAlchemy parameter logging is disabled (`hide_parameters=True`).
  - Public post responses (`PostOut`) strip author `user_id` fields.
  - Zero third-party scripts, fonts, or analytics requests on the frontend.

- **Authentication & Session Management**
  - Credentials are generated using Python's `secrets` CSPRNG and hashed with `bcrypt` (12 rounds) offloaded to a threadpool.
  - Login runs `bcrypt` against a startup-generated `DUMMY_HASH` for unknown usernames to prevent timing-based account enumeration, and guards against `bcrypt` 5.x's 72-byte password ceiling before querying the database.
  - Sessions use HS256 JWTs stored in `HttpOnly`, `SameSite=Strict`, `Secure` cookies (`24h` lifetime) with `JWT_SECRET` length validated at startup (≥ 32 bytes).
  - Logout revokes individual sessions via a `revoked_tokens` table keyed only by random `jti` (no `user_id` stored), pruning expired rows automatically.

- **Privacy-Preserving Rate Limiting**
  - Sliding-window in-memory rate limits protect `/signup`, `/login`, `/posts/create`, `/join`, `/leave`, and `/logout` with both per-client and global caps.
  - Client IPs are hashed with HMAC-SHA256 using an ephemeral key that exists only in process memory and is lost on restart. Tracked entries are periodically swept and size-capped to bound memory usage.

- **Concurrency & Data Integrity**
  - `post_joins` enforces `UNIQUE (user_id, post_id)` at the database level, and `posts` enforces `CHECK (joined >= 0)` and `CHECK (needed >= 1)`.
  - Join/leave operations use transactional inserts (`IntegrityError` handling), atomic SQL counter updates (`joined = joined + 1`), and `DELETE ... RETURNING` to prevent duplicate joins, lost updates, and negative counts under concurrent requests.

- **Browser, CSRF & Transport Hardening**
  - Middleware enforces `Sec-Fetch-Site`, `Origin`, and `Referer` checks on all state-changing methods (`POST`/`PUT`/`PATCH`/`DELETE`).
  - Security headers on every response: `Content-Security-Policy` (`script-src 'self'; frame-ancestors 'none'`), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store` on sensitive endpoints, and `Strict-Transport-Security` over HTTPS.
  - Remote PostgreSQL connections enforce full TLS certificate and hostname verification (`verify-full` via `ssl.create_default_context()`).
  - OpenAPI/Swagger endpoints (`/docs`, `/redoc`, `/openapi.json`) are disabled by default.

## API Overview

| Method | Endpoint | Auth | Description |
| --- | --- | --- | --- |
| `POST` | `/signup` | No | Generate a new anonymous account (`username`, `password`) |
| `POST` | `/login` | No | Authenticate and set the `HttpOnly` JWT cookie |
| `POST` | `/logout` | Cookie | Revoke current JWT `jti` and clear cookie |
| `GET` | `/posts/unjoined` | Cookie | List posts the user has not joined (`limit`, `offset`) |
| `GET` | `/posts/joined` | Cookie | List posts the user has joined (`limit`, `offset`) |
| `GET` | `/posts/your` | Cookie | List posts created by the user (`limit`, `offset`) |
| `POST` | `/posts/create` | Cookie | Publish a new post (`post`, `needed`) |
| `POST` | `/join/{post_id}` | Cookie | Atomically join a post |
| `POST` | `/leave/{post_id}` | Cookie | Atomically leave a post |

## Project Structure

```text
.
├── app/
│   ├── main.py          # FastAPI routes, lifespan, CSRF & security-header middleware
│   ├── auth.py          # CSPRNG credential generation, bcrypt hashing, JWT_SECRET check
│   ├── secops.py        # JWT creation/verification, cookie helpers, revocation check
│   ├── ratelimit.py     # Ephemeral-key HMAC sliding-window rate limiters
│   ├── database.py      # Async SQLAlchemy engine & verified TLS config
│   ├── models.py        # ORM models & uniqueness/check constraints
│   ├── schemas.py       # Pydantic request/response validation schemas
│   └── static/          # Vanilla HTML/CSS/JS frontend & assets
├── database/            # Database creation SQL & sample seed JSON
├── tests/               # Pytest unit & security test suite
├── .github/workflows/   # GitHub Actions CI workflow
├── query.sql            # Reference PostgreSQL table schema
├── requirements.txt
├── requirements-dev.txt
├── pytest.ini
└── .env.example
```

## Running Tests

Tests mock the database session in memory, so they run fast with no live PostgreSQL instance or `.env` file required:

```bash
pip install -r requirements-dev.txt
pytest -v
```

GitHub Actions automatically runs the full suite on every push and pull request to `main`.

## Local Setup

### Prerequisites
- Python 3.11+
- PostgreSQL 14+

### Steps

1. **Create and activate a virtual environment**
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Create the PostgreSQL database**
   ```bash
   createdb Seplebis
   ```

3. **Configure environment variables**
   ```bash
   cp .env.example .env
   ```
   Edit `.env` with your PostgreSQL connection string and a random `JWT_SECRET` (at least 32 bytes — e.g., `python3 -c "import secrets; print(secrets.token_hex(32))"`).

4. **Run the server**
   ```bash
   uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
   ```
   Tables and indexes are created automatically on startup. Open **http://localhost:8000** in your browser.

## Environment Variables

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `DATABASE_URL` | Yes | — | PostgreSQL connection URL (remote hosts default to `verify-full` TLS) |
| `JWT_SECRET` | Yes | — | HS256 signing secret (minimum 32 bytes; validated at startup) |
| `COOKIE_SECURE` | No | `true` | Set to `false` only if testing locally over plain HTTP in a browser that rejects `Secure` cookies |
| `ENABLE_DOCS` | No | `false` | Set to `true` to enable `/docs`, `/redoc`, and `/openapi.json` locally |

> **Production note:** Behind a reverse proxy, run Uvicorn with `--proxy-headers --forwarded-allow-ips=<PROXY_IP>`. For multi-worker deployments, move rate limiting from in-memory storage to Redis.

## License

This project is licensed under the [MIT License](LICENSE).
