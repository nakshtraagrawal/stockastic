"""What-If branches per decision: chosen / cash / half_size / as_proposed, marked at +1 trading day close."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data.replay import load_scenario
from app.db.models import Decision, WhatIf

log = logging.getLogger(__name__)
IST = "Asia/Kolkata"


def create(s: Session, decision_id: int, entry_price: float | None, proposed_size: float, chosen_size: float) -> None:
    half = (chosen_size or proposed_size) / 2
    for branch, size in (("chosen", chosen_size), ("cash", 0.0), ("half_size", half), ("as_proposed", proposed_size)):
        s.add(WhatIf(decision_id=decision_id, branch=branch, entry_price=entry_price, size_pct=round(size, 4),
                     status="PENDING" if entry_price else "DATA_UNAVAILABLE"))


def mark_pending(s: Session, adapter) -> int:
    """Mark PENDING rows whose +1 trading-day close now exists. Missing data stays PENDING / DATA_UNAVAILABLE."""
    rows = list(s.scalars(select(WhatIf).where(WhatIf.status == "PENDING")))
    marked = 0
    by_decision: dict[int, list[WhatIf]] = {}
    for r in rows:
        by_decision.setdefault(r.decision_id, []).append(r)
    for did, branch_rows in by_decision.items():
        d = s.get(Decision, did)
        if not d or not d.symbol:
            continue
        try:
            daily = adapter.daily_candles(d.symbol, days=30)
        except Exception as exc:
            log.info("what-if mark skipped for %s: %s", d.symbol, exc)
            continue
        decided_at = d.created_at.replace(tzinfo=timezone.utc)
        if d.scenario_id:  # a replayed scenario is anchored to the moment it was recorded
            try:
                decided_at = datetime.fromisoformat(load_scenario(d.scenario_id)["clock"])
            except Exception:
                pass
        decided = decided_at.astimezone(ZoneInfo(IST)).date()
        after = daily[daily["timestamp"].dt.tz_convert(IST).dt.date > decided]
        if after.empty:
            continue
        close = float(after["close"].iloc[0])
        for r in branch_rows:
            r.mark_1d = close
            r.pnl_1d = round(r.size_pct * (close / r.entry_price - 1), 4) if r.entry_price else None
            r.status = "MARKED"
            marked += 1
    return marked
