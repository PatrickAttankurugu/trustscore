import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.middleware.rate_limit import RateLimitMiddleware
from app.middleware.request_logging import RequestLoggingMiddleware
from app.api.v1 import auth, consent, data_ingestion, scores, explanations, compliance, admin

settings = get_settings()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting TrustScore API v%s", settings.app_version)
    # Pre-load ML model on startup
    try:
        from app.ml.serving.predictor import get_predictor
        get_predictor()
        logger.info("ML model loaded successfully")
    except Exception as e:
        logger.warning("ML model pre-loading failed: %s", e)
    yield
    logger.info("Shutting down TrustScore API")


app = FastAPI(
    title="TrustScore API",
    description=(
        "AI-powered alternative credit scoring platform for Sub-Saharan Africa. "
        "Analyzes mobile money, telecom, utility, and behavioral data to generate "
        "credit scores for unbanked individuals."
    ),
    version=settings.app_version,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# Middleware (order matters - last added runs first)
app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API v1 routes
app.include_router(auth.router, prefix="/api/v1")
app.include_router(consent.router, prefix="/api/v1")
app.include_router(data_ingestion.router, prefix="/api/v1")
app.include_router(scores.router, prefix="/api/v1")
app.include_router(explanations.router, prefix="/api/v1")
app.include_router(compliance.router, prefix="/api/v1")
app.include_router(admin.router, prefix="/api/v1")


@app.get("/", tags=["Root"])
async def root():
    return {
        "name": settings.app_name,
        "version": settings.app_version,
        "description": "Alternative Credit Scoring API for Sub-Saharan Africa",
        "docs": "/docs",
    }
