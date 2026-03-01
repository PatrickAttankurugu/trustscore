from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    app_name: str = "TrustScore"
    app_version: str = "1.0.0"
    debug: bool = False

    # Database
    database_url: str = "postgresql+asyncpg://trustscore:trustscore@postgres:5432/trustscore"
    database_url_sync: str = "postgresql://trustscore:trustscore@postgres:5432/trustscore"

    # Redis
    redis_url: str = "redis://redis:6379/0"

    # MLflow
    mlflow_tracking_uri: str = "http://mlflow:5000"

    # Security
    secret_key: str = "change-me-in-production"
    encryption_key: str = "change-me-32-byte-key-here-1234"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    # Rate limiting
    api_rate_limit_per_minute: int = 60

    # Data retention
    data_retention_days: int = 180

    model_config = {"env_file": ".env", "extra": "ignore"}


@lru_cache()
def get_settings() -> Settings:
    return Settings()
