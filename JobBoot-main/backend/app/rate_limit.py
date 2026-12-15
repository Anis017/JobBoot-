"""Rate limiter supporting Redis (distributed) with in-memory fallback."""

import os
import time
from collections import defaultdict, deque
from typing import Deque, Dict

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, requests_per_minute: int = 120, redis_url: str = "", trust_proxy_headers: bool = False):
        super().__init__(app)
        self.limit = requests_per_minute
        self.window = 60
        self.trust_proxy_headers = trust_proxy_headers
        self.redis = None
        if redis_url:
            try:
                import redis

                self.redis = redis.from_url(redis_url)
                self.redis.ping()
            except Exception:
                self.redis = None
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next):
        if request.url.path == "/api/health":
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        if self.trust_proxy_headers:
            forwarded = request.headers.get("x-forwarded-for", "")
            if forwarded.strip():
                client_ip = forwarded.split(",")[0].strip()
        key = f"rl:{client_ip}"

        if self.redis is not None:
            try:
                current = self.redis.incr(key)
                if current == 1:
                    self.redis.expire(key, self.window)
                if current > self.limit:
                    return JSONResponse(
                        status_code=429,
                        content={"detail": "Too many requests. Please slow down."},
                        headers={"Retry-After": "60"},
                    )
            except Exception:
                pass
        else:
            now = time.monotonic()
            bucket = self._buckets[client_ip]
            while bucket and now - bucket[0] > self.window:
                bucket.popleft()
            if len(bucket) >= self.limit:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Too many requests. Please slow down."},
                    headers={"Retry-After": "60"},
                )
            bucket.append(now)

        return await call_next(request)
