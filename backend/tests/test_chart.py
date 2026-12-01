from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest

from app.data.base import Quote
from app.data.mock import MockAdapter
from app.engine import chart


def frame(closes):
    n = len(closes)
    c = np.array(closes, dtype=float)
    return pd.DataFrame({"timestamp": pd.date_range("2025-01-01", periods=n, tz="UTC"), "open": c,
                         "high": c * 1.01, "low": c * 0.99, "close": c, "volume": np.full(n, 1000.0)})


def quote(price, prev):
    return Quote(symbol="X", last_price=price, prev_close=prev, volume=1000, as_of=datetime.now(timezone.utc))


def test_rsi_extremes():
    up = pd.Series(np.arange(1, 60, dtype=float))
    assert chart.rsi(up).iloc[-1] == pytest.approx(100)
    down = pd.Series(np.arange(60, 1, -1, dtype=float))
    assert chart.rsi(down).iloc[-1] == pytest.approx(0, abs=1e-6)


def test_uptrend_overbought():
    closes = list(np.linspace(100, 200, 250))
    f = chart.compute(frame(closes), None, quote(202, 200))
    assert f.trend == "uptrend" and f.overbought and not f.oversold
    assert f.sma_20 > f.sma_50 > f.sma_200
    assert f.pct_change_today == pytest.approx(1.0)


def test_downtrend_oversold():
    closes = list(np.linspace(200, 100, 250))
    f = chart.compute(frame(closes), None, quote(98, 100))
    assert f.trend == "downtrend" and f.oversold


def test_requires_history():
    with pytest.raises(ValueError):
        chart.compute(frame([100] * 10), None, quote(100, 100))


def test_on_mock_data_is_deterministic():
    a, b = MockAdapter(seed=7), MockAdapter(seed=7)
    fa = chart.compute(a.daily_candles("INFY"), a.intraday_candles("INFY"), a.ltp(["INFY"])["INFY"])
    fb = chart.compute(b.daily_candles("INFY"), b.intraday_candles("INFY"), b.ltp(["INFY"])["INFY"])
    assert fa.model_dump(exclude={"data_as_of"}) == fb.model_dump(exclude={"data_as_of"})
    assert fa.macd_signal in ("bullish_cross", "bearish_cross", "none")
    assert 0 <= fa.rsi_14 <= 100 and fa.atr_14_pct > 0
