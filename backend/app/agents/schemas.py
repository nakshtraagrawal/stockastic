"""Pydantic output schemas for every LLM agent (CLAUDE.md §7)."""
from typing import Literal

from pydantic import BaseModel, Field


class NewsOutput(BaseModel):
    event_type: Literal["earnings", "order_win", "m_and_a", "buyback", "dividend", "management",
                        "regulatory", "rating", "other"]
    summary: str
    source_credibility: Literal["official_filing", "major_media", "minor_media", "unverified"]
    sentiment: Literal["bullish", "bearish", "neutral"]
    materiality: int = Field(ge=0, le=100)
    likely_priced_in: bool
    confidence: int = Field(ge=0, le=100)
    key_points: list[str]


class ContextOutput(BaseModel):
    fundamental_view: Literal["strong", "average", "weak"]
    sector_view: Literal["tailwind", "neutral", "headwind"]
    macro_view: Literal["risk_on", "neutral", "risk_off"]
    notes: list[str]
    supports_bullish_case: bool
    confidence: int = Field(ge=0, le=100)


class DecisionOutput(BaseModel):
    action: Literal["BUY", "SELL", "NO_TRADE"]
    symbol: str
    size_pct_of_equity: float = Field(ge=0, le=100)
    stop_loss_pct: float = Field(ge=0, le=50)
    target_pct: float = Field(ge=0, le=100)
    holding_period_days: int = Field(ge=0, le=365)
    confidence: int = Field(ge=0, le=100)
    thesis: str
    key_risks: list[str]


class CriticOutput(BaseModel):
    verdict: Literal["agree", "reduce", "reject"]
    suggested_size_pct: float = Field(ge=0, le=100)
    objections: list[str]
    severity: Literal["low", "medium", "high"]


class ExplainOutput(BaseModel):
    explanation: str
