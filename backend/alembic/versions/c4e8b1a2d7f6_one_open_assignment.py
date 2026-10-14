"""one open assignment per asset

Revision ID: c4e8b1a2d7f6
Revises: a7f3c9e1d2b5
Create Date: 2026-10-13 19:10:00.000000

schema.sql and the ORM already define uq_asset_assignments_one_active.
Databases created only through Alembic did not. Existing duplicate open
assignments are left in place and the upgrade stops with their asset ids.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c4e8b1a2d7f6"
down_revision: Union[str, None] = "a7f3c9e1d2b5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

INDEX = "uq_asset_assignments_one_active"


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("asset_assignments"):
        raise RuntimeError(
            "Cannot apply c4e8b1a2d7f6: asset_assignments is missing. The revision was not changed."
        )
    duplicates = bind.execute(
        sa.text(
            """
            SELECT asset_id, COUNT(*) AS open_rows
            FROM asset_assignments
            WHERE returned_date IS NULL
            GROUP BY asset_id
            HAVING COUNT(*) > 1
            ORDER BY asset_id
            """
        )
    ).fetchall()
    if duplicates:
        detail = ", ".join(f"asset {row.asset_id} has {row.open_rows} open assignments" for row in duplicates)
        raise RuntimeError(
            "Cannot add uq_asset_assignments_one_active. "
            "Close the extra open assignments without deleting history, then upgrade again. "
            + detail
        )
    names = {index["name"] for index in inspector.get_indexes("asset_assignments")}
    if INDEX not in names:
        op.create_index(
            INDEX,
            "asset_assignments",
            ["asset_id"],
            unique=True,
            postgresql_where=sa.text("returned_date IS NULL"),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("asset_assignments"):
        return
    names = {index["name"] for index in inspector.get_indexes("asset_assignments")}
    if INDEX in names:
        op.drop_index(INDEX, table_name="asset_assignments")
