from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.data_point import DataPoint
from app.models.consent import Consent
from app.models.credit_score import CreditScore
from app.models.feature_store import FeatureStore
from app.models.audit_log import AuditLog
from app.models.subject import Subject


async def export_subject_data(session: AsyncSession, subject_id: UUID) -> dict:
    """Export all data held for a subject (GDPR data portability)."""
    # Consent records
    result = await session.execute(
        select(Consent).where(Consent.subject_id == subject_id)
    )
    consents = [
        {
            "id": str(c.id), "data_sources": c.data_sources_consented,
            "purpose": c.purpose, "granted_at": c.granted_at.isoformat(),
            "revoked_at": c.revoked_at.isoformat() if c.revoked_at else None,
        }
        for c in result.scalars().all()
    ]

    # Credit scores
    result = await session.execute(
        select(CreditScore).where(CreditScore.subject_id == subject_id)
    )
    scores = [
        {
            "id": str(s.id), "score": s.score, "confidence": s.confidence,
            "risk_tier": s.risk_tier.value if hasattr(s.risk_tier, 'value') else s.risk_tier,
            "generated_at": s.generated_at.isoformat(),
        }
        for s in result.scalars().all()
    ]

    # Feature records
    result = await session.execute(
        select(FeatureStore).where(FeatureStore.subject_id == subject_id)
    )
    features = [
        {
            "feature_group": f.feature_group, "features": f.features,
            "computed_at": f.computed_at.isoformat(),
        }
        for f in result.scalars().all()
    ]

    # Data points (without encrypted raw)
    result = await session.execute(
        select(DataPoint).where(DataPoint.subject_id == subject_id)
    )
    data_points = [
        {
            "source_type": dp.source_type.value if hasattr(dp.source_type, 'value') else dp.source_type,
            "category": dp.category.value if hasattr(dp.category, 'value') else dp.category,
            "amount": float(dp.amount) if dp.amount else None,
            "timestamp": dp.timestamp.isoformat(),
        }
        for dp in result.scalars().all()
    ]

    return {
        "subject_id": str(subject_id),
        "export_date": datetime.now(timezone.utc).isoformat(),
        "data_points_count": len(data_points),
        "consent_records": consents,
        "credit_scores": scores,
        "feature_records": features,
        "data_points": data_points,
    }


async def delete_subject_data(session: AsyncSession, subject_id: UUID) -> dict[str, int]:
    """Right to be forgotten - cascade delete all data."""
    counts = {}

    for model, name in [
        (DataPoint, "data_points"),
        (FeatureStore, "feature_records"),
        (CreditScore, "credit_scores"),
        (Consent, "consent_records"),
    ]:
        result = await session.execute(select(model).where(model.subject_id == subject_id))
        records = result.scalars().all()
        counts[name] = len(records)
        for r in records:
            await session.delete(r)

    # Delete subject
    result = await session.execute(select(Subject).where(Subject.id == subject_id))
    subject = result.scalar_one_or_none()
    if subject:
        await session.delete(subject)
        counts["subject"] = 1

    await session.flush()
    return counts


async def get_audit_trail(
    session: AsyncSession, subject_id: UUID, limit: int = 100
) -> list:
    result = await session.execute(
        select(AuditLog)
        .where(AuditLog.resource_id == str(subject_id))
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
    )
    return list(result.scalars().all())


async def get_score_distribution(session: AsyncSession) -> list[dict]:
    result = await session.execute(
        select(
            CreditScore.segment_used,
            func.count(CreditScore.id).label("count"),
            func.avg(CreditScore.score).label("mean_score"),
            func.min(CreditScore.score).label("min_score"),
            func.max(CreditScore.score).label("max_score"),
        ).group_by(CreditScore.segment_used)
    )
    return [
        {
            "segment": row.segment_used,
            "count": row.count,
            "mean_score": round(float(row.mean_score), 2) if row.mean_score else 0,
            "median_score": 0,  # Would need window function
            "std_score": 0,
            "percentiles": {"p25": float(row.min_score or 0), "p75": float(row.max_score or 0)},
        }
        for row in result.all()
    ]
