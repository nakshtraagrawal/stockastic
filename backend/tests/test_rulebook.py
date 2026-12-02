from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from app.engine.rulebook import CriticInput, Holding, PortfolioState, TradeProposal, evaluate

IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 10, 26, 11, 30, tzinfo=IST).astimezone(timezone.utc)  # Monday 11:30 IST
EQ = 1_000_000


def run(size=2.0, stop=4.0, conf=80, action="BUY", symbol="INFY", sector="IT", critic=("agree", 2.0, "low"),
        positions=(), cash=EQ, day_pnl=0.0, kill=False, age_s=5, now=NOW, event_h=0.1):
    p = TradeProposal(action=action, symbol=symbol, size_pct_of_equity=size, stop_loss_pct=stop, confidence=conf)
    c = CriticInput(verdict=critic[0], suggested_size_pct=critic[1], severity=critic[2]) if critic else None
    pf = PortfolioState(equity=EQ, cash=cash, positions=list(positions), day_pnl_pct=day_pnl, kill_switch=kill)
    return evaluate(p, c, pf, sector, now - timedelta(seconds=age_s) if age_s is not None else None, now,
                    event_published_at=now - timedelta(hours=event_h))


def check(res, rid):
    return next(c for c in res.checks if c.id == rid)


def test_clean_trade_approves():
    r = run()
    assert r.final == "APPROVE" and r.approved_size_pct == 2.0
    assert [c.id for c in r.checks] == [f"R{i}" for i in range(1, 14)]
    assert r.ruleset_version == "stockastic-rulebook@1.0.0"


def test_r1_clamps_size_to_2pct():
    r = run(size=3.0, stop=3.0, critic=("agree", 3.0, "low"))
    assert check(r, "R1").result == "MODIFY"
    assert r.final == "REDUCE" and r.approved_size_pct == 2.0


def test_r2_sector_exposure_shrinks_and_fails():
    held = [Holding(symbol="TCS", sector="IT", market_value=0.09 * EQ)]
    r = run(positions=held, cash=EQ * 0.91)
    assert check(r, "R2").result == "MODIFY" and r.approved_size_pct == pytest.approx(1.0)
    full = [Holding(symbol="TCS", sector="IT", market_value=0.10 * EQ)]
    assert check(run(positions=full, cash=EQ * 0.9), "R2").result == "FAIL"


def test_r3_cash_buffer():
    held = [Holding(symbol="ITC", sector="FMCG", market_value=0.89 * EQ)]
    r = run(positions=held, cash=0.11 * EQ)
    assert check(r, "R3").result == "MODIFY" and r.approved_size_pct == pytest.approx(1.0)
    assert check(run(positions=held, cash=0.10 * EQ), "R3").result == "FAIL"


def test_r4_max_open_positions():
    held = [Holding(symbol=s, sector=f"S{i}", market_value=1000) for i, s in enumerate(["A", "B", "C", "D", "E"])]
    assert check(run(positions=held), "R4").result == "FAIL"


@pytest.mark.parametrize("stop,ok", [(0.5, False), (1.0, True), (8.0, True), (9.0, False), (None, False)])
def test_r5_stop_loss_range(stop, ok):
    r = run(stop=stop, size=1.0)
    assert (check(r, "R5").result == "PASS") == ok


def test_r6_data_freshness():
    assert check(run(age_s=61), "R6").result == "FAIL"
    assert check(run(age_s=None), "R6").result == "FAIL"
    assert check(run(age_s=59), "R6").result == "PASS"


def test_r7_min_confidence():
    assert check(run(conf=69), "R7").result == "FAIL"
    assert check(run(conf=70), "R7").result == "PASS"


def test_r8_trading_window():
    late = datetime(2026, 10, 26, 15, 16, tzinfo=IST).astimezone(timezone.utc)
    early = datetime(2026, 10, 26, 9, 19, tzinfo=IST).astimezone(timezone.utc)
    saturday = datetime(2026, 10, 24, 11, 0, tzinfo=IST).astimezone(timezone.utc)
    for t in (late, early, saturday):
        assert check(run(now=t), "R8").result == "FAIL"
    assert check(run(now=datetime(2026, 10, 26, 15, 15, tzinfo=IST).astimezone(timezone.utc)), "R8").result == "PASS"


def test_r9_critic_veto_and_reduce():
    assert check(run(critic=("reject", 0, "high")), "R9").result == "FAIL"
    r = run(critic=("reduce", 1.0, "medium"))
    assert check(r, "R9").result == "MODIFY" and r.final == "REDUCE" and r.approved_size_pct == 1.0
    assert check(run(critic=None), "R9").result == "FAIL"


def test_r10_daily_loss_and_kill_switch():
    assert check(run(day_pnl=-2.0), "R10").result == "FAIL"
    assert check(run(kill=True), "R10").result == "FAIL"
    assert check(run(day_pnl=-1.9), "R10").result == "PASS"


def test_r11_risk_per_trade():
    r = run(size=2.0, stop=8.0)  # 2 x 8 = 0.16% > 0.10% -> 1.25%
    assert check(r, "R11").result == "MODIFY" and r.approved_size_pct == pytest.approx(1.25)


def test_r12_no_duplicate():
    held = [Holding(symbol="INFY", sector="IT", market_value=1000)]
    assert check(run(positions=held), "R12").result == "FAIL"


def test_r13_event_recency():
    assert check(run(event_h=25), "R13").result == "FAIL"
    assert check(run(event_h=23), "R13").result == "PASS"


def test_any_fail_rejects_with_zero_size():
    r = run(size=3.0, conf=50)
    assert r.final == "REJECT" and r.approved_size_pct == 0


def test_combined_3pct_reduces_to_2pct():
    r = run(size=3.0, stop=3.0, critic=("agree", 3.0, "low"))
    assert (r.final, r.approved_size_pct) == ("REDUCE", 2.0)


def test_combined_sizing_chain_takes_minimum():
    held = [Holding(symbol="TCS", sector="IT", market_value=0.095 * EQ)]
    r = run(size=5.0, stop=6.0, critic=("reduce", 1.5, "medium"), positions=held, cash=0.905 * EQ)
    # R1 -> 2, R9 -> 1.5, R11 -> 1.667 (no change), R2 -> 0.5
    assert r.final == "REDUCE" and r.approved_size_pct == pytest.approx(0.5)


def test_sell_without_position_rejected_and_with_position_approved():
    assert run(action="SELL").final == "REJECT"
    held = [Holding(symbol="INFY", sector="IT", market_value=1000)]
    assert run(action="SELL", positions=held).final == "APPROVE"
