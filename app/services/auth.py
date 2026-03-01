import secrets
import hashlib
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from jose import jwt, JWTError
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.user import User, UserRoleEnum
from app.models.api_key import APIKey

settings = get_settings()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(user_id: UUID, role: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {
        "sub": str(user_id),
        "role": role,
        "type": "access",
        "exp": expire,
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def create_refresh_token(user_id: UUID) -> str:
    expire = datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)
    payload = {
        "sub": str(user_id),
        "type": "refresh",
        "exp": expire,
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
    except JWTError:
        return {}


def generate_api_key() -> tuple[str, str]:
    """Returns (raw_key, hashed_key)."""
    raw_key = f"ts_{secrets.token_urlsafe(32)}"
    hashed_key = hashlib.sha256(raw_key.encode()).hexdigest()
    return raw_key, hashed_key


async def get_user_by_email(session: AsyncSession, email: str) -> User | None:
    result = await session.execute(select(User).where(User.email == email))
    return result.scalar_one_or_none()


async def get_user_by_id(session: AsyncSession, user_id: UUID) -> User | None:
    result = await session.execute(select(User).where(User.id == user_id))
    return result.scalar_one_or_none()


async def create_user(
    session: AsyncSession, email: str, password: str, full_name: str, role: str
) -> User:
    user = User(
        id=uuid4(),
        email=email,
        hashed_password=hash_password(password),
        full_name=full_name,
        role=UserRoleEnum(role),
        is_active=True,
    )
    session.add(user)
    await session.flush()
    return user


async def authenticate_user(session: AsyncSession, email: str, password: str) -> User | None:
    user = await get_user_by_email(session, email)
    if not user or not verify_password(password, user.hashed_password):
        return None
    if not user.is_active:
        return None
    return user


async def create_api_key_for_user(
    session: AsyncSession,
    user_id: UUID,
    name: str,
    scopes: list[str],
    rate_limit: int,
) -> tuple[APIKey, str]:
    raw_key, hashed_key = generate_api_key()
    api_key = APIKey(
        id=uuid4(),
        user_id=user_id,
        key_hash=hashed_key,
        name=name,
        scopes=scopes,
        rate_limit_per_minute=rate_limit,
        is_active=True,
    )
    session.add(api_key)
    await session.flush()
    return api_key, raw_key


async def validate_api_key(session: AsyncSession, raw_key: str) -> APIKey | None:
    hashed = hashlib.sha256(raw_key.encode()).hexdigest()
    result = await session.execute(
        select(APIKey).where(APIKey.key_hash == hashed, APIKey.is_active == True)
    )
    api_key = result.scalar_one_or_none()
    if api_key and api_key.expires_at and api_key.expires_at < datetime.now(timezone.utc):
        return None
    if api_key:
        api_key.last_used_at = datetime.now(timezone.utc)
        await session.flush()
    return api_key
