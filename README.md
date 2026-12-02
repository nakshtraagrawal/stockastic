# STOCKASTIC

**An adversarial multi-agent system for financial decision intelligence on Indian stocks (NSE). Paper trading only.**
*AI debates the market. Rules decide the trade.*

When a market event happens (an NSE filing or a news story), four LLM agents and a deterministic chart engine analyse it from different angles. A Risk Critic argues against the proposed trade. Then a **pure-Python rulebook (R1 to R13)** makes the final call: APPROVE, REDUCE or REJECT. Approved trades fill on a self-built paper broker with virtual ₹10,00,000, and every run is saved as an explainable Decision Story (audit trail).

No real orders are ever placed. The only "broker" is our own paper engine.

---

## How it works

```
NSE filings RSS + Upstox news ──► Event ingestion ──► Data gathering (price, candles, ratios, FII/DII, VIX, Nifty)
                                                              │
                                                              ▼
                                          Chart engine (pandas, no LLM): RSI, SMA, MACD, ATR, trend
                                                              │
                 News Analyst ──► Context Analyst ──► Decision Agent ──► Risk Critic      (LLM agents)
                                                              │
                                     RULEBOOK R1-R13 (pure Python) ──► APPROVE / REDUCE / REJECT
                                                              │
                      Paper broker (fill now, or queue an after-market order at night) ──► SQLite
                                                              │
                                      FastAPI (REST + Server-Sent Events) ──► Next.js trading terminal
```

### The agents
| Step | Type | What it does |
|---|---|---|
| News Analyst | LLM | Classifies the event: type, sentiment, materiality, source credibility, whether it is already priced in |
| Technicals (chart engine) | Code | RSI 14, SMA 20/50/200, MACD cross, ATR %, relative volume, trend, overbought/oversold |
| Context Analyst | LLM | Valuation vs sector, FII/DII flows, India VIX, Nifty move, sector peers |
| Decision Agent | LLM | Proposes BUY / SELL (exit only) / NO_TRADE with size, stop-loss, target and holding period |
| Risk Critic | LLM | Adversarial: looks for reasons the trade is wrong; agrees, asks for a smaller size, or rejects |
| Rulebook | Code | 13 fixed rules make the final decision (below) |

Every LLM output is validated with a Pydantic schema. An invalid answer is retried once with the error attached; a second failure, any exception, or missing data ends in `NO_TRADE` with the reason recorded (fail closed).

### The rulebook (`backend/app/engine/rulebook.py`, config `app/config/rulebook.v1.json`)
| ID | Rule | Limit | Outcome |
|---|---|---|---|
| R1 | Max position size | 2% of equity | MODIFY |
| R2 | Max sector exposure | 10% | MODIFY / FAIL |
| R3 | Min cash buffer | 10% stays cash | MODIFY / FAIL |
| R4 | Max open positions | 5 | FAIL |
| R5 | Stop-loss required | 1%-8% | FAIL |
| R6 | Price freshness | quote ≤ 60 s old | FAIL |
| R7 | Min confidence | ≥ 70 | FAIL |
| R8 | Trading window | 09:20-15:15 IST (after hours: queued as AMO) | FAIL |
| R9 | Critic veto | reject + high severity fails; reduce shrinks to the critic's size | FAIL / MODIFY |
| R10 | Daily loss kill switch | day P&L ≤ -2% or kill switch on | FAIL |
| R11 | Max risk per trade | size × stop ≤ 0.10% of equity | MODIFY |
| R12 | No duplicate position | already holding the stock | FAIL |
| R13 | Event recency | news ≤ 24 h old | FAIL |

Any FAIL means REJECT. Otherwise any MODIFY means REDUCE (the smaller size is applied). Otherwise APPROVE.

---

## Tech stack
| Layer | Technology |
|---|---|
| Backend | Python 3.12, FastAPI, Uvicorn, Pydantic v2 + pydantic-settings, SQLAlchemy 2 with SQLite |
| Data / analytics | pandas, NumPy (indicators written in pandas), httpx, feedparser |
| LLM | Provider-agnostic `llm()` wrapper: **Groq** (default; `openai/gpt-oss-20b` + `openai/gpt-oss-120b`), Ollama (local), Anthropic (Claude) |
| Live progress | Server-Sent Events (one message per pipeline stage) |
| Background jobs | Thread-based scheduler: exits, after-market order fills, equity snapshots, event ingestion |
| Frontend | Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS v4 |
| Charts | TradingView lightweight-charts (candlesticks), Recharts (equity curve) |
| Tests | pytest (63 tests) |

## Data sources and APIs
| Source | Used for | Auth |
|---|---|---|
| **Upstox API** (Analytics Token, read-only GET) | LTP v3, historical + intraday candles v3, news, key ratios, FII and DII flows, India VIX and Nifty 50, exchange timings (holidays, special sessions) | `UPSTOX_ANALYTICS_TOKEN` |
| Upstox instrument master (public file) | Real ISINs and instrument keys for the 15-stock universe | none |
| NSE corporate announcements RSS (public) | Real company filings as events | none |
| Groq API (free tier) | The four LLM agents and the plain-English explanation | `GROQ_API_KEY` |

**Universe:** RELIANCE, TCS, INFY, HCLTECH, HDFCBANK, ICICIBANK, SBIN, AXISBANK, BHARTIARTL, ITC, HINDUNILVR, MARUTI, M&M, LT, SUNPHARMA.

---

## Quick start (Windows)

```powershell
# one-time
cd backend; python -m venv .venv; .\.venv\Scripts\pip install fastapi "uvicorn[standard]" pydantic pydantic-settings sqlalchemy pandas numpy httpx feedparser pytest anthropic python-dotenv tzdata
cd ..\frontend; npm install
cd ..; copy .env.example .env   # then fill in UPSTOX_ANALYTICS_TOKEN and GROQ_API_KEY

# every time
powershell -ExecutionPolicy Bypass -File run.ps1    # or: bash run.sh
```

Or start the two parts by hand:
```powershell
cd backend;  .\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
cd frontend; npm run dev        # for the demo: npm run build, then npm run start
```

Open http://localhost:3000. The API health check is at http://localhost:8000/api/health.

### Environment (`.env`)
| Variable | Meaning |
|---|---|
| `UPSTOX_ANALYTICS_TOKEN` | Upstox read-only analytics token (required for live mode) |
| `LLM_PROVIDER` | `groq` (default), `ollama` or `anthropic` |
| `GROQ_API_KEY` / `ANTHROPIC_API_KEY` | Provider keys |
| `LLM_MODEL_FAST` / `LLM_MODEL_STRONG` | Ollama tags; ignored for Groq/Anthropic unless set to their model ids |
| `DATA_MODE` | Start-up mode: `live`, `mock` or `replay` (switchable in the UI) |
| `DATABASE_URL` | `sqlite:///./stockastic_{mode}.db`: one database per mode |
| `MAX_PIPELINE_RUNS_PER_DAY` | Cap on live LLM analyses per day (default 30; replays are free) |
| `STAGE_DELAY_S` | Pause between pipeline stages so the UI animation is visible |

Secrets live only in `.env`, which is gitignored.

---

## Using the app

The UI is one trading-terminal shell: a top bar (Nifty, VIX, FII/DII, market clock, mode switch, paper equity), a watchlist on the left, and four tabs.

| Tab | What is there |
|---|---|
| **Terminal** | Candlestick chart, event feed (Scenarios / this stock / All events), and the live AI analysis: step tracker, agent cards, rule checklist and final decision |
| **Journal** | Every analysis, including no-trades and rejections, with its outcome (paper P&L, or the loss avoided) |
| **Audit trail** (`/decisions/[id]`) | The full story of one decision: event, every agent's output, rule checks, execution, what-ifs, market backdrop, model usage, plain-English summary |
| **Portfolio** | Value, P&L before costs vs charges, positions, after-market orders, equity curve, orders |
| **Risk** | Rulebook, exposure gauges, kill switch, exit all, reset account, clear journal, API usage |

### Live market vs Simulation (top-bar switch, no restart)
- **Live market:** real Upstox data and real NSE filings. The market clock comes from the Upstox exchange calendar, so holidays and special sessions are correct.
- **Simulation:** seeded synthetic market with demo event presets and a day-by-day simulator ("Next day" / "+5").
- Each mode has its own database and paper account (`stockastic_live.db`, `stockastic_mock.db`), so simulated trades are never marked against real prices.
- Recorded scenarios appear only in the mode they were recorded in: `demo_*` in Simulation, `real_*` in Live.

### When the market is closed (night)
- The full analysis still runs on real news and data. Prices are the last session's close, and the quote is dated at the close, not at fetch time.
- Approved entries become **after-market orders (AMO)**: R6 and R8 pass with "queued for the next session". At the next real open, the scheduler fills them at a fresh price after re-checking the kill switch, duplicates and cash. An **opening-gap guard** cancels the order if it opens through the stop or gaps more than 3% (`amo_max_gap_pct`).
- Real recorded scenarios (`real_*.json`, captured 27 Oct 2026) show what the stock actually did afterwards ("Outcome so far", using live prices).

### Demo script
1. **Live market.** Open the real scenario `real_tcs_rally`: the Decision Agent and the Risk Critic both want to buy, but R13 blocks 4-day-old news. Then pick a fresh event from "All events" and run it.
2. **Switch to Simulation.** Risk tab: **Clear journal and reset account**.
3. Terminal, Scenarios: run `demo_approve` (INFY, approved at 2%), `demo_reduce` (ICICIBANK, the critic trims it to 1%), `demo_reject` (L&T, the Risk Critic vetoes with high severity) and `demo_no_trade` (unverified rumour, the AI stays out).
   Presenter deep link: `http://localhost:3000/?scenario=demo_reject&autorun=1`.
4. Click **+5** in the top bar. The simulated market moves forward 5 trading days: stops and targets are checked, what-ifs are marked, equity is snapshotted. INFY ends about +₹740, ICICI about +₹140, and the vetoed L&T trade would have lost about ₹1,100 ("avoided" in the Journal).
5. Open an **Audit trail**, look at "Outcome so far", and **Generate** the plain-English summary.
6. Portfolio: positions, orders and the rising equity curve.

**Be honest on stage:** in Simulation, the days after each demo event follow a *scripted* path (`aftermath` in `app/data/mock.py`). Other stocks and later days follow a seeded random walk. In Live mode, outcomes are whatever the real market does.

---

## API (FastAPI, prefix `/api`)
| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Mode, LLM models, market clock (open/closed, next open) |
| GET | `/market/watchlist` | Universe prices plus market context |
| GET | `/market/candles/{symbol}` | Daily candles with today's bar |
| GET / POST | `/events`, `/events/refresh` | Ingested events; fetch new filings and news |
| POST | `/pipeline/run` | Run the pipeline on an event, returns `decision_id` |
| GET | `/pipeline/stream/{decision_id}` | SSE: `news, chart, context, decision, critic, rulebook, order, done/error` |
| GET / POST | `/replay/scenarios`, `/replay/run` | List and run recorded scenarios |
| GET | `/decisions`, `/decisions/{id}` | Journal and full Decision Story |
| POST | `/decisions/{id}/explain` | Plain-English explanation (one LLM call) |
| GET | `/portfolio`, `/portfolio/equity-curve` | Paper account |
| GET | `/rulebook`, `/stats`, `/usage` | Rules, counts, API usage vs limits |
| POST | `/admin/kill-switch`, `/admin/flatten`, `/admin/reset?journal=true` | Risk controls |
| POST | `/admin/mode?mode=live\|mock` | Switch data mode at runtime |
| POST | `/sim/advance?days=N` | Simulation only: move the market forward N trading days |

## API usage and limits (Risk tab "API usage", or `GET /api/usage`)
| | Limit | Our usage |
|---|---|---|
| Upstox (per user) | 50/s, 500/min, 2,000/30 min | 8-10 calls per analysis (3-5 when cached). An idle UI uses about 15/min in market hours (quotes cached 3 s) and 1-3/min after the close (cached 5 min). |
| Groq free tier, per model | 1,000 requests/day, 8,000 tokens/min | 4 calls and 7-9k tokens per analysis, so about one fresh analysis per minute; bursts wait for the limit to reset |
| App cap | 30 live analyses/day | Replays make no LLM calls |

---

## Project structure
```
backend/
  app/
    main.py, settings.py, runtime.py (mode activation), scheduler.py
    config/      universe.json, rulebook.v1.json
    data/        base.py (interface), mock.py, upstox.py, replay.py, nse_rss.py,
                 instruments.py, factory.py, cache.py, usage.py
    agents/      llm.py, runner.py, schemas.py, news.py, context.py, decision.py, critic.py, explain.py
    engine/      chart.py, rulebook.py, broker.py, pipeline.py, stream.py, ingest.py, whatif.py
    db/          models.py, session.py
    api/         routes.py
  prompts/       news.md, context.md, decision.md, critic.md, explain.md (versioned)
  data/scenarios/  demo_*.json (simulation), real_*.json (live)
  scripts/       build_universe, verify_data, try_agents, run_live_events, record_scenario, go_live_check
  tests/         rulebook, broker, chart, Upstox contract, replay, AMO, simulator, no-real-orders guard
frontend/
  app/           page.tsx (Terminal), decisions/, decisions/[id]/, portfolio/, rules/ (Risk)
  components/    TopBar, Watchlist, PriceChart, Analysis, StageViews, RuleChecklist, ui
  lib/           api.ts, format.ts (₹ and IST), hooks.ts
```

## Useful scripts (from `backend/`)
| Script | Purpose |
|---|---|
| `scripts/build_universe.py` | Rebuild `universe.json` from the public Upstox instrument master |
| `scripts/verify_data.py [SYMBOL]` | Print all data sections from the active adapter |
| `scripts/go_live_check.py` | Call every Upstox endpoint once (PASS/FAIL), then run one real pipeline |
| `scripts/run_live_events.py [N]` | Run the pipeline on today's most material real events |
| `scripts/try_agents.py [preset ...]` | Run the pipeline on simulation presets |
| `scripts/record_scenario.py <decision_id> <scenario_id> "Title"` | Save a finished run as a replay scenario |
| `python -m pytest -q` | Run the 63 tests (always in mock mode, never touching live APIs) |

## Safety rules enforced in code
- No real broker calls: the Upstox adapter is GET-only, and a test scans the code for order, portfolio and funds endpoints.
- The rulebook is pure Python with no LLM calls.
- Fail closed: any exception, invalid agent output or missing data ends in `NO_TRADE` with the reason recorded.
- No fabricated prices: missing data is `DATA_UNAVAILABLE`, and mock data is never used in live mode.
- Times are stored in UTC and shown in IST.
