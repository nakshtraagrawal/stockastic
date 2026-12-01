"""Universe lookup helpers (backed by config/universe.json built from the Upstox instrument master)."""
import json
import re
from functools import lru_cache

from app.settings import CONFIG_DIR


@lru_cache
def universe() -> dict:
    return json.loads((CONFIG_DIR / "universe.json").read_text(encoding="utf-8"))


def stocks() -> list[dict]:
    return universe()["stocks"]


def symbols() -> list[str]:
    return [s["symbol"] for s in stocks()]


def info(symbol: str) -> dict:
    for s in stocks():
        if s["symbol"] == symbol:
            return s
    raise KeyError(f"{symbol} not in universe")


def by_instrument_key(key: str) -> dict | None:
    for s in stocks():
        if s["instrument_key"] == key:
            return s
    return None


def sector(symbol: str) -> str:
    return info(symbol)["sector"]


def peers(symbol: str) -> list[str]:
    sec = sector(symbol)
    return [s["symbol"] for s in stocks() if s["sector"] == sec and s["symbol"] != symbol]


def index_key(code: str) -> str:
    return universe()["indices"][code]["instrument_key"]


_SUFFIX = re.compile(r"\b(limited|ltd|the|company|co|corporation|india)\b\.?")


def _norm(name: str) -> str:
    name = name.lower().replace("&", " and ")
    name = _SUFFIX.sub(" ", name)
    return re.sub(r"[^a-z0-9]+", " ", name).strip()


# Extra names/aliases seen in headlines (e.g. NSE RSS uses full legal names)
_ALIASES = {
    "M&M": ["mahindra and mahindra", "mahindra mahindra", "m and m"],
    "LT": ["larsen and toubro", "larsen toubro", "l and t"],
    "BHARTIARTL": ["bharti airtel", "airtel"],
    "HINDUNILVR": ["hindustan unilever", "hul"],
    "SUNPHARMA": ["sun pharmaceutical industries", "sun pharmaceutical", "sun pharma"],
    "HDFCBANK": ["hdfc bank"],
    "ICICIBANK": ["icici bank"],
    "AXISBANK": ["axis bank"],
    "SBIN": ["state bank of", "sbi"],
    "TCS": ["tata consultancy services", "tata consultancy", "tcs"],
    "INFY": ["infosys"],
    "HCLTECH": ["hcl technologies", "hcl tech", "hcltech"],
    "RELIANCE": ["reliance industries", "ril"],
    "MARUTI": ["maruti suzuki", "maruti"],
    "ITC": ["itc"],
}


def match_company(text: str, exact: bool = False) -> str | None:
    """Map a company name (exact=True, e.g. NSE RSS title) or a free-text headline to a universe symbol."""
    n = _norm(text)
    t = f" {n} "
    for s in stocks():
        candidates = [_norm(s["name"]), _norm(s.get("display_name", ""))] + _ALIASES.get(s["symbol"], [])
        for c in candidates:
            if not c:
                continue
            if exact:
                # exact legal-name match only: "ITC Hotels" is not ITC, and
                # "Mahindra & Mahindra Financial Services" is not M&M
                if n == c:
                    return s["symbol"]
            elif f" {c} " in t:
                return s["symbol"]
    return None
