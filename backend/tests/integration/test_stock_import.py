"""Adding the stock count: one asset per counted unit, no serial numbers, never twice."""

from __future__ import annotations

from collections import Counter
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.models.asset import Asset, AssetHistory, AssetSpecification, AssetType
from app.seed import ASSET_TYPES, _new_asset_type
from app.services.history import append_history
from app.services.stock_import import (
    StockCountError,
    apply_stock_count,
    plan_stock_count,
    undo_stock_count,
)


@pytest.fixture
def seeded_types(db: Session) -> None:
    """The asset types startup seeds on the company database."""
    for code, name in ASSET_TYPES:
        db.add(_new_asset_type(code, name))
    db.commit()


@pytest.fixture
def existing_mouse(db: Session, seeded_types: None) -> Asset:
    mouse_type = db.query(AssetType).filter_by(code="MOUSE").one()
    asset = Asset(
        asset_code="AST-MOUSE-00003",
        asset_type_id=mouse_type.id,
        brand="Logitech",
        model="M331",
        serial_number="SN-MOUSE-3",
        purchase_date=date(2025, 1, 10),
        status="AVAILABLE",
        condition="Refurbished",
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return asset


def _specs(db: Session, assets: list[Asset]) -> dict[int, AssetSpecification]:
    rows = db.query(AssetSpecification).filter(AssetSpecification.asset_id.in_([a.id for a in assets])).all()
    return {row.asset_id: row for row in rows}


@pytest.mark.integration
def test_preview_changes_nothing(db: Session, existing_mouse: Asset):
    plan = plan_stock_count(db)

    assert plan.ready
    assert plan.problems == []
    assert plan.total == 151
    mouse_lines = [p for p in plan.lines if p.asset_type.code == "MOUSE"]
    assert [p.already_in_app for p in mouse_lines] == [1, 1]
    assert db.query(Asset).count() == 1


@pytest.mark.integration
def test_apply_adds_every_unit_with_a_normal_code_new_condition_and_no_serial(
    db: Session, existing_mouse: Asset
):
    types_before = db.query(AssetType).count()

    created = apply_stock_count(db, plan_stock_count(db))

    assert len(created) == 151
    db.expire_all()
    added = db.query(Asset).filter(Asset.id != existing_mouse.id).all()
    assert len(added) == 151
    assert {(a.serial_number, a.condition, a.status) for a in added} == {(None, "New", "AVAILABLE")}
    assert db.query(AssetType).count() == types_before

    mice = sorted((a for a in added if a.asset_code.startswith("AST-MOUSE-")), key=lambda a: a.asset_code)
    assert [a.asset_code for a in mice] == [f"AST-MOUSE-{n:05d}" for n in range(4, 10)]
    specs = _specs(db, mice)
    assert Counter(specs[a.id].connection_type for a in mice) == {"Wired": 5, "Wireless": 1}

    by_type = Counter(a.asset_type.code for a in added)
    assert by_type["TEL"] == 24
    assert by_type["MOUSE"] == 6
    assert by_type["ADAPTER"] == 2
    assert by_type["CHARGE"] == 3
    assert sorted(a.model for a in added if a.asset_type.code == "ADAPTER") == ["AC 12V", "AC 5V"]
    assert [a.brand for a in added if a.asset_type.code == "CHARGE"].count("Lenovo") == 1
    phone = next(a for a in added if a.asset_type.code == "TEL")
    assert (phone.brand, phone.model) == ("Not recorded", "Not recorded")

    entries = db.query(AssetHistory).filter(AssetHistory.action == "ADDED_TO_INVENTORY").all()
    assert len(entries) == 151
    assert {entry.metadata_json["stock_count"] for entry in entries} == {"stock-count-2026-10"}

    db.refresh(existing_mouse)
    assert (existing_mouse.serial_number, existing_mouse.condition) == ("SN-MOUSE-3", "Refurbished")


@pytest.mark.integration
def test_the_same_count_is_never_added_twice(db: Session, seeded_types: None):
    apply_stock_count(db, plan_stock_count(db))

    again = plan_stock_count(db)

    assert again.already_added == 151
    assert not again.ready
    with pytest.raises(StockCountError):
        apply_stock_count(db, again)
    assert db.query(Asset).count() == 151


@pytest.mark.integration
def test_a_type_the_app_does_not_have_stops_the_whole_import(db: Session, seeded_types: None, tmp_path: Path):
    path = tmp_path / "count.csv"
    path.write_text(
        "sheet_item,type_code,quantity,connection_type\nmouse,MOUSE,5,Wired\nmouse wireless,MOUSEWL,1,\n",
        encoding="utf-8",
    )

    plan = plan_stock_count(db, path)

    assert not plan.ready
    assert "MOUSEWL" in plan.problems[0]
    with pytest.raises(StockCountError):
        apply_stock_count(db, plan)
    assert db.query(Asset).count() == 0


@pytest.mark.integration
def test_undo_removes_only_untouched_assets_from_this_count(db: Session, existing_mouse: Asset):
    created = apply_stock_count(db, plan_stock_count(db))
    edited, assigned = created[0], created[1]
    append_history(db, asset_id=edited.id, action="UPDATED", description="Updated serial number")
    assigned.status = "ASSIGNED"
    db.commit()

    removed, kept = undo_stock_count(db, "stock-count-2026-10")

    assert removed == 149
    assert sorted(a.id for a in kept) == sorted([edited.id, assigned.id])
    db.expire_all()
    assert {a.id for a in db.query(Asset).all()} == {existing_mouse.id, edited.id, assigned.id}


@pytest.mark.integration
def test_command_previews_by_default_then_adds_once(db: Session, seeded_types: None, monkeypatch, capsys):
    from app.import_stock_count import main
    from tests.conftest import TestingSessionLocal

    monkeypatch.setattr("app.import_stock_count.SessionLocal", TestingSessionLocal)

    assert main([]) == 0
    out = capsys.readouterr().out
    assert "Assets to add: 151 in 35 types" in out
    assert "Mouse (MOUSE), connection type Wireless" in out
    assert "Preview only. Nothing was changed." in out
    assert db.query(Asset).count() == 0

    assert main(["--apply"]) == 0
    assert "Done: added 151 asset(s)." in capsys.readouterr().out
    assert main(["--apply"]) == 1
    assert "already added (151 assets)" in capsys.readouterr().out

    assert main(["--undo"]) == 0
    assert "Removed 151 asset(s)" in capsys.readouterr().out
    db.expire_all()
    assert db.query(Asset).count() == 0
