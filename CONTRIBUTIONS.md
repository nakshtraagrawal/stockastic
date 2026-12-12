# Team Contributions

**Project:** STOCKASTIC: An Adversarial Multi-Agent System for Financial Decision Intelligence
**Course:** Artificial Intelligence (2415E552), Dept. of ISE, M.S. Ramaiah Institute of Technology, 2026–27
**Team:** Nakshtra Agrawal, Aditya Mishra, Daniyal Rangwala

## How to read the git history

The code was written on **one shared laptop**, so most commits are under Nakshtra Agrawal's account
(`nakshtraagrawal`), whoever did the work. These commits are under the other members' own accounts:

| Commit | Account | Content |
|---|---|---|
| `72c5088` | Daniyal Rangwala | Shared LLM helper (`backend/app/agents/llm.py`) |
| `c844016` | adimishra4115 (Aditya Mishra) | Chart indicators (`backend/app/engine/chart.py`, `backend/tests/test_chart.py`) |
| `84aab50` | Daniyal Rangwala | Agent evaluation script and results (`backend/scripts/eval_agents.py`, `backend/data/eval/results.csv`) |
| [FIX COMMIT HASH] | adimishra4115 (Aditya Mishra) | Fix for the paper broker's concurrent cash-update race, with a concurrent-buy test |

The member-by-member split below is **the team's own account** of who did what. For each item it gives the
files and, where one exists, the commit that introduced them. Git authorship alone does not show it.
Each member is prepared to explain their own modules in the viva. No commit history has been rewritten,
backdated or re-attributed.

Some commits mix work from more than one member, because they were made from the shared laptop at the end
of a working session. These are marked *(shared commit)*.

---

## Daniyal Rangwala: AI agents and LLM layer

| Work | Files | Commit(s) |
|---|---|---|
| Provider-agnostic LLM helper (Groq / Ollama / Anthropic), JSON extraction, usage logging | `backend/app/agents/llm.py` | `72c5088` (own account) |
| Schema validation of every agent output, one retry with the error appended, fail-closed `AgentOutputInvalid` | `backend/app/agents/schemas.py`, `backend/app/agents/runner.py` | `383b6e8` |
| News Analyst agent and prompt | `backend/app/agents/news.py`, `backend/prompts/news.md` | `554c49b` |
| Context Analyst agent and prompt | `backend/app/agents/context.py`, `backend/prompts/context.md` | `09598fc` |
| Decision Agent and prompt | `backend/app/agents/decision.py`, `backend/prompts/decision.md` | `290e2df` |
| Risk Critic agent and adversarial prompt | `backend/app/agents/critic.py`, `backend/prompts/critic.md` | `978cfdb` |
| Plain-English "explain" agent and prompt | `backend/app/agents/explain.py`, `backend/prompts/explain.md` | `e627669` *(shared commit)* |
| Agent test script on simulation presets | `backend/scripts/try_agents.py` | `19d63b6` *(shared commit)* |
| Agent evaluation: 10 live Groq runs (5 synthetic events × 2) measuring first-try schema validity, retries, latency, tokens and decision consistency | `backend/scripts/eval_agents.py`, `backend/data/eval/results.csv` | `84aab50` (own account) |

## Aditya Mishra: market data and technical analysis

| Work | Files | Commit(s) |
|---|---|---|
| Chart engine: Wilder RSI-14, SMA 20/50/200, MACD 12/26/9, ATR-14, volume ratio, trend, overbought/oversold; unit tests | `backend/app/engine/chart.py`, `backend/tests/test_chart.py` | `c844016` (own account) |
| 15-stock universe built from the Upstox instrument master | `backend/scripts/build_universe.py`, `backend/app/data/instruments.py`, `backend/app/config/universe.json` | `f02af51` |
| NSE corporate announcements RSS feed, filtered to the universe | `backend/app/data/nse_rss.py` | `b9b157e` |
| Market hours and after-market orders (AMO) that fill at the next open, with an opening-gap guard; tests | AMO logic in `backend/app/engine/broker.py` (`queue_amo`, `process_amo`), session handling in `backend/app/engine/rulebook.py` and `pipeline.py`, `backend/tests/test_amo.py` | `3e64cc1` *(touches modules owned by Nakshtra)* |
| Recording real-market scenarios (TCS rally, L&T results, Maruti miss, HDFC stale news) | `backend/scripts/record_scenario.py`, `backend/data/scenarios/real_*.json` | `19d63b6` *(shared commit)* |
| Fix for a lost-update race on paper cash when two pipeline runs fill at the same moment: a `threading.Lock` around the cash/position read-modify-write, plus a concurrent-buy test | `backend/app/engine/broker.py`, `backend/tests/test_broker.py` | [FIX COMMIT HASH] (own account) |

## Nakshtra Agrawal: system integration, rules engine and frontend

| Work | Files | Commit(s) |
|---|---|---|
| Project setup, spec and env template | `CLAUDE.md`, `.env.example` | `7a98bb1` |
| FastAPI app, settings, health check | `backend/app/main.py`, `backend/app/settings.py` | `7ab978f` |
| SQLite schema and sessions | `backend/app/db/models.py`, `backend/app/db/session.py` | `95d2d58` |
| Market data interface and cache | `backend/app/data/base.py`, `backend/app/data/cache.py` | `afb5eaf` |
| Replay and recording adapters | `backend/app/data/replay.py` | `38af4fa` |
| Seeded synthetic ("fake") market, adapter factory, data check script | `backend/app/data/mock.py`, `backend/app/data/factory.py`, `backend/scripts/verify_data.py` | `c2eb3c2` |
| Upstox integration and contract tests against sample responses | `backend/app/data/upstox.py`, `backend/tests/test_upstox_contract.py`, `backend/tests/fixtures/upstox/` | `3e0e6dd`, `94cd5d6` |
| Rulebook R1–R13 (pure Python) and one test per rule | `backend/app/engine/rulebook.py`, `backend/app/config/rulebook.v1.json`, `backend/tests/test_rulebook.py` | `c356a0d`, `fee60af` |
| Paper broker: fills, charges, stops, targets, time-stops | `backend/app/engine/broker.py`, `backend/tests/test_broker.py` | `5acc40f` |
| Guard test: no real broker order endpoints anywhere | `backend/tests/test_no_real_orders.py` | `354aca0` |
| Pipeline orchestration, event to paper order, live-progress stream | `backend/app/engine/pipeline.py`, `backend/app/engine/ingest.py`, `backend/app/engine/whatif.py`, `backend/app/engine/stream.py` | `b0b7fd8` |
| API usage tracking | `backend/app/data/usage.py` | `d4be03a` |
| API routes, Server-Sent Events endpoint, background jobs, runtime mode switch | `backend/app/api/routes.py`, `backend/app/scheduler.py`, `backend/app/runtime.py`, `backend/scripts/go_live_check.py` | `e627669` |
| Demo scenarios, replay test, simulator test | `backend/data/scenarios/demo_*.json`, `backend/tests/test_replay_pipeline.py`, `backend/tests/test_simulator.py` | `19d63b6` *(shared commit)* |
| Next.js frontend: terminal, watchlist, charts, live analysis, journal, audit trail, portfolio, risk pages | `frontend/` | `7c457ae`, `07e925d` |
| Run scripts and README | `run.sh`, `run.ps1`, `README.md` | `a2f56c8` |
| Pull-request merges #1–#7 | — | `031a7b0`, `b2781a2`, `4221ccb`, `d315e8c`, `8c63531`, `7adc1e1`, `6074e74` |

## Project report

Drafting of the report was AI-assisted (Claude, Anthropic). Each member reviewed and revised their own chapters:

| Member | Chapters reviewed and revised |
|---|---|
| Daniyal Rangwala | Chapter 3 (Methodology), Chapter 4 (System Design and Implementation) |
| Aditya Mishra | Chapter 2 (Literature Review), Chapter 5 (Results and Discussion) |
| Nakshtra Agrawal | Chapter 1 (Introduction), Chapter 6 (Conclusion), Appendices |

Daniyal Rangwala made the final edit. Report commits are pushed from Daniyal's account. Each commit message
names the member who reviewed that part.
