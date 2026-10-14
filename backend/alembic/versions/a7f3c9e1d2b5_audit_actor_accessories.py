"""account activity log, history actor email, accessories issued on assignment

Revision ID: a7f3c9e1d2b5
Revises: e8c1a4f2b7d9
Create Date: 2026-10-13 18:00:00.000000

asset_history and asset_assignments already exist at e8c1a4f2b7d9. If either
table is missing, this upgrade stops and Alembic does not advance the revision.

Downgrade refuses while audit rows, actor emails, or accessory checklists exist.
Clearing that data is a separate, reviewed step. An empty revision can downgrade.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a7f3c9e1d2b5"
down_revision: Union[str, None] = "e8c1a4f2b7d9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _require_table(inspector, table: str) -> None:
    if inspector.has_table(table):
        return
    raise RuntimeError(
        f"Cannot apply a7f3c9e1d2b5: public.{table} is missing. "
        "This database is not at revision e8c1a4f2b7d9. "
        "Restore the missing table and run the upgrade again. The revision was not changed."
    )


def _has_column(inspector, table: str, column: str) -> bool:
    return any(c["name"] == column for c in inspector.get_columns(table))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    _require_table(inspector, "asset_history")
    _require_table(inspector, "asset_assignments")

    if not inspector.has_table("audit_events"):
        op.create_table(
            "audit_events",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("action", sa.String(50), nullable=False),
            sa.Column("actor_email", sa.String(255), nullable=True),
            sa.Column("target", sa.String(255), nullable=True),
            sa.Column("details", postgresql.JSONB(), nullable=True),
            sa.Column("client", sa.String(64), nullable=True),
        )
        op.create_index("ix_audit_events_created_at", "audit_events", ["created_at"])
        op.create_index("ix_audit_events_action", "audit_events", ["action"])

    if not _has_column(inspector, "asset_history", "actor_email"):
        op.add_column("asset_history", sa.Column("actor_email", sa.String(255), nullable=True))

    if not _has_column(inspector, "asset_assignments", "accessories"):
        op.add_column("asset_assignments", sa.Column("accessories", postgresql.JSONB(), nullable=True))


def _count(bind, sql: str) -> int:
    return int(bind.execute(sa.text(sql)).scalar() or 0)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    blockers: list[str] = []
    if inspector.has_table("audit_events") and _count(bind, "SELECT COUNT(*) FROM audit_events"):
        blockers.append("audit_events has rows")
    if inspector.has_table("asset_history") and _has_column(inspector, "asset_history", "actor_email"):
        if _count(bind, "SELECT COUNT(*) FROM asset_history WHERE actor_email IS NOT NULL"):
            blockers.append("asset_history.actor_email has values")
    if inspector.has_table("asset_assignments") and _has_column(inspector, "asset_assignments", "accessories"):
        if _count(bind, "SELECT COUNT(*) FROM asset_assignments WHERE accessories IS NOT NULL"):
            blockers.append("asset_assignments.accessories has checklists")
    if blockers:
        raise RuntimeError(
            "Refusing to downgrade a7f3c9e1d2b5 because it would delete accountability data ("
            + "; ".join(blockers)
            + "). Export that data, remove it in a reviewed change, then downgrade."
        )

    if inspector.has_table("asset_assignments") and _has_column(inspector, "asset_assignments", "accessories"):
        op.drop_column("asset_assignments", "accessories")
    if inspector.has_table("asset_history") and _has_column(inspector, "asset_history", "actor_email"):
        op.drop_column("asset_history", "actor_email")
    if inspector.has_table("audit_events"):
        op.drop_index("ix_audit_events_action", table_name="audit_events")
        op.drop_index("ix_audit_events_created_at", table_name="audit_events")
        op.drop_table("audit_events")
