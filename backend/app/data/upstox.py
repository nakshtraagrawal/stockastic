"""UpstoxAdapter: real Upstox market-data calls (DATA_MODE=live). Read-only GET endpoints only.

Endpoints matched against the Upstox docs (see CLAUDE.md §5) and verified against the live API.
Caching adapts to the session: quotes are cached ~3s while the market is open and minutes when it is
closed (prices do not change at night), keeping usage far below 500/min and 2000/30min.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote as urlquote
from zoneinfo import ZoneInfo

import httpx
import pandas as pd

from app.data import cache, instruments, nse_rss, usage
from app.data.base import (CANDLE_COLUMNS, DataUnavailable, MarketContext, NewsItem, Quote, Session,
                           weekday_session)

log = logging.getLogger(__name__)
API = "https://api.upstox.com"
IST = ZoneInfo("Asia/Kolkata")


def enc(key: str) -> str:
    """URL-encode an instrument key ('|' -> '%7C')."""
    return urlquote(key, safe="")


class UpstoxAdapter:
    mode = "live"

    def __init__(self, token: str, transport: httpx.BaseTransport | None = None):
        if not token:
            raise RuntimeError("UPSTOX_ANALYTICS_TOKEN missing: set it in .env or use DATA_MODE=mock")
        self._client = httpx.Client(
            base_url=API, timeout=15, transport=transport,
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        )

    # -- the one place requests are made --
    def _get(self, path: str) -> dict:
        endpoint = path.split("?")[0].split("/")[2] if path.count("/") >= 2 else path
        usage.record_call("upstox", "/".join(path.split("?")[0].split("/")[:4]))
        r = self._client.get(path)
        if r.status_code != 200:
            raise DataUnavailable(f"Upstox {path.split('?')[0]} -> HTTP {r.status_code}: {r.text[:300]}")
        body = r.json()
        if body.get("status") != "success":
            raise DataUnavailable(f"Upstox {endpoint} -> {body}")
        return body

    def now(self) -> datetime:
        return datetime.now(timezone.utc)

    # ---- exchange calendar (holidays + special sessions) ----
    def _nse_window(self, d: date) -> tuple[datetime, datetime] | None:
        def fetch():
            rows = self._get(f"/v2/market/timings/{d.isoformat()}").get("data") or []
            for r in rows:
                if r.get("exchange") == "NSE":
                    return (datetime.fromtimestamp(r["start_time"] / 1000, tz=timezone.utc),
                            datetime.fromtimestamp(r["end_time"] / 1000, tz=timezone.utc))
            return None  # weekend / trading holiday
        return cache.cached(f"timings:{d}", 6 * 3600, fetch)

    def session(self) -> Session:
        now = self.now()
        try:
            today = now.astimezone(IST).date()
            win = self._nse_window(today)
            is_open = bool(win and win[0] <= now < win[1])
            last_close = win[1] if (win and now >= win[1]) else None
            d = today
            for _ in range(10):  # walk back to the last completed session
                if last_close:
                    break
                d -= timedelta(days=1)
                w = self._nse_window(d)
                last_close = w[1] if w else None
            if is_open:
                next_open = win[0]
            elif win and now < win[0]:
                next_open = win[0]
            else:
                next_open, d = None, today
                for _ in range(10):
                    d += timedelta(days=1)
                    w = self._nse_window(d)
                    if w:
                        next_open = w[0]
                        break
            return Session(market_open=is_open, last_close=last_close, next_open=next_open, source="upstox_timings")
        except Exception as exc:
            log.warning("market timings unavailable, using weekday calendar: %s", exc)
            return weekday_session(now)

    def _quote_ttl(self) -> tuple[float, Session]:
        s = cache.cached("session", 60, self.session)
        return (3 if s.market_open else 300), s

    # ---- quotes ----
    # LTP v3: data keyed like "NSE_EQ:SYMBOL" -> map back via instrument_token
    def _ltp_rows(self, keys: list[str]) -> dict[str, dict]:
        ttl, _ = self._quote_ttl()

        def fetch():
            body = self._get(f"/v3/market-quote/ltp?instrument_key={','.join(enc(k) for k in keys)}")
            return {row.get("instrument_token"): row for row in (body.get("data") or {}).values()}
        return cache.cached(f"ltp:{','.join(sorted(keys))}", ttl, fetch)

    def ltp(self, symbols: list[str]) -> dict[str, Quote]:
        keys = {instruments.info(s)["instrument_key"]: s for s in symbols}
        rows = self._ltp_rows(list(keys))
        _, sess = self._quote_ttl()
        fetched = cache.fetched_at(f"ltp:{','.join(sorted(keys))}")
        fetched_dt = datetime.fromtimestamp(fetched, tz=timezone.utc) if fetched else self.now()
        # After the close the LTP is the session's last trade: date it at the close, not at fetch time,
        # so the freshness rule (R6) sees its true age.
        as_of = fetched_dt if sess.market_open or not sess.last_close else min(fetched_dt, sess.last_close)
        out: dict[str, Quote] = {}
        for key, sym in keys.items():
            row = rows.get(key)
            if not row or row.get("last_price") is None:
                continue
            out[sym] = Quote(symbol=sym, last_price=float(row["last_price"]), prev_close=row.get("cp"),
                             volume=row.get("volume"), as_of=as_of)
        missing = set(symbols) - set(out)
        if missing:
            log.warning("LTP missing for %s", missing)
        return out

    @staticmethod
    def _candles(body: dict) -> pd.DataFrame:
        rows = (body.get("data") or {}).get("candles") or []
        if not rows:
            raise DataUnavailable("no candles returned")
        df = pd.DataFrame([r[:6] for r in rows], columns=CANDLE_COLUMNS)
        df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
        return df.sort_values("timestamp").reset_index(drop=True)

    def daily_candles(self, symbol: str, days: int = 365) -> pd.DataFrame:
        key = instruments.info(symbol)["instrument_key"]
        to_d = datetime.now(IST).date()
        from_d = to_d - timedelta(days=int(max(days, 30) * 1.5))
        path = f"/v3/historical-candle/{enc(key)}/days/1/{to_d.isoformat()}/{from_d.isoformat()}"
        df = cache.cached(f"daily:{symbol}:{to_d}:{days}", 3600, lambda: self._candles(self._get(path)))
        return df.tail(days).reset_index(drop=True)

    def intraday_candles(self, symbol: str) -> pd.DataFrame:
        key = instruments.info(symbol)["instrument_key"]
        ttl, _ = self._quote_ttl()
        path = f"/v3/historical-candle/intraday/{enc(key)}/minutes/1"
        return cache.cached(f"intraday:{symbol}", max(ttl, 30), lambda: self._candles(self._get(path)))

    def news(self, symbols: list[str]) -> list[NewsItem]:
        keys = [instruments.info(s)["instrument_key"] for s in symbols][:30]
        path = (f"/v2/news?category=instrument_keys&instrument_keys={','.join(enc(k) for k in keys)}"
                f"&page_number=1&page_size=100")
        body = cache.cached(f"news:{','.join(sorted(keys))}", 120, lambda: self._get(path))
        items = []
        for key, rows in (body.get("data") or {}).items():
            inst = instruments.by_instrument_key(key)
            for row in rows or []:
                items.append(NewsItem(
                    source="upstox_news", symbol=inst["symbol"] if inst else None,
                    headline=row.get("heading", ""), body=row.get("summary", "") or "",
                    url=row.get("article_link", "") or "",
                    published_at=datetime.fromtimestamp(row["published_time"] / 1000, tz=timezone.utc),
                ))
        return sorted(items, key=lambda x: x.published_at, reverse=True)

    def filings(self) -> list[NewsItem]:
        return nse_rss.fetch_filings()

    def key_ratios(self, symbol: str) -> dict:
        isin = instruments.info(symbol)["isin"]
        body = cache.cached(f"ratios:{isin}", 86400, lambda: self._get(f"/v2/fundamentals/{isin}/key-ratios"))
        return {r["name"]: {"company_value": r.get("company_value"), "sector_value": r.get("sector_value")}
                for r in body.get("data") or []}

    @staticmethod
    def _net_cr(body: dict) -> float | None:
        rows = next(iter((body.get("data") or {}).values()), None) or []
        if not rows:
            return None
        latest = max(rows, key=lambda r: r["time_stamp"])
        net = float(latest["buy_amount"]) - float(latest["sell_amount"])
        # Docs examples mix INR and crore units; values beyond 1e6 are treated as INR.
        return round(net / 1e7, 2) if abs(net) > 1e6 else round(net, 2)

    def market_context(self) -> MarketContext:
        ttl, _ = self._quote_ttl()
        return cache.cached("market_context", max(ttl * 20, 60), self._market_context)

    def _market_context(self) -> MarketContext:
        def safe(fn):
            try:
                return fn()
            except Exception as exc:
                log.warning("market_context part unavailable: %s", exc)
                return None
        fii = safe(lambda: self._net_cr(cache.cached("fii", 900, lambda: self._get(
            "/v2/market/fii?data_type=NSE_EQ%7CCASH&interval=1D"))))
        dii = safe(lambda: self._net_cr(cache.cached("dii", 900, lambda: self._get(
            "/v2/market/dii?data_type=NSE_EQ%7CCASH&interval=1D"))))
        vix_k, nifty_k = instruments.index_key("INDIAVIX"), instruments.index_key("NIFTY50")
        rows = safe(lambda: self._ltp_rows([vix_k, nifty_k])) or {}  # one batched call for both indices
        vix = float(rows[vix_k]["last_price"]) if vix_k in rows else None
        n = rows.get(nifty_k)
        nifty = round((n["last_price"] / n["cp"] - 1) * 100, 2) if n and n.get("cp") else None
        return MarketContext(fii_net_cr=fii, dii_net_cr=dii, india_vix=vix, nifty_pct_change=nifty,
                             as_of=datetime.now(timezone.utc))
