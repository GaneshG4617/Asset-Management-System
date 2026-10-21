# Internal HTTP on the VM

The checked-in unit fragment is `deploy/systemd/zz-internal-http.conf`. It is a drop-in, not a complete service. The base unit `asset-management.service` lives on the VM.

## Install

On the VM, record the current unit before changing it:

```bash
systemctl cat asset-management.service
sudo mkdir -p /etc/systemd/system/asset-management.service.d
sudo cp deploy/systemd/zz-internal-http.conf /etc/systemd/system/asset-management.service.d/zz-internal-http.conf
sudo systemctl daemon-reload
```

The `zz-` prefix makes this file win over an earlier `override.conf`. The empty `ExecStart=` line clears the previous command. The new command is `/usr/bin/node start-vm.js` with working directory `/home/asset/projects/Asset-Management-System`. If `command -v node` for the service user is not `/usr/bin/node`, change that path in the drop-in before reloading.

`WorkingDirectory` must stay the repository root, because `start-vm.js` looks for `backend/` and `frontend/` beside itself.

## What the drop-in turns on

`ALLOW_INSECURE_HTTP=1` and `WEB_HOST=192.168.1.128` serve the app at `http://192.168.1.128:5173`. Passwords and sign-in tokens are not encrypted. `API_HOST` and `API_PORT` are cleared so an older drop-in cannot open port 8000.

`systemctl show` is readable by local users. Database credentials and `SECRET_KEY` stay in `backend/.env` with mode `600`, owned by the service user. Do not put them in this file.

## Turning HTTP off

Remove `ALLOW_INSECURE_HTTP` from the drop-in and choose one supported setup:

- set `SSL_CERTFILE` and `SSL_KEYFILE` in `backend/.env`, or
- set `REVERSE_PROXY=1` so the process binds only to `127.0.0.1`

Then reload systemd and restart the service only during an intended maintenance window. `node start-vm.js --check-config` prints the listener plan and does not start the process.

Confirm `WEB_HOST` is an address of this machine (`ip -brief address`) whenever the VM address changes. `VM_IP` must be that same address when it is set.
