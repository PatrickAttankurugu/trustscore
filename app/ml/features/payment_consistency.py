from datetime import datetime, timedelta, timezone
from uuid import UUID
import statistics

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.ml.features.base import BaseFeatureGroup
from app.models.data_point import DataPoint, SourceTypeEnum, DataCategoryEnum


class PaymentConsistencyFeatures(BaseFeatureGroup):
    name = "payment_consistency"

    async def compute(
        self, session: AsyncSession, subject_id: UUID, window_days: int = 90
    ) -> dict[str, float | None]:
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(days=window_days)

        # Utility payments
        result = await session.execute(
            select(DataPoint).where(
                and_(
                    DataPoint.subject_id == subject_id,
                    DataPoint.source_type == SourceTypeEnum.utility,
                    DataPoint.category == DataCategoryEnum.payment,
                    DataPoint.timestamp >= cutoff,
                )
            ).order_by(DataPoint.timestamp)
        )
        utility_payments = list(result.scalars().all())

        # Airtime purchases
        result = await session.execute(
            select(DataPoint).where(
                and_(
                    DataPoint.subject_id == subject_id,
                    DataPoint.source_type == SourceTypeEnum.telecom,
                    DataPoint.category == DataCategoryEnum.purchase,
                    DataPoint.timestamp >= cutoff,
                )
            ).order_by(DataPoint.timestamp)
        )
        airtime_purchases = list(result.scalars().all())

        # Utility payment streak
        streak = 0
        for p in reversed(utility_payments):
            on_time = p.metadata_.get("on_time", True) if p.metadata_ else True
            if on_time:
                streak += 1
            else:
                break
        utility_payment_streak = float(streak)

        # Payment regularity (consistency of intervals)
        payment_regularity_score = None
        if len(utility_payments) >= 2:
            intervals = []
            for i in range(1, len(utility_payments)):
                delta = (utility_payments[i].timestamp - utility_payments[i - 1].timestamp).days
                intervals.append(delta)
            if intervals:
                mean_interval = statistics.mean(intervals)
                if mean_interval > 0:
                    std_interval = statistics.stdev(intervals) if len(intervals) > 1 else 0
                    payment_regularity_score = max(0, 1 - (std_interval / mean_interval))

        # Missed payments in 90 days
        missed = sum(
            1 for p in utility_payments
            if p.metadata_ and not p.metadata_.get("on_time", True)
        )
        missed_payment_count_90d = float(missed)

        # Airtime purchase regularity
        airtime_regularity = None
        if len(airtime_purchases) >= 2:
            intervals = []
            for i in range(1, len(airtime_purchases)):
                delta = (airtime_purchases[i].timestamp - airtime_purchases[i - 1].timestamp).days
                intervals.append(delta)
            if intervals:
                mean_interval = statistics.mean(intervals)
                if mean_interval > 0:
                    std_interval = statistics.stdev(intervals) if len(intervals) > 1 else 0
                    airtime_regularity = max(0, 1 - (std_interval / mean_interval))

        return {
            "utility_payment_streak": utility_payment_streak,
            "payment_regularity_score": payment_regularity_score,
            "missed_payment_count_90d": missed_payment_count_90d,
            "airtime_purchase_regularity": airtime_regularity,
        }

    def get_feature_descriptions(self) -> dict[str, str]:
        return {
            "utility_payment_streak": "Consecutive on-time utility payments",
            "payment_regularity_score": "Consistency of payment timing (0-1, higher is better)",
            "missed_payment_count_90d": "Number of missed payments in 90 days",
            "airtime_purchase_regularity": "Regularity of airtime purchases (0-1)",
        }
