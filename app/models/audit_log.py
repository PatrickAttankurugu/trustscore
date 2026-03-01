import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Index,
    BigInteger,
    String,
    DateTime,
    Enum,
    ForeignKey,
)
from sqlalchemy.dialects.postgresql import JSON, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.database import Base


class ActorType(str, enum.Enum):
    USER = "user"
    SYSTEM = "system"
    API_KEY = "api_key"


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_type: Mapped[ActorType] = mapped_column(
        Enum(ActorType, name="actor_type", create_constraint=True),
        nullable=False,
    )
    action: Mapped[str] = mapped_column(
        String(100), nullable=False, comment="Action performed, e.g. score.generate"
    )
    resource_type: Mapped[str] = mapped_column(
        String(100), nullable=False, comment="Type of resource acted upon"
    )
    resource_id: Mapped[str] = mapped_column(
        String(255), nullable=False, comment="ID of the resource acted upon"
    )
    details: Mapped[dict | None] = mapped_column(
        JSON, nullable=True, comment="Additional context about the action"
    )
    ip_address: Mapped[str | None] = mapped_column(
        String(45), nullable=True, comment="IPv4 or IPv6 address"
    )
    previous_hash: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
        comment="SHA-512 hash of the previous audit log entry",
    )
    entry_hash: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        comment="SHA-512 hash of this entry for tamper detection",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    actor: Mapped["User | None"] = relationship(  # noqa: F821
        "User", back_populates="audit_logs", lazy="selectin"
    )

    __table_args__ = (
        Index("ix_audit_logs_actor_id", "actor_id"),
        Index("ix_audit_logs_actor_type", "actor_type"),
        Index("ix_audit_logs_action", "action"),
        Index("ix_audit_logs_resource_type", "resource_type"),
        Index("ix_audit_logs_resource_id", "resource_id"),
        Index("ix_audit_logs_created_at", "created_at"),
        Index("ix_audit_logs_entry_hash", "entry_hash", unique=True),
    )

    def __repr__(self) -> str:
        return (
            f"<AuditLog(id={self.id}, actor_type={self.actor_type}, "
            f"action={self.action}, resource={self.resource_type}/{self.resource_id})>"
        )
