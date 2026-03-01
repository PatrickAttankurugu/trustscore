from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.api.deps import require_role
from app.models.user import User
from app.schemas.score import ScoreRequest, ScoreResponse, ScoreBulkRequest, ScoreBulkResponse
from app.services.scoring import generate_score, get_score_by_id
from app.services.consent import get_active_consent

router = APIRouter(prefix="/scores", tags=["Credit Scoring"])


@router.post("/", response_model=ScoreResponse, status_code=status.HTTP_201_CREATED)
async def create_score(
    data: ScoreRequest,
    user: User = Depends(require_role("admin", "lender")),
    db: AsyncSession = Depends(get_db),
):
    consent = await get_active_consent(db, data.subject_id)
    if not consent:
        raise HTTPException(status_code=403, detail="No active consent for this subject")

    score = await generate_score(db, data.subject_id, data.force_refresh)
    return score


@router.post("/bulk", response_model=ScoreBulkResponse)
async def create_bulk_scores(
    data: ScoreBulkRequest,
    user: User = Depends(require_role("admin", "lender")),
    db: AsyncSession = Depends(get_db),
):
    scores = []
    failed = []

    for subject_id in data.subject_ids:
        try:
            consent = await get_active_consent(db, subject_id)
            if not consent:
                failed.append({"subject_id": str(subject_id), "reason": "No active consent"})
                continue
            score = await generate_score(db, subject_id, data.force_refresh)
            scores.append(score)
        except Exception as e:
            failed.append({"subject_id": str(subject_id), "reason": str(e)})

    return ScoreBulkResponse(scores=scores, failed=failed)


@router.get("/{score_id}", response_model=ScoreResponse)
async def get_score(
    score_id: UUID,
    user: User = Depends(require_role("admin", "lender", "auditor")),
    db: AsyncSession = Depends(get_db),
):
    score = await get_score_by_id(db, score_id)
    if not score:
        raise HTTPException(status_code=404, detail="Score not found")
    return score
