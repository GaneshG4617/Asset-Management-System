from datetime import datetime

from pydantic import BaseModel


class StatusCount(BaseModel):
    status: str
    count: int


class TypeCount(BaseModel):
    type_code: str
    type_name: str
    count: int


class RecentActivity(BaseModel):
    id: int
    asset_id: int
    asset_code: str
    brand: str
    model: str
    action: str
    description: str
    timestamp: datetime


class DashboardOut(BaseModel):
    total_assets: int
    by_status: list[StatusCount]
    by_type: list[TypeCount]
    recent_activity: list[RecentActivity]
