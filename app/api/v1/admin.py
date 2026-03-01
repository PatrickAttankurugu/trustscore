from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.api.deps import require_role
from app.models.user import User
from app.schemas.admin import HealthResponse, RetrainRequest, RetrainResponse
from app.config import get_settings

router = APIRouter(prefix="/admin", tags=["Admin"])
settings = get_settings()


@router.get("/health", response_model=HealthResponse)
async def health_check(db: AsyncSession = Depends(get_db)):
    # Check database
    db_status = "healthy"
    try:
        from sqlalchemy import text
        await db.execute(text("SELECT 1"))
    except Exception:
        db_status = "unhealthy"

    # Check Redis
    redis_status = "healthy"
    try:
        import redis as redis_lib
        r = redis_lib.from_url(settings.redis_url)
        r.ping()
    except Exception:
        redis_status = "unavailable"

    # Check MLflow
    mlflow_status = "healthy"
    try:
        import httpx
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{settings.mlflow_tracking_uri}/health", timeout=5)
            if resp.status_code != 200:
                mlflow_status = "unhealthy"
    except Exception:
        mlflow_status = "unavailable"

    overall = "healthy" if db_status == "healthy" else "degraded"

    return HealthResponse(
        status=overall,
        version=settings.app_version,
        database=db_status,
        redis=redis_status,
        mlflow=mlflow_status,
        timestamp=datetime.now(timezone.utc),
    )


@router.get("/models")
async def list_models(
    user: User = Depends(require_role("admin")),
):
    try:
        import mlflow
        mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
        client = mlflow.tracking.MlflowClient()
        models = []
        for rm in client.search_registered_models():
            latest = rm.latest_versions
            for v in latest:
                models.append({
                    "name": rm.name,
                    "version": v.version,
                    "stage": v.current_stage,
                    "created_at": v.creation_timestamp,
                    "description": rm.description,
                })
        return {"models": models, "production_model": None}
    except Exception:
        from app.ml.serving.predictor import get_predictor
        predictor = get_predictor()
        return {
            "models": [{
                "name": "base_model",
                "version": predictor.model_version,
                "stage": "Production",
                "created_at": datetime.now(timezone.utc).isoformat(),
            }],
            "production_model": predictor.model_version,
        }


@router.post("/retrain", response_model=RetrainResponse)
async def trigger_retrain(
    data: RetrainRequest,
    user: User = Depends(require_role("admin")),
):
    # In production, this would dispatch a Celery task
    return RetrainResponse(
        task_id="retrain_" + datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S"),
        status="queued",
        message=f"Retraining queued. Reason: {data.reason}",
    )


@router.get("/metrics")
async def usage_metrics(
    user: User = Depends(require_role("admin")),
):
    return {
        "period": "last_24h",
        "total_requests": 0,
        "score_requests": 0,
        "data_ingestion_requests": 0,
        "avg_response_time_ms": 0,
        "error_rate": 0,
        "active_api_keys": 0,
        "unique_subjects_scored": 0,
        "message": "Metrics available after production deployment with monitoring enabled",
    }
