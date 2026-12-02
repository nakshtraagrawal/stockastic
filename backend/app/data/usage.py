"""In-process API usage meter (Upstox calls, LLM calls/tokens) against the providers' published limits."""
import threading
import time
from collections import deque

_lock = threading.Lock()
_calls: dict[str, deque] = {}           # api -> timestamps of calls
_endpoints: dict[str, int] = {}          # "api:endpoint" -> count since start
_tokens: dict[str, deque] = {}           # model -> (ts, tokens)
_rate_headers: dict[str, dict] = {}      # provider/model -> last seen x-ratelimit-* headers
_started = time.time()

LIMITS = {
    "upstox": {"per_second": 50, "per_minute": 500, "per_30_minutes": 2000},  # standard APIs, per user
}


def record_call(api: str, endpoint: str) -> None:
    now = time.time()
    with _lock:
        _calls.setdefault(api, deque()).append(now)
        _endpoints[f"{api}:{endpoint}"] = _endpoints.get(f"{api}:{endpoint}", 0) + 1
        q = _calls[api]
        while q and now - q[0] > 86400:
            q.popleft()


def record_tokens(model: str, tokens: int) -> None:
    now = time.time()
    with _lock:
        q = _tokens.setdefault(model, deque())
        q.append((now, tokens))
        while q and now - q[0][0] > 86400:
            q.popleft()


def record_rate_headers(key: str, headers: dict) -> None:
    with _lock:
        _rate_headers[key] = {k: v for k, v in headers.items() if k.lower().startswith("x-ratelimit")}


def _count(q: deque, window: float, now: float) -> int:
    return sum(1 for t in q if now - t <= window)


def summary() -> dict:
    now = time.time()
    with _lock:
        apis = {}
        for api, q in _calls.items():
            apis[api] = {"last_second": _count(q, 1, now), "last_minute": _count(q, 60, now),
                         "last_30_minutes": _count(q, 1800, now), "last_24h": len(q),
                         "limits": LIMITS.get(api)}
        llm = {}
        for model, q in _tokens.items():
            llm[model] = {"calls_last_minute": sum(1 for t, _ in q if now - t <= 60),
                          "tokens_last_minute": sum(n for t, n in q if now - t <= 60),
                          "calls_24h": len(q), "tokens_24h": sum(n for _, n in q),
                          "provider_headers": _rate_headers.get(model, {})}
        return {"since": _started, "apis": apis, "endpoints": dict(_endpoints), "llm": llm}
