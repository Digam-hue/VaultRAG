
import pytest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.database import Base
from app.db.models import User
from app.schemas.user import UserCreate
from app.services.user_service import UserService


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(engine)

    TestingSession = sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )

    session = TestingSession()

    yield session

    session.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_create_public_user(db_session):
    service = UserService(db_session)

    user = service.create_user(
        UserCreate(
            username="digambar",
            password="strongpassword123",
        )
    )

    assert user.id is not None
    assert user.username == "digambar"
    assert user.role == "public"
    assert user.is_active is True
    assert user.hashed_password != "strongpassword123"


def test_get_user_by_username(db_session):
    service = UserService(db_session)

    service.create_user(
        UserCreate(
            username="testuser",
            password="strongpassword123",
        )
    )

    user = service.get_by_username("testuser")

    assert user is not None
    assert user.username == "testuser"


def test_authenticate_correct_password(db_session):
    service = UserService(db_session)

    service.create_user(
        UserCreate(
            username="loginuser",
            password="strongpassword123",
        )
    )

    user = service.authenticate(
        "loginuser",
        "strongpassword123",
    )

    assert user is not None


def test_authenticate_wrong_password(db_session):
    service = UserService(db_session)

    service.create_user(
        UserCreate(
            username="loginuser",
            password="strongpassword123",
        )
    )

    user = service.authenticate(
        "loginuser",
        "wrongpassword",
    )

    assert user is None


def test_authenticate_unknown_user(db_session):
    service = UserService(db_session)

    user = service.authenticate(
        "unknown",
        "somepassword",
    )

    assert user is None


def test_inactive_user_cannot_authenticate(db_session):
    service = UserService(db_session)

    user = service.create_user(
        UserCreate(
            username="inactiveuser",
            password="strongpassword123",
        )
    )

    user.is_active = False
    db_session.commit()

    result = service.authenticate(
        "inactiveuser",
        "strongpassword123",
    )

    assert result is None
