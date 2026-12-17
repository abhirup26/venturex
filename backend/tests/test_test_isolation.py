"""Guard rails for the test suite's own isolation.

A test run must never read or write the development database or the project's
report folder. If someone drops the environment overrides in ``conftest.py``,
these tests fail instead of quietly changing real data.
"""

from pathlib import Path

from app.core.config import BACKEND_ROOT, settings
from app.database import DB_DIR, DB_PATH
from app.services import reports_service

DEV_DB = (BACKEND_ROOT / "data" / "venturex.db").resolve()
DEV_DB_DIR = (BACKEND_ROOT / "data").resolve()
DEV_REPORTS = (BACKEND_ROOT / "reports").resolve()


def test_database_points_outside_the_project():
    for path in (settings.sqlite_file_path, DB_PATH):
        resolved = Path(path).resolve()
        assert resolved != DEV_DB, f"tests use the development database {resolved}"
        assert resolved != DEV_DB_DIR, f"tests use the development data folder {resolved}"


def test_reports_point_outside_the_project():
    resolved = Path(reports_service.REPORTS_DIR).resolve()
    assert resolved != DEV_REPORTS, f"tests write reports into {resolved}"
