"""add warranty fields and asset attachments

Revision ID: c2d8f4a1b6e3
Revises: e7b1d4c9a2f0
Create Date: 2026-08-31 10:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c2d8f4a1b6e3"
down_revision: Union[str, None] = "e7b1d4c9a2f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("assets", sa.Column("warranty_months", sa.Integer(), nullable=True))
    op.add_column("assets", sa.Column("warranty_expiry_date", sa.Date(), nullable=True))
    op.create_check_constraint(
        "ck_assets_warranty_months",
        "assets",
        "warranty_months IS NULL OR warranty_months IN (3, 6, 12, 24, 36, 60)",
    )
    op.create_index("ix_assets_warranty_expiry", "assets", ["warranty_expiry_date"])
    op.create_table(
        "asset_attachments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("asset_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("stored_filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("uploaded_by", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="CASCADE"),
        sa.CheckConstraint("kind IN ('BILL', 'WARRANTY_CARD')", name="ck_asset_attachments_kind"),
        sa.CheckConstraint("size_bytes > 0", name="ck_asset_attachments_size"),
    )
    op.create_index("ix_asset_attachments_asset", "asset_attachments", ["asset_id"])


def downgrade() -> None:
    op.drop_index("ix_asset_attachments_asset", table_name="asset_attachments")
    op.drop_table("asset_attachments")
    op.drop_index("ix_assets_warranty_expiry", table_name="assets")
    op.drop_constraint("ck_assets_warranty_months", "assets", type_="check")
    op.drop_column("assets", "warranty_expiry_date")
    op.drop_column("assets", "warranty_months")
