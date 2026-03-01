from datetime import datetime, timezone
from uuid import UUID, uuid4
import json

from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.data_point import DataPoint, SourceTypeEnum, DataCategoryEnum
from app.models.consent import Consent
from app.models.subject import Subject
from app.security.encryption import encrypt_field
from app.config import get_settings

settings = get_settings()


async def verify_consent(session: AsyncSession, subject_id: UUID, source_type: str) -> bool:
    result = await session.execute(
        select(Consent).where(
            and_(
                Consent.subject_id == subject_id,
                Consent.revoked_at.is_(None),
            )
        ).order_by(Consent.granted_at.desc())
    )
    consent = result.scalar_one_or_none()
    if not consent:
        return False
    if consent.expires_at and consent.expires_at < datetime.now(timezone.utc):
        return False
    return source_type in consent.data_sources_consented


async def ingest_data_point(
    session: AsyncSession,
    subject_id: UUID,
    source_type: str,
    category: str,
    amount: float | None,
    currency: str | None,
    metadata: dict,
    timestamp: datetime,
    consent_id: UUID,
) -> DataPoint:
    # Encrypt the raw data
    raw_data = json.dumps({
        "amount": amount,
        "currency": currency,
        "metadata": metadata,
        "timestamp": timestamp.isoformat(),
    })
    encrypted_raw = encrypt_field(raw_data, settings.encryption_key)

    data_point = DataPoint(
        id=uuid4(),
        subject_id=subject_id,
        source_type=SourceTypeEnum(source_type),
        category=DataCategoryEnum(category),
        amount=amount,
        currency=currency,
        metadata_=metadata,
        timestamp=timestamp,
        consent_id=consent_id,
        encrypted_raw=encrypted_raw,
    )
    session.add(data_point)
    await session.flush()
    return data_point


async def ingest_bulk(
    session: AsyncSession,
    data_points: list[dict],
) -> tuple[list[DataPoint], list[dict]]:
    ingested = []
    failed = []

    for dp in data_points:
        has_consent = await verify_consent(session, dp["subject_id"], dp["source_type"])
        if not has_consent:
            failed.append({
                "subject_id": str(dp["subject_id"]),
                "reason": f"No active consent for source: {dp['source_type']}",
            })
            continue

        try:
            data_point = await ingest_data_point(
                session=session,
                subject_id=dp["subject_id"],
                source_type=dp["source_type"],
                category=dp["category"],
                amount=dp.get("amount"),
                currency=dp.get("currency"),
                metadata=dp.get("metadata", {}),
                timestamp=dp["timestamp"],
                consent_id=dp["consent_id"],
            )
            ingested.append(data_point)
        except Exception as e:
            failed.append({
                "subject_id": str(dp["subject_id"]),
                "reason": str(e),
            })

    return ingested, failed


async def get_subject_data_status(
    session: AsyncSession, subject_id: UUID
) -> dict:
    result = await session.execute(
        select(
            DataPoint.source_type,
            func.count(DataPoint.id).label("count"),
            func.min(DataPoint.timestamp).label("earliest"),
            func.max(DataPoint.timestamp).label("latest"),
        )
        .where(DataPoint.subject_id == subject_id)
        .group_by(DataPoint.source_type)
    )
    sources = []
    total = 0
    for row in result.all():
        sources.append({
            "source_type": row.source_type.value if hasattr(row.source_type, 'value') else row.source_type,
            "record_count": row.count,
            "earliest_record": row.earliest,
            "latest_record": row.latest,
        })
        total += row.count

    # Check consent
    consent_result = await session.execute(
        select(Consent).where(
            and_(Consent.subject_id == subject_id, Consent.revoked_at.is_(None))
        )
    )
    has_consent = consent_result.scalar_one_or_none() is not None

    return {
        "subject_id": subject_id,
        "sources": sources,
        "total_records": total,
        "has_active_consent": has_consent,
    }
