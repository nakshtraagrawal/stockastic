"""Event ingestion: NSE RSS (real, every mode) + adapter news + mock presets. De-duplicated by hash."""
from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data import instruments
from app.data.base import NewsItem
from app.data.factory import data_mode, get_adapter
from app.data.nse_rss import item_hash
from app.db.models import Event

log = logging.getLogger(__name__)


def _add(s: Session, item: NewsItem) -> bool:
    h = item_hash(item)
    existing = s.scalar(select(Event).where(Event.hash == h))
    if existing:
        if item.source == "mock_preset" and existing.body != item.body:
            existing.body = item.body  # keep demo presets in sync with their definition
        return False
    s.add(Event(source=item.source, symbol=item.symbol, headline=item.headline, body=item.body, url=item.url,
                published_at=item.published_at.replace(tzinfo=None), hash=h))
    return True


def ingest(s: Session) -> dict:
    adapter = get_adapter()
    counts = {"filings": 0, "news": 0, "presets": 0}
    try:
        for it in adapter.filings():
            counts["filings"] += _add(s, it)
    except Exception as exc:
        log.warning("filings ingest failed: %s", exc)
    if data_mode() == "mock":
        from app.data.mock import preset_events
        for _, it in preset_events(adapter.now()):
            counts["presets"] += _add(s, it)
    try:
        news = adapter.news(instruments.symbols())
        if data_mode() == "mock":
            news = news[:6]  # keep the picker readable: a few synthetic headlines
        else:
            # Upstox tags market-wide wraps to every instrument; keep only stories that name the company
            news = [n for n in news if n.symbol and instruments.match_company(n.headline) == n.symbol]
        for it in news:
            counts["news"] += _add(s, it)
    except Exception as exc:
        log.warning("news ingest failed: %s", exc)
    s.flush()
    return counts
