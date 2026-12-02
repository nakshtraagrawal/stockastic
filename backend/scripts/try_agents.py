"""Run the full pipeline (all 4 agents + rulebook) on the mock event presets and print results.

Usage (from backend/, DATA_MODE=mock): python scripts/try_agents.py [preset ...]
Presets: approve reduce reject no_trade. Resets the paper portfolio first.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sqlalchemy import select  # noqa: E402

from app.data.factory import banner  # noqa: E402
from app.db.models import AgentRun, Decision, Event  # noqa: E402
from app.db.session import init_db, session_scope  # noqa: E402
from app.engine import broker, ingest, pipeline  # noqa: E402
from app.settings import get_settings  # noqa: E402


def main():
    get_settings().stage_delay_s = 0
    presets = sys.argv[1:] or ["approve", "reduce", "reject", "no_trade"]
    print(banner())
    init_db()
    with session_scope() as s:
        broker.reset(s)
        ingest.ingest(s)
    for pid in presets:
        with session_scope() as s:
            ev = s.scalar(select(Event).where(Event.url == f"mock://preset/{pid}").order_by(Event.id.desc()))
            eid = ev.id
        did = pipeline.start_run(event_id=eid, background=False)
        with session_scope() as s:
            d = s.get(Decision, did)
            runs = s.scalars(select(AgentRun).where(AgentRun.decision_id == did)).all()
            print(f"\n=== preset {pid} -> decision {did}: {d.final} size {d.approved_size_pct:.2f}% "
                  f"({d.total_latency_ms} ms) reason: {d.reason}")
            for r in runs:
                o = json.loads(r.output_json) if r.output_json else {}
                brief = {k: o.get(k) for k in ("sentiment", "materiality", "source_credibility", "fundamental_view",
                                               "macro_view", "action", "size_pct_of_equity", "stop_loss_pct",
                                               "confidence", "verdict", "suggested_size_pct", "severity") if k in o}
                print(f"  {r.agent:<9} {r.provider}/{r.model} {r.latency_ms:>6} ms  {brief}  {r.error or ''}")
            if d.rule_checks_json:
                for c in json.loads(d.rule_checks_json)["checks"]:
                    if c["result"] != "PASS":
                        print(f"  {c['id']:<4} {c['result']:<6} {c['reason']}")


if __name__ == "__main__":
    main()
