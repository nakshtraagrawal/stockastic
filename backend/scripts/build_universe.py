"""Build app/config/universe.json from the public Upstox NSE instrument master (no auth needed).

Usage: python scripts/build_universe.py
"""
import gzip
import json
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.settings import CONFIG_DIR  # noqa: E402

MASTER_URL = "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz"

SECTORS = {
    "RELIANCE": "Energy",
    "TCS": "IT", "INFY": "IT", "HCLTECH": "IT",
    "HDFCBANK": "Banking", "ICICIBANK": "Banking", "SBIN": "Banking", "AXISBANK": "Banking",
    "BHARTIARTL": "Telecom",
    "ITC": "FMCG", "HINDUNILVR": "FMCG",
    "MARUTI": "Auto", "M&M": "Auto",
    "LT": "Infra",
    "SUNPHARMA": "Pharma",
}
DISPLAY = {
    "RELIANCE": "Reliance Industries", "TCS": "Tata Consultancy Services", "INFY": "Infosys",
    "HCLTECH": "HCL Technologies", "HDFCBANK": "HDFC Bank", "ICICIBANK": "ICICI Bank",
    "SBIN": "State Bank of India", "AXISBANK": "Axis Bank", "BHARTIARTL": "Bharti Airtel", "ITC": "ITC",
    "HINDUNILVR": "Hindustan Unilever", "MARUTI": "Maruti Suzuki", "M&M": "Mahindra & Mahindra",
    "LT": "Larsen & Toubro", "SUNPHARMA": "Sun Pharmaceutical",
}
INDICES = {"NIFTY50": "Nifty 50", "INDIAVIX": "India VIX"}


def main() -> None:
    print(f"Downloading {MASTER_URL} ...")
    r = httpx.get(MASTER_URL, timeout=120, follow_redirects=True)
    r.raise_for_status()
    records = json.loads(gzip.decompress(r.content))
    print(f"{len(records)} instruments in master")

    stocks = []
    for sym, sector in SECTORS.items():
        match = [x for x in records if x.get("segment") == "NSE_EQ" and x.get("trading_symbol") == sym
                 and x.get("instrument_type") == "EQ"]
        if not match:
            raise SystemExit(f"Symbol {sym} not found in instrument master")
        x = match[0]
        stocks.append({"symbol": sym, "name": x["name"], "display_name": DISPLAY[sym], "isin": x["isin"],
                       "instrument_key": x["instrument_key"], "sector": sector})

    indices = {}
    idx_records = [x for x in records if x.get("segment") == "NSE_INDEX"]
    for code, label in INDICES.items():
        m = [x for x in idx_records
             if x.get("name", "").lower() == label.lower() or x.get("trading_symbol", "").lower() == label.lower()]
        if not m:
            raise SystemExit(f"Index {label} not found")
        indices[code] = {"name": m[0]["name"], "instrument_key": m[0]["instrument_key"]}

    out = {"stocks": stocks, "indices": indices}
    path = CONFIG_DIR / "universe.json"
    path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    for s in stocks:
        print(f"  {s['symbol']:<11} {s['instrument_key']:<22} {s['sector']:<8} {s['name']}")
    print(f"  indices: {indices}")
    print(f"Wrote {path}")


if __name__ == "__main__":
    main()
