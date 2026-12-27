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
TEST_ADMIN_PASSWORD = "test-admin-pass-123"

for source in SOURCE_DB.parent.glob(SOURCE_DB.name + "*"):
    shutil.copy2(source, _TEMP_DIR / source.name)

# Generated report files go to the temp folder too, not to backend/reports/.
TEST_REPORTS_DIR = _TEMP_DIR / "reports"

# Must be set before app.core.config (and therefore app.main) is imported.
os.environ["VENTUREX_DATABASE_URL"] = f"sqlite:///{TEST_DB}"
os.environ["VENTUREX_ENFORCE_AUTH"] = "false"
os.environ["VENTUREX_REPORTS_DIR"] = str(TEST_REPORTS_DIR)
os.environ["VENTUREX_COOKIE_SECRET"] = "venturex-test-cookie-secret"
os.environ["VENTUREX_BOOTSTRAP_ADMIN_USERNAME"] = "admin"
os.environ["VENTUREX_BOOTSTRAP_ADMIN_PASSWORD"] = TEST_ADMIN_PASSWORD
os.environ["VENTUREX_RATE_LIMIT_MAX_REQUESTS"] = "100000"
os.environ["VENTUREX_AUTH_RATE_LIMIT_MAX_REQUESTS"] = "100000"
os.environ["VENTUREX_SENSITIVE_RATE_LIMIT_MAX_REQUESTS"] = "100000"

from fastapi.testclient import TestClient  # noqa: E402  - after the env var above

from app.core.config import settings  # noqa: E402
from app.main import app  # noqa: E402


def _session_headers(client: TestClient, username: str, password: str) -> dict:
    """Log in and return headers that carry the session and CSRF tokens."""
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    session = response.cookies.get(settings.cookie_name)
    csrf = response.cookies.get(settings.csrf_cookie_name)
    assert session and csrf, response.headers.get("set-cookie")
    return {
        "Cookie": f"{settings.cookie_name}={session}; {settings.csrf_cookie_name}={csrf}",
        "X-CSRF-Token": csrf,
    }


def login_session(client: TestClient, username: str, password: str = "password123") -> dict:
    """Log in and return cookie + CSRF headers for one account.

    The client cookie jar is cleared afterwards so tests can switch accounts
    instead of accidentally reusing the previous session.
    """
    headers = _session_headers(client, username, password)
    client.cookies.clear()
    return headers


@pytest.fixture(scope="session", autouse=True)
def _temporary_database() -> Iterator[Path]:
    """Fail loudly if the suite is not using the temporary copy, then clean up."""
    active = Path(settings.sqlite_file_path).resolve()
    assert active == TEST_DB.resolve(), (
        f"tests are pointed at {active}, not the temporary copy {TEST_DB.resolve()}"
    )

    from app.services import reports_service

    reports_dir = Path(reports_service.REPORTS_DIR).resolve()
    assert reports_dir == TEST_REPORTS_DIR.resolve(), (
        f"reports go to {reports_dir}, not the temporary folder {TEST_REPORTS_DIR.resolve()}"
    )
    yield TEST_DB
    shutil.rmtree(_TEMP_DIR, ignore_errors=True)


@pytest.fixture(scope="session")
def _ensure_test_admin() -> None:
    """Make sure the copied database has the known test super admin account."""
    from sqlalchemy.orm import Session

    from app.database.sa_models import User
    from app.database.session import engine
    from app.services.auth_service import hash_password

    password_hash, salt = hash_password(TEST_ADMIN_PASSWORD)
    with Session(engine) as db:
        user = db.query(User).filter(User.username == "admin").one_or_none()
        if user is None:
            user = User(
                username="admin",
                email="admin@venturex.local",
                password_hash=password_hash,
                password_salt=salt,
                role="super_admin",
                is_active=1,
                created_at="2026-01-01T00:00:00+00:00",
            )
            db.add(user)
        else:
            user.password_hash = password_hash
            user.password_salt = salt
            user.role = "super_admin"
            user.is_active = 1
        db.commit()


@pytest.fixture(scope="session")
def client(_ensure_test_admin) -> Iterator[TestClient]:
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
