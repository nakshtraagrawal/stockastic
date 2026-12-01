"""Chart Engine: deterministic technical facts (no LLM). Indicators computed with pandas
(Wilder RSI/ATR, SMA, MACD 12/26/9) - same formulas as pandas-ta, without the dependency."""
from __future__ import annotations

from datetime import datetime, time
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from pydantic import BaseModel

from app.data.base import Quote

IST = ZoneInfo("Asia/Kolkata")


class ChartFacts(BaseModel):
    ltp: float
    pct_change_today: float | None
    rsi_14: float | None
    sma_20: float | None
    sma_50: float | None
    sma_200: float | None
    macd_signal: str  # bullish_cross | bearish_cross | none
    volume_ratio_vs_20d: float | None
    atr_14_pct: float | None
    trend: str  # uptrend | downtrend | sideways
    overbought: bool
    oversold: bool
    data_as_of: datetime


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    d = close.diff()
    gain = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    loss = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = gain / loss.replace(0, np.nan)
    out = 100 - 100 / (1 + rs)
    return out.where(loss != 0, 100.0)


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    prev = df["close"].shift(1)
    tr = pd.concat([df["high"] - df["low"], (df["high"] - prev).abs(), (df["low"] - prev).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def macd(close: pd.Series) -> tuple[pd.Series, pd.Series]:
    line = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
    return line, line.ewm(span=9, adjust=False).mean()


def _r(x, nd=2):
    return None if x is None or pd.isna(x) else round(float(x), nd)


def _session_fraction(ts: datetime) -> float:
    t = ts.astimezone(IST)
    minutes = (t.hour * 60 + t.minute) - (9 * 60 + 15)
    return float(min(1.0, max(minutes / 375, 0.05)))


def compute(daily: pd.DataFrame, intraday: pd.DataFrame | None, quote: Quote) -> ChartFacts:
    """daily = completed sessions (oldest first); today's bar is built from intraday + quote."""
    if daily is None or len(daily) < 30:
        raise ValueError("not enough daily candles for chart engine")
    if intraday is not None and len(intraday) and "timestamp" in daily:
        # drop a daily bar for the intraday session itself (live APIs may already include today)
        sess_day = intraday["timestamp"].iloc[-1].tz_convert("Asia/Kolkata").date()
        daily = daily[daily["timestamp"].dt.tz_convert("Asia/Kolkata").dt.date < sess_day]
    df = daily[["open", "high", "low", "close", "volume"]].astype(float).reset_index(drop=True)
    ltp = float(quote.last_price)
    if intraday is not None and len(intraday):
        today = {"open": float(intraday["open"].iloc[0]), "high": max(float(intraday["high"].max()), ltp),
                 "low": min(float(intraday["low"].min()), ltp), "close": ltp,
                 "volume": float(intraday["volume"].sum())}
    else:
        today = {"open": ltp, "high": ltp, "low": ltp, "close": ltp, "volume": float(quote.volume or 0)}
    prev_close = quote.prev_close or float(df["close"].iloc[-1])
    full = pd.concat([df, pd.DataFrame([today])], ignore_index=True)
    close = full["close"]

    r = rsi(close).iloc[-1]
    sma = {n: close.rolling(n).mean().iloc[-1] if len(close) >= n else None for n in (20, 50, 200)}
    line, sig = macd(close)
    diff = (line - sig).iloc[-4:]
    signal = "none"
    if len(diff) == 4:
        if (diff.iloc[:-1] <= 0).any() and diff.iloc[-1] > 0:
            signal = "bullish_cross"
        elif (diff.iloc[:-1] >= 0).any() and diff.iloc[-1] < 0:
            signal = "bearish_cross"
    avg20 = df["volume"].tail(20).mean()
    vol_ratio = today["volume"] / (avg20 * _session_fraction(quote.as_of)) if avg20 else None
    a = atr(full).iloc[-1]

    s20, s50, s200 = sma[20], sma[50], sma[200]
    trend = "sideways"
    if s50 is not None and s20 is not None:
        long_ok = s200 is None or s50 > s200
        if ltp > s50 and s20 > s50 and long_ok:
            trend = "uptrend"
        elif ltp < s50 and s20 < s50 and (s200 is None or s50 < s200):
            trend = "downtrend"
    return ChartFacts(
        ltp=round(ltp, 2), pct_change_today=_r((ltp / prev_close - 1) * 100 if prev_close else None),
        rsi_14=_r(r), sma_20=_r(s20), sma_50=_r(s50), sma_200=_r(s200), macd_signal=signal,
        volume_ratio_vs_20d=_r(vol_ratio), atr_14_pct=_r(a / ltp * 100 if a else None), trend=trend,
        overbought=bool(r is not None and not pd.isna(r) and r >= 70),
        oversold=bool(r is not None and not pd.isna(r) and r <= 30),
        data_as_of=quote.as_of,
    )
