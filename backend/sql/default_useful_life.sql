-- One-time default expected useful life for common hardware types.
-- Fills only types whose useful life is still empty, then records a marker so
-- the defaults are never applied again. An admin's later change or clearing is kept.
-- Keep the values in step with DEFAULT_USEFUL_LIFE_YEARS in app/seed.py.

CREATE TABLE IF NOT EXISTS data_patches (
    name        VARCHAR(100) PRIMARY KEY,
    applied_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE data_patches IS
    'One-time data patches already applied at startup. Do not delete rows.';

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM data_patches WHERE name = 'default_useful_life_v1') THEN
        UPDATE asset_types AS t
        SET useful_life_years = d.years
        FROM (
            VALUES
                ('LAPTOP', 5.00),
                ('DESKTOP', 5.00),
                ('CPU', 5.00),
                ('MONITOR', 7.00),
                ('KEYBD', 3.00),
                ('MOUSE', 3.00),
                ('ROUTER', 5.00),
                ('HDD', 5.00),
                ('SSD', 5.00),
                ('LAPBATT', 2.00)
        ) AS d (code, years)
        WHERE t.code = d.code
          AND t.useful_life_years IS NULL;

        INSERT INTO data_patches (name) VALUES ('default_useful_life_v1');
    END IF;
END
$$;
