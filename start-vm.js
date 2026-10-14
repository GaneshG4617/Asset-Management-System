#!/usr/bin/env node
/**
 * Start the app on the company Linux VM, in production mode.
 * Colleagues open https://<vm-address>:5173, or the HTTPS address of the reverse proxy.
 *
 * From the project root on the VM:
 *   node start-vm.js
 *   npm run start:vm
 *
 * The frontend is built once and served by the API itself on port 5173, so no
 * development server is exposed. Set SSL_CERTFILE and SSL_KEYFILE in backend/.env,
 * or set REVERSE_PROXY=1 so the process binds only to 127.0.0.1. Plain HTTP on a
 * network address is refused. Do not set VITE_API_URL.
 *
 * If the VM IP changes: VM_IP=x.x.x.x node start-vm.js
 * For local development use `node start.js` (Vite with hot reload).
 */
process.env.APP_MODE = process.env.APP_MODE || 'production';
process.env.WEB_HOST = process.env.WEB_HOST || '0.0.0.0';
process.env.VM_IP = process.env.VM_IP || '192.168.1.100';

require('./start.js');
