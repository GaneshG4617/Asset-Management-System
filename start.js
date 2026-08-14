#!/usr/bin/env node
/**
 * Single-command launcher for Asset Tracking System.
 * Starts FastAPI backend (port 8000) and Vite frontend (port 5173).
 *
 * Usage:
 *   node start.js
 *   npm start
 */

const { spawn, execSync } = require('child_process');
const fs = require('fs');
const net = require('net');
const path = require('path');

const ROOT = __dirname;
const BACKEND = path.join(ROOT, 'backend');
const FRONTEND = path.join(ROOT, 'frontend');
const isWin = process.platform === 'win32';

const API_PORT = Number(process.env.API_PORT || 8000);
const WEB_PORT = Number(process.env.WEB_PORT || 5173);

const children = [];
let shuttingDown = false;

function log(label, message) {
  const text = String(message).replace(/\r?\n$/, '');
  if (!text) return;
  for (const line of text.split(/\r?\n/)) {
    console.log(`[${label}] ${line}`);
  }
}

function which(cmd) {
  try {
    const out = execSync(isWin ? `where ${cmd}` : `command -v ${cmd}`, {
      encoding: 'utf8',
      stdio: ['ignore', 'pipe', 'ignore'],
      shell: true,
    });
    return out.split(/\r?\n/).map((s) => s.trim()).filter(Boolean)[0] || null;
  } catch {
    return null;
  }
}

function resolvePython() {
  for (const cmd of isWin ? ['python', 'py', 'python3'] : ['python3', 'python']) {
    const found = which(cmd);
    if (found) return found;
  }
  return isWin ? 'python' : 'python3';
}

function portInUse(port) {
  return new Promise((resolve) => {
    const server = net.createServer();
    server.once('error', () => resolve(true));
    server.once('listening', () => {
      server.close(() => resolve(false));
    });
    server.listen(port, '127.0.0.1');
  });
}

function freePort(port) {
  try {
    if (isWin) {
      const out = execSync(`netstat -ano | findstr ":${port} "`, {
        encoding: 'utf8',
        stdio: ['ignore', 'pipe', 'ignore'],
        shell: true,
      });
      const pids = new Set();
      for (const line of out.split(/\r?\n/)) {
        if (!line.includes('LISTENING')) continue;
        const parts = line.trim().split(/\s+/);
        const pid = parts[parts.length - 1];
        if (pid && /^\d+$/.test(pid) && pid !== '0') pids.add(pid);
      }
      for (const pid of pids) {
        console.log(`[setup] Port ${port} in use by PID ${pid} — stopping it…`);
        try {
          execSync(`taskkill /F /PID ${pid} /T`, { stdio: 'ignore', shell: true });
        } catch {
          /* ignore */
        }
      }
    } else {
      try {
        const out = execSync(`lsof -ti tcp:${port}`, { encoding: 'utf8' }).trim();
        for (const pid of out.split(/\s+/).filter(Boolean)) {
          console.log(`[setup] Port ${port} in use by PID ${pid} — stopping it…`);
          try {
            process.kill(Number(pid), 'SIGTERM');
          } catch {
            /* ignore */
          }
        }
      } catch {
        /* nothing listening */
      }
    }
  } catch {
    /* findstr/lsof found nothing */
  }
}

function spawnProc(label, command, args, cwd) {
  const child = spawn(command, args, {
    cwd,
    shell: false,
    env: { ...process.env, FORCE_COLOR: '1' },
    stdio: ['ignore', 'pipe', 'pipe'],
    windowsHide: true,
  });

  child.stdout.on('data', (data) => log(label, data.toString()));
  child.stderr.on('data', (data) => log(label, data.toString()));
  child.on('error', (err) => {
    console.error(`[${label}] failed to start: ${err.message}`);
    shutdown(1);
  });
  child.on('exit', (code, signal) => {
    if (shuttingDown) return;
    console.log(`[${label}] exited (code=${code}, signal=${signal || 'none'})`);
    shutdown(code || 1);
  });

  children.push(child);
  return child;
}

function shutdown(exitCode = 0) {
  if (shuttingDown) return;
  shuttingDown = true;
  console.log('\nShutting down…');
  for (const child of children) {
    if (!child.killed && child.pid) {
      try {
        if (isWin) {
          spawn('taskkill', ['/pid', String(child.pid), '/T', '/F'], {
            stdio: 'ignore',
            windowsHide: true,
            shell: true,
          });
        } else {
          child.kill('SIGTERM');
        }
      } catch {
        /* ignore */
      }
    }
  }
  setTimeout(() => process.exit(exitCode), 500);
}

function ensurePaths() {
  if (!fs.existsSync(path.join(BACKEND, 'app', 'main.py'))) {
    console.error('backend/app/main.py not found. Run from the project root.');
    process.exit(1);
  }
  if (!fs.existsSync(path.join(FRONTEND, 'package.json'))) {
    console.error('frontend/package.json not found. Run from the project root.');
    process.exit(1);
  }
  if (!fs.existsSync(path.join(FRONTEND, 'node_modules'))) {
    console.error('frontend/node_modules missing. Run: cd frontend && npm install');
    process.exit(1);
  }
  const envFile = path.join(BACKEND, '.env');
  const envExample = path.join(BACKEND, '.env.example');
  if (!fs.existsSync(envFile) && fs.existsSync(envExample)) {
    fs.copyFileSync(envExample, envFile);
    console.log('[setup] Created backend/.env from .env.example');
  }
}

async function main() {
  ensurePaths();

  if (await portInUse(API_PORT)) freePort(API_PORT);
  if (await portInUse(WEB_PORT)) freePort(WEB_PORT);
  await new Promise((r) => setTimeout(r, 800));

  if (await portInUse(API_PORT)) {
    console.error(
      `[error] Port ${API_PORT} is still busy. Close the other process or run:\n` +
        `  netstat -ano | findstr ":${API_PORT}"\n` +
        `  taskkill /F /PID <pid>`,
    );
    process.exit(1);
  }

  const python = resolvePython();
  const viteJs = path.join(FRONTEND, 'node_modules', 'vite', 'bin', 'vite.js');
  if (!fs.existsSync(viteJs)) {
    console.error('Vite not found. Run: cd frontend && npm install');
    process.exit(1);
  }

  console.log('────────────────────────────────────────────');
  console.log(' Asset Tracking System');
  console.log(` Backend  → http://localhost:${API_PORT}`);
  console.log(` Frontend → http://localhost:${WEB_PORT}`);
  console.log(` API docs → http://localhost:${API_PORT}/docs`);
  console.log(' Login    → admin@company.com / admin123');
  console.log(' Press Ctrl+C to stop both');
  console.log('────────────────────────────────────────────\n');

  // No --reload here: on Windows the reloader parent often exits and kills this launcher.
  spawnProc(
    'api',
    python,
    ['-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', String(API_PORT)],
    BACKEND,
  );

  // Run Vite via node (avoids Windows npm.cmd spawn EINVAL)
  spawnProc(
    'web',
    process.execPath,
    [viteJs, '--host', '127.0.0.1', '--port', String(WEB_PORT)],
    FRONTEND,
  );

  process.on('SIGINT', () => shutdown(0));
  process.on('SIGTERM', () => shutdown(0));
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
