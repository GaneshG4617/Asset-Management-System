import csv
import io
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.asset import Asset, AssetAssignment, AssetRepair
from app.models.employee import Employee
from app.models.user import User
from app.models.vendor import Vendor

router = APIRouter(prefix="/api/reports", tags=["reports"])


def _csv_response(filename: str, headers: list[str], rows: list[list[Any]]) -> StreamingResponse:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    writer.writerows(rows)
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/complete-assets")
def complete_asset_report(
    format: str = Query("json"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    assets = (
        db.query(Asset)
        .options(joinedload(Asset.asset_type), joinedload(Asset.vendor))
        .order_by(Asset.asset_code)
        .all()
    )
    rows_data = []
    for a in assets:
        asn = (
            db.query(AssetAssignment)
            .options(joinedload(AssetAssignment.employee))
            .filter(AssetAssignment.asset_id == a.id, AssetAssignment.returned_date.is_(None))
            .first()
        )
        rows_data.append(
            {
                "asset_code": a.asset_code,
                "asset_type": a.asset_type.name,
                "brand": a.brand,
                "model": a.model,
                "serial_number": a.serial_number,
                "vendor": a.vendor.name if a.vendor else "",
                "purchase_date": a.purchase_date.isoformat() if a.purchase_date else "",
                "status": a.status,
                "employee": asn.employee.name if asn else "",
            }
        )
    if format == "csv":
        return _csv_response(
            "complete_assets.csv",
            [
                "Asset ID",
                "Asset Type",
                "Brand",
                "Model",
                "Serial Number",
                "Vendor",
                "Purchase Date",
                "Status",
                "Employee",
            ],
            [
                [
                    r["asset_code"],
                    r["asset_type"],
                    r["brand"],
                    r["model"],
                    r["serial_number"],
                    r["vendor"],
                    r["purchase_date"],
                    r["status"],
                    r["employee"],
                ]
                for r in rows_data
            ],
        )
    return rows_data


@router.get("/employee-assets")
def employee_asset_report(
    format: str = Query("json"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    asns = (
        db.query(AssetAssignment)
        .join(Employee)
        .options(
            joinedload(AssetAssignment.asset).joinedload(Asset.asset_type),
            joinedload(AssetAssignment.employee),
        )
        .filter(AssetAssignment.returned_date.is_(None))
        .order_by(Employee.name)
        .all()
    )
    rows_data = [
        {
            "employee_code": a.employee.employee_code,
            "employee_name": a.employee.name,
            "department": a.employee.department,
            "asset_code": a.asset.asset_code,
            "asset_type": a.asset.asset_type.name,
            "assigned_date": a.assigned_date.isoformat(),
        }
        for a in asns
    ]
    if format == "csv":
        return _csv_response(
            "employee_assets.csv",
            ["Employee Code", "Employee Name", "Department", "Asset ID", "Asset Type", "Assigned Date"],
            [
                [
                    r["employee_code"],
                    r["employee_name"],
                    r["department"],
                    r["asset_code"],
                    r["asset_type"],
                    r["assigned_date"],
                ]
                for r in rows_data
            ],
        )
    return rows_data


@router.get("/vendor-assets")
def vendor_asset_report(
    format: str = Query("json"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    assets = (
        db.query(Asset)
        .options(joinedload(Asset.asset_type), joinedload(Asset.vendor))
        .filter(Asset.vendor_id.isnot(None))
        .join(Vendor)
        .order_by(Vendor.name)
        .all()
    )
    rows_data = [
        {
            "vendor": a.vendor.name if a.vendor else "",
            "asset_code": a.asset_code,
            "asset_type": a.asset_type.name,
            "purchase_date": a.purchase_date.isoformat() if a.purchase_date else "",
            "purchase_cost": str(a.purchase_cost) if a.purchase_cost is not None else "",
        }
        for a in assets
    ]
    if format == "csv":
        return _csv_response(
            "vendor_assets.csv",
            ["Vendor", "Asset ID", "Asset Type", "Purchase Date", "Purchase Cost"],
            [
                [r["vendor"], r["asset_code"], r["asset_type"], r["purchase_date"], r["purchase_cost"]]
                for r in rows_data
            ],
        )
    return rows_data


@router.get("/repairs")
def repair_report(
    format: str = Query("json"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    repairs = (
        db.query(AssetRepair)
        .options(joinedload(AssetRepair.asset))
        .order_by(AssetRepair.repair_date.desc())
        .all()
    )
    rows_data = []
    for r in repairs:
        asn = (
            db.query(AssetAssignment)
            .options(joinedload(AssetAssignment.employee))
            .filter(AssetAssignment.asset_id == r.asset_id, AssetAssignment.returned_date.is_(None))
            .first()
        )
        rows_data.append(
            {
                "asset_code": r.asset.asset_code,
                "employee": asn.employee.name if asn else "",
                "problem": r.problem,
                "repair_date": r.repair_date.isoformat(),
                "repair_cost": str(r.repair_cost) if r.repair_cost is not None else "",
                "status": r.status,
            }
        )
    if format == "csv":
        return _csv_response(
            "repairs.csv",
            ["Asset", "Employee", "Problem", "Repair Date", "Repair Cost", "Status"],
            [
                [
                    r["asset_code"],
                    r["employee"],
                    r["problem"],
                    r["repair_date"],
                    r["repair_cost"],
                    r["status"],
                ]
                for r in rows_data
            ],
        )
    return rows_data


@router.get("/dumped")
def dumped_report(
    format: str = Query("json"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    assets = (
        db.query(Asset)
        .options(joinedload(Asset.asset_type))
        .filter(Asset.status == "DUMPED")
        .order_by(Asset.asset_code)
        .all()
    )
    rows_data = []
    for a in assets:
        rows_data.append(
            {
                "asset_code": a.asset_code,
                "asset_type": a.asset_type.name,
                "purchase_date": a.purchase_date.isoformat() if a.purchase_date else "",
                "purchase_cost": str(a.purchase_cost) if a.purchase_cost is not None else "",
                "dump_date": a.dumped_at.isoformat() if a.dumped_at else "",
                "dump_reason": a.dump_reason or "",
            }
        )
    if format == "csv":
        return _csv_response(
            "dumped_assets.csv",
            ["Asset", "Type", "Purchase Date", "Purchase Cost", "Dump Date", "Dump Reason"],
            [
                [
                    r["asset_code"],
                    r["asset_type"],
                    r["purchase_date"],
                    r["purchase_cost"],
                    r["dump_date"],
                    r["dump_reason"],
                ]
                for r in rows_data
            ],
        )
    return rows_data
