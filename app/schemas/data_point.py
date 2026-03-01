from pydantic import BaseModel, Field
from uuid import UUID
from datetime import datetime
from typing import Any
from enum import Enum


class SourceType(str, Enum):
    mobile_money = "mobile_money"
    telecom = "telecom"
    utility = "utility"
    ecommerce = "ecommerce"
    behavioral = "behavioral"


class DataCategory(str, Enum):
    payment = "payment"
    transfer = "transfer"
    purchase = "purchase"
    usage = "usage"


class DataPointCreate(BaseModel):
    subject_id: UUID
    source_type: SourceType
    category: DataCategory
    amount: float | None = None
    currency: str | None = Field(default=None, max_length=3)
    metadata: dict[str, Any] = {}
    timestamp: datetime
    consent_id: UUID


class DataPointResponse(BaseModel):
    id: UUID
    subject_id: UUID
    source_type: SourceType
    category: DataCategory
    amount: float | None
    currency: str | None
    timestamp: datetime
    created_at: datetime

    model_config = {"from_attributes": True}


class DataPointBulkCreate(BaseModel):
    data_points: list[DataPointCreate] = Field(min_length=1, max_length=1000)


class DataSourceStatus(BaseModel):
    source_type: SourceType
    record_count: int
    earliest_record: datetime | None
    latest_record: datetime | None


class SubjectDataStatus(BaseModel):
    subject_id: UUID
    sources: list[DataSourceStatus]
    total_records: int
    has_active_consent: bool
