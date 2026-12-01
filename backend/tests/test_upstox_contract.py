"""Contract tests: feed documented Upstox responses to UpstoxAdapter via httpx.MockTransport."""
import json
from datetime import date, datetime, time, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest

from app.data.base import DataUnavailable
from app.data.upstox import UpstoxAdapter

FIX = Path(__file__).parent / "fixtures" / "upstox"
IST = ZoneInfo("Asia/Kolkata")
HOLIDAY = date(2026, 11, 10)  # a Tuesday treated as a trading holiday in these tests
INDEX_LTP = {"status": "success", "data": {
    "NSE_INDEX:India VIX": {"last_price": 13.2, "instrument_token": "NSE_INDEX|India VIX", "cp": 13.9},
    "NSE_INDEX:Nifty 50": {"last_price": 25250.0, "instrument_token": "NSE_INDEX|Nifty 50", "cp": 25000.0}}}


def load(name):
    return json.loads((FIX / name).read_text())


@pytest.fixture()
def calls():
    return []


@pytest.fixture()
def adapter(calls):
    def handler(req: httpx.Request):
        calls.append(req)
        path = req.url.raw_path.decode()
        assert req.headers["authorization"] == "Bearer test-token"
        assert req.headers["accept"] == "application/json"
        if path.startswith("/v3/market-quote/ltp"):
            return httpx.Response(200, json=INDEX_LTP if "NSE_INDEX" in path else load("ltp_v3.json"))
        if path.startswith("/v3/historical-candle/intraday/"):
            return httpx.Response(200, json=load("intraday_candle_v3.json"))
        if path.startswith("/v3/historical-candle/"):
            return httpx.Response(200, json=load("historical_candle_v3.json"))
        if path.startswith("/v2/news"):
            return httpx.Response(200, json=load("news.json"))
        if "/key-ratios" in path:
            return httpx.Response(200, json=load("key_ratios.json"))
        if path.startswith("/v2/market/fii"):
            return httpx.Response(200, json=load("fii.json"))
        if path.startswith("/v2/market/dii"):
            return httpx.Response(200, json=load("dii.json"))
        if path.startswith("/v2/market/timings/"):
            d = date.fromisoformat(path.rsplit("/", 1)[-1])
            if d.weekday() >= 5 or d == HOLIDAY:
                return httpx.Response(200, json={"status": "success", "data": []})
            start = datetime.combine(d, time(9, 15), IST)
            end = datetime.combine(d, time(15, 30), IST)
            return httpx.Response(200, json={"status": "success", "data": [
                {"exchange": "MCX", "start_time": 1, "end_time": 2},
                {"exchange": "NSE", "start_time": int(start.timestamp() * 1000), "end_time": int(end.timestamp() * 1000)}]})
        return httpx.Response(404, json={"status": "error"})
    from app.data import cache
    cache.clear()
    return UpstoxAdapter("test-token", transport=httpx.MockTransport(handler))


def test_missing_token_fails_fast():
    with pytest.raises(RuntimeError, match="UPSTOX_ANALYTICS_TOKEN missing"):
        UpstoxAdapter("")


def test_ltp_maps_back_via_instrument_token(adapter, calls):
    q = adapter.ltp(["RELIANCE", "INFY"])
    assert set(q) == {"RELIANCE", "INFY"}  # NSE_EQ:SYMBOL keys mapped back; FO row ignored
    assert q["RELIANCE"].last_price == 1412.6 and q["RELIANCE"].prev_close == 1398.2
    assert q["INFY"].pct_change == pytest.approx((1488.1 / 1471.0 - 1) * 100)
    ltp_call = next(c for c in calls if "market-quote" in c.url.raw_path.decode())
    assert "NSE_EQ%7CINE002A01018" in ltp_call.url.raw_path.decode()  # '|' encoded as %7C


def test_daily_and_intraday_candles(adapter, calls):
    d = adapter.daily_candles("RELIANCE", 365)
    assert list(d.columns) == ["timestamp", "open", "high", "low", "close", "volume"]
    assert d["timestamp"].is_monotonic_increasing and d["close"].iloc[-1] == 1270.3
    path = calls[-1].url.raw_path.decode()
    assert path.startswith("/v3/historical-candle/NSE_EQ%7CINE002A01018/days/1/")
    i = adapter.intraday_candles("RELIANCE")
    assert len(i) == 2 and i["close"].iloc[-1] == 2304.65
    assert calls[-1].url.raw_path.decode() == "/v3/historical-candle/intraday/NSE_EQ%7CINE002A01018/minutes/1"


def test_news(adapter, calls):
    items = adapter.news(["RELIANCE"])
    assert items[0].symbol == "RELIANCE" and items[0].source == "upstox_news"
    assert items[0].headline.startswith("SMIDs outperform")
    assert items[0].published_at.year == 2026
    assert "category=instrument_keys" in str(calls[0].url)


def test_key_ratios(adapter):
    r = adapter.key_ratios("RELIANCE")
    assert r["P/E"] == {"company_value": "20.15", "sector_value": "12.46"}
    assert r["ROCE"]["sector_value"] == "16.9%"


def test_market_context(adapter):
    m = adapter.market_context()
    assert m.fii_net_cr == pytest.approx(23109.75 - 24642.52, abs=0.01)  # latest record, crore units
    assert m.dii_net_cr == pytest.approx((8523456789.0 - 7234567890.5) / 1e7, abs=0.01)  # INR -> crore
    assert m.india_vix == 13.2 and m.nifty_pct_change == pytest.approx(1.0)


def at(y, m, d, hh, mm):
    return datetime(y, m, d, hh, mm, tzinfo=IST).astimezone(timezone.utc)


def test_session_from_exchange_timings(adapter, monkeypatch):
    monkeypatch.setattr(adapter, "now", lambda: at(2026, 10, 27, 11, 0))  # Tue, open
    s = adapter.session()
    assert s.market_open and s.source == "upstox_timings"
    monkeypatch.setattr(adapter, "now", lambda: at(2026, 10, 30, 21, 0))  # Fri night -> Mon open
    s = adapter.session()
    assert not s.market_open
    assert s.last_close == at(2026, 10, 30, 15, 30) and s.next_open == at(2026, 11, 2, 9, 15)
    monkeypatch.setattr(adapter, "now", lambda: at(2026, 11, 9, 20, 0))  # Mon night, Tue holiday -> Wed
    assert adapter.session().next_open == at(2026, 11, 11, 9, 15)


def test_after_close_quote_is_dated_at_the_close(adapter, monkeypatch):
    monkeypatch.setattr(adapter, "now", lambda: at(2026, 10, 27, 20, 0))
    q = adapter.ltp(["RELIANCE"])["RELIANCE"]
    assert q.as_of == at(2026, 10, 27, 15, 30)  # not the fetch time: R6 must see the real age


def test_http_error_is_data_unavailable():
    a = UpstoxAdapter("t", transport=httpx.MockTransport(lambda r: httpx.Response(401, json={"status": "error"})))
    with pytest.raises(DataUnavailable):
        a.key_ratios("INFY")
