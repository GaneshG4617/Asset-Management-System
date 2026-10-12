-- Sessions issued before a password change stop working once token_version moves on.
ALTER TABLE users ADD COLUMN IF NOT EXISTS token_version INTEGER NOT NULL DEFAULT 0;
