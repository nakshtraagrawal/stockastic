"""Paper broker: the ONLY broker in this project. Virtual money, simulated fills, SQLite state.

Fill = LTP x (1 +/- 0.05%), whole shares, costs 0.1% of turnover per side.
"""
from __future__ import annotations

import logging
import math
import threading
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.data.base import Quote
from app.db.models import Order, PendingOrder, PortfolioSnapshot, Position, utcnow
from app.db.session import get_state, set_state
from app.engine.rulebook import Holding, PortfolioState
from app.settings import get_settings

log = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")
SLIPPAGE = 0.0005
COST_RATE = 0.001
_portfolio_lock = threading.Lock()
_portfolio_lock_key = "_broker_portfolio_lock_held"


def _f(s: Session, key: str, default: float) -> float:
    return float(get_state(s, key, str(default)))


def _release_portfolio_lock(s: Session, transaction) -> None:
    if transaction.parent is None and s.info.pop(_portfolio_lock_key, False):
        _portfolio_lock.release()


event.listen(Session, "after_transaction_end", _release_portfolio_lock)


def _lock_portfolio(s: Session) -> None:
    if s.info.get(_portfolio_lock_key):
        return
    if not s.in_transaction():
        s.begin()
    _portfolio_lock.acquire()
    s.info[_portfolio_lock_key] = True


def cash(s: Session) -> float:
    return _f(s, "cash", get_settings().starting_capital)


def realized(s: Session) -> float:
    return _f(s, "realized_pnl", 0.0)


def kill_switch(s: Session) -> bool:
    return get_state(s, "kill_switch", "0") == "1"


def set_kill_switch(s: Session, on: bool) -> None:
    set_state(s, "kill_switch", "1" if on else "0")


def open_positions(s: Session) -> list[Position]:
    return list(s.scalars(select(Position).where(Position.closed_at.is_(None)).order_by(Position.opened_at)))


def refresh_marks(s: Session, adapter) -> None:
    """Update last_price of open positions from the adapter. Leaves old marks if data is unavailable."""
    pos = open_positions(s)
    if not pos:
        return
    try:
        quotes = adapter.ltp([p.symbol for p in pos])
    except Exception as exc:
        log.warning("mark refresh failed: %s", exc)
        return
    for p in pos:
        if p.symbol in quotes:
            p.last_price = quotes[p.symbol].last_price


def summary(s: Session) -> dict:
    pos = open_positions(s)
    c = cash(s)
    mv = sum(p.qty * (p.last_price or p.avg_price) for p in pos)
    unreal = sum(p.qty * ((p.last_price or p.avg_price) - p.avg_price) for p in pos)
    equity = c + mv
    start_of_day = _start_of_day_equity(s) or get_settings().starting_capital
    from sqlalchemy import func
    charges = float(s.scalar(select(func.coalesce(func.sum(Order.costs), 0.0))) or 0.0)
    slippage = float(sum(p.qty * p.avg_price * SLIPPAGE / (1 + SLIPPAGE) for p in pos))
    return {
        "charges_paid": round(charges, 2),
        "slippage_open": round(slippage, 2),
        "pnl_before_costs": round(realized(s) + unreal + charges + slippage, 2),
        "cash": round(c, 2), "equity": round(equity, 2), "invested": round(mv, 2),
        "realized_pnl": round(realized(s), 2), "unrealized_pnl": round(unreal, 2),
        "day_pnl_pct": round((equity / start_of_day - 1) * 100, 3) if start_of_day else 0.0,
        "starting_capital": get_settings().starting_capital, "kill_switch": kill_switch(s),
        "positions": [{
            "id": p.id, "symbol": p.symbol, "sector": p.sector, "qty": p.qty, "avg_price": p.avg_price,
            "last_price": p.last_price or p.avg_price, "stop_price": p.stop_price, "target_price": p.target_price,
            "market_value": round(p.qty * (p.last_price or p.avg_price), 2),
            "unrealized_pnl": round(p.qty * ((p.last_price or p.avg_price) - p.avg_price), 2),
            "opened_at": p.opened_at.isoformat() + "Z", "decision_id": p.decision_id,
        } for p in pos],
    }


def _start_of_day_equity(s: Session) -> float | None:
    today_ist = datetime.now(IST).replace(hour=0, minute=0, second=0, microsecond=0)
    start_utc = today_ist.astimezone(timezone.utc).replace(tzinfo=None)
    snap = s.scalars(select(PortfolioSnapshot).where(PortfolioSnapshot.ts >= start_utc)
                     .order_by(PortfolioSnapshot.ts)).first()
    if snap:
        return snap.equity
    prev = s.scalars(select(PortfolioSnapshot).order_by(PortfolioSnapshot.ts.desc())).first()
    return prev.equity if prev else None


def state_for_rules(s: Session) -> PortfolioState:
    sm = summary(s)
    return PortfolioState(
        equity=sm["equity"], cash=sm["cash"], day_pnl_pct=sm["day_pnl_pct"], kill_switch=sm["kill_switch"],
        positions=[Holding(symbol=p["symbol"], sector=p["sector"], market_value=p["market_value"])
                   for p in sm["positions"]],
    )


def buy(s: Session, *, decision_id: int | None, symbol: str, sector: str, size_pct: float, stop_pct: float,
        target_pct: float | None, holding_days: int | None, quote: Quote) -> Order | None:
    if quote is None or not quote.last_price:
        raise ValueError("DATA_UNAVAILABLE: no price to fill against")
    _lock_portfolio(s)
    equity = summary(s)["equity"]
    fill = round(quote.last_price * (1 + SLIPPAGE), 2)
    qty = math.floor(equity * size_pct / 100 / fill)
    if qty <= 0:
        return None
    turnover = qty * fill
    costs = round(turnover * COST_RATE, 2)
    if turnover + costs > cash(s):
        return None
    set_state(s, "cash", str(cash(s) - turnover - costs))
    set_state(s, "realized_pnl", str(realized(s) - costs))
    order = Order(decision_id=decision_id, symbol=symbol, side="BUY", qty=qty, fill_price=fill, costs=costs)
    s.add(order)
    s.add(Position(symbol=symbol, sector=sector, qty=qty, avg_price=fill, last_price=quote.last_price,
                   stop_price=round(fill * (1 - stop_pct / 100), 2),
                   target_price=round(fill * (1 + target_pct / 100), 2) if target_pct else None,
                   holding_days=holding_days, decision_id=decision_id))
    s.flush()
    return order


def sell(s: Session, p: Position, price: float, reason: str, decision_id: int | None = None) -> Order:
    _lock_portfolio(s)
    fill = round(price * (1 - SLIPPAGE), 2)
    turnover = p.qty * fill
    costs = round(turnover * COST_RATE, 2)
    pnl = (fill - p.avg_price) * p.qty - costs
    set_state(s, "cash", str(cash(s) + turnover - costs))
    set_state(s, "realized_pnl", str(realized(s) + (fill - p.avg_price) * p.qty - costs))
    p.closed_at, p.exit_price, p.exit_reason, p.realized_pnl = utcnow(), fill, reason, round(pnl, 2)
    p.last_price = price
    order = Order(decision_id=decision_id or p.decision_id, symbol=p.symbol, side="SELL", qty=p.qty,
                  fill_price=fill, costs=costs)
    s.add(order)
    s.flush()
    return order


def check_exits(s: Session, adapter) -> list[dict]:
    """Stop / target / time-stop exits. Skips symbols with no fresh price (never fabricates)."""
    pos = open_positions(s)
    if not pos:
        return []
    quotes = adapter.ltp([p.symbol for p in pos])
    now = adapter.now().astimezone(timezone.utc).replace(tzinfo=None)  # market clock (simulated in mock mode)
    exits = []
    for p in pos:
        q = quotes.get(p.symbol)
        if not q:
            continue
        p.last_price = q.last_price
        reason = None
        if q.last_price <= p.stop_price:
            reason = "STOP"
        elif p.target_price and q.last_price >= p.target_price:
            reason = "TARGET"
        elif p.holding_days and now - p.opened_at >= timedelta(days=p.holding_days * 7 / 5):
            reason = "TIME_STOP"
        if reason:
            sell(s, p, q.last_price, reason)
            exits.append({"symbol": p.symbol, "reason": reason, "price": q.last_price})
    return exits


def queue_amo(s: Session, *, decision_id: int | None, symbol: str, sector: str, size_pct: float, stop_pct: float,
              target_pct: float | None, holding_days: int | None, ref_price: float,
              execute_after: datetime | None) -> PendingOrder:
    po = PendingOrder(decision_id=decision_id, symbol=symbol, sector=sector, size_pct=size_pct, stop_pct=stop_pct,
                      target_pct=target_pct, holding_days=holding_days, ref_price=ref_price,
                      execute_after=execute_after.astimezone(timezone.utc).replace(tzinfo=None) if execute_after else None)
    s.add(po)
    s.flush()
    return po


def pending(s: Session) -> list[PendingOrder]:
    return list(s.scalars(select(PendingOrder).where(PendingOrder.status == "QUEUED").order_by(PendingOrder.id)))


def process_amo(s: Session, adapter, max_gap_pct: float = 3.0, max_age_s: int = 60) -> list[dict]:
    """Fill queued AMOs once the market is open, at a fresh price. Safety re-checks at the fill:
    kill switch, duplicate position, cash, price freshness, and an opening-gap guard (gap beyond
    max_gap_pct or below the stop => cancel). Missing price => stays queued (never fabricated)."""
    queued = pending(s)
    if not queued:
        return []
    sess = adapter.session()
    if not sess.market_open:
        return []
    now = adapter.now()
    quotes = adapter.ltp(sorted({p.symbol for p in queued}))
    held = {p.symbol for p in open_positions(s)}
    out = []
    for po in queued:
        if po.execute_after and now.astimezone(timezone.utc).replace(tzinfo=None) < po.execute_after:
            continue
        q = quotes.get(po.symbol)
        if not q or (now - q.as_of).total_seconds() > max_age_s:
            continue  # wait for a fresh price
        gap = (q.last_price / po.ref_price - 1) * 100
        reason = None
        if kill_switch(s):
            reason = "kill switch engaged"
        elif po.symbol in held:
            reason = f"already holding {po.symbol}"
        elif gap <= -po.stop_pct:
            reason = f"opened {gap:+.2f}% vs {po.ref_price}: already through the {po.stop_pct}% stop"
        elif abs(gap) > max_gap_pct:
            reason = f"opening gap {gap:+.2f}% exceeds {max_gap_pct}% guard"
        if reason:
            po.status, po.note = "CANCELLED", reason
            out.append({"symbol": po.symbol, "status": "CANCELLED", "reason": reason})
            continue
        o = buy(s, decision_id=po.decision_id, symbol=po.symbol, sector=po.sector, size_pct=po.size_pct,
                stop_pct=po.stop_pct, target_pct=po.target_pct, holding_days=po.holding_days, quote=q)
        if o:
            po.status, po.order_id, po.note = "FILLED", o.id, f"filled at open, gap {gap:+.2f}%"
            held.add(po.symbol)
            out.append({"symbol": po.symbol, "status": "FILLED", "qty": o.qty, "price": o.fill_price})
        else:
            po.status, po.note = "CANCELLED", "quantity rounds to 0 or insufficient cash"
            out.append({"symbol": po.symbol, "status": "CANCELLED", "reason": po.note})
    return out


def snapshot(s: Session, ts: datetime | None = None) -> PortfolioSnapshot:
    sm = summary(s)
    snap = PortfolioSnapshot(cash=sm["cash"], equity=sm["equity"], realized_pnl=sm["realized_pnl"],
                             unrealized_pnl=sm["unrealized_pnl"])
    if ts is not None:
        snap.ts = ts.astimezone(timezone.utc).replace(tzinfo=None)
    s.add(snap)
    return snap


def flatten(s: Session, adapter) -> list[dict]:
    pos = open_positions(s)
    out = []
    try:
        quotes = adapter.ltp([p.symbol for p in pos]) if pos else {}
    except Exception:
        quotes = {}
    for p in pos:
        q = quotes.get(p.symbol)
        if not q:
            out.append({"symbol": p.symbol, "status": "DATA_UNAVAILABLE"})
            continue
        sell(s, p, q.last_price, "FLATTEN")
        out.append({"symbol": p.symbol, "status": "CLOSED", "price": q.last_price})
    return out


def reset(s: Session) -> None:
    """Demo reset: wipe positions/orders/snapshots and restore starting capital."""
    from sqlalchemy import delete
    s.execute(delete(Position))
    s.execute(delete(Order))
    s.execute(delete(PendingOrder))
    s.execute(delete(PortfolioSnapshot))
    set_state(s, "cash", str(get_settings().starting_capital))
    set_state(s, "realized_pnl", "0")
    set_kill_switch(s, False)
    s.flush()
    snapshot(s)
