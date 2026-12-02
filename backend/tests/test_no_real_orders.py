"""Guard: no code path may reference a real broker order / portfolio / funds endpoint."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORBIDDEN = [
    r"/order/place", r"/order/modify", r"/order/cancel", r"/v\d/order", r"place_order", r"placeorder",
    r"/portfolio/long-term-holdings", r"/portfolio/short-term-positions", r"/user/get-funds",
    r"funds-and-margin", r"upstox_client", r"kiteconnect", r"/orders/regular",
]


def test_no_broker_order_endpoints_anywhere():
    hits = []
    for p in list((ROOT / "app").rglob("*.py")) + list((ROOT / "scripts").rglob("*.py")):
        text = p.read_text(encoding="utf-8").lower()
        for pat in FORBIDDEN:
            if re.search(pat, text):
                hits.append(f"{p.relative_to(ROOT)}: {pat}")
    assert not hits, f"Real-broker endpoint references found: {hits}"


def test_upstox_adapter_is_get_only():
    text = (ROOT / "app" / "data" / "upstox.py").read_text(encoding="utf-8")
    assert not re.search(r"\.(post|put|delete|patch)\(", text)
