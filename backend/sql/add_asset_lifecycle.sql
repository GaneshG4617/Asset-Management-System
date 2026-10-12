-- Superseded by Alembic revision e8c1a4f2b7d9.
-- Startup no longer executes this file. Existing databases must use
-- `alembic upgrade head`, which validates these objects before creating
-- anything that is still missing. Do not add this script back to PATCH_FILES.

ALTER TABLE asset_types ADD COLUMN IF NOT EXISTS useful_life_years NUMERIC(5, 2) NULL;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'ck_asset_types_useful_life'
    ) THEN
        ALTER TABLE asset_types ADD CONSTRAINT ck_asset_types_useful_life
            CHECK (useful_life_years IS NULL OR useful_life_years > 0);
    END IF;
END
$$;

ALTER TABLE assets ADD COLUMN IF NOT EXISTS first_active_date DATE NULL;
ALTER TABLE assets ADD COLUMN IF NOT EXISTS in_service_date DATE NULL;
ALTER TABLE assets ADD COLUMN IF NOT EXISTS manufacturing_date DATE NULL;

COMMENT ON COLUMN asset_types.useful_life_years IS
    'Optional expected useful life in years. Null means age stays informational.';
COMMENT ON COLUMN assets.first_active_date IS
    'When a laptop or desktop first became operational. Preferred age date for those types.';
COMMENT ON COLUMN assets.in_service_date IS
    'When a non-computer asset was installed or put into use. Preferred age date for those types.';
COMMENT ON COLUMN assets.manufacturing_date IS
    'Supporting manufacture date. Not used to calculate operational age.';
