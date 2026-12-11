"""Evaluate the 4 LLM agents on the synthetic (mock) market events.

Each event is run through the full pipeline TWICE. For every agent call we record:
  - valid_first_try : the agent's first answer passed Pydantic validation
  - retry_needed    : the first answer was invalid (or the call failed) and the one retry was used
  - latency_ms, tokens_in / tokens_out / tokens_total
  - key_output      : the agent's main label (e.g. news sentiment, decision action)
and per event whether the FINAL decision (APPROVE/REDUCE/REJECT/NO_TRADE) is the same on both runs.

Results -> backend/data/eval/results.csv, plus a summary table on screen.

Usage (from backend/):
    .venv/bin/python scripts/eval_agents.py              # 10 runs = 5 events x 2
    .venv/bin/python scripts/eval_agents.py --runs 6     # 3 events x 2

Always uses DATA_MODE=mock and LLM_PROVIDER=groq (GROQ_API_KEY comes from .env).
Uses a separate database (data/eval/eval_mock.db) so your normal mock portfolio is never touched.
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
from collections import defaultdict
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
EVAL_DIR = BACKEND / "data" / "eval"
EVAL_DIR.mkdir(parents=True, exist_ok=True)

# Must be set before any app module reads the settings (environment variables beat .env).
os.environ["DATA_MODE"] = "mock"
os.environ["LLM_PROVIDER"] = "groq"
os.environ["DATABASE_URL"] = f"sqlite:///{(EVAL_DIR / 'eval_mock.db').as_posix()}"

sys.path.insert(0, str(BACKEND))
from sqlalchemy import select  # noqa: E402

from app.agents import runner  # noqa: E402
from app.data.factory import get_adapter  # noqa: E402
from app.data.mock import preset_events  # noqa: E402
from app.db.models import Decision, Event  # noqa: E402
from app.db.session import init_db, session_scope  # noqa: E402
from app.engine import broker, pipeline  # noqa: E402
from app.engine.ingest import _add  # noqa: E402
from app.settings import get_settings  # noqa: E402

AGENTS = ["news", "context", "decision", "critic"]
# Order matters: with the default 10 runs the first 5 events are used.
EVENT_ORDER = ["approve", "reduce", "reject", "no_trade", "rumour", "late_session"]
KEY_FIELDS = {
    "news": ("sentiment", "materiality"),
    "context": ("fundamental_view", "macro_view"),
    "decision": ("action", "size_pct_of_equity", "confidence"),
    "critic": ("verdict", "severity"),
}
CSV_COLUMNS = ["event", "symbol", "run", "decision_id", "agent", "model", "status", "valid_first_try",
               "retry_needed", "llm_calls", "latency_ms", "tokens_in", "tokens_out", "tokens_total",
               "key_output", "final_decision", "final_same_both_runs"]

# ---- Instrumentation (wraps existing code, changes nothing in the app) ------------------------------
_llm_calls = 0          # LLM calls made since the last agent finished
_captured: list = []    # AgentResult objects of the current pipeline run

_real_llm = runner.llm
_real_save = pipeline._save_agent


def _counting_llm(*args, **kwargs):
    global _llm_calls
    _llm_calls += 1     # counted before the call, so a call that errors still counts as an attempt
    return _real_llm(*args, **kwargs)


def _capturing_save(did, r):
    global _llm_calls
    _captured.append((r, _llm_calls))
    _llm_calls = 0
    _real_save(did, r)


runner.llm = _counting_llm            # run_agent looks up `llm` in its own module at call time
pipeline._save_agent = _capturing_save


def key_output(agent: str, out) -> str:
    if out is None:
        return ""
    d = out.model_dump()
    return " ".join(f"{k}={d.get(k)}" for k in KEY_FIELDS[agent])


def run_once(preset: str, run_no: int) -> list[dict]:
    """One full pipeline run on a fresh paper portfolio. Returns one row per agent."""
    global _llm_calls
    _captured.clear()
    _llm_calls = 0
    with session_scope() as s:
        broker.reset(s)  # independent runs: run 2 must not see run 1's position (R12 duplicate)
        ev = s.scalar(select(Event).where(Event.url == f"mock://preset/{preset}").order_by(Event.id.desc()))
        eid, symbol = ev.id, ev.symbol
    did = pipeline.start_run(event_id=eid, background=False)
    with session_scope() as s:
        d = s.get(Decision, did)
        final, reason = d.final, d.reason

    seen = {}
    for r, calls in _captured:
        ok = r.output is not None
        seen[r.agent] = {
            "model": r.model, "llm_calls": calls,
            "status": ("ok_first_try" if ok and calls == 1 else "ok_after_retry" if ok else "invalid"),
            "valid_first_try": ok and calls == 1,
            "retry_needed": calls > 1,
            "latency_ms": r.latency_ms, "tokens_in": r.tokens_in or 0, "tokens_out": r.tokens_out or 0,
            "key_output": key_output(r.agent, r.output),
        }
    rows = []
    for a in AGENTS:
        info = seen.get(a) or {"model": "", "llm_calls": 0, "status": "not_run", "valid_first_try": "",
                               "retry_needed": "", "latency_ms": "", "tokens_in": "", "tokens_out": "",
                               "key_output": ""}  # e.g. critic is skipped when Decision says NO_TRADE
        tt = (info["tokens_in"] + info["tokens_out"]) if info["status"] != "not_run" else ""
        rows.append({"event": preset, "symbol": symbol, "run": run_no, "decision_id": did, "agent": a,
                     **info, "tokens_total": tt, "final_decision": final})
    print(f"  run {run_no}: decision {did} -> {final:<8} ({reason})")
    return rows


def pct(n: int, d: int) -> str:
    return f"{100 * n / d:.0f}%" if d else "-"


def print_summary(rows: list[dict], same: dict[str, bool]) -> None:
    by_agent = defaultdict(list)
    for r in rows:
        if r["status"] != "not_run":
            by_agent[r["agent"]].append(r)

    print("\nPER AGENT")
    hdr = f"{'agent':<9}{'calls':>6}{'valid 1st':>11}{'retried':>9}{'invalid':>9}{'avg ms':>9}{'max ms':>9}" \
          f"{'avg tok':>9}{'total tok':>11}{'same label':>12}"
    print(hdr)
    print("-" * len(hdr))
    for a in AGENTS:
        rs = by_agent.get(a, [])
        n = len(rs)
        first = sum(1 for r in rs if r["valid_first_try"])
        retried = sum(1 for r in rs if r["retry_needed"])
        invalid = sum(1 for r in rs if r["status"] == "invalid")
        lat = [r["latency_ms"] for r in rs]
        tok = [r["tokens_total"] for r in rs]
        # label consistency: for events where this agent ran in both runs, did its key output match?
        pairs = defaultdict(dict)
        for r in rs:
            pairs[r["event"]][r["run"]] = r["key_output"].split(" ")[0]  # main label only (e.g. sentiment=)
        both = [p for p in pairs.values() if 1 in p and 2 in p]
        lab_same = sum(1 for p in both if p[1] == p[2])
        print(f"{a:<9}{n:>6}{pct(first, n):>11}{retried:>9}{invalid:>9}"
              f"{(sum(lat) // n if n else 0):>9}{(max(lat) if lat else 0):>9}"
              f"{(sum(tok) // n if n else 0):>9}{sum(tok):>11}{f'{lab_same}/{len(both)}':>12}")

    print("\nPER EVENT (same event, run twice)")
    print(f"{'event':<14}{'symbol':<11}{'run 1':<10}{'run 2':<10}same?")
    print("-" * 50)
    finals = defaultdict(dict)
    for r in rows:
        finals[(r["event"], r["symbol"])][r["run"]] = r["final_decision"]
    for (ev, sym), f in finals.items():
        print(f"{ev:<14}{sym:<11}{f.get(1, '-'):<10}{f.get(2, '-'):<10}{'yes' if same[ev] else 'NO'}")
    n_same = sum(same.values())
    print(f"\nFinal decision consistent on {n_same}/{len(same)} events ({pct(n_same, len(same))}).")
    total_calls = sum(r["llm_calls"] for r in rows if r["status"] != "not_run")
    total_tok = sum(r["tokens_total"] for r in rows if r["status"] != "not_run")
    print(f"Total LLM calls: {total_calls}   total tokens: {total_tok:,}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=int, default=10, help="total pipeline runs (2 per event, default 10)")
    args = ap.parse_args()

    s = get_settings()
    s.stage_delay_s = 0  # no UI animation pauses
    cap = s.max_pipeline_runs_per_day
    runs = args.runs - args.runs % 2
    if runs < 2:
        sys.exit("--runs must be at least 2 (each event is run twice)")
    if runs > cap:
        sys.exit(f"--runs {runs} is above MAX_PIPELINE_RUNS_PER_DAY={cap}; refusing to spend the Groq quota")
    presets = EVENT_ORDER[: runs // 2]
    if len(presets) < runs // 2:
        print(f"Only {len(EVENT_ORDER)} synthetic events exist; running {2 * len(presets)} runs.")

    print(f"STOCKASTIC agent eval | DATA_MODE={s.data_mode} LLM_PROVIDER={s.llm_provider} | "
          f"{len(presets)} events x 2 = {2 * len(presets)} runs (cap {cap}/day)")
    if s.data_mode != "mock" or s.llm_provider != "groq":
        sys.exit("eval must run with DATA_MODE=mock and LLM_PROVIDER=groq")
    if not s.groq_api_key:
        sys.exit("GROQ_API_KEY is missing in .env")

    init_db()
    with session_scope() as sess:
        adapter = get_adapter()
        for _, item in preset_events(adapter.now()):
            _add(sess, item)  # only the synthetic presets; no network calls

    rows: list[dict] = []
    for p in presets:
        print(f"\n[{p}]")
        for run_no in (1, 2):
            try:
                rows += run_once(p, run_no)
            except pipeline.RunCapExceeded as exc:
                print(f"Stopping: {exc}")
                break
        else:
            continue
        break

    same = {}
    for p in presets:
        f = {r["run"]: r["final_decision"] for r in rows if r["event"] == p}
        if 1 in f and 2 in f:
            same[p] = f[1] == f[2]
    for r in rows:
        r["final_same_both_runs"] = same.get(r["event"], "")

    out = EVAL_DIR / "results.csv"
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        w.writeheader()
        w.writerows(rows)

    print_summary(rows, same)
    print(f"\nSaved {len(rows)} rows -> {out.relative_to(BACKEND)}")


if __name__ == "__main__":
    main()
