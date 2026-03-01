from pydantic import BaseModel, Field
from uuid import UUID
from datetime import datetime


class ConsentCreate(BaseModel):
    subject_id: UUID
    data_sources_consented: list[str] = Field(
        min_length=1,
        description="Data sources: mobile_money, telecom, utility, ecommerce, behavioral"
    )
    purpose: str = Field(min_length=1, max_length=500)
    expires_at: datetime | None = None


class ConsentResponse(BaseModel):
    id: UUID
    subject_id: UUID
    data_sources_consented: list[str]
    purpose: str
    granted_at: datetime
    expires_at: datetime | None
    revoked_at: datetime | None
    is_active: bool

    model_config = {"from_attributes": True}


class ConsentRevoke(BaseModel):
    reason: str = Field(default="Subject requested revocation", max_length=500)
