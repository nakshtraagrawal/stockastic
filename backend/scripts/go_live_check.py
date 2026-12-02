"""Go-live readiness: call every Upstox method once for 2 stocks, print PASS/FAIL, then run one real pipeline.

Usage (from backend/): python scripts/go_live_check.py [--no-pipeline]
Requires UPSTOX_ANALYTICS_TOKEN in .env. Forces DATA_MODE=live for this process only.
"""
import os
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DATA_MODE"] = "live"

from app.settings import get_settings  # noqa: E402

SYMS = ["RELIANCE", "INFY"]


def main():
    s = get_settings()
    s.data_mode = "live"
    if not s.upstox_analytics_token:
        print("FAIL  UPSTOX_ANALYTICS_TOKEN missing: paste it into .env (Upstox Developer Apps -> Analytics tab).")
        sys.exit(1)
    from app.data.upstox import UpstoxAdapter
    a = UpstoxAdapter(s.upstox_analytics_token)
    checks = {
        "LTP v3": lambda: a.ltp(SYMS),
        "Historical candles v3 (daily)": lambda: {x: len(a.daily_candles(x, 365)) for x in SYMS},
        "Intraday candles v3": lambda: {x: len(a.intraday_candles(x)) for x in SYMS},
        "News": lambda: len(a.news(SYMS)),
        "Key ratios": lambda: {x: list(a.key_ratios(x)) for x in SYMS},
        "Market context (FII, DII, VIX, Nifty)": lambda: a.market_context(),
        "NSE filings RSS": lambda: len(a.filings()),
    }
    failed = 0
    for name, fn in checks.items():
        try:
            out = fn()
            print(f"PASS  {name}: {str(out)[:160]}")
        except Exception as exc:
            failed += 1
            print(f"FAIL  {name}: {type(exc).__name__}: {exc}")
    if failed:
        print(f"\n{failed} endpoint(s) failed. Fix UpstoxAdapter before running the live pipeline.")
        sys.exit(1)
    if "--no-pipeline" in sys.argv:
        return
    from sqlalchemy import select
    from app.db.models import Decision, Event
    from app.db.session import init_db, session_scope
    from app.engine import ingest, pipeline
    s.stage_delay_s = 0
    init_db()
    with session_scope() as sess:
        print("ingest:", ingest.ingest(sess))
        ev = sess.scalar(select(Event).where(Event.source.in_(["nse_filing", "upstox_news"]))
                         .order_by(Event.published_at.desc()))
        if not ev:
            print("No real events available right now; endpoints are fine.")
            return
        eid, headline = ev.id, ev.headline
    print(f"\nRunning pipeline on real event: {headline[:100]}")
    try:
        did = pipeline.start_run(event_id=eid, background=False)
        with session_scope() as sess:
            d = sess.get(Decision, did)
            print(f"Decision {did}: {d.final} size {d.approved_size_pct}% ({d.total_latency_ms} ms) {d.reason or ''}")
    except Exception:
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
