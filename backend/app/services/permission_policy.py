"""Single source of truth for role-based access control.

Every role check in the API resolves its allowed roles from this module.
``/api/auth/me`` and ``/api/auth/login`` return the same capability map and
page map to the browser, so the interface reads its rules from the backend
instead of keeping a second copy.

Roles are ordered from least to most privileged. ``super_admin`` always
passes every check. Permission names are stable strings; the front end uses
the same names as its capability keys.
"""

from typing import Dict, FrozenSet, List, Tuple

ROLE_ORDER: Tuple[str, ...] = (
    "viewer",
    "analyst",
    "business_manager",
    "admin",
    "super_admin",
)

ALL_ROLES: FrozenSet[str] = frozenset(ROLE_ORDER)
ANALYST_ROLES: FrozenSet[str] = frozenset(
    {"analyst", "business_manager", "admin", "super_admin"}
)
MANAGER_ROLES: FrozenSet[str] = frozenset({"business_manager", "admin", "super_admin"})
ADMIN_ROLES: FrozenSet[str] = frozenset({"admin", "super_admin"})
WRITE_ROLES: FrozenSet[str] = ALL_ROLES - {"viewer"}

# Capability name -> roles allowed to use it. super_admin is added implicitly.
PERMISSIONS: Dict[str, FrozenSet[str]] = {
    "analytics.view": ALL_ROLES,
    "analytics.write": WRITE_ROLES,
    "reports.generate": ALL_ROLES,
    "reports.delete": ADMIN_ROLES,
    "settings.read": ALL_ROLES,
    "settings.write": MANAGER_ROLES,
    "product_costs.read": ANALYST_ROLES,
    "product_costs.write": MANAGER_ROLES,
    "product_costs.delete": ADMIN_ROLES,
    "market_data.upload": ANALYST_ROLES,
    "data.import": ANALYST_ROLES,
    "ai.use": ALL_ROLES,
    "scheduler.manage": ADMIN_ROLES,
    "backup.manage": ADMIN_ROLES,
    "audit.read": ADMIN_ROLES,
    "users.manage": ADMIN_ROLES,
}

# Restricted page prefixes -> roles allowed to open them. Pages that are not
# listed are open to every signed-in account.
PAGE_ACCESS: Dict[str, FrozenSet[str]] = {
    "/users": ADMIN_ROLES,
    "/audit-logs": ADMIN_ROLES,
    "/backups": ADMIN_ROLES,
    "/scheduler": ADMIN_ROLES,
    "/system-status": ADMIN_ROLES,
    "/ai-assistant": ANALYST_ROLES,
    "/anomalies": ANALYST_ROLES,
}


def roles_for(permission: str) -> Tuple[str, ...]:
    """Return the roles allowed to use ``permission`` (stable sorted order)."""
    if permission not in PERMISSIONS:
        raise KeyError(f"Unknown permission '{permission}'.")
    allowed = PERMISSIONS[permission]
    return tuple(role for role in ROLE_ORDER if role in allowed)


def role_has(role: str, permission: str) -> bool:
    """True when ``role`` may use ``permission``."""
    roles_for(permission)  # validate the permission name
    if role == "super_admin":
        return True
    return role in PERMISSIONS[permission]


def permissions_for_role(role: str) -> Dict[str, bool]:
    """Capability map returned to the browser for this role."""
    return {name: role_has(role, name) for name in PERMISSIONS}


def page_access_map() -> Dict[str, List[str]]:
    """Restricted page prefixes with the ordered roles allowed to open them."""
    return {
        path: [role for role in ROLE_ORDER if role in roles]
        for path, roles in PAGE_ACCESS.items()
    }


def pages_for_role(role: str) -> List[str]:
    """Restricted page prefixes this role may open."""
    if role == "super_admin":
        return sorted(PAGE_ACCESS)
    return sorted(
        path for path, roles in PAGE_ACCESS.items() if role in roles or role == "super_admin"
    )
