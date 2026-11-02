from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.models.asset import Asset, AssetSpecification
from app.schemas.asset import AssetUpdate
from app.services.employees import canonical_location
from app.services.history import append_history
from app.services.locations import holder_place, open_assignment, people_for_assignment
from app.services.vendors import require_purchasable_vendor
from app.services.warranty import apply_warranty

ASSET_FIELDS = (
    "vendor_id",
    "brand",
    "model",
    "serial_number",
    "purchase_date",
    "purchase_cost",
    "received_date",
    "first_active_date",
    "in_service_date",
    "manufacturing_date",
    "location",
    "condition",
    "notes",
    "warranty_months",
)

SPEC_FIELDS = (
    "processor",
    "generation",
    "ram",
    "ram_type",
    "storage",
    "storage_type",
    "gpu",
    "gpu_memory",
    "operating_system",
    "screen_size",
    "resolution",
    "panel_type",
    "ports",
    "connection_type",
    "storage_capacity",
    "interface",
    "cable_type",
    "length",
    "connector",
    "other_details",
)


def persist_asset_edit(db: Session, asset_id: int, body: AssetUpdate, performed_by: str) -> Asset:
    # Locked so an edit cannot race a dump or another edit of the same asset.
    asset = db.query(Asset).filter(Asset.id == asset_id).with_for_update().first()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    if asset.status == "DUMPED":
        raise HTTPException(status_code=400, detail="Cannot edit a dumped asset")

    data = body.model_dump(exclude_unset=True)
    specs = data.pop("specifications", None)
    if "serial_number" in data:
        serial = (data["serial_number"] or "").strip() or None
        # A stock-count asset may stay without a serial until it is known,
        # but a recorded serial is never cleared.
        if serial is None and asset.serial_number is not None:
            raise HTTPException(status_code=400, detail="Serial number is required")
        data["serial_number"] = serial
        exists = serial is not None and (
            db.query(Asset)
            .filter(Asset.serial_number == serial, Asset.id != asset_id)
            .first()
        )
        if exists:
            raise HTTPException(status_code=400, detail="Serial number already exists")
    if "vendor_id" in data:
        require_purchasable_vendor(db, data["vendor_id"], current_vendor_id=asset.vendor_id)
    for key in ("brand", "model"):
        if key in data:
            value = (data[key] or "").strip()
            if not value:
                raise HTTPException(status_code=400, detail=f"{key.replace('_', ' ').title()} is required")
            data[key] = value
    for key in ("location", "notes"):
        if key in data and isinstance(data[key], str):
            data[key] = data[key].strip() or None
    if data.get("location"):
        data["location"] = canonical_location(db, data["location"])
    holder = holder_place(people_for_assignment(open_assignment(db, asset.id)))
    if holder:
        data["location"] = holder

    changed: list[str] = []
    for key in ASSET_FIELDS:
        if key not in data:
            continue
        value = data[key]
        if getattr(asset, key) != value:
            changed.append(key.replace("_", " "))
        setattr(asset, key, value)

    if "purchase_date" in data or "warranty_months" in data:
        previous_expiry = asset.warranty_expiry_date
        apply_warranty(asset)
        if asset.warranty_expiry_date != previous_expiry and "warranty months" not in changed:
            changed.append("warranty expiry")

    if specs is not None:
        spec_data = {key: specs.get(key) for key in SPEC_FIELDS if key in specs}
        spec = asset.specification
        if spec is None:
            spec = AssetSpecification(asset_id=asset.id, **spec_data)
            db.add(spec)
            asset.specification = spec
        else:
            for key, value in spec_data.items():
                setattr(spec, key, value)
        if "other_details" in spec_data:
            flag_modified(spec, "other_details")
        changed.append("specifications")

    if changed:
        asset.updated_at = datetime.now(timezone.utc)
        append_history(
            db,
            asset_id=asset.id,
            action="UPDATED",
            description="Updated " + ", ".join(dict.fromkeys(changed)),
            performed_by=performed_by,
        )

    db.flush()
    db.commit()
    db.refresh(asset)
    if asset.specification is not None:
        db.refresh(asset.specification)
    return asset
