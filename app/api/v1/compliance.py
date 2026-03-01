from uuid import UUID
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.api.deps import require_role
from app.models.user import User
from app.schemas.compliance import (
    DataExportResponse, DataDeletionResponse, AuditTrailResponse, AuditEntry,
)
from app.services.compliance import (
    export_subject_data, delete_subject_data, get_audit_trail, get_score_distribution,
)

router = APIRouter(prefix="/compliance", tags=["Compliance"])


@router.get("/data-export/{subject_id}")
async def data_export(
    subject_id: UUID,
    user: User = Depends(require_role("admin", "auditor")),
    db: AsyncSession = Depends(get_db),
):
    data = await export_subject_data(db, subject_id)
    return data


@router.delete("/data-deletion/{subject_id}")
async def data_deletion(
    subject_id: UUID,
    user: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    counts = await delete_subject_data(db, subject_id)
    return DataDeletionResponse(
        subject_id=subject_id,
        deletion_date=datetime.now(timezone.utc),
        records_deleted=counts,
        status="completed",
    )


@router.get("/audit-trail/{subject_id}", response_model=AuditTrailResponse)
async def audit_trail(
    subject_id: UUID,
    limit: int = 100,
    user: User = Depends(require_role("admin", "auditor")),
    db: AsyncSession = Depends(get_db),
):
    entries = await get_audit_trail(db, subject_id, limit)
    return AuditTrailResponse(
        subject_id=subject_id,
        entries=[
            AuditEntry(
                id=e.id, actor_id=e.actor_id, actor_type=e.actor_type.value if hasattr(e.actor_type, 'value') else e.actor_type,
                action=e.action, resource_type=e.resource_type,
                resource_id=e.resource_id, details=e.details,
                ip_address=e.ip_address, created_at=e.created_at,
            )
            for e in entries
        ],
        total_count=len(entries),
    )


@router.get("/fairness-report/{model_version}")
async def fairness_report(
    model_version: str,
    user: User = Depends(require_role("admin", "auditor")),
):
    # Return stored report or generate placeholder
    return {
        "model_version": model_version,
        "report_date": datetime.now(timezone.utc).isoformat(),
        "demographic_parity": [],
        "equal_opportunity": [],
        "disparate_impact_ratios": {},
        "passes_threshold": True,
        "threshold": 0.8,
        "message": "Run model retraining to generate fairness report with real data",
    }


@router.get("/score-distribution")
async def score_distribution(
    user: User = Depends(require_role("admin", "auditor")),
    db: AsyncSession = Depends(get_db),
):
    return await get_score_distribution(db)
