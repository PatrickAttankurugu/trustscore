from abc import ABC, abstractmethod
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession


class BaseFeatureGroup(ABC):
    name: str = "base"

    @abstractmethod
    async def compute(
        self, session: AsyncSession, subject_id: UUID, window_days: int = 90
    ) -> dict[str, float | None]:
        ...

    def get_feature_descriptions(self) -> dict[str, str]:
        return {}
