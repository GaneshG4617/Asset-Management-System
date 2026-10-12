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

**Important:** Run `schema.sql` on an empty database before starting the API. Startup does not create the original tables. When the tables already exist, startup applies the remaining idempotent patches in [`backend/sql`](backend/sql) before it seeds data. Useful life and lifecycle dates are not among those patches. An existing database gets them from Alembic revision `e8c1a4f2b7d9` by running `alembic upgrade head` from the `backend` directory.

## Quick start

On a new machine you only need **Node.js**, **Python 3.11+**, and **PostgreSQL**. Then from the **project root** (the folder that contains `start.js`, not `backend/`):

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

Do not commit `backend/.env` or `backend/.venv`.

- App: http://127.0.0.1:5173
- API: http://127.0.0.1:8000
- Docs: http://127.0.0.1:8000/docs

First admin:

- On a database with no Admin, startup creates one with `ADMIN_EMAIL` from `backend/.env`.
- Set `ADMIN_PASSWORD` in `backend/.env` before the first start, or leave it empty and copy the temporary password printed in the API console. Change it in **Settings** after signing in.
- The account is never recreated once any Admin exists, so these values cannot be used to get back in later.

Security defaults:

- If `SECRET_KEY` is empty or still the placeholder, the API generates a random key and saves it in `backend/data/secret_key` (not committed). Set your own long random value on shared installs.
- Five wrong passwords for one account lock sign-in for that account for 15 minutes.
- Changing or resetting a password signs out every other session for that account.

Accounts and access (Settings → Users, Admins only):

- There can be several Admins. An Admin has read and write access to every module and manages accounts.
- A User sees only the modules given to them: **Read** lets them view a module, **Write** also lets them change it, **None** hides it. The API enforces the same rules as the screens.
- Someone with Write on Assignments, Returns or Repairs can load the asset, employee and vendor lists those forms need, without access to those modules' own pages.
- An Admin cannot change their own role or status or delete their own account; another Admin does that. The last active Admin can never be removed.
- When an Admin is changed to a User, they get only the access chosen in the form (none by default).

Forgot password:

- The reset form gives the same answer for every email ("If this email belongs to an active account, a code has been sent"), so it cannot be used to find out who has an account. Only active accounts receive a code.
- One code request per email per `OTP_RESEND_SECONDS`; a code expires after `OTP_EXPIRE_MINUTES` and allows 5 wrong tries.
- If SMTP is not set in `backend/.env`, the form says reset by email is unavailable. A delivery failure is written to the API log.

## Internal Linux VM

Same app as local Windows: GitHub for the code, PostgreSQL on the VM, `node start-vm.js`, and a filled-in `.env`. Do not set `VITE_API_URL`. Colleagues open the Vite URL; the API stays on localhost and the existing `/api` proxy is used.

1. Install Node.js, Python 3.11+, and PostgreSQL.
2. Clone this repo.
3. Create database `asset_tracking`, then run `schema.sql` once on that empty database (see PostgreSQL setup above). If the database already has data and an `alembic_version` row, do not run `schema.sql` again. From `backend`, run `alembic upgrade head` with the virtualenv Alembic before relying on a new release.
4. Copy `backend/.env.example` to `backend/.env` if needed (or let the start script copy it). Set `DB_*`, a long random `SECRET_KEY`, `ADMIN_PASSWORD` (or use the printed temporary password), and `SEED_DEMO_DATA=false`. If Postgres already runs on another reachable host, set `DB_HOST` to that host instead of installing Postgres on the VM.
5. From the repo root on the VM:

```bash
node start-vm.js
```

or:

```bash
npm run start:vm
```

6. Allow inbound TCP **5173** on the VM firewall. Leave **8000** closed to the LAN.
7. Colleagues open `http://192.168.1.100:5173`.

On this Windows PC keep using `node start.js` (localhost only). Leave the API on `127.0.0.1`. If the VM IP changes, run `VM_IP=x.x.x.x node start-vm.js`. Nginx, HTTPS, and a process manager are not required for this internal run; the process stops when the session ends.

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

## Schema changes

- Fresh empty database: [`backend/schema.sql`](backend/schema.sql) once. This file is a snapshot and does not record an Alembic revision. Do not run `alembic upgrade head` from the base revision on that database.
- Existing database: `alembic upgrade head` from the `backend` directory is the only supported schema upgrade. Do not apply `schema.sql` again.
- New columns belong in an Alembic revision and, when a fresh install must have them immediately, in `schema.sql` as well. Do not also add them to the startup list in `backend/app/schema_upgrade.py`.
- Startup still applies older SQL patches that have no Alembic revision, plus one-time seed data such as default useful life. Those patches must stay idempotent.
