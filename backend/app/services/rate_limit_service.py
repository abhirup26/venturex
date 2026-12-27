"""Persistent, shared rate limiting.

Requests are recorded in the ``rate_limit_event`` table so limits hold across
multiple workers and across restarts. Each check is one short transaction.
"""

from __future__ import annotations

import logging
import time
from typing import Tuple

from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError

from app.database.session import security_engine
from app.database.sa_models import RateLimitEvent

logger = logging.getLogger(__name__)

# Global cleanup runs roughly once per this many checks.
_CLEANUP_EVERY = 200
_checks = 0
_MAX_RETENTION_SECONDS = 3600


def _cleanup_old(cutoff: float) -> None:
    try:
        with security_engine.begin() as conn:
            conn.execute(delete(RateLimitEvent).where(RateLimitEvent.created_at < cutoff))
    except SQLAlchemyError:
        logger.exception("Rate limit cleanup failed")


def check_rate_limit(bucket_key: str, limit: int, window_seconds: int) -> Tuple[bool, int]:
    """Record one request and return ``(allowed, retry_after_seconds)``.

    When the limit is reached the request is not recorded and the caller gets
    the number of seconds until the oldest event in the window expires.
    """
    global _checks
    now = time.time()
    cutoff = now - window_seconds
    try:
        with security_engine.begin() as conn:
            conn.execute(
                delete(RateLimitEvent).where(
                    RateLimitEvent.bucket_key == bucket_key,
                    RateLimitEvent.created_at < cutoff,
                )
            )
            count = conn.execute(
                select(func.count(RateLimitEvent.id)).where(
                    RateLimitEvent.bucket_key == bucket_key,
                    RateLimitEvent.created_at >= cutoff,
                )
            ).scalar_one()
            if int(count or 0) >= limit:
                oldest = conn.execute(
                    select(func.min(RateLimitEvent.created_at)).where(
                        RateLimitEvent.bucket_key == bucket_key,
                        RateLimitEvent.created_at >= cutoff,
                    )
                ).scalar_one()
                retry_after = 1
                if oldest is not None:
                    retry_after = max(1, int(float(oldest) + window_seconds - now) + 1)
                return False, retry_after
            conn.execute(
                RateLimitEvent.__table__.insert().values(
                    bucket_key=bucket_key,
                    created_at=now,
                )
            )
        _checks += 1
        if _checks % _CLEANUP_EVERY == 0:
            _cleanup_old(now - _MAX_RETENTION_SECONDS)
        return True, 0
    except SQLAlchemyError:
        # If the database cannot record events, log the failure and let the
        # request through instead of locking every user out. Health endpoints
        # already report the database outage.
        logger.exception("Rate limit check failed for %s", bucket_key)
        return True, 0
