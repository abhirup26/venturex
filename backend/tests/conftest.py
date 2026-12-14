"""Shared pytest fixtures for the Part 3 API tests."""

import sqlite3
from typing import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app


@pytest.fixture(scope="session")
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def sqlite_db() -> Iterator[sqlite3.Connection]:
    connection = sqlite3.connect(str(settings.sqlite_file_path))
    connection.row_factory = sqlite3.Row
    yield connection
    connection.close()


def scalar(connection: sqlite3.Connection, sql: str, params: tuple = ()):
    return connection.execute(sql, params).fetchone()[0]


def sql_rows(connection: sqlite3.Connection, sql: str, params: tuple = ()):
    return connection.execute(sql, params).fetchall()


COMPLETED = "o.status = 'completed' AND o.is_return = 0"


@pytest.fixture(scope="session", autouse=True)
def clean_import_tables():
    """Remove imported market research and competitor records before the test session.

    This keeps the import tests deterministic across repeated runs. It also creates any
    table the app creates at startup, so the suite runs on a brand-new database file
    that only the seed script has written.
    """
    from app.database.sa_models import Base
    from app.database.session import engine

    Base.metadata.create_all(bind=engine)

    conn = sqlite3.connect(str(settings.sqlite_file_path))
    conn.execute("DELETE FROM market_research")
    conn.execute("DELETE FROM imported_competitor")
    conn.commit()
    conn.close()


@pytest.fixture()
def completed_filters():
    return {"status": "completed", "is_return": 0}
