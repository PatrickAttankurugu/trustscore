import uuid
from datetime import datetime

from sqlalchemy import (
    Index,
    String,
    Boolean,
    DateTime,
    ForeignKey,
    Text,
    Computed,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.database import Base


class Consent(Base):
    __tablename__ = "consents"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("subjects.id", ondelete="CASCADE"),
        nullable=False,
    )
    data_sources_consented: Mapped[list[str]] = mapped_column(
        ARRAY(String(50)),
        nullable=False,
        comment="List of consented data source types",
    )
    purpose: Mapped[str] = mapped_column(
        Text, nullable=False, comment="Purpose for which consent was granted"
    )
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        Computed("(revoked_at IS NULL)", persisted=True),
        comment="Computed: true when consent has not been revoked",
    )

    # Relationships
    subject: Mapped["Subject"] = relationship(  # noqa: F821
        "Subject", back_populates="consents", lazy="selectin"
    )
    data_points: Mapped[list["DataPoint"]] = relationship(  # noqa: F821
        "DataPoint", back_populates="consent", lazy="noload"
    )

    __table_args__ = (
        Index("ix_consents_subject_id", "subject_id"),
        Index("ix_consents_is_active", "is_active"),
        Index("ix_consents_expires_at", "expires_at"),
        Index("ix_consents_subject_active", "subject_id", "is_active"),
    )

    def __repr__(self) -> str:
        return f"<Consent(id={self.id}, subject_id={self.subject_id}, is_active={self.is_active})>"
