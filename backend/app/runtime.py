"""Activate a data mode at startup or at runtime (UI switch). Each mode keeps its own SQLite database, so
simulated trades are never marked against live prices (and vice versa)."""
import logging
import threading

from app.data import cache
from app.data.factory import banner, get_adapter
from app.db import session
from app.db.models import PortfolioSnapshot
from app.settings import get_settings

log = logging.getLogger("stockastic")
MODES = ("live", "mock", "replay")
_lock = threading.Lock()


def db_url(mode: str) -> str:
    url = get_settings().database_url
    return url.replace("{mode}", mode)


def activate(mode: str | None = None) -> str:
    s = get_settings()
    with _lock:
        previous = s.data_mode
        if mode:
            if mode not in MODES:
                raise ValueError(f"unknown mode {mode!r}")
            s.data_mode = mode
        get_adapter.cache_clear()
        try:
            get_adapter()  # fail fast (e.g. live without a token)
        except Exception:
            s.data_mode = previous
            get_adapter.cache_clear()
            raise
        cache.clear()
        session.init_db(db_url(s.data_mode))
        from app.data.mock import SIM
        from app.engine import broker
        with session.session_scope() as db:
            if not db.query(PortfolioSnapshot).first():
                broker.snapshot(db)
            SIM["day"] = int(session.get_state(db, "sim_day", "0") or 0) if s.data_mode == "mock" else 0
        log.warning(banner() + f"\n  database: {db_url(s.data_mode)}")
        return s.data_mode
