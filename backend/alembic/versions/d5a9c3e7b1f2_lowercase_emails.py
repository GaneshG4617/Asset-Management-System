"""store emails in lowercase

Revision ID: d5a9c3e7b1f2
Revises: c4e8b1a2d7f6
Create Date: 2026-10-13 19:20:00.000000

Login, reset, and import already compare casefolded addresses. Mixed-case
duplicates cannot be folded safely, so the upgrade stops and lists them.
Downgrade drops the checks only. It does not restore the previous spelling.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d5a9c3e7b1f2"
down_revision: Union[str, None] = "c4e8b1a2d7f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _duplicates(bind, table: str):
    return bind.execute(
        sa.text(
            f"""
            SELECT lower(email) AS folded, COUNT(*) AS n
            FROM {table}
            GROUP BY lower(email)
            HAVING COUNT(*) > 1
            ORDER BY lower(email)
            """
        )
    ).fetchall()


def _ensure_lowercase(table: str) -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(table):
        raise RuntimeError(f"Cannot apply d5a9c3e7b1f2: {table} is missing. The revision was not changed.")
    duplicates = _duplicates(bind, table)
    if duplicates:
        detail = ", ".join(f"{row.folded} ({row.n})" for row in duplicates)
        raise RuntimeError(
            f"Cannot lowercase {table}.email because these addresses differ only by case: {detail}. "
            "Merge the duplicate accounts, then upgrade again."
        )
    op.execute(sa.text(f"UPDATE {table} SET email = lower(email) WHERE email <> lower(email)"))
    op.execute(
        sa.text(
            f"""
            DO $$
            BEGIN
                ALTER TABLE {table}
                    ADD CONSTRAINT ck_{table}_email_lowercase CHECK (email = lower(email));
            EXCEPTION
                WHEN duplicate_object THEN NULL;
            END
            $$
            """
        )
    )


def upgrade() -> None:
    _ensure_lowercase("users")
    _ensure_lowercase("employees")


def downgrade() -> None:
    for table in ("employees", "users"):
        op.execute(sa.text(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS ck_{table}_email_lowercase"))
