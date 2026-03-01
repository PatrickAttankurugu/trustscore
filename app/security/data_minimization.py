"""
Data retention enforcement and right-to-be-forgotten support.

Implements GDPR/data-protection-aligned strategies:
- Purge raw data points past the retention window
- Aggregate raw transactions into privacy-safe daily summaries
- Cascade-delete all data for a subject (right to erasure)
"""

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select, func as sa_func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.data_point import DataPoint
from app.models.daily_aggregate import DailyAggregate
from app.models.subject import Subject


class DataMinimizer:
    """Enforces data retention policies and supports data subject rights.

    Usage::

        minimizer = DataMinimizer(session)
        deleted = await minimizer.purge_expired_data(retention_days=180)
        aggregated = await minimizer.aggregate_to_daily(subject_id)
        await minimizer.delete_subject_data(subject_id)
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def purge_expired_data(self, retention_days: int = 180) -> int:
        """Delete raw DataPoints older than the retention period.

        Only removes records whose ``created_at`` is older than
        ``now - retention_days``.  Callers should run
        ``aggregate_to_daily`` first if they want to preserve statistical
        summaries before purging.

        Args:
            retention_days: Number of days to retain raw data (default 180).

        Returns:
            The number of rows deleted.
        """
        cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)

        stmt = (
            delete(DataPoint)
            .where(DataPoint.created_at < cutoff)
            .execution_options(synchronize_session="fetch")
        )
        result = await self._session.execute(stmt)
        await self._session.flush()
        return result.rowcount  # type: ignore[return-value]

    async def aggregate_to_daily(self, subject_id: uuid.UUID) -> int:
        """Collapse raw DataPoints for a subject into daily aggregate summaries.

        For each (source_type, date, currency) combination the method computes
        count / sum / avg / min / max and upserts a ``DailyAggregate`` row.
        The original raw ``DataPoint`` rows are **not** deleted by this method;
        call ``purge_expired_data`` afterwards to remove them.

        Args:
            subject_id: The subject whose data points should be aggregated.

        Returns:
            The number of daily aggregate rows created or updated.
        """
        # Query raw data grouped by day, source, and currency
        date_trunc = sa_func.date_trunc("day", DataPoint.timestamp)
        stmt = (
            select(
                DataPoint.source_type,
                date_trunc.label("agg_date"),
                DataPoint.currency,
                sa_func.count().label("tx_count"),
                sa_func.sum(DataPoint.amount).label("total"),
                sa_func.avg(DataPoint.amount).label("average"),
                sa_func.min(DataPoint.amount).label("minimum"),
                sa_func.max(DataPoint.amount).label("maximum"),
            )
            .where(
                and_(
                    DataPoint.subject_id == subject_id,
                    DataPoint.amount.is_not(None),
                )
            )
            .group_by(
                DataPoint.source_type,
                date_trunc,
                DataPoint.currency,
            )
        )

        result = await self._session.execute(stmt)
        rows = result.all()
        upserted = 0

        for row in rows:
            agg_date = row.agg_date.date() if hasattr(row.agg_date, "date") else row.agg_date

            # Check for existing aggregate
            existing_stmt = select(DailyAggregate).where(
                and_(
                    DailyAggregate.subject_id == subject_id,
                    DailyAggregate.source_type == row.source_type.value
                    if hasattr(row.source_type, "value")
                    else DailyAggregate.source_type == row.source_type,
                    DailyAggregate.aggregate_date == agg_date,
                )
            )
            existing_result = await self._session.execute(existing_stmt)
            existing = existing_result.scalar_one_or_none()

            source_val = (
                row.source_type.value
                if hasattr(row.source_type, "value")
                else row.source_type
            )

            if existing:
                existing.transaction_count = row.tx_count
                existing.total_amount = float(row.total or 0)
                existing.avg_amount = float(row.average or 0)
                existing.min_amount = float(row.minimum or 0)
                existing.max_amount = float(row.maximum or 0)
                existing.currency = row.currency
            else:
                agg = DailyAggregate(
                    subject_id=subject_id,
                    source_type=source_val,
                    aggregate_date=agg_date,
                    transaction_count=row.tx_count,
                    total_amount=float(row.total or 0),
                    avg_amount=float(row.average or 0),
                    min_amount=float(row.minimum or 0),
                    max_amount=float(row.maximum or 0),
                    currency=row.currency,
                )
                self._session.add(agg)

            upserted += 1

        await self._session.flush()
        return upserted

    async def delete_subject_data(self, subject_id: uuid.UUID) -> dict[str, int]:
        """Right to be forgotten -- cascade-delete all data for a subject.

        Deletes, in order:
        1. Daily aggregates for the subject
        2. Data points for the subject (if not already cascade-deleted)
        3. The subject record itself (which cascades to consents, credit
           scores, and feature stores via the ORM relationship config)

        Args:
            subject_id: The UUID of the subject to erase.

        Returns:
            A dict mapping entity type to the number of rows deleted, e.g.
            ``{"daily_aggregates": 5, "data_points": 120, "subject": 1}``.
        """
        counts: dict[str, int] = {}

        # 1. Delete daily aggregates
        stmt_agg = delete(DailyAggregate).where(
            DailyAggregate.subject_id == subject_id
        )
        result_agg = await self._session.execute(stmt_agg)
        counts["daily_aggregates"] = result_agg.rowcount  # type: ignore[assignment]

        # 2. Delete raw data points
        stmt_dp = delete(DataPoint).where(
            DataPoint.subject_id == subject_id
        )
        result_dp = await self._session.execute(stmt_dp)
        counts["data_points"] = result_dp.rowcount  # type: ignore[assignment]

        # 3. Delete the subject itself (cascades to consents, scores, etc.)
        stmt_sub = select(Subject).where(Subject.id == subject_id)
        result_sub = await self._session.execute(stmt_sub)
        subject = result_sub.scalar_one_or_none()

        if subject:
            await self._session.delete(subject)
            counts["subject"] = 1
        else:
            counts["subject"] = 0

        await self._session.flush()
        return counts
