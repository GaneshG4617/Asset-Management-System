"""consolidate adapter types and drop unused charger/mouse types

Revision ID: e7b1d4c9a2f0
Revises: a4c7e9f2b1d8
Create Date: 2026-08-19 11:30:00.000000

"""
from typing import Sequence, Union

from alembic import op


revision: str = "e7b1d4c9a2f0"
down_revision: Union[str, None] = "a4c7e9f2b1d8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        INSERT INTO asset_types (code, name, is_active)
        VALUES ('ADAPTER', 'Adapter', true)
        ON CONFLICT (code) DO UPDATE SET name = EXCLUDED.name, is_active = true
        """
    )
    op.execute(
        """
        UPDATE assets
        SET asset_type_id = (SELECT id FROM asset_types WHERE code = 'ADAPTER')
        WHERE asset_type_id IN (SELECT id FROM asset_types WHERE code IN ('ADAC5V', 'ADAC12'))
        """
    )
    op.execute(
        """
        UPDATE assets
        SET asset_type_id = (SELECT id FROM asset_types WHERE code = 'CHARGE')
        WHERE asset_type_id IN (SELECT id FROM asset_types WHERE code = 'LENVCHG')
        """
    )
    op.execute(
        """
        UPDATE assets
        SET asset_type_id = (SELECT id FROM asset_types WHERE code = 'MOUSE')
        WHERE asset_type_id IN (SELECT id FROM asset_types WHERE code = 'MOUSEWL')
        """
    )
    op.execute("DELETE FROM asset_types WHERE code IN ('ADAC5V', 'ADAC12', 'LENVCHG', 'MOUSEWL')")


def downgrade() -> None:
    op.execute(
        """
        INSERT INTO asset_types (code, name, is_active)
        VALUES
            ('ADAC5V', 'adapter AC 5V', true),
            ('ADAC12', 'adapter AC 12', true),
            ('LENVCHG', 'lenvo charger', true),
            ('MOUSEWL', 'mouse wirless', true)
        ON CONFLICT (code) DO NOTHING
        """
    )
