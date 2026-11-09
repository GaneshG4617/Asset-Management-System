"""software domain tables, triggers, and indexes

Revision ID: c7e4a9b2f1d8
Revises: b5d2e8f1a3c6
Create Date: 2026-11-04 12:00:00.000000

Additive only. Creates software_* objects. Downgrade drops them and deletes
software data. Hardware tables are not altered.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "c7e4a9b2f1d8"
down_revision: Union[str, None] = "b5d2e8f1a3c6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SOFTWARE_TABLES = (
    "software_attachments",
    "software_history",
    "software_cost_changes",
    "software_renewal_terms",
    "software_allocations",
    "software_subscriptions",
    "software_products",
)


def _table(bind, name: str):
    return bind.execute(
        sa.text(
            """
            SELECT 1
            FROM information_schema.tables
            WHERE table_schema = 'public' AND table_name = :name
            """
        ),
        {"name": name},
    ).first()


def _column(bind, table: str, name: str):
    return bind.execute(
        sa.text(
            """
            SELECT data_type, is_nullable, character_maximum_length,
                   numeric_precision, numeric_scale
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND table_name = :table
              AND column_name = :name
            """
        ),
        {"table": table, "name": name},
    ).mappings().first()


def _require_column(bind, table: str, name: str, *, data_type: str, nullable: bool) -> None:
    row = _column(bind, table, name)
    if row is None:
        raise RuntimeError(
            f"Cannot apply c7e4a9b2f1d8: {table}.{name} is missing on an existing table. "
            "The revision was not changed."
        )
    if row["data_type"] != data_type:
        raise RuntimeError(
            f"Cannot apply c7e4a9b2f1d8: {table}.{name} has type {row['data_type']}, "
            f"expected {data_type}. The revision was not changed."
        )
    expected_null = "YES" if nullable else "NO"
    if row["is_nullable"] != expected_null:
        raise RuntimeError(
            f"Cannot apply c7e4a9b2f1d8: {table}.{name} nullability is {row['is_nullable']}, "
            f"expected {expected_null}. The revision was not changed."
        )


def _has_index(bind, name: str) -> bool:
    return (
        bind.execute(
            sa.text("SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND indexname = :name"),
            {"name": name},
        ).first()
        is not None
    )


def _has_trigger(bind, table: str, name: str) -> bool:
    return (
        bind.execute(
            sa.text(
                """
                SELECT 1
                FROM pg_trigger t
                JOIN pg_class c ON c.oid = t.tgrelid
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = 'public'
                  AND c.relname = :table
                  AND t.tgname = :name
                  AND NOT t.tgisinternal
                """
            ),
            {"table": table, "name": name},
        ).first()
        is not None
    )


def _exec(sql: str) -> None:
    op.execute(sa.text(sql))


def upgrade() -> None:
    bind = op.get_bind()

    _exec(
        """
        CREATE OR REPLACE FUNCTION prevent_software_history_mutation()
        RETURNS TRIGGER AS $$
        BEGIN
            RAISE EXCEPTION 'software_history is immutable — append new events only';
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    _exec(
        """
        CREATE OR REPLACE FUNCTION prevent_software_cost_change_mutation()
        RETURNS TRIGGER AS $$
        BEGIN
            RAISE EXCEPTION 'software_cost_changes is immutable — append new rows only';
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    _exec(
        """
        CREATE OR REPLACE FUNCTION prevent_software_renewal_term_mutation()
        RETURNS TRIGGER AS $$
        BEGIN
            RAISE EXCEPTION 'software_renewal_terms is immutable — append new rows only';
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    _exec(
        """
        CREATE OR REPLACE FUNCTION enforce_software_seat_cap()
        RETURNS TRIGGER AS $$
        DECLARE
            purchased INTEGER;
            open_qty INTEGER;
        BEGIN
            IF NEW.revoked_at IS NOT NULL THEN
                RETURN NEW;
            END IF;

            SELECT seat_count INTO purchased
            FROM software_subscriptions
            WHERE id = NEW.subscription_id
            FOR UPDATE;

            IF purchased IS NULL THEN
                RETURN NEW;
            END IF;

            SELECT COALESCE(SUM(quantity), 0) INTO open_qty
            FROM software_allocations
            WHERE subscription_id = NEW.subscription_id
              AND revoked_at IS NULL
              AND id IS DISTINCT FROM NEW.id;

            open_qty := open_qty + COALESCE(NEW.quantity, 0);

            IF open_qty > purchased THEN
                RAISE EXCEPTION 'Open allocations exceed purchased seat count';
            END IF;

            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )

    if _table(bind, "software_products") is None:
        op.create_table(
            "software_products",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(255), nullable=False),
            sa.Column("vendor_id", sa.Integer(), sa.ForeignKey("vendors.id"), nullable=True),
            sa.Column("category", sa.String(100), nullable=True),
            sa.Column("software_type", sa.String(100), nullable=True),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("website", sa.String(500), nullable=True),
            sa.Column("product_url", sa.String(500), nullable=True),
            sa.Column("status", sa.String(50), nullable=False, server_default="ACTIVE"),
            sa.Column("owner_employee_id", sa.Integer(), sa.ForeignKey("employees.id"), nullable=True),
            sa.Column("department", sa.String(100), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.CheckConstraint(
                "status IN ('ACTIVE', 'INACTIVE', 'ARCHIVED')",
                name="ck_software_products_status",
            ),
        )
    else:
        for name, dtype, nullable in (
            ("name", "character varying", False),
            ("status", "character varying", False),
            ("vendor_id", "integer", True),
            ("owner_employee_id", "integer", True),
            ("notes", "text", True),
        ):
            _require_column(bind, "software_products", name, data_type=dtype, nullable=nullable)

    if _table(bind, "software_subscriptions") is None:
        op.create_table(
            "software_subscriptions",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("product_id", sa.Integer(), sa.ForeignKey("software_products.id", ondelete="CASCADE"), nullable=False),
            sa.Column("plan_name", sa.String(255), nullable=False),
            sa.Column("license_model", sa.String(50), nullable=False),
            sa.Column("billing_cycle", sa.String(50), nullable=False),
            sa.Column("custom_cycle_months", sa.Integer(), nullable=True),
            sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
            sa.Column("unit_price", sa.Numeric(12, 2), nullable=True),
            sa.Column("period_cost", sa.Numeric(12, 2), nullable=True),
            sa.Column("seat_count", sa.Integer(), nullable=True),
            sa.Column("current_period_spend", sa.Numeric(12, 2), nullable=True),
            sa.Column("budget_amount", sa.Numeric(12, 2), nullable=True),
            sa.Column("start_date", sa.Date(), nullable=False),
            sa.Column("renewal_date", sa.Date(), nullable=True),
            sa.Column("trial_end_date", sa.Date(), nullable=True),
            sa.Column("cancellation_effective_date", sa.Date(), nullable=True),
            sa.Column("auto_renew", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("status", sa.String(50), nullable=False, server_default="ACTIVE"),
            sa.Column("contract_reference", sa.String(255), nullable=True),
            sa.Column("purchase_order_reference", sa.String(255), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        )
    else:
        for name, dtype, nullable in (
            ("product_id", "integer", False),
            ("plan_name", "character varying", False),
            ("custom_cycle_months", "integer", True),
            ("trial_end_date", "date", True),
            ("cancellation_effective_date", "date", True),
            ("unit_price", "numeric", True),
            ("period_cost", "numeric", True),
            ("seat_count", "integer", True),
        ):
            _require_column(bind, "software_subscriptions", name, data_type=dtype, nullable=nullable)

    if _table(bind, "software_allocations") is None:
        op.create_table(
            "software_allocations",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("subscription_id", sa.Integer(), sa.ForeignKey("software_subscriptions.id", ondelete="CASCADE"), nullable=False),
            sa.Column("target_type", sa.String(50), nullable=False),
            sa.Column("employee_id", sa.Integer(), sa.ForeignKey("employees.id"), nullable=True),
            sa.Column("department", sa.String(100), nullable=True),
            sa.Column("label", sa.String(255), nullable=True),
            sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("allocated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        )
    else:
        _require_column(bind, "software_allocations", "subscription_id", data_type="integer", nullable=False)
        _require_column(bind, "software_allocations", "quantity", data_type="integer", nullable=False)
        _require_column(bind, "software_allocations", "revoked_at", data_type="timestamp with time zone", nullable=True)

    if _table(bind, "software_renewal_terms") is None:
        op.create_table(
            "software_renewal_terms",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("subscription_id", sa.Integer(), sa.ForeignKey("software_subscriptions.id", ondelete="CASCADE"), nullable=False),
            sa.Column("renewed_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.Column("actor_email", sa.String(255), nullable=True),
            sa.Column("performed_by", sa.String(255), nullable=True),
            sa.Column("previous_plan_name", sa.String(255), nullable=False),
            sa.Column("new_plan_name", sa.String(255), nullable=False),
            sa.Column("previous_start_date", sa.Date(), nullable=False),
            sa.Column("new_start_date", sa.Date(), nullable=False),
            sa.Column("previous_renewal_date", sa.Date(), nullable=True),
            sa.Column("new_renewal_date", sa.Date(), nullable=True),
            sa.Column("previous_billing_cycle", sa.String(50), nullable=False),
            sa.Column("new_billing_cycle", sa.String(50), nullable=False),
            sa.Column("previous_custom_cycle_months", sa.Integer(), nullable=True),
            sa.Column("new_custom_cycle_months", sa.Integer(), nullable=True),
            sa.Column("license_model", sa.String(50), nullable=False),
            sa.Column("currency", sa.String(3), nullable=False),
            sa.Column("previous_unit_price", sa.Numeric(12, 2), nullable=True),
            sa.Column("new_unit_price", sa.Numeric(12, 2), nullable=True),
            sa.Column("previous_period_cost", sa.Numeric(12, 2), nullable=True),
            sa.Column("new_period_cost", sa.Numeric(12, 2), nullable=True),
            sa.Column("previous_seat_count", sa.Integer(), nullable=True),
            sa.Column("new_seat_count", sa.Integer(), nullable=True),
            sa.Column("auto_renew", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("contract_reference", sa.String(255), nullable=True),
            sa.Column("purchase_order_reference", sa.String(255), nullable=True),
        )

    if _table(bind, "software_cost_changes") is None:
        op.create_table(
            "software_cost_changes",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("subscription_id", sa.Integer(), sa.ForeignKey("software_subscriptions.id", ondelete="CASCADE"), nullable=False),
            sa.Column("source", sa.String(20), nullable=False),
            sa.Column("renewal_term_id", sa.Integer(), sa.ForeignKey("software_renewal_terms.id"), nullable=True),
            sa.Column("previous_unit_price", sa.Numeric(12, 2), nullable=True),
            sa.Column("new_unit_price", sa.Numeric(12, 2), nullable=True),
            sa.Column("previous_period_cost", sa.Numeric(12, 2), nullable=True),
            sa.Column("new_period_cost", sa.Numeric(12, 2), nullable=True),
            sa.Column("previous_seat_count", sa.Integer(), nullable=True),
            sa.Column("new_seat_count", sa.Integer(), nullable=True),
            sa.Column("previous_currency", sa.String(3), nullable=True),
            sa.Column("new_currency", sa.String(3), nullable=True),
            sa.Column("previous_billing_cycle", sa.String(50), nullable=True),
            sa.Column("new_billing_cycle", sa.String(50), nullable=True),
            sa.Column("previous_custom_cycle_months", sa.Integer(), nullable=True),
            sa.Column("new_custom_cycle_months", sa.Integer(), nullable=True),
            sa.Column("actor_email", sa.String(255), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.CheckConstraint("source IN ('EDIT', 'RENEWAL')", name="ck_software_cost_changes_source"),
        )
    else:
        _require_column(bind, "software_cost_changes", "source", data_type="character varying", nullable=False)
        _require_column(bind, "software_cost_changes", "renewal_term_id", data_type="integer", nullable=True)

    if _table(bind, "software_history") is None:
        op.create_table(
            "software_history",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("product_id", sa.Integer(), sa.ForeignKey("software_products.id", ondelete="CASCADE"), nullable=False),
            sa.Column("subscription_id", sa.Integer(), sa.ForeignKey("software_subscriptions.id"), nullable=True),
            sa.Column("action", sa.String(50), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("performed_by", sa.String(255), nullable=True),
            sa.Column("actor_email", sa.String(255), nullable=True),
            sa.Column("event_date", sa.Date(), nullable=True),
            sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        )

    if _table(bind, "software_attachments") is None:
        op.create_table(
            "software_attachments",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("product_id", sa.Integer(), sa.ForeignKey("software_products.id", ondelete="CASCADE"), nullable=False),
            sa.Column("kind", sa.String(50), nullable=False),
            sa.Column("original_filename", sa.String(255), nullable=False),
            sa.Column("stored_filename", sa.String(255), nullable=False),
            sa.Column("content_type", sa.String(100), nullable=False),
            sa.Column("size_bytes", sa.Integer(), nullable=False),
            sa.Column("file_data", sa.LargeBinary(), nullable=False),
            sa.Column("uploaded_by", sa.String(255), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        )

    indexes = (
        ("ix_software_products_name", "software_products", ["name"], False, None),
        ("ix_software_products_status", "software_products", ["status"], False, None),
        ("ix_software_subscriptions_renewal_date", "software_subscriptions", ["renewal_date"], False, None),
        ("ix_software_subscriptions_product_status", "software_subscriptions", ["product_id", "status"], False, None),
        ("ix_software_allocations_employee_open", "software_allocations", ["employee_id", "revoked_at"], False, None),
        (
            "uq_software_allocations_one_open_employee",
            "software_allocations",
            ["subscription_id", "employee_id"],
            True,
            "revoked_at IS NULL AND target_type = 'EMPLOYEE' AND employee_id IS NOT NULL",
        ),
    )
    for name, table, cols, unique, where in indexes:
        if not _has_index(bind, name):
            op.create_index(name, table, cols, unique=unique, postgresql_where=sa.text(where) if where else None)

    triggers = (
        ("software_products", "trg_software_products_updated_at", "BEFORE UPDATE", "set_updated_at()"),
        ("software_subscriptions", "trg_software_subscriptions_updated_at", "BEFORE UPDATE", "set_updated_at()"),
        ("software_allocations", "trg_software_allocations_seat_cap", "BEFORE INSERT OR UPDATE", "enforce_software_seat_cap()"),
        ("software_renewal_terms", "trg_software_renewal_terms_no_update", "BEFORE UPDATE", "prevent_software_renewal_term_mutation()"),
        ("software_renewal_terms", "trg_software_renewal_terms_no_delete", "BEFORE DELETE", "prevent_software_renewal_term_mutation()"),
        ("software_cost_changes", "trg_software_cost_changes_no_update", "BEFORE UPDATE", "prevent_software_cost_change_mutation()"),
        ("software_cost_changes", "trg_software_cost_changes_no_delete", "BEFORE DELETE", "prevent_software_cost_change_mutation()"),
        ("software_history", "trg_software_history_no_update", "BEFORE UPDATE", "prevent_software_history_mutation()"),
        ("software_history", "trg_software_history_no_delete", "BEFORE DELETE", "prevent_software_history_mutation()"),
    )
    for table, name, when, fn in triggers:
        if not _has_trigger(bind, table, name):
            _exec(
                f"CREATE TRIGGER {name} {when} ON {table} "
                f"FOR EACH ROW EXECUTE PROCEDURE {fn};"
            )


def downgrade() -> None:
    bind = op.get_bind()
    for table, name in (
        ("software_history", "trg_software_history_no_delete"),
        ("software_history", "trg_software_history_no_update"),
        ("software_cost_changes", "trg_software_cost_changes_no_delete"),
        ("software_cost_changes", "trg_software_cost_changes_no_update"),
        ("software_renewal_terms", "trg_software_renewal_terms_no_delete"),
        ("software_renewal_terms", "trg_software_renewal_terms_no_update"),
        ("software_allocations", "trg_software_allocations_seat_cap"),
        ("software_subscriptions", "trg_software_subscriptions_updated_at"),
        ("software_products", "trg_software_products_updated_at"),
    ):
        if _has_trigger(bind, table, name):
            _exec(f"DROP TRIGGER IF EXISTS {name} ON {table}")

    for name in (
        "uq_software_allocations_one_open_employee",
        "ix_software_allocations_employee_open",
        "ix_software_subscriptions_product_status",
        "ix_software_subscriptions_renewal_date",
        "ix_software_products_status",
        "ix_software_products_name",
    ):
        if _has_index(bind, name):
            op.drop_index(name)

    for table in SOFTWARE_TABLES:
        if _table(bind, table) is not None:
            op.drop_table(table)

    _exec("DROP FUNCTION IF EXISTS enforce_software_seat_cap()")
    _exec("DROP FUNCTION IF EXISTS prevent_software_renewal_term_mutation()")
    _exec("DROP FUNCTION IF EXISTS prevent_software_cost_change_mutation()")
    _exec("DROP FUNCTION IF EXISTS prevent_software_history_mutation()")
