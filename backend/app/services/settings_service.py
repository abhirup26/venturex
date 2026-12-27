"""Workspace settings persistence and validation.

Settings are stored as JSON in the SQLite ``app_setting`` table so they
survive backend restarts. Only display/business preferences live here; no
authentication or account credentials are stored or simulated.
"""

from datetime import datetime
import json
import re
from typing import Any, Dict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings as app_settings
from app.core.errors import InvalidParameterError
from app.database.sa_models import (
    AppSetting,
    Customer,
    ImportedCompetitor,
    MarketResearch,
    Order,
    Product,
)

SETTINGS_KEY = "workspace"

CURRENCIES = ["INR", "USD", "EUR", "GBP"]
LOCALES = ["en-IN", "en-US", "en-GB"]
TIMEZONES = ["Asia/Kolkata", "UTC", "Asia/Dubai", "Europe/London", "America/New_York"]
DATE_FORMATS = ["DD MMM YYYY", "YYYY-MM-DD", "DD/MM/YYYY", "MM/DD/YYYY"]
DATE_RANGES = ["all_time", "last_30_days", "last_90_days", "last_12_months"]
ORDER_STATUSES = ["completed", "pending", "cancelled", "all"]
PAGE_SIZES = [10, 25, 50, 100]
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

DEFAULT_SETTINGS: Dict[str, Any] = {
    "business_profile": {
        "business_name": "QuickBite",
        "legal_name": "QuickBite Foods",
        "contact_email": "ops@quickbite.example",
        "support_phone": "",
    },
    "regional": {
        "currency": "INR",
        "locale": "en-IN",
        "timezone": "Asia/Kolkata",
        "date_format": "DD MMM YYYY",
        "fiscal_year_start": "April",
    },
    "dashboard": {
        "default_date_range": "all_time",
        "default_order_status": "completed",
        "rows_per_page": 25,
        "compact_numbers": True,
        "show_data_notes": True,
    },
    "notifications": {
        "data_quality_alerts": True,
        "report_ready": True,
        "weekly_summary": False,
        "import_summary": True,
    },
}


def _copy_defaults() -> Dict[str, Any]:
    return json.loads(json.dumps(DEFAULT_SETTINGS))


def _section(payload: Dict[str, Any], key: str) -> Dict[str, Any]:
    value = payload.get(key, {})
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise InvalidParameterError(f"'{key}' must be an object.", code="invalid_settings", status_code=422)
    return value


def _text(value: Any, label: str, max_len: int, required: bool = False) -> str:
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise InvalidParameterError(f"{label} must be text.", code="invalid_settings", status_code=422)
    cleaned = value.strip()
    if required and not cleaned:
        raise InvalidParameterError(f"{label} is required.", code="invalid_settings", status_code=422)
    if len(cleaned) > max_len:
        raise InvalidParameterError(
            f"{label} must be at most {max_len} characters.",
            code="invalid_settings",
            status_code=422,
        )
    return cleaned


def _choice(value: Any, label: str, allowed: list) -> str:
    if value not in allowed:
        raise InvalidParameterError(
            f"{label} must be one of: {', '.join(str(item) for item in allowed)}.",
            code="invalid_settings",
            status_code=422,
        )
    return value


def _boolean(value: Any, label: str) -> bool:
    if not isinstance(value, bool):
        raise InvalidParameterError(f"{label} must be true or false.", code="invalid_settings", status_code=422)
    return value


def validate_settings(payload: Any) -> Dict[str, Any]:
    """Validate and merge incoming settings with defaults.

    Unknown keys are dropped so old or malformed clients cannot store
    unexpected content.
    """
    if not isinstance(payload, dict):
        raise InvalidParameterError("Settings payload must be an object.", code="invalid_settings", status_code=422)

    defaults = _copy_defaults()
    business = _section(payload, "business_profile")
    regional = _section(payload, "regional")
    dashboard = _section(payload, "dashboard")
    notifications = _section(payload, "notifications")

    out = _copy_defaults()

    # Business profile
    d = defaults["business_profile"]
    out["business_profile"] = {
        "business_name": _text(business.get("business_name", d["business_name"]), "Business name", 120, required=True),
        "legal_name": _text(business.get("legal_name", d["legal_name"]), "Legal name", 120),
        "contact_email": _text(business.get("contact_email", d["contact_email"]), "Contact email", 200),
        "support_phone": _text(business.get("support_phone", d["support_phone"]), "Support phone", 30),
    }
    email = out["business_profile"]["contact_email"]
    if email and not EMAIL_RE.match(email):
        raise InvalidParameterError(
            "Contact email must be a valid email address.",
            code="invalid_settings",
            status_code=422,
        )

    # Regional
    d = defaults["regional"]
    out["regional"] = {
        "currency": _choice(regional.get("currency", d["currency"]), "Currency", CURRENCIES),
        "locale": _choice(regional.get("locale", d["locale"]), "Locale", LOCALES),
        "timezone": _choice(regional.get("timezone", d["timezone"]), "Timezone", TIMEZONES),
        "date_format": _choice(regional.get("date_format", d["date_format"]), "Date format", DATE_FORMATS),
        "fiscal_year_start": _text(
            regional.get("fiscal_year_start", d["fiscal_year_start"]), "Fiscal year start", 20, required=True
        ),
    }

    # Dashboard
    d = defaults["dashboard"]
    rows_per_page = dashboard.get("rows_per_page", d["rows_per_page"])
    if isinstance(rows_per_page, bool) or rows_per_page not in PAGE_SIZES:
        raise InvalidParameterError(
            f"Rows per page must be one of: {', '.join(str(item) for item in PAGE_SIZES)}.",
            code="invalid_settings",
            status_code=422,
        )
    out["dashboard"] = {
        "default_date_range": _choice(
            dashboard.get("default_date_range", d["default_date_range"]), "Default date range", DATE_RANGES
        ),
        "default_order_status": _choice(
            dashboard.get("default_order_status", d["default_order_status"]), "Default order status", ORDER_STATUSES
        ),
        "rows_per_page": int(rows_per_page),
        "compact_numbers": _boolean(
            dashboard.get("compact_numbers", d["compact_numbers"]), "Compact numbers"
        ),
        "show_data_notes": _boolean(
            dashboard.get("show_data_notes", d["show_data_notes"]), "Show data notes"
        ),
    }

    # Notifications
    d = defaults["notifications"]
    out["notifications"] = {
        key: _boolean(notifications.get(key, d[key]), key.replace("_", " ").capitalize())
        for key in d
    }
    return out


def _load_saved(db: Session) -> Dict[str, Any]:
    row = db.get(AppSetting, SETTINGS_KEY)
    if row is None:
        return _copy_defaults()
    try:
        stored = json.loads(row.value)
        if not isinstance(stored, dict):
            return _copy_defaults()
        return validate_settings(stored)
    except Exception:
        return _copy_defaults()


def get_settings(db: Session) -> Dict[str, Any]:
    row = db.get(AppSetting, SETTINGS_KEY)
    settings = _load_saved(db)

    from app.services import reports_service

    counts = {
        "customers": int(db.execute(select(func.count(Customer.id))).scalar() or 0),
        "products": int(db.execute(select(func.count(Product.id))).scalar() or 0),
        "orders": int(db.execute(select(func.count(Order.id))).scalar() or 0),
        "market_research_imports": int(
            db.execute(select(func.count(MarketResearch.id))).scalar() or 0
        ),
        "competitor_imports": int(
            db.execute(select(func.count(ImportedCompetitor.id))).scalar() or 0
        ),
        "reports_generated": int(reports_service.get_history().get("total", 0)),
    }

    is_postgres = app_settings.database_url.startswith(("postgresql", "postgres://"))
    database_name = "PostgreSQL" if is_postgres else "SQLite"
    backup_method = (
        "PostgreSQL pg_dump custom archive (.dump); restore with pg_restore after validation"
        if is_postgres
        else "SQLite online backup (.db); validated before restore"
    )
    return {
        "settings": settings,
        "updated_at": row.updated_at if row is not None else None,
        "data_management": {
            "database": database_name,
            "record_counts": counts,
            "supported_import_formats": ["CSV", "XLSX"],
            "backup_available": True,
            "backup_method": backup_method,
            "legacy_json_export_available": bool(is_postgres),
            "reset_available": False,
            "note": (
                f"Workspace preferences are stored in the {database_name} database. "
                "Imports are added as new records; the database is not reset from this page."
            ),
        },
        "account_security": {
            "available": True,
            "cookie_secure": bool(app_settings.cookie_secure),
            "session_cookie": app_settings.cookie_name,
            "message": (
                "Sessions use an HttpOnly cookie with SameSite=Lax and a CSRF token. "
                + (
                    "Cookies are marked Secure because the site is served over HTTPS."
                    if app_settings.cookie_secure
                    else "Cookies are not marked Secure because the site is not configured for HTTPS."
                )
                + " Accounts, roles and sessions are managed by the authentication endpoints."
            ),
        },
        "authentication": {
            "enabled": bool(app_settings.enforce_auth),
            "message": (
                "User accounts, roles and sessions are enforced by the API."
                if app_settings.enforce_auth
                else "Authentication enforcement is disabled in this environment."
            ),
        },
    }


def save_settings(db: Session, payload: Any) -> Dict[str, Any]:
    validated = validate_settings(payload)
    now = datetime.utcnow().replace(microsecond=0).isoformat() + "Z"
    row = db.get(AppSetting, SETTINGS_KEY)
    if row is None:
        row = AppSetting(key=SETTINGS_KEY, value=json.dumps(validated), updated_at=now)
        db.add(row)
    else:
        row.value = json.dumps(validated)
        row.updated_at = now
    db.commit()
    return get_settings(db)
