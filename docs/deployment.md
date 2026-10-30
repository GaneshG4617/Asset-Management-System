# Deployment

Production runs on the Linux VM from a checkout of this repository. This cleanup does not restart that service and does not change its unit's install path.

## What the VM runs

The service working directory in `deploy/systemd/zz-internal-http.conf` is `/home/asset/projects/Asset-Management-System`. `ExecStart` is `/usr/bin/node start-vm.js`. The base `asset-management.service` unit is installed on the VM and is not stored in this repository. The drop-in clears and replaces `ExecStart`.

Install or refresh the drop-in only from the VM, after reading the current unit:

```bash
systemctl cat asset-management.service
```

See [deploy/INTERNAL_HTTP.md](../deploy/INTERNAL_HTTP.md) for installing the drop-in.

## What a release contains

`deploy/scripts/package-release.sh` builds a zip whose top-level directory is `Asset-Management-System`. It includes source, Alembic revisions, lockfiles, tests, launcher scripts, and docs. It excludes `.git/`, real `.env` files, `backend/.venv/`, `frontend/node_modules/`, `frontend/dist/`, caches, uploads, backups, and private keys. The script deletes the zip if that check fails.

On the VM, extract the archive, create `backend/.env` from `backend/.env.example`, and start with `node start-vm.js`. The launcher creates `backend/.venv` with the Linux `bin/python` layout. A Windows `.venv` copied onto Linux is refused. Dependencies come from `backend/requirements.txt` and `frontend/package-lock.json` (`npm ci --include=dev`).

## Listener

The app serves plain HTTP on `WEB_HOST:WEB_PORT` (port 5173 by default). There is no HTTPS, certificate, or reverse-proxy setting, because the app is used on the internal VM only. Passwords and sign-in tokens are not encrypted on the network.

`WEB_HOST` is taken from the process environment (systemd or the shell). `start-vm.js` listens on `0.0.0.0` when it is unset. A specific `WEB_HOST` must be an address of that machine, and `VM_IP` must match it when both are set. `node start-vm.js --check-config` prints the plan and starts nothing.

Do not set `VITE_API_URL`. The production build forces it empty and the browser calls `/api` on the same origin.

## Database before relying on a new release

Create an empty database and apply `backend/schema.sql` once, or, when the database already has data and `alembic_version`, run `alembic upgrade head` from `backend` with the virtualenv's Alembic. Do not run both on the same database. Details are in [database-migrations.md](database-migrations.md).
