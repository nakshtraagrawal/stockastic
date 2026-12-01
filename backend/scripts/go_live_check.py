"""Go-live readiness: call every Upstox method once for 2 stocks and print PASS/FAIL.

Usage (from backend/): python scripts/go_live_check.py
Requires UPSTOX_ANALYTICS_TOKEN in .env. Forces DATA_MODE=live for this process only.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DATA_MODE"] = "live"

from app.settings import get_settings  # noqa: E402

SYMS = ["RELIANCE", "INFY"]


def main():
    s = get_settings()
    s.data_mode = "live"
    if not s.upstox_analytics_token:
        print("FAIL  UPSTOX_ANALYTICS_TOKEN missing: paste it into .env (Upstox Developer Apps -> Analytics tab).")
        sys.exit(1)
    from app.data.upstox import UpstoxAdapter
    a = UpstoxAdapter(s.upstox_analytics_token)
    checks = {
        "LTP v3": lambda: a.ltp(SYMS),
        "Historical candles v3 (daily)": lambda: {x: len(a.daily_candles(x, 365)) for x in SYMS},
        "Intraday candles v3": lambda: {x: len(a.intraday_candles(x)) for x in SYMS},
        "News": lambda: len(a.news(SYMS)),
        "Key ratios": lambda: {x: list(a.key_ratios(x)) for x in SYMS},
        "Market context (FII, DII, VIX, Nifty)": lambda: a.market_context(),
        "NSE filings RSS": lambda: len(a.filings()),
    }
    failed = 0
    for name, fn in checks.items():
        try:
            out = fn()
            print(f"PASS  {name}: {str(out)[:160]}")
        except Exception as exc:
            failed += 1
            print(f"FAIL  {name}: {type(exc).__name__}: {exc}")
    if failed:
        print(f"\n{failed} endpoint(s) failed. Fix UpstoxAdapter before going live.")
        sys.exit(1)


if __name__ == "__main__":
    main()
