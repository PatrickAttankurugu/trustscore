"""
Hash-chained audit logging for tamper-evident record keeping.

Each audit entry contains a SHA-256 hash that chains it to the previous entry,
forming an append-only verifiable log similar to a blockchain.
"""

import hashlib
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog

GENESIS_HASH = "genesis"


def _compute_entry_hash(
    previous_hash: str,
    actor_id: str,
    actor_type: str,
    action: str,
    resource_type: str,
    resource_id: str,
    timestamp: str,
) -> str:
    """Compute the SHA-256 integrity hash for an audit entry.

    The hash covers the chain link (previous_hash) plus all semantically
    important fields so any modification is detectable.
    """
    payload = "|".join([
        previous_hash,
        actor_id,
        actor_type,
        action,
        resource_type,
        resource_id,
        timestamp,
    ])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class AuditLogger:
    """Creates hash-chained audit log entries in the database.

    Usage::

        logger = AuditLogger(session)
        await logger.log(
            actor_id=user.id,
            actor_type="user",
            action="create",
            resource_type="subject",
            resource_id=str(subject.id),
            details={"country": "KEN"},
            ip_address=request.client.host,
        )
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def _get_last_hash(self) -> str | None:
        """Retrieve the entry_hash of the most recent audit log entry.

        Returns None when the table is empty (genesis case).
        """
        stmt = (
            select(AuditLog.entry_hash)
            .order_by(AuditLog.id.desc())
            .limit(1)
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def log(
        self,
        actor_id: uuid.UUID | str,
        actor_type: str,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        details: dict[str, Any] | None = None,
        ip_address: str | None = None,
    ) -> AuditLog:
        """Create a new hash-chained audit log entry.

        Args:
            actor_id: UUID of the user or system component performing the action.
            actor_type: Category of actor (``user``, ``system``, ``api_key``).
            action: The operation performed (``create``, ``read``, ``update``,
                ``delete``, ``login``, ``export``, etc.).
            resource_type: The type of resource affected (``subject``,
                ``credit_score``, ``consent``, etc.).
            resource_id: Optional identifier of the specific resource instance.
            details: Optional JSON-serialisable dict with additional context.
            ip_address: Optional client IP address.

        Returns:
            The persisted ``AuditLog`` instance (already flushed so ``id`` is
            available).
        """
        now = datetime.now(timezone.utc)
        last_hash = await self._get_last_hash()

        # For the hash computation, use "genesis" when there is no previous entry
        previous_hash_for_compute = last_hash if last_hash is not None else GENESIS_HASH

        actor_id_str = str(actor_id) if actor_id else ""
        resource_id_str = str(resource_id) if resource_id else ""

        entry_hash = _compute_entry_hash(
            previous_hash=previous_hash_for_compute,
            actor_id=actor_id_str,
            actor_type=actor_type,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id_str,
            timestamp=now.isoformat(),
        )

        entry = AuditLog(
            actor_id=uuid.UUID(actor_id_str) if actor_id_str else None,
            actor_type=actor_type,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id_str or "",
            details=details,
            ip_address=ip_address,
            previous_hash=last_hash,  # None for the first entry (genesis)
            entry_hash=entry_hash,
            created_at=now,
        )

        self._session.add(entry)
        await self._session.flush()
        return entry

    @staticmethod
    async def verify_chain(session: AsyncSession) -> tuple[bool, list[str]]:
        """Verify the integrity of the entire audit log hash chain.

        Walks every entry in insertion order (by ``id``), recomputes its
        expected hash, and checks it against the stored ``entry_hash``.

        Args:
            session: An async database session.

        Returns:
            A tuple of ``(is_valid, errors)`` where ``is_valid`` is ``True``
            when the full chain is intact, and ``errors`` is a list of
            human-readable descriptions of any broken links.
        """
        stmt = select(AuditLog).order_by(AuditLog.id.asc())
        result = await session.execute(stmt)
        entries: list[AuditLog] = list(result.scalars().all())

        if not entries:
            return True, []

        errors: list[str] = []
        expected_previous: str | None = None  # None means genesis

        for entry in entries:
            # Verify the previous_hash pointer
            if entry.previous_hash != expected_previous:
                errors.append(
                    f"Entry id={entry.id}: "
                    f"previous_hash mismatch - stored '{entry.previous_hash}' "
                    f"but expected '{expected_previous}'"
                )

            # Recompute the entry hash
            previous_for_compute = (
                entry.previous_hash
                if entry.previous_hash is not None
                else GENESIS_HASH
            )
            expected_hash = _compute_entry_hash(
                previous_hash=previous_for_compute,
                actor_id=str(entry.actor_id) if entry.actor_id else "",
                actor_type=entry.actor_type
                if isinstance(entry.actor_type, str)
                else entry.actor_type.value,
                action=entry.action,
                resource_type=entry.resource_type,
                resource_id=str(entry.resource_id) if entry.resource_id else "",
                timestamp=entry.created_at.isoformat(),
            )

            if entry.entry_hash != expected_hash:
                errors.append(
                    f"Entry id={entry.id}: "
                    f"entry_hash mismatch - stored '{entry.entry_hash}' "
                    f"but computed '{expected_hash}'"
                )

            expected_previous = entry.entry_hash

        return len(errors) == 0, errors
