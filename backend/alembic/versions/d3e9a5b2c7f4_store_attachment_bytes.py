"""store attachment file bytes in the database

Revision ID: d3e9a5b2c7f4
Revises: c2d8f4a1b6e3
Create Date: 2026-08-31 11:35:00.000000

"""
from pathlib import Path
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core.config import get_settings


revision: str = "d3e9a5b2c7f4"
down_revision: Union[str, None] = "c2d8f4a1b6e3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("asset_attachments", sa.Column("file_data", sa.LargeBinary(), nullable=True))
    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT id, asset_id, stored_filename FROM asset_attachments")
    ).fetchall()
    upload_dir = Path(get_settings().upload_dir)
    for row in rows:
        path = upload_dir / "assets" / str(row.asset_id) / row.stored_filename
        data = path.read_bytes() if path.exists() else b""
        bind.execute(
            sa.text("UPDATE asset_attachments SET file_data = :data WHERE id = :id"),
            {"data": data, "id": row.id},
        )
    op.alter_column("asset_attachments", "file_data", existing_type=sa.LargeBinary(), nullable=False)


def downgrade() -> None:
    op.drop_column("asset_attachments", "file_data")
