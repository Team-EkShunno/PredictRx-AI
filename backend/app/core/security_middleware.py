"""OWASP Security Headers, Request-ID Traceability, and Sliding-Window Rate Limiter."""

from collections import defaultdict, deque
import re
import threading
import time
from typing import Callable, Deque, Dict, Optional, Tuple
import uuid
from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger("app.security")

_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_NO_STORE_PATH_PREFIXES = ("/auth/", "/patients", "/predict-rx", "/reports", "/prescriptions", "/dashboard")


def _sanitize_request_id(raw_id: Optional[str]) -> str:
    if raw_id and _SAFE_REQUEST_ID_RE.fullmatch(raw_id.strip()):
        return raw_id.strip()
    return uuid.uuid4().hex[:12]


class SlidingWindowRateLimiter:
    """Thread-safe sliding-window rate limiter with optional Redis backing and in-memory fallback."""

    def __init__(self) -> None:
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._last_prune = time.monotonic()
        self._redis = None
        self._redis_checked = False

    def _get_redis(self):
        if self._redis_checked:
            return self._redis
        self._redis_checked = True
        if not settings.REDIS_URL:
            return None
        try:
            import redis  # type: ignore

            client = redis.Redis.from_url(
                settings.REDIS_URL,
                decode_responses=True,
                socket_connect_timeout=1.0,
                socket_timeout=1.0,
            )
            client.ping()
            self._redis = client
            logger.info("RateLimiter connected to Redis backend.")
        except Exception as exc:
            self._redis = None
            logger.warning("Redis RateLimiter unavailable (%s); using in-memory sliding window.", exc)
        return self._redis

    def is_allowed(self, key: str, limit: int, window_seconds: int) -> Tuple[bool, int]:
        """Check and record a request. Returns (allowed, retry_after_seconds)."""
        r = self._get_redis()
        if r is not None:
            try:
                now_ms = int(time.time() * 1000)
                cutoff_ms = now_ms - (window_seconds * 1000)
                redis_key = f"predictrx:rl:{key}"
                member = f"{now_ms}:{uuid.uuid4().hex[:6]}"
                pipe = r.pipeline()
                pipe.zremrangebyscore(redis_key, 0, cutoff_ms)
                pipe.zcard(redis_key)
                pipe.zadd(redis_key, {member: now_ms})
                pipe.expire(redis_key, window_seconds + 5)
                _, current_count, _, _ = pipe.execute()
                if int(current_count) >= limit:
                    # Remove rejected request so retries don't extend the lockout window
                    try:
                        r.zrem(redis_key, member)
                    except Exception:
                        pass
                    return False, max(1, window_seconds)
                return True, 0
            except Exception as exc:
                logger.warning("Redis rate check failed (%s); falling back to in-memory.", exc)

        now = time.monotonic()
        cutoff = now - window_seconds

        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= limit:
                retry_after = max(1, int(bucket[0] + window_seconds - now) + 1)
                return False, retry_after

            bucket.append(now)

            # Periodic memory pruning to prevent unbounded growth under IP spray
            if now - self._last_prune > 300:
                stale_keys = [k for k, dq in self._buckets.items() if not dq or dq[-1] <= cutoff]
                for k in stale_keys:
                    del self._buckets[k]
                self._last_prune = now

            return True, 0

    def reset(self) -> None:
        """Clear all rate-limit buckets (used by automated tests)."""
        with self._lock:
            self._buckets.clear()
        if self._redis is not None:
            try:
                for k in self._redis.scan_iter("predictrx:rl:*"):
                    self._redis.delete(k)
            except Exception:
                pass


rate_limiter = SlidingWindowRateLimiter()


def _resolve_rate_policy(path: str) -> Optional[Tuple[str, int, int]]:
    """Return (bucket_name, max_requests, window_seconds) for sensitive endpoints."""
    normalized = path.rstrip("/")
    if normalized.endswith("/auth/login") or normalized.endswith("/auth/register"):
        return ("auth", settings.RATE_LIMIT_AUTH_PER_MIN, 60)
    if (
        normalized.endswith("/predict-rx/analyze")
        or normalized.endswith("/predict-rx/recheck")
        or normalized.endswith("/predict-rx/tts")
    ):
        return ("ai_cdss", settings.RATE_LIMIT_AI_PER_MIN, 60)
    return None


class SecurityHeadersAndTraceMiddleware(BaseHTTPMiddleware):
    """Inject OWASP security headers, sanitized X-Request-ID tracing, and rate limiting."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        req_id = _sanitize_request_id(request.headers.get("X-Request-ID"))
        request.state.request_id = req_id
        t0 = time.perf_counter()

        # Apply sliding-window rate limit on sensitive endpoints when enabled
        if settings.RATE_LIMIT_ENABLED and request.method != "OPTIONS":
            policy = _resolve_rate_policy(request.url.path)
            if policy:
                bucket_name, limit, window_s = policy
                peer_ip = request.client.host if request.client else "unknown"
                if settings.TRUST_PROXY_HEADERS:
                    xff = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
                    client_ip = xff or peer_ip
                else:
                    client_ip = peer_ip
                allowed, retry_after = rate_limiter.is_allowed(f"{bucket_name}:{client_ip}", limit, window_s)
                if not allowed:
                    logger.warning("Rate limit exceeded [%s] ip=%s req_id=%s", bucket_name, client_ip, req_id)
                    return JSONResponse(
                        status_code=429,
                        content={
                            "error": "RATE_LIMIT_EXCEEDED",
                            "message": "Too many requests. Please wait before retrying.",
                            "retry_after_seconds": retry_after,
                            "request_id": req_id,
                        },
                        headers={"Retry-After": str(retry_after), "X-Request-ID": req_id},
                    )

        response = await call_next(request)
        latency_ms = int((time.perf_counter() - t0) * 1000)

        # OWASP Security Headers
        response.headers["X-Request-ID"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["X-XSS-Protection"] = "0"
        if any(seg in request.url.path for seg in _NO_STORE_PATH_PREFIXES):
            response.headers["Cache-Control"] = "no-store"
        if settings.ENVIRONMENT.lower() == "production":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

        logger.info("%s %s -> %d (%dms) req_id=%s", request.method, request.url.path, response.status_code, latency_ms, req_id)
        return response