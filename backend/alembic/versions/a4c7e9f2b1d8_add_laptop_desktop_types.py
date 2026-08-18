"""add laptop and desktop asset types

Revision ID: a4c7e9f2b1d8
Revises: f3a8c1d6e4b2
Create Date: 2026-08-18 10:50:00.000000

"""
from typing import Sequence, Union

from alembic import op


revision: str = "a4c7e9f2b1d8"
down_revision: Union[str, None] = "f3a8c1d6e4b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        INSERT INTO asset_types (code, name, is_active)
        VALUES
            ('LAPTOP', 'Laptop', true),
            ('DESKTOP', 'Desktop', true)
        ON CONFLICT (code) DO NOTHING
        """
    )


def downgrade() -> None:
    op.execute("DELETE FROM asset_types WHERE code IN ('LAPTOP', 'DESKTOP') AND NOT EXISTS (SELECT 1 FROM assets WHERE assets.asset_type_id = asset_types.id)")
