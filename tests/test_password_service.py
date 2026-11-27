
import pytest

from app.security.password import (
    hash_password,
    verify_password,
)


def test_password_is_hashed():
    password = "vault-rag-test-password"

    hashed = hash_password(password)

    assert hashed != password
    assert verify_password(password, hashed)


def test_wrong_password_fails():
    hashed = hash_password("correct-password")

    assert not verify_password(
        "wrong-password",
        hashed,
    )


def test_same_password_produces_different_hashes():
    password = "same-password"

    hash_one = hash_password(password)
    hash_two = hash_password(password)

    assert hash_one != hash_two
    assert verify_password(password, hash_one)
    assert verify_password(password, hash_two)


def test_empty_password_rejected():
    with pytest.raises(ValueError):
        hash_password("")
