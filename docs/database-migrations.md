# Database migrations

Two mechanisms exist, and they are not interchangeable.

## Fresh empty database

`backend/schema.sql` is the snapshot for a database with no tables. It does not write `alembic_version`. Apply it once:

```bash
psql -U postgres -d asset_tracking -f backend/schema.sql
```

Do not then run Alembic from the base revision on that database.

## Existing database

`alembic upgrade head`, run from `backend`, is the only supported upgrade. Startup reads `alembic_version` inside `BEGIN READ ONLY` when `APP_ENV=production` and stops if it is not the single head shipped with this release. Startup does not upgrade, stamp, or downgrade.

Do not rename, reorder, squash, or regenerate files in `backend/alembic/versions/`. Do not apply `schema.sql` again.

## Startup SQL

When the core tables already exist, and the process is allowed to maintain that database, `backend/app/schema_upgrade.py` runs these idempotent files from `backend/sql/`:

| File | Purpose |
| --- | --- |
| `add_warranty_attachments.sql` | Warranty columns and attachment storage |
| `allow_asset_delete.sql` | Lets a mistaken asset be deleted with its history |
| `default_useful_life.sql` | One-time useful-life defaults, guarded by `data_patches` |
| `default_useful_life_v2.sql` | Further one-time defaults for types still empty after v1 |
| `health_tracking.sql` | Health columns and history |
| `repair_cancellation.sql` | Allows `REPAIR_CANCELLED` history values |
| `user_token_version.sql` | `users.token_version` so old sessions die after a password change |

A development process pointed at the company database does not run these patches.

## Scripts startup does not run

| File | Purpose |
| --- | --- |
| `add_asset_lifecycle.sql` | Superseded by Alembic revision `e8c1a4f2b7d9`. Tests and that revision still refer to it. Do not put it back in `PATCH_FILES`. |
| `add_team_assignments.sql` | Manual one-time patch. It drops and recreates reporting views, so it is not a startup patch. |

Do not execute either file as part of a routine deploy. Run `add_team_assignments.sql` only when an operator has confirmed that this database still needs that one-time change.

## Software domain revision

Revision `c7e4a9b2f1d8` (`software_domain`) adds the software tables, triggers, and indexes. It is additive: it creates only `software_*` objects and does not alter hardware tables.

- Upgrade from `b5d2e8f1a3c6` to `c7e4a9b2f1d8` with `alembic upgrade head` from `backend`. If a software table already exists, the revision checks the expected columns and aborts on a mismatch instead of treating existence as success.
- Downgrade from `c7e4a9b2f1d8` to `b5d2e8f1a3c6` drops every software table, trigger, and index. **That deletes all software data** (products, subscriptions, allocations, renewal terms, cost changes, history, attachments). It is not a data-preserving rollback. Hardware tables are not touched.
- Deployment order: back up the database, stop the app, run `alembic upgrade head`, then start. Production startup still refuses to run Alembic itself and requires `alembic_version` to be exactly `c7e4a9b2f1d8`.
- Rollback: stop the app, run `alembic downgrade b5d2e8f1a3c6`, accept the loss of software rows, then start the previous release.

## Revision check

Production startup calls `ensure_production_database_revision` before patches, seed, and health synchronization. A failed `alembic upgrade head` leaves the failed revision unapplied. Fix the data named in the error and run the upgrade again. Do not stamp a revision by hand. Take a backup first.
