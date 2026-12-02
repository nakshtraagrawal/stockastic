"""Mock market simulator: day 0 is unchanged (so recorded scenarios stay consistent); later days continue."""
import pytest

from app.data.mock import SIM, MockAdapter


@pytest.fixture(autouse=True)
def reset_sim():
    SIM["day"] = 0
    yield
    SIM["day"] = 0


def test_day_zero_prices_unchanged_by_simulator():
    a = MockAdapter(seed=42)
    q0 = a.ltp(["INFY"])["INFY"].last_price
    SIM["day"] = 3
    SIM["day"] = 0
    assert MockAdapter(seed=42).ltp(["INFY"])["INFY"].last_price == q0


def test_days_chain_and_candles_grow():
    a = MockAdapter(seed=42)
    n0 = len(a.daily_candles("TCS", 400))
    SIM["day"] = 2
    d = a.daily_candles("TCS", 400)
    assert len(d) == n0 + 2
    q = a.ltp(["TCS"])["TCS"]
    assert q.prev_close == pytest.approx(a._close("TCS", 1))
    assert d["close"].iloc[-1] == pytest.approx(a._close("TCS", 1), abs=0.01)
    assert a.now() > MockAdapter(seed=42).base_now()


def test_scripted_aftermath_is_applied():
    a = MockAdapter(seed=42)
    c0, c1 = a._close("INFY", 0), a._close("INFY", 1)
    assert c1 / c0 - 1 == pytest.approx(0.012, abs=1e-3)  # first scripted day for the INFY preset


def test_simulated_exit_at_target(db):
    from datetime import datetime, timezone
    from app.data.base import Quote
    from app.engine import broker
    a = MockAdapter(seed=42)
    px = a.ltp(["INFY"])["INFY"].last_price
    with db.session_scope() as s:
        broker.buy(s, decision_id=None, symbol="INFY", sector="IT", size_pct=2.0, stop_pct=4.0, target_pct=5.0,
                   holding_days=20, quote=Quote(symbol="INFY", last_price=px, prev_close=px,
                                                as_of=datetime.now(timezone.utc)))
        exits = []
        for day in range(1, 9):
            SIM["day"] = day
            exits += broker.check_exits(s, a)
        assert exits and exits[0]["reason"] == "TARGET"
        assert broker.summary(s)["realized_pnl"] > 0
