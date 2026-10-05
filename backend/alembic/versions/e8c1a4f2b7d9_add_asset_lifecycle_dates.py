"""add optional asset lifecycle dates and useful life

Revision ID: e8c1a4f2b7d9
Revises: d3e9a5b2c7f4
Create Date: 2026-10-01 15:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e8c1a4f2b7d9"
down_revision: Union[str, None] = "d3e9a5b2c7f4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("asset_types", sa.Column("useful_life_years", sa.Numeric(5, 2), nullable=True))
    op.create_check_constraint(
        "ck_asset_types_useful_life",
        "asset_types",
        "useful_life_years IS NULL OR useful_life_years > 0",
    )
    op.add_column("assets", sa.Column("first_active_date", sa.Date(), nullable=True))
    op.add_column("assets", sa.Column("in_service_date", sa.Date(), nullable=True))
    op.add_column("assets", sa.Column("manufacturing_date", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("assets", "manufacturing_date")
    op.drop_column("assets", "in_service_date")
    op.drop_column("assets", "first_active_date")
    op.drop_constraint("ck_asset_types_useful_life", "asset_types", type_="check")
    op.drop_column("asset_types", "useful_life_years")
