import uuid
from datetime import datetime

from sqlalchemy import Index, String, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import JSON, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.database import Base


class FeatureStore(Base):
    __tablename__ = "feature_stores"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("subjects.id", ondelete="CASCADE"),
        nullable=False,
    )
    feature_group: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        comment="Logical grouping, e.g. mobile_money_30d, telecom_90d",
    )
    features: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
        comment="Dictionary of computed feature name-value pairs",
    )
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    model_version_used: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        comment="Model version that produced these features",
    )

    # Relationships
    subject: Mapped["Subject"] = relationship(  # noqa: F821
        "Subject", back_populates="feature_stores", lazy="selectin"
    )

    __table_args__ = (
        Index("ix_feature_stores_subject_id", "subject_id"),
        Index("ix_feature_stores_feature_group", "feature_group"),
        Index("ix_feature_stores_computed_at", "computed_at"),
        Index("ix_feature_stores_model_version", "model_version_used"),
        Index(
            "ix_feature_stores_subject_group",
            "subject_id",
            "feature_group",
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<FeatureStore(id={self.id}, subject_id={self.subject_id}, "
            f"group={self.feature_group})>"
        )
