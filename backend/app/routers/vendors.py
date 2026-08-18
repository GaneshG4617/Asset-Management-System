from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_read, require_write
from app.models.asset import Asset
from app.models.user import User
from app.models.vendor import Vendor
from app.schemas.vendor import VendorAssetSummary, VendorCreate, VendorDetail, VendorOut, VendorUpdate
from app.services.codes import next_vendor_code

router = APIRouter(prefix="/api/vendors", tags=["vendors"])


@router.get("", response_model=list[VendorOut])
def list_vendors(
    q: str | None = Query(None),
    status: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_read("vendors")),
):
    query = db.query(Vendor)
    if q:
        like = f"%{q}%"
        query = query.filter(
            (Vendor.name.ilike(like))
            | (Vendor.vendor_code.ilike(like))
            | (Vendor.contact_person.ilike(like))
            | (Vendor.phone.ilike(like))
            | (Vendor.email.ilike(like))
            | (Vendor.status.ilike(like))
        )
    if status:
        query = query.filter(Vendor.status == status)
    return query.order_by(Vendor.name).all()


@router.post("", response_model=VendorOut, status_code=201)
def create_vendor(
    body: VendorCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_write("vendors")),
):
    code = body.vendor_code or next_vendor_code(db)
    if db.query(Vendor).filter(Vendor.vendor_code == code).first():
        raise HTTPException(status_code=400, detail="Vendor code already exists")
    vendor = Vendor(
        vendor_code=code,
        name=body.name,
        contact_person=body.contact_person,
        email=body.email,
        phone=body.phone,
        address=body.address,
        gst_number=body.gst_number,
        status=body.status,
    )
    db.add(vendor)
    db.commit()
    db.refresh(vendor)
    return vendor


@router.get("/{vendor_id}", response_model=VendorDetail)
def get_vendor(
    vendor_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_read("vendors")),
):
    vendor = db.query(Vendor).filter(Vendor.id == vendor_id).first()
    if not vendor:
        raise HTTPException(status_code=404, detail="Vendor not found")
    assets = db.query(Asset).filter(Asset.vendor_id == vendor_id).order_by(Asset.asset_code).all()
    return VendorDetail(
        id=vendor.id,
        vendor_code=vendor.vendor_code,
        name=vendor.name,
        contact_person=vendor.contact_person,
        email=vendor.email,
        phone=vendor.phone,
        address=vendor.address,
        gst_number=vendor.gst_number,
        status=vendor.status,
        created_at=vendor.created_at,
        assets=[
            VendorAssetSummary(
                asset_id=a.id,
                asset_code=a.asset_code,
                brand=a.brand,
                model=a.model,
                purchase_date=a.purchase_date.isoformat() if a.purchase_date else None,
                status=a.status,
            )
            for a in assets
        ],
    )


@router.put("/{vendor_id}", response_model=VendorOut)
def update_vendor(
    vendor_id: int,
    body: VendorUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_write("vendors")),
):
    vendor = db.query(Vendor).filter(Vendor.id == vendor_id).first()
    if not vendor:
        raise HTTPException(status_code=404, detail="Vendor not found")
    data = body.model_dump(exclude_unset=True)
    if "vendor_code" in data:
        code = (data["vendor_code"] or "").strip()
        if not code:
            raise HTTPException(status_code=400, detail="Vendor code is required")
        exists = (
            db.query(Vendor)
            .filter(Vendor.vendor_code == code, Vendor.id != vendor_id)
            .first()
        )
        if exists:
            raise HTTPException(status_code=400, detail="Vendor code already exists")
        data["vendor_code"] = code
    for key, value in data.items():
        setattr(vendor, key, value)
    db.commit()
    db.refresh(vendor)
    return vendor


@router.delete("/{vendor_id}", status_code=204)
def delete_vendor(
    vendor_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_write("vendors")),
):
    vendor = db.query(Vendor).filter(Vendor.id == vendor_id).first()
    if not vendor:
        raise HTTPException(status_code=404, detail="Vendor not found")
    db.query(Asset).filter(Asset.vendor_id == vendor_id).update({Asset.vendor_id: None})
    db.delete(vendor)
    db.commit()
