from pydantic import BaseModel
from datetime import datetime


class HealthResponse(BaseModel):
    status: str
    version: str
    database: str
    redis: str
    mlflow: str
    timestamp: datetime


class ModelInfo(BaseModel):
    name: str
    version: str
    stage: str
    created_at: datetime
    metrics: dict[str, float]
    description: str | None = None


class ModelListResponse(BaseModel):
    models: list[ModelInfo]
    production_model: str | None


class RetrainRequest(BaseModel):
    reason: str = "scheduled"
    force: bool = False


class RetrainResponse(BaseModel):
    task_id: str
    status: str
    message: str


class UsageMetrics(BaseModel):
    period: str
    total_requests: int
    score_requests: int
    data_ingestion_requests: int
    avg_response_time_ms: float
    error_rate: float
    active_api_keys: int
    unique_subjects_scored: int
