# Architecture

The repository is one application with a FastAPI backend, a React frontend, and a Node launcher. PostgreSQL is the only database.

## Layout

| Path | Role |
| --- | --- |
| `backend/app/routers/` | HTTP API |
| `backend/app/services/` | Asset, assignment, repair, health, session, and mail behavior |
| `backend/app/models/` and `backend/app/schemas/` | Persistence and request/response models |
| `backend/app/core/` | Settings, database access, passwords, and production revision checks |
| `backend/alembic/versions/` | Schema history for an existing database |
| `backend/schema.sql` | Snapshot used once on an empty database |
| `backend/sql/` | Idempotent startup patches, plus two scripts that startup does not run |
| `frontend/src/` | React UI, colocated tests, and the API client in `frontend/src/api/` |
| `launcher/config.js` | Production bind, TLS, and interpreter decisions |
| `start.js` and `start-vm.js` | Development and production entry points |
| `deploy/systemd/` | Internal HTTP drop-in for the VM |
| `deploy/scripts/` | Source-release packaging |

Modules stay where they already are. Empty architectural folders are not added.

## Runtime

`node start.js` installs dependencies when they are missing, then runs the API on port 8001 and Vite on port 5174. `node start-vm.js` builds the frontend and serves it from one uvicorn process. That process sets `APP_ENV=production`.

A development start uses the database named in `backend/.env`, including the company database. It does not apply schema patches, seed data, or the daily health job when that database is the company database. Production still does those steps, and only after `alembic_version` already matches the Alembic head shipped in the release. Startup never runs Alembic itself.

## Data locations

Uploads are stored in PostgreSQL. `backend/uploads/` and `backend/data/` exist so a checkout has a place for the local secret-key file and any legacy upload path. `backend/backups/` is created by `python -m app.backup` and is not part of a source release.
