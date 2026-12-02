"""Save a finished decision as a replay scenario (event + all adapter responses + LLM outputs + clock).

Usage (from backend/): python scripts/record_scenario.py <decision_id> <scenario_id> ["Title"]
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sqlalchemy import select  # noqa: E402

from app.db.models import Decision, Snapshot  # noqa: E402
from app.db.session import init_db, session_scope  # noqa: E402
from app.settings import SCENARIOS_DIR  # noqa: E402


def record(decision_id: int, scenario_id: str, title: str | None = None) -> Path:
    init_db()
    with session_scope() as s:
        d = s.get(Decision, decision_id)
        if not d:
            raise SystemExit(f"decision {decision_id} not found")
        snap = s.scalar(select(Snapshot).where(Snapshot.decision_id == decision_id, Snapshot.kind == "replay_bundle"))
        if not snap:
            raise SystemExit("no replay bundle recorded for that decision")
        bundle = json.loads(snap.payload_json)
        final, mode = d.final, d.mode
    ev = {k: bundle["event"].get(k) for k in ("source", "symbol", "headline", "body", "url", "published_at",
                                              "source_hint")}
    scenario = {"id": scenario_id, "title": title or ev["headline"][:80], "expected": final,
                "recorded_at": datetime.now(timezone.utc).isoformat(), "recorded_from": mode,
                "clock": bundle["clock"], "event": ev, "responses": bundle["responses"], "llm": bundle["llm"]}
    SCENARIOS_DIR.mkdir(parents=True, exist_ok=True)
    path = SCENARIOS_DIR / f"{scenario_id}.json"
    path.write_text(json.dumps(scenario, indent=1), encoding="utf-8")
    print(f"Wrote {path} (expected {final})")
    return path


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    record(int(sys.argv[1]), sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
