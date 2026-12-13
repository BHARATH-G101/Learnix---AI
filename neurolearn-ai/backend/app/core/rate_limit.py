"""Simple in-memory sliding-window rate limiter (per client IP + path group).

Suitable for a single-process deployment. For multi-instance deployments put a
shared limiter (e.g. Redis or the reverse proxy) in front of the API.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.core.config import get_settings


class SlidingWindowLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window: float = 60.0) -> tuple[bool, int]:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > window:
                q.popleft()
            if len(q) >= limit:
                retry = int(window - (now - q[0])) + 1
                return False, retry
            q.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = SlidingWindowLimiter()


def client_ip(request: Request) -> str:
    # Never trust a client-supplied X-Forwarded-For here: anyone could send a fake one to dodge the limits.
    # Behind a reverse proxy, uvicorn's --proxy-headers (trusted --forwarded-allow-ips only) already puts
    # the real visitor address into request.client.
    return request.client.host if request.client else "unknown"


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if not path.startswith("/api/"):
            return await call_next(request)
        s = get_settings()
        ip = client_ip(request)
        if path.startswith(("/api/auth/login", "/api/auth/register", "/api/auth/google")):
            ok, retry = limiter.allow(f"auth:{ip}", s.rate_limit_auth_per_minute)
        else:
            ok, retry = limiter.allow(f"api:{ip}", s.rate_limit_api_per_minute)
        if not ok:
            return JSONResponse(
                {"detail": "Too many requests. Please slow down and try again shortly."},
                status_code=429,
                headers={"Retry-After": str(retry)},
            )
        return await call_next(request)
