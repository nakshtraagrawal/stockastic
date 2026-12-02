"""Run the full pipeline on today's most material real events (DATA_MODE=live) and print a results table.

Usage (from backend/): python scripts/run_live_events.py [max_events]
Then record the interesting ones with scripts/record_scenario.py <decision_id> real_<name> "Title".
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

ROUTINE = ("trading window", "newspaper", "loss of share", "duplicate", "reg. 74", "certificate", "esop", "esos",
           "investor meet", "analysts/institutional", "xbrl", "record date", "updates", "spurt in volume")


def material(e: Event) -> bool:
    h = e.headline.lower()
    return not any(k in h for k in ROUTINE)


def main():
    get_settings().stage_delay_s = 0
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    print(banner())
    init_db()
    with session_scope() as s:
        broker.reset(s)
        print("ingest:", ingest.ingest(s))
        evs = [e for e in s.scalars(select(Event).order_by(Event.published_at.desc())) if material(e)]
        seen, picks = set(), []
        for e in evs:  # one event per symbol, most recent first
            if e.symbol not in seen:
                seen.add(e.symbol)
                picks.append((e.id, e.symbol, e.source, e.headline))
    for eid, sym, src, head in picks[:limit]:
        did = pipeline.start_run(event_id=eid, background=False)
        with session_scope() as s:
            d = s.get(Decision, did)
            runs = {r.agent: json.loads(r.output_json) for r in
                    s.scalars(select(AgentRun).where(AgentRun.decision_id == did)) if r.output_json}
            n, dec, cr = runs.get("news", {}), runs.get("decision", {}), runs.get("critic", {})
            print(f"\n#{did} {sym:<10} [{src}] {head[:95]}")
            print(f"   news={n.get('sentiment')}/{n.get('materiality')}  decision={dec.get('action')} "
                  f"{dec.get('size_pct_of_equity', '')}% conf {dec.get('confidence', '')}  critic={cr.get('verdict', '-')}/"
                  f"{cr.get('severity', '-')}  ->  {d.final} {d.approved_size_pct}%  ({d.total_latency_ms} ms)  {d.reason}")


if __name__ == "__main__":
    main()
