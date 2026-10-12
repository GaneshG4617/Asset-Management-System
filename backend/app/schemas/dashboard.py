from datetime import datetime

from pydantic import BaseModel, Field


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


class HealthCounts(BaseModel):
    healthy: int = 0
    attention: int = 0
    critical: int = 0
    out_of_service: int = 0


class NeedsAttentionItem(BaseModel):
    asset_id: int
    asset_code: str
    brand: str
    model: str
    status: str
    health_status: str
    reason: str | None = None


class DashboardOut(BaseModel):
    total_assets: int
    by_status: list[StatusCount]
    by_type: list[TypeCount]
    recent_activity: list[RecentActivity]
    health_counts: HealthCounts = Field(default_factory=HealthCounts)
    needs_attention: list[NeedsAttentionItem] = Field(default_factory=list)
