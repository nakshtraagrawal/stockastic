"""Background jobs (simple thread loop): exits every 60s in market hours, equity snapshot every 5 min,
event ingestion every 2 min, what-if marks every 30 min."""
import logging
import threading
import time
from datetime import time as dtime
from zoneinfo import ZoneInfo

from app.data.factory import get_adapter
from app.db.session import session_scope
from app.engine import broker, ingest, whatif

log = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")
_stop = threading.Event()


def market_open(adapter) -> bool:
    try:
        return adapter.session().market_open  # exchange calendar (holidays, special sessions) in live mode
    except Exception:
        t = adapter.now().astimezone(IST)
        return t.weekday() < 5 and dtime(9, 15) <= t.time() <= dtime(15, 30)


def _loop() -> None:
    tick = 0
    while not _stop.is_set():
        try:
            adapter = get_adapter()
            if market_open(adapter):
                with session_scope() as s:
                    from app.engine.rulebook import load_config
                    fills = broker.process_amo(s, adapter, max_gap_pct=load_config().get("amo_max_gap_pct", 3.0))
                    if fills:
                        log.info("AMO: %s", fills)
                    exits = broker.check_exits(s, adapter)
                    if exits:
                        log.info("exits: %s", exits)
            if tick % 5 == 0:
                with session_scope() as s:
                    broker.refresh_marks(s, adapter)
                    broker.snapshot(s, ts=adapter.now())
            if tick % 2 == 0:
                with session_scope() as s:
                    ingest.ingest(s)
            if tick % 30 == 0:
                with session_scope() as s:
                    whatif.mark_pending(s, adapter)
        except Exception as exc:
            log.warning("scheduler tick failed: %s", exc)
        tick += 1
        _stop.wait(60)


def start() -> None:
    threading.Thread(target=_loop, daemon=True, name="stockastic-scheduler").start()


def stop() -> None:
    _stop.set()
