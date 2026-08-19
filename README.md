# Asset Tracking System — V1

Track physical assets from vendor purchase through inventory, assignment, return, repair, reassignment, and disposal — with an immutable history timeline for every asset.

## Stack

- **Backend:** FastAPI, SQLAlchemy 2, Alembic, JWT auth
- **Frontend:** React + Vite + TypeScript
- **Database:** PostgreSQL (required)

## PostgreSQL setup

1. Create the database:

```sql
CREATE DATABASE asset_tracking;
```

2. Edit [`backend/.env`](backend/.env) with your Postgres details:

```env
DB_HOST=localhost
DB_PORT=5432
DB_NAME=asset_tracking
DB_USER=postgres
DB_PASSWORD=your_password_here
```

The app builds the connection string from these values automatically.

3. Create tables using the proper schema file (recommended):

```bash
psql -U postgres -d asset_tracking -f backend/schema.sql
```

Schema file: [`backend/schema.sql`](backend/schema.sql)

This creates tables, constraints, indexes, triggers (immutable history, `updated_at`), lookup data for asset types, and reporting views.

**Important:** Run `schema.sql` on an empty database before starting the API. On startup the app only seeds admin/demo data (it no longer auto-creates tables).

## Quick start

On a new machine you only need **Node.js**, **Python 3.11+**, and **PostgreSQL**. Then from the project root:

```bash
node start.js
```

or:

```bash
npm start
```

That one command will:

1. Create `backend/.env` from `.env.example` if it is missing
2. Create `backend/.venv` if it is missing
3. Install Python packages from `backend/requirements.txt`
4. Install frontend packages with `npm install`
5. Start the API and the web app

Edit `backend/.env` with this machine’s database settings if the file was just created. Create the database and tables once (see PostgreSQL setup above).

- App: http://127.0.0.1:5173
- API: http://127.0.0.1:8000
- Docs: http://127.0.0.1:8000/docs

Default admin:

- Email: `rahul.k@techberryinfotech.com`
- Password: `P@ssw0rd`

## Modules

1. Dashboard — status totals, type breakdown, recent activity  
2. Employees — profiles with currently assigned assets  
3. Vendors — supplier records and supplied assets  
4. Assets — create, search/filter, detail hub with timeline  
5. Assignments / Returns / Repairs — lifecycle operations  
6. Reports — 5 CSV-exportable operational reports  
7. Settings — change password  

Asset Details is the main hub for **Return**, **Reassign**, **Repair**, and **Dump**.

## Lifecycle statuses

Current status values: `AVAILABLE`, `ASSIGNED`, `UNDER_REPAIR`, `DUMPED`, `LOST`

History events (append-only): `PURCHASED`, `RECEIVED`, `ADDED_TO_INVENTORY`, `ASSIGNED`, `RETURNED`, `REASSIGNED`, `SENT_FOR_REPAIR`, `RECEIVED_FROM_REPAIR`, `DUMPED`

Dumped assets are never deleted.

## Project layout

```
backend/app/          # API, models, services, seed
backend/schema.sql    # PostgreSQL DDL
backend/alembic/      # migrations
frontend/src/         # React UI
```

## Schema source of truth

Use [`backend/schema.sql`](backend/schema.sql) for all table creation. Alembic remains available for later incremental migrations if needed.
