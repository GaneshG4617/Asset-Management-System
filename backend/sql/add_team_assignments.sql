-- One-time patch for an existing database.
-- Do not run schema.sql again on a database that already has data.
--
-- psql -U postgres -d asset_tracking -f backend/sql/add_team_assignments.sql

BEGIN;

ALTER TABLE asset_assignments
    ALTER COLUMN employee_id DROP NOT NULL;

ALTER TABLE asset_assignments
    ADD COLUMN IF NOT EXISTS assignment_kind VARCHAR(20) NOT NULL DEFAULT 'employee';

ALTER TABLE asset_assignments
    ADD COLUMN IF NOT EXISTS team_department VARCHAR(100) NULL;

UPDATE asset_assignments
SET assignment_kind = 'employee'
WHERE assignment_kind IS NULL OR assignment_kind = '';

ALTER TABLE asset_assignments DROP CONSTRAINT IF EXISTS ck_asset_assignments_kind;
ALTER TABLE asset_assignments
    ADD CONSTRAINT ck_asset_assignments_kind CHECK (assignment_kind IN ('employee', 'team'));

ALTER TABLE asset_assignments DROP CONSTRAINT IF EXISTS ck_asset_assignments_target;
ALTER TABLE asset_assignments
    ADD CONSTRAINT ck_asset_assignments_target CHECK (
        (assignment_kind = 'employee' AND employee_id IS NOT NULL AND team_department IS NULL)
        OR
        (assignment_kind = 'team' AND team_department IS NOT NULL AND employee_id IS NULL)
    );

CREATE INDEX IF NOT EXISTS ix_asset_assignments_team_department
    ON asset_assignments (team_department);

ALTER TABLE asset_returns
    ALTER COLUMN employee_id DROP NOT NULL;

CREATE TABLE IF NOT EXISTS assignment_members (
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

CREATE INDEX IF NOT EXISTS ix_assignment_members_assignment ON assignment_members (assignment_id);
CREATE INDEX IF NOT EXISTS ix_assignment_members_employee ON assignment_members (employee_id);

DROP VIEW IF EXISTS v_asset_summary;
DROP VIEW IF EXISTS v_current_assignments;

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

COMMIT;
