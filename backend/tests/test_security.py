"""Tests for password hashing helpers."""

import pytest

from app.core.security import (
    MAX_PASSWORD_BYTES,
    PasswordTooLongError,
    hash_password,
    verify_password,
)


def test_hash_differs_from_password():
    password = "correct horse battery staple"
    assert hash_password(password) != password


def test_verify_roundtrip():
    hashed = hash_password("s3cret!")
    assert verify_password("s3cret!", hashed) is True


def test_verify_rejects_wrong_password():
    hashed = hash_password("s3cret!")
    assert verify_password("wrong", hashed) is False


def test_same_password_gives_different_hashes():
    # A random salt makes every hash unique.
    assert hash_password("same") != hash_password("same")


def test_hebrew_password_roundtrip():
    hashed = hash_password("סיסמה123")
    assert verify_password("סיסמה123", hashed) is True


def test_password_at_byte_limit_is_accepted():
    password = "a" * MAX_PASSWORD_BYTES
    assert verify_password(password, hash_password(password)) is True


def test_password_over_byte_limit_is_rejected():
    with pytest.raises(PasswordTooLongError):
        hash_password("a" * (MAX_PASSWORD_BYTES + 1))


def test_hebrew_password_over_byte_limit_is_rejected():
    # 37 Hebrew letters = 74 bytes in UTF-8, over the limit.
    with pytest.raises(PasswordTooLongError):
        hash_password("א" * 37)


def test_error_message_does_not_contain_password():
    password = "x" * 100
    with pytest.raises(PasswordTooLongError) as exc_info:
        hash_password(password)
    assert password not in str(exc_info.value)


def test_verify_returns_false_for_malformed_hash():
    assert verify_password("anything", "not-a-real-hash") is False
