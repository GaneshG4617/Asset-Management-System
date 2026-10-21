#!/usr/bin/env node
/**
 * Single-command test runner for Asset Tracking System.
 * Runs the backend pytest suite and the frontend Vitest suite, in that order,
 * installing dependencies first if they're missing (same as start.js).
 *
 * Usage:
 *   node test.js
 *   npm test
 *   node test.js --backend-only
 *   node test.js --frontend-only
 */

const { spawnSync, execSync } = require('child_process');
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const { ConfigError, venvInterpreter } = require('./launcher/config');

const ROOT = __dirname;
const BACKEND = path.join(ROOT, 'backend');
const FRONTEND = path.join(ROOT, 'frontend');
const isWin = process.platform === 'win32';

const args = process.argv.slice(2);
const backendOnly = args.includes('--backend-only');
const frontendOnly = args.includes('--frontend-only');
const runBackend = !frontendOnly;
const runFrontend = !backendOnly;

function fail(message) {
  console.error(`[error] ${message}`);
  process.exit(1);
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

function shellQuote(value) {
  return /[\s"]/.test(value) ? `"${value.replace(/"/g, '\\"')}"` : value;
}

// Runs a command and lets it inherit this process's stdio, returning its exit code
// instead of killing the script — both suites should get a chance to run even if
// one of them fails.
function runCollecting(command, args, cwd, options = {}) {
  const useShell = Boolean(options.shell);
  const spawnCommand = useShell ? [command, ...args.map(shellQuote)].join(' ') : command;
  const spawnArgs = useShell ? [] : args;
  const result = spawnSync(spawnCommand, spawnArgs, {
    cwd,
    stdio: 'inherit',
    windowsHide: true,
    shell: useShell,
    env: { ...process.env, ...(options.env || {}) },
  });
  if (result.error) {
    console.error(`[error] ${result.error.message}\nTried: ${command} ${args.join(' ')}`);
    return 1;
  }
  return result.status ?? 1;
}

// Same helper as start.js's run(), but exits immediately on failure — used only
// for setup steps (installing deps), where continuing without them is pointless.
function runOrFail(command, args, cwd, options = {}) {
  const status = runCollecting(command, args, cwd, options);
  if (status !== 0) {
    fail(`Command failed (${status}): ${command} ${args.join(' ')}`);
  }
}

function fileHash(filePath) {
  return crypto.createHash('sha256').update(fs.readFileSync(filePath)).digest('hex');
}

function readStamp(stampPath) {
  try {
    return fs.readFileSync(stampPath, 'utf8').trim();
  } catch {
    return '';
  }
}

function writeStamp(stampPath, value) {
  fs.mkdirSync(path.dirname(stampPath), { recursive: true });
  fs.writeFileSync(stampPath, `${value}\n`);
}

function resolvePython() {
  for (const cmd of isWin ? ['python', 'py', 'python3'] : ['python3', 'python']) {
    const found = which(cmd);
    if (!found) continue;
    const probe = spawnSync(found, ['-c', 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 2)'], {
      encoding: 'utf8',
      windowsHide: true,
    });
    if (probe.status === 0) return found;
    if (probe.status === 2) {
      fail('Python 3.11 or newer is required. Install it and add it to PATH.');
    }
  }
  fail('Python was not found. Install Python 3.11+ and add it to PATH, then run: node test.js');
}

function venvPythonPath() {
  try {
    return venvInterpreter({
      platform: process.platform,
      backendDir: BACKEND,
      exists: (file) => fs.existsSync(file),
    });
  } catch (err) {
    if (err instanceof ConfigError) fail(err.message);
    throw err;
  }
}

function pythonImportOk(pythonCmd, modules) {
  const code = modules.map((name) => `import ${name}`).join('; ');
  const probe = spawnSync(pythonCmd, ['-c', code], {
    cwd: BACKEND,
    stdio: 'ignore',
    windowsHide: true,
  });
  return probe.status === 0;
}

function ensureVenv() {
  let venvPy = venvPythonPath();
  if (!venvPy) {
    const systemPy = resolvePython();
    console.log('[setup] Creating Python virtual environment at backend/.venv …');
    runOrFail(systemPy, ['-m', 'venv', '.venv'], BACKEND);
    venvPy = venvPythonPath();
    if (!venvPy) fail('Failed to create backend/.venv');
  }

  const requirements = path.join(BACKEND, 'requirements.txt');
  if (!fs.existsSync(requirements)) fail('backend/requirements.txt not found.');

  const stamp = path.join(BACKEND, '.venv', '.requirements.sha256');
  const hash = fileHash(requirements);
  const packagesOk = pythonImportOk(venvPy, ['fastapi', 'pytest', 'sqlalchemy']);
  if (readStamp(stamp) === hash && packagesOk) return venvPy;

  console.log('[setup] Installing Python packages into backend/.venv …');
  runOrFail(venvPy, ['-m', 'pip', 'install', '--upgrade', 'pip'], BACKEND);
  runOrFail(venvPy, ['-m', 'pip', 'install', '-r', 'requirements.txt'], BACKEND);
  writeStamp(stamp, hash);
  return venvPy;
}

function ensureFrontend() {
  const pkg = path.join(FRONTEND, 'package.json');
  const lock = path.join(FRONTEND, 'package-lock.json');
  const vitestJs = path.join(FRONTEND, 'node_modules', 'vitest', 'vitest.mjs');
  const stamp = path.join(FRONTEND, 'node_modules', '.install-hash');
  const hash = fileHash(pkg) + (fs.existsSync(lock) ? `:${fileHash(lock)}` : '');
  const needInstall = !fs.existsSync(vitestJs) || readStamp(stamp) !== hash;

  if (needInstall) {
    console.log('[setup] Installing frontend packages (npm install) …');
    runOrFail(isWin ? 'npm.cmd' : 'npm', ['install'], FRONTEND, { shell: isWin });
    if (!fs.existsSync(vitestJs)) {
      fail('Frontend install finished but Vitest is still missing. Check frontend/package.json.');
    }
    writeStamp(stamp, hash);
  }
}

function heading(text) {
  console.log(`\n──────── ${text} ────────\n`);
}

function main() {
  if (!fs.existsSync(path.join(BACKEND, 'app', 'main.py'))) {
    fail('backend/app/main.py not found. Run node test.js from the project root.');
  }
  if (!fs.existsSync(path.join(FRONTEND, 'package.json'))) {
    fail('frontend/package.json not found. Run node test.js from the project root.');
  }

  const results = {};

  if (runBackend) {
    heading('Backend tests (pytest)');
    const venvPy = ensureVenv();
    results.backend = runCollecting(venvPy, ['-m', 'pytest'], BACKEND);
  }

  if (runFrontend) {
    heading('Frontend tests (vitest)');
    ensureFrontend();
    results.frontend = runCollecting(isWin ? 'npm.cmd' : 'npm', ['test'], FRONTEND, { shell: isWin });
  }

  heading('Summary');
  let failed = false;
  if ('backend' in results) {
    console.log(`Backend:  ${results.backend === 0 ? 'PASSED' : 'FAILED'}`);
    failed = failed || results.backend !== 0;
  }
  if ('frontend' in results) {
    console.log(`Frontend: ${results.frontend === 0 ? 'PASSED' : 'FAILED'}`);
    failed = failed || results.frontend !== 0;
  }

  process.exit(failed ? 1 : 0);
}

main();
