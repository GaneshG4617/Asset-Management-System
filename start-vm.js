#!/usr/bin/env node
/**
 * Start the app on the company Linux VM.
 * Colleagues open http://192.168.1.100:5173
 *
 * From the project root on the VM:
 *   node start-vm.js
 *   npm run start:vm
 *
 * The website listens on all interfaces. The API stays on 127.0.0.1
 * and Vite proxies /api. Do not set VITE_API_URL.
 *
 * If the VM IP changes: VM_IP=x.x.x.x node start-vm.js
 */
process.env.WEB_HOST = process.env.WEB_HOST || '0.0.0.0';
process.env.API_HOST = process.env.API_HOST || '127.0.0.1';
process.env.VM_IP = process.env.VM_IP || '192.168.1.100';

require('./start.js');
