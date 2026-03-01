from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.ml.features.base import BaseFeatureGroup
from app.models.data_point import DataPoint, SourceTypeEnum


class BehavioralFeatures(BaseFeatureGroup):
    name = "behavioral"

    async def compute(
        self, session: AsyncSession, subject_id: UUID, window_days: int = 90
    ) -> dict[str, float | None]:
        now = datetime.now(timezone.utc)
        cutoff_30 = now - timedelta(days=30)
        cutoff_90 = now - timedelta(days=window_days)

        # All records for behavioral analysis
        result = await session.execute(
            select(DataPoint).where(
                and_(
                    DataPoint.subject_id == subject_id,
                    DataPoint.timestamp >= cutoff_90,
                )
            ).order_by(DataPoint.timestamp)
        )
        all_records = list(result.scalars().all())

        if not all_records:
            return {k: None for k in self.get_feature_descriptions()}

        # Device tenure: days since first record with same device_id
        devices = {}
        for r in all_records:
            if r.metadata_:
                device = r.metadata_.get("device_id")
                if device:
                    if device not in devices:
                        devices[device] = r.timestamp
        primary_device_tenure = None
        if devices:
            earliest_device_date = min(devices.values())
            primary_device_tenure = (now - earliest_device_date).days

        # Location stability: 1 - (unique_locations / total_records_with_location)
        locations = []
        for r in all_records:
            if r.metadata_:
                loc = r.metadata_.get("location") or r.metadata_.get("region")
                if loc:
                    locations.append(loc)
        location_stability = None
        if locations:
            unique_locs = len(set(locations))
            location_stability = 1.0 - (unique_locs / len(locations))

        # Active days ratio (last 30 days)
        recent_records = [r for r in all_records if r.timestamp >= cutoff_30]
        active_dates = set()
        for r in recent_records:
            active_dates.add(r.timestamp.date())
        active_days_ratio_30d = len(active_dates) / 30.0

        # Night transaction ratio (22:00 - 06:00)
        night_count = sum(
            1 for r in all_records
            if r.timestamp.hour >= 22 or r.timestamp.hour < 6
        )
        night_transaction_ratio = night_count / len(all_records)

        return {
            "primary_device_tenure": float(primary_device_tenure) if primary_device_tenure is not None else None,
            "location_stability": location_stability,
            "active_days_ratio_30d": active_days_ratio_30d,
            "night_transaction_ratio": night_transaction_ratio,
        }

    def get_feature_descriptions(self) -> dict[str, str]:
        return {
            "primary_device_tenure": "Days on primary device",
            "location_stability": "Consistency of transaction locations (0-1)",
            "active_days_ratio_30d": "Ratio of active days in last 30 days",
            "night_transaction_ratio": "Proportion of nighttime transactions",
        }
