"""Week 4 SRE tests: Redis-backed Smart Cache, Redis Rate Limiter, and Docker Compose config."""

from pathlib import Path

from app.cache.smart_cache import SmartCacheService
from app.core.security_middleware import SlidingWindowRateLimiter


class _FakeRedis:
    def __init__(self):
        self.kv = {}
        self.zsets = {}

    def ping(self):
        return True

    def get(self, key):
        return self.kv.get(key)

    def setex(self, key, ttl, value):
        self.kv[key] = value

    def pipeline(self):
        return _FakePipeline(self)


class _FakePipeline:
    def __init__(self, r: _FakeRedis):
        self.r = r
        self.ops = []

    def zremrangebyscore(self, key, min_s, max_s):
        self.ops.append(("zremrangebyscore", key, min_s, max_s))

    def zcard(self, key):
        self.ops.append(("zcard", key))

    def zadd(self, key, mapping):
        self.ops.append(("zadd", key, mapping))

    def expire(self, key, ttl):
        self.ops.append(("expire", key, ttl))

    def execute(self):
        results = []
        for op in self.ops:
            kind = op[0]
            key = op[1]
            if kind == "zremrangebyscore":
                _, _, min_s, max_s = op
                zs = self.r.zsets.setdefault(key, {})
                to_del = [m for m, sc in zs.items() if min_s <= sc <= max_s]
                for m in to_del:
                    del zs[m]
                results.append(len(to_del))
            elif kind == "zcard":
                results.append(len(self.r.zsets.get(key, {})))
            elif kind == "zadd":
                _, _, mapping = op
                zs = self.r.zsets.setdefault(key, {})
                zs.update(mapping)
                results.append(len(mapping))
            elif kind == "expire":
                results.append(True)
        return results


def test_smart_cache_uses_redis_when_available():
    """SmartCacheService stores and retrieves entries via Redis when configured."""
    cache = SmartCacheService()
    orig_redis = cache._redis
    try:
        fake_r = _FakeRedis()
        cache._redis = fake_r
        payload = {"scenario_id": "CUSTOM_REDIS_TEST", "risk": {"risk_score": 42.0}}
        cache.save_analysis("deadbeef1234", payload)
        # Clear in-memory entry to prove Redis serves it
        cache._in_memory_cache.pop("deadbeef1234", None)
        loaded = cache.get_by_hash("deadbeef1234")
        assert loaded == payload
    finally:
        cache._redis = orig_redis
        cache._in_memory_cache.pop("deadbeef1234", None)


def test_rate_limiter_redis_and_in_memory_fallback():
    """SlidingWindowRateLimiter enforces limits via Redis pipeline and falls back cleanly."""
    limiter = SlidingWindowRateLimiter()
    limiter._redis_checked = True
    limiter._redis = _FakeRedis()

    assert limiter.is_allowed("auth:10.0.0.1", limit=2, window_seconds=60)[0] is True
    assert limiter.is_allowed("auth:10.0.0.1", limit=2, window_seconds=60)[0] is True
    allowed, retry = limiter.is_allowed("auth:10.0.0.1", limit=2, window_seconds=60)
    assert allowed is False
    assert retry >= 1

    # In-memory fallback when Redis is None
    limiter._redis = None
    assert limiter.is_allowed("auth:10.0.0.2", limit=1, window_seconds=60)[0] is True
    assert limiter.is_allowed("auth:10.0.0.2", limit=1, window_seconds=60)[0] is False


def test_docker_compose_has_redis_service():
    """Verify docker-compose.yml defines predictrx-redis and wires REDIS_URL."""
    compose = (Path(__file__).resolve().parents[2] / "docker-compose.yml").read_text(encoding="utf-8")
    assert "predictrx-redis:" in compose
    assert "redis:7-alpine" in compose
    assert "REDIS_URL:" in compose
