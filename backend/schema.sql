-- =============================================================================
-- Asset Tracking System — PostgreSQL Schema (V1)
-- =============================================================================
-- Purpose:
--   Track physical assets from vendor → inventory → assignment → return /
--   reassignment / repair → disposal, with an immutable history timeline.
--
-- Design rules encoded here:
--   1. Current status lives on assets.status (AVAILABLE, ASSIGNED, ...)
--   2. Lifecycle events live only in asset_history (append-only)
--   3. A used asset is retired with DUMPED, never deleted. Only a record added by
--      mistake (no assignment, repair, return or lifecycle event) may be deleted.
--   4. At most ONE active assignment per asset (returned_date IS NULL)
--
-- Usage (fresh database only):
--   CREATE DATABASE asset_tracking;
--   psql -U postgres -d asset_tracking -f backend/schema.sql
-- This snapshot already includes lifecycle columns. It does not write
-- alembic_version. Do not replay historical Alembic revisions on top of it.
-- An existing database is upgraded only with `alembic upgrade head`.
-- =============================================================================

BEGIN;

-- -----------------------------------------------------------------------------
-- Helper: keep updated_at current
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- -----------------------------------------------------------------------------
-- Helper: block UPDATE/DELETE on immutable history
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION prevent_history_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'asset_history is immutable — append new events only';
END;
$$ LANGUAGE plpgsql;

-- =============================================================================
-- 1) AUTH / APP USERS
-- =============================================================================
-- IT admins who log into the system (not the same as employees who hold assets).

CREATE TABLE users (
    id              SERIAL PRIMARY KEY,
    email           VARCHAR(255) NOT NULL,
    full_name       VARCHAR(255) NOT NULL,
    hashed_password VARCHAR(255) NOT NULL,
    role            VARCHAR(50)  NOT NULL DEFAULT 'Admin',
    permissions     JSONB        NOT NULL DEFAULT '{}'::jsonb,
    is_active       BOOLEAN      NOT NULL DEFAULT TRUE,
    token_version   INTEGER      NOT NULL DEFAULT 0,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_users_email UNIQUE (email),
    CONSTRAINT ck_users_role CHECK (role IN ('Admin', 'User')),
    CONSTRAINT ck_users_email_format CHECK (position('@' IN email) > 1),
    CONSTRAINT ck_users_email_lowercase CHECK (email = lower(email))
);

CREATE INDEX ix_users_is_active ON users (is_active);

CREATE TRIGGER trg_users_updated_at
BEFORE UPDATE ON users
FOR EACH ROW EXECUTE PROCEDURE set_updated_at();

COMMENT ON TABLE users IS 'Application login accounts (IT Admin). Separate from employees. Employees never sign in.';

-- One row per sign-in. No token and no password are stored. Idle for 30 minutes,
-- or past the eight-hour absolute expiry, is rejected. Activity does not move
-- absolute_expires_at.
CREATE TABLE user_sessions (
    id                   UUID PRIMARY KEY,
    user_id              INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    token_version        INTEGER NOT NULL,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_activity_at     TIMESTAMPTZ NOT NULL,
    absolute_expires_at  TIMESTAMPTZ NOT NULL
);

CREATE INDEX ix_user_sessions_user_id ON user_sessions (user_id);
CREATE INDEX ix_user_sessions_last_activity_at ON user_sessions (last_activity_at);
CREATE INDEX ix_user_sessions_absolute_expires_at ON user_sessions (absolute_expires_at);

COMMENT ON TABLE user_sessions IS 'Server-side login sessions. Not linked to employees.';

CREATE TABLE password_reset_otps (
    id          SERIAL PRIMARY KEY,
    email       VARCHAR(255) NOT NULL,
    otp_hash    VARCHAR(255) NOT NULL,
    expires_at  TIMESTAMPTZ  NOT NULL,
    attempts    INTEGER      NOT NULL DEFAULT 0,
    used_at     TIMESTAMPTZ,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_password_reset_otps_email ON password_reset_otps (email);

COMMENT ON TABLE password_reset_otps IS 'Hashed one-time codes for unauthenticated password resets.';

-- =============================================================================
-- 2) EMPLOYEES
-- =============================================================================
-- People who can be assigned assets.

CREATE TABLE employees (
    id             SERIAL PRIMARY KEY,
    employee_code  VARCHAR(50)  NOT NULL,
    name           VARCHAR(255) NOT NULL,
    email          VARCHAR(255) NOT NULL,
    department     VARCHAR(100) NOT NULL,
    designation    VARCHAR(100) NOT NULL,
    location       VARCHAR(100) NOT NULL,
    joining_date   DATE         NULL,
    status         VARCHAR(50)  NOT NULL DEFAULT 'Active',
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_employees_code UNIQUE (employee_code),
    CONSTRAINT uq_employees_email UNIQUE (email),
    CONSTRAINT ck_employees_status CHECK (status IN ('Active', 'Inactive')),
    CONSTRAINT ck_employees_email_format CHECK (position('@' IN email) > 1),
    CONSTRAINT ck_employees_email_lowercase CHECK (email = lower(email))
);

CREATE INDEX ix_employees_name ON employees (name);
CREATE INDEX ix_employees_department ON employees (department);
CREATE INDEX ix_employees_location ON employees (location);
CREATE INDEX ix_employees_status ON employees (status);

CREATE TRIGGER trg_employees_updated_at
BEFORE UPDATE ON employees
FOR EACH ROW EXECUTE PROCEDURE set_updated_at();

COMMENT ON TABLE employees IS 'Staff who can hold company assets.';
COMMENT ON COLUMN employees.status IS 'Active employees can receive new assignments.';

-- =============================================================================
-- 3) VENDORS
-- =============================================================================
-- Where assets were purchased / repaired from.

CREATE TABLE vendors (
    id             SERIAL PRIMARY KEY,
    vendor_code    VARCHAR(50)  NOT NULL,
    name           VARCHAR(255) NOT NULL,
    contact_person VARCHAR(255) NULL,
    email          VARCHAR(255) NULL,
    phone          VARCHAR(50)  NULL,
    address        TEXT         NULL,
    gst_number     VARCHAR(50)  NULL,
    status         VARCHAR(50)  NOT NULL DEFAULT 'Active',
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_vendors_code UNIQUE (vendor_code),
    CONSTRAINT ck_vendors_status CHECK (status IN ('Active', 'Inactive'))
);

CREATE INDEX ix_vendors_name ON vendors (name);
CREATE INDEX ix_vendors_status ON vendors (status);

CREATE TRIGGER trg_vendors_updated_at
BEFORE UPDATE ON vendors
FOR EACH ROW EXECUTE PROCEDURE set_updated_at();

COMMENT ON TABLE vendors IS 'Suppliers for purchase and optionally repair work.';

-- =============================================================================
-- 4) ASSET TYPES (lookup)
-- =============================================================================

CREATE TABLE asset_types (
    id                 SERIAL PRIMARY KEY,
    code               VARCHAR(20)  NOT NULL,
    name               VARCHAR(100) NOT NULL,
    useful_life_years  NUMERIC(5, 2) NULL,
    track_lifecycle    BOOLEAN      NOT NULL DEFAULT TRUE,
    is_active          BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at         TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_asset_types_code UNIQUE (code),
    CONSTRAINT uq_asset_types_name UNIQUE (name),
    CONSTRAINT ck_asset_types_code CHECK (code ~ '^[A-Z0-9]{2,10}$'),
    CONSTRAINT ck_asset_types_useful_life CHECK (
        useful_life_years IS NULL OR useful_life_years > 0
    )
);

COMMENT ON TABLE asset_types IS 'Lookup: LAP, MON, KEY, MOU, SSD, CBL, OTH.';
COMMENT ON COLUMN asset_types.code IS 'Used in asset codes, e.g. AST-LAP-00001.';
COMMENT ON COLUMN asset_types.useful_life_years IS
    'Optional expected useful life in years. Null means age stays informational.';

-- Unique asset types only (source-list duplicates removed)
INSERT INTO asset_types (code, name) VALUES
    ('HDD', 'HARD DISK'),
    ('PWRCABLE', 'POWER CABLE'),
    ('HDMITV', 'HDMI CABLE TV'),
    ('R45', 'R45 CABLE'),
    ('TEL', 'TELEPHONE'),
    ('MOBILE', 'Mobile Phone'),
    ('PRINTER', 'Printer'),
    ('CAMERA', 'Camera'),
    ('TV', 'TV'),
    ('SERVER', 'Server'),
    ('DLINKCAT', 'D LINK CABLE CAT'),
    ('NETCABLE', 'NET CABLE'),
    ('RAM', 'RAM'),
    ('CHARGE', 'CHARGE'),
    ('MONITOR', 'monitor'),
    ('KEYBD', 'KEYBOARD'),
    ('DOORLOCK', 'MAIN DOOR LOCK'),
    ('ADAPTER', 'Adapter'),
    ('TVFITBOX', 'TV FITING BOX'),
    ('PS2PIN', 'POWER SUPPLY 2 PIN'),
    ('PS3PIN', 'POWER SUPPLY 3 PIN'),
    ('VGA', 'VGA CABLE'),
    ('SSD', 'SSD'),
    ('JIOBOX', 'JIO SET BOX'),
    ('ROUTER', 'ROUTER'),
    ('PSUGEN', 'POWER SUPPLY ()'),
    ('MOUSE', 'mouse'),
    ('SPKTV', 'speaker (tv)'),
    ('POPESW', 'pope switch'),
    ('MSOFFPP', 'Mircosoft office pp'),
    ('LAPBATT', 'laptop battery'),
    ('PSU', 'power supply'),
    ('CPUFAN', 'cpu fan'),
    ('TPLINKADP', 'TP LINK NETWORK ADAPTER'),
    ('DVDWR', 'DVD WRITER'),
    ('WIFIUSB', 'WIFI ADAPTER USB'),
    ('WIN10PRO', 'windows 10 pro'),
    ('DLINKPP', 'D LINK 24 PORT PATCH PANEL'),
    ('BLUESPK', 'blue speaker'),
    ('CART2PK', 'cartridges 2 pack'),
    ('CPU', 'CPU'),
    ('LAPTOP', 'Laptop'),
    ('DESKTOP', 'Desktop'),
    ('OTHER', 'Other')
ON CONFLICT (code) DO NOTHING;

-- =============================================================================
-- 5) ASSETS (core inventory record)
-- =============================================================================
-- One row = one physical asset. Retire a real asset with status = DUMPED.
-- An asset added by mistake may be deleted; its history is removed with it.
-- serial_number is empty only for assets added from a stock count, until someone
-- records it. The app asks for a serial whenever an asset is added.

CREATE TABLE assets (
    id              SERIAL PRIMARY KEY,
    asset_code      VARCHAR(50)    NOT NULL,
    asset_type_id   INTEGER        NOT NULL,
    vendor_id       INTEGER        NULL,
    brand           VARCHAR(100)   NOT NULL,
    model           VARCHAR(100)   NOT NULL,
    serial_number   VARCHAR(100)   NULL,
    purchase_date   DATE           NULL,
    purchase_cost   NUMERIC(12, 2) NULL,
    received_date   DATE           NULL,
    first_active_date DATE         NULL,
    in_service_date DATE           NULL,
    manufacturing_date DATE        NULL,
    location        VARCHAR(100)   NULL,
    status          VARCHAR(50)    NOT NULL DEFAULT 'AVAILABLE',
    condition       VARCHAR(50)    NOT NULL DEFAULT 'New',
    notes           TEXT           NULL,
    warranty_months INTEGER        NULL,
    warranty_expiry_date DATE      NULL,
    dumped_at       DATE           NULL,
    dump_reason     TEXT           NULL,
    lost_at         DATE           NULL,
    lost_reason     TEXT           NULL,
    health_status   VARCHAR(20)    NULL,
    created_at      TIMESTAMPTZ    NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ    NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_assets_code UNIQUE (asset_code),
    CONSTRAINT uq_assets_serial UNIQUE (serial_number),
    CONSTRAINT fk_assets_type
        FOREIGN KEY (asset_type_id) REFERENCES asset_types (id) ON DELETE RESTRICT,
    CONSTRAINT fk_assets_vendor
        FOREIGN KEY (vendor_id) REFERENCES vendors (id) ON DELETE SET NULL,
    CONSTRAINT ck_assets_status CHECK (
        status IN ('AVAILABLE', 'ASSIGNED', 'UNDER_REPAIR', 'DUMPED', 'LOST')
    ),
    CONSTRAINT ck_assets_condition CHECK (
        condition IN ('New', 'Refurbished', 'Fair', 'Damaged', 'Beyond Repair', 'Obsolete')
    ),
    CONSTRAINT ck_assets_purchase_cost CHECK (
        purchase_cost IS NULL OR purchase_cost >= 0
    ),
    CONSTRAINT ck_assets_received_after_purchase CHECK (
        purchase_date IS NULL
        OR received_date IS NULL
        OR received_date >= purchase_date
    ),
    CONSTRAINT ck_assets_dump_fields CHECK (
        (status = 'DUMPED' AND dumped_at IS NOT NULL AND dump_reason IS NOT NULL)
        OR (status <> 'DUMPED' AND dumped_at IS NULL)
    ),
    CONSTRAINT ck_assets_lost_fields CHECK (
        (status = 'LOST' AND lost_at IS NOT NULL AND lost_reason IS NOT NULL)
        OR (status <> 'LOST' AND lost_at IS NULL AND lost_reason IS NULL)
    ),
    CONSTRAINT ck_assets_warranty_months CHECK (
        warranty_months IS NULL OR warranty_months IN (3, 6, 12, 24, 36, 60)
    )
);

CREATE INDEX ix_assets_type ON assets (asset_type_id);
CREATE INDEX ix_assets_vendor ON assets (vendor_id);
CREATE INDEX ix_assets_status ON assets (status);
CREATE INDEX ix_assets_brand ON assets (brand);
CREATE INDEX ix_assets_model ON assets (model);
CREATE INDEX ix_assets_location ON assets (location);
CREATE INDEX ix_assets_purchase_date ON assets (purchase_date);
CREATE INDEX ix_assets_warranty_expiry ON assets (warranty_expiry_date);

CREATE TRIGGER trg_assets_updated_at
BEFORE UPDATE ON assets
FOR EACH ROW EXECUTE PROCEDURE set_updated_at();

COMMENT ON TABLE assets IS 'Physical assets. Retire with status=DUMPED; delete only records added by mistake.';
COMMENT ON COLUMN assets.status IS 'Current state only. Lifecycle detail is in asset_history.';
COMMENT ON COLUMN assets.dumped_at IS 'Set when status becomes DUMPED; retained forever.';
COMMENT ON COLUMN assets.dump_reason IS 'Why the asset was disposed.';
COMMENT ON COLUMN assets.warranty_months IS 'Preset coverage: 3, 6, 12, 24, 36, or 60 months.';
COMMENT ON COLUMN assets.warranty_expiry_date IS 'Computed from purchase_date + warranty_months.';
COMMENT ON COLUMN assets.first_active_date IS
    'When a laptop or desktop first became operational. Preferred age date for those types.';
COMMENT ON COLUMN assets.in_service_date IS
    'When a non-computer asset was installed or put into use. Preferred age date for those types.';
COMMENT ON COLUMN assets.manufacturing_date IS
    'Supporting manufacture date. Not used to calculate operational age.';

-- =============================================================================
-- 5b) ASSET ATTACHMENTS (bills and warranty cards)
-- =============================================================================

CREATE TABLE asset_attachments (
    id                SERIAL PRIMARY KEY,
    asset_id          INTEGER        NOT NULL,
    kind              VARCHAR(20)    NOT NULL,
    original_filename VARCHAR(255)   NOT NULL,
    stored_filename   VARCHAR(255)   NOT NULL,
    content_type      VARCHAR(100)   NOT NULL,
    size_bytes        INTEGER        NOT NULL,
    file_data         BYTEA          NOT NULL,
    uploaded_by       VARCHAR(255)   NULL,
    created_at        TIMESTAMPTZ    NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_asset_attachments_asset
        FOREIGN KEY (asset_id) REFERENCES assets (id) ON DELETE CASCADE,
    CONSTRAINT ck_asset_attachments_kind CHECK (
        kind IN ('BILL', 'WARRANTY_CARD')
    ),
    CONSTRAINT ck_asset_attachments_size CHECK (size_bytes > 0)
);

CREATE INDEX ix_asset_attachments_asset ON asset_attachments (asset_id);

COMMENT ON TABLE asset_attachments IS 'Purchase bills and warranty cards. File bytes live in file_data.';
COMMENT ON COLUMN asset_attachments.file_data IS 'Raw file contents stored in PostgreSQL.';

-- =============================================================================
-- 6) ASSET SPECIFICATIONS (1:1, type-dependent fields)
-- =============================================================================
-- Common typed columns for filters/reports + JSONB for rare extras.
-- Only fill columns relevant to the asset type (others stay NULL).

CREATE TABLE asset_specifications (
    id                SERIAL PRIMARY KEY,
    asset_id          INTEGER NOT NULL,
    -- Laptop / desktop
    processor         VARCHAR(100) NULL,
    generation        VARCHAR(50)  NULL,
    ram               VARCHAR(50)  NULL,
    ram_type          VARCHAR(50)  NULL,
    storage           VARCHAR(50)  NULL,
    storage_type      VARCHAR(50)  NULL,
    gpu               VARCHAR(100) NULL,
    gpu_memory        VARCHAR(50)  NULL,
    operating_system  VARCHAR(100) NULL,
    -- Monitor / laptop display
    screen_size       VARCHAR(50)  NULL,
    resolution        VARCHAR(50)  NULL,
    panel_type        VARCHAR(50)  NULL,
    ports             VARCHAR(255) NULL,
    -- Keyboard / mouse
    connection_type   VARCHAR(50)  NULL,
    -- Storage device
    storage_capacity  VARCHAR(50)  NULL,
    interface         VARCHAR(50)  NULL,
    -- Cable
    cable_type        VARCHAR(50)  NULL,
    length            VARCHAR(50)  NULL,
    connector         VARCHAR(100) NULL,
    -- Escape hatch for uncommon fields
    other_details     JSONB        NULL,
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_asset_specifications_asset UNIQUE (asset_id),
    CONSTRAINT fk_asset_specifications_asset
        FOREIGN KEY (asset_id) REFERENCES assets (id) ON DELETE CASCADE
);

CREATE TRIGGER trg_asset_specifications_updated_at
BEFORE UPDATE ON asset_specifications
FOR EACH ROW EXECUTE PROCEDURE set_updated_at();

COMMENT ON TABLE asset_specifications IS 'Type-specific tech specs; 1:1 with assets.';

-- =============================================================================
-- 7) ASSET ASSIGNMENTS
-- =============================================================================
-- Full custody history. Current holder = row where returned_date IS NULL.

CREATE TABLE asset_assignments (
    id              SERIAL PRIMARY KEY,
    assignment_code VARCHAR(50)  NOT NULL,
    asset_id        INTEGER      NOT NULL,
    assignment_kind VARCHAR(20)  NOT NULL DEFAULT 'employee',
    employee_id     INTEGER      NULL,
    team_department VARCHAR(100) NULL,
    assigned_date   DATE         NOT NULL,
    returned_date   DATE         NULL,
    assigned_by     VARCHAR(255) NULL,
    condition       VARCHAR(50)  NULL,
    remarks         TEXT         NULL,
    accessories     JSONB        NULL,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_asset_assignments_code UNIQUE (assignment_code),
    CONSTRAINT fk_asset_assignments_asset
        FOREIGN KEY (asset_id) REFERENCES assets (id) ON DELETE RESTRICT,
    CONSTRAINT fk_asset_assignments_employee
        FOREIGN KEY (employee_id) REFERENCES employees (id) ON DELETE RESTRICT,
    CONSTRAINT ck_asset_assignments_kind CHECK (assignment_kind IN ('employee', 'team')),
    CONSTRAINT ck_asset_assignments_target CHECK (
        (assignment_kind = 'employee' AND employee_id IS NOT NULL AND team_department IS NULL)
        OR
        (assignment_kind = 'team' AND team_department IS NOT NULL AND employee_id IS NULL)
    ),
    CONSTRAINT ck_asset_assignments_dates CHECK (
        returned_date IS NULL OR returned_date >= assigned_date
    ),
    CONSTRAINT ck_asset_assignments_condition CHECK (
        condition IS NULL OR condition IN ('New', 'Refurbished', 'Fair', 'Damaged', 'Beyond Repair', 'Obsolete')
    )
);

-- Only one open assignment per asset at a time
CREATE UNIQUE INDEX uq_asset_assignments_one_active
    ON asset_assignments (asset_id)
    WHERE returned_date IS NULL;

CREATE INDEX ix_asset_assignments_asset ON asset_assignments (asset_id);
CREATE INDEX ix_asset_assignments_employee ON asset_assignments (employee_id);
CREATE INDEX ix_asset_assignments_assigned_date ON asset_assignments (assigned_date);
CREATE INDEX ix_asset_assignments_team_department ON asset_assignments (team_department);

COMMENT ON TABLE asset_assignments IS 'Custody periods. returned_date NULL = currently assigned. kind employee = one person; kind team = a department plus assignment_members.';

CREATE TABLE assignment_members (
    id            SERIAL PRIMARY KEY,
    assignment_id INTEGER     NOT NULL,
    employee_id   INTEGER     NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_assignment_members UNIQUE (assignment_id, employee_id),
    CONSTRAINT fk_assignment_members_assignment
        FOREIGN KEY (assignment_id) REFERENCES asset_assignments (id) ON DELETE CASCADE,
    CONSTRAINT fk_assignment_members_employee
        FOREIGN KEY (employee_id) REFERENCES employees (id) ON DELETE RESTRICT
);

CREATE INDEX ix_assignment_members_assignment ON assignment_members (assignment_id);
CREATE INDEX ix_assignment_members_employee ON assignment_members (employee_id);

COMMENT ON TABLE assignment_members IS 'Employees sharing a team assignment. At least one member is required in application logic.';

-- =============================================================================
-- 8) ASSET RETURNS
-- =============================================================================
-- Explicit return records (accessories checklist, condition at return).

CREATE TABLE asset_returns (
    id            SERIAL PRIMARY KEY,
    asset_id      INTEGER     NOT NULL,
    employee_id   INTEGER     NULL,
    assignment_id INTEGER     NULL,
    return_date   DATE        NOT NULL,
    condition     VARCHAR(50) NULL,
    accessories   JSONB       NULL,
    remarks       TEXT        NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_asset_returns_asset
        FOREIGN KEY (asset_id) REFERENCES assets (id) ON DELETE RESTRICT,
    CONSTRAINT fk_asset_returns_employee
        FOREIGN KEY (employee_id) REFERENCES employees (id) ON DELETE RESTRICT,
    CONSTRAINT fk_asset_returns_assignment
        FOREIGN KEY (assignment_id) REFERENCES asset_assignments (id) ON DELETE SET NULL,
    CONSTRAINT ck_asset_returns_condition CHECK (
        condition IS NULL OR condition IN ('New', 'Refurbished', 'Fair', 'Damaged', 'Beyond Repair', 'Obsolete')
    )
);

CREATE INDEX ix_asset_returns_asset ON asset_returns (asset_id);
CREATE INDEX ix_asset_returns_employee ON asset_returns (employee_id);
CREATE INDEX ix_asset_returns_date ON asset_returns (return_date);

COMMENT ON TABLE asset_returns IS 'Return events with condition and accessories checklist.';
COMMENT ON COLUMN asset_returns.accessories IS 'JSON e.g. {"charger": true, "bag": false, "mouse": true}';

-- =============================================================================
-- 9) ASSET REPAIRS
-- =============================================================================

CREATE TABLE asset_repairs (
    id               SERIAL PRIMARY KEY,
    asset_id         INTEGER        NOT NULL,
    repair_date      DATE           NOT NULL,
    problem          TEXT           NOT NULL,
    repair_vendor    VARCHAR(255)   NULL,
    repair_cost      NUMERIC(12, 2) NULL,
    returned_date    DATE           NULL,
    status           VARCHAR(50)    NOT NULL DEFAULT 'In Progress',
    previous_status  VARCHAR(50)    NULL,
    remarks          TEXT           NULL,
    created_at       TIMESTAMPTZ    NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ    NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_asset_repairs_asset
        FOREIGN KEY (asset_id) REFERENCES assets (id) ON DELETE RESTRICT,
    CONSTRAINT ck_asset_repairs_status CHECK (
        status IN ('In Progress', 'Completed', 'Cancelled')
    ),
    CONSTRAINT ck_asset_repairs_cost CHECK (
        repair_cost IS NULL OR repair_cost >= 0
    ),
    CONSTRAINT ck_asset_repairs_dates CHECK (
        returned_date IS NULL OR returned_date >= repair_date
    ),
    CONSTRAINT ck_asset_repairs_previous_status CHECK (
        previous_status IS NULL
        OR previous_status IN ('AVAILABLE', 'ASSIGNED', 'UNDER_REPAIR', 'DUMPED', 'LOST')
    )
);

CREATE INDEX ix_asset_repairs_asset ON asset_repairs (asset_id);
CREATE INDEX ix_asset_repairs_status ON asset_repairs (status);
CREATE INDEX ix_asset_repairs_date ON asset_repairs (repair_date);

CREATE TRIGGER trg_asset_repairs_updated_at
BEFORE UPDATE ON asset_repairs
FOR EACH ROW EXECUTE PROCEDURE set_updated_at();

COMMENT ON TABLE asset_repairs IS 'Repair tickets. previous_status used when repair completes.';

-- =============================================================================
-- 10) ASSET HISTORY (immutable timeline)
-- =============================================================================
-- Append-only. Answers: who had it, when repaired, when dumped, etc.

CREATE TABLE asset_history (
    id                SERIAL PRIMARY KEY,
    asset_id          INTEGER      NOT NULL,
    action            VARCHAR(50)  NOT NULL,
    from_employee_id  INTEGER      NULL,
    to_employee_id    INTEGER      NULL,
    description       TEXT         NOT NULL,
    performed_by      VARCHAR(255) NULL,
    actor_email       VARCHAR(255) NULL,
    event_date        DATE         NULL,
    metadata          JSONB        NULL,
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_asset_history_asset
        FOREIGN KEY (asset_id) REFERENCES assets (id) ON DELETE CASCADE,
    CONSTRAINT fk_asset_history_from_employee
        FOREIGN KEY (from_employee_id) REFERENCES employees (id) ON DELETE SET NULL,
    CONSTRAINT fk_asset_history_to_employee
        FOREIGN KEY (to_employee_id) REFERENCES employees (id) ON DELETE SET NULL,
    CONSTRAINT ck_asset_history_action CHECK (
        action IN (
            'PURCHASED',
            'RECEIVED',
            'ADDED_TO_INVENTORY',
            'ASSIGNED',
            'RETURNED',
            'REASSIGNED',
            'SENT_FOR_REPAIR',
            'RECEIVED_FROM_REPAIR',
            'REPAIR_CANCELLED',
            'DUMPED',
            'LOST',
            'FOUND',
            'UPDATED',
            'HEALTH_CHANGED'
        )
    )
);

CREATE INDEX ix_asset_history_asset ON asset_history (asset_id);
CREATE INDEX ix_asset_history_action ON asset_history (action);
CREATE INDEX ix_asset_history_created_at ON asset_history (created_at);
CREATE INDEX ix_asset_history_asset_created ON asset_history (asset_id, created_at);

CREATE TRIGGER trg_asset_history_no_update
BEFORE UPDATE ON asset_history
FOR EACH ROW EXECUTE PROCEDURE prevent_history_mutation();

COMMENT ON TABLE asset_history IS 'Lifecycle timeline. Rows cannot be edited. They are removed only when the asset is deleted.';
COMMENT ON COLUMN asset_history.action IS 'Event type; not the same as assets.status.';
COMMENT ON COLUMN asset_history.metadata IS 'Optional structured extras for the event.';

-- =============================================================================
-- Helpful views (optional reporting)
-- =============================================================================

CREATE OR REPLACE VIEW v_current_assignments AS
SELECT
    a.id              AS asset_id,
    a.asset_code,
    a.brand,
    a.model,
    a.status,
    asn.id            AS assignment_id,
    asn.assignment_code,
    asn.assignment_kind,
    asn.team_department,
    asn.assigned_date,
    e.id              AS employee_id,
    e.employee_code,
    e.name            AS employee_name,
    COALESCE(asn.team_department, e.department) AS department
FROM assets a
JOIN asset_assignments asn
  ON asn.asset_id = a.id
 AND asn.returned_date IS NULL
LEFT JOIN employees e
  ON e.id = asn.employee_id;

COMMENT ON VIEW v_current_assignments IS 'Assets currently assigned to an employee or a team.';

CREATE OR REPLACE VIEW v_asset_summary AS
SELECT
    a.id,
    a.asset_code,
    t.code            AS type_code,
    t.name            AS type_name,
    a.brand,
    a.model,
    a.serial_number,
    v.name            AS vendor_name,
    a.purchase_date,
    a.purchase_cost,
    a.location,
    a.status,
    a.condition,
    CASE
        WHEN asn.assignment_kind = 'team' THEN NULL
        ELSE e.employee_code
    END AS current_employee_code,
    CASE
        WHEN asn.assignment_kind = 'team' THEN ('Team: ' || asn.team_department)
        ELSE e.name
    END AS current_employee_name,
    a.dumped_at,
    a.dump_reason
FROM assets a
JOIN asset_types t ON t.id = a.asset_type_id
LEFT JOIN vendors v ON v.id = a.vendor_id
LEFT JOIN asset_assignments asn
  ON asn.asset_id = a.id
 AND asn.returned_date IS NULL
LEFT JOIN employees e ON e.id = asn.employee_id;

COMMENT ON VIEW v_asset_summary IS 'Flat asset list for search/reports.';

-- =============================================================================
-- ACCOUNT ACTIVITY (sign-ins, sign-outs, password and account changes)
-- =============================================================================

CREATE TABLE audit_events (
    id           SERIAL PRIMARY KEY,
    created_at   TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    action       VARCHAR(50)  NOT NULL,
    actor_email  VARCHAR(255) NULL,
    target       VARCHAR(255) NULL,
    details      JSONB        NULL,
    client       VARCHAR(64)  NULL
);

CREATE INDEX ix_audit_events_created_at ON audit_events (created_at);
CREATE INDEX ix_audit_events_action ON audit_events (action);

COMMENT ON TABLE audit_events IS 'Who signed in, out, or changed accounts and permissions, and when.';

-- =============================================================================
-- SOFTWARE DOMAIN (separate from hardware assets)
-- =============================================================================

CREATE OR REPLACE FUNCTION prevent_software_history_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'software_history is immutable — append new events only';
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION prevent_software_cost_change_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'software_cost_changes is immutable — append new rows only';
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION prevent_software_renewal_term_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'software_renewal_terms is immutable — append new rows only';
END;
$$ LANGUAGE plpgsql;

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

CREATE TABLE software_products (
    id                 SERIAL PRIMARY KEY,
    name               VARCHAR(255) NOT NULL,
    vendor_id          INTEGER      NULL,
    category           VARCHAR(100) NULL,
    software_type      VARCHAR(100) NULL,
    description        TEXT         NULL,
    website            VARCHAR(500) NULL,
    product_url        VARCHAR(500) NULL,
    status             VARCHAR(50)  NOT NULL DEFAULT 'ACTIVE',
    owner_employee_id  INTEGER      NULL,
    department         VARCHAR(100) NULL,
    notes              TEXT         NULL,
    created_at         TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at         TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_software_products_vendor
        FOREIGN KEY (vendor_id) REFERENCES vendors (id) ON DELETE SET NULL,
    CONSTRAINT fk_software_products_owner
        FOREIGN KEY (owner_employee_id) REFERENCES employees (id) ON DELETE SET NULL,
    CONSTRAINT ck_software_products_status
        CHECK (status IN ('ACTIVE', 'INACTIVE', 'ARCHIVED'))
);

CREATE INDEX ix_software_products_name ON software_products (name);
CREATE INDEX ix_software_products_vendor_id ON software_products (vendor_id);
CREATE INDEX ix_software_products_category ON software_products (category);
CREATE INDEX ix_software_products_status ON software_products (status);
CREATE INDEX ix_software_products_owner_employee_id ON software_products (owner_employee_id);
CREATE INDEX ix_software_products_department ON software_products (department);

CREATE TRIGGER trg_software_products_updated_at
BEFORE UPDATE ON software_products
FOR EACH ROW EXECUTE PROCEDURE set_updated_at();

CREATE TABLE software_subscriptions (
    id                            SERIAL PRIMARY KEY,
    product_id                    INTEGER        NOT NULL,
    plan_name                     VARCHAR(255)   NOT NULL,
    license_model                 VARCHAR(50)    NOT NULL,
    billing_cycle                 VARCHAR(50)    NOT NULL,
    custom_cycle_months           INTEGER        NULL,
    currency                      VARCHAR(3)     NOT NULL DEFAULT 'INR',
    unit_price                    NUMERIC(12, 2) NULL,
    period_cost                   NUMERIC(12, 2) NULL,
    seat_count                    INTEGER        NULL,
    current_period_spend          NUMERIC(12, 2) NULL,
    budget_amount                 NUMERIC(12, 2) NULL,
    start_date                    DATE           NOT NULL,
    renewal_date                  DATE           NULL,
    trial_end_date                DATE           NULL,
    cancellation_effective_date   DATE           NULL,
    auto_renew                    BOOLEAN        NOT NULL DEFAULT FALSE,
    status                        VARCHAR(50)    NOT NULL DEFAULT 'ACTIVE',
    contract_reference            VARCHAR(255)   NULL,
    purchase_order_reference      VARCHAR(255)   NULL,
    notes                         TEXT           NULL,
    created_at                    TIMESTAMPTZ    NOT NULL DEFAULT NOW(),
    updated_at                    TIMESTAMPTZ    NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_software_subscriptions_product
        FOREIGN KEY (product_id) REFERENCES software_products (id) ON DELETE CASCADE,
    CONSTRAINT ck_software_subscriptions_license_model CHECK (
        license_model IN (
            'PER_USER', 'PER_SEAT', 'ORGANIZATION', 'CONCURRENT', 'DEVICE',
            'VOLUME', 'USAGE', 'CONSUMPTION', 'PERPETUAL'
        )
    ),
    CONSTRAINT ck_software_subscriptions_billing_cycle CHECK (
        billing_cycle IN (
            'MONTHLY', 'QUARTERLY', 'HALF_YEARLY', 'ANNUAL',
            'ONE_TIME', 'USAGE', 'CUSTOM'
        )
    ),
    CONSTRAINT ck_software_subscriptions_custom_cycle CHECK (
        (billing_cycle = 'CUSTOM' AND custom_cycle_months IS NOT NULL AND custom_cycle_months >= 1)
        OR (billing_cycle <> 'CUSTOM' AND custom_cycle_months IS NULL)
    ),
    CONSTRAINT ck_software_subscriptions_currency CHECK (currency ~ '^[A-Z]{3}$'),
    CONSTRAINT ck_software_subscriptions_money_nonneg CHECK (
        (unit_price IS NULL OR unit_price >= 0)
        AND (period_cost IS NULL OR period_cost >= 0)
        AND (current_period_spend IS NULL OR current_period_spend >= 0)
        AND (budget_amount IS NULL OR budget_amount >= 0)
    ),
    CONSTRAINT ck_software_subscriptions_seat_count CHECK (seat_count IS NULL OR seat_count >= 0),
    CONSTRAINT ck_software_subscriptions_status CHECK (
        status IN (
            'ACTIVE', 'TRIAL', 'PENDING', 'SUSPENDED',
            'EXPIRED', 'CANCELLED', 'RENEWING', 'ARCHIVED'
        )
    )
);

CREATE INDEX ix_software_subscriptions_product_id ON software_subscriptions (product_id);
CREATE INDEX ix_software_subscriptions_license_model ON software_subscriptions (license_model);
CREATE INDEX ix_software_subscriptions_billing_cycle ON software_subscriptions (billing_cycle);
CREATE INDEX ix_software_subscriptions_status ON software_subscriptions (status);
CREATE INDEX ix_software_subscriptions_renewal_date ON software_subscriptions (renewal_date);
CREATE INDEX ix_software_subscriptions_product_status ON software_subscriptions (product_id, status);

CREATE TRIGGER trg_software_subscriptions_updated_at
BEFORE UPDATE ON software_subscriptions
FOR EACH ROW EXECUTE PROCEDURE set_updated_at();

CREATE TABLE software_allocations (
    id               SERIAL PRIMARY KEY,
    subscription_id  INTEGER      NOT NULL,
    target_type      VARCHAR(50)  NOT NULL,
    employee_id      INTEGER      NULL,
    department       VARCHAR(100) NULL,
    label            VARCHAR(255) NULL,
    quantity         INTEGER      NOT NULL DEFAULT 1,
    allocated_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    revoked_at       TIMESTAMPTZ  NULL,
    notes            TEXT         NULL,
    created_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_software_allocations_subscription
        FOREIGN KEY (subscription_id) REFERENCES software_subscriptions (id) ON DELETE CASCADE,
    CONSTRAINT fk_software_allocations_employee
        FOREIGN KEY (employee_id) REFERENCES employees (id) ON DELETE SET NULL,
    CONSTRAINT ck_software_allocations_target_type CHECK (
        target_type IN ('EMPLOYEE', 'DEPARTMENT', 'ORGANIZATION', 'SERVICE_ACCOUNT')
    ),
    CONSTRAINT ck_software_allocations_quantity CHECK (quantity > 0),
    CONSTRAINT ck_software_allocations_employee_target CHECK (
        (target_type = 'EMPLOYEE' AND employee_id IS NOT NULL)
        OR (target_type <> 'EMPLOYEE')
    )
);

CREATE INDEX ix_software_allocations_subscription_id ON software_allocations (subscription_id);
CREATE INDEX ix_software_allocations_employee_id ON software_allocations (employee_id);
CREATE INDEX ix_software_allocations_employee_open ON software_allocations (employee_id, revoked_at);

CREATE UNIQUE INDEX uq_software_allocations_one_open_employee
    ON software_allocations (subscription_id, employee_id)
    WHERE revoked_at IS NULL AND target_type = 'EMPLOYEE' AND employee_id IS NOT NULL;

CREATE TRIGGER trg_software_allocations_seat_cap
BEFORE INSERT OR UPDATE ON software_allocations
FOR EACH ROW EXECUTE PROCEDURE enforce_software_seat_cap();

CREATE TABLE software_renewal_terms (
    id                            SERIAL PRIMARY KEY,
    subscription_id               INTEGER        NOT NULL,
    renewed_at                    TIMESTAMPTZ    NOT NULL DEFAULT NOW(),
    actor_email                   VARCHAR(255)   NULL,
    performed_by                  VARCHAR(255)   NULL,
    previous_plan_name            VARCHAR(255)   NOT NULL,
    new_plan_name                 VARCHAR(255)   NOT NULL,
    previous_start_date           DATE           NOT NULL,
    new_start_date                DATE           NOT NULL,
    previous_renewal_date         DATE           NULL,
    new_renewal_date              DATE           NULL,
    previous_billing_cycle        VARCHAR(50)    NOT NULL,
    new_billing_cycle             VARCHAR(50)    NOT NULL,
    previous_custom_cycle_months  INTEGER        NULL,
    new_custom_cycle_months       INTEGER        NULL,
    license_model                 VARCHAR(50)    NOT NULL,
    currency                      VARCHAR(3)     NOT NULL,
    previous_unit_price           NUMERIC(12, 2) NULL,
    new_unit_price                NUMERIC(12, 2) NULL,
    previous_period_cost          NUMERIC(12, 2) NULL,
    new_period_cost               NUMERIC(12, 2) NULL,
    previous_seat_count           INTEGER        NULL,
    new_seat_count                INTEGER        NULL,
    auto_renew                    BOOLEAN        NOT NULL DEFAULT FALSE,
    contract_reference            VARCHAR(255)   NULL,
    purchase_order_reference      VARCHAR(255)   NULL,

    CONSTRAINT fk_software_renewal_terms_subscription
        FOREIGN KEY (subscription_id) REFERENCES software_subscriptions (id) ON DELETE CASCADE
);

CREATE INDEX ix_software_renewal_terms_subscription_id ON software_renewal_terms (subscription_id);

CREATE TRIGGER trg_software_renewal_terms_no_update
BEFORE UPDATE ON software_renewal_terms
FOR EACH ROW EXECUTE PROCEDURE prevent_software_renewal_term_mutation();

CREATE TRIGGER trg_software_renewal_terms_no_delete
BEFORE DELETE ON software_renewal_terms
FOR EACH ROW EXECUTE PROCEDURE prevent_software_renewal_term_mutation();

CREATE TABLE software_cost_changes (
    id                            SERIAL PRIMARY KEY,
    subscription_id               INTEGER        NOT NULL,
    source                        VARCHAR(20)    NOT NULL,
    renewal_term_id               INTEGER        NULL,
    previous_unit_price           NUMERIC(12, 2) NULL,
    new_unit_price                NUMERIC(12, 2) NULL,
    previous_period_cost          NUMERIC(12, 2) NULL,
    new_period_cost               NUMERIC(12, 2) NULL,
    previous_seat_count           INTEGER        NULL,
    new_seat_count                INTEGER        NULL,
    previous_currency             VARCHAR(3)     NULL,
    new_currency                  VARCHAR(3)     NULL,
    previous_billing_cycle        VARCHAR(50)    NULL,
    new_billing_cycle             VARCHAR(50)    NULL,
    previous_custom_cycle_months  INTEGER        NULL,
    new_custom_cycle_months       INTEGER        NULL,
    actor_email                   VARCHAR(255)   NULL,
    created_at                    TIMESTAMPTZ    NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_software_cost_changes_subscription
        FOREIGN KEY (subscription_id) REFERENCES software_subscriptions (id) ON DELETE CASCADE,
    CONSTRAINT fk_software_cost_changes_renewal_term
        FOREIGN KEY (renewal_term_id) REFERENCES software_renewal_terms (id) ON DELETE SET NULL,
    CONSTRAINT ck_software_cost_changes_source CHECK (source IN ('EDIT', 'RENEWAL'))
);

CREATE INDEX ix_software_cost_changes_subscription_id ON software_cost_changes (subscription_id);
CREATE INDEX ix_software_cost_changes_renewal_term_id ON software_cost_changes (renewal_term_id);
CREATE INDEX ix_software_cost_changes_created_at ON software_cost_changes (created_at);

CREATE TRIGGER trg_software_cost_changes_no_update
BEFORE UPDATE ON software_cost_changes
FOR EACH ROW EXECUTE PROCEDURE prevent_software_cost_change_mutation();

CREATE TRIGGER trg_software_cost_changes_no_delete
BEFORE DELETE ON software_cost_changes
FOR EACH ROW EXECUTE PROCEDURE prevent_software_cost_change_mutation();

CREATE TABLE software_history (
    id               SERIAL PRIMARY KEY,
    product_id       INTEGER      NOT NULL,
    subscription_id  INTEGER      NULL,
    action           VARCHAR(50)  NOT NULL,
    description      TEXT         NOT NULL,
    performed_by     VARCHAR(255) NULL,
    actor_email      VARCHAR(255) NULL,
    event_date       DATE         NULL,
    metadata         JSONB        NULL,
    created_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_software_history_product
        FOREIGN KEY (product_id) REFERENCES software_products (id) ON DELETE CASCADE,
    CONSTRAINT fk_software_history_subscription
        FOREIGN KEY (subscription_id) REFERENCES software_subscriptions (id) ON DELETE SET NULL,
    CONSTRAINT ck_software_history_action CHECK (
        action IN (
            'CREATED',
            'UPDATED',
            'ARCHIVED',
            'SUBSCRIBED',
            'ASSIGNED',
            'REASSIGNED',
            'REVOKED',
            'RENEWED',
            'COST_CHANGED',
            'ATTACHMENT_ADDED',
            'ATTACHMENT_REMOVED'
        )
    )
);

CREATE INDEX ix_software_history_product_id ON software_history (product_id);
CREATE INDEX ix_software_history_subscription_id ON software_history (subscription_id);
CREATE INDEX ix_software_history_action ON software_history (action);
CREATE INDEX ix_software_history_created_at ON software_history (created_at);

CREATE TRIGGER trg_software_history_no_update
BEFORE UPDATE ON software_history
FOR EACH ROW EXECUTE PROCEDURE prevent_software_history_mutation();

CREATE TRIGGER trg_software_history_no_delete
BEFORE DELETE ON software_history
FOR EACH ROW EXECUTE PROCEDURE prevent_software_history_mutation();

CREATE TABLE software_attachments (
    id                 SERIAL PRIMARY KEY,
    product_id         INTEGER      NOT NULL,
    kind               VARCHAR(50)  NOT NULL,
    original_filename  VARCHAR(255) NOT NULL,
    stored_filename    VARCHAR(255) NOT NULL,
    content_type       VARCHAR(100) NOT NULL,
    size_bytes         INTEGER      NOT NULL,
    file_data          BYTEA        NOT NULL,
    uploaded_by        VARCHAR(255) NULL,
    created_at         TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_software_attachments_product
        FOREIGN KEY (product_id) REFERENCES software_products (id) ON DELETE CASCADE,
    CONSTRAINT ck_software_attachments_kind CHECK (
        kind IN ('INVOICE', 'CONTRACT', 'PURCHASE_ORDER', 'LICENSE_AGREEMENT')
    ),
    CONSTRAINT ck_software_attachments_size CHECK (size_bytes > 0)
);

CREATE INDEX ix_software_attachments_product_id ON software_attachments (product_id);

COMMENT ON TABLE software_products IS 'Catalog of software products; separate from hardware assets.';
COMMENT ON TABLE software_subscriptions IS 'Current commercial term for a software product plan.';
COMMENT ON TABLE software_allocations IS 'Seat or entitlement allocations; revoke sets revoked_at.';
COMMENT ON TABLE software_renewal_terms IS 'Immutable prior and new term snapshot for each renewal.';
COMMENT ON TABLE software_cost_changes IS 'Append-only commercial amount changes from edits or renewals.';
COMMENT ON TABLE software_history IS 'Human-readable software timeline; append-only.';
COMMENT ON TABLE software_attachments IS 'Contracts and invoices for software products.';

COMMIT;
