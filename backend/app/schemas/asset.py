from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field


class AssetTypeOut(BaseModel):
    id: int
    code: str
    name: str
    asset_count: int = 0

    model_config = {"from_attributes": True}


class AssetSpecBase(BaseModel):
    processor: str | None = None
    generation: str | None = None
    ram: str | None = None
    ram_type: str | None = None
    storage: str | None = None
    storage_type: str | None = None
    gpu: str | None = None
    gpu_memory: str | None = None
    operating_system: str | None = None
    screen_size: str | None = None
    resolution: str | None = None
    panel_type: str | None = None
    ports: str | None = None
    connection_type: str | None = None
    storage_capacity: str | None = None
    interface: str | None = None
    cable_type: str | None = None
    length: str | None = None
    connector: str | None = None
    other_details: dict[str, Any] | None = None


class AssetSpecOut(AssetSpecBase):
    id: int
    asset_id: int

    model_config = {"from_attributes": True}


class AssetCreate(BaseModel):
    asset_type_id: int
    custom_asset_type_name: str | None = None
    vendor_id: int | None = None
    brand: str = Field(..., min_length=1)
    model: str = Field(..., min_length=1)
    serial_number: str = Field(..., min_length=1)
    purchase_date: date | None = None
    purchase_cost: Decimal | None = None
    received_date: date | None = None
    location: str | None = None
    condition: str = "Refurbished"
    notes: str | None = None
    specifications: AssetSpecBase | None = None


class AssetUpdate(BaseModel):
    vendor_id: int | None = None
    brand: str | None = None
    model: str | None = None
    serial_number: str | None = None
    purchase_date: date | None = None
    purchase_cost: Decimal | None = None
    received_date: date | None = None
    location: str | None = None
    condition: str | None = None
    notes: str | None = None
    specifications: AssetSpecBase | None = None


class AssetListItem(BaseModel):
    id: int
    asset_code: str
    asset_type_code: str
    asset_type_name: str
    brand: str
    model: str
    serial_number: str
    vendor_name: str | None = None
    status: str
    condition: str
    location: str | None = None
    purchase_date: date | None = None
    current_employee_name: str | None = None
    current_employee_code: str | None = None

    model_config = {"from_attributes": True}


class CurrentAssignmentOut(BaseModel):
    id: int
    assignment_code: str
    employee_id: int
    employee_code: str
    employee_name: str
    assigned_date: date
    condition: str | None = None
    remarks: str | None = None


class HistoryOut(BaseModel):
    id: int
    action: str
    description: str
    performed_by: str | None = None
    timestamp: datetime
    from_employee_name: str | None = None
    to_employee_name: str | None = None

    model_config = {"from_attributes": True}


class AssetDetail(BaseModel):
    id: int
    asset_code: str
    asset_type: AssetTypeOut
    vendor_id: int | None = None
    vendor_name: str | None = None
    brand: str
    model: str
    serial_number: str
    purchase_date: date | None = None
    purchase_cost: Decimal | None = None
    received_date: date | None = None
    location: str | None = None
    status: str
    condition: str
    notes: str | None = None
    specifications: AssetSpecOut | None = None
    current_assignment: CurrentAssignmentOut | None = None
    history: list[HistoryOut] = []


class AssignRequest(BaseModel):
    asset_id: int
    employee_id: int
    assigned_date: date
    condition: str | None = "Refurbished"
    remarks: str | None = None


class ReturnRequest(BaseModel):
    asset_id: int
    return_date: date
    condition: str | None = "Refurbished"
    accessories: dict[str, bool] | None = None
    remarks: str | None = None


class ReassignRequest(BaseModel):
    asset_id: int
    new_employee_id: int
    reassignment_date: date
    reason: str | None = None
    condition: str | None = None


class RepairCreate(BaseModel):
    asset_id: int
    repair_date: date
    problem: str
    repair_vendor: str | None = None
    repair_cost: Decimal | None = None
    remarks: str | None = None


class RepairComplete(BaseModel):
    returned_date: date
    repair_cost: Decimal | None = None
    status: str = "Completed"
    remarks: str | None = None
    restore_to_employee: bool = False


class DumpRequest(BaseModel):
    asset_id: int
    dump_date: date
    reason: str
    condition: str | None = "Damaged"
    remarks: str | None = None


class AssignmentOut(BaseModel):
    id: int
    assignment_code: str
    asset_id: int
    asset_code: str
    asset_type_name: str | None = None
    brand: str
    model: str
    employee_id: int
    employee_code: str
    employee_name: str
    assigned_date: date
    returned_date: date | None = None
    assigned_by: str | None = None
    condition: str | None = None
    remarks: str | None = None
    is_current: bool


class ReturnOut(BaseModel):
    id: int
    asset_id: int
    asset_code: str
    employee_id: int
    employee_name: str
    return_date: date
    condition: str | None = None
    accessories: dict[str, Any] | None = None
    remarks: str | None = None


class RepairOut(BaseModel):
    id: int
    asset_id: int
    asset_code: str
    brand: str
    model: str
    repair_date: date
    problem: str
    repair_vendor: str | None = None
    repair_cost: Decimal | None = None
    returned_date: date | None = None
    status: str
    remarks: str | None = None
