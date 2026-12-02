"""Pipeline orchestration: event -> data -> agents -> rulebook -> paper broker -> Decision Story.

Fail closed: any exception, invalid agent output or missing data => NO_TRADE with a recorded reason.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from app.agents import context as context_agent
from app.agents import critic as critic_agent
from app.agents import decision as decision_agent
from app.agents import news as news_agent
from app.agents.runner import AgentOutputInvalid, AgentResult
from app.data import instruments
from app.data.base import DataUnavailable
from app.data.factory import adapter_for_event, adapter_for_scenario, source_label_hint
from app.data.nse_rss import item_hash
from app.data.base import NewsItem
from app.data.replay import RecordingAdapter, load_scenario
from app.db.models import AgentRun, Decision, Event, Position, Snapshot, utcnow
from app.db.session import session_scope
from app.engine import broker, chart as chart_engine, rulebook, stream, whatif
from app.settings import get_settings

log = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")


class RunCapExceeded(Exception):
    pass


def _dump(x) -> str:
    return json.dumps(x, default=str)


def _event_dict(ev: Event) -> dict:
    return {"id": ev.id, "source": ev.source, "symbol": ev.symbol, "headline": ev.headline, "body": ev.body,
            "url": ev.url, "published_at": ev.published_at.replace(tzinfo=timezone.utc).isoformat()}


def start_run(event_id: int | None = None, scenario_id: str | None = None, background: bool = True) -> int:
    with session_scope() as s:
        if scenario_id:
            sc = load_scenario(scenario_id)
            adapter = adapter_for_scenario(scenario_id)
            e = sc["event"]
            item = NewsItem(source=e["source"], symbol=e.get("symbol"), headline=e["headline"], body=e.get("body", ""),
                            url=e.get("url", ""), published_at=datetime.fromisoformat(e["published_at"]))
            h = "replay:" + item_hash(item)
            ev = s.scalar(select(Event).where(Event.hash == h))
            if not ev:
                ev = Event(source=e["source"], symbol=e.get("symbol"), headline=e["headline"], body=e.get("body", ""),
                           url=e.get("url", ""), published_at=item.published_at.replace(tzinfo=None), hash=h)
                s.add(ev)
                s.flush()
        else:
            ev = s.get(Event, event_id)
            if not ev:
                raise KeyError(f"event {event_id} not found")
            adapter = adapter_for_event(ev.source, ev.url)
            today = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
            n = s.scalar(select(func.count(Decision.id)).where(Decision.created_at >= today,
                                                               Decision.mode != "replay"))
            if n >= get_settings().max_pipeline_runs_per_day:
                raise RunCapExceeded(f"MAX_PIPELINE_RUNS_PER_DAY={get_settings().max_pipeline_runs_per_day} reached")
        d = Decision(event_id=ev.id, symbol=ev.symbol, mode=adapter.mode, scenario_id=scenario_id)
        s.add(d)
        s.flush()
        did, event = d.id, _event_dict(ev)
        event["source_hint"] = source_label_hint(ev.source, ev.url)
    stream.open_run(did)
    if background:
        threading.Thread(target=run_pipeline, args=(did, event, adapter), daemon=True).start()
    else:
        run_pipeline(did, event, adapter)
    return did


def _save_agent(did: int, r: AgentResult) -> None:
    with session_scope() as s:
        s.add(AgentRun(decision_id=did, agent=r.agent, provider=r.provider or "?", model=r.model or "?",
                       prompt_version=r.prompt_version, input_json=_dump(r.input),
                       output_json=r.output.model_dump_json() if r.output else None, latency_ms=r.latency_ms,
                       tokens_in=r.tokens_in, tokens_out=r.tokens_out, error=r.error))


def _agent_msg(r: AgentResult) -> dict:
    return {**r.output.model_dump(), "_meta": {"provider": r.provider, "model": r.model,
                                               "latency_ms": r.latency_ms, "prompt_version": r.prompt_version}}


def _portfolio_view(symbol: str) -> dict:
    with session_scope() as s:
        sm = broker.summary(s)
    eq = sm["equity"] or 1
    return {
        "equity_inr": sm["equity"], "cash_pct": round(sm["cash"] / eq * 100, 2), "day_pnl_pct": sm["day_pnl_pct"],
        "open_positions": [{"symbol": p["symbol"], "sector": p["sector"],
                            "pct_of_equity": round(p["market_value"] / eq * 100, 2)} for p in sm["positions"]],
        "holds_symbol": any(p["symbol"] == symbol for p in sm["positions"]),
    }


def run_pipeline(did: int, event: dict, adapter) -> None:
    t0 = time.perf_counter()
    delay = get_settings().stage_delay_s
    rec = RecordingAdapter(adapter)
    cache_fn = getattr(adapter, "llm_output", None)
    cached = (lambda a: cache_fn(a)) if cache_fn else (lambda a: None)
    llm_outputs: dict[str, dict] = {}
    snaps: dict[str, object] = {}
    out = {"final": "NO_TRADE", "approved_size_pct": 0.0, "reason": None, "proposed": None,
           "rules": None}

    def stage(name: str, data: dict, status: str = "ok") -> None:
        stream.emit(did, name, data, status)
        time.sleep(delay)

    def agent(r: AgentResult, name: str) -> AgentResult:
        _save_agent(did, r)
        llm_outputs[name] = r.output.model_dump()
        stage(name, _agent_msg(r))
        return r

    try:
        symbol = event.get("symbol")
        if not symbol or symbol not in instruments.symbols():
            raise DataUnavailable("event is not linked to a universe symbol")
        company = instruments.info(symbol)
        sector = company["sector"]
        rec.now()  # record the clock even if the run never reaches the rulebook
        try:
            rec.session()
        except Exception:
            pass
        peers = instruments.peers(symbol)

        quotes = rec.ltp([symbol] + peers)
        q = quotes.get(symbol)
        if q is None:
            raise DataUnavailable(f"no live price for {symbol}")
        daily = rec.daily_candles(symbol, 365)
        try:
            intraday = rec.intraday_candles(symbol)
        except Exception:
            intraday = None
        try:
            headlines = [n.headline for n in rec.news([symbol]) if n.headline != event["headline"]]
        except Exception:
            headlines = []
        try:
            ratios = rec.key_ratios(symbol)
        except Exception:
            ratios = {}
        market = rec.market_context()
        snaps.update(quote=q.model_dump(mode="json"), key_ratios=ratios, market_context=market.model_dump(mode="json"))

        ev_payload = {k: event.get(k) for k in ("source", "source_hint", "headline", "body")}
        ev_payload["published_at_ist"] = datetime.fromisoformat(event["published_at"]).astimezone(IST).strftime(
            "%d-%b-%Y %H:%M IST")

        # 1. News Analyst
        nr = agent(news_agent.analyse(ev_payload, company, headlines, q.pct_change, cached=cached("news")), "news")

        # 2. Chart Engine (deterministic)
        facts = chart_engine.compute(daily, intraday, q)
        chart = facts.model_dump(mode="json")
        snaps["chart"] = chart
        stage("chart", chart)

        # 3. Context Analyst
        peer_moves = {p: (round(quotes[p].pct_change, 2) if p in quotes and quotes[p].pct_change is not None else None)
                      for p in peers}
        market_view = {"fii_net_cr": market.fii_net_cr, "dii_net_cr": market.dii_net_cr,
                       "india_vix": market.india_vix, "nifty_pct_change": market.nifty_pct_change}
        cr = agent(context_agent.analyse(company, ratios, market_view, peer_moves, cached=cached("context")), "context")

        # 4. Decision Agent
        cfg = rulebook.load_config()
        limits = {"max_position_pct": cfg["max_position_pct"], "stop_loss_range_pct": [cfg["stop_loss_min_pct"],
                  cfg["stop_loss_max_pct"]], "max_risk_per_trade_pct": cfg["max_risk_per_trade_pct"],
                  "min_confidence": cfg["min_confidence"], "max_sector_pct": cfg["max_sector_pct"]}
        pview = _portfolio_view(symbol)
        dr = decision_agent.decide(ev_payload, symbol, nr.output.model_dump(), chart, cr.output.model_dump(),
                                   pview, limits, cached=cached("decision"))
        dr.output.symbol = symbol  # the agent may only act on the event's symbol
        agent(dr, "decision")
        proposal = dr.output
        out["proposed"] = proposal.model_dump()

        if proposal.action == "NO_TRADE":
            stage("critic", {"skipped": True, "reason": "Decision Agent chose NO_TRADE"}, "skipped")
            stage("rulebook", {"final": "NO_TRADE", "checks": [], "approved_size_pct": 0,
                               "ruleset_version": cfg["ruleset_version"]}, "skipped")
            out["reason"] = "Decision Agent chose NO_TRADE"
            stage("order", {"status": "NONE", "reason": "No trade proposed"}, "skipped")
        else:
            # 5. Risk Critic
            kr = agent(critic_agent.critique(proposal.model_dump(), ev_payload, nr.output.model_dump(), chart,
                                             cr.output.model_dump(), pview, cached=cached("critic")), "critic")

            # 6. Rulebook (pure Python) on a fresh price
            q2 = rec.ltp([symbol]).get(symbol)
            now = rec.now()
            try:
                sess = rec.session()
                sstate = rulebook.SessionState(market_open=sess.market_open, next_open=sess.next_open)
            except Exception:
                sstate = None  # rulebook falls back to the plain trading window (fail closed at night)
            with session_scope() as s:
                pstate = broker.state_for_rules(s)
            result = rulebook.evaluate(
                rulebook.TradeProposal(action=proposal.action, symbol=symbol,
                                       size_pct_of_equity=proposal.size_pct_of_equity,
                                       stop_loss_pct=proposal.stop_loss_pct, confidence=proposal.confidence),
                rulebook.CriticInput(verdict=kr.output.verdict, suggested_size_pct=kr.output.suggested_size_pct,
                                     severity=kr.output.severity),
                pstate, sector, q2.as_of if q2 else None, now,
                event_published_at=datetime.fromisoformat(event["published_at"]), session=sstate)
            out.update(final=result.final, approved_size_pct=result.approved_size_pct, rules=result)
            stage("rulebook", result.model_dump(mode="json"))

            # 7. Paper order
            fails = [f"{c.id} {c.name}" for c in result.checks if c.result == "FAIL"]
            order_msg = {"status": "NONE", "reason": f"Blocked by {', '.join(fails)}" if fails else f"Rulebook {result.final}"}
            if result.final in ("APPROVE", "REDUCE") and q2 and result.execution == "amo" and proposal.action == "BUY":
                with session_scope() as s:
                    po = broker.queue_amo(s, decision_id=did, symbol=symbol, sector=sector,
                                          size_pct=result.approved_size_pct, stop_pct=proposal.stop_loss_pct,
                                          target_pct=proposal.target_pct, holding_days=proposal.holding_period_days,
                                          ref_price=q2.last_price, execute_after=result.execute_at)
                    order_msg = {"status": "QUEUED", "side": "BUY", "symbol": symbol, "ref_price": q2.last_price,
                                 "size_pct": result.approved_size_pct, "pending_id": po.id,
                                 "execute_at": result.execute_at.isoformat() if result.execute_at else None,
                                 "reason": "Market closed: after-market order fills at the next session open"}
                    whatif.create(s, did, q2.last_price, proposal.size_pct_of_equity, result.approved_size_pct)
            elif result.final in ("APPROVE", "REDUCE") and q2:
                with session_scope() as s:
                    if proposal.action == "BUY":
                        o = broker.buy(s, decision_id=did, symbol=symbol, sector=sector,
                                       size_pct=result.approved_size_pct, stop_pct=proposal.stop_loss_pct,
                                       target_pct=proposal.target_pct, holding_days=proposal.holding_period_days,
                                       quote=q2)
                    else:
                        p = s.scalar(select(Position).where(Position.symbol == symbol, Position.closed_at.is_(None)))
                        o = broker.sell(s, p, q2.last_price, "SIGNAL_SELL", did) if p else None
                    if o:
                        order_msg = {"status": "FILLED", "side": o.side, "symbol": o.symbol, "qty": o.qty,
                                     "fill_price": o.fill_price, "costs": o.costs, "ltp": q2.last_price,
                                     "notional": round(o.qty * o.fill_price, 2)}
                    else:
                        order_msg = {"status": "NOT_FILLED", "reason": "Quantity rounds to 0 or insufficient cash"}
                    whatif.create(s, did, q2.last_price, proposal.size_pct_of_equity,
                                  result.approved_size_pct if o else 0.0)
            elif proposal.action == "BUY":
                with session_scope() as s:
                    whatif.create(s, did, q2.last_price if q2 else None, proposal.size_pct_of_equity, 0.0)
            stage("order", order_msg, "ok" if order_msg["status"] in ("FILLED", "QUEUED") else "skipped")
    except AgentOutputInvalid as exc:
        if exc.result:
            _save_agent(did, exc.result)
        out.update(final="NO_TRADE", approved_size_pct=0.0, reason=f"AGENT_OUTPUT_INVALID: {exc}")
        stream.emit(did, "error", {"reason": out["reason"]}, "error")
    except DataUnavailable as exc:
        out.update(final="NO_TRADE", approved_size_pct=0.0, reason=f"DATA_UNAVAILABLE: {exc}")
        stream.emit(did, "error", {"reason": out["reason"]}, "error")
    except Exception as exc:  # fail closed
        log.exception("pipeline %s failed", did)
        out.update(final="NO_TRADE", approved_size_pct=0.0, reason=f"PIPELINE_ERROR: {type(exc).__name__}: {exc}")
        stream.emit(did, "error", {"reason": out["reason"]}, "error")

    total_ms = int((time.perf_counter() - t0) * 1000)
    with session_scope() as s:
        d = s.get(Decision, did)
        d.final = out["final"]
        d.approved_size_pct = out["approved_size_pct"]
        if not out["reason"] and out["rules"]:
            fails = [f"{c.id} {c.name}" for c in out["rules"].checks if c.result == "FAIL"]
            mods = [f"{c.id} {c.name}" for c in out["rules"].checks if c.result == "MODIFY"]
            out["reason"] = (f"Blocked by {', '.join(fails)}" if fails else
                             f"Size reduced by {', '.join(mods)}" if mods else "All rules passed")
        d.reason = out["reason"]
        d.proposed_json = _dump(out["proposed"]) if out["proposed"] else None
        if out["rules"]:
            d.ruleset_version = out["rules"].ruleset_version
            d.rule_checks_json = out["rules"].model_dump_json()
        d.total_latency_ms = total_ms
        for kind, payload in snaps.items():
            s.add(Snapshot(event_id=d.event_id, decision_id=did, kind=kind, payload_json=_dump(payload)))
        bundle = {"clock": rec.clock.isoformat() if rec.clock else None, "event": event,
                  "responses": rec.responses, "llm": llm_outputs}
        s.add(Snapshot(event_id=d.event_id, decision_id=did, kind="replay_bundle", payload_json=_dump(bundle)))
        ev = s.get(Event, d.event_id) if d.event_id else None
        if ev:
            ev.status = "processed"
        stream.emit(did, "done", {"decision_id": did, "final": out["final"], "approved_size_pct": out["approved_size_pct"],
                                  "reason": d.reason, "total_latency_ms": total_ms})
        d.stages_json = _dump(stream.get(did)["messages"])
