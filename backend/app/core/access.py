from typing import Any

ADMIN_ROLE = "Admin"
USER_ROLE = "User"

MODULES = (
    "dashboard",
    "employees",
    "vendors",
    "assets",
    "assignments",
    "repairs",
    "returns",
    "reports",
)

ACCESS_LEVELS = ("read", "write")
READ_LEVELS = frozenset({"read", "write", "both"})
WRITE_LEVELS = frozenset({"write", "both"})

FORBIDDEN_READ = "You do not have read access to this module."
FORBIDDEN_WRITE = "You do not have write access to this module."
FORBIDDEN_ADMIN = "Admin access required."


def _level(user: Any, module: str) -> str | None:
    permissions = getattr(user, "permissions", None) or {}
    value = permissions.get(module)
    return value if isinstance(value, str) else None


def is_admin(user: Any) -> bool:
    return getattr(user, "role", None) == ADMIN_ROLE


def can_read(user: Any, module: str) -> bool:
    if is_admin(user):
        return True
    return _level(user, module) in READ_LEVELS


def can_write(user: Any, module: str) -> bool:
    if is_admin(user):
        return True
    return _level(user, module) in WRITE_LEVELS


def operator_permissions() -> dict[str, str]:
    """Full module access for a former Admin who is now a User."""
    return {module: "write" for module in MODULES}


def normalize_permissions(raw: dict[str, str] | None) -> dict[str, str]:
    if not raw:
        return {}
    cleaned: dict[str, str] = {}
    unknown = [key for key in raw if key not in MODULES]
    if unknown:
        raise ValueError(f"Unknown module: {unknown[0]}")
    for module, level in raw.items():
        if level in (None, "", "none"):
            continue
        if level == "both":
            level = "write"
        if level not in ACCESS_LEVELS:
            raise ValueError(f"Invalid access for {module}")
        cleaned[module] = level
    return cleaned
