from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.ml.features.base import BaseFeatureGroup
from app.models.feature_store import FeatureStore


class FeatureStoreService:
    def __init__(self, feature_groups: list[BaseFeatureGroup]):
        self.feature_groups = feature_groups

    async def compute_all_features(
        self, session: AsyncSession, subject_id: UUID, window_days: int = 90
    ) -> dict[str, float | None]:
        all_features = {}
        for group in self.feature_groups:
            features = await group.compute(session, subject_id, window_days)
            all_features.update(features)
        return all_features

    async def save_features(
        self,
        session: AsyncSession,
        subject_id: UUID,
        features: dict[str, float | None],
        model_version: str,
    ) -> FeatureStore:
        record = FeatureStore(
            id=uuid4(),
            subject_id=subject_id,
            feature_group="all",
            features=features,
            computed_at=datetime.now(timezone.utc),
            model_version_used=model_version,
        )
        session.add(record)
        await session.flush()
        return record

    async def get_cached_features(
        self, session: AsyncSession, subject_id: UUID, max_age_hours: int = 24
    ) -> dict[str, float | None] | None:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=max_age_hours)
        result = await session.execute(
            select(FeatureStore).where(
                and_(
                    FeatureStore.subject_id == subject_id,
                    FeatureStore.computed_at >= cutoff,
                )
            ).order_by(FeatureStore.computed_at.desc())
        )
        record = result.scalar_one_or_none()
        if record:
            return record.features
        return None

    def get_all_feature_descriptions(self) -> dict[str, str]:
        descriptions = {}
        for group in self.feature_groups:
            descriptions.update(group.get_feature_descriptions())
        return descriptions
