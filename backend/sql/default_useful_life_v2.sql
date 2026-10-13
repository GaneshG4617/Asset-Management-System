-- One-time useful life for hardware types that were still empty after v1.
-- Fills only a null useful life, then records a marker so an admin's later
-- change or clearing is kept. Keep the values in step with
-- DEFAULT_USEFUL_LIFE_YEARS in app/seed.py. Types without a standard life
-- (cables, licenses, cartridges, and vague parts) are intentionally absent.

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM data_patches WHERE name = 'default_useful_life_v2') THEN
        UPDATE asset_types AS t
        SET useful_life_years = d.years
        FROM (
            VALUES
                ('SERVER', 5.00),
                ('RAM', 5.00),
                ('DVDWR', 5.00),
                ('PRINTER', 5.00),
                ('CAMERA', 5.00),
                ('TV', 7.00),
                ('TEL', 7.00),
                ('MOBILE', 3.00),
                ('CHARGE', 3.00),
                ('WIFIUSB', 5.00),
                ('TPLINKADP', 5.00),
                ('PSU', 5.00),
                ('JIOBOX', 5.00)
        ) AS d (code, years)
        WHERE t.code = d.code
          AND t.useful_life_years IS NULL;

        INSERT INTO data_patches (name) VALUES ('default_useful_life_v2');
    END IF;
END
$$;
