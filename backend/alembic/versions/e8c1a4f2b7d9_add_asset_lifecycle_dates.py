"""add optional asset lifecycle dates and useful life

Revision ID: e8c1a4f2b7d9
Revises: d3e9a5b2c7f4
Create Date: 2026-10-01 15:10:00.000000

The production database reached d3e9a5b2c7f4 through Alembic, then application
startup applied backend/sql/add_asset_lifecycle.sql. That patch created these
columns and ck_asset_types_useful_life without updating alembic_version, so an
unconditional ADD COLUMN failed with DuplicateColumn and rolled back.

This revision has not been recorded on that database. upgrade() therefore
checks each object and creates only what is missing. An existing object with a
different type, nullability, default, or check expression aborts the upgrade
before any schema change, and Alembic leaves the version at d3e9a5b2c7f4.

Do not downgrade this revision on a database that already stores lifecycle
values. downgrade() drops the columns.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e8c1a4f2b7d9"
down_revision: Union[str, None] = "d3e9a5b2c7f4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CONSTRAINT_NAME = "ck_asset_types_useful_life"
EXPECTED_CHECK = "useful_life_years is null or useful_life_years > 0"
_COLUMNS = (
    ("asset_types", "useful_life_years", "numeric"),
    ("assets", "first_active_date", "date"),
    ("assets", "in_service_date", "date"),
    ("assets", "manufacturing_date", "date"),
)


def normalize_check_definition(definition: str) -> str:
    """Collapse PostgreSQL's stored CHECK text to the predicate we require."""
    text = definition.lower().replace("::numeric", "")
    if text.startswith("check"):
        text = text[len("check") :]
    text = text.replace("(", " ").replace(")", " ")
    return " ".join(text.split())


def _column(bind, table: str, name: str):
    return bind.execute(
        sa.text(
            """
            SELECT data_type, numeric_precision, numeric_scale, is_nullable,
                   column_default, is_identity, is_generated
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND table_name = :table
              AND column_name = :name
            """
        ),
        {"table": table, "name": name},
    ).mappings().first()


def _checks(bind, table: str):
    return bind.execute(
        sa.text(
            """
            SELECT con.conname AS name,
                   pg_get_constraintdef(con.oid) AS definition,
                   con.convalidated AS validated
            FROM pg_constraint con
            JOIN pg_class rel ON rel.oid = con.conrelid
            JOIN pg_namespace nsp ON nsp.oid = rel.relnamespace
            WHERE nsp.nspname = 'public'
              AND rel.relname = :table
              AND con.contype = 'c'
            """
        ),
        {"table": table},
    ).mappings().all()


def _describe_column(row) -> str:
    if row["data_type"] == "numeric":
        type_name = f"numeric({row['numeric_precision']},{row['numeric_scale']})"
    else:
        type_name = row["data_type"]
    default = "none" if row["column_default"] is None else str(row["column_default"])
    return f"{type_name} nullable={row['is_nullable']} default={default}"


def _column_problems(table: str, name: str, kind: str, row) -> list[str]:
    problems: list[str] = []
    if kind == "numeric":
        precision = row["numeric_precision"]
        scale = row["numeric_scale"]
        if row["data_type"] != "numeric" or int(precision or -1) != 5 or int(scale or -1) != 2:
            problems.append(
                f"{table}.{name} is {_describe_column(row)}; expected numeric(5,2) "
                "nullable=YES with no default"
            )
    elif row["data_type"] != "date":
        problems.append(
            f"{table}.{name} is {_describe_column(row)}; expected date nullable=YES with no default"
        )
    if row["is_nullable"] != "YES":
        problems.append(f"{table}.{name} is NOT NULL; NULL must remain allowed")
    if row["column_default"] is not None:
        problems.append(
            f"{table}.{name} has default {row['column_default']}; expected no default"
        )
    if row["is_identity"] == "YES":
        problems.append(f"{table}.{name} is an identity column; expected a plain nullable column")
    if row["is_generated"] not in (None, "NEVER"):
        problems.append(f"{table}.{name} is generated ({row['is_generated']}); expected a stored column")
    return problems


def _nonpositive_codes(bind) -> list[str]:
    return list(
        bind.execute(
            sa.text(
                """
                SELECT code
                FROM asset_types
                WHERE useful_life_years IS NOT NULL AND useful_life_years <= 0
                ORDER BY code
                """
            )
        ).scalars()
    )


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("LOCK TABLE asset_types IN SHARE ROW EXCLUSIVE MODE"))
    bind.execute(sa.text("LOCK TABLE assets IN SHARE ROW EXCLUSIVE MODE"))

    found = {}
    problems: list[str] = []
    for table, name, kind in _COLUMNS:
        column = _column(bind, table, name)
        found[(table, name)] = column
        if column is not None:
            problems.extend(_column_problems(table, name, kind, column))

    checks = _checks(bind, "asset_types")
    named = next((item for item in checks if item["name"] == CONSTRAINT_NAME), None)
    equivalent = [
        item
        for item in checks
        if item["validated"] and normalize_check_definition(item["definition"]) == EXPECTED_CHECK
    ]
    if named is not None and normalize_check_definition(named["definition"]) != EXPECTED_CHECK:
        problems.append(
            f"{CONSTRAINT_NAME} is {named['definition']}; expected "
            "CHECK (useful_life_years IS NULL OR useful_life_years > 0)"
        )
    elif named is not None and not named["validated"]:
        problems.append(f"{CONSTRAINT_NAME} exists but is NOT VALID")

    if problems:
        detail = "\n".join(f"- {problem}" for problem in problems)
        raise RuntimeError(
            "Lifecycle schema mismatch. Alembic revision e8c1a4f2b7d9 was not applied "
            "and no schema changes were made.\n" + detail
        )

    need_constraint = named is None and not equivalent
    life_column = found[("asset_types", "useful_life_years")]
    if need_constraint and life_column is not None:
        codes = _nonpositive_codes(bind)
        if codes:
            shown = ", ".join(codes[:20])
            extra = len(codes) - 20
            suffix = f" and {extra} more" if extra > 0 else ""
            raise RuntimeError(
                "Lifecycle schema mismatch. Alembic revision e8c1a4f2b7d9 was not applied "
                "and no rows or schema objects were changed. "
                f"{len(codes)} asset_types row(s) have useful_life_years <= 0 "
                f"(codes: {shown}{suffix}). NULL is allowed; zero and negative values are not."
            )

    if life_column is None:
        op.add_column(
            "asset_types",
            sa.Column("useful_life_years", sa.Numeric(5, 2), nullable=True),
        )
    if need_constraint:
        op.create_check_constraint(
            CONSTRAINT_NAME,
            "asset_types",
            "useful_life_years IS NULL OR useful_life_years > 0",
        )
    for table, name, kind in _COLUMNS:
        if kind != "date" or found[(table, name)] is not None:
            continue
        op.add_column(table, sa.Column(name, sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("assets", "manufacturing_date")
    op.drop_column("assets", "in_service_date")
    op.drop_column("assets", "first_active_date")
    op.drop_constraint(CONSTRAINT_NAME, "asset_types", type_="check")
    op.drop_column("asset_types", "useful_life_years")
