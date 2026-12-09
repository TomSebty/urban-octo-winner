"""Tests for JWT access-token helpers."""

from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.core.security import (
    JWT_ALGORITHM,
    InvalidTokenError,
    TokenExpiredError,
    create_access_token,
    decode_access_token,
)

SECRET = "test-secret-that-is-at-least-32-bytes-long"


@pytest.fixture(autouse=True)
def jwt_secret(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", SECRET)
    monkeypatch.delenv("JWT_EXPIRE_MINUTES", raising=False)


def test_roundtrip_returns_claims():
    claims = decode_access_token(create_access_token(7, "owner"))
    assert claims["sub"] == "7"
    assert claims["role"] == "owner"
    assert "brand_id" not in claims


def test_brand_id_is_included_when_given():
    claims = decode_access_token(create_access_token(7, "creator", brand_id=3))
    assert claims["brand_id"] == 3


def test_expiry_uses_configured_minutes(monkeypatch):
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", "5")
    claims = decode_access_token(create_access_token(7, "owner"))
    assert claims["exp"] - claims["iat"] == 5 * 60


def test_expired_token_raises_token_expired():
    past = datetime.now(timezone.utc) - timedelta(minutes=1)
    token = jwt.encode({"sub": "7", "exp": past}, SECRET, algorithm=JWT_ALGORITHM)
    with pytest.raises(TokenExpiredError):
        decode_access_token(token)


def test_tampered_token_is_invalid():
    token = create_access_token(7, "creator")
    header, payload, signature = token.split(".")
    tampered = f"{header}.{payload}.{signature[::-1]}"
    with pytest.raises(InvalidTokenError):
        decode_access_token(tampered)


def test_token_signed_with_other_secret_is_invalid():
    future = datetime.now(timezone.utc) + timedelta(minutes=5)
    token = jwt.encode(
        {"sub": "7", "exp": future},
        "a-different-secret-also-32-bytes-long!!",
        algorithm=JWT_ALGORITHM,
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(token)


def test_token_without_exp_is_invalid():
    token = jwt.encode({"sub": "7"}, SECRET, algorithm=JWT_ALGORITHM)
    with pytest.raises(InvalidTokenError):
        decode_access_token(token)


def test_garbage_is_invalid():
    with pytest.raises(InvalidTokenError):
        decode_access_token("not-a-token")


def test_missing_secret_raises(monkeypatch):
    monkeypatch.delenv("JWT_SECRET")
    with pytest.raises(RuntimeError):
        create_access_token(7, "owner")
