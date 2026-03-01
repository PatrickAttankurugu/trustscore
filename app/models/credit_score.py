import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Index,
    String,
    Integer,
    Float,
    DateTime,
    Enum,
    ForeignKey,
    CheckConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSON, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.database import Base


class RiskTier(str, enum.Enum):
    VERY_LOW = "very_low"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    VERY_HIGH = "very_high"


class CreditScore(Base):
    __tablename__ = "credit_scores"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("subjects.id", ondelete="CASCADE"),
        nullable=False,
    )
    score: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="Credit score between 300 and 850"
    )
    confidence: Mapped[float] = mapped_column(
        Float, nullable=False, comment="Model confidence between 0.0 and 1.0"
    )
    risk_tier: Mapped[RiskTier] = mapped_column(
        Enum(RiskTier, name="risk_tier", create_constraint=True),
        nullable=False,
    )
    segment_used: Mapped[str] = mapped_column(
        String(100), nullable=False, comment="Population segment used for scoring"
    )
    model_version: Mapped[str] = mapped_column(
        String(50), nullable=False, comment="ML model version identifier"
    )
    top_factors: Mapped[dict] = mapped_column(
        JSON, nullable=False, comment="Top contributing factors to the score"
    )
    data_sources_used: Mapped[list[str]] = mapped_column(
        ARRAY(String(50)), nullable=False, comment="Data sources consumed for scoring"
    )
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    valid_until: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    subject: Mapped["Subject"] = relationship(  # noqa: F821
        "Subject", back_populates="credit_scores", lazy="selectin"
    )

    __table_args__ = (
        CheckConstraint("score >= 300 AND score <= 850", name="ck_credit_scores_score_range"),
        CheckConstraint(
            "confidence >= 0.0 AND confidence <= 1.0",
            name="ck_credit_scores_confidence_range",
        ),
        Index("ix_credit_scores_subject_id", "subject_id"),
        Index("ix_credit_scores_risk_tier", "risk_tier"),
        Index("ix_credit_scores_generated_at", "generated_at"),
        Index("ix_credit_scores_valid_until", "valid_until"),
        Index("ix_credit_scores_model_version", "model_version"),
        Index(
            "ix_credit_scores_subject_generated",
            "subject_id",
            "generated_at",
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<CreditScore(id={self.id}, subject_id={self.subject_id}, "
            f"score={self.score}, risk_tier={self.risk_tier})>"
        )
