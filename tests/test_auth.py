"""Tests for authentication utilities."""
from app.services.auth import (
    hash_password, verify_password,
    create_access_token, create_refresh_token, decode_token,
    generate_api_key,
)
from uuid import uuid4


def test_password_hashing():
    password = "test_password_123"
    hashed = hash_password(password)
    assert hashed != password
    assert verify_password(password, hashed)
    assert not verify_password("wrong_password", hashed)


def test_access_token_creation_and_decode():
    user_id = uuid4()
    token = create_access_token(user_id, "admin")
    payload = decode_token(token)
    assert payload["sub"] == str(user_id)
    assert payload["role"] == "admin"
    assert payload["type"] == "access"


def test_refresh_token_creation_and_decode():
    user_id = uuid4()
    token = create_refresh_token(user_id)
    payload = decode_token(token)
    assert payload["sub"] == str(user_id)
    assert payload["type"] == "refresh"


def test_invalid_token_decode():
    payload = decode_token("invalid.token.here")
    assert payload == {}


def test_api_key_generation():
    raw, hashed = generate_api_key()
    assert raw.startswith("ts_")
    assert len(hashed) == 64  # SHA-256 hex
    assert raw != hashed
