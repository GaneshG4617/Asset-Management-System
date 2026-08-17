import csv
import io
from typing import Any
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.deps import require_read
from app.models.asset import Asset, AssetAssignment, AssetRepair
from app.models.employee import Employee
from app.models.user import User
from app.models.vendor import Vendor

router = APIRouter(prefix="/api/reports", tags=["reports"])

XLSX_MEDIA = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _cells(values: list[Any]) -> list[str]:
    return ["" if v is None else str(v) for v in values]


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


def _xlsx_response(
    filename: str, title: str, headers: list[str], rows: list[list[Any]]
) -> StreamingResponse:
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31] or "Report"
    ws.append(headers)
    for row in rows:
        ws.append(_cells(row))

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="7BAAC9")
    header_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for cell in ws[1]:
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align

    for col_idx, header in enumerate(headers, start=1):
        max_len = len(header)
        for row in ws.iter_rows(min_row=2, min_col=col_idx, max_col=col_idx):
            max_len = max(max_len, len(str(row[0].value or "")))
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max(12, max_len + 2), 40)

    ws.auto_filter.ref = ws.dimensions
    ws.freeze_panes = "A2"

    buf = io.BytesIO()
    wb.save(buf)
    return StreamingResponse(
        io.BytesIO(buf.getvalue()),
        media_type=XLSX_MEDIA,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _pdf_response(
    filename: str, title: str, headers: list[str], rows: list[list[Any]]
) -> StreamingResponse:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=14 * mm,
        bottomMargin=12 * mm,
        title=title,
    )
    styles = getSampleStyleSheet()
    heading = ParagraphStyle(
        "ReportTitle",
        parent=styles["Heading1"],
        fontSize=14,
        textColor=colors.HexColor("#1F3F54"),
        spaceAfter=0,
    )
    cell_style = ParagraphStyle(
        "ReportCell",
        fontName="Helvetica",
        fontSize=8,
        leading=10,
        textColor=colors.HexColor("#1F3F54"),
    )
    header_style = ParagraphStyle(
        "ReportHeader",
        parent=cell_style,
        fontName="Helvetica-Bold",
        textColor=colors.white,
    )

    def cell(text: Any, style: ParagraphStyle) -> Paragraph:
        return Paragraph(escape(_cells([text])[0]) or "&nbsp;", style)

    data = [[cell(h, header_style) for h in headers]]
    for row in rows:
        data.append([cell(v, cell_style) for v in row])

    available = landscape(A4)[0] - 24 * mm
    col_widths = [available / max(len(headers), 1)] * len(headers)
    table = Table(data, colWidths=col_widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#7BAAC9")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("BACKGROUND", (0, 1), (-1, -1), colors.white),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#EAF5FA")]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B7D3E3")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )

    doc.build([Paragraph(escape(title), heading), Spacer(1, 8), table])
    return StreamingResponse(
        io.BytesIO(buf.getvalue()),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _export(
    fmt: str,
    stem: str,
    title: str,
    headers: list[str],
    rows: list[list[Any]],
) -> StreamingResponse | None:
    fmt = (fmt or "json").strip().lower()
    if fmt == "json":
        return None
    if fmt == "csv":
        return _csv_response(f"{stem}.csv", headers, rows)
    if fmt in {"xlsx", "excel"}:
        return _xlsx_response(f"{stem}.xlsx", title, headers, rows)
    if fmt == "pdf":
        return _pdf_response(f"{stem}.pdf", title, headers, rows)
    raise HTTPException(status_code=400, detail="Unsupported format. Use json, csv, xlsx, or pdf.")


@router.get("/complete-assets")
def complete_asset_report(
    format: str = Query("json"),
    db: Session = Depends(get_db),
    _: User = Depends(require_read("reports")),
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
    headers = [
        "Asset ID",
        "Asset Type",
        "Brand",
        "Model",
        "Serial Number",
        "Vendor",
        "Purchase Date",
        "Status",
        "Employee",
    ]
    table_rows = [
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
    ]
    exported = _export(format, "complete_assets", "Complete Asset Report", headers, table_rows)
    if exported is not None:
        return exported
    return rows_data


@router.get("/employee-assets")
def employee_asset_report(
    format: str = Query("json"),
    db: Session = Depends(get_db),
    _: User = Depends(require_read("reports")),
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
    headers = ["Employee Code", "Employee Name", "Department", "Asset ID", "Asset Type", "Assigned Date"]
    table_rows = [
        [
            r["employee_code"],
            r["employee_name"],
            r["department"],
            r["asset_code"],
            r["asset_type"],
            r["assigned_date"],
        ]
        for r in rows_data
    ]
    exported = _export(format, "employee_assets", "Employee Asset Report", headers, table_rows)
    if exported is not None:
        return exported
    return rows_data


@router.get("/vendor-assets")
def vendor_asset_report(
    format: str = Query("json"),
    db: Session = Depends(get_db),
    _: User = Depends(require_read("reports")),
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
    headers = ["Vendor", "Asset ID", "Asset Type", "Purchase Date", "Purchase Cost"]
    table_rows = [
        [r["vendor"], r["asset_code"], r["asset_type"], r["purchase_date"], r["purchase_cost"]]
        for r in rows_data
    ]
    exported = _export(format, "vendor_assets", "Vendor Asset Report", headers, table_rows)
    if exported is not None:
        return exported
    return rows_data


@router.get("/repairs")
def repair_report(
    format: str = Query("json"),
    db: Session = Depends(get_db),
    _: User = Depends(require_read("reports")),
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
    headers = ["Asset", "Employee", "Problem", "Repair Date", "Repair Cost", "Status"]
    table_rows = [
        [
            r["asset_code"],
            r["employee"],
            r["problem"],
            r["repair_date"],
            r["repair_cost"],
            r["status"],
        ]
        for r in rows_data
    ]
    exported = _export(format, "repairs", "Repair Report", headers, table_rows)
    if exported is not None:
        return exported
    return rows_data


@router.get("/dumped")
def dumped_report(
    format: str = Query("json"),
    db: Session = Depends(get_db),
    _: User = Depends(require_read("reports")),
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
    headers = ["Asset", "Type", "Purchase Date", "Purchase Cost", "Dump Date", "Dump Reason"]
    table_rows = [
        [
            r["asset_code"],
            r["asset_type"],
            r["purchase_date"],
            r["purchase_cost"],
            r["dump_date"],
            r["dump_reason"],
        ]
        for r in rows_data
    ]
    exported = _export(format, "dumped_assets", "Dumped Asset Report", headers, table_rows)
    if exported is not None:
        return exported
    return rows_data
