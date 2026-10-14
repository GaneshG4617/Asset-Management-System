"""Add employees from the HR spreadsheet. Preview by default; --apply writes.

From the backend folder:

    .venv/Scripts/python -m app.import_employees                 # preview
    .venv/Scripts/python -m app.import_employees --apply         # add new employees
    .venv/Scripts/python -m app.import_employees --file "D:/HR/Active Employee.xlsx"

Existing employees are never changed (status, department, location, ...); only a
missing joining date is filled. Differences are listed for a person to review.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.core.database import SessionLocal
from app.services.employee_import import apply_employee_import, default_workbook_path, plan_employee_import


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--file", type=Path, help="spreadsheet path (default: backend/data/Active Employee.xlsx)")
    parser.add_argument("--apply", action="store_true", help="add the new employees (otherwise preview only)")
    args = parser.parse_args(argv)

    db = SessionLocal()
    try:
        plan = plan_employee_import(db, args.file)
        if not plan.found:
            print(f"No spreadsheet found at {args.file or default_workbook_path()}")
            return 1

        print(f"Spreadsheet: {plan.workbook}")
        print(f"New employees to add: {len(plan.to_add)}")
        for row in plan.to_add:
            print(f"  + {row['employee_code']}  {row['name']}  <{row['email']}>  {row['department']}")
        print(f"Missing joining dates to fill: {len(plan.joining_dates)}")
        for employee, joining in plan.joining_dates:
            print(f"  ~ {employee.employee_code}  {employee.name}: {joining.isoformat()}")
        print(f"Already in the app, left as they are: {plan.unchanged + len(plan.joining_dates)}")
        if plan.differences:
            print(f"Differences (the app's value is kept; change it in the app if the sheet is right): {len(plan.differences)}")
            for employee, key, app_value, sheet_value in plan.differences:
                print(f"  ! {employee.employee_code}  {employee.name}  {key}: app '{app_value}' / sheet '{sheet_value}'")
        if plan.skipped:
            print(f"Rows skipped: {len(plan.skipped)}")
            for reason in plan.skipped:
                print(f"  - {reason}")

        if not args.apply:
            print("\nPreview only. Nothing was changed. Run again with --apply to add the new employees.")
            return 0
        result = apply_employee_import(db, plan)
        print(f"\nDone: added {result['added']} employee(s), filled {result['joining_dates']} joining date(s).")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
