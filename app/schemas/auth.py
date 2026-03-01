from pydantic import BaseModel, EmailStr, Field
from uuid import UUID
from datetime import datetime
from enum import Enum


class UserRole(str, Enum):
    admin = "admin"
    lender = "lender"
    developer = "developer"
    auditor = "auditor"


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=255)
    role: UserRole = UserRole.developer


class UserResponse(BaseModel):
    id: UUID
    email: str
    full_name: str
    role: UserRole
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class TokenRefresh(BaseModel):
    refresh_token: str


class APIKeyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    scopes: list[str] = Field(default=["scores:read"])
    rate_limit_per_minute: int = Field(default=60, ge=1, le=10000)


class APIKeyResponse(BaseModel):
    id: UUID
    name: str
    key: str  # Only returned on creation
    scopes: list[str]
    rate_limit_per_minute: int
    created_at: datetime

    model_config = {"from_attributes": True}
