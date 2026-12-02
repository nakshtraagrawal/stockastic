"""RULEBOOK: pure deterministic Python. No LLM calls, no I/O besides reading its JSON config.

Each rule returns PASS | MODIFY | FAIL + a human-readable reason.
Any FAIL => REJECT. Else any MODIFY => REDUCE (applied). Else APPROVE.
"""
from __future__ import annotations

import json
from datetime import datetime, time
from functools import lru_cache
from zoneinfo import ZoneInfo

from pydantic import BaseModel

from app.settings import CONFIG_DIR

IST = ZoneInfo("Asia/Kolkata")

RULE_NAMES = {
    "R1": "Max position size", "R2": "Max sector exposure", "R3": "Min cash buffer",
    "R4": "Max open positions", "R5": "Stop-loss required", "R6": "Price freshness",
    "R7": "Min confidence", "R8": "Trading window", "R9": "Critic veto",
    "R10": "Daily loss kill switch", "R11": "Max risk per trade", "R12": "No duplicate position",
    "R13": "Event recency",
}


@lru_cache
def load_config() -> dict:
    return json.loads((CONFIG_DIR / "rulebook.v1.json").read_text(encoding="utf-8"))


class Holding(BaseModel):
    symbol: str
    sector: str
    market_value: float


class PortfolioState(BaseModel):
    equity: float
    cash: float
    positions: list[Holding] = []
    day_pnl_pct: float = 0.0
    kill_switch: bool = False


class TradeProposal(BaseModel):
    action: str  # BUY | SELL | NO_TRADE
    symbol: str
    size_pct_of_equity: float = 0.0
    stop_loss_pct: float | None = None
    confidence: float = 0.0


class CriticInput(BaseModel):
    verdict: str  # agree | reduce | reject
    suggested_size_pct: float | None = None
    severity: str = "low"


class Check(BaseModel):
    id: str
    name: str
    result: str  # PASS | MODIFY | FAIL
    reason: str


class RulebookResult(BaseModel):
    ruleset_version: str
    final: str  # APPROVE | REDUCE | REJECT
    approved_size_pct: float
    checks: list[Check]
    execution: str = "now"  # now | amo (after-market order: fills at the next session open)
    execute_at: datetime | None = None


class SessionState(BaseModel):
    market_open: bool
    next_open: datetime | None = None


def _fmt(x: float) -> str:
    return f"{x:.2f}%"


def in_entry_window(now: datetime, window: list[str]) -> bool:
    t = now.astimezone(IST)
    lo, hi = (time(*map(int, w.split(":"))) for w in window)
    return t.weekday() < 5 and lo <= t.time() <= hi


def evaluate(proposal: TradeProposal, critic: CriticInput | None, portfolio: PortfolioState, sector: str,
             price_as_of: datetime | None, now: datetime, cfg: dict | None = None,
             event_published_at: datetime | None = None, session: SessionState | None = None) -> RulebookResult:
    cfg = cfg or load_config()
    checks: dict[str, Check] = {}

    def put(rid: str, result: str, reason: str) -> None:
        checks[rid] = Check(id=rid, name=RULE_NAMES[rid], result=result, reason=reason)

    held = {h.symbol for h in portfolio.positions}
    # Exchange closed (night, weekend, holiday) + policy "queue": the entry becomes an after-market order.
    amo = (session is not None and not session.market_open and cfg.get("after_hours") == "queue_amo")
    nxt = f"{session.next_open.astimezone(IST):%a %d %b %H:%M} IST" if amo and session.next_open else "next session"

    # R6 applies to entries and exits alike
    if amo and price_as_of is not None:
        put("R6", "PASS", f"Market closed: price is re-checked at the fill ({nxt})")
    elif price_as_of is None:
        put("R6", "FAIL", "No price timestamp available (DATA_UNAVAILABLE)")
    else:
        age = (now - price_as_of).total_seconds()
        if age > cfg["max_price_age_s"]:
            put("R6", "FAIL", f"Last traded price quote is {age:.0f}s old (max {cfg['max_price_age_s']}s)")
        else:
            put("R6", "PASS", f"Last traded price quote is {max(age, 0):.0f}s old (max {cfg['max_price_age_s']}s)")

    max_h = cfg.get("max_event_age_h", 24)
    if event_published_at is None:
        put("R13", "FAIL" if proposal.action == "BUY" else "PASS", "Event publish time unknown")
    else:
        hours = (now - event_published_at).total_seconds() / 3600
        age_txt = f"{hours * 60:.0f} min" if hours < 1 else f"{hours:.1f} h"
        put("R13", "FAIL" if (hours > max_h and proposal.action == "BUY") else "PASS",
            f"News published {age_txt} ago (entries need news under {max_h} h)")

    if proposal.action == "SELL":
        if proposal.symbol in held:
            put("R12", "PASS", f"Holding {proposal.symbol}; exiting the long position")
        else:
            put("R12", "FAIL", f"No open position in {proposal.symbol} to exit (shorting not allowed)")
        for rid in RULE_NAMES:
            if rid not in checks:
                put(rid, "PASS", "Not applicable to exits")
        return _finish(cfg, checks, 100.0)

    size = float(proposal.size_pct_of_equity or 0)
    stop = proposal.stop_loss_pct

    # ---- hard gates ----
    n = len(portfolio.positions)
    put("R4", "FAIL" if n >= cfg["max_open_positions"] else "PASS",
        f"{n} open positions (max {cfg['max_open_positions']})")
    if stop is None or not (cfg["stop_loss_min_pct"] <= stop <= cfg["stop_loss_max_pct"]):
        put("R5", "FAIL", f"Stop-loss {stop if stop is not None else 'missing'}% outside "
                          f"{cfg['stop_loss_min_pct']}-{cfg['stop_loss_max_pct']}%")
    else:
        put("R5", "PASS", f"Stop-loss {stop}% within {cfg['stop_loss_min_pct']}-{cfg['stop_loss_max_pct']}%")
    put("R7", "PASS" if proposal.confidence >= cfg["min_confidence"] else "FAIL",
        f"Decision confidence {proposal.confidence:.0f} (min {cfg['min_confidence']})")
    win = cfg["entry_window_ist"]
    if amo:
        put("R8", "PASS", f"Market closed at {now.astimezone(IST):%a %H:%M} IST: queued as an after-market order "
                          f"for {nxt}")
    else:
        put("R8", "PASS" if in_entry_window(now, win) else "FAIL",
            f"Order time {now.astimezone(IST):%a %H:%M} IST; entries allowed Mon-Fri {win[0]}-{win[1]}")
    if portfolio.kill_switch:
        put("R10", "FAIL", "Kill switch is engaged: no new entries")
    elif portfolio.day_pnl_pct <= cfg["daily_loss_kill_pct"]:
        put("R10", "FAIL", f"Day P&L {portfolio.day_pnl_pct:.2f}% <= {cfg['daily_loss_kill_pct']}%")
    else:
        put("R10", "PASS", f"Day P&L {portfolio.day_pnl_pct:+.2f}% (kill at {cfg['daily_loss_kill_pct']}%)")
    put("R12", "FAIL" if proposal.symbol in held else "PASS",
        f"Already holding {proposal.symbol}" if proposal.symbol in held else f"No existing position in {proposal.symbol}")

    # ---- sizing rules, applied in order ----
    if size > cfg["max_position_pct"]:
        put("R1", "MODIFY", f"Size {_fmt(size)} clamped to max {_fmt(cfg['max_position_pct'])}")
        size = cfg["max_position_pct"]
    else:
        put("R1", "PASS", f"Size {_fmt(size)} within max {_fmt(cfg['max_position_pct'])}")

    if critic is None:
        put("R9", "FAIL", "Risk Critic output missing (fail closed)")
    elif critic.verdict == "reject" and critic.severity == "high":
        put("R9", "FAIL", "Risk Critic rejected with HIGH severity")
    elif critic.verdict in ("reject", "reduce"):
        target = critic.suggested_size_pct if critic.suggested_size_pct else size / 2
        if target < size:
            put("R9", "MODIFY", f"Critic {critic.verdict} ({critic.severity}): size {_fmt(size)} -> {_fmt(target)}")
            size = target
        else:
            put("R9", "PASS", f"Critic {critic.verdict}; suggested {_fmt(target)} is not below current size")
    else:
        put("R9", "PASS", f"Critic agrees (severity {critic.severity})")

    if stop and stop > 0:
        max_size = cfg["max_risk_per_trade_pct"] * 100 / stop
        risk = size * stop / 100
        if size > max_size:
            put("R11", "MODIFY", f"Risk {risk:.3f}% of equity > {cfg['max_risk_per_trade_pct']}%: "
                                 f"size {_fmt(size)} -> {_fmt(max_size)}")
            size = max_size
        else:
            put("R11", "PASS", f"Risk {risk:.3f}% of equity (max {cfg['max_risk_per_trade_pct']}%)")
    else:
        put("R11", "FAIL", "Cannot compute risk without a stop-loss")

    eq = portfolio.equity
    exposure = sum(h.market_value for h in portfolio.positions if h.sector == sector) / eq * 100 if eq else 100
    room = cfg["max_sector_pct"] - exposure
    if room < cfg["min_trade_pct"]:
        put("R2", "FAIL", f"{sector} exposure {_fmt(exposure)}; no room under {_fmt(cfg['max_sector_pct'])}")
    elif size > room:
        put("R2", "MODIFY", f"{sector} exposure {_fmt(exposure)}: size {_fmt(size)} -> {_fmt(room)}")
        size = room
    else:
        put("R2", "PASS", f"{sector} exposure {_fmt(exposure)} + {_fmt(size)} within {_fmt(cfg['max_sector_pct'])}")

    cash_pct = portfolio.cash / eq * 100 if eq else 0
    room = cash_pct - cfg["min_cash_pct"]
    if room < cfg["min_trade_pct"]:
        put("R3", "FAIL", f"Cash {_fmt(cash_pct)}; must keep {_fmt(cfg['min_cash_pct'])}")
    elif size > room:
        put("R3", "MODIFY", f"Cash {_fmt(cash_pct)}: size {_fmt(size)} -> {_fmt(room)} to keep "
                            f"{_fmt(cfg['min_cash_pct'])} buffer")
        size = room
    else:
        put("R3", "PASS", f"Cash after trade {_fmt(cash_pct - size)} (min {_fmt(cfg['min_cash_pct'])})")

    if size < cfg["min_trade_pct"] and all(c.result != "FAIL" for c in checks.values()):
        put("R1", "FAIL", f"Size {_fmt(size)} below minimum tradeable {_fmt(cfg['min_trade_pct'])}")
    res = _finish(cfg, checks, size)
    if amo and res.final != "REJECT":
        res.execution, res.execute_at = "amo", session.next_open
    return res


def _finish(cfg: dict, checks: dict[str, Check], size: float) -> RulebookResult:
    ordered = [checks[k] for k in sorted(checks, key=lambda k: int(k[1:]))]
    if any(c.result == "FAIL" for c in ordered):
        final, size = "REJECT", 0.0
    elif any(c.result == "MODIFY" for c in ordered):
        final = "REDUCE"
    else:
        final = "APPROVE"
    return RulebookResult(ruleset_version=cfg["ruleset_version"], final=final,
                          approved_size_pct=round(size, 4), checks=ordered)


def describe() -> list[dict]:
    cfg = load_config()
    params = {
        "R1": f"{cfg['max_position_pct']}% of equity", "R2": f"{cfg['max_sector_pct']}% per sector",
        "R3": f"{cfg['min_cash_pct']}% stays cash", "R4": f"{cfg['max_open_positions']} positions",
        "R5": f"{cfg['stop_loss_min_pct']}%-{cfg['stop_loss_max_pct']}%",
        "R6": f"price <= {cfg['max_price_age_s']}s old", "R7": f"confidence >= {cfg['min_confidence']}",
        "R8": f"entries {cfg['entry_window_ist'][0]}-{cfg['entry_window_ist'][1]} IST, Mon-Fri",
        "R9": "reject+high => FAIL; reduce => critic size", "R10": f"day P&L <= {cfg['daily_loss_kill_pct']}%",
        "R11": f"size x stop <= {cfg['max_risk_per_trade_pct']}% of equity", "R12": "no second BUY of a held symbol",
        "R13": f"news <= {cfg.get('max_event_age_h', 24)} h old",
    }
    outcome = {"R1": "MODIFY", "R2": "MODIFY / FAIL", "R3": "MODIFY / FAIL", "R4": "FAIL", "R5": "FAIL",
               "R6": "FAIL", "R7": "FAIL", "R8": "FAIL", "R9": "FAIL / MODIFY", "R10": "FAIL",
               "R11": "MODIFY", "R12": "FAIL", "R13": "FAIL"}
    return [{"id": k, "name": v, "param": params[k], "outcome": outcome[k]} for k, v in RULE_NAMES.items()]
