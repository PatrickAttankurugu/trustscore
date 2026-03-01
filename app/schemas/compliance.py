from pydantic import BaseModel
from uuid import UUID
from datetime import datetime
from typing import Any


class DataExportResponse(BaseModel):
    subject_id: UUID
    export_date: datetime
    data_points_count: int
    consent_records: list[dict[str, Any]]
    credit_scores: list[dict[str, Any]]
    feature_records: list[dict[str, Any]]
    data_points: list[dict[str, Any]]


class DataDeletionResponse(BaseModel):
    subject_id: UUID
    deletion_date: datetime
    records_deleted: dict[str, int]
    status: str = "completed"


class FairnessMetric(BaseModel):
    group_name: str
    group_value: str
    sample_size: int
    mean_score: float
    approval_rate: float
    true_positive_rate: float | None = None


class FairnessReport(BaseModel):
    model_version: str
    report_date: datetime
    demographic_parity: list[FairnessMetric]
    equal_opportunity: list[FairnessMetric]
    disparate_impact_ratios: dict[str, float]
    passes_threshold: bool
    threshold: float = 0.8


class AuditEntry(BaseModel):
    id: int
    actor_id: UUID | None
    actor_type: str
    action: str
    resource_type: str
    resource_id: str | None
    details: dict[str, Any] | None
    ip_address: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class AuditTrailResponse(BaseModel):
    subject_id: UUID
    entries: list[AuditEntry]
    total_count: int


class ScoreDistribution(BaseModel):
    segment: str
    count: int
    mean_score: float
    median_score: float
    std_score: float
    percentiles: dict[str, float]
