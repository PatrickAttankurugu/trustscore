from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.api.deps import get_current_user, require_role
from app.models.user import User
from app.schemas.consent import ConsentCreate, ConsentResponse, ConsentRevoke
from app.services.consent import (
    grant_consent, revoke_consent, get_active_consent,
    get_consent_history, cascade_delete_on_revocation,
)

router = APIRouter(prefix="/consent", tags=["Consent Management"])


@router.post("/", response_model=ConsentResponse, status_code=status.HTTP_201_CREATED)
async def create_consent(
    data: ConsentCreate,
    user: User = Depends(require_role("admin", "lender")),
    db: AsyncSession = Depends(get_db),
):
    valid_sources = {"mobile_money", "telecom", "utility", "ecommerce", "behavioral"}
    invalid = set(data.data_sources_consented) - valid_sources
    if invalid:
        raise HTTPException(status_code=400, detail=f"Invalid data sources: {invalid}")

    consent = await grant_consent(
        db, data.subject_id, data.data_sources_consented, data.purpose, data.expires_at
    )
    return ConsentResponse(
        id=consent.id,
        subject_id=consent.subject_id,
        data_sources_consented=consent.data_sources_consented,
        purpose=consent.purpose,
        granted_at=consent.granted_at,
        expires_at=consent.expires_at,
        revoked_at=consent.revoked_at,
        is_active=consent.revoked_at is None,
    )


@router.get("/{subject_id}", response_model=list[ConsentResponse])
async def get_subject_consent(
    subject_id: UUID,
    user: User = Depends(require_role("admin", "lender", "auditor")),
    db: AsyncSession = Depends(get_db),
):
    consents = await get_consent_history(db, subject_id)
    return [
        ConsentResponse(
            id=c.id,
            subject_id=c.subject_id,
            data_sources_consented=c.data_sources_consented,
            purpose=c.purpose,
            granted_at=c.granted_at,
            expires_at=c.expires_at,
            revoked_at=c.revoked_at,
            is_active=c.revoked_at is None,
        )
        for c in consents
    ]


@router.delete("/{subject_id}", status_code=status.HTTP_200_OK)
async def revoke_subject_consent(
    subject_id: UUID,
    data: ConsentRevoke = ConsentRevoke(),
    user: User = Depends(require_role("admin", "lender")),
    db: AsyncSession = Depends(get_db),
):
    consent = await revoke_consent(db, subject_id)
    if not consent:
        raise HTTPException(status_code=404, detail="No active consent found")

    deletion_counts = await cascade_delete_on_revocation(db, subject_id)

    return {
        "message": "Consent revoked and associated data deleted",
        "reason": data.reason,
        "records_deleted": deletion_counts,
    }
