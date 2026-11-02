"""Add assets from a stock count file. Preview by default; --apply writes.

From the backend folder:

    .venv/Scripts/python -m app.import_stock_count                 # preview
    .venv/Scripts/python -m app.import_stock_count --apply         # add the assets
    .venv/Scripts/python -m app.import_stock_count --undo          # remove the ones nobody used or edited
    .venv/Scripts/python -m app.import_stock_count --file data/stock-count-2027-01.csv

Each counted unit becomes one asset: the next normal asset code, condition New,
status Available, and no serial number until one is recorded in the app.
A count is added once; running --apply again changes nothing.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.core.database import SessionLocal
from app.services.labels import format_asset_type_name
from app.services.stock_import import (
    NOT_RECORDED,
    apply_stock_count,
    plan_stock_count,
    undo_stock_count,
)


def _describe(planned) -> str:
    line = planned.line
    parts = [f"{format_asset_type_name(planned.asset_type.name)} ({planned.asset_type.code})"]
    if line.brand:
        parts.append(f"brand {line.brand}")
    if line.model:
        parts.append(f"model {line.model}")
    parts.extend(f"{key.replace('_', ' ')} {value}" for key, value in line.specs.items())
    return ", ".join(parts)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--file", type=Path, help="count file (default: backend/data/stock-count-2026-10.csv)")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--apply", action="store_true", help="add the assets (otherwise preview only)")
    action.add_argument("--undo", action="store_true", help="remove this count's assets that nobody used or edited")
    args = parser.parse_args(argv)

    db = SessionLocal()
    try:
        plan = plan_stock_count(db, args.file)
        print(f"Stock count file: {plan.path} (count {plan.batch})")

        if args.undo:
            removed, kept = undo_stock_count(db, plan.batch)
            print(f"Removed {removed} asset(s) added by this count.")
            if kept:
                print(f"Kept {len(kept)} that were used or edited after the import; dump them in the app if needed:")
                for asset in kept:
                    print(f"  = {asset.asset_code}")
            return 0

        if plan.problems:
            print(f"The file has {len(plan.problems)} problem(s). Nothing was changed.")
            for problem in plan.problems:
                print(f"  ! {problem}")
            return 1
        if plan.already_added:
            print(f"This count was already added ({plan.already_added} assets). Nothing was changed.")
            return 1 if args.apply else 0

        type_count = len({planned.asset_type.id for planned in plan.lines})
        print(f"Assets to add: {plan.total} in {type_count} types")
        for planned in plan.lines:
            print(
                f"  + {planned.line.quantity:>3}  {_describe(planned)}  "
                f"[sheet: {planned.line.sheet_item}; already in the app: {planned.already_in_app}]"
            )
        print(
            "Each one gets the next asset code, condition New, status Available, and no serial number. "
            f"Brand and model are '{NOT_RECORDED}' unless shown."
        )

        if not args.apply:
            print("\nPreview only. Nothing was changed. Run again with --apply to add them.")
            return 0
        created = apply_stock_count(db, plan)
        print(f"\nDone: added {len(created)} asset(s).")
        print("Assets page > filter 'Serial not recorded' lists them until their serial numbers are added.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
