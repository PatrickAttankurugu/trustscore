# TrustScore Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build an AI-powered alternative credit scoring platform that analyzes mobile money, telecom, utility, and behavioral data to generate credit scores for unbanked individuals in Sub-Saharan Africa.

**Architecture:** FastAPI monolith with clean internal boundaries. XGBoost models with segment routing, MLflow for experiment tracking, PostgreSQL for storage, Redis for caching/queues. Full privacy/consent management and SHAP-based explainability.

**Tech Stack:** Python 3.11, FastAPI, SQLAlchemy, Alembic, XGBoost, scikit-learn, SHAP, MLflow, PostgreSQL 16, Redis, Docker Compose, pytest

---

## Phase 1: Project Foundation

### Task 1: Project scaffolding and dependencies

**Files:**
- Create: `requirements.txt`
- Create: `.env.example`
- Create: `.gitignore`
- Create: `Dockerfile`
- Create: `docker-compose.yml`
- Create: `alembic.ini`
- Create: `app/__init__.py`
- Create: `app/main.py`
- Create: `app/config.py`
- Create: `tests/__init__.py`
- Create: `tests/conftest.py`

**Step 1: Create requirements.txt**

```
fastapi==0.115.0
uvicorn[standard]==0.30.0
sqlalchemy==2.0.35
alembic==1.13.2
asyncpg==0.29.0
psycopg2-binary==2.9.9
pydantic==2.9.0
pydantic-settings==2.5.0
python-jose[cryptography]==3.3.0
passlib[bcrypt]==1.7.4
python-multipart==0.0.9
redis==5.1.0
celery==5.4.0
httpx==0.27.0
xgboost==2.1.1
scikit-learn==1.5.2
shap==0.46.0
mlflow==2.16.0
pandas==2.2.3
numpy==1.26.4
cryptography==43.0.0
pytest==8.3.3
pytest-asyncio==0.24.0
pytest-cov==5.0.0
factory-boy==3.3.1
faker==28.4.1
aiofiles==24.1.0
tenacity==9.0.0
```

**Step 2: Create .env.example**

```
DATABASE_URL=postgresql+asyncpg://trustscore:trustscore@postgres:5432/trustscore
DATABASE_URL_SYNC=postgresql://trustscore:trustscore@postgres:5432/trustscore
REDIS_URL=redis://redis:6379/0
MLFLOW_TRACKING_URI=http://mlflow:5000
SECRET_KEY=change-me-in-production
ENCRYPTION_KEY=change-me-32-byte-key-here-1234
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=15
REFRESH_TOKEN_EXPIRE_DAYS=7
API_RATE_LIMIT_PER_MINUTE=60
DATA_RETENTION_DAYS=180
```

**Step 3: Create .gitignore**

Standard Python gitignore + .env, mlruns/, __pycache__, .pytest_cache, *.pyc

**Step 4: Create Dockerfile**

```dockerfile
FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libpq-dev && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
```

**Step 5: Create docker-compose.yml**

Services: api (port 8000), postgres (port 5432), redis (port 6379), mlflow (port 5001), worker (celery)

**Step 6: Create app/config.py with Pydantic Settings**

**Step 7: Create app/main.py with FastAPI app**

**Step 8: Create tests/conftest.py with test fixtures**

**Step 9: Verify docker-compose builds**

Run: `docker-compose build`

**Step 10: Commit**

```bash
git add -A && git commit -m "feat: project scaffolding with Docker, FastAPI, and dependencies"
```

---

### Task 2: Database models and migrations

**Files:**
- Create: `app/models/__init__.py`
- Create: `app/models/base.py`
- Create: `app/models/user.py`
- Create: `app/models/subject.py`
- Create: `app/models/data_point.py`
- Create: `app/models/consent.py`
- Create: `app/models/credit_score.py`
- Create: `app/models/audit_log.py`
- Create: `app/models/api_key.py`
- Create: `app/database.py`
- Create: `alembic/env.py`

All SQLAlchemy models with encrypted PII fields, relationships, and indexes.

---

### Task 3: Authentication and RBAC

**Files:**
- Create: `app/api/v1/auth.py`
- Create: `app/services/auth.py`
- Create: `app/schemas/auth.py`
- Create: `app/api/deps.py`
- Create: `tests/test_auth.py`

JWT + API key auth, role-based access control (admin, lender, developer, auditor).

---

### Task 4: Consent management

**Files:**
- Create: `app/api/v1/consent.py`
- Create: `app/services/consent.py`
- Create: `app/schemas/consent.py`
- Create: `tests/test_consent.py`

Grant/revoke consent, verification at checkpoints, cascading deletion on revocation.

---

## Phase 2: Data Layer

### Task 5: Data ingestion API and adapters

**Files:**
- Create: `app/api/v1/data_ingestion.py`
- Create: `app/schemas/data_point.py`
- Create: `app/services/data_ingestion.py`
- Create: `app/integrations/__init__.py`
- Create: `app/integrations/base.py`
- Create: `app/integrations/mobile_money.py`
- Create: `app/integrations/telecom.py`
- Create: `app/integrations/utility.py`
- Create: `app/integrations/ecommerce.py`
- Create: `app/integrations/behavioral.py`
- Create: `tests/test_data_ingestion.py`

Unified adapter pattern, consent verification before storage, field-level encryption.

---

### Task 6: Feature engineering pipeline

**Files:**
- Create: `app/ml/features/__init__.py`
- Create: `app/ml/features/base.py`
- Create: `app/ml/features/transaction.py`
- Create: `app/ml/features/payment_consistency.py`
- Create: `app/ml/features/network.py`
- Create: `app/ml/features/behavioral.py`
- Create: `app/ml/features/store.py`
- Create: `tests/test_features.py`

Feature groups with compute methods, Redis caching, feature store in PostgreSQL.

---

## Phase 3: ML Pipeline

### Task 7: ML models and training pipeline

**Files:**
- Create: `app/ml/models/__init__.py`
- Create: `app/ml/models/base_score.py`
- Create: `app/ml/models/segment_router.py`
- Create: `app/ml/training/__init__.py`
- Create: `app/ml/training/trainer.py`
- Create: `app/ml/training/evaluator.py`
- Create: `tests/test_ml_models.py`

XGBoost models, segment routing, MLflow integration, champion/challenger framework.

---

### Task 8: Model serving and scoring API

**Files:**
- Create: `app/ml/serving/__init__.py`
- Create: `app/ml/serving/predictor.py`
- Create: `app/api/v1/scores.py`
- Create: `app/schemas/score.py`
- Create: `app/services/scoring.py`
- Create: `tests/test_scoring.py`

Score generation, caching, bulk scoring endpoint.

---

### Task 9: Explainability layer

**Files:**
- Create: `app/api/v1/explanations.py`
- Create: `app/schemas/explanation.py`
- Create: `app/services/explainability.py`
- Create: `app/ml/serving/explainer.py`
- Create: `tests/test_explainability.py`

SHAP-based explanations, human-readable templates, multi-language support.

---

### Task 10: Fairness monitoring

**Files:**
- Create: `app/ml/fairness/__init__.py`
- Create: `app/ml/fairness/monitor.py`
- Create: `app/ml/fairness/metrics.py`
- Create: `app/ml/fairness/reports.py`
- Create: `tests/test_fairness.py`

Demographic parity, equal opportunity, disparate impact, alerting.

---

## Phase 4: Security & Compliance

### Task 11: Encryption and audit logging

**Files:**
- Create: `app/security/__init__.py`
- Create: `app/security/encryption.py`
- Create: `app/security/audit.py`
- Create: `app/security/data_minimization.py`
- Create: `tests/test_security.py`

AES-256 field-level encryption, hash-chained audit log, data retention policies.

---

### Task 12: Compliance endpoints

**Files:**
- Create: `app/api/v1/compliance.py`
- Create: `app/schemas/compliance.py`
- Create: `app/services/compliance.py`
- Create: `tests/test_compliance.py`

Data export, right to be forgotten, fairness reports, audit trail access.

---

## Phase 5: Admin & Polish

### Task 13: Admin endpoints and health checks

**Files:**
- Create: `app/api/v1/admin.py`
- Create: `app/schemas/admin.py`
- Create: `tests/test_admin.py`

Model management, retraining trigger, health check, usage metrics.

---

### Task 14: Rate limiting and middleware

**Files:**
- Create: `app/middleware/__init__.py`
- Create: `app/middleware/rate_limit.py`
- Create: `app/middleware/request_logging.py`

Redis-based rate limiting per API key tier.

---

### Task 15: Synthetic data seeder

**Files:**
- Create: `scripts/seed_data.py`
- Create: `scripts/train_initial_model.py`

Generate realistic test data, train initial model on synthetic data.

---

### Task 16: Final integration testing and README

**Files:**
- Create: `tests/test_integration.py`
- Create: `README.md`

End-to-end pipeline test, project documentation.

---
