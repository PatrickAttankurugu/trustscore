import time
import hashlib
from fastapi import Request, HTTPException, status
from starlette.middleware.base import BaseHTTPMiddleware
from app.config import get_settings

settings = get_settings()


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Redis-based rate limiting per API key or IP address."""

    def __init__(self, app):
        super().__init__(app)
        self.redis_client = None
        self._init_redis()

    def _init_redis(self):
        try:
            import redis
            self.redis_client = redis.from_url(settings.redis_url, decode_responses=True)
            self.redis_client.ping()
        except Exception:
            self.redis_client = None

    async def dispatch(self, request: Request, call_next):
        # Skip rate limiting for health check
        if request.url.path.endswith("/health"):
            return await call_next(request)

        if self.redis_client is None:
            return await call_next(request)

        # Identify client
        api_key = request.headers.get("X-API-Key")
        if api_key:
            identifier = f"rate:{hashlib.sha256(api_key.encode()).hexdigest()[:16]}"
        else:
            identifier = f"rate:{request.client.host}" if request.client else "rate:unknown"

        # Check rate limit
        current = self.redis_client.get(identifier)
        if current and int(current) >= settings.api_rate_limit_per_minute:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Try again later.",
            )

        # Increment counter
        pipe = self.redis_client.pipeline()
        pipe.incr(identifier)
        pipe.expire(identifier, 60)
        pipe.execute()

        return await call_next(request)
