from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook
from sqlalchemy.orm import Session

from app.models.employee import Employee
from app.services.locations import clean_location, sync_assets_held_by

_INVALID_EMAILS = {"", "not yet created", "none", "na", "n/a", "-"}
_DATE_FORMATS = ("%d %b %Y", "%d %B %Y", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y")


def default_workbook_path() -> Path:
    backend_dir = Path(__file__).resolve().parents[2]
    repo_root = backend_dir.parent
    for candidate in (
        backend_dir / "data" / "Active Employee.xlsx",
        repo_root / "Active Employee.xlsx",
        backend_dir / "Active Employee.xlsx",
    ):
        if candidate.is_file():
            return candidate
    return backend_dir / "data" / "Active Employee.xlsx"


def _clean(value: object) -> str:
    return " ".join(str(value).split()).strip() if value is not None else ""


def _parse_date(value: object) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = re.sub(r"(\d+)(st|nd|rd|th)", r"\1", _clean(value), flags=re.I)
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _first_email(*values: object) -> str | None:
    for value in values:
        if value is None:
            continue
        for part in re.split(r"[/;,]", str(value)):
            email = part.strip().lower()
            if email in _INVALID_EMAILS or "@" not in email:
                continue
            if email.startswith("@") or email.endswith("@"):
                continue
            return email
    return None


def rows_from_workbook(path: Path) -> list[dict]:
    wb = load_workbook(path, data_only=True)
    ws = wb[wb.sheetnames[0]]
    rows: list[dict] = []
    for raw in ws.iter_rows(min_row=2, values_only=True):
        _, code, name, joining, work_email, personal_email, designation, department, location = raw[:9]
        code_text = _clean(code)
        name_text = _clean(name)
        if not code_text or not name_text:
            continue
        email = _first_email(work_email, personal_email)
        if not email:
            continue
        rows.append(
            {
                "employee_code": code_text[:50],
                "name": name_text[:255],
                "email": email[:255],
                "department": (_clean(department) or "Technical")[:100],
                "designation": (_clean(designation) or "Staff")[:100],
                "location": (_clean(location) or "Techberry OFFICE")[:100],
                "joining_date": _parse_date(joining),
                "status": "Active",
            }
        )
    return rows


def import_active_employees(db: Session, path: Path | None = None) -> dict[str, int]:
    workbook = path or default_workbook_path()
    if not workbook.is_file():
        return {"inserted": 0, "skipped": 0, "total": 0}

    rows = rows_from_workbook(workbook)
    existing_by_code = {e.employee_code.lower(): e for e in db.query(Employee).all()}
    existing_by_email = {e.email.lower(): e for e in db.query(Employee).all()}
    inserted = 0
    updated = 0
    skipped = 0
    location_changed_ids: list[int] = []
    seen_codes: set[str] = set()
    seen_emails: set[str] = set()

    for row in rows:
        code_key = row["employee_code"].lower()
        email_key = row["email"].lower()
        if code_key in seen_codes or email_key in seen_emails:
            skipped += 1
            continue

        match = existing_by_code.get(code_key) or existing_by_email.get(email_key)
        if match:
            code_owner = existing_by_code.get(code_key)
            email_owner = existing_by_email.get(email_key)
            if code_owner and email_owner and code_owner.id != email_owner.id:
                skipped += 1
                continue
            old_code = match.employee_code.lower()
            old_email = match.email.lower()
            previous_location = clean_location(match.location)
            for key, value in row.items():
                setattr(match, key, value)
            if clean_location(match.location) != previous_location:
                location_changed_ids.append(match.id)
            existing_by_code.pop(old_code, None)
            existing_by_email.pop(old_email, None)
            existing_by_code[code_key] = match
            existing_by_email[email_key] = match
            updated += 1
        else:
            emp = Employee(**row)
            db.add(emp)
            existing_by_code[code_key] = emp
            existing_by_email[email_key] = emp
            inserted += 1

        seen_codes.add(code_key)
        seen_emails.add(email_key)

    if inserted or updated:
        for employee_id in location_changed_ids:
            sync_assets_held_by(db, employee_id)
        db.commit()
    return {"inserted": inserted, "updated": updated, "skipped": skipped, "total": len(rows)}
