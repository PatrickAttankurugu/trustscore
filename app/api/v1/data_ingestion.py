from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.api.deps import require_role
from app.models.user import User
from app.schemas.data_point import (
    DataPointCreate, DataPointResponse, DataPointBulkCreate, SubjectDataStatus,
)
from app.services.data_ingestion import (
    verify_consent, ingest_data_point, ingest_bulk, get_subject_data_status,
)

router = APIRouter(prefix="/data", tags=["Data Ingestion"])


@router.post("/ingest", response_model=DataPointResponse, status_code=status.HTTP_201_CREATED)
async def ingest_single(
    data: DataPointCreate,
    user: User = Depends(require_role("admin", "lender", "developer")),
    db: AsyncSession = Depends(get_db),
):
    has_consent = await verify_consent(db, data.subject_id, data.source_type.value)
    if not has_consent:
        raise HTTPException(
            status_code=403,
            detail=f"No active consent for subject {data.subject_id} and source {data.source_type.value}",
        )

    dp = await ingest_data_point(
        session=db,
        subject_id=data.subject_id,
        source_type=data.source_type.value,
        category=data.category.value,
        amount=data.amount,
        currency=data.currency,
        metadata=data.metadata,
        timestamp=data.timestamp,
        consent_id=data.consent_id,
    )
    return dp


@router.post("/ingest/bulk", status_code=status.HTTP_201_CREATED)
async def ingest_bulk_data(
    data: DataPointBulkCreate,
    user: User = Depends(require_role("admin", "lender", "developer")),
    db: AsyncSession = Depends(get_db),
):
    data_dicts = [
        {
            "subject_id": dp.subject_id,
            "source_type": dp.source_type.value,
            "category": dp.category.value,
            "amount": dp.amount,
            "currency": dp.currency,
            "metadata": dp.metadata,
            "timestamp": dp.timestamp,
            "consent_id": dp.consent_id,
        }
        for dp in data.data_points
    ]

    ingested, failed = await ingest_bulk(db, data_dicts)

    return {
        "ingested_count": len(ingested),
        "failed_count": len(failed),
        "failed": failed,
    }


@router.get("/sources")
async def list_data_sources(
    user: User = Depends(require_role("admin", "lender", "developer", "auditor")),
):
    return {
        "sources": [
            {"type": "mobile_money", "description": "Mobile money transactions (MTN, M-Pesa, Orange Money)"},
            {"type": "telecom", "description": "Airtime purchases, call/SMS patterns"},
            {"type": "utility", "description": "Electricity, water, internet payment histories"},
            {"type": "ecommerce", "description": "Online purchase patterns"},
            {"type": "behavioral", "description": "App usage patterns, device metadata"},
        ]
    }


@router.get("/status/{subject_id}", response_model=SubjectDataStatus)
async def data_status(
    subject_id: UUID,
    user: User = Depends(require_role("admin", "lender", "developer", "auditor")),
    db: AsyncSession = Depends(get_db),
):
    status_data = await get_subject_data_status(db, subject_id)
    return SubjectDataStatus(**status_data)
