"""Authentication and authorization helpers."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ConflictError
from app.database.sa_models import User, UserSession, PasswordResetToken


def _now() -> datetime:
    return datetime.now(timezone.utc)


# Current PBKDF2-HMAC-SHA256 work factor. Older rows hold a plain hex digest
# made with the previous 100,000 iterations and are still accepted.
PBKDF2_ITERATIONS = 600_000
_LEGACY_ITERATIONS = 100_000
_HASH_PREFIX = "pbkdf2_sha256$"


def _derive(password: str, salt: str, iterations: int) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), iterations).hex()


def hash_password(password: str) -> tuple[str, str]:
    salt = secrets.token_hex(16)
    digest = _derive(password, salt, PBKDF2_ITERATIONS)
    return f"{_HASH_PREFIX}{PBKDF2_ITERATIONS}${digest}", salt


def verify_password(password: str, password_hash: str, salt: str) -> bool:
    if password_hash.startswith(_HASH_PREFIX):
        try:
            _prefix, iterations_text, expected = password_hash.split("$", 2)
            iterations = int(iterations_text)
        except ValueError:
            return False
        if iterations <= 0:
            return False
    else:
        iterations = _LEGACY_ITERATIONS
        expected = password_hash
    candidate = _derive(password, salt, iterations)
    return secrets.compare_digest(candidate, expected)


def needs_rehash(password_hash: str) -> bool:
    if not password_hash.startswith(_HASH_PREFIX):
        return True
    try:
        iterations = int(password_hash.split("$", 2)[1])
    except (IndexError, ValueError):
        return True
    return iterations < PBKDF2_ITERATIONS


# Fixed digest used to keep a failed lookup as slow as a wrong password.
_DUMMY_SALT = "00000000000000000000000000000000"
_DUMMY_HASH = f"{_HASH_PREFIX}{PBKDF2_ITERATIONS}${_derive('dummy-password', _DUMMY_SALT, PBKDF2_ITERATIONS)}"


def _trusted_networks() -> list:
    """Build the set of trusted proxy networks from the configured CIDRs."""
    import ipaddress as _ipaddress

    networks = []
    for item in getattr(settings, "trusted_proxy_cidrs", "").split(","):
        item = item.strip()
        if item:
            try:
                networks.append(_ipaddress.ip_network(item, strict=False))
            except ValueError:
                continue
    return networks


def client_ip(request) -> str:
    """Return the client IP, honoring X-Real-IP only from a trusted proxy.

    The bundled nginx proxy overwrites X-Real-IP with the real peer address.
    Forwarding headers from any other peer are ignored, so a client cannot
    spoof its address or dodge rate limits.

    The direct peer is trusted when it is inside the configured trusted proxy
    CIDRs. A missing or unparseable configuration means no peer is trusted.
    """
    peer = request.client.host if request.client else "unknown"
    if not settings.trust_proxy_headers:
        return peer
    try:
        peer_address = ipaddress.ip_address(peer)
    except ValueError:
        return peer
    if not _trusted_networks():
        return peer
    if not any(peer_address in network for network in _trusted_networks()):
        return peer
    real_ip = request.headers.get("x-real-ip")
    if not real_ip:
        return peer
    try:
        return str(ipaddress.ip_address(real_ip.strip()))
    except ValueError:
        return peer


def create_user(db: Session, username: str, email: str, password: str, role: str = "analyst") -> User:
    existing = db.execute(
        select(User).where((User.username == username) | (User.email == email))
    ).scalar_one_or_none()
    if existing is not None:
        field = "username" if existing.username == username else "email"
        raise ConflictError(f"A user with this {field} already exists.", code="user_exists")
    password_hash, salt = hash_password(password)
    user = User(
        username=username,
        email=email,
        password_hash=password_hash,
        password_salt=salt,
        role=role,
        is_active=1,
        created_at=_now().isoformat(),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate(db: Session, username: str, password: str) -> Optional[User]:
    user = db.execute(select(User).where(User.username == username)).scalar_one_or_none()
    if user is None or not user.is_active:
        # Do the same expensive hash work as a real check to reduce timing leaks.
        verify_password(password, _DUMMY_HASH, _DUMMY_SALT)
        return None
    if not verify_password(password, user.password_hash, user.password_salt):
        return None
    if needs_rehash(user.password_hash):
        user.password_hash, user.password_salt = hash_password(password)
        db.commit()
    return user


def create_session(db: Session, user: User, hours: Optional[int] = None) -> str:
    hours = hours or settings.session_hours
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    session = UserSession(
        user_id=user.id,
        token_hash=token_hash,
        expires_at=(_now() + timedelta(hours=hours)).isoformat(),
        created_at=_now().isoformat(),
    )
    db.add(session)
    db.commit()
    return token


def get_user_for_token(db: Session, token: str) -> Optional[User]:
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    session = db.execute(select(UserSession).where(UserSession.token_hash == token_hash)).scalar_one_or_none()
    if session is None:
        return None
    if datetime.fromisoformat(session.expires_at) < _now():
        # Expired sessions are removed as soon as they are presented.
        db.delete(session)
        db.commit()
        return None
    user = db.execute(select(User).where(User.id == session.user_id)).scalar_one_or_none()
    if user is None or not user.is_active:
        return None
    return user


def revoke_session(db: Session, token: str) -> None:
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    session = db.execute(select(UserSession).where(UserSession.token_hash == token_hash)).scalar_one_or_none()
    if session is not None:
        db.delete(session)
        db.commit()


def revoke_all_sessions(db: Session, user_id: int) -> None:
    sessions = db.execute(select(UserSession).where(UserSession.user_id == user_id)).scalars().all()
    for session in sessions:
        db.delete(session)
    if sessions:
        db.commit()


def csrf_token_for(session_token: str) -> str:
    """Derive the CSRF token bound to a session token.

    The browser can read the CSRF cookie but not the HttpOnly session cookie,
    so a cross-site attacker cannot produce the matching header value.
    """
    return hmac.new(
        settings.effective_cookie_secret.encode(),
        session_token.encode(),
        hashlib.sha256,
    ).hexdigest()


def request_token(request) -> Tuple[Optional[str], str]:
    """Return ``(token, source)`` where source is ``bearer``, ``cookie`` or ``none``."""
    authorization = request.headers.get("authorization")
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
        if token:
            return token, "bearer"
    cookie_token = request.cookies.get(settings.cookie_name)
    if cookie_token:
        return cookie_token, "cookie"
    return None, "none"


def user_for_request(request, db: Session) -> Tuple[Optional[User], Optional[str], str]:
    """Resolve the signed-in user from the session cookie or bearer header."""
    token, source = request_token(request)
    if not token:
        return None, None, "none"
    return get_user_for_token(db, token), token, source


def csrf_valid(request, session_token: Optional[str]) -> bool:
    """Check the double-submit CSRF header against cookie and session."""
    header_name = settings.csrf_header_name
    header_value = request.headers.get(header_name)
    cookie_value = request.cookies.get(settings.csrf_cookie_name)
    if not session_token or not header_value or not cookie_value:
        return False
    expected = csrf_token_for(session_token)
    return (
        secrets.compare_digest(header_value, cookie_value)
        and secrets.compare_digest(header_value, expected)
    )


def create_password_reset_token(db: Session, user: User, hours: int = 1) -> str:
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    reset = PasswordResetToken(
        user_id=user.id,
        token_hash=token_hash,
        expires_at=(_now() + timedelta(hours=hours)).isoformat(),
        used=0,
        created_at=_now().isoformat(),
    )
    db.add(reset)
    db.commit()
    return token


def confirm_password_reset(db: Session, token: str, new_password: str) -> bool:
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    reset = db.execute(select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)).scalar_one_or_none()
    if reset is None or reset.used:
        return False
    if datetime.fromisoformat(reset.expires_at) < _now():
        return False
    user = db.execute(select(User).where(User.id == reset.user_id)).scalar_one_or_none()
    if user is None:
        return False
    password_hash, salt = hash_password(new_password)
    user.password_hash = password_hash
    user.password_salt = salt
    reset.used = 1
    db.commit()
    # A password reset signs the account out everywhere.
    revoke_all_sessions(db, user.id)
    return True


def recover_admin_password(db: Session, username: str, password_hash: str, password_salt: str) -> str:
    """Set a known password hash on an account for a locked-out administrator.

    The caller supplies an already hashed password, never a plain password.
    An existing account keeps its id, role and profile; only its password is
    replaced and its sessions are revoked. When the username does not exist a
    new super admin is created. Returns ``created``, ``updated`` or
    ``unchanged``, or raises ``ValueError`` for a malformed hash.
    """
    username = (username or "").strip()
    password_hash = (password_hash or "").strip()
    password_salt = (password_salt or "").strip()
    if not username or not password_hash or not password_salt:
        raise ValueError("Recovery username, password hash and salt are all required.")
    if not password_hash.startswith(_HASH_PREFIX):
        raise ValueError("Recovery password hash must use the PBKDF2-SHA256 format.")
    try:
        _prefix, iterations_text, digest = password_hash.split("$", 2)
        iterations = int(iterations_text)
    except ValueError as exc:
        raise ValueError("Recovery password hash has an invalid format.") from exc
    if iterations < PBKDF2_ITERATIONS:
        raise ValueError("Recovery password hash work factor is too low.")
    if len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest.lower()):
        raise ValueError("Recovery password hash digest is invalid.")

    user = db.execute(select(User).where(User.username == username)).scalar_one_or_none()
    if user is None:
        email = f"{username}@venturex.local"
        conflict = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
        if conflict is not None:
            email = f"{username}.recovery@venturex.local"
        user = User(
            username=username,
            email=email,
            password_hash=password_hash,
            password_salt=password_salt,
            role="super_admin",
            is_active=1,
            created_at=_now().isoformat(),
        )
        db.add(user)
        db.commit()
        return "created"

    if user.password_hash == password_hash and user.password_salt == password_salt and user.is_active:
        return "unchanged"
    user.password_hash = password_hash
    user.password_salt = password_salt
    user.is_active = 1
    db.commit()
    revoke_all_sessions(db, user.id)
    return "updated"


def require_role(user: User, allowed: set[str]) -> None:
    if user.role not in allowed:
        raise PermissionError("Insufficient role.")
