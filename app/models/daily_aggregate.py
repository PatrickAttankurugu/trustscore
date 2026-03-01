import uuid
from datetime import datetime

from sqlalchemy import Index, String, DateTime, Float, Integer, Date, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.database import Base


class DailyAggregate(Base):
    """Collapsed daily summary of data points for a subject after raw data purge."""

    __tablename__ = "daily_aggregates"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("subjects.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_type: Mapped[str] = mapped_column(String(50), nullable=False)
    aggregate_date: Mapped[datetime] = mapped_column(
        Date, nullable=False, comment="The date these transactions occurred"
    )
    transaction_count: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    total_amount: Mapped[float] = mapped_column(
        Float, default=0.0, nullable=False
    )
    avg_amount: Mapped[float] = mapped_column(
        Float, default=0.0, nullable=False
    )
    min_amount: Mapped[float] = mapped_column(
        Float, default=0.0, nullable=False
    )
    max_amount: Mapped[float] = mapped_column(
        Float, default=0.0, nullable=False
    )
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_daily_agg_subject_id", "subject_id"),
        Index("ix_daily_agg_date", "aggregate_date"),
        Index(
            "ix_daily_agg_subject_source_date",
            "subject_id",
            "source_type",
            "aggregate_date",
            unique=True,
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<DailyAggregate(subject_id={self.subject_id}, "
            f"date={self.aggregate_date}, source={self.source_type})>"
        )
