"""After-hours behaviour: approved entries become after-market orders (AMO) filled at the next open."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.data.base import Quote, Session, weekday_session
from app.engine import broker
from app.engine.rulebook import CriticInput, PortfolioState, SessionState, TradeProposal, evaluate

IST = ZoneInfo("Asia/Kolkata")
NIGHT = datetime(2026, 10, 27, 21, 30, tzinfo=IST).astimezone(timezone.utc)  # Tuesday night
NEXT_OPEN = datetime(2026, 10, 28, 9, 15, tzinfo=IST).astimezone(timezone.utc)


def proposal(**k):
    return TradeProposal(action="BUY", symbol="INFY", size_pct_of_equity=2.0, stop_loss_pct=4.0, confidence=80, **k)


def run(session, now=NIGHT, age_h=6):
    return evaluate(proposal(), CriticInput(verdict="agree", suggested_size_pct=2.0, severity="low"),
                    PortfolioState(equity=1e6, cash=1e6), "IT", now - timedelta(hours=age_h), now,
                    event_published_at=now - timedelta(hours=1), session=session)


def test_night_entry_becomes_amo():
    r = run(SessionState(market_open=False, next_open=NEXT_OPEN))
    assert r.final == "APPROVE" and r.execution == "amo" and r.execute_at == NEXT_OPEN
    r8 = next(c for c in r.checks if c.id == "R8")
    assert r8.result == "PASS" and "after-market order" in r8.reason


def test_without_session_night_still_fails_closed():
    r = run(None)
    assert r.final == "REJECT"
    assert {c.id for c in r.checks if c.result == "FAIL"} == {"R6", "R8"}


def test_open_market_stale_price_still_fails():
    open_now = datetime(2026, 10, 27, 11, 0, tzinfo=IST).astimezone(timezone.utc)
    r = run(SessionState(market_open=True), now=open_now, age_h=1)
    assert r.final == "REJECT" and r.execution == "now"


def test_weekday_session_calendar():
    s = weekday_session(datetime(2026, 10, 30, 21, 0, tzinfo=IST))  # Friday night
    assert not s.market_open and s.next_open.astimezone(IST).weekday() == 0


class Adapter:
    def __init__(self, price, open_=True, age_s=1):
        self.price, self.open_, self.age_s = price, open_, age_s

    def now(self):
        return datetime.now(timezone.utc)

    def session(self):
        return Session(market_open=self.open_, last_close=None, next_open=None)

    def ltp(self, symbols):
        return {s: Quote(symbol=s, last_price=self.price, prev_close=self.price,
                         as_of=self.now() - timedelta(seconds=self.age_s)) for s in symbols}


def queue(s, ref=1000.0):
    return broker.queue_amo(s, decision_id=None, symbol="INFY", sector="IT", size_pct=2.0, stop_pct=4.0,
                            target_pct=8.0, holding_days=5, ref_price=ref, execute_after=None)


def test_amo_fills_at_open(db):
    with db.session_scope() as s:
        queue(s)
        assert broker.process_amo(s, Adapter(1010.0, open_=False)) == []  # still closed: waits
        out = broker.process_amo(s, Adapter(1010.0))
        assert out[0]["status"] == "FILLED" and len(broker.open_positions(s)) == 1


def test_amo_gap_guard_and_stale_price(db):
    with db.session_scope() as s:
        queue(s)
        assert broker.process_amo(s, Adapter(1010.0, age_s=300)) == []  # stale price: keep waiting
        out = broker.process_amo(s, Adapter(950.0))  # opened -5% (through the 4% stop)
        assert out[0]["status"] == "CANCELLED" and broker.open_positions(s) == []
