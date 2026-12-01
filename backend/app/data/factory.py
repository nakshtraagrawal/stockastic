"""The only place that knows which data mode is active."""
from __future__ import annotations

import logging
from functools import lru_cache

from app.data.mock import PRESETS, MockAdapter
from app.data.replay import ReplayAdapter, load_scenario
from app.settings import get_settings

log = logging.getLogger(__name__)


def data_mode() -> str:
    return get_settings().data_mode


@lru_cache
def get_adapter():
    s = get_settings()
    if s.data_mode == "live":
        from app.data.upstox import UpstoxAdapter
        return UpstoxAdapter(s.upstox_analytics_token)  # raises if token missing (fail fast)
    if s.data_mode == "replay":
        return ReplayAdapter(load_scenario(s.replay_scenario))
    if s.data_mode == "mock":
        return MockAdapter(seed=s.mock_seed, regime=s.mock_regime, stale=s.mock_stale_data)
    raise RuntimeError(f"Unknown DATA_MODE={s.data_mode!r} (use mock | live | replay)")


def adapter_for_event(source: str, url: str | None):
    """Adapter for a pipeline run on an event. Mock presets get their own preset-tuned MockAdapter."""
    s = get_settings()
    if s.data_mode == "mock" and source == "mock_preset" and url and url.startswith("mock://preset/"):
        pid = url.rsplit("/", 1)[-1]
        if pid in PRESETS:
            return MockAdapter(seed=s.mock_seed, preset=pid)
    return get_adapter()


def adapter_for_scenario(scenario_id: str) -> ReplayAdapter:
    return ReplayAdapter(load_scenario(scenario_id))


def source_label_hint(source: str, url: str | None) -> str | None:
    """Optional credibility hint for an event's source (e.g. a mock preset's declared source)."""
    if source == "mock_preset" and url:
        p = PRESETS.get(url.rsplit("/", 1)[-1])
        return p.get("source_label") if p else None
    return {"nse_filing": "official_filing", "upstox_news": "major_media"}.get(source)


def banner() -> str:
    m = data_mode().upper()
    line = "=" * 60
    return f"\n{line}\n  STOCKASTIC DATA MODE: {m}\n{line}"
