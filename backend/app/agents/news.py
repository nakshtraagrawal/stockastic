from app.agents.runner import AgentResult, run_agent
from app.agents.schemas import NewsOutput


def analyse(event: dict, company: dict, recent_headlines: list[str], pct_change_today: float | None,
            cached: dict | None = None) -> AgentResult:
    payload = {
        "event": event,
        "company": {"symbol": company["symbol"], "name": company.get("display_name", company["name"]),
                    "sector": company["sector"]},
        "stock_move_today_pct": pct_change_today,
        "other_recent_headlines": recent_headlines[:8],
    }
    return run_agent("news", NewsOutput, payload, tier="fast", temperature=0.1, cached=cached)
