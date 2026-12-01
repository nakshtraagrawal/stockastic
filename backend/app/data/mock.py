"""MockAdapter: deterministic, seeded, realistic synthetic market data (DATA_MODE=mock).

Used until the Upstox Analytics Token arrives. Never used in live mode.
Same seed => same data. Event presets overlay a symbol's chart/clock/regime so the demo
can reliably produce APPROVE / REDUCE / REJECT stories.
"""
from __future__ import annotations

import zlib
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from app.data import instruments, nse_rss
from app.data.base import MarketContext, NewsItem, Quote, DataUnavailable, weekday_session

IST = ZoneInfo("Asia/Kolkata")
SESSION_OPEN = time(9, 15)
SESSION_MINUTES = 375  # 09:15 -> 15:30

BASE_PRICES = {
    "RELIANCE": 1412.0, "TCS": 3085.0, "INFY": 1488.0, "HCLTECH": 1462.0,
    "HDFCBANK": 978.0, "ICICIBANK": 1392.0, "SBIN": 862.0, "AXISBANK": 1164.0,
    "BHARTIARTL": 1938.0, "ITC": 408.0, "HINDUNILVR": 2462.0, "MARUTI": 15840.0,
    "M&M": 3395.0, "LT": 3790.0, "SUNPHARMA": 1688.0,
}
BASE_VOLUME = {
    "RELIANCE": 9.5e6, "TCS": 2.4e6, "INFY": 7.1e6, "HCLTECH": 2.8e6, "HDFCBANK": 1.6e7,
    "ICICIBANK": 1.1e7, "SBIN": 1.3e7, "AXISBANK": 7.4e6, "BHARTIARTL": 6.2e6, "ITC": 1.4e7,
    "HINDUNILVR": 1.5e6, "MARUTI": 4.6e5, "M&M": 2.6e6, "LT": 2.1e6, "SUNPHARMA": 2.9e6,
}

# company_value per stock; sector_value per sector. Strings like Upstox returns.
KEY_RATIOS = {
    "RELIANCE": {"P/E": "24.80", "P/B": "2.21", "ROA": "4.12%", "ROE": "8.90%", "ROCE": "9.85%", "EV/EBITDA": "11.40"},
    "TCS": {"P/E": "23.10", "P/B": "12.60", "ROA": "33.10%", "ROE": "51.20%", "ROCE": "63.40%", "EV/EBITDA": "16.20"},
    "INFY": {"P/E": "22.40", "P/B": "7.10", "ROA": "21.40%", "ROE": "31.50%", "ROCE": "40.20%", "EV/EBITDA": "15.10"},
    "HCLTECH": {"P/E": "24.20", "P/B": "6.30", "ROA": "18.20%", "ROE": "24.90%", "ROCE": "32.10%", "EV/EBITDA": "15.80"},
    "HDFCBANK": {"P/E": "19.60", "P/B": "2.60", "ROA": "1.85%", "ROE": "14.20%", "ROCE": "7.40%", "EV/EBITDA": "13.90"},
    "ICICIBANK": {"P/E": "18.90", "P/B": "3.10", "ROA": "2.30%", "ROE": "17.80%", "ROCE": "8.10%", "EV/EBITDA": "12.80"},
    "SBIN": {"P/E": "9.80", "P/B": "1.55", "ROA": "1.10%", "ROE": "18.60%", "ROCE": "6.90%", "EV/EBITDA": "9.20"},
    "AXISBANK": {"P/E": "12.70", "P/B": "1.85", "ROA": "1.70%", "ROE": "15.90%", "ROCE": "7.60%", "EV/EBITDA": "10.70"},
    "BHARTIARTL": {"P/E": "38.40", "P/B": "9.40", "ROA": "7.80%", "ROE": "26.10%", "ROCE": "19.40%", "EV/EBITDA": "11.90"},
    "ITC": {"P/E": "25.10", "P/B": "7.20", "ROA": "22.60%", "ROE": "28.40%", "ROCE": "37.10%", "EV/EBITDA": "18.60"},
    "HINDUNILVR": {"P/E": "54.20", "P/B": "11.30", "ROA": "15.20%", "ROE": "20.80%", "ROCE": "27.40%", "EV/EBITDA": "38.90"},
    "MARUTI": {"P/E": "27.30", "P/B": "4.60", "ROA": "12.10%", "ROE": "16.80%", "ROCE": "21.70%", "EV/EBITDA": "17.40"},
    "M&M": {"P/E": "29.80", "P/B": "5.40", "ROA": "8.60%", "ROE": "19.20%", "ROCE": "17.90%", "EV/EBITDA": "16.30"},
    "LT": {"P/E": "33.60", "P/B": "5.20", "ROA": "4.30%", "ROE": "15.60%", "ROCE": "14.80%", "EV/EBITDA": "19.70"},
    "SUNPHARMA": {"P/E": "35.20", "P/B": "5.60", "ROA": "13.40%", "ROE": "16.70%", "ROCE": "19.80%", "EV/EBITDA": "24.60"},
}
SECTOR_RATIOS = {
    "Energy": {"P/E": "15.20", "P/B": "1.90", "ROA": "5.40%", "ROE": "11.20%", "ROCE": "12.40%", "EV/EBITDA": "8.10"},
    "IT": {"P/E": "26.40", "P/B": "6.80", "ROA": "16.90%", "ROE": "24.30%", "ROCE": "30.60%", "EV/EBITDA": "17.20"},
    "Banking": {"P/E": "14.10", "P/B": "2.05", "ROA": "1.45%", "ROE": "15.10%", "ROCE": "7.20%", "EV/EBITDA": "11.10"},
    "Telecom": {"P/E": "42.00", "P/B": "6.10", "ROA": "4.10%", "ROE": "12.80%", "ROCE": "11.20%", "EV/EBITDA": "10.80"},
    "FMCG": {"P/E": "44.60", "P/B": "9.80", "ROA": "14.30%", "ROE": "22.10%", "ROCE": "28.80%", "EV/EBITDA": "30.20"},
    "Auto": {"P/E": "25.90", "P/B": "4.30", "ROA": "8.20%", "ROE": "16.40%", "ROCE": "17.10%", "EV/EBITDA": "15.60"},
    "Infra": {"P/E": "30.10", "P/B": "4.10", "ROA": "3.90%", "ROE": "13.20%", "ROCE": "13.90%", "EV/EBITDA": "18.30"},
    "Pharma": {"P/E": "33.80", "P/B": "4.90", "ROA": "10.80%", "ROE": "14.90%", "ROCE": "17.60%", "EV/EBITDA": "21.40"},
}

REGIMES = {
    "risk_on": {"fii_net_cr": 2148.6, "dii_net_cr": 912.4, "india_vix": 11.8, "nifty_pct_change": 0.92},
    "neutral": {"fii_net_cr": -318.2, "dii_net_cr": 1104.7, "india_vix": 13.6, "nifty_pct_change": 0.14},
    "risk_off": {"fii_net_cr": -4812.3, "dii_net_cr": 2297.5, "india_vix": 19.4, "nifty_pct_change": -1.42},
}

# Event presets. `chart`: drift_60d (daily drift over the last 60 sessions), today_pct (ltp vs prev close),
# vol_mult (today's relative volume). `aftermath`: SCRIPTED daily % moves for the simulated days after the event. `clock_ist`: optional HH:MM scenario time. `stale_s`: LTP age.
PRESETS: dict[str, dict] = {
    "approve": {
        "symbol": "INFY", "regime": "risk_on", "source_label": "official_filing",
        "headline": "Infosys Limited: Q2 FY27 results - revenue up 7.8% YoY in constant currency, "
                    "operating margin 21.6%, FY27 revenue guidance raised to 4-5%",
        "body": "Infosys reported Q2 FY27 revenue of Rs 44,120 crore, up 7.8% YoY in constant currency, "
                "ahead of street estimates of 6.1%. Operating margin expanded 40 bps QoQ to 21.6%. Large deal "
                "TCV at USD 3.1 bn, 52% net new. The board raised FY27 revenue growth guidance to 4-5% from 3-4% "
                "and declared an interim dividend of Rs 22 per share.",
        "chart": {"drift_60d": 0.0018, "today_pct": 0.8, "vol_mult": 1.4, "aftermath": [1.2, 0.8, 1.5, -0.4, 1.3, 2.2]},
    },
    "reduce": {
        "symbol": "ICICIBANK", "regime": "neutral", "source_label": "official_filing",
        "headline": "ICICI Bank Limited: Q2 FY27 results - standalone net profit up 18% YoY to Rs 13,610 crore, "
                    "NIM steady at 4.3%, gross NPA improves to 1.8%",
        "body": "ICICI Bank reported standalone net profit of Rs 13,610 crore, up 18% YoY and about 4% above "
                "estimates. Net interest income grew 11% YoY; NIM was steady at 4.3%. Gross NPA improved to 1.8% "
                "from 2.0%. Loan growth was 15% YoY. The stock has rallied about 8% over the last month into results "
                "and is trading higher again today.",
        "chart": {"drift_60d": 0.0030, "today_pct": 3.4, "vol_mult": 2.3, "aftermath": [-0.7, -0.5, 1.1, 1.4, 0.9]},
    },
    "reject": {
        "symbol": "LT", "regime": "risk_off", "source_label": "official_filing",
        "headline": "Larsen & Toubro Limited: L&T wins 'large' order (Rs 2,500-5,000 crore) for a Middle East "
                    "gas processing project",
        "body": "Larsen & Toubro informed the exchange that its Hydrocarbon Onshore vertical has secured a 'large' "
                "order, classified by the company as Rs 2,500-5,000 crore, from a Middle East client. The order adds "
                "to an existing order book of about Rs 5.9 lakh crore. The stock is trading higher today on strong "
                "volume, while the broader market is falling and foreign investors are selling.",
        "chart": {"drift_60d": 0.0028, "today_pct": 3.8, "vol_mult": 2.9, "aftermath": [-1.9, -2.6, -1.2, 0.4, -1.4]},
    },
    "late_session": {
        "symbol": "AXISBANK", "regime": "neutral", "source_label": "official_filing",
        "headline": "Axis Bank Limited: board approves raising up to Rs 35,000 crore via bonds; Q2 asset quality "
                    "improves",
        "body": "Axis Bank's board approved raising up to Rs 35,000 crore through long-term bonds. Gross NPA improved "
                "to 1.4% from 1.5%. The announcement came after 15:15 IST, past the entry cut-off.",
        "chart": {"drift_60d": 0.0010, "today_pct": 0.9, "vol_mult": 1.3},
        "clock_ist": "15:22",
    },
    "rumour": {
        "symbol": "SUNPHARMA", "regime": "risk_off", "source_label": "unverified",
        "headline": "Unconfirmed reports: Sun Pharma in talks to acquire US specialty drugmaker for USD 3 bn; "
                    "company yet to respond",
        "body": "A social media post citing unnamed sources claims Sun Pharmaceutical is in advanced talks to buy a "
                "US specialty pharma company for about USD 3 billion. No exchange filing has been made and the "
                "company has not commented. The stock jumped sharply in early trade on heavy volume.",
        "chart": {"drift_60d": -0.0008, "today_pct": 4.7, "vol_mult": 4.1, "aftermath": [-3.4, -2.2, -0.9]},
        "stale_s": 240,
    },
    "no_trade": {
        "symbol": "HDFCBANK", "regime": "risk_off", "source_label": "official_filing",
        "headline": "HDFC Bank Limited: Q2 results - net interest margin contracts to 3.3%, gross NPA rises to 1.6%, "
                    "deposit growth slows",
        "body": "HDFC Bank reported net profit of Rs 16,420 crore, 3% below estimates. NIM contracted 12 bps QoQ to 3.3%. "
                "Gross NPA rose to 1.6% from 1.4%. Deposit growth slowed to 14% YoY and the loan-to-deposit ratio "
                "remains elevated. Management guided for margin pressure over the next two quarters.",
        "chart": {"drift_60d": -0.0015, "today_pct": -2.1, "vol_mult": 2.2, "aftermath": [-1.3, -0.7, -0.6]},
    },
}

NEWS_TEMPLATES = [
    "{name} Q2 results beat estimates; net profit rises {p}% YoY",
    "{name} Q2 profit misses street estimates as margins contract",
    "{name} bags order worth Rs {o} crore from government agency",
    "Brokerage downgrades {name} to 'reduce', cuts target price by {p}%",
    "{name} CFO resigns with immediate effect; company names interim successor",
    "SEBI issues show-cause notice to {name} over disclosure lapses",
    "{name} board approves share buyback of up to Rs {o} crore at a premium",
    "{name} announces strategic partnership to expand in overseas markets",
    "Foreign brokerage initiates coverage on {name} with 'buy', sees {p}% upside",
    "{name} shares slip as block deal sees promoter entity sell stake",
]


def _seed(*parts: object) -> int:
    return zlib.crc32("|".join(str(p) for p in parts).encode())


def default_clock() -> datetime:
    """Market clock for mock mode: real time during market hours, else 11:30 IST on the latest weekday."""
    now_ist = datetime.now(IST)
    if now_ist.weekday() < 5 and time(9, 15) <= now_ist.time() < time(15, 30):
        return now_ist.replace(microsecond=0).astimezone(timezone.utc)
    d = now_ist.date()
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return datetime.combine(d, time(11, 30), IST).astimezone(timezone.utc)


# Market simulator: how many trading days the mock market has advanced past the base session (day 0).
SIM = {"day": 0}
FUTURE_VOL = 0.012


def shift_weekdays(d, k: int):
    while k > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            k -= 1
    return d


def _prev_weekdays(end_exclusive: datetime, n: int) -> list[datetime]:
    days, d = [], end_exclusive.date() - timedelta(days=1)
    while len(days) < n:
        if d.weekday() < 5:
            days.append(d)
        d -= timedelta(days=1)
    return [datetime.combine(x, time(15, 30), IST).astimezone(timezone.utc) for x in reversed(days)]


class MockAdapter:
    mode = "mock"

    def __init__(self, seed: int = 42, regime: str = "neutral", stale: bool = False,
                 preset: str | None = None, clock: datetime | None = None):
        self.seed = seed
        self.preset_id = preset
        self.preset = PRESETS.get(preset) if preset else None
        self.regime = (self.preset or {}).get("regime", regime)
        self.stale_s = (self.preset or {}).get("stale_s", 300 if stale else 0)
        if clock is None and self.preset and self.preset.get("clock_ist"):
            hh, mm = map(int, self.preset["clock_ist"].split(":"))
            base = default_clock().astimezone(IST)
            clock = base.replace(hour=hh, minute=mm, second=0).astimezone(timezone.utc)
        self._clock = clock
        self._closes: dict[tuple[str, int], float] = {}

    # ---- clock ----
    def base_now(self) -> datetime:
        return self._clock or default_clock()

    @property
    def day(self) -> int:
        return SIM["day"]

    def now(self) -> datetime:
        base = self.base_now()
        if not self.day:
            return base
        b = base.astimezone(IST)
        return datetime.combine(shift_weekdays(b.date(), self.day), b.timetz()).astimezone(timezone.utc)

    def session(self):
        return weekday_session(self.now())

    def _session_date(self, k: int):
        return shift_weekdays(self.base_now().astimezone(IST).date(), k)

    def _overlay(self, symbol: str) -> dict:
        if self.preset and self.preset["symbol"] == symbol:
            return self.preset["chart"]
        # Global overlays: preset symbols keep their preset chart in every mock run so prices stay consistent
        for p in PRESETS.values():
            if p["symbol"] == symbol:
                return p["chart"]
        return {}

    # ---- candles ----
    def daily_candles(self, symbol: str, days: int = 365) -> pd.DataFrame:
        self._check(symbol)
        n = 260
        rng = np.random.default_rng(_seed(self.seed, symbol, "daily"))
        rets = rng.normal(0.0004, 0.015, n)
        ov = self._overlay(symbol)
        if ov.get("drift_60d"):
            rets[-60:] += ov["drift_60d"]
        closes = BASE_PRICES[symbol] * np.exp(np.cumsum(rets) - np.sum(rets))  # last close == base price
        opens = np.r_[closes[0], closes[:-1]] * (1 + rng.normal(0, 0.004, n))
        highs = np.maximum(opens, closes) * (1 + np.abs(rng.normal(0, 0.006, n)))
        lows = np.minimum(opens, closes) * (1 - np.abs(rng.normal(0, 0.006, n)))
        vol = BASE_VOLUME[symbol] * rng.lognormal(0, 0.25, n)
        spikes = rng.random(n) < 0.05
        vol[spikes] *= rng.uniform(2, 4, spikes.sum())
        ts = _prev_weekdays(self.base_now(), n)
        df = pd.DataFrame({"timestamp": pd.to_datetime(ts, utc=True), "open": opens.round(2), "high": highs.round(2),
                           "low": lows.round(2), "close": closes.round(2), "volume": vol.round(0)})
        # sessions the simulator has already completed (day 0 .. day-1)
        extra = []
        for j in range(self.day):
            f = self._day_frame(symbol, j, SESSION_MINUTES)
            extra.append({"timestamp": pd.Timestamp(datetime.combine(self._session_date(j), time(15, 30), IST)).tz_convert("UTC"),
                          "open": f["open"].iloc[0], "high": f["high"].max(), "low": f["low"].min(),
                          "close": f["close"].iloc[-1], "volume": f["volume"].sum()})
        if extra:
            df = pd.concat([df, pd.DataFrame(extra)], ignore_index=True)
        return df.tail(min(days, len(df))).reset_index(drop=True)

    def _close(self, symbol: str, k: int) -> float:
        """Session close of simulated day k. Day 0 = base session. Demo presets follow their SCRIPTED aftermath
        (daily % moves); every other day/stock is a seeded random walk."""
        key = (symbol, k)
        if key not in self._closes:
            if k == 0:
                self._closes[key] = float(self._day_frame(symbol, 0, SESSION_MINUTES)["close"].iloc[-1])
            else:
                script = self._overlay(symbol).get("aftermath", [])
                if k <= len(script):
                    r = float(np.log(1 + script[k - 1] / 100))
                else:
                    r = np.random.default_rng(_seed(self.seed, symbol, "future", k)).normal(0.0004, FUTURE_VOL)
                self._closes[key] = round(self._close(symbol, k - 1) * float(np.exp(r)), 2)
        return self._closes[key]

    def intraday_candles(self, symbol: str) -> pd.DataFrame:
        self._check(symbol)
        clock_ist = self.now().astimezone(IST)
        open_dt = datetime.combine(clock_ist.date(), SESSION_OPEN, IST)
        elapsed = int((clock_ist - open_dt).total_seconds() // 60)
        c = max(1, min(SESSION_MINUTES, elapsed))
        return self._day_frame(symbol, self.day, c).iloc[:c].reset_index(drop=True)

    def _day_frame(self, symbol: str, k: int, c: int) -> pd.DataFrame:
        """Full 1-minute session for simulated day k (c = clock minute, used to pin day 0's preset move)."""
        rng = np.random.default_rng(_seed(self.seed, symbol, "intraday") if k == 0
                                    else _seed(self.seed, symbol, "intraday", k))
        prev_close = BASE_PRICES[symbol] if k == 0 else self._close(symbol, k - 1)
        open_dt = datetime.combine(self._session_date(k), SESSION_OPEN, IST)
        gap = rng.normal(0, 0.004)
        w = np.cumsum(rng.normal(0, 0.0008 if k == 0 else 0.0004, SESSION_MINUTES))
        ov = self._overlay(symbol)
        logp = gap + w
        t = np.arange(SESSION_MINUTES)
        if k == 0 and "today_pct" in ov:  # bend the path so the price at the clock minute hits the preset move
            target = np.log(1 + ov["today_pct"] / 100)
            logp = logp + (target - logp[c - 1]) * np.minimum(1.0, t / max(c - 1, 1))
        elif k > 0:  # bridge to the simulated session close
            target = np.log(self._close(symbol, k) / prev_close)
            logp = logp + (target - logp[-1]) * t / (SESSION_MINUTES - 1)
        close = prev_close * np.exp(logp)
        open_ = np.r_[prev_close * np.exp(gap), close[:-1]]
        high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.0005, SESSION_MINUTES)))
        low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.0005, SESSION_MINUTES)))
        shape = 1.6 - np.sin(np.linspace(0, np.pi, SESSION_MINUTES))  # U-shaped intraday volume
        vol = BASE_VOLUME[symbol] / SESSION_MINUTES * shape / shape.mean() * ov.get("vol_mult", 1.0)
        vol = vol * rng.lognormal(0, 0.3, SESSION_MINUTES)
        ts = [open_dt + timedelta(minutes=i) for i in range(SESSION_MINUTES)]
        return pd.DataFrame({"timestamp": pd.to_datetime(ts).tz_convert("UTC"), "open": open_.round(2),
                             "high": high.round(2), "low": low.round(2), "close": close.round(2),
                             "volume": vol.round(0)})

    # ---- quotes ----
    def ltp(self, symbols: list[str]) -> dict[str, Quote]:
        out = {}
        for s in symbols:
            df = self.intraday_candles(s)
            stale = self.stale_s if (self.preset is None or self.preset["symbol"] == s) else 0
            prev = BASE_PRICES[s] if self.day == 0 else self._close(s, self.day - 1)
            out[s] = Quote(symbol=s, last_price=float(df["close"].iloc[-1]), prev_close=prev,
                           volume=float(df["volume"].sum()), as_of=self.now() - timedelta(seconds=stale))
        return out

    # ---- news / filings ----
    def news(self, symbols: list[str]) -> list[NewsItem]:
        items = []
        now = self.now()
        for s in symbols:
            self._check(s)
            rng = np.random.default_rng(_seed(self.seed, s, "news"))
            name = instruments.info(s).get("display_name") or instruments.info(s)["name"].title()
            for k in rng.choice(len(NEWS_TEMPLATES), 1, replace=False):
                headline = NEWS_TEMPLATES[k].format(name=name, p=int(rng.integers(6, 28)),
                                                    o=int(rng.integers(4, 60)) * 100)
                items.append(NewsItem(source="mock_news", symbol=s, headline=headline,
                                      body=f"[MOCK] {headline}.", url=f"mock://news/{s}/{k}",
                                      published_at=now - timedelta(hours=float(rng.uniform(2, 70)))))
        return sorted(items, key=lambda x: x.published_at, reverse=True)

    def filings(self) -> list[NewsItem]:
        return nse_rss.fetch_filings()  # real public NSE RSS in every mode

    # ---- fundamentals / macro ----
    def key_ratios(self, symbol: str) -> dict:
        self._check(symbol)
        sec = SECTOR_RATIOS[instruments.sector(symbol)]
        return {k: {"company_value": v, "sector_value": sec[k]} for k, v in KEY_RATIOS[symbol].items()}

    def market_context(self) -> MarketContext:
        return MarketContext(**REGIMES[self.regime], as_of=self.now())

    @staticmethod
    def _check(symbol: str) -> None:
        if symbol not in BASE_PRICES:
            raise DataUnavailable(f"mock has no data for {symbol}")


def preset_events(clock: datetime | None = None) -> list[tuple[str, NewsItem]]:
    """The demo event presets as NewsItems (preset_id, item)."""
    now = clock or default_clock()
    out = []
    for pid, p in PRESETS.items():
        out.append((pid, NewsItem(source="mock_preset", symbol=p["symbol"], headline=p["headline"],
                                  body=p["body"], url=f"mock://preset/{pid}",
                                  published_at=now - timedelta(minutes=4))))
    return out
