from datetime import date, datetime

from pydantic import BaseModel, EmailStr, Field


class EmployeeBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    email: EmailStr
    department: str
    designation: str
    location: str
    joining_date: date | None = None
    status: str = "Active"


class EmployeeCreate(EmployeeBase):
    employee_code: str = Field(..., min_length=1, max_length=50)


class EmployeeUpdate(BaseModel):
    employee_code: str | None = Field(None, min_length=1, max_length=50)
    name: str | None = None
    email: EmailStr | None = None
    department: str | None = None
    designation: str | None = None
    location: str | None = None
    joining_date: date | None = None
    status: str | None = None


class EmployeeOut(EmployeeBase):
    id: int
    employee_code: str
    created_at: datetime | None = None

    model_config = {"from_attributes": True}


class EmployeeAssignedAsset(BaseModel):
    asset_id: int
    asset_code: str
    asset_type_name: str
    brand: str
    model: str
    assigned_date: date
    status: str


class EmployeeDetail(EmployeeOut):
    assigned_assets: list[EmployeeAssignedAsset] = []
