"""In-memory, privacy-preserving rate limiting.

Clients are identified by an HMAC of their IP address, keyed with a random
secret that exists only in this process's memory. Raw IPs are never stored,
nothing is written to disk, and a restart makes every old key meaningless.

Limits apply per server process. If the app is ever run with several workers
or servers, move this to a shared store with expiring keys (e.g. Redis).
Behind a reverse proxy, run uvicorn with --proxy-headers and
--forwarded-allow-ips so request.client.host is the real client IP.
"""
import hashlib
import hmac
import math
import secrets
import time
from collections import deque

from fastapi import HTTPException, Request

_KEY = secrets.token_bytes(32)
_SWEEP_EVERY = 60  # seconds between removals of idle clients
_MAX_TRACKED_CLIENTS = 10_000


def _client_key(request: Request) -> str:
    ip = request.client.host if request.client else "unknown"
    return hmac.new(_KEY, ip.encode(), hashlib.sha256).hexdigest()


class RateLimiter:
    """Sliding-window limiter, used as a FastAPI dependency.

    limit / window:  max requests per client within `window` seconds.
    global_limit:    optional cap on requests from all clients combined.
    """

    def __init__(self, limit: int, window: float, global_limit: int | None = None):
        self.limit = limit
        self.window = window
        self.global_limit = global_limit
        self._hits: dict[str, deque[float]] = {}
        self._global_hits: deque[float] = deque()
        self._last_sweep = time.monotonic()

    def _prune(self, hits: deque[float], now: float) -> None:
        while hits and hits[0] <= now - self.window:
            hits.popleft()

    def _sweep(self, now: float) -> None:
        for key in list(self._hits):
            self._prune(self._hits[key], now)
            if not self._hits[key]:
                del self._hits[key]
        self._last_sweep = now

    def _reject(self, oldest: float, now: float) -> None:
        retry_after = max(1, math.ceil(oldest + self.window - now))
        raise HTTPException(
            status_code=429,
            detail="Too many attempts, try again later.",
            headers={"Retry-After": str(retry_after)},
        )

    # No awaits inside, so on the single asyncio event loop each check is atomic.
    async def __call__(self, request: Request) -> None:
        now = time.monotonic()
        if now - self._last_sweep > _SWEEP_EVERY or len(self._hits) >= _MAX_TRACKED_CLIENTS:
            self._sweep(now)

        key = _client_key(request)
        if key not in self._hits and len(self._hits) >= _MAX_TRACKED_CLIENTS:
            # Evict the oldest tracked client entry to bound memory usage.
            oldest_key = next(iter(self._hits))
            del self._hits[oldest_key]

        hits = self._hits.setdefault(key, deque())
        self._prune(hits, now)
        if len(hits) >= self.limit:
            self._reject(hits[0], now)

        if self.global_limit is not None:
            self._prune(self._global_hits, now)
            if len(self._global_hits) >= self.global_limit:
                self._reject(self._global_hits[0], now)
            self._global_hits.append(now)

        hits.append(now)


signup_limiter = RateLimiter(limit=5, window=3600, global_limit=300)
login_limiter = RateLimiter(limit=10, window=60, global_limit=600)
create_post_limiter = RateLimiter(limit=20, window=3600, global_limit=1000)
action_limiter = RateLimiter(limit=60, window=60, global_limit=2000)
