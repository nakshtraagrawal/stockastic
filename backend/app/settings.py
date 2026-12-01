"""App settings loaded from the repo-root .env file."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
CONFIG_DIR = BACKEND_DIR / "app" / "config"
PROMPTS_DIR = BACKEND_DIR / "prompts"
SCENARIOS_DIR = BACKEND_DIR / "data" / "scenarios"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(REPO_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    upstox_analytics_token: str = ""
    llm_provider: str = "ollama"  # ollama | groq | anthropic
    llm_model_fast: str = "qwen3:4b"
    llm_model_strong: str = "qwen3:4b"
    ollama_base_url: str = "http://localhost:11434"
    groq_api_key: str = ""
    anthropic_api_key: str = ""
    data_mode: str = "mock"  # mock | live | replay
    replay_scenario: str = "demo_approve"  # used when DATA_MODE=replay for the global adapter
    starting_capital: float = 1_000_000
    max_pipeline_runs_per_day: int = 30
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'stockastic_{mode}.db').as_posix()}"  # {mode} -> live|mock|replay

    # Mock-mode knobs
    mock_seed: int = 42
    mock_regime: str = "neutral"  # risk_on | neutral | risk_off
    mock_stale_data: bool = False  # True => LTP as_of is 5 minutes old (tests R6)

    # Demo pacing: seconds to pause between pipeline stages so the UI animation is visible
    stage_delay_s: float = 0.6
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    # Strip inline comments like "ollama   # ollama | groq" that some .env editors leave in values
    for field in ("llm_provider", "data_mode", "llm_model_fast", "llm_model_strong", "mock_regime", "database_url",
                  "replay_scenario"):
        v = getattr(s, field)
        if isinstance(v, str) and "#" in v:
            setattr(s, field, v.split("#", 1)[0].strip())
    s.data_mode = s.data_mode.lower()
    s.llm_provider = s.llm_provider.lower()
    if s.database_url.startswith("sqlite:///./"):
        s.database_url = f"sqlite:///{(BACKEND_DIR / s.database_url[len('sqlite:///./'):]).as_posix()}"
    return s
