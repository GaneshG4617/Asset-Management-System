# Backup and restore

Backups are PostgreSQL custom-format dumps. Uploaded bills live in the database, so a dump includes them. Dump files belong outside the repository (`backend/backups/` by default, gitignored).

From `backend`, using that machine's virtualenv:

```bash
python -m app.backup
python -m app.backup --verify PATH
python -m app.backup --restore-into NEW_DATABASE_NAME PATH
```

`pg_dump` and `pg_restore` come from `PG_BIN_DIR` in `backend/.env`, then from `PATH`, then from the usual PostgreSQL install locations. The password is passed in the process environment, not on the command line.

`--restore-into` creates a new database and restores into it. It refuses the name in `DB_NAME`, so it does not overwrite the live database. After checking the restored database, point `DB_NAME` at it and restart the service only when that cutover is intended.

Keep dumps on another machine or disk. `BACKUP_KEEP` (default 14) prunes older dumps of the same database in the backup folder. A source release never includes `backend/backups/` or `*.dump` files.
