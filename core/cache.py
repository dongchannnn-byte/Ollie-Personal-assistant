"""Simple in-memory cache with TTL for responses."""

import time
from dataclasses import dataclass, field
from typing import Any, Callable, Generic, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class CachedValue(Generic[T]):
    """Wrapper for cached value with expiration time."""
    value: T
    expires_at: float
    
    @property
    def is_expired(self) -> bool:
        return time.time() >= self.expires_at


class SimpleCache(Generic[T]):
    """Thread-safe in-memory cache with TTL support."""
    
    def __init__(self, default_ttl_seconds: float = 300):
        """
        Initialize cache.
        
        Args:
            default_ttl_seconds: Default time-to-live for cached values
        """
        self._cache: dict[str, CachedValue[T]] = {}
        self._default_ttl = default_ttl_seconds
    
    def get(self, key: str) -> T | None:
        """Get value from cache if present and not expired."""
        cached = self._cache.get(key)
        if cached is None:
            return None
        
        if cached.is_expired:
            del self._cache[key]
            return None
        
        return cached.value
    
    def set(self, key: str, value: T, ttl_seconds: float | None = None) -> None:
        """Set value in cache with optional TTL."""
        ttl = ttl_seconds if ttl_seconds is not None else self._default_ttl
        expires_at = time.time() + ttl
        self._cache[key] = CachedValue(value, expires_at)
    
    def get_or_compute(
        self,
        key: str,
        compute_fn: Callable[[], T],
        ttl_seconds: float | None = None,
    ) -> T:
        """Get from cache or compute and cache value."""
        cached = self.get(key)
        if cached is not None:
            return cached
        
        value = compute_fn()
        self.set(key, value, ttl_seconds)
        return value
    
    def clear(self) -> None:
        """Clear all cached values."""
        self._cache.clear()
    
    def cleanup_expired(self) -> None:
        """Remove expired entries."""
        now = time.time()
        expired_keys = [
            key for key, cached in self._cache.items()
            if cached.expires_at <= now
        ]
        for key in expired_keys:
            del self._cache[key]


# Global caches for common responses
WEATHER_CACHE = SimpleCache[str](default_ttl_seconds=600)  # 10 min
LLM_RESPONSE_CACHE = SimpleCache[str](default_ttl_seconds=300)  # 5 min
