"""One-shot delete of TWO mistaken laptops only (already applied).

Hard-coded targets only:
  - AST-LAPTOP-00054 Dell / Inspiron 5555
  - AST-LAPTOP-00073 Lfts System / Lfts System (serial Lfts system 6)

Do NOT broaden this to brand ILIKE '%lfts%' — that wrongly removed other
assigned Lfts laptops/desktops and had to be restored from backup.

From the backend folder (no-op once targets are gone):

    .venv/Scripts/python -m app.fix_laptop_asset_codes --dry-run
    .venv/Scripts/python -m app.fix_laptop_asset_codes --apply --force
"""

from __future__ import annotations

import argparse
import sys

from sqlalchemy import cast, func
from sqlalchemy.orm import Session
from sqlalchemy.types import Integer

from app.core.database import SessionLocal
from app.models.asset import (
    Asset,
    AssetAssignment,
    AssetRepair,
    AssetReturn,
    AssetType,
    AssignmentMember,
)
from app.services.asset_usage import assets_in_use, delete_unused_asset
from app.services.codes import next_asset_code

LAPTOP_PREFIX = "AST-LAPTOP-"
TEMP_PREFIX = "TMP-LAPTOP-"

# Mistaken rows to remove. brand/model must match (case-insensitive, trimmed).
TARGETS: tuple[tuple[str, str, str], ...] = (
    ("AST-LAPTOP-00054", "Dell", "Inspiron 5555"),
    ("AST-LAPTOP-00073", "Lfts System", "Lfts System"),
)


def _norm(value: str) -> str:
    return " ".join(value.split()).casefold()


def _load_target(db: Session, asset_code: str, brand: str, model: str) -> Asset:
    asset = db.query(Asset).filter(Asset.asset_code == asset_code).first()
    if asset is None:
        raise SystemExit(f"Missing asset {asset_code}. Nothing was changed.")
    if _norm(asset.brand) != _norm(brand) or _norm(asset.model) != _norm(model):
        raise SystemExit(
            f"{asset_code} does not match expected brand/model "
            f"{brand!r} / {model!r} (found {asset.brand!r} / {asset.model!r}). "
            "Nothing was changed."
        )
    return asset


def _laptop_assets_ordered(db: Session) -> list[Asset]:
    trailing = cast(func.substring(Asset.asset_code, r"([0-9]+)$"), Integer)
    return (
        db.query(Asset)
        .filter(Asset.asset_code.like(f"{LAPTOP_PREFIX}%"))
        .order_by(trailing, Asset.id)
        .all()
    )


def _plan_renumber(remaining: list[Asset]) -> list[tuple[Asset, str, str]]:
    mapping: list[tuple[Asset, str, str]] = []
    for index, asset in enumerate(remaining, start=1):
        new_code = f"{LAPTOP_PREFIX}{index:05d}"
        if asset.asset_code != new_code:
            mapping.append((asset, asset.asset_code, new_code))
    return mapping


def _usage_summary(db: Session, asset: Asset) -> dict[str, int]:
    assignment_ids = [
        row[0]
        for row in db.query(AssetAssignment.id).filter(AssetAssignment.asset_id == asset.id).all()
    ]
    members = 0
    if assignment_ids:
        members = (
            db.query(AssignmentMember)
            .filter(AssignmentMember.assignment_id.in_(assignment_ids))
            .count()
        )
    return {
        "assignments": len(assignment_ids),
        "assignment_members": members,
        "returns": db.query(AssetReturn).filter(AssetReturn.asset_id == asset.id).count(),
        "repairs": db.query(AssetRepair).filter(AssetRepair.asset_id == asset.id).count(),
    }


def _purge_usage(db: Session, asset: Asset) -> None:
    """Remove custody/repair rows that block delete_unused_asset (RESTRICT FKs)."""
    assignment_ids = [
        row[0]
        for row in db.query(AssetAssignment.id).filter(AssetAssignment.asset_id == asset.id).all()
    ]
    # Returns may reference assignments; clear them first.
    db.query(AssetReturn).filter(AssetReturn.asset_id == asset.id).delete(synchronize_session=False)
    if assignment_ids:
        db.query(AssignmentMember).filter(
            AssignmentMember.assignment_id.in_(assignment_ids)
        ).delete(synchronize_session=False)
        db.query(AssetAssignment).filter(AssetAssignment.id.in_(assignment_ids)).delete(
            synchronize_session=False
        )
    db.query(AssetRepair).filter(AssetRepair.asset_id == asset.id).delete(synchronize_session=False)
    db.flush()


def run(db: Session, *, apply: bool, force: bool) -> int:
    targets = [_load_target(db, code, brand, model) for code, brand, model in TARGETS]
    used = assets_in_use(db, targets)
    if used and not force:
        labels = ", ".join(a.asset_code for a in targets if a.id in used)
        raise SystemExit(
            f"Cannot delete used asset(s): {labels}. "
            "Re-run with --force to also remove their assignments/returns/repairs. "
            "Nothing was changed."
        )

    target_codes = {code for code, _brand, _model in TARGETS}
    current = _laptop_assets_ordered(db)
    keep = [a for a in current if a.asset_code not in target_codes]
    planned = _plan_renumber(keep)

    print("Assets to delete:")
    for asset in targets:
        usage = _usage_summary(db, asset)
        print(
            f"  - {asset.asset_code}  {asset.brand} {asset.model}  "
            f"(id={asset.id}, status={asset.status})"
        )
        if any(usage.values()):
            print(
                "      related: "
                f"assignments={usage['assignments']}, "
                f"members={usage['assignment_members']}, "
                f"returns={usage['returns']}, "
                f"repairs={usage['repairs']}"
            )
            if force:
                print("      --force: these related rows will be removed")
    print(f"Laptop assets after delete: {len(keep)}")
    if planned:
        print(f"Codes to renumber: {len(planned)}")
        for asset, old_code, new_code in planned[:20]:
            print(f"  {old_code} -> {new_code}  (id={asset.id})")
        if len(planned) > 20:
            print(f"  ... and {len(planned) - 20} more")
    else:
        print("Codes to renumber: 0 (already contiguous after delete)")

    if not apply:
        print("\nDry run only. Nothing was changed. Run again with --apply to write.")
        return 0

    for asset in targets:
        if asset.id in used:
            _purge_usage(db, asset)
        delete_unused_asset(db, asset)
    db.flush()

    remaining = _laptop_assets_ordered(db)
    # Two-phase update avoids unique collisions while shifting codes down.
    for asset in remaining:
        asset.asset_code = f"{TEMP_PREFIX}{asset.id}"
    db.flush()

    for index, asset in enumerate(remaining, start=1):
        asset.asset_code = f"{LAPTOP_PREFIX}{index:05d}"
    db.flush()

    laptop_type = db.query(AssetType).filter(AssetType.code == "LAPTOP").first()
    next_code = next_asset_code(db, laptop_type) if laptop_type else "(no LAPTOP type)"
    max_code = remaining[-1].asset_code if remaining else "(none)"

    db.commit()

    print(f"\nDone: deleted {len(TARGETS)} asset(s), compacted {len(remaining)} laptop code(s).")
    print(f"Highest laptop code: {max_code}")
    print(f"Next laptop code: {next_code}")

    for index, asset in enumerate(remaining, start=1):
        expected = f"{LAPTOP_PREFIX}{index:05d}"
        if asset.asset_code != expected:
            raise SystemExit(f"Renumber failed at {asset.asset_code}; expected {expected}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="print the plan without writing")
    mode.add_argument("--apply", action="store_true", help="delete and renumber in the database")
    parser.add_argument(
        "--force",
        action="store_true",
        help="also remove assignments/returns/repairs that block a normal delete",
    )
    args = parser.parse_args(argv)

    db = SessionLocal()
    try:
        return run(db, apply=args.apply, force=args.force)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
