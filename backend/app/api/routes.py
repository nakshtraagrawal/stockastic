"""FastAPI routes (CLAUDE.md §12), prefix /api."""
from __future__ import annotations

import asyncio
import json
from datetime import timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import func, select

from app.agents.explain import explain as explain_agent
from app.data.factory import data_mode, get_adapter
from app.data.replay import list_scenarios
from app.db.models import (AgentRun, Decision, Event, Order, PendingOrder, PortfolioSnapshot, Position, Snapshot,
                           WhatIf, utcnow)
from app.db.session import session_scope
from app.engine import broker, ingest, pipeline, rulebook, stream
from app.settings import get_settings

router = APIRouter(prefix="/api")


def iso(dt):
    return dt.replace(tzinfo=timezone.utc).isoformat() if dt else None


def jl(s):
    return json.loads(s) if s else None


@router.get("/health")
def health():
    from datetime import datetime
    from app.agents.llm import model_for
    from app.scheduler import market_open
    a = get_adapter()
    clock = a.now()
    real = datetime.now(timezone.utc)
    from app.data.mock import SIM
    return {"status": "ok", "data_mode": data_mode(), "llm_provider": get_settings().llm_provider,
            "sim_day": SIM["day"] if data_mode() == "mock" else 0,
            "models": {"fast": model_for("fast")[1], "strong": model_for("strong")[1]},
            "clock": {"market_time": clock.isoformat(), "real_time": real.isoformat(),
                      "simulated": abs((clock - real).total_seconds()) > 120, "market_open": market_open(a),
                      "next_open": _next_open(a)}}


def _next_open(a):
    try:
        s = a.session()
        return s.next_open.isoformat() if s.next_open and not s.market_open else None
    except Exception:
        return None


@router.get("/market/watchlist")
def watchlist():
    from app.data import cache, instruments
    a = get_adapter()

    def build():
        try:
            quotes = a.ltp(instruments.symbols())
        except Exception:
            quotes = {}
        try:
            mc = a.market_context().model_dump(mode="json")
        except Exception:
            mc = None
        rows = []
        for st in instruments.stocks():
            q = quotes.get(st["symbol"])
            rows.append({"symbol": st["symbol"], "name": st.get("display_name", st["name"]), "sector": st["sector"],
                         "ltp": q.last_price if q else None, "prev_close": q.prev_close if q else None,
                         "change_pct": round(q.pct_change, 2) if q and q.pct_change is not None else None})
        return {"stocks": rows, "market": mc}
    return cache.cached("api:watchlist", 5, build)


@router.get("/market/candles/{symbol}")
def candles(symbol: str, days: int = 180):
    from app.data import instruments
    if symbol not in instruments.symbols():
        raise HTTPException(404, "unknown symbol")
    a = get_adapter()
    try:
        d = a.daily_candles(symbol, days)
    except Exception as exc:
        raise HTTPException(503, f"DATA_UNAVAILABLE: {exc}")
    bars = [{"time": r.timestamp.tz_convert("Asia/Kolkata").strftime("%Y-%m-%d"), "open": r.open, "high": r.high, "low": r.low,
             "close": r.close, "volume": r.volume} for r in d.itertuples()]
    try:  # today's bar from intraday + LTP
        i = a.intraday_candles(symbol)
        q = a.ltp([symbol]).get(symbol)
        if len(i) and q:
            day = i["timestamp"].iloc[-1].tz_convert("Asia/Kolkata").strftime("%Y-%m-%d")  # the intraday session's date
            if not bars or bars[-1]["time"] < day:
                bars.append({"time": day, "open": float(i["open"].iloc[0]), "high": max(float(i["high"].max()), q.last_price),
                             "low": min(float(i["low"].min()), q.last_price), "close": q.last_price,
                             "volume": float(i["volume"].sum())})
    except Exception:
        pass
    return bars


@router.get("/events")
def events(limit: int = 60, symbol: str | None = None):
    with session_scope() as s:
        q = select(Event).where(~Event.hash.like("replay:%"))
        if symbol:
            q = q.where(Event.symbol == symbol)
        rows = s.scalars(q.order_by(Event.published_at.desc()).limit(limit)).all()
        return [{"id": e.id, "source": e.source, "symbol": e.symbol, "headline": e.headline, "body": e.body,
                 "url": e.url, "published_at": iso(e.published_at), "status": e.status} for e in rows]


@router.post("/events/refresh")
def refresh_events():
    with session_scope() as s:
        return ingest.ingest(s)


class RunReq(BaseModel):
    event_id: int | None = None
    scenario_id: str | None = None


@router.post("/pipeline/run")
def run(req: RunReq):
    if req.event_id is None:
        raise HTTPException(400, "event_id required")
    try:
        return {"decision_id": pipeline.start_run(event_id=req.event_id)}
    except pipeline.RunCapExceeded as exc:
        raise HTTPException(429, str(exc))
    except KeyError as exc:
        raise HTTPException(404, str(exc))
    except RuntimeError as exc:
        raise HTTPException(503, str(exc))


@router.post("/replay/run")
def replay_run(req: RunReq):
    if not req.scenario_id:
        raise HTTPException(400, "scenario_id required")
    try:
        return {"decision_id": pipeline.start_run(scenario_id=req.scenario_id)}
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc))


@router.get("/replay/scenarios")
def scenarios():
    """Scenarios recorded from the same kind of data as the active mode (mock-recorded prices must never be
    marked against live prices, and vice versa). DATA_MODE=replay shows everything."""
    mode = data_mode()
    rows = list_scenarios()
    return rows if mode == "replay" else [r for r in rows if r.get("recorded_from") == mode]


@router.get("/usage")
def get_usage():
    """Upstox calls and LLM tokens vs provider limits, plus per-pipeline-run cost estimates."""
    from app.data import usage
    u = usage.summary()
    with session_scope() as s:
        rows = s.execute(select(AgentRun.model, func.count(AgentRun.id), func.avg(AgentRun.tokens_in),
                                func.avg(AgentRun.tokens_out))
                         .where(AgentRun.provider.not_in(["replay-cache", "?"])).group_by(AgentRun.model)).all()
        today = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        runs_today = s.scalar(select(func.count(Decision.id)).where(Decision.created_at >= today,
                                                                     Decision.mode != "replay"))
    u["per_model_avg_tokens"] = {m: {"runs": n, "avg_in": round(i or 0), "avg_out": round(o or 0)} for m, n, i, o in rows}
    u["pipeline_runs_today"] = runs_today
    u["max_pipeline_runs_per_day"] = get_settings().max_pipeline_runs_per_day
    u["estimates"] = {"upstox_calls_per_run": "8-10 (first run per stock, 3-5 when cached)",
                      "llm_calls_per_run": 4, "llm_tokens_per_run": "7,000-9,000 tokens: News and Context on the fast "
                      "model, Decision and Critic on the strong model"}
    return u


@router.get("/pipeline/stream/{decision_id}")
async def stream_run(decision_id: int):
    async def gen():
        sent = 0
        idle = 0
        while True:
            run = stream.get(decision_id)
            if run is None:  # finished before this process started / after restart: replay saved stages
                with session_scope() as s:
                    d = s.get(Decision, decision_id)
                    msgs = jl(d.stages_json) if d and d.stages_json else []
                for m in msgs:
                    yield f"event: {m['stage']}\ndata: {json.dumps(m)}\n\n"
                if not msgs:
                    yield f"event: error\ndata: {json.dumps({'stage': 'error', 'data': {'reason': 'unknown run'}})}\n\n"
                return
            msgs = run["messages"]
            while sent < len(msgs):
                m = msgs[sent]
                sent += 1
                yield f"event: {m['stage']}\ndata: {json.dumps(m, default=str)}\n\n"
            if run["done"]:
                return
            idle += 1
            if idle % 50 == 0:
                yield ": keep-alive\n\n"
            await asyncio.sleep(0.1)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def _decision_row(d: Decision, ev: Event | None) -> dict:
    p = jl(d.proposed_json) or {}
    return {"id": d.id, "symbol": d.symbol, "final": d.final, "approved_size_pct": d.approved_size_pct,
            "proposed_action": p.get("action"), "proposed_size_pct": p.get("size_pct_of_equity"),
            "confidence": p.get("confidence"), "mode": d.mode, "scenario_id": d.scenario_id, "reason": d.reason,
            "headline": ev.headline if ev else None, "created_at": iso(d.created_at),
            "total_latency_ms": d.total_latency_ms}


def _outcomes(s, decisions: list[Decision]) -> dict[int, dict]:
    """Mark-to-market of each BUY proposal since entry: what the chosen size and the AI's original size
    would be worth now. Missing prices => no outcome (never fabricated)."""
    wi = {}
    for w in s.scalars(select(WhatIf).where(WhatIf.decision_id.in_([d.id for d in decisions]))):
        wi.setdefault(w.decision_id, {})[w.branch] = w
    syms = sorted({d.symbol for d in decisions if d.id in wi and d.symbol})
    try:
        quotes = get_adapter().ltp(syms) if syms else {}
    except Exception:
        quotes = {}
    cap = get_settings().starting_capital
    out = {}
    for d in decisions:
        b = wi.get(d.id)
        if not b or "chosen" not in b or not b["chosen"].entry_price or d.symbol not in quotes:
            continue
        entry, now = b["chosen"].entry_price, quotes[d.symbol].last_price
        ret = now / entry - 1
        chosen = b["chosen"].size_pct
        proposed = b["as_proposed"].size_pct if "as_proposed" in b else chosen
        pos = s.scalar(select(Position).where(Position.decision_id == d.id))
        actual = None
        if pos:  # the real paper position (net of costs once closed)
            actual = {"status": "closed" if pos.closed_at else "open", "exit_reason": pos.exit_reason,
                      "pnl": round(pos.realized_pnl if pos.closed_at else pos.qty * (now - pos.avg_price), 2)}
        out[d.id] = {"position": actual, "entry_price": entry, "price_now": now, "return_pct": round(ret * 100, 3),
                     "chosen_size_pct": chosen, "proposed_size_pct": proposed,
                     "chosen_pnl": round(cap * chosen / 100 * ret, 2),
                     "proposed_pnl": round(cap * proposed / 100 * ret, 2),
                     "rulebook_effect": round(cap * (chosen - proposed) / 100 * ret, 2)}
    return out


@router.get("/decisions")
def decisions(limit: int = 100):
    with session_scope() as s:
        rows = s.scalars(select(Decision).order_by(Decision.id.desc()).limit(limit)).all()
        outc = _outcomes(s, list(rows))
        out = []
        for d in rows:
            row = _decision_row(d, s.get(Event, d.event_id) if d.event_id else None)
            wi = s.scalars(select(WhatIf).where(WhatIf.decision_id == d.id)).all()
            row["whatif"] = {w.branch: {"status": w.status, "pnl_1d": w.pnl_1d} for w in wi}
            row["outcome"] = outc.get(d.id)
            out.append(row)
        return out


def story(s, did: int) -> dict:
    d = s.get(Decision, did)
    if not d:
        raise HTTPException(404, "decision not found")
    ev = s.get(Event, d.event_id) if d.event_id else None
    runs = s.scalars(select(AgentRun).where(AgentRun.decision_id == did).order_by(AgentRun.id)).all()
    snaps = {x.kind: jl(x.payload_json) for x in
             s.scalars(select(Snapshot).where(Snapshot.decision_id == did, Snapshot.kind != "replay_bundle"))}
    orders = s.scalars(select(Order).where(Order.decision_id == did)).all()
    wi = s.scalars(select(WhatIf).where(WhatIf.decision_id == did)).all()
    return {
        **_decision_row(d, ev),
        "event": {"id": ev.id, "source": ev.source, "symbol": ev.symbol, "headline": ev.headline, "body": ev.body,
                  "url": ev.url, "published_at": iso(ev.published_at)} if ev else None,
        "proposed": jl(d.proposed_json), "rulebook": jl(d.rule_checks_json), "ruleset_version": d.ruleset_version,
        "agents": [{"agent": r.agent, "provider": r.provider, "model": r.model, "prompt_version": r.prompt_version,
                    "output": jl(r.output_json), "latency_ms": r.latency_ms, "tokens_in": r.tokens_in,
                    "tokens_out": r.tokens_out, "error": r.error} for r in runs],
        "evidence": snaps,
        "orders": [{"side": o.side, "symbol": o.symbol, "qty": o.qty, "fill_price": o.fill_price, "costs": o.costs,
                    "filled_at": iso(o.filled_at)} for o in orders],
        "whatif": [{"branch": w.branch, "entry_price": w.entry_price, "size_pct": w.size_pct, "mark_1d": w.mark_1d,
                    "pnl_1d": w.pnl_1d, "status": w.status,
                    "pnl_1d_inr": round(get_settings().starting_capital * w.pnl_1d / 100, 2) if w.pnl_1d is not None else None}
                   for w in wi],
        "stages": jl(d.stages_json), "explanation": d.explanation,
        "outcome": _outcomes(s, [d]).get(did),
    }


@router.get("/decisions/{did}")
def decision(did: int):
    with session_scope() as s:
        return story(s, did)


@router.post("/decisions/{did}/explain")
def explain(did: int):
    with session_scope() as s:
        st = story(s, did)
        if st["explanation"]:
            return {"explanation": st["explanation"]}
    agents = {a["agent"]: a["output"] for a in st["agents"]}
    checks = (st["rulebook"] or {}).get("checks", [])
    compact = {"event": (st["event"] or {}).get("headline"), "final": st["final"], "reason": st["reason"],
               "approved_size_pct": st["approved_size_pct"], "proposed": st["proposed"], "agents": agents,
               "risk_critic_ran": "critic" in agents,
               "rulebook_ran": bool(checks),
               "rules_not_passed": [c for c in checks if c["result"] != "PASS"],
               "rules_passed_count": sum(c["result"] == "PASS" for c in checks)}
    try:
        r = explain_agent(compact)
    except Exception as exc:
        raise HTTPException(503, f"Explain unavailable: {exc}")
    with session_scope() as s:
        s.get(Decision, did).explanation = r.output.explanation
    return {"explanation": r.output.explanation}


@router.get("/portfolio")
def portfolio():
    with session_scope() as s:
        try:
            broker.refresh_marks(s, get_adapter())
        except Exception:
            pass
        sm = broker.summary(s)
        closed = s.scalars(select(Position).where(Position.closed_at.is_not(None))
                           .order_by(Position.closed_at.desc()).limit(50)).all()
        sm["closed_positions"] = [{"symbol": p.symbol, "qty": p.qty, "avg_price": p.avg_price,
                                   "exit_price": p.exit_price, "exit_reason": p.exit_reason,
                                   "realized_pnl": p.realized_pnl, "closed_at": iso(p.closed_at)} for p in closed]
        from app.db.models import PendingOrder
        pend = s.scalars(select(PendingOrder).order_by(PendingOrder.id.desc()).limit(30)).all()
        sm["pending_orders"] = [{"id": p.id, "decision_id": p.decision_id, "symbol": p.symbol, "size_pct": p.size_pct,
                                 "ref_price": p.ref_price, "stop_pct": p.stop_pct, "target_pct": p.target_pct,
                                 "execute_after": iso(p.execute_after), "created_at": iso(p.created_at),
                                 "status": p.status, "note": p.note} for p in pend]
        orders = s.scalars(select(Order).order_by(Order.id.desc()).limit(50)).all()
        sm["orders"] = [{"id": o.id, "decision_id": o.decision_id, "side": o.side, "symbol": o.symbol, "qty": o.qty,
                         "fill_price": o.fill_price, "costs": o.costs, "filled_at": iso(o.filled_at)} for o in orders]
        return sm


@router.get("/portfolio/equity-curve")
def equity_curve():
    with session_scope() as s:
        rows = s.scalars(select(PortfolioSnapshot).order_by(PortfolioSnapshot.ts)).all()
        pts = [{"ts": iso(r.ts), "equity": r.equity, "cash": r.cash} for r in rows]
        sm = broker.summary(s)
        now = get_adapter().now().astimezone(timezone.utc).replace(tzinfo=None)  # market clock
        pts.append({"ts": iso(now), "equity": sm["equity"], "cash": sm["cash"]})
        return sorted(pts, key=lambda p: p["ts"])


@router.get("/rulebook")
def get_rulebook():
    cfg = rulebook.load_config()
    return {"ruleset_version": cfg["ruleset_version"], "config": cfg, "rules": rulebook.describe()}


@router.get("/stats")
def stats():
    with session_scope() as s:
        counts = dict(s.execute(select(Decision.final, func.count(Decision.id)).group_by(Decision.final)).all())
        avg_ms = s.scalar(select(func.avg(Decision.total_latency_ms)).where(Decision.total_latency_ms.is_not(None)))
        sm = broker.summary(s)
        return {"decisions": sum(counts.values()), "by_final": counts, "avg_latency_ms": int(avg_ms or 0),
                "equity": sm["equity"], "open_positions": len(sm["positions"]),
                "return_pct": round((sm["equity"] / sm["starting_capital"] - 1) * 100, 3)}


@router.post("/admin/kill-switch")
def kill(on: bool = True):
    with session_scope() as s:
        broker.set_kill_switch(s, on)
    return {"kill_switch": on}


@router.post("/admin/flatten")
def flatten():
    with session_scope() as s:
        return {"closed": broker.flatten(s, get_adapter())}


@router.post("/admin/reset")
def reset(journal: bool = False):
    """Reset the paper account (and simulator). journal=true also deletes every recorded analysis."""
    from sqlalchemy import delete, update
    from app.data import cache
    from app.data.mock import SIM
    from app.db.session import set_state
    SIM["day"] = 0
    cache.clear()
    with session_scope() as s:
        set_state(s, "sim_day", "0")
        broker.reset(s)
        if journal:
            for model in (WhatIf, AgentRun, Snapshot, Order, Decision):
                s.execute(delete(model))
            s.execute(update(Event).values(status="new"))
    return {"ok": True, "journal_cleared": journal}


@router.post("/admin/mode")
def switch_mode(mode: str):
    """Switch data mode at runtime: live (Upstox) | mock (simulation). Each mode has its own database."""
    from app.runtime import activate
    if mode not in ("live", "mock"):
        raise HTTPException(400, "mode must be live or mock")
    try:
        return {"data_mode": activate(mode)}
    except Exception as exc:
        raise HTTPException(400, f"Cannot switch to {mode}: {exc}")


@router.post("/sim/advance")
def sim_advance(days: int = 1):
    """Mock mode only: move the simulated market forward trading day by trading day.
    Each day: stop/target/time exits are checked, what-ifs marked, equity snapshotted."""
    from app.data import cache
    from app.data.mock import SIM
    from app.db.session import set_state
    from app.engine import whatif
    if data_mode() != "mock":
        raise HTTPException(400, "The market simulator only runs in mock mode")
    days = max(1, min(days, 20))
    a = get_adapter()
    log = []
    with session_scope() as s:
        for _ in range(days):
            SIM["day"] += 1
            cache.clear()
            exits = broker.check_exits(s, a)
            broker.refresh_marks(s, a)
            marked = whatif.mark_pending(s, a)
            broker.snapshot(s, ts=a.now())
            sm = broker.summary(s)
            log.append({"day": SIM["day"], "date": a.now().isoformat(), "equity": sm["equity"],
                        "exits": exits, "whatif_marked": marked})
        set_state(s, "sim_day", str(SIM["day"]))
    return {"sim_day": SIM["day"], "days": log}
