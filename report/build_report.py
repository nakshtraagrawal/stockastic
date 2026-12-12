"""Build report/<BatchNo>_Stockastic_Report.docx.

Needs python-docx, pillow and pymupdf (pip install python-docx pillow pymupdf).
Run report/toc_pass.py rather than this file: it builds twice and fills the
TOC / list page numbers from a LibreOffice render.
"""
import csv
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from docxlib import Report  # noqa: E402
from docx.shared import Inches, Pt  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
FIG = REPO / "report" / "figures"
LOGO = REPO / "report" / "logo" / "logo_white.png"
BATCH_NO = ""  # fill in the batch number; empty keeps the [Batch No.] placeholder
BATCH_TEXT = BATCH_NO or "[Batch No.]"
OUT = REPO / "report" / f"{BATCH_NO or 'BatchNo'}_Stockastic_Report.docx"

TITLE = "STOCKASTIC: An Adversarial Multi-Agent System for Financial Decision Intelligence"
USN = {"Nakshtra Agrawal": "1MS24IS071", "Aditya Mishra": "1MS24IS008", "Daniyal Rangwala": "1MS24IS036"}
MEMBERS = list(USN.items())
ACCESS = "accessed Dec. 11, 2026"

REFS = {
    "bollen": "J. Bollen, H. Mao, and X. Zeng, “Twitter mood predicts the stock market,” *J. Comput. Sci.*, vol. 2, no. 1, pp. 1–8, 2011, doi: 10.1016/j.jocs.2010.12.007.",
    "finbert": "D. T. Araci, “FinBERT: Financial sentiment analysis with pre-trained language models,” arXiv:1908.10063, 2019. [Online]. Available: https://arxiv.org/abs/1908.10063",
    "bloomberg": "S. Wu *et al.*, “BloombergGPT: A large language model for finance,” arXiv:2303.17564, 2023, doi: 10.48550/arXiv.2303.17564.",
    "lopez": "A. Lopez-Lira and Y. Tang, “Can ChatGPT forecast stock price movements? Return predictability and large language models,” arXiv:2304.07619, 2023. [Online]. Available: https://arxiv.org/abs/2304.07619",
    "tradingagents": "Y. Xiao, E. Sun, D. Luo, and W. Wang, “TradingAgents: Multi-agents LLM financial trading framework,” arXiv:2412.20138, 2024. [Online]. Available: https://arxiv.org/abs/2412.20138",
    "finmem": "Y. Yu *et al.*, “FinMem: A performance-enhanced LLM trading agent with layered memory and character design,” in *Proc. AAAI Symp. Ser.*, vol. 3, no. 1, pp. 595–597, 2024, doi: 10.1609/aaaiss.v3i1.31290.",
    "nse": f"National Stock Exchange of India, “Corporate announcements RSS feed.” [Online]. Available: https://nsearchives.nseindia.com/content/RSS/Online_announcements.xml ({ACCESS}).",
    "upstox": f"Upstox, “Upstox developer API documentation.” [Online]. Available: https://upstox.com/developer/api-documentation/ ({ACCESS}).",
    "du": "Y. Du, S. Li, A. Torralba, J. B. Tenenbaum, and I. Mordatch, “Improving factuality and reasoning in language models through multiagent debate,” in *Proc. 41st Int. Conf. Mach. Learn. (ICML)*, PMLR vol. 235, pp. 11733–11763, 2024.",
    "sebi": f"Securities and Exchange Board of India, “SEBI (Investment Advisers) Regulations, 2013.” [Online]. Available: https://www.sebi.gov.in/ ({ACCESS}).",
    "fischer": "T. Fischer and C. Krauss, “Deep learning with long short-term memory networks for financial market predictions,” *Eur. J. Oper. Res.*, vol. 270, no. 2, pp. 654–669, 2018, doi: 10.1016/j.ejor.2017.11.054.",
    "wilder": "J. W. Wilder Jr., *New Concepts in Technical Trading Systems*. Trend Research, 1978.",
    "gptoss": "OpenAI, “gpt-oss-120b & gpt-oss-20b model card,” arXiv:2508.10925, 2025. [Online]. Available: https://arxiv.org/abs/2508.10925",
    "groq": f"Groq, “GroqCloud API documentation.” [Online]. Available: https://console.groq.com/docs ({ACCESS}).",
    "pydantic": f"Pydantic, “Pydantic documentation.” [Online]. Available: https://docs.pydantic.dev/ ({ACCESS}).",
    "pandas": f"The pandas development team, “pandas-dev/pandas: Pandas,” Zenodo, doi: 10.5281/zenodo.3509134 ({ACCESS}).",
    "fastapi": f"S. Ramírez, “FastAPI.” [Online]. Available: https://fastapi.tiangolo.com/ ({ACCESS}).",
    "sqlalchemy": f"SQLAlchemy authors, “SQLAlchemy documentation.” [Online]. Available: https://www.sqlalchemy.org/ ({ACCESS}).",
    "nextjs": f"Vercel, “Next.js documentation.” [Online]. Available: https://nextjs.org/docs ({ACCESS}).",
    "lwcharts": f"TradingView, “Lightweight Charts.” [Online]. Available: https://github.com/tradingview/lightweight-charts ({ACCESS}).",
    "recharts": f"Recharts Group, “Recharts.” [Online]. Available: https://recharts.org/ ({ACCESS}).",
    "claude": f"Anthropic, “Claude.” [Online]. Available: https://www.anthropic.com/claude ({ACCESS}).",
    "repo": f"N. Agrawal, A. Mishra, and D. Rangwala, “STOCKASTIC source code repository.” [Online]. Available: https://github.com/nakshtraagrawal/stockastic ({ACCESS}).",
}

# ----------------------------------------------------------------------------- measured data
EVAL = list(csv.DictReader(open(REPO / "backend/data/eval/results.csv")))
RAN = [r for r in EVAL if r["status"] != "not_run"]
# end-to-end pipeline time and approved size per eval decision, read from the eval run's SQLite database
E2E_MS = {1: 8127, 2: 25486, 3: 23326, 4: 30286, 5: 21687, 6: 14165, 7: 17580, 8: 15887, 9: 15418, 10: 11794}
APPROVED = {1: 1.0, 2: 2.0, 3: 0.0, 4: 1.0, 5: 0.0, 6: 0.0, 7: 0.0, 8: 0.0, 9: 0.0, 10: 0.0}


def fmt(n, d=0):
    return f"{n:,.{d}f}"


def agent_stats(a):
    rs = [r for r in RAN if r["agent"] == a]
    lat = [int(r["latency_ms"]) for r in rs]
    tok = [int(r["tokens_total"]) for r in rs]
    return dict(n=len(rs), first=sum(r["valid_first_try"] == "True" for r in rs),
                retry=sum(r["retry_needed"] == "True" for r in rs), model=rs[0]["model"],
                lat_mean=st.mean(lat), lat_med=st.median(lat), lat_max=max(lat), lat_min=min(lat),
                tin=st.mean(int(r["tokens_in"]) for r in rs), tout=st.mean(int(r["tokens_out"]) for r in rs),
                tok=st.mean(tok), tok_sum=sum(tok))


AG = {a: agent_stats(a) for a in ("news", "context", "decision", "critic")}
N_INV = len(RAN)
N_FIRST = sum(r["valid_first_try"] == "True" for r in RAN)
N_CALLS = sum(int(r["llm_calls"]) for r in RAN)
TOK_TOTAL = sum(int(r["tokens_total"]) for r in RAN)
per_run = defaultdict(list)
for r in RAN:
    per_run[int(r["decision_id"])].append(r)
RUN_TOK = {k: sum(int(x["tokens_total"]) for x in v) for k, v in per_run.items()}
RUN_CALLS = {k: sum(int(x["llm_calls"]) for x in v) for k, v in per_run.items()}
assert N_INV == 33 and N_FIRST == 31 and N_CALLS == 35, (N_INV, N_FIRST, N_CALLS)
E2E_MEAN = st.mean(E2E_MS.values()) / 1000
TOK_RUN_MEAN = st.mean(RUN_TOK.values())

R = Report()
import os as _os
CH_BREAK = _os.environ.get("CH_BREAK", "0") == "1"
R.define_refs(REFS)
doc = R.doc

# ============================================================================= COVER
p = R.p("M.S. RAMAIAH INSTITUTE OF TECHNOLOGY", align="center", size=20, bold=True, before=24, after=2)
p.runs[0].font.color.rgb = __import__("docxlib").BLUE
R.p("DEPARTMENT OF INFORMATION SCIENCE & ENGINEERING", align="center", size=13, bold=True, after=24)
lp = doc.add_paragraph()
lp.alignment = 1
lp.add_run().add_picture(str(LOGO), width=Inches(2.3))
p = R.p("PROJECT REPORT", align="center", size=22, bold=True, before=18, after=4)
p.runs[0].font.color.rgb = __import__("docxlib").BLUE
R.p("ON", align="center", size=12, bold=True, after=4)
R.p(TITLE.upper(), align="center", size=16, bold=True, after=24)
R.p("Submitted in partial fulfilment of the requirements for the course", align="center", size=13, after=2)
R.p("ARTIFICIAL INTELLIGENCE - 2415E552", align="center", size=12, bold=True, after=24)
R.p("Submitted by", align="center", size=11, bold=True, after=4)
R.table(["Sl. No.", "Student Name", "USN / Registration No."],
        [[str(i + 1), n, u] for i, (n, u) in enumerate(MEMBERS)], [0.8, 2.6, 2.4], size=10.5)
R.p(f"Batch No.: {BATCH_TEXT}", align="center", size=11, after=14)
R.p("Under the guidance of", align="center", size=13, after=0)
R.p("Dr Jagadeesh Sai D", align="center", size=13, after=0)
R.p("Associate Professor", align="center", size=13, after=20)
R.p("SEMESTER V  |  ACADEMIC YEAR 2026–2027", align="center", size=11, bold=True)
R.page_break()

# ============================================================================= CERTIFICATE
R.p("DEPARTMENT OF INFORMATION SCIENCE & ENGINEERING", align="center", size=14, bold=True, before=12, after=24)
p = R.p("CERTIFICATE", align="center", size=18, bold=True, after=18)
p.runs[0].font.color.rgb = __import__("docxlib").BLUE
R.p(f"This is to certify that the project entitled “{TITLE}” is a bonafide work carried out by the "
    "following students as part of the requirements of ARTIFICIAL INTELLIGENCE (2415E552) during Semester V, "
    "Academic Year 2026–2027, under my guidance.")
R.table(["Student Name", "USN / Registration No."], [[n, u] for n, u in MEMBERS], [3.3, 3.0], size=10.5)
R.p("The work presented in this report has been reviewed for academic completeness. Approval of this report does "
    "not necessarily imply endorsement of all claims or results presented.", before=6, after=30)
R.table(["Course Coordinator / Reviewer", "Head of Department"],
        [["Name:\n\nSignature:\n\nDate:", "Name:\n\nSignature:\n\nDate:"]], [3.2, 3.2], size=10.5)

# ============================================================================= AI DECLARATION
R.h1("DECLARATION ON THE USE OF AI TOOLS")
R.bullets([
    "**Report drafting.** Drafting of this report was AI-assisted, using Claude, an AI assistant by Anthropic, which "
    "read the repository, ran the tests and replays, compiled the measured results, drew Figures 1 and 2, captured the "
    "screenshots and drafted the text. Each member then reviewed and revised their own chapters: Daniyal Rangwala "
    "(Chapters 3 and 4), Aditya Mishra (Chapters 2 and 5) and Nakshtra Agrawal (Chapters 1 and 6 and the appendices). "
    "Daniyal Rangwala made the final edit.",
    "**Software development.** The repository’s specification file (`CLAUDE.md`) was written to guide Claude Code, "
    "an AI coding assistant, during development. The team set the design, rule thresholds, agent roles, prompts and "
    "safety rules, and reviewed, tested and integrated the resulting code.",
    "**AI inside the system.** The prototype calls third-party LLMs at run time (Chapter 3); no model was trained.",
    "**Verification.** Every number in Chapter 5 comes from a run actually performed, with its conditions stated; "
    "all cited papers were checked to exist.",
])

# ============================================================================= ABSTRACT
R.h1("ABSTRACT", new_page=False)
R.p("Large language models can read company filings and argue for a trade, but their output is not always "
    "well-formed, can invent facts, carries no hard risk limits and is rarely auditable. STOCKASTIC studies a safer "
    "arrangement for Indian equities: AI agents debate an event, and deterministic rules decide the trade. When an "
    "exchange filing or news item arrives for one of fifteen large-cap NSE stocks, a News Analyst, a Context Analyst "
    "and a Decision Agent, all LLMs, analyse it with technical indicators computed by code, and an adversarial Risk "
    "Critic argues against the proposal. A rulebook of thirteen deterministic rules (position size, sector exposure, "
    "cash buffer, stop-loss, data freshness, confidence, trading hours, critic veto, daily loss, risk per trade, "
    "duplicates and news age) then approves, reduces or rejects it. Approved trades execute only on a paper broker, "
    "and every run is stored as an auditable decision record. Data comes from the read-only Upstox API, the public "
    "NSE announcements feed and a seeded synthetic market; the prototype has a FastAPI backend and a Next.js "
    "dashboard. Evaluation combined 63 automated tests, eight recorded scenarios that replay to their recorded "
    "verdicts, and ten live model runs on five synthetic events, in which 93.9% of agent answers passed schema "
    "validation at the first attempt and all after one retry. The final decision matched across repeated runs for "
    "three of five events, yet every executed trade stayed within the rulebook’s limits. The results support "
    "deterministic rules as the final authority over LLM judgement; no profitability claim is made.")
R.p("**Keywords:** multi-agent systems, large language models, algorithmic trading, risk management, explainable AI, "
    "paper trading, NSE", before=6)
R.page_break()

# ============================================================================= TOC / LOF / LOT / ABBREVIATIONS
R.front("TABLE OF CONTENTS")
TOC_MARK = doc.add_paragraph("@@TOC@@")
R.front("LIST OF FIGURES")
LOF_MARK = doc.add_paragraph("@@LOF@@")
R.front("LIST OF TABLES")
LOT_MARK = doc.add_paragraph("@@LOT@@")
R.h1("LIST OF ABBREVIATIONS", new_page=False)
R.p("Abbreviations used in this report:")
ABBR = [("AI", "Artificial Intelligence"), ("ML", "Machine Learning"), ("LLM", "Large Language Model"),
        ("NSE", "National Stock Exchange of India"), ("API", "Application Programming Interface"),
        ("LTP", "Last Traded Price"), ("OHLCV", "Open, High, Low, Close, Volume"),
        ("RSI", "Relative Strength Index"), ("SMA", "Simple Moving Average"),
        ("MACD", "Moving Average Convergence Divergence"), ("ATR", "Average True Range"),
        ("FII / DII", "Foreign / Domestic Institutional Investors"), ("VIX", "Volatility Index (India VIX)"),
        ("AMO", "After-Market Order"), ("P&L", "Profit and Loss"), ("JSON", "JavaScript Object Notation"),
        ("SSE", "Server-Sent Events"), ("RSS", "Really Simple Syndication"),
        ("ISIN", "International Securities Identification Number"),
        ("IST / UTC", "Indian Standard Time / Coordinated Universal Time"),
        ("SEBI", "Securities and Exchange Board of India"), ("F&O", "Futures and Options")]
_h = (len(ABBR) + 1) // 2
_rows = [[a, b, *(ABBR[i + _h] if i + _h < len(ABBR) else ("", ""))] for i, (a, b) in enumerate(ABBR[:_h])]
R.table(["Term", "Meaning", "Term", "Meaning"], _rows, [0.85, 2.3, 0.85, 2.3], size=9.5)

# ============================================================================= CHAPTER 1
R.h1("CHAPTER 1: INTRODUCTION")
R.h2("1.1 Background")
R.p("Share prices react to news such as results, order wins and regulatory actions. Research on reading text for "
    "market signals ranges from aggregate public mood [@bollen] to finance-specific language models such as FinBERT "
    "[@finbert] and BloombergGPT [@bloomberg]; general-purpose large language models (LLMs) extract "
    "return-relevant signal from headlines [@lopez], and multi-agent LLM frameworks now imitate a trading desk "
    "[@tradingagents; @finmem]. In India, the National Stock Exchange (NSE) publishes corporate announcements as a "
    "public RSS feed [@nse] and Upstox offers read-only market-data APIs [@upstox], so a student team can build an "
    "event-driven research system for NSE equities without institutional data terminals.")
R.h2("1.2 Problem Statement")
R.p("An LLM can read an announcement and write a persuasive buy recommendation, but its output may not follow an "
    "agreed format, may contain invented numbers or overstated confidence, carries no hard limits on size, stop-loss, "
    "sector concentration or daily loss, and is rarely stored in a form that can be audited. Published LLM trading "
    "agents mostly report back-tested returns; this project instead addresses enforceable limits, fail-safe "
    "behaviour and the auditability of each decision.")
R.h2("1.3 Motivation")
R.p("LLMs are good at reading unstructured filings and news, which rule-based systems cannot do, but their judgement "
    "varies between runs and cannot be proven correct. STOCKASTIC therefore lets LLM agents read and argue, including "
    "an adversarial critic inspired by multi-agent debate [@du], while deterministic, unit-tested code makes the final "
    "decision and execution is confined to a paper broker, so the design can be studied without financial risk.")
R.h2("1.4 Objectives")
R.bullets([
    "**O1.** Build a four-agent LLM pipeline (News Analyst, Context Analyst, Decision Agent, Risk Critic) with "
    "schema-validated outputs, and measure first-try validity, retries, latency and tokens on repeated runs.",
    "**O2.** Implement a deterministic rulebook of thirteen rules (R1–R13) with the final say on every trade, "
    "with automated tests for every rule.",
    "**O3.** Implement a paper broker with slippage, costs, stop-loss, target and time-based exits, and prove with a "
    "test that no code path can reach a real broker’s order endpoint.",
    "**O4.** Record scenarios (event, market data, agent outputs, clock) that replay to the same verdict without LLM calls.",
    "**O5.** Store a complete audit trail per decision and show it, with live stage-by-stage progress, in a web dashboard.",
])
R.h2("1.5 Scope and Boundaries")
R.p("**In scope:** fifteen NSE large-cap stocks in eight sectors; events from the NSE feed and Upstox news; long-only "
    "cash-equity entries and exits of existing longs; a paper account of ₹10,00,000; live, synthetic and replay data "
    "modes; a single-user dashboard. **Out of scope:** real orders (forbidden and enforced by a test), futures and "
    "options, short selling, high-frequency trading, user accounts, cloud deployment, model training and any "
    "profitability claim. **Users and assumptions:** students, researchers and course evaluators, not investors; a "
    "read-only Upstox token, an LLM provider (Groq by default), NSE hours of 09:15–15:30 IST on trading days, and a "
    "cap of 30 live analyses per day.")
R.h2("1.6 Expected Outcomes")
R.bullets([
    "A working prototype: FastAPI backend (agents, rulebook, paper broker) and a Next.js dashboard.",
    "A versioned, tested rulebook and a guard test against real-order code.",
    "Replay scenarios covering approve, reduce, reject and no-trade outcomes; a measured agent evaluation.",
])
R.h2("1.7 Organisation of the Report")
R.p("Chapter 2 reviews related work and the gap; Chapter 3 covers data, methods, architecture and workflow; Chapter 4 "
    "the design and prototype; Chapter 5 the results, a baseline comparison and limitations; Chapter 6 concludes. The "
    "appendices give contributions, a sample run and reproduction steps.")

# ============================================================================= CHAPTER 2
R.h1(new_page=CH_BREAK, text="CHAPTER 2: LITERATURE REVIEW AND EXISTING SYSTEM")
R.h2("2.1 Review of Related Work")
R.p("**Text as a market signal.** Bollen et al. [@bollen] found that Twitter mood improved prediction of daily Dow "
    "Jones direction, and Lopez-Lira and Tang [@lopez] found that ChatGPT’s headline scores relate to next-day "
    "returns, with forecasting ability growing with model size. Both measure a signal; neither makes or limits a "
    "trading decision.")
R.p("**Learned models.** Fischer and Krauss [@fischer] showed LSTM networks outperforming memory-free classifiers on "
    "S&P 500 constituents, though excess returns faded in later years. FinBERT [@finbert] and the 50-billion-parameter "
    "BloombergGPT [@bloomberg] improved financial language tasks. These give predictions or labels, with little "
    "per-trade explanation and no risk layer.")
R.p("**LLM agents and debate.** FinMem [@finmem] adds layered memory and a risk character to an LLM trader; "
    "TradingAgents [@tradingagents] models a firm of analyst, debating researcher, trader and risk agents. Both report "
    "better back-tested returns than baselines, but sizing and risk are decided by LLMs. Du et al. [@du] showed that "
    "multi-round debate between models improves factuality; STOCKASTIC uses a single-round adversarial critic.")
R.h2("2.2 Existing Approaches")
R.bullets([
    "**Rule-based trading:** deterministic and testable, but cannot read filings or news.",
    "**ML price predictors** [@fischer]: learn from prices; black boxes that need retraining.",
    "**Sentiment pipelines** [@finbert]: label news, but need a separate decision and risk layer.",
    "**LLM trading agents** [@tradingagents; @finmem]: read widely, but LLMs set risk; results are back-tests.",
])
R.h2("2.3 Comparative Analysis")
R.table(["Reference", "Problem / domain", "Method / model", "Dataset", "Key finding", "Limitation"], [
    ["Bollen et al., 2011 [@bollen]", "Index direction from public mood", "Mood time series from tweets",
     "Twitter feed; DJIA", "Some mood dimensions improved daily direction prediction", "Index-level; no decision or risk layer"],
    ["Fischer & Krauss, 2018 [@fischer]", "Stock return prediction", "LSTM vs random forest, DNN, logistic regression",
     "S&P 500 constituents, daily", "LSTM outperformed memory-free methods", "Price-only; excess returns faded"],
    ["Araci, 2019 [@finbert]", "Financial sentiment", "BERT further pre-trained on financial text",
     "Two financial sentiment datasets", "Improved state of the art", "Labels only; no decision layer"],
    ["Wu et al., 2023 [@bloomberg]", "Finance LLM", "50B-parameter mixed-domain LLM",
     "363B financial + 345B general tokens", "Better on financial tasks", "Closed model; not a trading system"],
    ["Lopez-Lira & Tang, 2023 [@lopez]", "Returns from headlines", "ChatGPT headline scoring",
     "Headlines; US stock returns", "Scores relate to next-day returns", "Signal study; no risk control"],
    ["Yu et al., 2024 [@finmem]", "LLM trading agent", "Profiling, layered memory, decision modules",
     "Real-world stock dataset", "Outperformed algorithmic agents", "LLM decides sizing and risk"],
    ["Xiao et al., 2024 [@tradingagents]", "Multi-agent LLM trading", "Analyst, debate, trader and risk agents",
     "Historical market data", "Better return, Sharpe and drawdown", "LLM risk team; back-test only"],
    ["Du et al., 2024 [@du]", "LLM reasoning", "Multi-round debate between models",
     "GSM8K, MMLU, biographies", "Better accuracy, less hallucination", "Not applied to finance"],
], [0.95, 0.95, 1.1, 1.05, 1.1, 1.05], "Comparison of related work", size=8.5)
assert R.tab_n == 1
R.h2("2.4 Research / Technical Gap")
R.p("The LLM trading agents [@tradingagents; @finmem] leave sizing and risk to language models and report back-tested "
    "returns, while rule-based and ML approaches [@fischer] cannot read filings. None of the reviewed systems combines "
    "LLM agents reading Indian exchange filings, an adversarial critic, a deterministic unit-tested rulebook with the "
    "final say, fail-closed handling of bad output or missing data, and a per-decision audit trail that replays "
    "exactly. This project builds and evaluates that combination; it does not claim better returns.")

# ============================================================================= CHAPTER 3
R.h1(new_page=CH_BREAK, text="CHAPTER 3: METHODOLOGY")
R.h2("3.1 Proposed Solution Overview")
R.p("When an NSE filing or news item is linked to one of the fifteen stocks, the pipeline gathers market data through "
    "a common adapter interface, computes technical indicators in code, and runs four LLM agents in turn: the News "
    "Analyst classifies the event, the Context Analyst judges fundamentals, sector and macro backdrop, the Decision "
    "Agent proposes BUY, SELL (exit only) or NO_TRADE with size, stop, target and holding period, and the Risk Critic "
    "argues against it. A deterministic rulebook then checks thirteen rules on a fresh price and returns APPROVE, "
    "REDUCE or REJECT; approved trades fill on the paper broker now or as an after-market order (AMO). Any exception, "
    "invalid output after one retry or missing data ends in NO_TRADE with the reason recorded (fail closed).")
R.h2("3.2 Dataset and Data Sources")
R.p("No dataset is used for training. All external data passes through adapters in `backend/app/data/` (Table 2).")
R.table(["Dataset / source", "Purpose", "Size / attributes", "Licence / permission", "Preprocessing"], [
    ["Upstox LTP v3 [@upstox]", "Live prices", "Price, prev close, volume", "Read-only token; GET only",
     "Mapped via instrument_token; cached 3 s open / 5 min closed"],
    ["Upstox candles v3 [@upstox]", "Chart engine", "365 daily bars; 1-min intraday", "As above",
     "Today’s bar rebuilt from intraday and LTP"],
    ["Upstox news, ratios, FII/DII, calendar [@upstox]", "Events; Context Analyst; clock",
     "Headlines (7 days); P/E, ROE etc. vs sector; flows; holidays", "As above", "Linked to symbols; de-duplicated; ratios cached 24 h"],
    ["Upstox instrument master [@upstox]", "Build universe", "Symbol, name, ISIN, key", "Public file",
     "Filtered by script to 15 stocks"],
    ["NSE announcements RSS [@nse]", "Official filings", "Company, subject, time (IST)", "Public; polled ≤ 1/min",
     "Filtered to universe; UTC"],
    ["Synthetic market (team-built)", "Tests, demos", "15 stocks; 6 preset events", "Team’s own", "Seeded; never used live"],
    ["Recorded scenarios (8 JSON)", "Replays", "Event, data, agent outputs, clock", "Team’s own",
     "4 synthetic (26 Oct 2026), 4 live (27 Oct 2026)"],
], [1.35, 0.95, 1.4, 1.1, 1.5], "Data sources", size=8.5)
R.p("The universe is RELIANCE (Energy); TCS, INFY, HCLTECH (IT); HDFCBANK, ICICIBANK, SBIN, AXISBANK (Banking); "
    "BHARTIARTL (Telecom); ITC, HINDUNILVR (FMCG); MARUTI, M&M (Auto); LT (Infra); SUNPHARMA (Pharma), generated "
    "from the instrument master by `scripts/build_universe.py`. **Responsible data handling:** no personal data is "
    "used; keys live only in a git-ignored `.env`; the Upstox token is read-only. The `demo_*` scenarios and preset "
    "events are fictional test inputs; the `real_*` scenarios were recorded from live data on 27 October 2026.")
R.h2("3.3 AI / ML Methods and Model Selection")
R.p("**LLM agents.** Each agent is a role prompt, a JSON input and a typed output schema. The News and Context "
    "Analysts use `openai/gpt-oss-20b` (temperature 0.1); the Decision Agent (0.2) and Risk Critic (0.3) use "
    "`openai/gpt-oss-120b` [@gptoss], both via the Groq API [@groq]; one `llm()` wrapper can switch to Ollama or "
    "Anthropic. Every output is validated with Pydantic [@pydantic]; an invalid answer is retried once with the error "
    "appended, and a second failure becomes NO_TRADE (`AGENT_OUTPUT_INVALID`).")
R.p("**Adversarial critique** is a one-round form of multi-agent debate [@du]: the Critic must find reasons the trade "
    "is wrong, quoting input numbers, but agree with low severity when evidence is clean; its verdict feeds rule R9. "
    "**Technical analysis** is deterministic pandas [@pandas] code: RSI-14 and ATR-14 with Wilder smoothing "
    "[@wilder], SMA 20/50/200, MACD (12, 26, 9) crossovers, relative volume and a trend label, so agents never "
    "invent indicator values. **Decision rules** form a small rule-based expert system (Table 3): each rule returns "
    "PASS, MODIFY or FAIL with a reason; any FAIL gives REJECT, else any MODIFY gives REDUCE, else APPROVE. Rules were "
    "chosen over a learned policy because they are deterministic, testable and explainable.")
R.table(["ID", "Rule", "Limit", "Outcome"], [
    ["R1", "Max position size", "2% of equity", "MODIFY (clamp)"], ["R2", "Max sector exposure", "10% per sector", "MODIFY / FAIL"],
    ["R3", "Min cash buffer", "10% stays cash", "MODIFY / FAIL"], ["R4", "Max open positions", "5", "FAIL"],
    ["R5", "Stop-loss required", "1%–8%", "FAIL"], ["R6", "Price freshness", "Quote ≤ 60 s old", "FAIL"],
    ["R7", "Min confidence", "Decision confidence ≥ 70", "FAIL"],
    ["R8", "Trading window", "Entries 09:20–15:15 IST, Mon–Fri (closed market: queued as AMO)", "FAIL"],
    ["R9", "Critic veto", "Reject + high severity fails; reduce shrinks to critic size", "FAIL / MODIFY"],
    ["R10", "Daily loss kill switch", "Day P&L ≤ −2% or kill switch on", "FAIL"],
    ["R11", "Max risk per trade", "Size × stop ≤ 0.10% of equity", "MODIFY"],
    ["R12", "No duplicate position", "No second BUY of a held stock", "FAIL"], ["R13", "Event recency", "News ≤ 24 h old", "FAIL"],
], [0.5, 1.6, 3.0, 1.2], "Rulebook R1–R13 (stockastic-rulebook@1.0.0)", size=9.5)
assert R.tab_n == 3
R.p("**Prompt design.** Prompts are versioned files (e.g. `critic@1.0.0`, stored with every run) that state units, "
    "forbid invented numbers, define each label, show the house limits and tell the Decision Agent that NO_TRADE is "
    "a good outcome on weak evidence. No retrieval is used; each agent gets all evidence in its input.")
R.h2("3.4 System Architecture")
fa = R.figure(FIG / "fig3_1_architecture.png", 4.3, "System architecture of STOCKASTIC")
R.p(f"In Figure {fa}, three sources feed adapters with one interface in three modes: live (Upstox and NSE RSS), mock "
    "(seeded synthetic market) and replay. Ingestion links events to symbols, the chart engine computes indicators, "
    "and the four agents run in sequence. The rulebook’s approved size drives the paper broker. Every stage writes to "
    "SQLite; FastAPI serves REST and streams stages to the Next.js dashboard by Server-Sent Events. A scheduler checks "
    "exits every 60 s in market hours, fills AMOs at the open, snapshots equity every 5 min and ingests events every 2 min.")
R.h2("3.5 Workflow / Algorithm")
fw = R.figure(FIG / "fig3_2_workflow.png", 2.8, "Decision workflow for one event")
R.p(f"Figure {fw} shows the decision points; in outline:")
R.code("""
run_pipeline(event):          # any exception or 2nd invalid answer -> NO_TRADE
    data     = adapter.fetch(event.symbol)               # else DATA_UNAVAILABLE
    news, chart, context = NewsAnalyst(..), ChartEngine(..), ContextAnalyst(..)
    proposal = DecisionAgent(event, news, chart, context, portfolio)
    if proposal.action == NO_TRADE: save story; return
    critique = RiskCritic(proposal, evidence)
    result   = Rulebook.evaluate(proposal, critique, portfolio, fresh_quote, clock)
    if result.final != REJECT: broker.buy(result.approved_size)  # or queue AMO
    save Decision Story (agent I/O, chart facts, rule checks, order)
""")
R.p("The rulebook applies hard gates (R4–R8, R10, R12, R13), then sizing in order: R1 clamps to 2%, R9 applies the "
    "critic’s size, R11 caps size × stop at 0.10%, R2 and R3 leave sector and cash room; a size below 0.1% fails.")
R.h2("3.6 Tools and Technologies")
R.table(["Component / purpose", "Tool / technology", "Version / details", "Reason for selection"], [
    ["Programming language", "Python; TypeScript", "Python 3.13.7 (tested; 3.11+ supported); TypeScript 5.9.2", "Rich data ecosystem; typed frontend"],
    ["Backend framework", "FastAPI [@fastapi] with Uvicorn", "FastAPI 0.167.0; Uvicorn 0.56.0", "Async REST and SSE; Pydantic integration"],
    ["Validation", "Pydantic [@pydantic]", "2.14.4", "Typed schemas for every agent output"],
    ["AI / LLM", "Groq API [@groq]: gpt-oss-20b, gpt-oss-120b [@gptoss]; optional Ollama or Anthropic", "Via one llm() wrapper; JSON mode", "Open-weight models with fast inference; provider can be swapped"],
    ["Data and indicators", "pandas [@pandas], NumPy", "pandas 3.1.2; NumPy 2.5.5", "Vectorised indicator maths"],
    ["Database / storage", "SQLite via SQLAlchemy [@sqlalchemy]", "SQLAlchemy 2.1.10; one database file per mode", "No server needed; enough for one user"],
    ["Market data", "Upstox API [@upstox]; NSE RSS [@nse]; httpx; feedparser", "httpx 0.29.0; feedparser 6.0.14", "Read-only Indian market data; official filings"],
    ["Frontend", "Next.js [@nextjs], React, Tailwind CSS", "Next.js 15.5.4; React 19.1.1; Tailwind 4.1.13", "App Router pages; fast UI development"],
    ["Charts", "Lightweight Charts [@lwcharts]; Recharts [@recharts]", "4.2.3; 2.15.4", "Candlesticks; equity curve"],
    ["Testing", "pytest", "9.2.0", "Unit, contract and replay tests"],
    ["Development / deployment", "macOS; Node.js; Git and GitHub", "Node.js 24.20.0; local run via run.sh / run.ps1", "No Docker or cloud by design"],
], [1.2, 1.75, 1.75, 1.6], "Tools and technologies (backend versions as resolved on 11 Dec 2026)", size=8.5)
assert R.tab_n == 4

# ============================================================================= CHAPTER 4
R.h1(new_page=CH_BREAK, text="CHAPTER 4: SYSTEM DESIGN AND IMPLEMENTATION")
R.h2("4.1 Detailed Design")
R.p("The backend has layers for data adapters, the deterministic engine (chart engine, rulebook, paper broker), the "
    "agents, the orchestrating pipeline, persistence and the API. Every adapter implements one `MarketData` interface "
    "(`ltp`, `daily_candles`, `intraday_candles`, `news`, `filings`, `key_ratios`, `market_context`, `now`, "
    "`session`); a `RecordingAdapter` captures every response so a run can be saved as a replay. Each data mode has "
    "its own SQLite file (Table 5). The API has 22 routes under `/api`, including `POST /pipeline/run`, the SSE stream "
    "`GET /pipeline/stream/{id}` (stages news, chart, context, decision, critic, rulebook, order, done), decisions, "
    "portfolio, rulebook and admin routes (kill switch, exit all, reset, mode).")
R.table(["Table", "Contents"], [
    ["events", "Filings and news: source, symbol, headline, time, unique hash"],
    ["snapshots", "Evidence per decision: quote, ratios, market context, chart facts"],
    ["agent_runs", "Per call: model, prompt version, input/output JSON, latency, tokens"],
    ["decisions", "Proposal, verdict, approved size, rule checks, mode, reason"],
    ["orders / positions", "Paper fills; positions with stop, target, exit reason, P&L"],
    ["pending_orders", "Queued after-market orders"],
    ["portfolio_snapshots / app_state", "Equity over time; cash, kill switch, simulation day"],
    ["whatif", "Chosen, cash, half-size and as-proposed branches, marked next day"],
], [2.0, 4.3], "Database tables", size=9)
R.h2("4.2 Module Description")
R.table(["Module", "Responsibility", "Input", "Output"], [
    ["data/upstox, nse_rss, instruments", "Live data, filings, universe", "Token, feed, master file", "Quotes, candles, events"],
    ["data/mock, replay, cache", "Synthetic market, replay, cache", "Seed or scenario", "Same interface as live"],
    ["engine/chart", "Indicators", "Candles, quote", "ChartFacts"],
    ["agents/llm, runner, schemas", "Provider wrapper, validation, retry", "Prompt, input, schema", "Validated output"],
    ["agents/news … critic, explain", "Agent roles", "Evidence JSON", "Typed outputs"],
    ["engine/rulebook", "Final decision", "Proposal, critique, portfolio", "Verdict, size, 13 checks"],
    ["engine/broker", "Paper fills and exits", "Approved size, quote", "Orders, positions, cash"],
    ["engine/pipeline, scheduler, api", "Orchestration, jobs, REST/SSE", "Event, clock, HTTP", "Decision Story"],
    ["frontend (Next.js)", "Dashboard", "API", "Five pages"],
], [1.9, 1.7, 1.4, 1.3], "Module description", size=9)
R.h2("4.3 Implementation Details")
R.bullets([
    "**Pipeline:** runs in a background thread, emits one SSE message per stage and stores the verdict, snapshots and "
    "a replay bundle; live runs are capped at 30 per day.",
    "**Paper broker:** fills at LTP × (1 ± 0.05%), whole shares, 0.1% costs per side; stop, target and time-stop "
    "exits checked every 60 s; a missing price skips the position instead of inventing one.",
    "**After-market orders:** queued when closed and filled at the open on a fresh price after re-checks; cancelled "
    "if the stock opens beyond the stop or gaps more than 3%.",
    "**Concurrency:** a lost-update race in `broker.py` found during testing (Section 4.6) was fixed with a "
    "`threading.Lock` around the cash and position update and a concurrent-buy test (commit [FIX COMMIT HASH]).",
    "**What-if and replay:** four what-if branches per decision, marked at the next close; `scripts/record_scenario.py` "
    "saves a run, and replay serves its recorded data and (re-validated) agent outputs under its clock.",
])
R.h2("4.4 AI Component / Agent Design")
R.table(["Agent", "Model / temp.", "Main inputs", "Output schema (fields)"], [
    ["News Analyst", "gpt-oss-20b / 0.1", "Event text, source, today’s move, headlines",
     "event_type, source_credibility, sentiment, materiality, likely_priced_in, confidence"],
    ["Context Analyst", "gpt-oss-20b / 0.1", "Ratios vs sector, FII/DII, VIX, Nifty, peers",
     "fundamental_view, sector_view, macro_view, supports_bullish_case, confidence"],
    ["Decision Agent", "gpt-oss-120b / 0.2", "Event, analyses, chart facts, portfolio, limits",
     "action, size_pct, stop_loss_pct, target_pct, holding_days, confidence, thesis"],
    ["Risk Critic", "gpt-oss-120b / 0.3", "Proposal and all evidence", "verdict, suggested_size_pct, objections, severity"],
    ["Explain (optional)", "gpt-oss-20b", "A finished Decision Story", "plain-English explanation"],
], [1.1, 1.05, 1.9, 2.25], "Agent configuration", size=8.5)
R.p("**Guardrails:** schema validation with one retry, then fail closed; the pipeline overwrites any symbol other than "
    "the event’s; indicators come from code; house limits are enforced by the rulebook, which has no LLM call; the data "
    "adapter is GET-only and a test scans for broker order endpoints; secrets stay in `.env`. Agents are stateless; all "
    "state is in SQLite. **Human oversight:** a kill switch (R10), exit-all and reset on the Risk page, and a full "
    "audit trail for every decision, including no-trades.")
R.h2("4.5 User Interface / Prototype")
R.p("Figures 3–6 were captured in Simulation mode on 11 December 2026; all prices and events are synthetic, and no "
    "personal data appears.")
f1 = R.figure(FIG / "fig4_1_terminal.png", 6.0, "Terminal: watchlist, candlestick chart with SMA 20/50 and recorded scenarios")
assert f1 == 3
f2 = R.figure(FIG / "fig4_2_demo_reject_crop.png", 5.2, "Live analysis of demo_reject: agent cards, R9 critic veto and the 13-rule checklist")
f4 = R.figure(FIG / "fig4_4_audit_trail_crop.png", 4.6, "Audit trail of the rejected L&T decision: event, agent outputs, outcome, what-if and market backdrop")
f5 = R.figure(FIG / "fig4_5_portfolio.png", 6.0, "Portfolio after five simulated trading days: positions, equity curve and orders")
R.h2("4.6 Challenges and Resolutions")
R.bullets([
    "**Invalid or mis-scaled agent output** (broken JSON, fractions for percentages): validation with one retry, unit "
    "instructions in prompts, fail closed.",
    "**API rate limits:** retry-after on HTTP 429, caching, usage tracking, a 30-run daily cap and LLM-free replays.",
    "**No API token early on:** a seeded synthetic market behind the same interface, plus Upstox contract tests.",
    "**LTP v3 keyed by symbol, not request key:** rows mapped back via `instrument_token`, covered by tests.",
    "**Night-time events:** AMO queueing with an opening-gap guard and the Upstox holiday calendar.",
    "**Trades proposed on stale news** in live recordings: rule R13 (news under 24 hours old).",
    "**Lost update on paper cash:** four replays started together; two buys filled 7 ms apart in separate threads, so "
    "the INFY purchase of ₹19,527.96 (13 shares at ₹1,500.65 plus ₹19.51 costs) was never deducted and cash showed "
    "₹9,91,351.06 instead of ₹9,71,823.10. Fixed with a `threading.Lock` around the read-modify-write in "
    "`broker.py` and a concurrent-buy test (commit [FIX COMMIT HASH]).",
])

# ============================================================================= CHAPTER 5
R.h1(new_page=CH_BREAK, text="CHAPTER 5: RESULTS AND DISCUSSION")
R.h2("5.1 Experimental Setup")
R.p("No model is trained, so there is no train/test split; the evaluation is behavioural, in four experiments.")
R.bullets([
    "**E1: Automated tests.** `python -m pytest -q` in `backend/` at commit `6074e74`; macOS (Darwin 25.4.0), Python "
    "3.13.7, versions as in Table 4; tests force the synthetic market, so no live API is touched.",
    "**E2: Replay reproducibility.** Each of the 8 recorded scenarios run through the full pipeline on a fresh "
    "database with recorded data and agent outputs (no LLM calls); verdict compared with the recording.",
    "**E3: Simulation run.** The four `demo_*` scenarios run one at a time on a fresh ₹10,00,000 account, then "
    "five simulated trading days (14–18 Dec 2026). The after-event prices are scripted: this shows mechanics, not "
    "performance.",
    "**E4: Agent evaluation.** `backend/scripts/eval_agents.py` (commit `84aab50`), 11 Dec 2026, 19:44–19:47 IST, "
    "DATA_MODE=mock, LLM_PROVIDER=groq: 5 synthetic preset events (INFY, ICICIBANK, LT, HDFCBANK, SUNPHARMA) × 2 "
    "runs = 10 runs with live LLM calls, account reset before each run. Per-call results are in "
    "`backend/data/eval/results.csv`; end-to-end times and approved sizes come from the evaluation database.",
])
R.h2("5.2 Results")
R.p("**E1.** All 63 tests passed (9.03 s; 1.29 s on a repeat run): rulebook 22 (every rule, including boundaries "
    "such as stop-loss 0.5%, 1%, 8%, 9%), replay 10 (verdicts, stage order, fail-closed after one invalid retry), "
    "Upstox contract 9, after-market orders 6, broker 5, chart 5, simulator 4, and the no-real-orders guard 2. After "
    "the broker fix in Section 4.6 the suite passes [TEST COUNT, e.g. 64/64].")
t_rep = R.next_tab()
R.p(f"**E2.** All eight scenarios reproduced their recorded verdict and stage order (Table {t_rep}).")
R.table(["Scenario (data)", "News: sentiment / materiality / source", "Decision Agent", "Risk Critic", "Rules not passed", "Final"], [
    ["demo_approve INFY (synthetic)", "bullish / 70 / official filing", "BUY 2%, stop 4%, conf. 85", "agree, medium", "none", "APPROVE 2%"],
    ["demo_reduce ICICIBANK (synthetic)", "bullish / 75 / official filing", "BUY 2%, stop 5%, conf. 78", "reduce to 1%, medium", "R9 MODIFY", "REDUCE 1%"],
    ["demo_reject LT (synthetic)", "bullish / 50 / official filing", "BUY 2%, stop 4%, conf. 78", "reject, high", "R9 FAIL", "REJECT"],
    ["demo_no_trade SUNPHARMA (synthetic)", "bullish / 50 / unverified", "NO_TRADE", "skipped", "–", "NO_TRADE"],
    ["real_hdfc_stale HDFCBANK (live)", "bullish / 70 / major media", "BUY 2%, stop 3.5%, conf. 78", "reduce to 1%, medium", "R9 MODIFY; R13 FAIL (30.6 h old)", "REJECT"],
    ["real_lt_results LT (live)", "bullish / 75 / major media", "NO_TRADE", "skipped", "–", "NO_TRADE"],
    ["real_maruti_miss MARUTI (live)", "bearish / 70 / major media", "NO_TRADE", "skipped", "–", "NO_TRADE"],
    ["real_tcs_rally TCS (live)", "bullish / 70 / major media", "BUY 2%, stop 5%, conf. 70", "agree, low", "R13 FAIL (103.6 h old)", "REJECT"],
], [1.35, 1.2, 1.05, 0.95, 1.0, 0.85], "Recorded scenario outcomes, replayed (E2); 8 of 8 reproduced", size=8.5)
R.p(f"**E3** (Figure {f5}; scripted synthetic prices). INFY was bought (13 shares at ₹1,500.65) and ICICIBANK at the "
    "reduced size (6 at ₹1,440.05); L&T and Sun Pharma produced no order. After five days cash was ₹9,71,823.10 and "
    "equity ₹10,00,700.54 (days 1–5: ₹10,00,056.64, ₹10,00,262.25, ₹10,00,331.80, ₹10,00,576.89, ₹10,00,700.54): "
    "P&L +₹700.54 (+0.070%) after ₹28.15 charges and ₹14.07 slippage (+₹742.76 before costs); INFY +₹614.51 "
    "(+3.15%), ICICIBANK +₹114.18 (+1.32%). The vetoed L&T stock fell 5.40% (₹3,934.02 to ₹3,721.47); the "
    "blocked 2% trade would have lost ₹1,080.57.")
R.h2("5.3 Performance Evaluation")
t_ag = R.next_tab()
R.p(f"Table {t_ag} gives E4 per agent. The Critic ran 3 times, not 10, because it is skipped when the Decision Agent "
    "chooses NO_TRADE. Latency covers attempts that returned (including rate-limit waits); errored attempts are not "
    f"timed, so end-to-end time (Table {t_ag + 1}) is the more complete measure.")
rows = []
labels = {"news": "News Analyst", "context": "Context Analyst", "decision": "Decision Agent", "critic": "Risk Critic"}
for a, s in AG.items():
    rows.append([labels[a], s["model"].split("/")[-1], str(s["n"]), f"{s['first']}/{s['n']}", str(s["retry"]),
                 f"{fmt(s['lat_mean'])} / {fmt(s['lat_med'])} / {fmt(s['lat_max'])}",
                 f"{fmt(s['tin'])} / {fmt(s['tout'])}", fmt(s["tok"])])
R.table(["Agent", "Model", "Calls", "Valid first try", "Retries", "Latency ms mean / median / max",
         "Tokens in / out (mean)", "Tokens per call (mean)"], rows,
        [1.0, 0.85, 0.5, 0.7, 0.55, 1.2, 0.8, 0.7], "Per-agent results (E4: 10 runs, Groq, synthetic events)", size=8.5)
pct_first = 100 * N_FIRST / N_INV
R.table(["Metric", "Value", "Test set / conditions", "Interpretation"], [
    ["First-try schema validity", f"{N_FIRST}/{N_INV} ({pct_first:.1f}%)", "E4: all agent invocations",
     "Most answers well-formed at once"],
    ["Validity after one retry", f"{N_INV}/{N_INV} (100%)", "E4", "Both invalid answers fixed by the retry"],
    ["Runs ending AGENT_OUTPUT_INVALID", "0/10", "E4", "Fail-closed path not needed"],
    ["LLM calls / invocations", f"{N_CALLS} / {N_INV}", "E4", "2 extra calls, one per retry"],
    ["End-to-end time per run", f"mean {E2E_MEAN:.1f} s (min {min(E2E_MS.values())/1000:.1f}, max {max(E2E_MS.values())/1000:.1f} s)",
     "E4, no UI stage delay", "Dominated by the larger model"],
    ["Tokens per run", f"mean {fmt(TOK_RUN_MEAN)} (min {fmt(min(RUN_TOK.values()))}, max {fmt(max(RUN_TOK.values()))}); total {fmt(TOK_TOTAL)}",
     "E4", "Higher when the Critic runs"],
    ["Final-decision consistency", "3/5 events", "E4: each event run twice", "Judgement varies between runs"],
    ["Replay reproducibility", "8/8 scenarios", "E2: no LLM calls", "Decisions reproduce exactly"],
    ["Automated tests", "63/63 before the fix; [TEST COUNT, e.g. 64/64] after", "E1", "Rules, broker, contracts, guard"],
], [1.5, 1.6, 1.4, 1.8], "Summary of measured metrics", size=8.5)
t_con = R.next_tab()
R.p(f"**Consistency between runs** (Table {t_con}). LT, HDFCBANK and SUNPHARMA ended in NO_TRADE both times. For "
    "**INFY** (REDUCE 1% vs APPROVE 2%), the other agents agreed in both runs (BUY 2%, stop 4%, confidence 85); only "
    "the Critic differed: in run 1 (after a retry) it asked to reduce to 1% with medium severity, so R9 cut the size; "
    "in run 2 it agreed with low severity. For **ICICIBANK** (NO_TRADE vs REDUCE 1%), in run 1 the Decision Agent "
    "(after a retry) judged the results priced in after a run-up of about 8% in the month and 3.4% on the day; in run "
    "2 it proposed BUY 2% with a 2% stop and the Critic’s reduction to 1% was applied by R9. News sentiment matched in "
    "all five events, but materiality varied (65 vs 30 for the Sun Pharma rumour, 50 vs 70 for L&T).")
R.table(["Event", "Stock", "Run 1", "Run 2", "Same?"], [
    ["approve", "INFY", "REDUCE (1%)", "APPROVE (2%)", "No"], ["reduce", "ICICIBANK", "NO_TRADE", "REDUCE (1%)", "No"],
    ["reject", "LT", "NO_TRADE", "NO_TRADE", "Yes"], ["no_trade", "HDFCBANK", "NO_TRADE", "NO_TRADE", "Yes"],
    ["rumour", "SUNPHARMA", "NO_TRADE", "NO_TRADE", "Yes"],
], [1.1, 1.2, 1.3, 1.3, 0.7], "Final decision per event across two runs (E4)", size=9.5)
R.h2("5.4 Comparison with Baseline / Existing Method")
t_base = R.next_tab()
R.p("The baseline executes the Decision Agent’s proposal as given, without the Critic and rulebook, on the same "
    f"inputs: the 8 scenarios of E2 and the 10 runs of E4 (Table {t_base}).")
R.table(["Measure", "LLM-only baseline", "Full system (Critic + Rulebook)"], [
    ["E2: BUY proposals executed", "5 of 8 scenarios", "2 (INFY 2%, ICICIBANK 1%)"],
    ["E2: equity committed", "10.0%", "3.0%"],
    ["E2: trades blocked", "0", "3 (R9 critic veto once; R13 stale news twice)"],
    ["E4: BUY proposals executed", "3 of 10 runs", "3, two of them reduced by R9"],
    ["E4: equity committed", "6.0%", "4.0%"],
    ["E4: largest risk per trade (size × stop)", "0.08% (2% × 4%)", "0.08%; the others 0.04% and 0.02%"],
], [2.2, 1.8, 2.3], "LLM-only baseline versus the full system on the same inputs", size=9.5)
R.p("The critic and rulebook only ever reduced exposure: they blocked two live proposals on news 30.6 and 103.6 hours "
    "old and vetoed the synthetic L&T buy into a risk-off market at RSI 78.2. No profitability comparison was made: "
    "the sample is small, largely synthetic, and the E3 aftermath is scripted.")
R.h2("5.5 Discussion")
R.p("**Strengths.** Output was reliable (31/33 valid first try, all after one retry, no AGENT_OUTPUT_INVALID run). "
    "The Decision Agent was conservative, choosing NO_TRADE in 7 of 10 runs, including the bearish HDFC Bank event, "
    "the unverified rumour and L&T in a risk-off market. The rules caught what the models missed: both live BUY "
    "proposals (TCS, HDFC Bank) were rejected by R13 for stale news, although for TCS both the Decision Agent and "
    "Critic favoured the trade.")
R.p("**Variation, and why it stayed safe.** Two of five events changed verdict and materiality moved by up to 35 "
    "points, owing to non-zero temperature, borderline cases (is an 8% run-up “priced in”?) and the retry path. Yet "
    "every executed trade stayed within limits: sizes at most 2%, risk per trade at most 0.08% against 0.10%, stops "
    "(4% and 2%) inside 1–8%, and no rule failed on any executed trade. Variation changed how much was traded, never "
    f"whether limits held. **Latency:** the Decision Agent averaged {AG['decision']['lat_mean']/1000:.1f} s and a run "
    f"{E2E_MEAN:.1f} s, fine for filings but not for intraday trading.")
R.h2("5.6 Limitations, Risks and Ethical Considerations")
R.bullets([
    "**Small, mostly synthetic sample:** 10 runs on 5 synthetic events; 8 replays, 4 synthetic. Rates are uncertain.",
    "**No back-test or profitability evidence;** after-event prices in simulation are scripted.",
    "**Untested paths:** on the reject event the Decision Agent chose NO_TRADE itself in both runs, so the rulebook’s "
    "REJECT path was not exercised in E4 (only in replays and unit tests); SELL exits and live R6/R8 checks were not "
    "evaluated.",
    "**Hallucination and variation:** validation guarantees format, not truth; mitigated by code indicators, prompts, "
    "the critic and the rulebook. Rule thresholds are team judgements, not fitted to data.",
    "**Third-party dependence:** Upstox, NSE and the LLM provider (event text and market data, no personal data, are "
    "sent to it); outages end in NO_TRADE. Results do not transfer beyond 15 large-cap, long-only stocks.",
    "**Real-money misuse** is the main risk. This is a paper-trading prototype, not investment advice, which in India "
    "is regulated by SEBI [@sebi]. There is no broker order integration, the adapter is GET-only, and a test fails "
    "if an order endpoint appears.",
    "**Rumours and oversight:** confidence is capped for unverified sources, and the agent stayed out of the rumour "
    "in both runs; a kill switch, exit-all and full audit trail keep a person in charge. No decisions about people "
    "are made.",
])

# ============================================================================= CHAPTER 6
R.h1(new_page=CH_BREAK, text="CHAPTER 6: CONCLUSION AND FUTURE WORK")
R.h2("6.1 Conclusion")
R.p("STOCKASTIC lets four LLM agents, including an adversarial critic, analyse NSE events and gives the final decision "
    "to a deterministic, unit-tested rulebook, with execution confined to a paper broker. The prototype works end to "
    f"end. Agent output was well-formed at the first attempt {pct_first:.1f}% of the time and always after one retry, "
    "decisions replay exactly, and although judgement varied between identical runs, every executed trade stayed "
    "within the limits and stale-news trades the models favoured were blocked. Language models are useful readers "
    "and arguers; deterministic rules should keep the final say.")
R.h2("6.2 Objectives Achieved")
R.table(["Objective", "Evidence / deliverable", "Status"], [
    ["O1: four-agent pipeline with schema validation, measured", f"agents/, prompts/; Tables {t_ag}–{t_con}: 31/33 valid first try, 33/33 after retry, latency and tokens per agent",
     "Achieved (small sample)"],
    ["O2: deterministic rulebook R1–R13 with tests", "engine/rulebook.py, rulebook.v1.json; 22 rulebook tests passing", "Achieved"],
    ["O3: paper broker and no-real-orders guarantee", "engine/broker.py; broker, AMO and guard tests passing; concurrency fix [FIX COMMIT HASH]", "Achieved"],
    ["O4: reproducible decisions via replay", f"8 recorded scenarios; 8/8 reproduced (Table {t_rep})", "Achieved"],
    ["O5: audit trail and live dashboard", "SQLite Decision Stories; SSE stream; Figures 3–6", "Achieved"],
], [2.0, 3.1, 1.2], "Objectives and evidence", size=9.5)
R.h2("6.3 Future Enhancements")
R.bullets([
    "Evaluate on more events and repeats, including historical NSE events with point-in-time data, with confidence intervals.",
    "Back-test against no-trade, LLM-only and rules-only baselines; exercise REJECT, SELL and live R6/R8 paths.",
    "Reduce variation (lower temperature, majority vote over critic samples); test threshold sensitivity; pin versions.",
])

# ============================================================================= REFERENCES
R.h1("REFERENCES", new_page=False)
REF_ANCHOR = doc.add_paragraph()

# ============================================================================= APPENDICES
R.h1("APPENDICES", new_page=False)
R.h2("APPENDIX A: TEAM CONTRIBUTIONS")
R.p("Code was written on one shared laptop, so most commits are under Nakshtra Agrawal’s account; `72c5088` and "
    "`84aab50` are under Daniyal Rangwala’s, and `c844016` and [FIX COMMIT HASH] under Aditya Mishra’s. The file-level "
    "mapping is in `CONTRIBUTIONS.md` [@repo]; no history has been rewritten.")
R.table(["Student name / USN", "Tasks performed", "Evidence / module owned"], [
    ["Daniyal Rangwala\n" + USN["Daniyal Rangwala"],
     "AI agents and LLM layer: provider-agnostic LLM helper; the five agent prompts; News, Context, Decision, Critic "
     "and Explain agents; schema validation with one retry; agent test script; agent evaluation (E4). Reviewed and "
     "revised Chapters 3 and 4; final edit of the report.",
     "agents/llm.py (72c5088, own account); agents/schemas.py, runner.py (383b6e8); news, context, decision, critic "
     "agents and prompts (554c49b–978cfdb); explain agent (e627669, shared commit); scripts/try_agents.py "
     "(19d63b6, shared); scripts/eval_agents.py and data/eval/results.csv (84aab50, own account)"],
    ["Aditya Mishra\n" + USN["Aditya Mishra"],
     "Market data and technical analysis: chart-engine indicators and tests; 15-stock universe from the instrument "
     "master; NSE announcements feed; market hours and after-market orders; recording of real-market scenarios; "
     "fix of the broker concurrency race. Reviewed and revised Chapters 2 and 5.",
     "engine/chart.py, tests/test_chart.py (c844016, own account); scripts/build_universe.py, data/instruments.py, "
     "config/universe.json (f02af51); data/nse_rss.py (b9b157e); AMO logic and tests/test_amo.py (3e64cc1); "
     "scripts/record_scenario.py, data/scenarios/real_*.json (19d63b6, shared); broker lock and concurrent-buy "
     "test ([FIX COMMIT HASH], own account)"],
    ["Nakshtra Agrawal\n" + USN["Nakshtra Agrawal"],
     "System integration, rules engine and frontend: FastAPI backend, SQLite schema, API routes, SSE and background "
     "jobs; Upstox integration and synthetic market; rulebook R1–R13 and its tests; paper broker and "
     "no-real-orders guard; pipeline orchestration; Next.js dashboard; run scripts and README; all pull-request "
     "merges. Reviewed and revised Chapters 1 and 6 and the appendices.",
     "main.py, settings.py, db/, api/routes.py, scheduler.py (7ab978f, 95d2d58, e627669); data/upstox.py, mock.py "
     "(3e0e6dd, c2eb3c2, 94cd5d6); engine/rulebook.py, tests/test_rulebook.py (c356a0d, fee60af); engine/broker.py "
     "(5acc40f); tests/test_no_real_orders.py (354aca0); engine/pipeline.py (b0b7fd8); frontend/ (7c457ae, "
     "07e925d); README, run scripts (a2f56c8); merges #1–#7"],
], [1.3, 2.5, 2.5], "Team contributions", size=8.5)
R.p("**Report.** Drafting of this report was AI-assisted, using Claude [@claude]; each member reviewed and revised "
    "their own chapters as listed above, and Daniyal Rangwala made the final edit. The report files are committed "
    "from Daniyal Rangwala’s account with commit messages that name the reviewing member.")

R.h2("APPENDIX B: ADDITIONAL RESULTS / SCREENSHOTS")
R.p("Per-run E4 results (10 runs: verdicts, retries, LLM calls, tokens and latency per call) are in "
    "`backend/data/eval/results.csv` at commit `84aab50` [@repo]; the screenshots are Figures 3–6.")

R.h2("APPENDIX C: SAMPLE INPUTS AND OUTPUTS")
R.p("`demo_reject` (fictional synthetic event; abridged from `backend/data/scenarios/demo_reject.json`):")
R.code("""
event:    L&T wins 'large' order (Rs 2,500-5,000 crore); synthetic filing, 26 Oct
market:   LT 3,934.02 (+3.80%); FII net -4,812.3 cr; India VIX 19.4; Nifty -1.42%
chart:    uptrend, MACD bullish cross, RSI-14 78.2 (overbought), ATR 2.06%
news:     {order_win, official_filing, bullish, materiality 50, confidence 90}
context:  {fundamentals strong, sector neutral, macro risk_off, bullish case: no}
decision: {BUY LT, size 2.0%, stop 4.0%, target 8.0%, hold 7 days, confidence 78}
critic:   {reject, severity high, size 0.0, objections: RSI 78.2 overbought;
           already +3.8% today; risk-off (VIX 19.4, FII selling); P/E 33.6 vs 30.1}
rulebook: REJECT, size 0.0 (stockastic-rulebook@1.0.0): R9 Critic veto FAIL;
          R11 PASS (risk 0.080%); all other rules PASS; order: none
""")

R.h2("APPENDIX D: REPRODUCIBILITY DETAILS")
R.p("Results at commits `6074e74` (E1–E3) and `84aab50` (E4). Python 3.11+ (tested 3.13.7), Node.js (tested "
    "24.20.0); keys needed only for live mode. Windows: `run.ps1`.")
R.code("""
git clone https://github.com/nakshtraagrawal/stockastic && cd stockastic
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt
(cd frontend && npm install) && cp .env.example .env
bash run.sh                          # dashboard :3000, API :8000
cd backend && .venv/bin/python -m pytest -q          # E1, E2 (offline)
.venv/bin/python scripts/eval_agents.py               # E4 (needs GROQ_API_KEY)
# E3: Simulation > Risk > "Clear journal and reset account";
#     run the four demo_* scenarios one at a time, then "+5"
""")
R.p("**`.env` settings (never committed):** `UPSTOX_ANALYTICS_TOKEN`, `LLM_PROVIDER` (groq/ollama/anthropic), "
    "`GROQ_API_KEY`, `ANTHROPIC_API_KEY`, `LLM_MODEL_FAST`, `LLM_MODEL_STRONG`, `OLLAMA_BASE_URL`, `DATA_MODE` "
    "(live/mock/replay), `STARTING_CAPITAL`, `MAX_PIPELINE_RUNS_PER_DAY`, `DATABASE_URL`, `MOCK_REGIME`, "
    "`STAGE_DELAY_S`. No keys are included in this report.", align="left")

# ============================================================================= CHECKLIST
R.h1("TEAM SUBMISSION CHECKLIST", new_page=False)
for item in [
    "Cover page contains the correct project title, batch number, student names and USNs.",
    "Certificate and declaration are completed and signed as instructed.",
    "Abstract, keywords, contents, list of figures/tables and abbreviations are updated.",
    "Problem statement, objectives, scope and expected outcomes are clear and consistent.",
    "Related work is cited and a defensible technical gap is stated.",
    "Dataset sources, licences/permissions and preprocessing are documented.",
    "Architecture, methodology, implementation and tools are explained.",
    "Results are genuine, reproducible where possible, and supported by evidence.",
    "Testing, limitations, risks and ethical considerations are discussed.",
    "All figures, tables, code, datasets, models and external resources are appropriately acknowledged.",
    "References and in-text citations are consistent.",
    "All placeholders and instructional notes have been removed.",
    "The final report has been proofread and exported to PDF if required.",
]:
    R.p("☐  " + item, align="left", after=1)
R.h1("TEAM DETAILS FOR REVIEW")
R.table(["Field", "Details"], [
    ["Batch number", BATCH_TEXT], ["Project title", TITLE],
    ["Course / semester", "Artificial Intelligence (2415E552) / Semester V, 2026–2027"],
    ["Project guide", "Dr Jagadeesh Sai D, Associate Professor"], ["Date of submission", ""],
    ["Repository / demo link (if permitted)", "https://github.com/nakshtraagrawal/stockastic"],
], [2.6, 3.7], size=10.5)

# ============================================================================= finish
R.reference_list(REF_ANCHOR)
doc.core_properties.title = TITLE
doc.core_properties.author = "Nakshtra Agrawal, Aditya Mishra, Daniyal Rangwala"
doc.core_properties.subject = "AI Course Project Report, 2415E552"
# static TOC / LOF / LOT, page numbers from a LibreOffice render (see toc_pass.py)
import json, os
_pj = os.environ.get("PAGES_JSON")
PAGES = json.load(open(_pj)) if _pj and os.path.exists(_pj) else {}
toc, lof, lot = R.collect_entries()
R.static_list(TOC_MARK, toc, PAGES)
R.static_list(LOF_MARK, lof, PAGES)
R.static_list(LOT_MARK, lot, PAGES)
json.dump({"toc": toc, "lof": lof, "lot": lot}, open(os.environ.get("ENTRIES_JSON", "/dev/null"), "w"))
# the document must end with a paragraph after the last table: make that spacer 1 pt so it cannot start a page
_last = doc.paragraphs[-1]
assert not _last.text.strip()
_last.paragraph_format.space_before = Pt(0)
_last.paragraph_format.space_after = Pt(0)
_last.paragraph_format.line_spacing = Pt(1)
_rpr = _last._p.get_or_add_pPr()
from docx.oxml import OxmlElement as _OE
from docx.oxml.ns import qn as _qn
_r = _OE("w:rPr"); _sz = _OE("w:sz"); _sz.set(_qn("w:val"), "2"); _r.append(_sz); _rpr.append(_r)
R.save(OUT)
print("saved", OUT, "| figures", R.fig_n, "| tables", R.tab_n, "| refs", len(R.ref_order))
for i, k in enumerate(R.ref_order, 1):
    print(i, k)
