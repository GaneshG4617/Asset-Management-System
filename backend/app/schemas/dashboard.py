from datetime import datetime

from pydantic import BaseModel


class StatusCount(BaseModel):
    status: str
    count: int


class TypeCount(BaseModel):
    type_code: str
    type_name: str
    count: int
    available: int = 0
    assigned: int = 0
    under_repair: int = 0
    dumped: int = 0
    lost: int = 0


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
