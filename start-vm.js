#!/usr/bin/env node
/**
 * Start the app on the company Linux VM, in production mode.
 *
 * From the project root on the VM:
 *   node start-vm.js
 *   npm run start:vm
 *   node start-vm.js --check-config   (validate settings, print the plan, start nothing)
 *
 * The frontend is built once and served by the API itself on WEB_PORT (5173) over plain
 * HTTP, so no development server and no port 8000 are exposed. Do not set VITE_API_URL.
 * There is no HTTPS: the app is used on the internal network only, and passwords and
 * sign-in tokens are not encrypted (README.md, "Internal Linux VM").
 *
 * VM_IP is the address shown to colleagues. It defaults to WEB_HOST unless that is
 * 0.0.0.0 or ::, in which case it is 192.168.1.128.
 * For local development use `node start.js` (Vite with hot reload).
 */
const requested = (process.env.APP_MODE || 'production').trim().toLowerCase();
if (requested !== 'production') {
  console.error(
    `[error] start-vm.js always runs production, but APP_MODE is "${process.env.APP_MODE}". ` +
      'Unset APP_MODE, or use node start.js for development.',
  );
  process.exit(1);
}
process.env.APP_MODE = 'production';
process.env.WEB_HOST = process.env.WEB_HOST || '0.0.0.0';
const wildcard = ['0.0.0.0', '::'].includes(process.env.WEB_HOST);
process.env.VM_IP = process.env.VM_IP || (wildcard ? '192.168.1.128' : process.env.WEB_HOST);

require('./start.js');
