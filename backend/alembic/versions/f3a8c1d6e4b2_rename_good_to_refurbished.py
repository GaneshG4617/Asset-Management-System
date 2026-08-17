"""rename condition Good to Refurbished

Revision ID: f3a8c1d6e4b2
Revises: c9d4a2b1f8e0
Create Date: 2026-08-17 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


revision: str = "f3a8c1d6e4b2"
down_revision: Union[str, None] = "c9d4a2b1f8e0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_VALUES = "('New', 'Refurbished', 'Fair', 'Damaged', 'Beyond Repair', 'Obsolete')"
OLD_VALUES = "('New', 'Good', 'Fair', 'Damaged', 'Beyond Repair', 'Obsolete')"


def upgrade() -> None:
    op.drop_constraint("ck_assets_condition", "assets", type_="check")
    op.drop_constraint("ck_asset_assignments_condition", "asset_assignments", type_="check")
    op.drop_constraint("ck_asset_returns_condition", "asset_returns", type_="check")

    op.execute("UPDATE assets SET condition = 'Refurbished' WHERE condition = 'Good'")
    op.execute("UPDATE asset_assignments SET condition = 'Refurbished' WHERE condition = 'Good'")
    op.execute("UPDATE asset_returns SET condition = 'Refurbished' WHERE condition = 'Good'")

    op.alter_column("assets", "condition", server_default="Refurbished")

    op.create_check_constraint("ck_assets_condition", "assets", f"condition IN {NEW_VALUES}")
    op.create_check_constraint(
        "ck_asset_assignments_condition",
        "asset_assignments",
        f"condition IS NULL OR condition IN {NEW_VALUES}",
    )
    op.create_check_constraint(
        "ck_asset_returns_condition",
        "asset_returns",
        f"condition IS NULL OR condition IN {NEW_VALUES}",
    )


def downgrade() -> None:
    op.drop_constraint("ck_assets_condition", "assets", type_="check")
    op.drop_constraint("ck_asset_assignments_condition", "asset_assignments", type_="check")
    op.drop_constraint("ck_asset_returns_condition", "asset_returns", type_="check")

    op.execute("UPDATE assets SET condition = 'Good' WHERE condition = 'Refurbished'")
    op.execute("UPDATE asset_assignments SET condition = 'Good' WHERE condition = 'Refurbished'")
    op.execute("UPDATE asset_returns SET condition = 'Good' WHERE condition = 'Refurbished'")

    op.alter_column("assets", "condition", server_default="Good")

    op.create_check_constraint("ck_assets_condition", "assets", f"condition IN {OLD_VALUES}")
    op.create_check_constraint(
        "ck_asset_assignments_condition",
        "asset_assignments",
        f"condition IS NULL OR condition IN {OLD_VALUES}",
    )
    op.create_check_constraint(
        "ck_asset_returns_condition",
        "asset_returns",
        f"condition IS NULL OR condition IN {OLD_VALUES}",
    )
