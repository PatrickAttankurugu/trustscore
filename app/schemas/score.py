from pydantic import BaseModel, Field
from uuid import UUID
from datetime import datetime
from enum import Enum


class RiskTier(str, Enum):
    very_low = "very_low"
    low = "low"
    medium = "medium"
    high = "high"
    very_high = "very_high"


class FactorContribution(BaseModel):
    feature_name: str
    description: str
    impact: float  # positive = score increase, negative = decrease
    category: str


class ScoreRequest(BaseModel):
    subject_id: UUID
    force_refresh: bool = False


class ScoreBulkRequest(BaseModel):
    subject_ids: list[UUID] = Field(min_length=1, max_length=100)
    force_refresh: bool = False


class ScoreResponse(BaseModel):
    id: UUID
    subject_id: UUID
    score: int = Field(ge=300, le=850)
    confidence: float = Field(ge=0.0, le=1.0)
    risk_tier: RiskTier
    segment_used: str
    top_factors: list[FactorContribution]
    data_sources_used: list[str]
    model_version: str
    generated_at: datetime
    valid_until: datetime

    model_config = {"from_attributes": True}


class ScoreBulkResponse(BaseModel):
    scores: list[ScoreResponse]
    failed: list[dict]  # subject_ids that failed with reasons


class ScoreExplanation(BaseModel):
    score_id: UUID
    subject_id: UUID
    score: int
    all_factors: list[FactorContribution]
    summary_en: str
    summary_fr: str
    model_version: str
    generated_at: datetime
