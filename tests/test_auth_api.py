
import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.database import Base, get_db
from app.db import models
from app.db.models import User
from app.main import app
from app.security.password import hash_password
from app.security import token


@pytest.fixture
def db_session():
    """
    Create an isolated in-memory database
    for each test.
    """

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(bind=engine)

    with Session(engine) as session:
        yield session

    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture
def client(db_session, monkeypatch):
    """
    Override FastAPI's database dependency
    and use a test JWT secret.
    """

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    monkeypatch.setattr(
        token,
        "JWT_SECRET_KEY",
        "test-secret-key-for-auth-api-tests",
    )

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


def register_payload(username="vault_test"):
    return {
        "username": username,
        "email": f"{username}@example.com",
        "password": "VaultRagTest123",
    }


def test_register_user_success(client):
    response = client.post(
        "/auth/register",
        json=register_payload(),
    )

    assert response.status_code == 201

    data = response.json()

    assert data["username"] == "vault_test"
    assert data["role"] == "public"
    assert data["is_active"] is True

    # Password and hash must never be returned.
    assert "password" not in data
    assert "hashed_password" not in data


def test_register_duplicate_username(client):
    client.post(
        "/auth/register",
        json=register_payload(),
    )

    response = client.post(
        "/auth/register",
        json=register_payload(),
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Username already exists"
    )


def test_register_invalid_password(client):
    payload = register_payload()
    payload["password"] = "short"

    response = client.post(
        "/auth/register",
        json=payload,
    )

    assert response.status_code == 422


def test_login_success(client):
    client.post(
        "/auth/register",
        json=register_payload(),
    )

    response = client.post(
        "/auth/login",
        data={
            "username": "vault_test",
            "password": "VaultRagTest123",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert "access_token" in data
    assert data["token_type"] == "bearer"


def test_login_wrong_password(client):
    client.post(
        "/auth/register",
        json=register_payload(),
    )

    response = client.post(
        "/auth/login",
        data={
            "username": "vault_test",
            "password": "wrong-password",
        },
    )

    assert response.status_code == 401


def test_login_unknown_username(client):
    response = client.post(
        "/auth/login",
        data={
            "username": "unknown_user",
            "password": "some-password",
        },
    )

    assert response.status_code == 401


def test_me_without_token(client):
    response = client.get("/auth/me")

    assert response.status_code == 401


def test_me_with_valid_token(client):
    client.post(
        "/auth/register",
        json=register_payload(),
    )

    login_response = client.post(
        "/auth/login",
        data={
            "username": "vault_test",
            "password": "VaultRagTest123",
        },
    )

    token_value = login_response.json()["access_token"]

    response = client.get(
        "/auth/me",
        headers={
            "Authorization": f"Bearer {token_value}"
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["username"] == "vault_test"
    assert data["role"] == "public"


def test_me_with_invalid_token(client):
    response = client.get(
        "/auth/me",
        headers={
            "Authorization": "Bearer invalid.token.value"
        },
    )

    assert response.status_code == 401


def test_me_with_inactive_user(client, db_session):
    user = User(
        username="inactive_user",
        email="inactive@example.com",
        hashed_password=hash_password(
            "VaultRagTest123"
        ),
        role="public",
        is_active=False,
    )

    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    access_token = token.create_access_token(
        user_id=user.id
    )

    response = client.get(
        "/auth/me",
        headers={
            "Authorization": f"Bearer {access_token}"
        },
    )

    assert response.status_code == 401
