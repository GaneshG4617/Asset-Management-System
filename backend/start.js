#!/usr/bin/env node
/**
 * Convenience launcher — works when you run `node start.js` from backend/.
 * Delegates to the real project-root start.js.
 */
const { spawn } = require('child_process');
const path = require('path');

const root = path.resolve(__dirname, '..');
const entry = path.join(root, 'start.js');

const child = spawn(process.execPath, [entry], {
  cwd: root,
  stdio: 'inherit',
  windowsHide: true,
  env: process.env,
});

child.on('exit', (code, signal) => {
  if (signal) process.kill(process.pid, signal);
  process.exit(code ?? 1);
});

process.on('SIGINT', () => child.kill('SIGINT'));
process.on('SIGTERM', () => child.kill('SIGTERM'));
