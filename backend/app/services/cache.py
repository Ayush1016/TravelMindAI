import time
from typing import Any


class TTLCache:
    """Lightweight in-memory TTL cache (no Redis required)."""

    def __init__(self, max_size: int = 256):
        self._store: dict[str, tuple[float, Any]] = {}
        self._max_size = max_size

    def get(self, key: str) -> Any | None:
        entry = self._store.get(key)
        if not entry:
            return None
        expires_at, value = entry
        if time.monotonic() > expires_at:
            self._store.pop(key, None)
            return None
        return value

    def set(self, key: str, value: Any, ttl_seconds: int) -> None:
        if len(self._store) >= self._max_size:
            oldest_key = next(iter(self._store))
            self._store.pop(oldest_key, None)
        self._store[key] = (time.monotonic() + ttl_seconds, value)


weather_cache = TTLCache(max_size=128)
geocode_cache = TTLCache(max_size=256)
