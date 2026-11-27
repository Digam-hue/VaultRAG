
import pytest

from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.database import Base
from app.db.models import User
from app.security.password import hash_password


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )

    Base.metadata.create_all(engine)

    with Session(engine) as session:
        yield session

    engine.dispose()


def test_user_can_be_saved(db_session):
    user = User(
        username="hr_user",
        email="hr@example.com",
        hashed_password=hash_password("test-password"),
        role="hr",
    )

    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    assert user.id is not None
    assert user.username == "hr_user"
    assert user.role == "hr"
    assert user.is_active is True


def test_username_must_be_unique(db_session):
    first_user = User(
        username="same_user",
        hashed_password=hash_password("password-one"),
        role="public",
    )

    second_user = User(
        username="same_user",
        hashed_password=hash_password("password-two"),
        role="hr",
    )

    db_session.add(first_user)
    db_session.commit()

    db_session.add(second_user)

    with pytest.raises(IntegrityError):
        db_session.commit()

    db_session.rollback()


def test_invalid_role_is_rejected(db_session):
    user = User(
        username="invalid_role_user",
        hashed_password=hash_password("test-password"),
        role="superuser",
    )

    db_session.add(user)

    with pytest.raises(IntegrityError):
        db_session.commit()

    db_session.rollback()
