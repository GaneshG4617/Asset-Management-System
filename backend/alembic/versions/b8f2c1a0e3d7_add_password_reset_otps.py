"""add password_reset_otps

Revision ID: b8f2c1a0e3d7
Revises: d46e993fafa9
Create Date: 2026-08-17 13:12:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b8f2c1a0e3d7"
down_revision: Union[str, None] = "d46e993fafa9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "password_reset_otps",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("otp_hash", sa.String(length=255), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("password_reset_otps", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_password_reset_otps_email"), ["email"], unique=False)
        batch_op.create_index(batch_op.f("ix_password_reset_otps_id"), ["id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("password_reset_otps", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_password_reset_otps_id"))
        batch_op.drop_index(batch_op.f("ix_password_reset_otps_email"))
    op.drop_table("password_reset_otps")
