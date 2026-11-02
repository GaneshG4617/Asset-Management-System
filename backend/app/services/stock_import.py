"""Add assets from a stock count, where only the number of each item is known.

Run on purpose by an Admin, never at startup:

    python -m app.import_stock_count            # preview only
    python -m app.import_stock_count --apply    # add the assets
    python -m app.import_stock_count --undo     # remove this count's untouched assets

Each counted unit becomes one asset with the next normal asset code, condition New,
status Available and no serial number; the serial is recorded later in the app.
Brand and model are "Not recorded" unless the file names them. The file never creates
an asset type, so a wireless mouse is a Mouse whose connection type is Wireless.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.asset import Asset, AssetHistory, AssetSpecification, AssetType
from app.services.asset_health import sync_asset_health
from app.services.asset_usage import assets_in_use, delete_unused_asset
from app.services.codes import next_asset_code
from app.services.history import append_history

NOT_RECORDED = "Not recorded"
IMPORTED_BY = "Stock count import"
REQUIRED_COLUMNS = ("sheet_item", "type_code", "quantity")
# Specification columns a count line may fill, as on the add-asset form.
SPEC_COLUMNS = ("connection_type", "ports")
CONNECTION_TYPES = ("Wired", "Wireless", "Bluetooth")
# The history entry of every asset a count adds names the count, so it is never added twice.
BATCH_KEY = "stock_count"


def default_count_path() -> Path:
    return Path(__file__).resolve().parents[2] / "data" / "stock-count-2026-10.csv"


class StockCountError(ValueError):
    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclass(frozen=True)
class CountLine:
    row: int
    sheet_item: str
    type_code: str
    quantity: int
    brand: str | None = None
    model: str | None = None
    connection_type: str | None = None
    ports: str | None = None

    @property
    def specs(self) -> dict[str, str]:
        return {key: getattr(self, key) for key in SPEC_COLUMNS if getattr(self, key)}


def read_count_file(path: Path) -> list[CountLine]:
    """Every line of the count, or StockCountError listing every problem found."""
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        missing = [name for name in REQUIRED_COLUMNS if name not in (reader.fieldnames or [])]
        if missing:
            raise StockCountError([f"{path.name} has no {', '.join(missing)} column"])
        lines: list[CountLine] = []
        problems: list[str] = []
        for row_number, row in enumerate(reader, start=2):
            values = {key: (value or "").strip() for key, value in row.items() if key}
            if not any(values.values()):
                continue
            item = values.get("sheet_item") or f"row {row_number}"
            where = f"Row {row_number} ({item})"
            code = values.get("type_code", "").upper()
            if not code:
                problems.append(f"{where}: type_code is empty")
            raw_quantity = values.get("quantity", "")
            quantity = int(raw_quantity) if raw_quantity.isdigit() else 0
            if quantity < 1:
                problems.append(f"{where}: quantity must be a whole number of 1 or more, not '{raw_quantity}'")
            connection = values.get("connection_type") or None
            if connection and connection not in CONNECTION_TYPES:
                problems.append(f"{where}: connection_type must be {', '.join(CONNECTION_TYPES)}, not '{connection}'")
            lines.append(
                CountLine(
                    row=row_number,
                    sheet_item=item,
                    type_code=code,
                    quantity=quantity,
                    brand=values.get("brand") or None,
                    model=values.get("model") or None,
                    connection_type=connection,
                    ports=values.get("ports") or None,
                )
            )
    if problems:
        raise StockCountError(problems)
    if not lines:
        raise StockCountError([f"{path.name} has no count lines"])
    return lines


@dataclass(frozen=True)
class PlannedLine:
    line: CountLine
    asset_type: AssetType
    already_in_app: int


@dataclass
class StockCountPlan:
    path: Path
    batch: str
    lines: list[PlannedLine] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    already_added: int = 0

    @property
    def total(self) -> int:
        return sum(planned.line.quantity for planned in self.lines)

    @property
    def ready(self) -> bool:
        return not self.problems and not self.already_added and bool(self.lines)


def batch_assets(db: Session, batch: str) -> list[Asset]:
    """Assets added by this count, found through their import history entry."""
    added = db.query(AssetHistory.asset_id).filter(
        AssetHistory.action == "ADDED_TO_INVENTORY",
        AssetHistory.metadata_json[BATCH_KEY].as_string() == batch,
    )
    return db.query(Asset).filter(Asset.id.in_(added)).order_by(Asset.asset_code).all()


def plan_stock_count(db: Session, path: Path | None = None) -> StockCountPlan:
    path = Path(path) if path is not None else default_count_path()
    plan = StockCountPlan(path=path, batch=path.stem)
    try:
        lines = read_count_file(path)
    except StockCountError as exc:
        plan.problems = exc.problems
        return plan

    types = {t.code: t for t in db.query(AssetType).filter(AssetType.is_active.is_(True)).all()}
    counts = dict(
        db.query(Asset.asset_type_id, func.count(Asset.id)).group_by(Asset.asset_type_id).all()
    )
    for line in lines:
        asset_type = types.get(line.type_code)
        if asset_type is None:
            plan.problems.append(
                f"Row {line.row} ({line.sheet_item}): asset type {line.type_code} is not in the app. "
                "Use the code of an existing type; the import never creates one."
            )
            continue
        plan.lines.append(PlannedLine(line, asset_type, counts.get(asset_type.id, 0)))
    plan.already_added = len(batch_assets(db, plan.batch))
    return plan


def apply_stock_count(db: Session, plan: StockCountPlan) -> list[Asset]:
    """Add every counted unit in one transaction: all of them, or none."""
    if not plan.ready:
        raise StockCountError(plan.problems or ["This stock count was already added"])
    today = date.today()
    created: list[Asset] = []
    for planned in plan.lines:
        line = planned.line
        for _ in range(line.quantity):
            asset = Asset(
                asset_code=next_asset_code(db, planned.asset_type),
                asset_type_id=planned.asset_type.id,
                brand=line.brand or NOT_RECORDED,
                model=line.model or NOT_RECORDED,
                serial_number=None,
                status="AVAILABLE",
                condition="New",
                notes=f"Added from stock count {plan.batch} ({line.sheet_item}). Serial number not recorded yet.",
            )
            db.add(asset)
            # next_asset_code reads the codes already written, so write each one first.
            db.flush()
            if line.specs:
                db.add(AssetSpecification(asset_id=asset.id, **line.specs))
            append_history(
                db,
                asset_id=asset.id,
                action="ADDED_TO_INVENTORY",
                description=f"Added to available inventory from stock count {plan.batch} ({line.sheet_item})",
                performed_by=IMPORTED_BY,
                event_date=today,
                metadata={BATCH_KEY: plan.batch, "sheet_item": line.sheet_item},
            )
            created.append(asset)
    db.commit()
    sync_asset_health(db, [asset.id for asset in created], performed_by=IMPORTED_BY)
    return created


def undo_stock_count(db: Session, batch: str) -> tuple[int, list[Asset]]:
    """Remove this count's assets that nobody has used or edited since.

    Returns how many were removed and the assets that were kept.
    """
    assets = batch_assets(db, batch)
    kept_ids = assets_in_use(db, assets)
    if assets:
        edited = db.query(AssetHistory.asset_id).filter(
            AssetHistory.asset_id.in_([a.id for a in assets]),
            AssetHistory.action == "UPDATED",
        )
        kept_ids.update(row[0] for row in edited.distinct().all())
    kept = [a for a in assets if a.id in kept_ids]
    removed = 0
    for asset in assets:
        if asset.id not in kept_ids:
            delete_unused_asset(db, asset)
            removed += 1
    db.commit()
    return removed, kept
