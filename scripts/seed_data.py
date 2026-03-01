"""
Seed the database with realistic synthetic data for testing.
Run: docker-compose exec api python -m scripts.seed_data
"""
import asyncio
import random
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import text
from app.database import engine, async_session, Base
from app.models.user import User, UserRoleEnum
from app.models.subject import Subject
from app.models.consent import Consent
from app.models.data_point import DataPoint, SourceTypeEnum, DataCategoryEnum
from app.services.auth import hash_password

# Seed random for reproducibility
random.seed(42)

REGIONS = ["Accra", "Kumasi", "Nairobi", "Lagos", "Kampala", "Dakar", "Kigali", "Dar es Salaam"]
COUNTRIES = ["GHA", "KEN", "NGA", "UGA", "SEN", "RWA", "TZA"]
CURRENCIES = ["GHS", "KES", "NGN", "UGX", "XOF", "RWF", "TZS"]

SOURCE_TYPES = list(SourceTypeEnum)
CATEGORIES = list(DataCategoryEnum)


def random_phone_hash():
    return f"hash_{uuid4().hex[:16]}"


def random_metadata(source_type: str) -> dict:
    if source_type == "mobile_money":
        return {
            "direction": random.choice(["incoming", "outgoing"]),
            "counterparty": f"user_{random.randint(1000, 9999)}",
            "transaction_type": random.choice(["deposit", "withdrawal", "transfer", "payment"]),
        }
    if source_type == "telecom":
        return {
            "contact": f"+233{random.randint(200000000, 299999999)}",
            "call_duration_seconds": random.randint(5, 600),
            "type": random.choice(["call", "sms", "airtime_purchase"]),
        }
    if source_type == "utility":
        return {
            "service_type": random.choice(["electricity", "water", "internet"]),
            "on_time": random.random() > 0.15,
            "provider": random.choice(["ECG", "GWCL", "Vodafone"]),
        }
    if source_type == "ecommerce":
        return {
            "platform": random.choice(["Jumia", "Takealot", "Konga"]),
            "product_category": random.choice(["electronics", "clothing", "food", "household"]),
        }
    return {
        "device_id": f"device_{random.randint(100, 999)}",
        "location": random.choice(REGIONS),
        "app_session_minutes": random.randint(1, 120),
    }


async def seed():
    # Create tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with async_session() as session:
        # Create admin user
        admin = User(
            id=uuid4(),
            email="admin@trustscore.io",
            hashed_password=hash_password("admin123456"),
            full_name="TrustScore Admin",
            role=UserRoleEnum.admin,
            is_active=True,
        )
        session.add(admin)

        # Create demo lender user
        lender = User(
            id=uuid4(),
            email="lender@demo.com",
            hashed_password=hash_password("lender123456"),
            full_name="Demo Lender",
            role=UserRoleEnum.lender,
            is_active=True,
        )
        session.add(lender)

        # Create demo developer user
        dev = User(
            id=uuid4(),
            email="dev@demo.com",
            hashed_password=hash_password("dev123456"),
            full_name="Demo Developer",
            role=UserRoleEnum.developer,
            is_active=True,
        )
        session.add(dev)

        # Create subjects
        subjects = []
        for i in range(50):
            region_idx = i % len(REGIONS)
            subject = Subject(
                id=uuid4(),
                external_id=f"EXT-{i+1:04d}",
                phone_hash=random_phone_hash(),
                region=REGIONS[region_idx],
                country=COUNTRIES[region_idx % len(COUNTRIES)],
            )
            session.add(subject)
            subjects.append(subject)

        await session.flush()

        # Create consent records
        consents = {}
        for subject in subjects:
            num_sources = random.randint(1, 5)
            sources = random.sample(
                ["mobile_money", "telecom", "utility", "ecommerce", "behavioral"],
                num_sources,
            )
            consent = Consent(
                id=uuid4(),
                subject_id=subject.id,
                data_sources_consented=sources,
                purpose="Credit scoring for financial inclusion",
                granted_at=datetime.now(timezone.utc) - timedelta(days=random.randint(1, 90)),
                expires_at=datetime.now(timezone.utc) + timedelta(days=365),
            )
            session.add(consent)
            consents[subject.id] = consent

        await session.flush()

        # Create data points
        now = datetime.now(timezone.utc)
        data_point_count = 0
        for subject in subjects:
            consent = consents[subject.id]
            for source_str in consent.data_sources_consented:
                source = SourceTypeEnum(source_str)
                num_records = random.randint(20, 100)
                for _ in range(num_records):
                    days_ago = random.randint(0, 90)
                    hour = random.randint(0, 23)
                    timestamp = now - timedelta(days=days_ago, hours=hour)

                    if source_str in ("utility",):
                        category = DataCategoryEnum.payment
                    elif source_str in ("ecommerce",):
                        category = DataCategoryEnum.purchase
                    elif source_str in ("behavioral",):
                        category = DataCategoryEnum.usage
                    elif source_str == "telecom":
                        category = random.choice([DataCategoryEnum.purchase, DataCategoryEnum.usage])
                    else:
                        category = random.choice([DataCategoryEnum.payment, DataCategoryEnum.transfer])

                    amount = None
                    currency = None
                    if category in (DataCategoryEnum.payment, DataCategoryEnum.transfer, DataCategoryEnum.purchase):
                        region_idx = REGIONS.index(subject.region) if subject.region in REGIONS else 0
                        amount = round(random.uniform(1, 500), 2)
                        currency = CURRENCIES[region_idx % len(CURRENCIES)]

                    dp = DataPoint(
                        id=uuid4(),
                        subject_id=subject.id,
                        source_type=source,
                        category=category,
                        amount=amount,
                        currency=currency,
                        metadata_=random_metadata(source_str),
                        timestamp=timestamp,
                        consent_id=consent.id,
                    )
                    session.add(dp)
                    data_point_count += 1

        await session.commit()

    print(f"Seeded successfully!")
    print(f"  Users: 3 (admin, lender, developer)")
    print(f"  Subjects: {len(subjects)}")
    print(f"  Consent records: {len(subjects)}")
    print(f"  Data points: {data_point_count}")
    print()
    print("Login credentials:")
    print("  Admin:     admin@trustscore.io / admin123456")
    print("  Lender:    lender@demo.com / lender123456")
    print("  Developer: dev@demo.com / dev123456")


if __name__ == "__main__":
    asyncio.run(seed())
