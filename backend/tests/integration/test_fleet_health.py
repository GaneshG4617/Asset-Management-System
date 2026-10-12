"""Health across many assets: list column and filter, dashboard, report, type settings."""

from __future__ import annotations

import csv
import io
from datetime import date
from decimal import Decimal

import pytest
from dateutil.relativedelta import relativedelta
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.asset import Asset, AssetRepair, AssetType


def _list(client: TestClient, headers: dict, **params) -> list[dict]:
    response = client.get("/api/assets", headers=headers, params=params)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def mixed_fleet(
    db: Session, available_asset: Asset, monitor_asset: Asset, mouse_asset: Asset, laptop_asset: Asset
) -> dict[str, Asset]:
    """available: healthy, monitor: attention, mouse: critical, laptop: lost."""
    monitor_asset.condition = "Damaged"
    mouse_asset.condition = "Beyond Repair"
    laptop_asset.status = "LOST"
    laptop_asset.lost_at = date(2026, 1, 1)
    laptop_asset.lost_reason = "Stolen"
    db.commit()
    return {
        "healthy": available_asset,
        "attention": monitor_asset,
        "critical": mouse_asset,
        "lost": laptop_asset,
    }


@pytest.mark.integration
def test_asset_list_includes_health_and_first_reason(
    client: TestClient, auth_headers: dict, mixed_fleet: dict[str, Asset]
):
    rows = {row["id"]: row for row in _list(client, auth_headers)}

    assert rows[mixed_fleet["healthy"].id]["health_status"] == "HEALTHY"
    assert rows[mixed_fleet["attention"].id]["health_status"] == "ATTENTION"
    assert rows[mixed_fleet["attention"].id]["health_reason"] == "Asset condition is Damaged"
    assert rows[mixed_fleet["critical"].id]["health_status"] == "CRITICAL"
    assert rows[mixed_fleet["lost"].id]["health_status"] == "OUT_OF_SERVICE"
    assert rows[mixed_fleet["lost"].id]["health_reason"] == "Asset is marked Lost"


@pytest.mark.integration
def test_asset_list_filters_by_health(
    client: TestClient, auth_headers: dict, mixed_fleet: dict[str, Asset]
):
    critical = _list(client, auth_headers, health="CRITICAL")
    attention = _list(client, auth_headers, health="attention")
    out = _list(client, auth_headers, health="OUT_OF_SERVICE")

    assert [row["id"] for row in critical] == [mixed_fleet["critical"].id]
    assert [row["id"] for row in attention] == [mixed_fleet["attention"].id]
    assert [row["id"] for row in out] == [mixed_fleet["lost"].id]

    combined = _list(client, auth_headers, health="CRITICAL", status="AVAILABLE")
    assert [row["id"] for row in combined] == [mixed_fleet["critical"].id]


@pytest.mark.integration
def test_asset_list_rejects_an_unknown_health_filter(client: TestClient, auth_headers: dict):
    response = client.get("/api/assets", headers=auth_headers, params={"health": "BROKEN"})
    assert response.status_code == 400


@pytest.mark.integration
def test_dashboard_counts_health_and_lists_critical_first(
    client: TestClient, auth_headers: dict, mixed_fleet: dict[str, Asset]
):
    response = client.get("/api/dashboard", headers=auth_headers)
    assert response.status_code == 200, response.text
    data = response.json()

    assert data["health_counts"] == {
        "healthy": 1,
        "attention": 1,
        "critical": 1,
        "out_of_service": 1,
    }
    flagged = data["needs_attention"]
    assert [item["asset_id"] for item in flagged] == [
        mixed_fleet["critical"].id,
        mixed_fleet["attention"].id,
    ]
    assert flagged[0]["health_status"] == "CRITICAL"
    assert flagged[0]["reason"] == "Asset is marked Beyond Repair"
    assert flagged[0]["asset_code"] == mixed_fleet["critical"].asset_code


@pytest.mark.integration
def test_dashboard_needs_attention_is_limited_and_ordered_by_code(
    client: TestClient, auth_headers: dict, db: Session, asset_type_monitor: AssetType
):
    for index in range(10, 0, -1):
        db.add(
            Asset(
                asset_code=f"AST-MON-{index:05d}",
                asset_type_id=asset_type_monitor.id,
                brand="Dell",
                model="P2422H",
                serial_number=f"SN-FLEET-{index}",
                status="AVAILABLE",
                condition="Damaged",
            )
        )
    db.commit()

    flagged = client.get("/api/dashboard", headers=auth_headers).json()["needs_attention"]

    assert len(flagged) == 8
    assert [item["asset_code"] for item in flagged] == [f"AST-MON-{i:05d}" for i in range(1, 9)]


@pytest.mark.integration
def test_dashboard_with_no_assets_has_empty_health(client: TestClient, auth_headers: dict):
    data = client.get("/api/dashboard", headers=auth_headers).json()

    assert data["health_counts"] == {"healthy": 0, "attention": 0, "critical": 0, "out_of_service": 0}
    assert data["needs_attention"] == []


@pytest.mark.integration
def test_complete_asset_report_includes_cost_value_and_health(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    today = date.today()
    available_asset.purchase_cost = Decimal("80000.00")
    available_asset.purchase_date = today - relativedelta(years=3)
    available_asset.asset_type.useful_life_years = Decimal("5.00")
    db.add(
        AssetRepair(
            asset_id=available_asset.id,
            repair_date=date(2024, 1, 1),
            problem="Board",
            repair_cost=Decimal("30000.00"),
            status="Completed",
            returned_date=date(2024, 1, 2),
        )
    )
    db.commit()

    rows = client.get("/api/reports/complete-assets", headers=auth_headers).json()
    row = next(item for item in rows if item["asset_code"] == available_asset.asset_code)
    assert row["purchase_cost"] == "80000.00"
    assert Decimal("34300.00") <= Decimal(row["current_value"]) <= Decimal("34500.00")
    assert row["health"] == "Attention"

    exported = client.get(
        "/api/reports/complete-assets", headers=auth_headers, params={"format": "csv"}
    )
    assert exported.status_code == 200
    reader = csv.reader(io.StringIO(exported.content.decode("utf-8-sig")))
    lines = [line for line in reader if line]
    header = next(line for line in lines if "Asset ID" in line)
    for column in ("Purchase Cost", "Current Value", "Health"):
        assert column in header
    data_row = next(line for line in lines if available_asset.asset_code in line)
    assert data_row[header.index("Health")] == "Attention"
    assert data_row[header.index("Purchase Cost")] == "80000.00"

    xlsx = client.get(
        "/api/reports/complete-assets", headers=auth_headers, params={"format": "xlsx"}
    )
    assert xlsx.status_code == 200


@pytest.mark.integration
def test_report_leaves_current_value_blank_when_it_cannot_be_worked_out(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    available_asset.purchase_cost = None
    db.commit()

    rows = client.get("/api/reports/complete-assets", headers=auth_headers).json()
    row = next(item for item in rows if item["asset_code"] == available_asset.asset_code)
    assert row["purchase_cost"] == ""
    assert row["current_value"] == ""


@pytest.mark.integration
def test_type_update_is_partial(
    client: TestClient, auth_headers: dict, asset_type_laptop: AssetType, db: Session
):
    url = f"/api/assets/types/{asset_type_laptop.id}"

    set_life = client.patch(url, headers=auth_headers, json={"useful_life_years": "5"})
    assert set_life.status_code == 200, set_life.text
    assert set_life.json()["track_lifecycle"] is True

    tracking_off = client.patch(url, headers=auth_headers, json={"track_lifecycle": False})
    assert tracking_off.status_code == 200, tracking_off.text
    assert tracking_off.json()["track_lifecycle"] is False
    assert Decimal(str(tracking_off.json()["useful_life_years"])) == Decimal("5.00")

    clear_life = client.patch(url, headers=auth_headers, json={"useful_life_years": None})
    assert clear_life.status_code == 200
    assert clear_life.json()["useful_life_years"] is None
    assert clear_life.json()["track_lifecycle"] is False

    null_tracking = client.patch(url, headers=auth_headers, json={"track_lifecycle": None})
    assert null_tracking.status_code == 422

    types = client.get("/api/assets/types", headers=auth_headers).json()
    listed = next(item for item in types if item["id"] == asset_type_laptop.id)
    assert listed["track_lifecycle"] is False


@pytest.mark.integration
def test_untracked_type_skips_age_checks_in_health(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    available_asset.purchase_cost = Decimal("80000.00")
    available_asset.purchase_date = date(2015, 1, 1)
    available_asset.asset_type.useful_life_years = Decimal("5.00")
    db.commit()

    tracked = client.get(f"/api/assets/{available_asset.id}/health", headers=auth_headers).json()
    assert tracked["status"] == "CRITICAL"
    assert tracked["lifecycle_tracked"] is True

    client.patch(
        f"/api/assets/types/{available_asset.asset_type_id}",
        headers=auth_headers,
        json={"track_lifecycle": False},
    )
    untracked = client.get(f"/api/assets/{available_asset.id}/health", headers=auth_headers).json()
    assert untracked["status"] == "HEALTHY"
    assert untracked["lifecycle_tracked"] is False
    assert untracked["current_value"] is None
    assert untracked["missing_data"] == []
    assert untracked["summary"] == "No significant health issues detected."


@pytest.mark.integration
def test_changing_a_type_records_health_for_its_assets(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    from app.models.asset import AssetHistory
    from app.services.asset_health import sync_asset_health

    available_asset.purchase_date = date(2015, 1, 1)
    db.commit()
    sync_asset_health(db, [available_asset.id])

    response = client.patch(
        f"/api/assets/types/{available_asset.asset_type_id}",
        headers=auth_headers,
        json={"useful_life_years": "5"},
    )
    assert response.status_code == 200

    entry = (
        db.query(AssetHistory)
        .filter(AssetHistory.asset_id == available_asset.id, AssetHistory.action == "HEALTH_CHANGED")
        .one()
    )
    assert entry.metadata_json["to"] == "CRITICAL"
    assert entry.performed_by == "Admin User"


@pytest.mark.integration
def test_list_and_dashboard_show_the_reason_that_sets_the_level(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    available_asset.condition = "Damaged"
    db.add_all(
        [
            AssetRepair(
                asset_id=available_asset.id,
                repair_date=date(2023, 1, day),
                problem=f"Repair {day}",
                repair_cost=Decimal("100.00"),
                status="Completed",
                returned_date=date(2023, 1, day),
            )
            for day in range(1, 6)
        ]
    )
    db.commit()

    row = _list(client, auth_headers)[0]
    flagged = client.get("/api/dashboard", headers=auth_headers).json()["needs_attention"][0]

    assert row["health_status"] == "CRITICAL"
    assert row["health_reason"] == "5 completed repairs recorded"
    assert flagged["reason"] == "5 completed repairs recorded"

