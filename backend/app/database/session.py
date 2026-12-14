"""
SQLAlchemy engine and request-scoped sessions.

The engine points at the Part 2 SQLite file defined in ``app.core.config``.
The database is opened read-mostly; no schema is created or modified here.
"""

from typing import Iterator, Optional

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.errors import DatabaseUnavailableError


def _connect_args() -> dict:
    if settings.database_url.startswith("sqlite"):
        return {
            "check_same_thread": False,
            "timeout": settings.sqlite_timeout_seconds,
        }
    return {}


engine: Engine = create_engine(
    settings.database_url,
    echo=settings.db_echo,
    future=True,
    pool_pre_ping=True,
    connect_args=_connect_args(),
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    future=True,
)


def database_file_exists() -> bool:
    """True when the configured SQLite file is present.

    SQLite silently creates an empty database when a file is missing, so we
    check explicitly instead of letting analytics queries run against nothing.
    """
    if not settings.database_url.startswith("sqlite"):
        return True
    return settings.sqlite_file_path.exists()


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request, always closed."""
    if not database_file_exists():
        raise DatabaseUnavailableError(
            "Database file not found at "
            f"{settings.sqlite_file_path}. Run the Part 2 seed "
            "(`python3 -m app.database.init_db init`) first."
        )
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def check_database() -> Optional[str]:
    """Return ``None`` when the database answers, otherwise an error message."""
    if not database_file_exists():
        return f"Database file not found: {settings.sqlite_file_path}"
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return None
    except SQLAlchemyError as exc:  # pragma: no cover - depends on local state
        return f"Database connection failed: {exc.__class__.__name__}"
