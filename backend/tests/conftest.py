"""Shared pytest fixtures for the Part 3 API tests.

The suite never touches the development database. Before the app or its settings
are imported, this file copies ``backend/data/venturex.db`` (and any SQLite
journal files) into a temporary folder and points ``VENTUREX_DATABASE_URL`` at
the copy. Tests can then write freely; the copy is deleted when the session ends.
"""

import os
import shutil
import sqlite3
import tempfile
from pathlib import Path
from typing import Iterator

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
SOURCE_DB = BACKEND_ROOT / "data" / "venturex.db"

if not SOURCE_DB.exists():
    raise RuntimeError(
        f"Test database not found at {SOURCE_DB}. "
        "Run `python -m app.database.init_db init` in backend/ first."
    )

# One temp folder per test session; removed by _temporary_database at the end.
_TEMP_DIR = Path(tempfile.mkdtemp(prefix="venturex-tests-"))
TEST_DB = _TEMP_DIR / SOURCE_DB.name

for source in SOURCE_DB.parent.glob(SOURCE_DB.name + "*"):
    shutil.copy2(source, _TEMP_DIR / source.name)

# Generated report files go to the temp folder too, not to backend/reports/.
TEST_REPORTS_DIR = _TEMP_DIR / "reports"

# Must be set before app.core.config (and therefore app.main) is imported.
os.environ["VENTUREX_DATABASE_URL"] = f"sqlite:///{TEST_DB}"
os.environ["VENTUREX_REPORTS_DIR"] = str(TEST_REPORTS_DIR)

from fastapi.testclient import TestClient  # noqa: E402  - after the env var above

from app.core.config import settings  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _temporary_database() -> Iterator[Path]:
    """Fail loudly if the suite is not using the temporary copy, then clean up."""
    active = Path(settings.sqlite_file_path).resolve()
    assert active == TEST_DB.resolve(), (
        f"tests are pointed at {active}, not the temporary copy {TEST_DB.resolve()}"
    )
    assert active != (BACKEND_ROOT / "data" / "venturex.db").resolve()

    from app.services import reports_service

    reports_dir = Path(reports_service.REPORTS_DIR).resolve()
    assert reports_dir == TEST_REPORTS_DIR.resolve(), (
        f"reports go to {reports_dir}, not the temporary folder {TEST_REPORTS_DIR.resolve()}"
    )
    yield TEST_DB
    shutil.rmtree(_TEMP_DIR, ignore_errors=True)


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
