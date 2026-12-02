from app.agents.runner import AgentResult, run_agent
from app.agents.schemas import ContextOutput


def analyse(company: dict, key_ratios: dict, market: dict, peer_moves: dict[str, float | None],
            cached: dict | None = None) -> AgentResult:
    payload = {
        "company": {"symbol": company["symbol"], "name": company.get("display_name", company["name"]),
                    "sector": company["sector"]},
        "key_ratios_company_vs_sector": key_ratios,
        "market": market,
        "sector_peers_move_today_pct": peer_moves,
    }
    return run_agent("context", ContextOutput, payload, tier="fast", temperature=0.1, cached=cached)
