from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.credit_score import CreditScore, RiskTierEnum
from app.models.data_point import DataPoint
from app.ml.features import ALL_FEATURE_GROUPS, FeatureStoreService
from app.ml.serving.predictor import get_predictor
from app.ml.serving.explainer import ScoreExplainer


feature_store = FeatureStoreService(ALL_FEATURE_GROUPS)
explainer = ScoreExplainer()


async def generate_score(
    session: AsyncSession, subject_id: UUID, force_refresh: bool = False
) -> CreditScore:
    # Check for recent valid score
    if not force_refresh:
        existing = await _get_valid_score(session, subject_id)
        if existing:
            return existing

    # Compute features
    cached = await feature_store.get_cached_features(session, subject_id)
    if cached and not force_refresh:
        features = cached
    else:
        features = await feature_store.compute_all_features(session, subject_id)

    # Determine available data sources
    result = await session.execute(
        select(DataPoint.source_type).where(
            DataPoint.subject_id == subject_id
        ).distinct()
    )
    sources = [row[0].value if hasattr(row[0], 'value') else row[0] for row in result.all()]

    # Predict
    predictor = get_predictor()
    prediction = predictor.predict(features, sources)

    # Get top factors
    try:
        model = predictor.router.get_model(prediction["segment_used"])
        all_factors = explainer.explain(model, features)
        top_factors = explainer.get_top_factors(all_factors)
    except Exception:
        top_factors = []

    # Save score
    score = CreditScore(
        id=uuid4(),
        subject_id=subject_id,
        score=prediction["score"],
        confidence=prediction["confidence"],
        risk_tier=RiskTierEnum(prediction["risk_tier"]),
        segment_used=prediction["segment_used"],
        model_version=prediction["model_version"],
        top_factors=[f for f in top_factors],
        data_sources_used=sources,
        generated_at=datetime.now(timezone.utc),
        valid_until=datetime.now(timezone.utc) + timedelta(days=30),
    )
    session.add(score)

    # Save features
    await feature_store.save_features(session, subject_id, features, prediction["model_version"])

    await session.flush()
    return score


async def _get_valid_score(session: AsyncSession, subject_id: UUID) -> CreditScore | None:
    now = datetime.now(timezone.utc)
    result = await session.execute(
        select(CreditScore).where(
            and_(
                CreditScore.subject_id == subject_id,
                CreditScore.valid_until >= now,
            )
        ).order_by(CreditScore.generated_at.desc())
    )
    return result.scalar_one_or_none()


async def get_score_by_id(session: AsyncSession, score_id: UUID) -> CreditScore | None:
    result = await session.execute(
        select(CreditScore).where(CreditScore.id == score_id)
    )
    return result.scalar_one_or_none()


async def get_score_explanation(
    session: AsyncSession, score_id: UUID
) -> dict | None:
    score = await get_score_by_id(session, score_id)
    if not score:
        return None

    # Recompute full explanation
    features = await feature_store.get_cached_features(session, score.subject_id)
    if not features:
        features = await feature_store.compute_all_features(session, score.subject_id)

    predictor = get_predictor()
    try:
        model = predictor.router.get_model(score.segment_used)
        all_factors = explainer.explain(model, features)
    except Exception:
        all_factors = score.top_factors or []

    summary_en = explainer.generate_summary(all_factors, "en")
    summary_fr = explainer.generate_summary(all_factors, "fr")

    return {
        "score_id": score.id,
        "subject_id": score.subject_id,
        "score": score.score,
        "all_factors": all_factors,
        "summary_en": summary_en,
        "summary_fr": summary_fr,
        "model_version": score.model_version,
        "generated_at": score.generated_at,
    }
