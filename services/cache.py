"""
StockPulse — In-Memory TTL Cache
Prevents hammering APIs on every page refresh.
"""

import time
import threading

_cache = {}
_lock = threading.Lock()


def cached(key, ttl, fetch_fn):
    """Return cached data if fresh, otherwise call fetch_fn and cache result."""
    now = time.time()
    with _lock:
        if key in _cache and (now - _cache[key]["ts"]) < ttl:
            return _cache[key]["data"]

    # Fetch outside the lock to avoid blocking
    try:
        data = fetch_fn()
    except Exception as e:
        # If fetch fails but we have stale data, return stale
        with _lock:
            if key in _cache:
                return _cache[key]["data"]
        raise e

    with _lock:
        _cache[key] = {"data": data, "ts": time.time()}
    return data


def invalidate(key=None):
    """Clear one key or all cache."""
    with _lock:
        if key:
            _cache.pop(key, None)
        else:
            _cache.clear()
