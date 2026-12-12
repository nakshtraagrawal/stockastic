# STOCKASTIC — Project Spec (CLAUDE.md)

> Claude Code reads this file automatically at the start of every session. Keep it in the repo root.
> Team: Nakshtra Agrawal, Aditya Mishra, Daniyal Rangwala · AI Course Project — Artificial Intelligence (2415E552), Dept. of ISE, M.S. Ramaiah Institute of Technology · 2026–27

## 1. What we are building
**STOCKASTIC — An Adversarial Multi-Agent System for Financial Decision Intelligence.**
For Indian stocks (NSE), when a market event happens (NSE filing or news headline), LLM agents analyse it from different angles, a Risk Critic argues against the proposed trade, and a **deterministic, code-based Rulebook makes the final call** (APPROVE / REDUCE / REJECT). Approved trades execute on a **self-built paper-trading engine** (virtual ₹10,00,000 — never real money). Every run is saved as an explainable **Decision Story**, with a simple **What-If** comparison.

Tagline: *AI debates the market. Rules decide the trade.*

## 2. Non-negotiable rules (read before writing any code)
1. **No real trading. Ever.** Never call/import/write code for any broker order, portfolio or funds endpoint. Our paper broker is the only "broker".
2. **All external data goes through `backend/app/data/` adapters.** Agents, engine and API never call external services directly.
3. **The Rulebook is pure deterministic Python. No LLM calls inside it.**
4. **Fail closed.** Any exception, invalid agent JSON (after 1 retry), stale or missing data ⇒ decision = `NO_TRADE` with a recorded reason.
5. **Never fabricate prices or fills.** Missing data ⇒ `DATA_UNAVAILABLE`.
6. **Every LLM output is validated with a Pydantic schema.**
7. Times: store UTC, display IST (`Asia/Kolkata`). Market hours 09:15–15:30 IST, Mon–Fri.
8. Secrets only in `.env`. Never in prompts, logs, frontend, or git.
9. Stay inside the MUST-HAVE scope (§10) until the whole demo flow works end-to-end.
10. **Before implementing any Upstox call, read the endpoint's doc page** (links in §5). Don't guess paths or field names. Upstox has an AI-readable index: https://upstox.com/developer/api-documentation/llms.txt
11. Keep it simple: SQLite, no Docker, no auth/login, no microservices.

## 3. Architecture
```
NSE RSS + Upstox News ──► Event Ingestion ──► Data Gathering (prices, candles, fundamentals, FII/DII)
                                                   │
                                                   ▼
                                    Chart Engine (pandas-ta, no LLM)
                                                   │
        ┌──────────── LLM agents (via llm() wrapper) ───────────┐
        │ News Analyst ─┐                                        │
        │ Context Analyst ─► Decision Agent ─► Risk Critic       │
        └────────────────────────────────────────────────────────┘
                                                   │
                                    RULEBOOK (pure Python) ─► APPROVE / REDUCE / REJECT
                                                   │
                         Paper Broker ─► SQLite (Decision Stories) ─► FastAPI ─► Next.js dashboard
```

## 4. Tech stack
- **Backend:** Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2 + SQLite, APScheduler, pandas, pandas-ta, httpx, feedparser
- **LLM:** provider-agnostic `llm()` wrapper. Providers: `ollama` (local, free), `groq` (free tier, OpenAI-compatible), `anthropic` (Claude). Chosen via `.env`.
- **Frontend:** Next.js (App Router) + TypeScript + Tailwind CSS, Recharts for charts. Live pipeline progress via Server-Sent Events (SSE).
- **Tests:** pytest (rulebook, paper broker, chart engine are mandatory).

## 5. Data sources (verified against Upstox docs, Oct 2026)
**Auth:** Upstox **Analytics Token** — generated once in Upstox Developer Apps → Analytics tab; valid **1 year**; read-only, GET only; market-data APIs work from any server (no static IP needed). Header: `Authorization: Bearer <UPSTOX_ANALYTICS_TOKEN>`, `Accept: application/json`.
**Rate limits (standard APIs):** 50/sec, 500/min, 2000/30min per API per user. Cache aggressively anyway.

| Need | Endpoint | Notes / docs |
|---|---|---|
| Instrument master | `https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz` | Records have `instrument_key`, `trading_symbol`, `isin`, `segment`, `instrument_type`, `name`. Equity keys look like `NSE_EQ|INE002A01018`. Indices: filter `segment == "NSE_INDEX"` (find NIFTY 50 and INDIA VIX by `trading_symbol`). Refreshed daily ~6 AM. |
| Live price | `GET https://api.upstox.com/v3/market-quote/ltp?instrument_key=<k1>,<k2>` | Up to 500 keys. **Response `data` is keyed like `NSE_EQ:SYMBOL`, not by the request key** — map back using `instrument_token` field. Fields: `last_price`, `instrument_token`, `ltq`, `volume`, `cp` (prev close). Docs: /developer/api-documentation/ltp-v3 |
| Historical candles | `GET https://api.upstox.com/v3/historical-candle/{instrument_key}/{unit}/{interval}/{to_date}/{from_date}` | unit: minutes(1–300)/hours(1–5)/days/weeks/months(1). Ranges: minutes≤15 → max 1 month; days → max 1 decade. Candle = `[timestamp, open, high, low, close, volume, oi]`. URL-encode `|` as `%7C`. Docs: /developer/api-documentation/v3/get-historical-candle-data |
| Intraday candles | Intraday Candle Data V3 | Docs: /developer/api-documentation/v3/get-intra-day-candle-data — read before using |
| News | `GET https://api.upstox.com/v2/news?category=instrument_keys&instrument_keys=<k1,k2>&page_number=1&page_size=100` | Max 30 keys/call; last 7 days only. `data` keyed by instrument key → list of `{heading, summary, thumbnail, article_link, published_time(ms)}` |
| Key ratios | `GET https://api.upstox.com/v2/fundamentals/{isin}/key-ratios` | `data[]` = `{name: P/E|P/B|ROA|ROE|ROCE|EV/EBITDA, company_value, sector_value}` (values are strings, may contain `%`) |
| Other fundamentals | Income Statement, Share Holdings, Company Profile, Competitors (by ISIN) | Docs: /developer/api-documentation/get-income-statement, get-share-holdings, get-company-profile, get-competitors — read before using |
| FII flows | `GET https://api.upstox.com/v2/market/fii?data_type=NSE_EQ%7CCASH&interval=1D` | Records: `time_stamp(ms), buy_amount, sell_amount, ...`. Data from 1 Apr 2026. |
| DII flows | Get DII Data | Docs: /developer/api-documentation/get-dii-data — read before using |
| NSE filings | RSS `https://nsearchives.nseindia.com/content/RSS/Online_announcements.xml` | Item `title` = company name, `description` = what was filed (`... |SUBJECT: ...`), `link` = XBRL file (don't parse), `pubDate` like `17-Oct-2026 00:41:51` (IST). Send a browser-like User-Agent. Poll ≤ once/min. |
| Extra news (optional) | ET RSS `https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms` | Needs company-name matching |

Docs base: `https://upstox.com` + path above. **Do NOT use:** yfinance as primary (Yahoo rate-limits it), scraping nseindia.com HTML, any broker order endpoint.

### Data adapter interface (`backend/app/data/base.py`)
```python
class MarketData(Protocol):
    def ltp(self, symbols: list[str]) -> dict[str, Quote]            # price + as_of timestamp
    def daily_candles(self, symbol: str, days: int = 365) -> pd.DataFrame
    def intraday_candles(self, symbol: str) -> pd.DataFrame
    def news(self, symbols: list[str]) -> list[NewsItem]
    def filings(self) -> list[NewsItem]                               # NSE RSS, filtered to universe
    def key_ratios(self, symbol: str) -> dict
    def market_context(self) -> MarketContext                        # FII/DII net, India VIX, Nifty % change
```
Implementations: `UpstoxAdapter` (live) and `ReplayAdapter` (serves recorded snapshots from `data/scenarios/*.json`). Every live response is cached with a timestamp.

## 6. Stock universe (`backend/app/config/universe.json`)
RELIANCE (Energy) · TCS, INFY, HCLTECH (IT) · HDFCBANK, ICICIBANK, SBIN, AXISBANK (Banking) · BHARTIARTL (Telecom) · ITC, HINDUNILVR (FMCG) · MARUTI, M&M (Auto) · LT (Infra) · SUNPHARMA (Pharma).
Build this file by script from the instrument master (symbol, name, isin, instrument_key, sector). Do not hand-type ISINs.

## 7. Agents (LLM) — each = role prompt + input JSON + Pydantic output schema
Prompts live in `backend/prompts/<agent>.md` (versioned). Temperature 0–0.3. Validate; on failure retry once with the validation error appended; second failure ⇒ `NO_TRADE` (`AGENT_OUTPUT_INVALID`).

**News Analyst** → `{event_type: earnings|order_win|m_and_a|buyback|dividend|management|regulatory|rating|other, summary, source_credibility: official_filing|major_media|minor_media|unverified, sentiment: bullish|bearish|neutral, materiality: 0-100, likely_priced_in: bool, confidence: 0-100, key_points: [str]}`

**Chart Engine (NO LLM, pandas-ta)** → `{ltp, pct_change_today, rsi_14, sma_20, sma_50, sma_200, macd_signal: bullish_cross|bearish_cross|none, volume_ratio_vs_20d, atr_14_pct, trend: uptrend|downtrend|sideways, overbought: bool, oversold: bool, data_as_of}`

**Context Analyst** (input: key ratios vs sector, FII/DII net, Nifty move, India VIX, sector peers' moves) → `{fundamental_view: strong|average|weak, sector_view: tailwind|neutral|headwind, macro_view: risk_on|neutral|risk_off, notes: [str], supports_bullish_case: bool, confidence: 0-100}`

**Decision Agent** (input: all above + portfolio snapshot) → `{action: BUY|SELL|NO_TRADE, symbol, size_pct_of_equity, stop_loss_pct, target_pct, holding_period_days, confidence: 0-100, thesis, key_risks: [str]}`. SELL = exit an existing long only (no shorting). Must be comfortable choosing NO_TRADE.

**Risk Critic** (adversarial: "find reasons this trade is wrong") → `{verdict: agree|reduce|reject, suggested_size_pct, objections: [str], severity: low|medium|high}`

## 8. Rulebook (`backend/app/engine/rulebook.py`, config `config/rulebook.v1.json`)
Each rule returns `PASS | MODIFY | FAIL` + human-readable reason. Any FAIL ⇒ REJECT. Else any MODIFY ⇒ REDUCE (apply). Else APPROVE. Version string `stockastic-rulebook@1.0.0`.

| ID | Rule | Param | Outcome |
|---|---|---|---|
| R1 | Max position size | 2% of equity | MODIFY → clamp |
| R2 | Max sector exposure | 10% | MODIFY → shrink; FAIL if no room |
| R3 | Min cash buffer | 10% stays cash | MODIFY → shrink; FAIL if no room |
| R4 | Max open positions | 5 | FAIL |
| R5 | Stop-loss required | 1%–8% | FAIL |
| R6 | Data freshness | price ≤ 60s old (replay: relative to scenario clock) | FAIL |
| R7 | Min confidence | Decision confidence ≥ 70 | FAIL |
| R8 | Trading window | entries 09:20–15:15 IST, market open (replay: scenario clock) | FAIL |
| R9 | Critic veto | reject+high ⇒ FAIL; reduce ⇒ MODIFY to critic size | FAIL/MODIFY |
| R10 | Daily loss kill switch | day P&L ≤ −2% ⇒ no entries | FAIL |
| R11 | Max risk per trade | size% × stop% ≤ 0.10% of equity | MODIFY |
| R12 | No duplicate | already holding symbol ⇒ no new BUY | FAIL |

Output: `{ruleset_version, final, approved_size_pct, checks: [{id, name, result, reason}]}`.

## 9. Paper broker, What-If, Decision Story, Replay
- **Paper broker:** start ₹10,00,000; market orders; fill = LTP × (1 ± 0.05%); whole shares; costs 0.1% of turnover per side; tracks orders, positions (avg, qty, stop, target, opened_at), cash, realized/unrealized P&L; equity snapshot every 5 min. Exits checked every 60s in market hours: stop, target, time-stop. Admin: kill switch, flatten all. A pytest asserts no code path references broker order endpoints.
- **What-If:** per decision, branches `chosen`, `cash`, `half_size`, `as_proposed` (Decision Agent's original size). Mark at +1 trading day close (and +3/+5 if time). Missing price ⇒ `DATA_UNAVAILABLE`.
- **Decision Story:** one record linking event → evidence → each agent output → chart facts → rule checks → order → what-if. Optional "Explain simply" LLM call.
- **Replay mode (critical for demo):** a scenario = event + all adapter responses + optional cached LLM responses + scenario clock, saved as JSON. `DATA_MODE=replay` makes the pipeline use `ReplayAdapter`. Need ≥3 scenarios: one APPROVE, one REDUCE (rulebook clamps size), one REJECT.

## 10. Scope
**MUST HAVE (demo depends on it):** universe + adapters + cache · event ingestion · chart engine · 4 LLM agents with validation · rulebook R1–R12 + tests · paper broker · pipeline orchestration saving Decision Stories · SSE live pipeline view · Decision Story page · portfolio page · replay mode with 3 scenarios.
**NICE TO HAVE:** What-If marks · decision history table with what-if column · stats strip · "Explain simply" · agent latency/token panel · scheduler auto-running live events.
**OUT OF SCOPE:** F&O/options, shorting, real orders, auth/login, Docker, cloud deploy, self-learning.

## 11. Database (SQLite)
`events(id, source, symbol, headline, body, url, published_at, hash UNIQUE, status)` · `snapshots(id, event_id, kind, payload_json, fetched_at)` · `agent_runs(id, decision_id, agent, provider, model, prompt_version, input_json, output_json, latency_ms, tokens_in, tokens_out, error)` · `decisions(id, event_id, proposed_json, final, approved_size_pct, ruleset_version, rule_checks_json, mode, created_at)` · `orders(id, decision_id, symbol, side, qty, fill_price, costs, filled_at)` · `positions(id, symbol, sector, qty, avg_price, stop_price, target_price, opened_at, closed_at, exit_reason, realized_pnl)` · `portfolio_snapshots(id, ts, cash, equity, realized_pnl, unrealized_pnl)` · `whatif(id, decision_id, branch, entry_price, size_pct, mark_1d, status)`

## 12. API (FastAPI, prefix `/api`)
`GET /health` · `GET /events` · `POST /pipeline/run {event_id}` → `{decision_id}` · `GET /pipeline/stream/{decision_id}` (SSE: one message per stage: `news, chart, context, decision, critic, rulebook, order, done|error`) · `GET /decisions` · `GET /decisions/{id}` · `POST /decisions/{id}/explain` · `GET /portfolio` · `GET /portfolio/equity-curve` · `GET /rulebook` · `GET /stats` · `GET /replay/scenarios` · `POST /replay/run {scenario_id}` → `{decision_id}` · `POST /admin/kill-switch` · `POST /admin/flatten`

## 13. Frontend pages
1. `/` **Live Pipeline (hero)** — event picker (live events + replay scenarios) → event card → 5 stage cards lighting up in order via SSE (News, Chart, Context, Decision, Critic) → Rulebook checklist ticking rule-by-rule (PASS ✓ / MODIFY ⚠ / FAIL ✗) → big verdict banner (APPROVE / REDUCE / REJECT) → order card.
2. `/decisions` history table (incl. NO_TRADE/REJECT) · `/decisions/[id]` full story.
3. `/portfolio` cash, equity, positions, equity curve.
4. `/rules` rulebook table.
Style: clean dashboard, purple/pink accents to match the deck; ₹ with Indian grouping (₹10,00,000); IST times. No emojis in UI.

## 14. Repo layout
```
stockastic/
  CLAUDE.md  .env.example  README.md
  backend/
    app/main.py  app/settings.py
    app/config/{universe.json, rulebook.v1.json}
    app/data/{base.py, upstox.py, nse_rss.py, replay.py, cache.py, instruments.py}
    app/agents/{llm.py, schemas.py, news.py, context.py, decision.py, critic.py}
    app/engine/{chart.py, rulebook.py, broker.py, whatif.py, pipeline.py}
    app/db/{models.py, session.py}   app/api/routes.py   app/scheduler.py
    prompts/*.md   data/scenarios/*.json   scripts/{build_universe.py, verify_data.py, record_scenario.py}
    tests/
  frontend/  (Next.js app)
```

## 15. Environment (`.env`)
```
UPSTOX_ANALYTICS_TOKEN=
LLM_PROVIDER=ollama            # ollama | groq | anthropic
LLM_MODEL_FAST=qwen3:4b        # used by News + Context
LLM_MODEL_STRONG=qwen3:8b      # used by Decision + Critic
OLLAMA_BASE_URL=http://localhost:11434
GROQ_API_KEY=                  # real key lives only in .env (gitignored)
ANTHROPIC_API_KEY=
DATA_MODE=live                 # live | replay
STARTING_CAPITAL=1000000
MAX_PIPELINE_RUNS_PER_DAY=30
DATABASE_URL=sqlite:///./stockastic.db
```
LLM notes: Ollama → POST `/api/chat` with `format` = JSON schema, `stream: false`. Groq → OpenAI-compatible base `https://api.groq.com/openai/v1`, use JSON mode + Pydantic validation; pick a current model from the Groq console. Anthropic → official SDK, e.g. `claude-haiku-5-5`. Log provider, model, latency, tokens per call.
