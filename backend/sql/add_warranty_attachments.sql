ALTER TABLE assets ADD COLUMN IF NOT EXISTS warranty_months INTEGER NULL;
ALTER TABLE assets ADD COLUMN IF NOT EXISTS warranty_expiry_date DATE NULL;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'ck_assets_warranty_months'
    ) THEN
        ALTER TABLE assets ADD CONSTRAINT ck_assets_warranty_months
            CHECK (warranty_months IS NULL OR warranty_months IN (3, 6, 12, 24, 36, 60));
    END IF;
END
$$;

CREATE INDEX IF NOT EXISTS ix_assets_warranty_expiry ON assets (warranty_expiry_date);

CREATE TABLE IF NOT EXISTS asset_attachments (
    id SERIAL PRIMARY KEY,
    asset_id INTEGER NOT NULL REFERENCES assets (id) ON DELETE CASCADE,
    kind VARCHAR(20) NOT NULL,
    original_filename VARCHAR(255) NOT NULL,
    stored_filename VARCHAR(255) NOT NULL,
    content_type VARCHAR(100) NOT NULL,
    size_bytes INTEGER NOT NULL,
    file_data BYTEA NOT NULL,
    uploaded_by VARCHAR(255) NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_asset_attachments_kind CHECK (kind IN ('BILL', 'WARRANTY_CARD')),
    CONSTRAINT ck_asset_attachments_size CHECK (size_bytes > 0)
);

CREATE INDEX IF NOT EXISTS ix_asset_attachments_asset ON asset_attachments (asset_id);
