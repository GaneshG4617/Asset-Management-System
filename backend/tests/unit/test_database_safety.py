"""Guards that keep tests and development off the production database."""

from __future__ import annotations

import pytest

from app.core.database_safety import enforce_runtime_database, enforce_test_database


@pytest.mark.unit
def test_development_refuses_the_production_database():
    with pytest.raises(RuntimeError, match="production database"):
        enforce_runtime_database("192.168.1.160", "local_app", "development")
    with pytest.raises(RuntimeError, match="production database"):
        enforce_runtime_database("127.0.0.1", "asset_tracking", "development")
    enforce_runtime_database("127.0.0.1", "local_app", "development")


@pytest.mark.unit
def test_production_requires_a_long_secret_and_may_use_its_database():
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        enforce_runtime_database("192.168.1.160", "asset_tracking", "production", secret_key="short")
    enforce_runtime_database("192.168.1.160", "asset_tracking", "production", secret_key="x" * 32)


@pytest.mark.unit
def test_tests_only_use_a_local_database():
    with pytest.raises(RuntimeError, match="localhost"):
        enforce_test_database("192.168.1.160", "local_app")
    with pytest.raises(RuntimeError, match="asset_tracking"):
        enforce_test_database("127.0.0.1", "asset_tracking")
    enforce_test_database("localhost", "local_app")
