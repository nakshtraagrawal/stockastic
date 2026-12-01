"""Domain types + the MarketData interface every adapter implements (CLAUDE.md §5)."""
from __future__ import annotations

from datetime import datetime
from typing import Protocol

import pandas as pd
from pydantic import BaseModel


class DataUnavailable(Exception):
    """Raised when an adapter cannot provide real data. Never fabricate instead."""


class Quote(BaseModel):
    symbol: str
    last_price: float
    prev_close: float | None = None
    volume: float | None = None
    as_of: datetime  # UTC

    @property
    def pct_change(self) -> float | None:
        if not self.prev_close:
            return None
        return (self.last_price / self.prev_close - 1) * 100


class NewsItem(BaseModel):
    source: str  # nse_filing | upstox_news | mock_news | et_rss
    symbol: str | None
    headline: str
    body: str = ""
    url: str = ""
    published_at: datetime  # UTC


class MarketContext(BaseModel):
    fii_net_cr: float | None  # ₹ crore, latest day
    dii_net_cr: float | None
    india_vix: float | None
    nifty_pct_change: float | None
    as_of: datetime


class Session(BaseModel):
    """Exchange session state at the adapter's clock (holidays and special sessions included in live mode)."""
    market_open: bool
    last_close: datetime | None  # end of the most recent completed session (UTC)
    next_open: datetime | None   # start of the next session (UTC); == current session start when open
    source: str = "calendar"     # upstox_timings | weekday_calendar | scenario


CANDLE_COLUMNS = ["timestamp", "open", "high", "low", "close", "volume"]


def weekday_session(now: datetime) -> Session:
    """Plain Mon-Fri 09:15-15:30 IST calendar (no holidays). Used by mock/replay and as a live fallback."""
    from datetime import time as dtime, timedelta
    from zoneinfo import ZoneInfo
    ist = ZoneInfo("Asia/Kolkata")
    t = now.astimezone(ist)

    def at(d, h, m):
        return datetime.combine(d, dtime(h, m), ist)

    is_open = t.weekday() < 5 and dtime(9, 15) <= t.time() < dtime(15, 30)
    d = t.date()
    if t.weekday() < 5 and t.time() >= dtime(15, 30):
        last = at(d, 15, 30)
    else:
        p = d - timedelta(days=1)
        while p.weekday() >= 5:
            p -= timedelta(days=1)
        last = at(p, 15, 30)
    if is_open:
        nxt = at(d, 9, 15)
    else:
        n = d if (t.weekday() < 5 and t.time() < dtime(9, 15)) else d + timedelta(days=1)
        while n.weekday() >= 5:
            n += timedelta(days=1)
        nxt = at(n, 9, 15)
    return Session(market_open=is_open, last_close=last.astimezone(now.tzinfo or ist),
                   next_open=nxt.astimezone(now.tzinfo or ist), source="weekday_calendar")


class MarketData(Protocol):
    mode: str

    def now(self) -> datetime: ...  # market clock (UTC); replay => scenario clock
    def session(self) -> Session: ...  # open/closed, last close, next open at the market clock
    def ltp(self, symbols: list[str]) -> dict[str, Quote]: ...
    def daily_candles(self, symbol: str, days: int = 365) -> pd.DataFrame: ...
    def intraday_candles(self, symbol: str) -> pd.DataFrame: ...
    def news(self, symbols: list[str]) -> list[NewsItem]: ...
    def filings(self) -> list[NewsItem]: ...
    def key_ratios(self, symbol: str) -> dict: ...
    def market_context(self) -> MarketContext: ...


def candles_to_records(df: pd.DataFrame) -> list[list]:
    return [[r.timestamp.isoformat(), r.open, r.high, r.low, r.close, r.volume] for r in df.itertuples()]


def records_to_candles(rows: list[list]) -> pd.DataFrame:
    df = pd.DataFrame([r[:6] for r in rows], columns=CANDLE_COLUMNS)
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    return df.sort_values("timestamp").reset_index(drop=True)
