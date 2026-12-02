from app.agents.runner import AgentResult, run_agent
from app.agents.schemas import ExplainOutput


def explain(story: dict) -> AgentResult:
    return run_agent("explain", ExplainOutput, story, tier="fast", temperature=0.3)
