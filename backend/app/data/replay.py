"""ReplayAdapter serves recorded scenario snapshots; RecordingAdapter wraps any adapter and records them.

Scenario JSON: {id, title, expected, recorded_at, recorded_from, clock, event, responses{...}, llm{agent: output}}
"""
from __future__ import annotations

import json
from datetime import datetime

import pandas as pd

from app.data.base import (DataUnavailable, MarketContext, NewsItem, Quote, Session, candles_to_records,
                           records_to_candles, weekday_session)
from app.settings import SCENARIOS_DIR


def list_scenarios() -> list[dict]:
    out = []
    for p in sorted(SCENARIOS_DIR.glob("*.json")):
        s = json.loads(p.read_text(encoding="utf-8"))
        out.append({"id": s["id"], "title": s.get("title", s["id"]), "expected": s.get("expected"),
                    "recorded_from": s.get("recorded_from", "mock"),
                    "symbol": s["event"].get("symbol"), "headline": s["event"]["headline"],
                    "clock": s["clock"]})
    return out


def load_scenario(scenario_id: str) -> dict:
    p = SCENARIOS_DIR / f"{scenario_id}.json"
    if not p.exists():
        raise FileNotFoundError(f"scenario {scenario_id} not found")
    return json.loads(p.read_text(encoding="utf-8"))


class ReplayAdapter:
    mode = "replay"

    def __init__(self, scenario: dict):
        self.scenario = scenario
        self.r = scenario["responses"]

    def now(self) -> datetime:
        return datetime.fromisoformat(self.scenario["clock"])

    def session(self) -> Session:
        rec = self.r.get("session")
        return Session(**rec) if rec else weekday_session(self.now())

    def _need(self, key: str):
        if key not in self.r:
            raise DataUnavailable(f"replay scenario has no recorded '{key}'")
        return self.r[key]

    def ltp(self, symbols: list[str]) -> dict[str, Quote]:
        rec = self._need("ltp")
        return {s: Quote(**rec[s]) for s in symbols if s in rec}

    def daily_candles(self, symbol: str, days: int = 365) -> pd.DataFrame:
        return records_to_candles(self._need(f"daily:{symbol}")).tail(days).reset_index(drop=True)

    def intraday_candles(self, symbol: str) -> pd.DataFrame:
        return records_to_candles(self._need(f"intraday:{symbol}"))

    def news(self, symbols: list[str]) -> list[NewsItem]:
        return [NewsItem(**x) for x in self.r.get("news", []) if x.get("symbol") in symbols]

    def filings(self) -> list[NewsItem]:
        return [NewsItem(**x) for x in self.r.get("filings", [])]

    def key_ratios(self, symbol: str) -> dict:
        return self._need(f"key_ratios:{symbol}")

    def market_context(self) -> MarketContext:
        return MarketContext(**self._need("market_context"))

    def llm_output(self, agent: str) -> dict | None:
        return (self.scenario.get("llm") or {}).get(agent)


class RecordingAdapter:
    """Pass-through wrapper that records every response so a run can be saved as a replay scenario."""

    def __init__(self, inner):
        self.inner = inner
        self.mode = inner.mode
        self.responses: dict = {"ltp": {}}
        self.clock: datetime | None = None

    def now(self) -> datetime:
        # Pass-through; the last clock reading (taken by the rulebook) becomes the scenario clock
        self.clock = self.inner.now()
        return self.clock

    def session(self):
        s = self.inner.session()
        self.responses["session"] = s.model_dump(mode="json")
        return s

    def ltp(self, symbols):
        q = self.inner.ltp(symbols)
        for s, v in q.items():
            self.responses["ltp"][s] = v.model_dump(mode="json")
        return q

    def daily_candles(self, symbol, days=365):
        df = self.inner.daily_candles(symbol, days)
        self.responses[f"daily:{symbol}"] = candles_to_records(df)
        return df

    def intraday_candles(self, symbol):
        df = self.inner.intraday_candles(symbol)
        self.responses[f"intraday:{symbol}"] = candles_to_records(df)
        return df

    def news(self, symbols):
        items = self.inner.news(symbols)
        self.responses.setdefault("news", []).extend(i.model_dump(mode="json") for i in items)
        return items

    def filings(self):
        items = self.inner.filings()
        self.responses["filings"] = [i.model_dump(mode="json") for i in items]
        return items

    def key_ratios(self, symbol):
        d = self.inner.key_ratios(symbol)
        self.responses[f"key_ratios:{symbol}"] = d
        return d

    def market_context(self):
        mc = self.inner.market_context()
        self.responses["market_context"] = mc.model_dump(mode="json")
        return mc
