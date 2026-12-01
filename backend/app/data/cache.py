"""Tiny in-process TTL cache. Every live response is stored with the time it was fetched."""
import threading
import time
from typing import Any, Callable

_lock = threading.Lock()
_store: dict[str, tuple[float, Any]] = {}


def cached(key: str, ttl_s: float, fetch: Callable[[], Any]) -> Any:
    now = time.time()
    with _lock:
        hit = _store.get(key)
        if hit and now - hit[0] < ttl_s:
            return hit[1]
    value = fetch()
    with _lock:
        _store[key] = (time.time(), value)
    return value


def fetched_at(key: str) -> float | None:
    hit = _store.get(key)
    return hit[0] if hit else None


def clear() -> None:
    with _lock:
        _store.clear()
