from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.api.deps import require_role
from app.models.user import User
from app.schemas.score import ScoreExplanation
from app.services.scoring import get_score_explanation

router = APIRouter(prefix="/scores", tags=["Explainability"])


@router.get("/{score_id}/explain", response_model=ScoreExplanation)
async def explain_score(
    score_id: UUID,
    user: User = Depends(require_role("admin", "lender", "developer", "auditor")),
    db: AsyncSession = Depends(get_db),
):
    explanation = await get_score_explanation(db, score_id)
    if not explanation:
        raise HTTPException(status_code=404, detail="Score not found")
    return ScoreExplanation(**explanation)
