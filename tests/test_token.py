from app.security import token

def test_create_and_decode_token(monkeypatch):
    monkeypatch.setattr(
        token,
        "JWT_SECRET_KEY",
        "test-secret-key-for-unit-tests",
    )

    encoded = token.create_access_token(user_id=123)
    decoded = token.decode_access_token(encoded)

    assert decoded is not None
    assert decoded["sub"] == "123"
    assert "exp" in decoded
    assert "iat" in decoded


def test_invalid_token_returns_none(monkeypatch):
    monkeypatch.setattr(
        token,
        "JWT_SECRET_KEY",
        "test-secret-key-for-unit-tests",
    )

    decoded = token.decode_access_token("invalid.token.value")

    assert decoded is None


def test_token_signed_with_wrong_secret_is_rejected(monkeypatch):
    monkeypatch.setattr(
        token,
        "JWT_SECRET_KEY",
        "correct-secret",
    )

    encoded = token.create_access_token(user_id=123)

    monkeypatch.setattr(
        token,
        "JWT_SECRET_KEY",
        "wrong-secret",
    )

    decoded = token.decode_access_token(encoded)

    assert decoded is None
