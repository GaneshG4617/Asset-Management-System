from app.core.access import can_read, can_write, normalize_permissions


class _Stub:
    def __init__(self, role: str, permissions: dict | None = None):
        self.role = role
        self.permissions = permissions or {}


def test_admin_bypasses_module_permissions():
    admin = _Stub("Admin", {})
    assert can_read(admin, "employees") is True
    assert can_write(admin, "assets") is True


def test_user_read_write_and_none():
    user = _Stub("User", {"employees": "read", "assets": "write"})
    assert can_read(user, "employees") is True
    assert can_write(user, "employees") is False
    assert can_read(user, "assets") is True
    assert can_write(user, "assets") is True
    assert can_read(user, "vendors") is False
    assert can_write(user, "vendors") is False


def test_write_level_includes_read():
    user = _Stub("User", {"repairs": "write"})
    assert can_read(user, "repairs") is True
    assert can_write(user, "repairs") is True


def test_normalize_permissions_drops_none():
    cleaned = normalize_permissions({"employees": "read", "vendors": "none"})
    assert cleaned == {"employees": "read"}


def test_normalize_permissions_maps_both_to_write():
    cleaned = normalize_permissions({"assets": "both"})
    assert cleaned == {"assets": "write"}


def test_normalize_permissions_rejects_unknown_module():
    try:
        normalize_permissions({"payroll": "read"})
        assert False, "expected ValueError"
    except ValueError as exc:
        assert "Unknown module" in str(exc)
