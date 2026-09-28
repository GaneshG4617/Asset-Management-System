from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class VendorBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    contact_person: str | None = None
    email: EmailStr | None = None
    phone: str | None = None
    address: str | None = None
    gst_number: str | None = None
    status: str = "Active"


class VendorCreate(VendorBase):
    vendor_code: str | None = None


class VendorUpdate(BaseModel):
    vendor_code: str | None = Field(None, min_length=1, max_length=50)
    name: str | None = None
    contact_person: str | None = None
    email: EmailStr | None = None
    phone: str | None = None
    address: str | None = None
    gst_number: str | None = None
    status: str | None = None


class VendorOut(VendorBase):
    id: int
    vendor_code: str
    created_at: datetime | None = None

    model_config = {"from_attributes": True}


class VendorListOut(VendorOut):
    has_supplied_assets: bool = False


class VendorAssetSummary(BaseModel):
    asset_id: int
    asset_code: str
    asset_type_name: str
    brand: str
    model: str
    purchase_date: str | None = None
    status: str


class VendorHistoryEvent(BaseModel):
    id: int
    asset_id: int
    asset_code: str
    asset_type_name: str
    brand: str
    model: str
    action: str
    description: str
    performed_by: str | None = None
    timestamp: datetime


class VendorDetail(VendorOut):
    assets: list[VendorAssetSummary] = []
    history: list[VendorHistoryEvent] = []
