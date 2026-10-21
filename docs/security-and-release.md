# Security and release

## Secrets

`backend/.env` holds the database password, `SECRET_KEY`, the first-admin password, and SMTP credentials. `frontend/.env` may set `VITE_API_URL` only. Every `VITE_` value is compiled into the browser bundle, so the frontend file must not hold secrets. Production leaves `VITE_API_URL` empty.

Both real env files are gitignored. Templates are `backend/.env.example` and `frontend/.env.example`. If `SECRET_KEY` is empty, the API writes a generated key to `backend/data/secret_key`, which is also gitignored.

Do not commit `.env`, `backend/data/secret_key`, TLS private keys, or backup dumps. `.gitignore` does not remove a file that is already tracked; `git ls-files` is the check, and the release script rejects known secret paths even when they are tracked.

## Internal HTTP

`ALLOW_INSECURE_HTTP=1` sends passwords and session tokens in clear text on one private address. The systemd drop-in turns that on for the current VM. HTTPS (`SSL_CERTFILE` and `SSL_KEYFILE`) or `REVERSE_PROXY=1` replaces it. No certificate or database secret belongs in the unit file.

## Making a release archive

From the repository root, on a machine with Python 3.11+ and Git:

```bash
deploy/scripts/package-release.sh --self-test
deploy/scripts/package-release.sh
```

The script writes `release/Asset-Management-System-<commit>.zip`, checks the zip members, extracts it, and requires a single top-level `Asset-Management-System` directory. It exits nonzero, and deletes the zip, when it finds a real env file, a virtual environment, `node_modules`, `frontend/dist`, caches, uploads, backups, a private-key block, or a template that assigns a non-placeholder password or `SECRET_KEY`.

The local `backend/.venv`, `frontend/node_modules`, and real `.env` files stay on the developer machine. They are not part of the archive. Linux recreates `backend/.venv` from `requirements.txt` on first start.
