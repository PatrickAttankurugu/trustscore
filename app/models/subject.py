import uuid
from datetime import datetime

from sqlalchemy import Index, String, DateTime, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.database import Base


class Subject(Base):
    __tablename__ = "subjects"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    external_id: Mapped[str] = mapped_column(
        String(255), unique=True, nullable=False, comment="Partner reference ID"
    )
    phone_hash: Mapped[str] = mapped_column(
        String(128), nullable=False, comment="SHA-256 hash of phone number"
    )
    region: Mapped[str | None] = mapped_column(String(100), nullable=True)
    country: Mapped[str] = mapped_column(String(3), nullable=False, comment="ISO 3166-1 alpha-3")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Relationships
    data_points: Mapped[list["DataPoint"]] = relationship(  # noqa: F821
        "DataPoint", back_populates="subject", cascade="all, delete-orphan", lazy="noload"
    )
    consents: Mapped[list["Consent"]] = relationship(  # noqa: F821
        "Consent", back_populates="subject", cascade="all, delete-orphan", lazy="noload"
    )
    credit_scores: Mapped[list["CreditScore"]] = relationship(  # noqa: F821
        "CreditScore", back_populates="subject", cascade="all, delete-orphan", lazy="noload"
    )
    feature_stores: Mapped[list["FeatureStore"]] = relationship(  # noqa: F821
        "FeatureStore", back_populates="subject", cascade="all, delete-orphan", lazy="noload"
    )

    __table_args__ = (
        Index("ix_subjects_external_id", "external_id", unique=True),
        Index("ix_subjects_phone_hash", "phone_hash"),
        Index("ix_subjects_country", "country"),
        Index("ix_subjects_created_at", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<Subject(id={self.id}, external_id={self.external_id}, country={self.country})>"
