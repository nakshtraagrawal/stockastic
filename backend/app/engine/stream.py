"""In-process message bus for live pipeline progress (consumed by the SSE endpoint)."""
import threading
from datetime import datetime, timezone

_lock = threading.Lock()
_runs: dict[int, dict] = {}


def open_run(decision_id: int) -> None:
    with _lock:
        _runs[decision_id] = {"messages": [], "done": False}


def emit(decision_id: int, stage: str, data: dict | None = None, status: str = "ok") -> dict:
    msg = {"stage": stage, "status": status, "data": data or {}, "ts": datetime.now(timezone.utc).isoformat()}
    with _lock:
        run = _runs.setdefault(decision_id, {"messages": [], "done": False})
        run["messages"].append(msg)
        if stage == "done":
            run["done"] = True
    return msg


def get(decision_id: int) -> dict | None:
    with _lock:
        run = _runs.get(decision_id)
        return {"messages": list(run["messages"]), "done": run["done"]} if run else None
