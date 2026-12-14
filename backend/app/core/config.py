"""
Environment-driven configuration.

Every value can be overridden with a ``VENTUREX_``-prefixed environment
variable (or a ``.env`` file in ``backend/``), for example::

    VENTUREX_DATABASE_URL=sqlite:////absolute/path/venturex.db
    VENTUREX_REPORTS_DIR=/absolute/path/reports
    VENTUREX_CORS_ORIGINS=http://localhost:5173,http://localhost:4173
"""

from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = BACKEND_ROOT / "data" / "venturex.db"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="VENTUREX_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # SQLAlchemy URL. Defaults to the Part 2 database file.
    database_url: str = "sqlite:///" + str(DEFAULT_DB_PATH)
    # Folder for generated report files. The test suite points this at a temp folder.
    reports_dir: str = str(BACKEND_ROOT / "reports")
    db_echo: bool = False
    sqlite_timeout_seconds: int = 15

    cors_origins: str = "http://localhost:5173,http://localhost:4173"
    api_prefix: str = "/api"

    default_page_size: int = 50
    max_page_size: int = 200

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def sqlite_file_path(self) -> Path:
        """Filesystem path for a ``sqlite:///`` URL (used for existence checks)."""
        prefix = "sqlite:///"
        if self.database_url.startswith(prefix):
            return Path(self.database_url[len(prefix):]).expanduser()
        return DEFAULT_DB_PATH


settings = Settings()
