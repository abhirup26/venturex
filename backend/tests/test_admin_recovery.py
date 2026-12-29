"""Tests for one-time administrator password recovery from a stored hash."""

from __future__ import annotations

import pytest
from sqlalchemy.orm import Session

from app.database.sa_models import User, UserSession
from app.database.session import engine
from app.services.auth_service import (
    PBKDF2_ITERATIONS,
    create_session,
    hash_password,
    recover_admin_password,
    verify_password,
)


def _delete_user(db: Session, username: str) -> None:
    user = db.query(User).filter(User.username == username).one_or_none()
    if user is not None:
        db.query(UserSession).filter(UserSession.user_id == user.id).delete()
        db.delete(user)
        db.commit()


def test_recovery_resets_existing_user_password_and_keeps_role():
    username = "recovery_existing_test"
    old_password = "old-password-123"
    new_password = "New-Recovery-Pass-456"
    with Session(engine) as db:
        _delete_user(db, username)
        old_hash, old_salt = hash_password(old_password)
        user = User(
            username=username,
            email=f"{username}@venturex.local",
            password_hash=old_hash,
            password_salt=old_salt,
            role="business_manager",
            is_active=1,
            created_at="2026-01-01T00:00:00+00:00",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        user_id = user.id
        session_token = create_session(db, user)
        new_hash, new_salt = hash_password(new_password)

        result = recover_admin_password(db, username, new_hash, new_salt)
        assert result == "updated"

        db.refresh(user)
        assert user.id == user_id
        assert user.role == "business_manager"
        assert verify_password(new_password, user.password_hash, user.password_salt)
        assert not verify_password(old_password, user.password_hash, user.password_salt)
        # Old sessions are revoked by a password reset.
        from app.services.auth_service import get_user_for_token

        assert get_user_for_token(db, session_token) is None

        # Applying the same hash again changes nothing.
        assert recover_admin_password(db, username, new_hash, new_salt) == "unchanged"
        _delete_user(db, username)


def test_recovery_creates_super_admin_when_missing():
    username = "recovery_new_test"
    password = "Created-Recovery-Pass-789"
    with Session(engine) as db:
        _delete_user(db, username)
        password_hash, salt = hash_password(password)
        result = recover_admin_password(db, username, password_hash, salt)
        assert result == "created"
        user = db.query(User).filter(User.username == username).one()
        assert user.role == "super_admin"
        assert user.is_active
        assert verify_password(password, user.password_hash, user.password_salt)
        _delete_user(db, username)


def test_recovery_rejects_malformed_hash():
    with Session(engine) as db:
        with pytest.raises(ValueError):
            recover_admin_password(db, "admin", "not-a-hash", "salt")
        with pytest.raises(ValueError):
            recover_admin_password(db, "admin", "pbkdf2_sha256$1000$" + "a" * 64, "salt")
        weak_hash, weak_salt = hash_password("another-pass-123")
        tampered = weak_hash.replace(str(PBKDF2_ITERATIONS), "1")
        with pytest.raises(ValueError):
            recover_admin_password(db, "admin", tampered, weak_salt)
        with pytest.raises(ValueError):
            recover_admin_password(db, "", weak_hash, weak_salt)
