-- Let a mistaken asset be deleted together with its history.
-- History rows still cannot be edited. This does not change other asset rows.

DROP TRIGGER IF EXISTS trg_asset_history_no_delete ON asset_history;

DO $$
DECLARE
    constraint_name text;
BEGIN
    SELECT con.conname INTO constraint_name
    FROM pg_constraint con
    JOIN pg_class rel ON rel.oid = con.conrelid
    JOIN pg_namespace nsp ON nsp.oid = rel.relnamespace
    JOIN pg_attribute att ON att.attrelid = rel.oid AND att.attnum = ANY (con.conkey)
    WHERE nsp.nspname = 'public'
      AND rel.relname = 'asset_history'
      AND con.contype = 'f'
      AND att.attname = 'asset_id'
      AND pg_get_constraintdef(con.oid) NOT ILIKE '%ON DELETE CASCADE%';

    IF constraint_name IS NOT NULL THEN
        EXECUTE format('ALTER TABLE asset_history DROP CONSTRAINT %I', constraint_name);
        ALTER TABLE asset_history
            ADD CONSTRAINT fk_asset_history_asset
            FOREIGN KEY (asset_id) REFERENCES assets (id) ON DELETE CASCADE;
    END IF;
END
$$;
