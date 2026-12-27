"""Application maintenance mode used during database restore.

While a restore runs, no other request may read or write the database. New
requests receive ``503 maintenance_mode``. Requests that were already running
are counted and allowed to finish before the restore starts (drain). The
restore request itself is one of the counted requests, so the drain waits
until only that request is active.

Shared coordination
-------------------
The maintenance state is written to ``<reports_dir>/runtime/maintenance.json``
and guarded by an OS file lock (``flock``). All backend workers and any
instances that share the reports volume see the same state, so a restore in
one process blocks requests handled by another process. The lock is released
automatically when the process exits, and the state carries an expiry time so
a crashed process cannot block the API forever. The state directory defaults
to ``<reports_dir>/runtime`` and can be given explicitly for tests.
"""

from __future__ import annotations

import fcntl
import json
import logging
import os
import secrets
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, Optional

from app.core.config import settings
from app.core.errors import AppError

logger = logging.getLogger(__name__)

# How long a restore waits for in-flight requests to finish.
DRAIN_TIMEOUT_SECONDS = 15.0
STATE_FILE_NAME = "maintenance.json"
LOCK_FILE_NAME = "maintenance.lock"


class MaintenanceMode:
    def __init__(self, state_dir: str | Path | None = None) -> None:
        self._condition = threading.Condition()
        self._active_requests = 0
        self._active = False
        self._reason: Optional[str] = None
        self._started_at: Optional[str] = None
        self._started_monotonic: Optional[float] = None
        self._state_dir = Path(state_dir) if state_dir is not None else None
        self._owner_token: Optional[str] = None

    # ----------------------------------------------------------- shared state
    def _runtime_dir(self, create: bool = False) -> Path:
        base = (
            self._state_dir
            if self._state_dir is not None
            else Path(settings.reports_dir) / "runtime"
        )
        if create:
            base.mkdir(parents=True, exist_ok=True)
        return base

    def _state_path(self) -> Path:
        return self._runtime_dir() / STATE_FILE_NAME

    def _lock_path(self) -> Path:
        return self._runtime_dir(create=True) / LOCK_FILE_NAME

    def _read_shared_state(self) -> Optional[Dict[str, Any]]:
        """Return the active shared state, or None when absent or expired."""
        path = self._state_path()
        try:
            raw = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        except Exception:
            return None
        try:
            data = json.loads(raw)
        except Exception:
            return None
        if not isinstance(data, dict) or not data.get("active"):
            return None
        try:
            expires = float(data.get("expires_at", 0))
        except (TypeError, ValueError):
            expires = 0
        if expires and time.time() > expires:
            # Stale state from a crashed owner: the lock is gone, so ignore
            # and remove the state file.
            try:
                path.unlink(missing_ok=True)
            except Exception:
                pass
            return None
        return data

    def _write_shared_state(self, payload: Dict[str, Any]) -> None:
        directory = self._runtime_dir(create=True)
        target = directory / STATE_FILE_NAME
        temporary = directory / f".{STATE_FILE_NAME}.{os.getpid()}.{secrets.token_hex(4)}.tmp"
        temporary.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        os.replace(temporary, target)

    def _remove_shared_state(self, token: Optional[str]) -> None:
        path = self._state_path()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return
        if token and data.get("token") not in (None, token):
            return
        try:
            path.unlink(missing_ok=True)
        except Exception:
            pass

    @property
    def shared_active(self) -> bool:
        return self._read_shared_state() is not None

    def request_started(self) -> bool:
        """Register a request. Returns False while maintenance is active."""
        with self._condition:
            if self._active:
                return False
            if self._read_shared_state() is not None:
                return False
            self._active_requests += 1
            return True

    def request_finished(self) -> None:
        with self._condition:
            self._active_requests = max(0, self._active_requests - 1)
            self._condition.notify_all()

    @property
    def active(self) -> bool:
        with self._condition:
            if self._active:
                return True
        return self._read_shared_state() is not None

    def _clear_locked(self) -> None:
        self._active = False
        self._reason = None
        self._started_at = None
        self._started_monotonic = None
        self._owner_token = None

    @contextmanager
    def enter(
        self,
        reason: str,
        drain_timeout: float = DRAIN_TIMEOUT_SECONDS,
    ) -> Iterator[None]:
        """Switch to maintenance, drain other requests, and hold the mode."""
        deadline = time.monotonic() + drain_timeout
        lock_handle = open(self._lock_path(), "a+")
        try:
            try:
                fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise AppError(
                    "Another maintenance or restore operation is already running.",
                    code="maintenance_busy",
                    status_code=503,
                ) from exc

            token = secrets.token_hex(12)
            with self._condition:
                if self._active:
                    raise AppError(
                        "Another maintenance operation is already running.",
                        code="maintenance_busy",
                        status_code=503,
                    )
                now = time.time()
                self._active = True
                self._reason = reason
                self._started_at = datetime.now(timezone.utc).isoformat()
                self._started_monotonic = time.monotonic()
                self._owner_token = token
                self._write_shared_state(
                    {
                        "active": True,
                        "reason": reason,
                        "started_at": self._started_at,
                        "expires_at": now + max(1, settings.maintenance_lock_timeout_seconds),
                        "owner_pid": os.getpid(),
                        "token": token,
                    }
                )
                try:
                    # The restore request itself is counted as one request.
                    while self._active_requests > 1:
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            self._clear_locked()
                            self._condition.notify_all()
                            raise AppError(
                                "The API is busy with other requests. Try the restore again in a moment.",
                                code="database_busy",
                                status_code=503,
                            )
                        self._condition.wait(timeout=min(remaining, 0.25))
                    logger.info(
                        "maintenance_started",
                        extra={
                            "event": "maintenance_started",
                            "reason": reason,
                            "active_requests": self._active_requests,
                        },
                    )
                except BaseException:
                    self._remove_shared_state(token)
                    raise
            try:
                yield
            finally:
                with self._condition:
                    self._clear_locked()
                    self._condition.notify_all()
                self._remove_shared_state(token)
                logger.info(
                    "maintenance_finished",
                    extra={"event": "maintenance_finished", "reason": reason},
                )
        finally:
            try:
                fcntl.flock(lock_handle.fileno(), fcntl.LOCK_UN)
            except Exception:
                pass
            lock_handle.close()

    def snapshot(self) -> Dict[str, Any]:
        with self._condition:
            info: Dict[str, Any] = {
                "active": self._active,
                "reason": self._reason,
                "started_at": self._started_at,
                "active_requests": self._active_requests,
            }
            if self._active and self._started_monotonic is not None:
                info["duration_seconds"] = round(
                    time.monotonic() - self._started_monotonic, 2
                )
                info["shared"] = True
                info["owner_pid"] = os.getpid()
                return info
        shared = self._read_shared_state()
        if shared is not None:
            started_raw = shared.get("started_at")
            duration = None
            if started_raw:
                try:
                    started = datetime.fromisoformat(str(started_raw))
                    if started.tzinfo is None:
                        started = started.replace(tzinfo=timezone.utc)
                    duration = round(
                        (datetime.now(timezone.utc) - started).total_seconds(), 2
                    )
                except ValueError:
                    duration = None
            return {
                "active": True,
                "reason": shared.get("reason"),
                "started_at": started_raw,
                "active_requests": None,
                "duration_seconds": duration,
                "shared": True,
                "owner_pid": shared.get("owner_pid"),
                "expires_at": shared.get("expires_at"),
                "remote": True,
            }
        info["shared"] = True
        return info


maintenance = MaintenanceMode()
