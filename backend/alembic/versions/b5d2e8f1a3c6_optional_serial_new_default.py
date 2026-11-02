"""optional serial number, New as the default condition

Revision ID: b5d2e8f1a3c6
Revises: f2a8c6b1e4d7
Create Date: 2026-10-30 12:00:00.000000

Assets added from a stock count have no serial number yet; it is added later in
the app. Serials stay unique, and PostgreSQL lets any number of rows leave a
unique column empty. The app still asks for a serial when an asset is added.
New becomes the column default. Existing assets keep their condition.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b5d2e8f1a3c6"
down_revision: Union[str, None] = "f2a8c6b1e4d7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table("assets"):
        raise RuntimeError("Cannot apply b5d2e8f1a3c6: assets is missing. The revision was not changed.")
    op.alter_column("assets", "serial_number", existing_type=sa.String(length=100), nullable=True)
    op.alter_column("assets", "condition", existing_type=sa.String(length=50), server_default="New")


def downgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table("assets"):
        return
    missing = bind.execute(
        sa.text("SELECT asset_code FROM assets WHERE serial_number IS NULL ORDER BY asset_code")
    ).scalars().all()
    if missing:
        shown = ", ".join(missing[:10]) + (f" and {len(missing) - 10} more" if len(missing) > 10 else "")
        raise RuntimeError(
            f"Cannot require serial numbers again: {len(missing)} asset(s) have none ({shown}). "
            "Add their serial numbers in the app, then downgrade again."
        )
    op.alter_column("assets", "condition", existing_type=sa.String(length=50), server_default="Refurbished")
    op.alter_column("assets", "serial_number", existing_type=sa.String(length=100), nullable=False)
