"""Asset health API: calculated status, completed repairs, and access control."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest
from dateutil.relativedelta import relativedelta
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.asset import Asset, AssetRepair, AssetType
from tests.fixtures.users import _login_headers


def _money(value) -> Decimal:
    return Decimal(str(value))


def _health(client: TestClient, headers: dict, asset_id: int) -> dict:
    response = client.get(f"/api/assets/{asset_id}/health", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def _completed(asset_id: int, when: date, problem: str, cost: str | None) -> AssetRepair:
    return AssetRepair(
        asset_id=asset_id,
        repair_date=when,
        problem=problem,
        repair_cost=None if cost is None else Decimal(cost),
        status="Completed",
        returned_date=when,
    )


@pytest.mark.integration
def test_health_endpoint_healthy_asset(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    today = date.today()
    available_asset.purchase_cost = Decimal("80000.00")
    available_asset.purchase_date = date(2025, 1, 1)
    available_asset.asset_type.useful_life_years = Decimal("5.00")
    available_asset.warranty_expiry_date = today + timedelta(days=400)
    db.add(
        _completed(available_asset.id, date(2025, 3, 1), "Battery", "2000.00"),
    )
    db.commit()

    data = _health(client, auth_headers, available_asset.id)

    assert data["asset_id"] == available_asset.id
    assert data["missing_data"] == []
    assert data["status"] == "HEALTHY"
    assert data["reasons"] == []
    assert data["indicators"] == []
    assert data["repair_count"] == 1
    assert _money(data["repair_cost"]) == Decimal("2000.00")
    assert _money(data["purchase_cost"]) == Decimal("80000.00")
    assert data["warranty_status"] == "ACTIVE"
    assert data["summary"] == "No significant health issues detected."


@pytest.mark.integration
def test_health_endpoint_attention_from_repair_count(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    today = date.today()
    available_asset.purchase_cost = Decimal("80000.00")
    available_asset.warranty_expiry_date = today + timedelta(days=400)
    db.add_all(
        [
            _completed(available_asset.id, date(2025, 3, 1), "Battery", "3000.00"),
            _completed(available_asset.id, date(2025, 5, 1), "Keyboard", "3000.00"),
            _completed(available_asset.id, date(2025, 7, 1), "Trackpad", "4000.00"),
        ]
    )
    db.commit()

    data = _health(client, auth_headers, available_asset.id)

    assert data["status"] == "ATTENTION"
    assert data["reasons"] == ["3 completed repairs recorded"]
    assert data["repair_count"] == 3
    assert _money(data["repair_cost"]) == Decimal("10000.00")
    assert data["warranty_status"] == "ACTIVE"


@pytest.mark.integration
def test_health_endpoint_critical_asset(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    today = date.today()
    available_asset.purchase_cost = Decimal("80000.00")
    available_asset.warranty_expiry_date = today - timedelta(days=10)
    db.add_all(
        [
            _completed(available_asset.id, date(2024, 1, 1), f"Repair {index}", "9000.00")
            for index in range(1, 6)
        ]
    )
    db.commit()

    data = _health(client, auth_headers, available_asset.id)

    assert data["status"] == "CRITICAL"
    assert data["warranty_status"] == "EXPIRED"
    assert data["repair_count"] == 5
    assert _money(data["repair_cost"]) == Decimal("45000.00")
    assert "Warranty has expired" not in data["reasons"]
    assert "5 completed repairs recorded" in data["reasons"]
    assert "Repair cost is 56.3% of purchase cost" in data["reasons"]


@pytest.mark.integration
def test_health_warranty_expiring_within_30_days(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    available_asset.purchase_cost = Decimal("80000.00")
    available_asset.warranty_expiry_date = date.today() + timedelta(days=20)
    db.commit()

    data = _health(client, auth_headers, available_asset.id)

    assert data["status"] == "HEALTHY"
    assert data["reasons"] == []
    assert data["warranty_status"] == "EXPIRING_SOON"
    assert data["warranty_note"] == "Expires in 20 days"
    assert data["warranty_days_remaining"] == 20
    assert data["repair_count"] == 0
    assert _money(data["repair_cost"]) == Decimal("0.00")


@pytest.mark.integration
def test_health_ignores_cancelled_and_in_progress_repairs(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    today = date.today()
    available_asset.purchase_cost = Decimal("80000.00")
    available_asset.warranty_expiry_date = today + timedelta(days=400)
    db.add_all(
        [
            _completed(available_asset.id, date(2025, 2, 1), "Battery", "2000.00"),
            AssetRepair(
                asset_id=available_asset.id,
                repair_date=date(2025, 4, 1),
                problem="Still open",
                repair_cost=Decimal("50000.00"),
                status="In Progress",
            ),
            AssetRepair(
                asset_id=available_asset.id,
                repair_date=date(2025, 5, 1),
                problem="Dropped",
                repair_cost=Decimal("90000.00"),
                status="Cancelled",
                returned_date=date(2025, 5, 2),
            ),
        ]
    )
    db.commit()

    data = _health(client, auth_headers, available_asset.id)
    detail = client.get(f"/api/assets/{available_asset.id}", headers=auth_headers)

    assert data["status"] == "HEALTHY"
    assert data["repair_count"] == 1
    assert _money(data["repair_cost"]) == Decimal("2000.00")
    assert data["reasons"] == []
    assert detail.status_code == 200
    assert detail.json()["repair_summary"]["count"] == 3
    assert _money(detail.json()["repair_summary"]["total_cost"]) == Decimal("142000.00")


@pytest.mark.integration
def test_health_missing_purchase_cost_and_warranty(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    available_asset.purchase_cost = None
    available_asset.purchase_date = None
    available_asset.warranty_months = None
    available_asset.warranty_expiry_date = None
    db.add(_completed(available_asset.id, date(2025, 4, 1), "Board", "10000.00"))
    db.commit()

    data = _health(client, auth_headers, available_asset.id)
    detail = client.get(f"/api/assets/{available_asset.id}", headers=auth_headers)

    assert data["status"] == "HEALTHY"
    assert data["reasons"] == []
    assert data["summary"] == "No issues found, but some checks could not run."
    assert "Purchase cost is not recorded, so repair cost could not be compared" in data["missing_data"]
    assert data["purchase_cost"] is None
    assert data["warranty_status"] == "NONE"
    assert data["repair_count"] == 1
    assert _money(data["repair_cost"]) == Decimal("10000.00")
    assert detail.status_code == 200
    assert detail.json()["purchase_cost"] is None
    assert detail.json()["warranty_status"] == "NONE"
    assert any(event["action"] == "ADDED_TO_INVENTORY" for event in detail.json()["history"])


@pytest.mark.integration
def test_health_with_no_repairs(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    available_asset.purchase_cost = Decimal("80000.00")
    available_asset.warranty_expiry_date = date.today() + timedelta(days=200)
    db.commit()

    data = _health(client, auth_headers, available_asset.id)

    assert data["status"] == "HEALTHY"
    assert data["repair_count"] == 0
    assert _money(data["repair_cost"]) == Decimal("0.00")
    assert data["reasons"] == []


@pytest.mark.integration
def test_health_uses_condition_and_open_repair(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    available_asset.condition = "Damaged"
    available_asset.status = "AVAILABLE"
    available_asset.warranty_expiry_date = date.today() - timedelta(days=5)
    db.commit()

    damaged = _health(client, auth_headers, available_asset.id)
    assert damaged["status"] == "ATTENTION"
    assert damaged["reasons"] == ["Asset condition is Damaged"]
    assert damaged["warranty_status"] == "EXPIRED"

    available_asset.condition = "Fair"
    available_asset.status = "UNDER_REPAIR"
    db.commit()
    repairing = _health(client, auth_headers, available_asset.id)
    assert repairing["status"] == "ATTENTION"
    assert repairing["reasons"] == ["Asset is currently under repair"]

    available_asset.condition = "Beyond Repair"
    available_asset.status = "AVAILABLE"
    db.commit()
    beyond = _health(client, auth_headers, available_asset.id)
    assert beyond["status"] == "CRITICAL"
    assert beyond["reasons"] == ["Asset is marked Beyond Repair"]


@pytest.mark.integration
def test_health_unknown_asset_is_not_found(client: TestClient, auth_headers: dict):
    response = client.get("/api/assets/99999/health", headers=auth_headers)
    assert response.status_code == 404


@pytest.mark.integration
def test_health_requires_authentication(client: TestClient, available_asset: Asset):
    response = client.get(f"/api/assets/{available_asset.id}/health")
    assert response.status_code == 401


@pytest.mark.integration
def test_health_requires_assets_read_permission(
    client: TestClient, user_with_permissions, available_asset: Asset
):
    user = user_with_permissions(permissions={"employees": "read"})
    headers = _login_headers(client, user.email, "UserPass123!")
    response = client.get(f"/api/assets/{available_asset.id}/health", headers=headers)
    assert response.status_code == 403


@pytest.mark.integration
def test_health_allows_assets_read_permission(
    client: TestClient, user_with_permissions, available_asset: Asset
):
    user = user_with_permissions(permissions={"assets": "read"})
    headers = _login_headers(client, user.email, "UserPass123!")
    data = _health(client, headers, available_asset.id)
    assert data["asset_id"] == available_asset.id
    assert data["status"] == "HEALTHY"


@pytest.mark.integration
def test_health_age_uses_first_active_date_for_a_laptop(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    laptop = AssetType(code="LAPTOP", name="Laptop", is_active=True, useful_life_years=Decimal("5.00"))
    db.add(laptop)
    db.flush()
    first_active = date.today() - timedelta(days=400)
    available_asset.asset_type = laptop
    available_asset.first_active_date = first_active
    available_asset.purchase_date = date(2010, 1, 1)
    available_asset.manufacturing_date = date(2008, 1, 1)
    available_asset.in_service_date = date(2009, 1, 1)
    db.commit()

    data = _health(client, auth_headers, available_asset.id)

    assert data["status"] == "HEALTHY"
    assert data["reasons"] == []
    assert data["age_source"] == "FIRST_ACTIVE_DATE"
    assert data["age_date"] == first_active.isoformat()
    assert _money(data["useful_life_years"]) == Decimal("5.00")
    assert data["asset_age_years"] is not None


@pytest.mark.integration
def test_health_age_uses_in_service_then_purchase_for_other_assets(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    printer = AssetType(code="PRINTER", name="Printer", is_active=True, useful_life_years=Decimal("5.00"))
    db.add(printer)
    db.flush()
    in_service = date.today() - timedelta(days=400)
    purchased_on = date(2015, 1, 1)
    available_asset.asset_type = printer
    available_asset.in_service_date = in_service
    available_asset.purchase_date = purchased_on
    available_asset.manufacturing_date = date(2014, 1, 1)
    db.commit()

    commissioned = _health(client, auth_headers, available_asset.id)
    assert commissioned["age_source"] == "IN_SERVICE_DATE"
    assert commissioned["age_date"] == in_service.isoformat()
    assert commissioned["status"] == "HEALTHY"

    available_asset.in_service_date = None
    db.commit()
    purchased = _health(client, auth_headers, available_asset.id)
    assert purchased["age_source"] == "PURCHASE_DATE"
    assert purchased["age_date"] == purchased_on.isoformat()


@pytest.mark.integration
def test_health_ignores_manufacturing_date_when_no_operational_date_exists(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    available_asset.asset_type.useful_life_years = Decimal("5.00")
    available_asset.purchase_date = None
    available_asset.first_active_date = None
    available_asset.in_service_date = None
    available_asset.manufacturing_date = date(2010, 1, 1)
    db.commit()

    data = _health(client, auth_headers, available_asset.id)

    assert data["status"] == "HEALTHY"
    assert data["reasons"] == []
    assert data["asset_age_years"] is None
    assert data["age_source"] is None
    assert data["age_date"] is None


@pytest.mark.integration
def test_future_operational_date_is_rejected_and_zero_useful_life_is_rejected(
    client: TestClient,
    auth_headers: dict,
    asset_type_laptop: AssetType,
    vendor_a,
    db: Session,
):
    from datetime import timedelta

    future = (date.today() + timedelta(days=1)).isoformat()
    created = client.post(
        "/api/assets",
        headers=auth_headers,
        json={
            "asset_type_id": asset_type_laptop.id,
            "vendor_id": vendor_a.id,
            "brand": "Dell",
            "model": "Future",
            "serial_number": "SN-FUTURE-AGE",
            "first_active_date": future,
        },
    )
    assert created.status_code == 422
    assert "future" in created.text.lower()

    zero = client.patch(
        f"/api/assets/types/{asset_type_laptop.id}",
        headers=auth_headers,
        json={"useful_life_years": 0},
    )
    assert zero.status_code == 422

    saved = client.patch(
        f"/api/assets/types/{asset_type_laptop.id}",
        headers=auth_headers,
        json={"useful_life_years": "4.50"},
    )
    assert saved.status_code == 200, saved.text
    assert _money(saved.json()["useful_life_years"]) == Decimal("4.50")
    db.refresh(asset_type_laptop)
    assert asset_type_laptop.useful_life_years == Decimal("4.50")


@pytest.mark.integration
def test_health_of_a_dumped_asset_is_out_of_service(
    client: TestClient, auth_headers: dict, available_asset: Asset
):
    response = client.post(
        "/api/dump",
        headers=auth_headers,
        json={
            "asset_id": available_asset.id,
            "dump_date": date.today().isoformat(),
            "reason": "Beyond Repair",
        },
    )
    assert response.status_code in (200, 201), response.text

    data = _health(client, auth_headers, available_asset.id)

    assert data["status"] == "OUT_OF_SERVICE"
    assert data["reasons"] == ["Asset has been dumped"]
    assert data["indicators"] == []
    assert data["missing_data"] == []


@pytest.mark.integration
def test_health_of_a_lost_asset_is_out_of_service(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    available_asset.status = "LOST"
    db.commit()

    data = _health(client, auth_headers, available_asset.id)

    assert data["status"] == "OUT_OF_SERVICE"
    assert data["reasons"] == ["Asset is marked Lost"]


@pytest.mark.integration
def test_health_counts_completed_repairs_in_the_last_12_months(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    today = date.today()
    available_asset.purchase_cost = Decimal("80000.00")
    db.add_all(
        [
            _completed(available_asset.id, today - timedelta(days=400), "Old", "1000.00"),
            _completed(available_asset.id, today - timedelta(days=200), "Fan", "1000.00"),
            _completed(available_asset.id, today - timedelta(days=30), "Screen", "1000.00"),
            AssetRepair(
                asset_id=available_asset.id,
                repair_date=today - timedelta(days=5),
                problem="Still open",
                repair_cost=Decimal("1000.00"),
                status="In Progress",
            ),
        ]
    )
    db.commit()

    data = _health(client, auth_headers, available_asset.id)

    assert data["repair_count"] == 3
    assert data["recent_repair_count"] == 2
    assert data["status"] == "ATTENTION"
    assert "2 completed repairs in the last 12 months" in data["reasons"]
    assert "3 completed repairs recorded" in data["reasons"]


@pytest.mark.integration
def test_health_reports_completed_repairs_without_cost(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    available_asset.purchase_cost = Decimal("80000.00")
    db.add_all(
        [
            _completed(available_asset.id, date(2024, 3, 1), "Battery", "2000.00"),
            _completed(available_asset.id, date(2024, 6, 1), "Hinge", None),
        ]
    )
    db.commit()

    data = _health(client, auth_headers, available_asset.id)

    assert data["repair_count"] == 2
    assert data["repairs_without_cost"] == 1
    assert _money(data["repair_cost"]) == Decimal("2000.00")


@pytest.mark.integration
def test_health_compares_repair_cost_with_straight_line_current_value(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    today = date.today()
    available_asset.purchase_cost = Decimal("80000.00")
    available_asset.purchase_date = today - relativedelta(years=3)
    available_asset.asset_type.useful_life_years = Decimal("5.00")
    db.add(_completed(available_asset.id, today - timedelta(days=500), "Board", "18000.00"))
    db.commit()

    data = _health(client, auth_headers, available_asset.id)

    # 80,000 less 95% spread over 5 years, 3 years used: about 34,400.
    assert Decimal("34300.00") <= _money(data["current_value"]) <= Decimal("34500.00")
    assert any(reason.endswith("% of current value") for reason in data["reasons"])
    assert any(item["rule"] == "repair_value" for item in data["indicators"])
