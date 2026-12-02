from app.agents.runner import AgentResult, run_agent
from app.agents.schemas import CriticOutput


def critique(proposal: dict, event: dict, news: dict, chart: dict, context: dict, portfolio: dict,
             cached: dict | None = None) -> AgentResult:
    payload = {
        "proposed_trade": proposal, "event": event, "news_analysis": news, "chart_facts": chart,
        "context_analysis": context, "portfolio": portfolio,
    }
    return run_agent("critic", CriticOutput, payload, tier="strong", temperature=0.3, cached=cached)
