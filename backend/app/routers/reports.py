import csv
import io
from datetime import date, timedelta
from typing import Any
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import Date, cast, func
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.deps import require_read
from app.models.asset import Asset, AssetAssignment, AssetRepair, AssignmentMember
from app.models.user import User
from app.models.vendor import Vendor
from app.services.assignment_support import holder_name, team_label
from app.services.labels import format_asset_type_name

router = APIRouter(prefix="/api/reports", tags=["reports"])

XLSX_MEDIA = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
# Dark ink on brand fill so headings stay readable when a viewer drops cell fills.
HEADER_FILL = "7BAAC9"
HEADER_TEXT = "1F3F54"

ALLOWED_PERIODS = ("all", "daily", "weekly", "monthly", "yearly")
PERIOD_LABELS = {
    "all": "All time",
    "daily": "Daily",
    "weekly": "Weekly",
    "monthly": "Monthly",
    "yearly": "Yearly",
}


def _normalize_period(period: str) -> str:
    value = (period or "all").strip().lower()
    if value not in ALLOWED_PERIODS:
        raise HTTPException(
            status_code=400,
            detail="Invalid period. Use all, daily, weekly, monthly, or yearly.",
        )
    return value


def period_start(period: str, today: date | None = None) -> date | None:
    period = _normalize_period(period)
    today = today or date.today()
    if period == "all":
        return None
    if period == "daily":
        return today
    if period == "weekly":
        return today - timedelta(days=today.weekday())
    if period == "monthly":
        return today.replace(day=1)
    return today.replace(month=1, day=1)


def _filter_period(query, column, period: str):
    start = period_start(period)
    if start is None:
        return query
    return query.filter(column.isnot(None), column >= start)


def _asset_event_date():
    return func.coalesce(Asset.purchase_date, cast(Asset.created_at, Date))


def _report_title(base: str, period: str) -> str:
    period = _normalize_period(period)
    if period == "all":
        return base
    return f"{base} ({PERIOD_LABELS[period]})"


def _stem(base: str, period: str) -> str:
    period = _normalize_period(period)
    return base if period == "all" else f"{base}_{period}"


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


def _is_date_header(header: str) -> bool:
    return "date" in header.lower()


def _is_number_header(header: str) -> bool:
    return any(k in header.lower() for k in ("cost", "count", "price", "amount"))


def _typed_cell(value: str, is_date: bool, is_number: bool) -> Any:
    if value == "":
        return None
    if is_date:
        try:
            return date.fromisoformat(value)
        except ValueError:
            return value
    if is_number:
        try:
            return float(value) if "." in value else int(value)
        except ValueError:
            return value
    return value


def _xlsx_bytes(title: str, headers: list[str], rows: list[list[Any]]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31] or "Report"
    ws.append(headers)

    date_cols = {i for i, h in enumerate(headers) if _is_date_header(h)}
    number_cols = {i for i, h in enumerate(headers) if _is_number_header(h)}

    for row in rows:
        ws.append(
            [
                _typed_cell(v, i in date_cols, i in number_cols)
                for i, v in enumerate(_cells(row))
            ]
        )

    header_font = Font(bold=True, color=HEADER_TEXT, name="Calibri", size=11)
    header_fill = PatternFill(fill_type="solid", fgColor=HEADER_FILL)
    header_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
    header_border = Border(
        left=Side(style="thin", color="B7D3E3"),
        right=Side(style="thin", color="B7D3E3"),
        top=Side(style="thin", color="B7D3E3"),
        bottom=Side(style="medium", color=HEADER_TEXT),
    )
    ws.row_dimensions[1].height = 22
    for cell in ws[1]:
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align
        cell.border = header_border

    for i in date_cols:
        for row_cells in ws.iter_rows(min_row=2, min_col=i + 1, max_col=i + 1):
            cell = row_cells[0]
            if isinstance(cell.value, date):
                cell.number_format = "yyyy-mm-dd"
    for i in number_cols:
        for row_cells in ws.iter_rows(min_row=2, min_col=i + 1, max_col=i + 1):
            cell = row_cells[0]
            if isinstance(cell.value, float):
                cell.number_format = "#,##0.00"
            elif isinstance(cell.value, int):
                cell.number_format = "#,##0"

    for col_idx, header in enumerate(headers, start=1):
        max_len = len(header)
        for row in ws.iter_rows(min_row=2, min_col=col_idx, max_col=col_idx):
            max_len = max(max_len, len(str(row[0].value if row[0].value is not None else "")))
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max(12, max_len + 2), 40)

    last_col = get_column_letter(max(len(headers), 1))
    last_row = max(ws.max_row, 1)
    ws.auto_filter.ref = f"A1:{last_col}{last_row}"
    ws.freeze_panes = "A2"
    ws.print_title_rows = "1:1"

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _xlsx_response(
    filename: str, title: str, headers: list[str], rows: list[list[Any]]
) -> StreamingResponse:
    return StreamingResponse(
        io.BytesIO(_xlsx_bytes(title, headers, rows)),
        media_type=XLSX_MEDIA,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _pdf_bytes(title: str, headers: list[str], rows: list[list[Any]]) -> bytes:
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
        textColor=colors.HexColor(f"#{HEADER_TEXT}"),
        backColor=colors.HexColor(f"#{HEADER_FILL}"),
        alignment=1,
        leading=11,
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
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(f"#{HEADER_FILL}")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor(f"#{HEADER_TEXT}")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("BACKGROUND", (0, 1), (-1, -1), colors.white),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#EAF5FA")]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B7D3E3")),
                ("VALIGN", (0, 0), (-1, 0), "MIDDLE"),
                ("VALIGN", (0, 1), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, 0), 7),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 7),
                ("TOPPADDING", (0, 1), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 1), (-1, -1), 4),
            ]
        )
    )

    doc.build([Paragraph(escape(title), heading), Spacer(1, 8), table])
    return buf.getvalue()


def _pdf_response(
    filename: str, title: str, headers: list[str], rows: list[list[Any]]
) -> StreamingResponse:
    return StreamingResponse(
        io.BytesIO(_pdf_bytes(title, headers, rows)),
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
    period: str = Query("all"),
    db: Session = Depends(get_db),
    _: User = Depends(require_read("reports")),
):
    period = _normalize_period(period)
    assets = (
        _filter_period(
            db.query(Asset).options(joinedload(Asset.asset_type), joinedload(Asset.vendor)),
            _asset_event_date(),
            period,
        )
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
                "asset_type": format_asset_type_name(a.asset_type.name),
                "brand": a.brand,
                "model": a.model,
                "serial_number": a.serial_number,
                "vendor": a.vendor.name if a.vendor else "",
                "purchase_date": a.purchase_date.isoformat() if a.purchase_date else "",
                "status": a.status,
                "employee": holder_name(asn) or "",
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
    exported = _export(
        format,
        _stem("complete_assets", period),
        _report_title("Complete Asset Report", period),
        headers,
        table_rows,
    )
    if exported is not None:
        return exported
    return rows_data


@router.get("/employee-assets")
def employee_asset_report(
    format: str = Query("json"),
    period: str = Query("all"),
    db: Session = Depends(get_db),
    _: User = Depends(require_read("reports")),
):
    period = _normalize_period(period)
    asns = (
        _filter_period(
            db.query(AssetAssignment)
            .options(
                joinedload(AssetAssignment.asset).joinedload(Asset.asset_type),
                joinedload(AssetAssignment.employee),
                joinedload(AssetAssignment.members).joinedload(AssignmentMember.employee),
            )
            .filter(AssetAssignment.returned_date.is_(None)),
            AssetAssignment.assigned_date,
            period,
        )
        .order_by(AssetAssignment.assigned_date)
        .all()
    )
    rows_data = []
    for a in asns:
        if a.assignment_kind == "team" and a.team_department:
            for member in a.members:
                emp = member.employee
                if not emp:
                    continue
                rows_data.append(
                    {
                        "employee_code": emp.employee_code,
                        "employee_name": emp.name,
                        "department": emp.department,
                        "asset_code": a.asset.asset_code,
                        "asset_type": format_asset_type_name(a.asset.asset_type.name),
                        "assigned_date": a.assigned_date.isoformat(),
                        "assignment_type": team_label(a.team_department),
                    }
                )
        elif a.employee:
            rows_data.append(
                {
                    "employee_code": a.employee.employee_code,
                    "employee_name": a.employee.name,
                    "department": a.employee.department,
                    "asset_code": a.asset.asset_code,
                    "asset_type": format_asset_type_name(a.asset.asset_type.name),
                    "assigned_date": a.assigned_date.isoformat(),
                    "assignment_type": "Individual",
                }
            )
    rows_data.sort(key=lambda r: (r["employee_name"], r["asset_code"]))
    headers = [
        "Employee Code",
        "Employee Name",
        "Department",
        "Asset ID",
        "Asset Type",
        "Assigned Date",
        "Assignment Type",
    ]
    table_rows = [
        [
            r["employee_code"],
            r["employee_name"],
            r["department"],
            r["asset_code"],
            r["asset_type"],
            r["assigned_date"],
            r["assignment_type"],
        ]
        for r in rows_data
    ]
    exported = _export(
        format,
        _stem("employee_assets", period),
        _report_title("Employee Asset Report", period),
        headers,
        table_rows,
    )
    if exported is not None:
        return exported
    return rows_data


@router.get("/team-assets")
def team_asset_report(
    format: str = Query("json"),
    period: str = Query("all"),
    db: Session = Depends(get_db),
    _: User = Depends(require_read("reports")),
):
    period = _normalize_period(period)
    asns = (
        _filter_period(
            db.query(AssetAssignment)
            .options(
                joinedload(AssetAssignment.asset).joinedload(Asset.asset_type),
                joinedload(AssetAssignment.members).joinedload(AssignmentMember.employee),
            )
            .filter(
                AssetAssignment.returned_date.is_(None),
                AssetAssignment.assignment_kind == "team",
            ),
            AssetAssignment.assigned_date,
            period,
        )
        .order_by(AssetAssignment.assigned_date)
        .all()
    )
    rows_data = []
    for a in asns:
        if not a.team_department:
            continue
        members = sorted(m.employee.name for m in a.members if m.employee)
        rows_data.append(
            {
                "team": a.team_department,
                "asset_code": a.asset.asset_code,
                "asset_type": format_asset_type_name(a.asset.asset_type.name),
                "members": ", ".join(members),
                "member_count": len(members),
                "assigned_date": a.assigned_date.isoformat(),
            }
        )
    rows_data.sort(key=lambda r: (r["team"], r["asset_code"]))
    headers = ["Team", "Asset ID", "Asset Type", "Members", "Member Count", "Assigned Date"]
    table_rows = [
        [
            r["team"],
            r["asset_code"],
            r["asset_type"],
            r["members"],
            r["member_count"],
            r["assigned_date"],
        ]
        for r in rows_data
    ]
    exported = _export(
        format,
        _stem("team_assets", period),
        _report_title("Team Asset Report", period),
        headers,
        table_rows,
    )
    if exported is not None:
        return exported
    return rows_data


@router.get("/vendor-assets")
def vendor_asset_report(
    format: str = Query("json"),
    period: str = Query("all"),
    db: Session = Depends(get_db),
    _: User = Depends(require_read("reports")),
):
    period = _normalize_period(period)
    assets = (
        _filter_period(
            db.query(Asset)
            .options(joinedload(Asset.asset_type), joinedload(Asset.vendor))
            .filter(Asset.vendor_id.isnot(None))
            .join(Vendor),
            _asset_event_date(),
            period,
        )
        .order_by(Vendor.name)
        .all()
    )
    rows_data = [
        {
            "vendor": a.vendor.name if a.vendor else "",
            "asset_code": a.asset_code,
                "asset_type": format_asset_type_name(a.asset_type.name),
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
    exported = _export(
        format,
        _stem("vendor_assets", period),
        _report_title("Vendor Asset Report", period),
        headers,
        table_rows,
    )
    if exported is not None:
        return exported
    return rows_data


@router.get("/repairs")
def repair_report(
    format: str = Query("json"),
    period: str = Query("all"),
    db: Session = Depends(get_db),
    _: User = Depends(require_read("reports")),
):
    period = _normalize_period(period)
    repairs = (
        _filter_period(
            db.query(AssetRepair).options(joinedload(AssetRepair.asset)),
            AssetRepair.repair_date,
            period,
        )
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
                "employee": holder_name(asn) or "",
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
    exported = _export(
        format,
        _stem("repairs", period),
        _report_title("Repair Report", period),
        headers,
        table_rows,
    )
    if exported is not None:
        return exported
    return rows_data


@router.get("/dumped")
def dumped_report(
    format: str = Query("json"),
    period: str = Query("all"),
    db: Session = Depends(get_db),
    _: User = Depends(require_read("reports")),
):
    period = _normalize_period(period)
    assets = (
        _filter_period(
            db.query(Asset)
            .options(joinedload(Asset.asset_type))
            .filter(Asset.status == "DUMPED"),
            Asset.dumped_at,
            period,
        )
        .order_by(Asset.asset_code)
        .all()
    )
    rows_data = []
    for a in assets:
        rows_data.append(
            {
                "asset_code": a.asset_code,
                "asset_type": format_asset_type_name(a.asset_type.name),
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
    exported = _export(
        format,
        _stem("dumped_assets", period),
        _report_title("Dumped Asset Report", period),
        headers,
        table_rows,
    )
    if exported is not None:
        return exported
    return rows_data
