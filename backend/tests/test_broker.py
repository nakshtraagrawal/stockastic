from datetime import datetime, timezone

import pytest

from app.data.base import Quote
from app.engine import broker


def q(price, sym="INFY"):
    return Quote(symbol=sym, last_price=price, prev_close=price, as_of=datetime.now(timezone.utc))


class FakeAdapter:
    def __init__(self, prices):
        self.prices = prices

    def ltp(self, symbols):
        return {s: q(self.prices[s], s) for s in symbols if s in self.prices}

    def now(self):
        return datetime.now(timezone.utc)


def test_buy_fill_slippage_costs_whole_shares(db):
    with db.session_scope() as s:
        o = broker.buy(s, decision_id=None, symbol="INFY", sector="IT", size_pct=2.0, stop_pct=4.0,
                       target_pct=8.0, holding_days=5, quote=q(1500.0))
        assert o.fill_price == pytest.approx(1500.75)          # +0.05%
        assert o.qty == int(1_000_000 * 0.02 // 1500.75)       # whole shares
        assert o.costs == pytest.approx(round(o.qty * o.fill_price * 0.001, 2))
        sm = broker.summary(s)
        assert sm["cash"] == pytest.approx(1_000_000 - o.qty * o.fill_price - o.costs)
        p = sm["positions"][0]
        assert p["stop_price"] == pytest.approx(round(1500.75 * 0.96, 2))


def test_stop_and_target_exits(db):
    with db.session_scope() as s:
        broker.buy(s, decision_id=None, symbol="INFY", sector="IT", size_pct=2.0, stop_pct=4.0, target_pct=8.0,
                   holding_days=5, quote=q(1500.0))
        broker.buy(s, decision_id=None, symbol="TCS", sector="IT", size_pct=2.0, stop_pct=4.0, target_pct=8.0,
                   holding_days=5, quote=q(3000.0, "TCS"))
        exits = broker.check_exits(s, FakeAdapter({"INFY": 1400.0, "TCS": 3300.0}))
        assert {e["symbol"]: e["reason"] for e in exits} == {"INFY": "STOP", "TCS": "TARGET"}
        assert broker.open_positions(s) == []


def test_missing_price_never_fabricated(db):
    with db.session_scope() as s:
        broker.buy(s, decision_id=None, symbol="INFY", sector="IT", size_pct=2.0, stop_pct=4.0, target_pct=8.0,
                   holding_days=5, quote=q(1500.0))
        assert broker.check_exits(s, FakeAdapter({})) == []
        assert broker.flatten(s, FakeAdapter({}))[0]["status"] == "DATA_UNAVAILABLE"
        assert len(broker.open_positions(s)) == 1


def test_flatten_and_realized_pnl(db):
    with db.session_scope() as s:
        o = broker.buy(s, decision_id=None, symbol="INFY", sector="IT", size_pct=2.0, stop_pct=4.0, target_pct=8.0,
                       holding_days=5, quote=q(1000.0))
        broker.flatten(s, FakeAdapter({"INFY": 1100.0}))
        sm = broker.summary(s)
        assert sm["positions"] == []
        assert sm["realized_pnl"] > 0 and sm["equity"] == pytest.approx(sm["cash"])


def test_buy_without_price_raises(db):
    with db.session_scope() as s, pytest.raises(ValueError):
        broker.buy(s, decision_id=None, symbol="INFY", sector="IT", size_pct=2.0, stop_pct=4.0, target_pct=8.0,
                   holding_days=5, quote=None)
