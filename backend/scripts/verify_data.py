"""Print all 7 data sections from whichever adapter DATA_MODE selects.

Usage (from backend/): python scripts/verify_data.py [SYMBOL]
"""
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.data import instruments  # noqa: E402
from app.data.factory import banner, get_adapter  # noqa: E402

IST = ZoneInfo("Asia/Kolkata")


def section(title, fn):
    print(f"\n--- {title} ---")
    try:
        fn()
    except Exception as exc:
        print(f"  FAILED: {type(exc).__name__}: {exc}")


def main():
    sym = sys.argv[1] if len(sys.argv) > 1 else "RELIANCE"
    print(banner())
    a = get_adapter()
    print(f"market clock: {a.now().astimezone(IST):%a %d-%b-%Y %H:%M:%S IST}")

    def ltp():
        for s, q in a.ltp([sym, "TCS", "HDFCBANK"]).items():
            print(f"  {s:<10} Rs {q.last_price:>10,.2f}  chg {q.pct_change or 0:+.2f}%  as_of {q.as_of.astimezone(IST):%H:%M:%S}")

    def candles():
        d = a.daily_candles(sym, 365)
        print(f"  daily: {len(d)} bars, {d.timestamp.iloc[0].date()} -> {d.timestamp.iloc[-1].date()}, last close {d.close.iloc[-1]}")
        i = a.intraday_candles(sym)
        print(f"  intraday: {len(i)} 1-min bars, last {i.timestamp.iloc[-1].astimezone(IST):%H:%M} close {i.close.iloc[-1]}")

    def news():
        for n in a.news([sym])[:5]:
            print(f"  [{n.source}] {n.published_at.astimezone(IST):%d-%b %H:%M} {n.headline}")

    def ratios():
        for k, v in a.key_ratios(sym).items():
            print(f"  {k:<10} company {v['company_value']:<8} sector {v['sector_value']}")

    def ctx():
        m = a.market_context()
        print(f"  FII net Rs {m.fii_net_cr} cr | DII net Rs {m.dii_net_cr} cr")
        print(f"  India VIX {m.india_vix} | Nifty {m.nifty_pct_change}%")

    def filings():
        f = a.filings()
        if not f:
            print("  none matching the universe right now (or NSE RSS unreachable)")
        for n in f[:8]:
            print(f"  {n.symbol:<10} {n.published_at.astimezone(IST):%d-%b %H:%M} {n.headline[:110]}")

    section(f"1. LTP", ltp)
    section(f"2. Candles ({sym})", candles)
    section(f"3. News ({sym})", news)
    section(f"4. Key ratios ({sym})", ratios)
    section("5+6. FII/DII, VIX, Nifty", ctx)
    section("7. NSE filings (real RSS)", filings)
    print(f"\nuniverse: {len(instruments.symbols())} stocks")


if __name__ == "__main__":
    main()
