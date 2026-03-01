import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Index,
    String,
    DateTime,
    Enum,
    ForeignKey,
    Numeric,
    Text,
)
from sqlalchemy.dialects.postgresql import JSON, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.database import Base


class SourceType(str, enum.Enum):
    MOBILE_MONEY = "mobile_money"
    TELECOM = "telecom"
    UTILITY = "utility"
    ECOMMERCE = "ecommerce"
    BEHAVIORAL = "behavioral"


class DataCategory(str, enum.Enum):
    PAYMENT = "payment"
    TRANSFER = "transfer"
    PURCHASE = "purchase"
    USAGE = "usage"


class DataPoint(Base):
    __tablename__ = "data_points"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("subjects.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_type: Mapped[SourceType] = mapped_column(
        Enum(SourceType, name="source_type", create_constraint=True),
        nullable=False,
    )
    category: Mapped[DataCategory] = mapped_column(
        Enum(DataCategory, name="data_category", create_constraint=True),
        nullable=False,
    )
    amount: Mapped[float | None] = mapped_column(
        Numeric(precision=18, scale=4), nullable=True
    )
    currency: Mapped[str | None] = mapped_column(
        String(3), nullable=True, comment="ISO 4217 currency code"
    )
    metadata_: Mapped[dict | None] = mapped_column(
        "metadata", JSON, nullable=True, comment="Additional unstructured metadata"
    )
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, comment="When the data event occurred"
    )
    consent_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("consents.id", ondelete="RESTRICT"),
        nullable=False,
    )
    encrypted_raw: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="AES-encrypted original data payload"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    subject: Mapped["Subject"] = relationship(  # noqa: F821
        "Subject", back_populates="data_points", lazy="selectin"
    )
    consent: Mapped["Consent"] = relationship(  # noqa: F821
        "Consent", back_populates="data_points", lazy="selectin"
    )

    __table_args__ = (
        Index("ix_data_points_subject_id", "subject_id"),
        Index("ix_data_points_source_type", "source_type"),
        Index("ix_data_points_category", "category"),
        Index("ix_data_points_timestamp", "timestamp"),
        Index("ix_data_points_consent_id", "consent_id"),
        Index("ix_data_points_subject_source", "subject_id", "source_type"),
        Index("ix_data_points_subject_timestamp", "subject_id", "timestamp"),
    )

    def __repr__(self) -> str:
        return (
            f"<DataPoint(id={self.id}, subject_id={self.subject_id}, "
            f"source={self.source_type}, category={self.category})>"
        )
