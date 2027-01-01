"""Authentication and session endpoints.

Sessions use an HttpOnly cookie (``VENTUREX_COOKIE_NAME``) so browser
JavaScript never reads the session token. A second readable cookie carries a
CSRF token bound to the session, and every unsafe cookie request must echo it
in the ``X-CSRF-Token`` header. API clients may still send the same session
token as ``Authorization: Bearer <token>``.
"""

import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import envelope, get_db, require_permission
from app.core.config import settings
from app.core.errors import AppError, NotFoundError
from app.database.sa_models import User
from app.services import audit_service, auth_service, permission_policy

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)

PUBLIC_ROLES = ("viewer", "analyst")


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")
    # Public sign-up needs only a username and a password. Email stays optional
    # for API clients and admin user creation.
    email: Optional[str] = Field(
        default=None,
        min_length=5,
        max_length=120,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    )
    password: str = Field(..., min_length=8, max_length=128)
    role: str = Field("analyst", pattern="^(super_admin|admin|business_manager|analyst|viewer)$")


class CreateUserRequest(RegisterRequest):
    email: str = Field(
        ...,
        min_length=5,
        max_length=120,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    )
    role: str = Field(..., pattern="^(super_admin|admin|business_manager|analyst|viewer)$")


class LoginRequest(BaseModel):
    username: str
    password: str


class PasswordResetRequest(BaseModel):
    username: str


class PasswordResetConfirm(BaseModel):
    token: str
    new_password: str = Field(..., min_length=8, max_length=128)


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=8, max_length=128)


class RoleChangeRequest(BaseModel):
    role: str = Field(..., pattern="^(super_admin|admin|business_manager|analyst|viewer)$")


def _ip(request: Request) -> str:
    return auth_service.client_ip(request)


def _user_payload(user: User) -> Dict[str, Any]:
    """Account data plus the capability and page rules the browser must follow."""
    return {
        "id": user.id,
        "username": user.username,
        "role": user.role,
        "permissions": permission_policy.permissions_for_role(user.role),
        "page_access": permission_policy.page_access_map(),
    }


def _set_session_cookies(response: Response, token: str) -> None:
    max_age = settings.session_hours * 3600
    response.set_cookie(
        key=settings.cookie_name,
        value=token,
        max_age=max_age,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=auth_service.csrf_token_for(token),
        max_age=max_age,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


def _clear_session_cookies(response: Response) -> None:
    for name in (settings.cookie_name, settings.csrf_cookie_name):
        response.delete_cookie(
            key=name,
            path="/",
            secure=settings.cookie_secure,
            httponly=name == settings.cookie_name,
            samesite="lax",
        )


@router.post("/register")
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    # Public self-registration never grants privileged roles, in any mode.
    # Admins create privileged accounts through POST /api/auth/users.
    if payload.role not in PUBLIC_ROLES:
        raise AppError(
            "Public registration cannot assign privileged roles.",
            code="forbidden",
            status_code=403,
        )
    email = (payload.email or "").strip() or f"{payload.username}@venturex.local"
    user = auth_service.create_user(db, payload.username, email, payload.password, payload.role)
    audit_service.log_action(db, "register", user.id, "user", str(user.id), ip_address=_ip(request))
    return envelope({"id": user.id, "username": user.username, "role": user.role}, meta={"authenticated": False})


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    user = auth_service.authenticate(db, payload.username, payload.password)
    if user is None:
        audit_service.log_action(db, "login_failed", None, "user", payload.username, status="failed", ip_address=_ip(request))
        logger.warning(
            "login_failed",
            extra={"event": "login_failed", "username": payload.username[:80], "client_ip": _ip(request)},
        )
        raise AppError(
            "Invalid username or password.",
            code="invalid_credentials",
            status_code=401,
        )
    # Session fixation protection: discard any session the client already had
    # before a new token is issued.
    existing_token, _source = auth_service.request_token(request)
    if existing_token:
        auth_service.revoke_session(db, existing_token)
    token = auth_service.create_session(db, user)
    audit_service.log_action(db, "login", user.id, "user", str(user.id), ip_address=_ip(request))
    _set_session_cookies(response, token)
    # The session token stays in the HttpOnly cookie and is not returned to JS.
    return envelope({"user": _user_payload(user)}, meta={"authenticated": True})


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    user, token, _source = auth_service.user_for_request(request, db)
    if user is None:
        # A signed-out client has nothing to revoke. Report that honestly
        # instead of returning a fake success, so the audit log cannot claim a
        # logout happened for a user who never signed in.
        _clear_session_cookies(response)
        raise AppError(
            "Authentication required.",
            code="unauthorized",
            status_code=401,
        )
    if token:
        auth_service.revoke_session(db, token)
    _clear_session_cookies(response)
    audit_service.log_action(db, "logout", user.id, "user", str(user.id), ip_address=_ip(request))
    return envelope({"logged_out": True})


@router.get("/me")
def me(request: Request, db: Session = Depends(get_db)):
    user, _token, _source = auth_service.user_for_request(request, db)
    if user is None:
        return envelope({"user": None, "permissions": {}, "page_access": permission_policy.page_access_map()})
    payload = _user_payload(user)
    return envelope({"user": payload, "permissions": payload["permissions"], "page_access": payload["page_access"]})


@router.post("/password-reset/request")
def request_reset(payload: PasswordResetRequest, request: Request, db: Session = Depends(get_db)):
    user = db.execute(select(User).where(User.username == payload.username)).scalar_one_or_none()
    if user is None:
        return envelope({"requested": True})
    token = auth_service.create_password_reset_token(db, user)
    audit_service.log_action(db, "password_reset_request", user.id, "user", str(user.id), ip_address=_ip(request))
    data: Dict[str, Any] = {"requested": True}
    # Never expose the reset token over the API in enforced-auth deployments.
    if not settings.enforce_auth:
        data["reset_token"] = token
    return envelope(data)


@router.post("/password-reset/confirm")
def confirm_reset(payload: PasswordResetConfirm, request: Request, db: Session = Depends(get_db)):
    ok = auth_service.confirm_password_reset(db, payload.token, payload.new_password)
    audit_service.log_action(db, "password_reset_confirm", None, "user", None, status="success" if ok else "failed", ip_address=_ip(request))
    if not ok:
        raise AppError(
            "The reset token is invalid or expired.",
            code="invalid_reset_token",
            status_code=400,
        )
    return envelope({"reset": True})


@router.post("/password-change")
def password_change(payload: PasswordChangeRequest, request: Request, db: Session = Depends(get_db)):
    user, token, _source = auth_service.user_for_request(request, db)
    if user is None:
        raise AppError("Authentication required.", code="unauthorized", status_code=401)
    if not auth_service.verify_password(payload.current_password, user.password_hash, user.password_salt):
        audit_service.log_action(db, "password_change", user.id, "user", str(user.id), status="failed", ip_address=_ip(request))
        raise AppError(
            "Current password is incorrect.",
            code="invalid_current_password",
            status_code=400,
        )
    password_hash, salt = auth_service.hash_password(payload.new_password)
    user.password_hash = password_hash
    user.password_salt = salt
    db.commit()
    # Other sessions of this account must sign in again with the new password.
    from app.database.sa_models import UserSession

    sessions = db.execute(select(UserSession).where(UserSession.user_id == user.id)).scalars().all()
    import hashlib

    current_hash = hashlib.sha256(token.encode()).hexdigest() if token else None
    for session in sessions:
        if session.token_hash != current_hash:
            db.delete(session)
    db.commit()
    audit_service.log_action(db, "password_change", user.id, "user", str(user.id), ip_address=_ip(request))
    return envelope({"changed": True})


@router.get("/users")
def list_users(db: Session = Depends(get_db), _user=Depends(require_permission("users.manage"))):
    users = db.execute(select(User)).scalars().all()
    return envelope({"items": [{"id": u.id, "username": u.username, "email": u.email, "role": u.role, "is_active": bool(u.is_active)} for u in users]})


@router.post("/users")
def create_user(payload: CreateUserRequest, request: Request, db: Session = Depends(get_db), _user=Depends(require_permission("users.manage"))):
    if _user.role != "super_admin" and payload.role == "super_admin":
        raise AppError(
            "Only a super admin can create another super admin.",
            code="forbidden",
            status_code=403,
        )
    user = auth_service.create_user(db, payload.username, payload.email, payload.password, payload.role)
    audit_service.log_action(
        db,
        "user_created",
        _user.id,
        "user",
        str(user.id),
        details=f"role={user.role}",
        ip_address=_ip(request),
    )
    return envelope({"id": user.id, "username": user.username, "email": user.email, "role": user.role})


@router.put("/users/{user_id}/role")
def change_role(user_id: int, payload: RoleChangeRequest, request: Request, db: Session = Depends(get_db), _user=Depends(require_permission("users.manage"))):
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError(f"User {user_id} was not found.")
    if _user.role != "super_admin" and (user.role == "super_admin" or payload.role == "super_admin"):
        raise AppError(
            "Only a super admin can change a super admin role.",
            code="forbidden",
            status_code=403,
        )
    # Never demote the last active super admin: no account would remain that
    # can manage super-admin protections.
    if user.role == "super_admin" and payload.role != "super_admin":
        other_super_admins = db.execute(
            select(User).where(
                User.role == "super_admin",
                User.id != user.id,
                User.is_active == 1,
            )
        ).scalars().all()
        if not other_super_admins:
            raise AppError(
                "The last active super admin cannot be demoted.",
                code="forbidden",
                status_code=403,
            )
    old_role = user.role
    user.role = payload.role
    db.commit()
    audit_service.log_action(db, "role_change", _user.id, "user", str(user_id), details=f"{old_role}->{payload.role}", ip_address=_ip(request))
    return envelope({"id": user.id, "username": user.username, "role": user.role})


@router.delete("/users/{user_id}")
def delete_user(user_id: int, request: Request, db: Session = Depends(get_db), _user=Depends(require_permission("users.manage"))):
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError(f"User {user_id} was not found.")
    if user.id == _user.id:
        raise AppError("You cannot delete your own account.", code="forbidden", status_code=403)
    if _user.role != "super_admin" and user.role == "super_admin":
        raise AppError(
            "Only a super admin can delete a super admin.",
            code="forbidden",
            status_code=403,
        )
    if user.role == "super_admin":
        other_super_admins = db.execute(
            select(User).where(
                User.role == "super_admin",
                User.id != user.id,
                User.is_active == 1,
            )
        ).scalars().all()
        if not other_super_admins:
            raise AppError(
                "The last super admin account cannot be deleted.",
                code="forbidden",
                status_code=403,
            )
    db.delete(user)
    db.commit()
    audit_service.log_action(db, "user_deleted", _user.id, "user", str(user_id), ip_address=_ip(request))
    return envelope({"deleted": True})
