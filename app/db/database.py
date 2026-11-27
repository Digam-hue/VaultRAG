import os
from pathlib import Path
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


DATABASE_URL = os.getenv(
    "USER_DATABASE_URL",
    "sqlite:///./data/vaultrag_users.db",
)

# Create the parent directory for a local SQLite database.
database_url = make_url(DATABASE_URL)

if database_url.drivername.startswith("sqlite"):
    if database_url.database not in (None, "", ":memory:"):
        Path(database_url.database).parent.mkdir(
            parents=True,
            exist_ok=True,
        )

# SQLite needs this option for FastAPI's request-based usage.
connect_args = (
    {"check_same_thread": False}
    if database_url.drivername.startswith("sqlite")
    else {}
)

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,
)


SessionLocal = sessionmaker(
    bind=engine,
    class_=Session,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def get_db() -> Generator[Session, None, None]:
    """Provide one database session per request."""
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()
