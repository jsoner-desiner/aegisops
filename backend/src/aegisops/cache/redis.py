"""Redis async client wrapper.

Provides connection pooling and common cache operations.
"""

import json
from typing import Any

import redis.asyncio as aioredis

from aegisops.config import get_settings

_settings = get_settings()

# Redis connection pool
_redis_pool: aioredis.Redis | None = None


async def get_redis() -> aioredis.Redis:
    """Get or create Redis connection."""
    global _redis_pool
    if _redis_pool is None:
        _redis_pool = aioredis.from_url(
            str(_settings.redis_url),
            encoding="utf-8",
            decode_responses=True,
        )
    return _redis_pool


async def close_redis() -> None:
    """Close Redis connection pool."""
    global _redis_pool
    if _redis_pool is not None:
        await _redis_pool.close()
        _redis_pool = None


async def cache_get(key: str) -> Any | None:
    """Get value from cache by key.

    Gracefully returns None when Redis is unavailable.
    """
    try:
        r = await get_redis()
        value = await r.get(key)
        if value is None:
            return None
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    except Exception:
        # Redis 不可用时返回 None，调用方应从数据源获取
        return None


async def cache_set(
    key: str,
    value: Any,
    expire_seconds: int = 3600,
) -> None:
    """Set value in cache with optional expiration.

    Silently fails when Redis is unavailable.
    """
    try:
        r = await get_redis()
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False)
        await r.set(key, str(value), ex=expire_seconds)
    except Exception:
        pass


async def cache_delete(key: str) -> None:
    """Delete a key from cache."""
    try:
        r = await get_redis()
        await r.delete(key)
    except Exception:
        pass


async def cache_exists(key: str) -> bool:
    """Check if key exists in cache."""
    try:
        r = await get_redis()
        return bool(await r.exists(key))
    except Exception:
        return False
