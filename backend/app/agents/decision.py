from app.agents.runner import AgentResult, run_agent
from app.agents.schemas import DecisionOutput


def decide(event: dict, symbol: str, news: dict, chart: dict, context: dict, portfolio: dict,
           house_limits: dict, cached: dict | None = None) -> AgentResult:
    payload = {
        "event": event, "symbol": symbol, "news_analysis": news, "chart_facts": chart,
        "context_analysis": context, "portfolio": portfolio, "house_limits": house_limits,
    }
    return run_agent("decision", DecisionOutput, payload, tier="strong", temperature=0.2, cached=cached)
