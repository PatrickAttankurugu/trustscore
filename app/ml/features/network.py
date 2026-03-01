from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.ml.features.base import BaseFeatureGroup
from app.models.data_point import DataPoint, SourceTypeEnum, DataCategoryEnum


class NetworkFeatures(BaseFeatureGroup):
    name = "network"

    async def compute(
        self, session: AsyncSession, subject_id: UUID, window_days: int = 90
    ) -> dict[str, float | None]:
        now = datetime.now(timezone.utc)
        cutoff_30 = now - timedelta(days=30)
        cutoff_90 = now - timedelta(days=window_days)

        # Telecom data for contacts
        result = await session.execute(
            select(DataPoint).where(
                and_(
                    DataPoint.subject_id == subject_id,
                    DataPoint.source_type == SourceTypeEnum.telecom,
                    DataPoint.timestamp >= cutoff_30,
                )
            )
        )
        telecom_records = list(result.scalars().all())

        # Mobile money transfers for P2P diversity
        result = await session.execute(
            select(DataPoint).where(
                and_(
                    DataPoint.subject_id == subject_id,
                    DataPoint.source_type == SourceTypeEnum.mobile_money,
                    DataPoint.category == DataCategoryEnum.transfer,
                    DataPoint.timestamp >= cutoff_90,
                )
            )
        )
        transfers = list(result.scalars().all())

        # Unique contacts from telecom
        contacts = set()
        for r in telecom_records:
            if r.metadata_:
                contact = r.metadata_.get("contact") or r.metadata_.get("phone_number")
                if contact:
                    contacts.add(contact)
        unique_contacts_30d = float(len(contacts))

        # P2P transfer diversity
        counterparties = set()
        for t in transfers:
            if t.metadata_:
                cp = t.metadata_.get("counterparty") or t.metadata_.get("recipient")
                if cp:
                    counterparties.add(cp)
        p2p_transfer_diversity = float(len(counterparties))

        # Network score: weighted combination
        network_score = (unique_contacts_30d * 0.4) + (p2p_transfer_diversity * 0.6)

        return {
            "unique_contacts_30d": unique_contacts_30d if telecom_records else None,
            "p2p_transfer_diversity": p2p_transfer_diversity if transfers else None,
            "network_score": network_score if (telecom_records or transfers) else None,
        }

    def get_feature_descriptions(self) -> dict[str, str]:
        return {
            "unique_contacts_30d": "Number of unique communication contacts in 30 days",
            "p2p_transfer_diversity": "Number of unique P2P money transfer counterparties",
            "network_score": "Weighted financial and social network strength",
        }
