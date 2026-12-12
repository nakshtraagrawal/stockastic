"""Render Fig 3.1 (architecture) and Fig 3.2 (workflow) for the project report. Run: python report/make_diagrams.py"""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Polygon

OUT = Path(__file__).parent / "figures"
plt.rcParams["font.family"] = "Times New Roman"
C = {"data": "#DCE8F5", "code": "#E3F1E0", "llm": "#EFE3F6", "store": "#FBEBD6", "ui": "#F3F3F3", "edge": "#33475B"}


def box(ax, x, y, w, h, text, kind, fs=10, bold=False):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=C[kind], ec=C["edge"], lw=1.1))
    ax.text(x, y, text, ha="center", va="center", fontsize=fs, weight="bold" if bold else "normal", wrap=True)


def arrow(ax, a, b, label=None, fs=8.5):
    ax.annotate("", xy=b, xytext=a, arrowprops=dict(arrowstyle="-|>", color=C["edge"], lw=1.1))
    if label:
        ax.text((a[0] + b[0]) / 2 + 0.08, (a[1] + b[1]) / 2, label, fontsize=fs, color="#555", va="center")


def architecture():
    fig, ax = plt.subplots(figsize=(10, 11.5))
    ax.set_xlim(0, 10); ax.set_ylim(0, 11.5); ax.axis("off")
    # sources
    for x, t in [(1.7, "NSE announcements\nRSS feed"), (5, "Upstox API (read-only)\nLTP, candles, news, ratios,\nFII/DII, VIX, Nifty, calendar"),
                 (8.3, "Upstox instrument\nmaster (15-stock universe)")]:
        box(ax, x, 10.7, 2.9 if x != 5 else 3.2, 1.0, t, "data", 9.5)
    box(ax, 5, 9.1, 8.6, 0.9, "Data adapters (app/data): Live (Upstox + RSS) | Mock (seeded synthetic market) | Replay (recorded scenario)\n"
        "common MarketData interface + timestamped cache", "data", 9.5, True)
    for x in (1.7, 5, 8.3):
        arrow(ax, (x, 10.2), (x, 9.55))
    box(ax, 2.3, 7.7, 3.6, 0.8, "Event ingestion (engine/ingest.py)\nfilings + news linked to universe", "code", 9.5)
    box(ax, 7.3, 7.7, 3.8, 0.8, "Chart engine (engine/chart.py, no LLM)\nRSI-14, SMA 20/50/200, MACD, ATR, trend", "code", 9.5)
    arrow(ax, (2.3, 8.65), (2.3, 8.1)); arrow(ax, (7.3, 8.65), (7.3, 8.1))
    # agents band
    ax.add_patch(FancyBboxPatch((0.4, 4.85), 9.2, 2.1, boxstyle="round,pad=0.02,rounding_size=0.1", fc="none",
                                ec="#8A5BA6", lw=1.2, ls="--"))
    ax.text(0.6, 5.02, "LLM agents via llm() wrapper (Groq gpt-oss-20b / 120b, Ollama, Anthropic); outputs validated by Pydantic",
            fontsize=9, color="#6B3F85", style="italic")
    xs = [1.55, 3.85, 6.15, 8.45]
    names = ["News Analyst\n(fast model)", "Context Analyst\n(fast model)", "Decision Agent\n(strong model)", "Risk Critic\n(strong, adversarial)"]
    for x, t in zip(xs, names):
        box(ax, x, 5.8, 2.0, 1.0, t, "llm", 10, True)
    for a, b in zip(xs, xs[1:]):
        arrow(ax, (a + 1.0, 5.8), (b - 1.0, 5.8))
    arrow(ax, (2.3, 7.3), (1.55, 6.3)); arrow(ax, (7.3, 7.3), (6.15, 6.3)); ax.text(7.0, 6.55, "chart facts", fontsize=8.5, color="#555")
    box(ax, 5, 3.9, 6.4, 0.9, "RULEBOOK (engine/rulebook.py) - pure deterministic Python, R1-R13\nany FAIL => REJECT; any MODIFY => REDUCE; else APPROVE",
        "code", 9.5, True)
    arrow(ax, (8.45, 5.3), (6.6, 4.35)); ax.text(7.95, 4.55, "proposal + critique", fontsize=8.5, color="#555")
    box(ax, 3.0, 2.55, 3.8, 0.9, "Paper broker (engine/broker.py)\nfill = LTP x (1 +/- 0.05%), 0.1% costs,\nstops/targets, after-market orders", "code", 9)
    box(ax, 7.3, 2.55, 3.4, 0.9, "SQLite: events, agent_runs, decisions,\norders, positions, snapshots, whatif", "store", 9)
    arrow(ax, (4.2, 3.45), (3.4, 3.0), "approved size"); arrow(ax, (4.9, 2.55), (5.6, 2.55)); arrow(ax, (6.0, 3.45), (7.0, 3.0), "Decision Story")
    box(ax, 5, 1.15, 8.6, 0.9, "FastAPI (/api, REST + Server-Sent Events per stage)  ->  Next.js 15 terminal:\n"
        "Terminal | Journal | Audit trail | Portfolio | Risk", "ui", 9.5, True)
    arrow(ax, (7.3, 2.1), (7.3, 1.6))
    ax.text(5, 0.25, "Scheduler thread: exits every 60 s, AMO fills at open, equity snapshot every 5 min, ingestion every 2 min",
            ha="center", fontsize=8.5, color="#555")
    fig.savefig(OUT / "fig3_1_architecture.png", dpi=220, bbox_inches="tight"); plt.close(fig)


def workflow():
    fig, ax = plt.subplots(figsize=(8.6, 13))
    ax.set_xlim(0, 10); ax.set_ylim(0, 15); ax.axis("off")
    W, H, X = 5.4, 0.72, 4.2

    def step(y, t, kind="code"):
        box(ax, X, y, W, H, t, kind, 9.5)

    def diamond(y, t):
        ax.add_patch(Polygon([(X, y + 0.55), (X + 2.0, y), (X, y - 0.55), (X - 2.0, y)], fc="#FFF6CC", ec=C["edge"], lw=1.1))
        ax.text(X, y, t, ha="center", va="center", fontsize=9)

    def end(x, y, t, col="#F6D5D5"):
        ax.add_patch(FancyBboxPatch((x - 1.3, y - 0.33), 2.6, 0.66, boxstyle="round,pad=0.02,rounding_size=0.3", fc=col, ec=C["edge"]))
        ax.text(x, y, t, ha="center", va="center", fontsize=9, weight="bold")

    end(X, 14.5, "Start: event selected", "#DCE8F5")
    step(13.6, "Load event; link to universe symbol", "data")
    diamond(12.6, "Symbol + price\navailable?")
    step(11.6, "Fetch quotes, candles, news, ratios,\nFII/DII, VIX, Nifty (adapter, cached)", "data")
    step(10.6, "News Analyst (LLM) -> validated JSON", "llm")
    step(9.75, "Chart engine (deterministic indicators)")
    step(8.9, "Context Analyst (LLM) -> validated JSON", "llm")
    step(8.05, "Decision Agent (LLM): BUY / SELL / NO_TRADE", "llm")
    diamond(7.05, "Action =\nNO_TRADE?")
    step(6.05, "Risk Critic (LLM): agree / reduce / reject", "llm")
    step(5.15, "Rulebook R1-R13 on fresh price\n(PASS / MODIFY / FAIL per rule)")
    diamond(4.1, "Any FAIL?")
    step(3.05, "Size = after all MODIFY rules\n(APPROVE or REDUCE)")
    diamond(2.0, "Market\nopen?")
    end(2.6, 0.75, "Paper fill now", "#E3F1E0"); end(6.6, 0.75, "Queue AMO for next open", "#E3F1E0")
    end(8.6, 12.6, "NO_TRADE\nDATA_UNAVAILABLE"); end(8.6, 7.05, "NO_TRADE\n(recorded)"); end(8.6, 4.1, "REJECT\n(size 0)")
    seq = [14.17, 13.96, 13.24, 13.15, 12.05, 11.96, 11.24, 10.96, 10.24, 10.11, 9.39, 9.26, 8.54, 8.41, 7.69, 7.6]
    for a, b in zip(seq[::2], seq[1::2]):
        arrow(ax, (X, a), (X, b))
    for a, b in [(6.5, 6.41), (5.69, 5.51), (4.79, 4.65), (3.55, 3.41), (2.69, 2.55)]:
        arrow(ax, (X, a), (X, b))
    arrow(ax, (X, 6.5), (X, 6.41))
    ax.text(X + 0.12, 12.0, "yes", fontsize=8.5); ax.text(X + 0.12, 6.45, "no", fontsize=8.5)
    ax.text(X + 0.12, 3.5, "no", fontsize=8.5)
    for y, lab in [(12.6, "no"), (7.05, "yes"), (4.1, "yes")]:
        arrow(ax, (X + 2.0, y), (7.3, y)); ax.text(X + 2.2, y + 0.12, lab, fontsize=8.5)
    arrow(ax, (X - 0.6, 1.72), (2.6, 1.08)); ax.text(2.7, 1.5, "yes", fontsize=8.5)
    arrow(ax, (X + 0.6, 1.72), (6.6, 1.08)); ax.text(5.9, 1.5, "no", fontsize=8.5)
    ax.text(7.15, 9.75, "Any invalid agent JSON\n(after 1 retry), missing data\nor exception at any step\n=> NO_TRADE (fail closed)",
            fontsize=8.5, color="#8B1E1E", va="center")
    ax.text(X, 0.05, "Every path saves a Decision Story (agent I/O, chart facts, rule checks, order) to SQLite",
            ha="center", fontsize=8.5, color="#555")
    fig.savefig(OUT / "fig3_2_workflow.png", dpi=220, bbox_inches="tight"); plt.close(fig)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    architecture(); workflow()
    print("wrote", *sorted(p.name for p in OUT.glob("*.png")))
