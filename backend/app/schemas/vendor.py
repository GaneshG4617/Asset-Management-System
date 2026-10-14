from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator


def _status(value: object) -> object:
    """Active or Inactive, whatever the capitals; anything else is refused with a clear message."""
    if value is None:
        return None
    if isinstance(value, str):
        cleaned = value.strip().casefold()
        if cleaned == "active":
            return "Active"
        if cleaned == "inactive":
            return "Inactive"
    raise ValueError("Status must be Active or Inactive")


class VendorBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    contact_person: str | None = None
    email: EmailStr | None = None
    phone: str | None = None
    address: str | None = None
    gst_number: str | None = None
    status: str = "Active"

    @field_validator("status", mode="before")
    @classmethod
    def clean_status(cls, value: object) -> object:
        return _status(value)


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

    @field_validator("status", mode="before")
    @classmethod
    def clean_status(cls, value: object) -> object:
        return _status(value)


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
