from datetime import datetime, timedelta, timezone
from uuid import UUID
import statistics

from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.ml.features.base import BaseFeatureGroup
from app.models.data_point import DataPoint, SourceTypeEnum


class TransactionFeatures(BaseFeatureGroup):
    name = "transaction"

    async def compute(
        self, session: AsyncSession, subject_id: UUID, window_days: int = 90
    ) -> dict[str, float | None]:
        now = datetime.now(timezone.utc)
        cutoffs = {
            30: now - timedelta(days=30),
            60: now - timedelta(days=60),
            90: now - timedelta(days=90),
        }

        # Fetch all transactions within window
        result = await session.execute(
            select(DataPoint).where(
                and_(
                    DataPoint.subject_id == subject_id,
                    DataPoint.source_type.in_([
                        SourceTypeEnum.mobile_money, SourceTypeEnum.ecommerce
                    ]),
                    DataPoint.timestamp >= cutoffs[90],
                )
            ).order_by(DataPoint.timestamp)
        )
        transactions = list(result.scalars().all())

        if not transactions:
            return {k: None for k in self.get_feature_descriptions()}

        # Count by window
        txn_count_30d = sum(1 for t in transactions if t.timestamp >= cutoffs[30])
        txn_count_60d = sum(1 for t in transactions if t.timestamp >= cutoffs[60])
        txn_count_90d = len(transactions)

        # Amount statistics
        amounts = [float(t.amount) for t in transactions if t.amount is not None]
        txn_avg_amount = statistics.mean(amounts) if amounts else None
        txn_median_amount = statistics.median(amounts) if amounts else None
        txn_std_amount = statistics.stdev(amounts) if len(amounts) > 1 else 0.0

        # Velocity: ratio of recent (30d) to older (60-90d)
        count_old = txn_count_90d - txn_count_60d
        txn_velocity = txn_count_30d / max(count_old, 1)

        # Incoming vs outgoing ratio
        incoming = sum(
            1 for t in transactions
            if t.metadata_ and t.metadata_.get("direction") == "incoming"
        )
        outgoing = sum(
            1 for t in transactions
            if t.metadata_ and t.metadata_.get("direction") == "outgoing"
        )
        incoming_outgoing_ratio = incoming / max(outgoing, 1)

        # Unique counterparties in last 30 days
        counterparties = set()
        for t in transactions:
            if t.timestamp >= cutoffs[30] and t.metadata_:
                cp = t.metadata_.get("counterparty")
                if cp:
                    counterparties.add(cp)
        unique_counterparties_30d = float(len(counterparties))

        return {
            "txn_count_30d": float(txn_count_30d),
            "txn_count_60d": float(txn_count_60d),
            "txn_count_90d": float(txn_count_90d),
            "txn_avg_amount": txn_avg_amount,
            "txn_median_amount": txn_median_amount,
            "txn_std_amount": txn_std_amount,
            "txn_velocity": txn_velocity,
            "incoming_outgoing_ratio": incoming_outgoing_ratio,
            "unique_counterparties_30d": unique_counterparties_30d,
        }

    def get_feature_descriptions(self) -> dict[str, str]:
        return {
            "txn_count_30d": "Number of transactions in last 30 days",
            "txn_count_60d": "Number of transactions in last 60 days",
            "txn_count_90d": "Number of transactions in last 90 days",
            "txn_avg_amount": "Average transaction amount",
            "txn_median_amount": "Median transaction amount",
            "txn_std_amount": "Standard deviation of transaction amounts",
            "txn_velocity": "Rate of change in transaction frequency",
            "incoming_outgoing_ratio": "Ratio of incoming to outgoing transactions",
            "unique_counterparties_30d": "Number of unique counterparties in 30 days",
        }
