from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.consent import Consent
from app.models.data_point import DataPoint
from app.models.credit_score import CreditScore
from app.models.feature_store import FeatureStore


async def grant_consent(
    session: AsyncSession,
    subject_id: UUID,
    data_sources: list[str],
    purpose: str,
    expires_at: datetime | None = None,
) -> Consent:
    consent = Consent(
        id=uuid4(),
        subject_id=subject_id,
        data_sources_consented=data_sources,
        purpose=purpose,
        granted_at=datetime.now(timezone.utc),
        expires_at=expires_at,
    )
    session.add(consent)
    await session.flush()
    return consent


async def revoke_consent(session: AsyncSession, subject_id: UUID) -> Consent | None:
    result = await session.execute(
        select(Consent).where(
            and_(Consent.subject_id == subject_id, Consent.revoked_at.is_(None))
        )
    )
    consent = result.scalar_one_or_none()
    if not consent:
        return None
    consent.revoked_at = datetime.now(timezone.utc)
    await session.flush()
    return consent


async def get_active_consent(session: AsyncSession, subject_id: UUID) -> Consent | None:
    result = await session.execute(
        select(Consent).where(
            and_(
                Consent.subject_id == subject_id,
                Consent.revoked_at.is_(None),
            )
        ).order_by(Consent.granted_at.desc())
    )
    consent = result.scalar_one_or_none()
    if consent and consent.expires_at and consent.expires_at < datetime.now(timezone.utc):
        return None
    return consent


async def verify_consent_for_source(
    session: AsyncSession, subject_id: UUID, source_type: str
) -> bool:
    consent = await get_active_consent(session, subject_id)
    if not consent:
        return False
    return source_type in consent.data_sources_consented


async def get_consent_history(session: AsyncSession, subject_id: UUID) -> list[Consent]:
    result = await session.execute(
        select(Consent)
        .where(Consent.subject_id == subject_id)
        .order_by(Consent.granted_at.desc())
    )
    return list(result.scalars().all())


async def cascade_delete_on_revocation(session: AsyncSession, subject_id: UUID) -> dict[str, int]:
    """Delete all data for a subject when consent is revoked."""
    counts = {}

    # Delete data points
    result = await session.execute(
        select(DataPoint).where(DataPoint.subject_id == subject_id)
    )
    data_points = result.scalars().all()
    counts["data_points"] = len(data_points)
    for dp in data_points:
        await session.delete(dp)

    # Delete feature store records
    result = await session.execute(
        select(FeatureStore).where(FeatureStore.subject_id == subject_id)
    )
    features = result.scalars().all()
    counts["feature_records"] = len(features)
    for f in features:
        await session.delete(f)

    # Delete credit scores
    result = await session.execute(
        select(CreditScore).where(CreditScore.subject_id == subject_id)
    )
    scores = result.scalars().all()
    counts["credit_scores"] = len(scores)
    for s in scores:
        await session.delete(s)

    await session.flush()
    return counts
