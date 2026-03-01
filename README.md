# TrustScore - AI-Powered Alternative Credit Scoring

Alternative credit scoring platform for Sub-Saharan Africa. Uses AI to analyze mobile money transactions, telecom data, utility payments, and behavioral patterns to generate credit scores for individuals with no formal banking history.

## Problem

Over 350 million adults in Sub-Saharan Africa are unbanked and lack traditional credit histories. Financial institutions cannot assess their creditworthiness, leaving massive revenue potential untapped.

## Solution

TrustScore analyzes alternative data sources to generate credit scores (300-850) with full explainability and fairness monitoring.

## Architecture

```
┌─────────────────────────────────────────────────────┐
│                   FastAPI Application                │
├──────────┬──────────┬──────────┬────────────────────┤
│  Auth &  │  Data    │  ML      │  Compliance &      │
│  RBAC    │  Ingest  │  Scoring │  Privacy           │
├──────────┴──────────┴──────────┴────────────────────┤
│              Feature Engineering Pipeline             │
├──────────────────────────────────────────────────────┤
│  PostgreSQL  │  Redis  │  MLflow  │  Celery Worker   │
└──────────────┴─────────┴──────────┴──────────────────┘
```

## Tech Stack

- **API**: Python 3.11, FastAPI, SQLAlchemy 2.0
- **ML**: XGBoost, scikit-learn, SHAP, MLflow
- **Database**: PostgreSQL 16 (pgcrypto)
- **Cache/Queue**: Redis, Celery
- **Infrastructure**: Docker Compose

## Quick Start

### Prerequisites

- Docker and Docker Compose

### Setup

```bash
# Clone the repository
git clone https://github.com/yourusername/trustscore.git
cd trustscore

# Copy environment file
cp .env.example .env

# Build and start services
docker-compose up --build -d

# Wait for services to be healthy, then seed the database
docker-compose exec api python -m scripts.seed_data

# Train the initial ML model
docker-compose exec api python -m scripts.train_initial_model
```

The API will be available at `http://localhost:8000`.

### API Documentation

- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`
- MLflow UI: `http://localhost:5001`

## API Overview

### Authentication

```bash
# Register a user
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email": "user@example.com", "password": "password123", "full_name": "Test User", "role": "lender"}'

# Login
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "admin@trustscore.io", "password": "admin123456"}'
```

### Credit Scoring

```bash
# Generate a credit score
curl -X POST http://localhost:8000/api/v1/scores/ \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"subject_id": "<uuid>"}'

# Get score explanation
curl http://localhost:8000/api/v1/scores/<score_id>/explain \
  -H "Authorization: Bearer <token>"
```

### Key Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/auth/register` | POST | Register new user |
| `/api/v1/auth/login` | POST | Get JWT tokens |
| `/api/v1/consent/` | POST | Grant data consent |
| `/api/v1/data/ingest` | POST | Ingest data points |
| `/api/v1/scores/` | POST | Generate credit score |
| `/api/v1/scores/{id}/explain` | GET | Score explanation (SHAP) |
| `/api/v1/scores/bulk` | POST | Batch scoring (up to 100) |
| `/api/v1/compliance/data-export/{id}` | GET | GDPR data export |
| `/api/v1/compliance/data-deletion/{id}` | DELETE | Right to be forgotten |
| `/api/v1/compliance/fairness-report/{v}` | GET | Model fairness report |
| `/api/v1/admin/health` | GET | System health check |
| `/api/v1/admin/retrain` | POST | Trigger model retraining |

## ML Pipeline

### Feature Groups

- **Transaction**: Volume, amounts, velocity, counterparty diversity
- **Payment Consistency**: Utility streaks, regularity scores, missed payments
- **Network**: Contact diversity, P2P transfer breadth, network score
- **Behavioral**: Device tenure, location stability, activity patterns

### Model Architecture

- XGBoost gradient boosting with segment routing
- Segment models: `full_profile`, `mobile_money_heavy`, `telecom_only`, `base`
- Score range: 300-850 with confidence indicator
- Risk tiers: very_low, low, medium, high, very_high

### Explainability

- SHAP-based feature attribution
- Human-readable explanations in English and French
- Top contributing factors for each score

### Fairness Monitoring

- Demographic parity across gender, region, age group
- Equal opportunity metrics
- Disparate impact ratio (threshold: 0.8)
- Automated alerts on bias detection

## Security

- AES-256 field-level encryption for PII
- JWT + API key authentication
- Role-based access control (admin, lender, developer, auditor)
- Hash-chained tamper-evident audit log
- Consent management with cascading deletion
- Data retention policies (configurable, default 180 days)
- GDPR-style data export and deletion endpoints

## Data Sources

| Source | Provider Examples | Data Types |
|--------|------------------|------------|
| Mobile Money | MTN, M-Pesa, Orange Money | Transactions, transfers, payments |
| Telecom | Airtel, Safaricom | Airtime, call/SMS patterns |
| Utility | ECG, GWCL | Payment history, on-time status |
| E-Commerce | Jumia, Konga | Purchase patterns |
| Behavioral | App data | Device, location, activity |

## Testing

```bash
# Run all tests
docker-compose exec api pytest tests/ -v

# Run with coverage
docker-compose exec api pytest tests/ --cov=app --cov-report=term-missing
```

## Revenue Model

- **Per-Score Pricing**: Variable per credit score based on data richness
- **Volume Licensing**: Annual contracts for high-volume clients
- **API Access**: Monthly subscription for fintech developers
- **White-Label**: Platform licensing for banks

## License

Proprietary - All rights reserved.
