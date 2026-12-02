"""Replay scenarios run end-to-end (cached LLM outputs, no network) and reproduce their recorded outcome."""
import json

import pytest

from app.data.replay import list_scenarios
from app.settings import get_settings


@pytest.fixture(autouse=True)
def fast():
    get_settings().stage_delay_s = 0


@pytest.mark.parametrize("sc", [s["id"] for s in list_scenarios()])
def test_scenario_reproduces_outcome(db, sc):
    from app.db.models import Decision
    from app.engine import pipeline, stream
    did = pipeline.start_run(scenario_id=sc, background=False)
    with db.session_scope() as s:
        d = s.get(Decision, did)
        expected = next(x for x in list_scenarios() if x["id"] == sc)["expected"]
        assert d.final == expected, d.reason
        stages = [m["stage"] for m in json.loads(d.stages_json)]
    assert stages[0] == "news" and stages[-1] == "done"
    assert stages[:-1] == ["news", "chart", "context", "decision", "critic", "rulebook", "order"]
    assert stream.get(did)["done"]


def test_required_demo_outcomes_exist():
    assert {"APPROVE", "REDUCE", "REJECT"} <= {s["expected"] for s in list_scenarios()}


def test_invalid_agent_output_fails_closed(db, monkeypatch):
    from app.agents import runner
    from app.agents.llm import LLMResult
    from app.data.mock import MockAdapter
    from app.db.models import Decision, Event
    from app.engine import pipeline
    from app.data.base import NewsItem
    from datetime import datetime, timezone

    calls = []

    def bad_llm(*a, **k):
        calls.append(1)
        return LLMResult(text='{"nope": 1}', provider="fake", model="fake", latency_ms=1)
    monkeypatch.setattr(runner, "llm", bad_llm)
    with db.session_scope() as s:
        ev = Event(source="mock_preset", symbol="INFY", headline="x", body="", url="mock://preset/approve",
                   published_at=datetime.now(timezone.utc).replace(tzinfo=None), hash="h1")
        s.add(ev)
        s.flush()
        eid = ev.id
    did = pipeline.start_run(event_id=eid, background=False)
    with db.session_scope() as s:
        d = s.get(Decision, did)
        assert d.final == "NO_TRADE" and d.reason.startswith("AGENT_OUTPUT_INVALID")
    assert len(calls) == 2  # one retry, then fail closed
