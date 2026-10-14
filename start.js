#!/usr/bin/env node
/**
 * Single-command launcher for Asset Tracking System.
 * On a new machine this installs Python and Node dependencies, then starts
 * FastAPI (port 8000) and Vite (port 5173).
 *
 * Usage:
 *   node start.js
 *   npm start
 *
 * The branch name is not used. start-vm.js is the production server start.
 */

const { spawn, spawnSync, execSync } = require('child_process');
const crypto = require('crypto');
const fs = require('fs');
const net = require('net');
const path = require('path');

const ROOT = __dirname;
const BACKEND = path.join(ROOT, 'backend');
const FRONTEND = path.join(ROOT, 'frontend');
const isWin = process.platform === 'win32';

const API_PORT = Number(process.env.API_PORT || 8000);
const WEB_PORT = Number(process.env.WEB_PORT || 5173);
const API_HOST = process.env.API_HOST || '127.0.0.1';
const WEB_HOST = process.env.WEB_HOST || '127.0.0.1';
const VM_IP = process.env.VM_IP || '';
// production: build the frontend once and let the API serve it on WEB_PORT (start-vm.js).
const PRODUCTION = process.env.APP_MODE === 'production';

const children = [];
let shuttingDown = false;

function log(label, message) {
  const text = String(message).replace(/\r?\n$/, '');
  if (!text) return;
  for (const line of text.split(/\r?\n/)) {
    console.log(`[${label}] ${line}`);
  }
}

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

function run(command, args, cwd, options = {}) {
  const useShell = Boolean(options.shell);
  // When shell is enabled, Node deprecates passing a separate args array (DEP0190)
  // because it just concatenates them unescaped. Build one pre-quoted command string instead.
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
    fail(`${result.error.message}\nTried: ${command} ${args.join(' ')}`);
  }
  if (result.status !== 0) {
    fail(`Command failed (${result.status}): ${command} ${args.join(' ')}`);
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
  fail('Python was not found. Install Python 3.11+ and add it to PATH, then run: node start.js');
}

function venvPythonPath() {
  const win = path.join(BACKEND, '.venv', 'Scripts', 'python.exe');
  const nix = path.join(BACKEND, '.venv', 'bin', 'python');
  if (fs.existsSync(win)) return win;
  if (fs.existsSync(nix)) return nix;
  return null;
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
    run(systemPy, ['-m', 'venv', '.venv'], BACKEND);
    venvPy = venvPythonPath();
    if (!venvPy) fail('Failed to create backend/.venv');
  }

  const requirements = path.join(BACKEND, 'requirements.txt');
  if (!fs.existsSync(requirements)) fail('backend/requirements.txt not found.');

  const stamp = path.join(BACKEND, '.venv', '.requirements.sha256');
  const hash = fileHash(requirements);
  const packagesOk = pythonImportOk(venvPy, ['fastapi', 'uvicorn', 'sqlalchemy']);
  if (readStamp(stamp) === hash && packagesOk) return venvPy;

  console.log('[setup] Installing Python packages into backend/.venv …');
  run(venvPy, ['-m', 'pip', 'install', '--upgrade', 'pip'], BACKEND);
  run(venvPy, ['-m', 'pip', 'install', '-r', 'requirements.txt'], BACKEND);
  writeStamp(stamp, hash);
  return venvPy;
}

function ensureFrontend() {
  const pkg = path.join(FRONTEND, 'package.json');
  const lock = path.join(FRONTEND, 'package-lock.json');
  const viteJs = path.join(FRONTEND, 'node_modules', 'vite', 'bin', 'vite.js');
  const stamp = path.join(FRONTEND, 'node_modules', '.install-hash');
  const hasLock = fs.existsSync(lock);
  const hash = fileHash(pkg) + (hasLock ? `:${fileHash(lock)}` : '');
  const needInstall = !fs.existsSync(viteJs) || readStamp(stamp) !== hash;

  if (needInstall) {
    // Always pass --include=dev: npm derives its default omit=dev from NODE_ENV=production
    // (set by the VM's systemd unit), which silently skips devDependencies like vite and
    // breaks the build. `npm ci` is preferred when a lockfile is present since this is a
    // deployment install and must match package-lock.json exactly.
    const installArgs = hasLock ? ['ci', '--include=dev'] : ['install', '--include=dev'];
    console.log(`[setup] Installing frontend packages (npm ${installArgs.join(' ')}) …`);
    run(isWin ? 'npm.cmd' : 'npm', installArgs, FRONTEND, { shell: isWin });
    if (!fs.existsSync(viteJs)) {
      fail('Frontend install finished but Vite is still missing. Check frontend/package.json.');
    }
    writeStamp(stamp, hash);
  }
  return viteJs;
}

function ensureEnv() {
  const envFile = path.join(BACKEND, '.env');
  const envExample = path.join(BACKEND, '.env.example');
  if (fs.existsSync(envFile)) return;
  if (!fs.existsSync(envExample)) {
    fail('backend/.env is missing and there is no backend/.env.example to copy.');
  }
  fs.copyFileSync(envExample, envFile);
  console.log('[setup] Created backend/.env from .env.example');
  console.log('[setup] Edit backend/.env with this machine’s database settings before using the app.');
}

/** KEY=VALUE pairs from backend/.env, for the few settings the launcher itself needs. */
function readEnvFile() {
  const values = {};
  try {
    for (const line of fs.readFileSync(path.join(BACKEND, '.env'), 'utf8').split(/\r?\n/)) {
      const match = /^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)\s*$/.exec(line);
      if (!match) continue;
      values[match[1].toUpperCase()] = match[2].replace(/^(['"])(.*)\1$/, '$2');
    }
  } catch {
    /* no .env yet */
  }
  return values;
}

/** HTTPS certificate paths from the environment or backend/.env; null when not configured. */
function tlsFiles() {
  const env = readEnvFile();
  const cert = process.env.SSL_CERTFILE || env.SSL_CERTFILE || '';
  const key = process.env.SSL_KEYFILE || env.SSL_KEYFILE || '';
  if (!cert && !key) return null;
  const resolve = (file) => (path.isAbsolute(file) ? file : path.join(BACKEND, file));
  const files = { cert: resolve(cert), key: resolve(key) };
  if (!cert || !key || !fs.existsSync(files.cert) || !fs.existsSync(files.key)) {
    fail('SSL_CERTFILE and SSL_KEYFILE must both point to existing files (paths may be relative to backend/).');
  }
  return files;
}

async function startProduction(python, viteJs) {
  console.log('[setup] Building the frontend for production …');
  run(process.execPath, [viteJs, 'build'], FRONTEND);
  const dist = path.join(FRONTEND, 'dist');
  if (!fs.existsSync(path.join(dist, 'index.html'))) fail('Frontend build did not produce frontend/dist/index.html.');

  if (await portInUse(WEB_PORT)) freePort(WEB_PORT);
  await new Promise((r) => setTimeout(r, 800));
  if (await portInUse(WEB_PORT)) fail(`Port ${WEB_PORT} is still busy. Close the other process and try again.`);

  const tls = tlsFiles();
  const envFile = readEnvFile();
  const behindProxy = process.env.REVERSE_PROXY === '1' || envFile.REVERSE_PROXY === '1';
  const localBind = WEB_HOST === '127.0.0.1' || WEB_HOST === 'localhost' || WEB_HOST === '::1';
  let bindHost = WEB_HOST;
  if (!tls && !localBind) {
    if (!behindProxy) {
      fail(
        'Production will not serve passwords over plain HTTP on a network interface. ' +
          'Set SSL_CERTFILE and SSL_KEYFILE, or set REVERSE_PROXY=1 so the app binds only to 127.0.0.1 behind a TLS proxy.',
      );
    }
    bindHost = '127.0.0.1';
  }
  const scheme = tls ? 'https' : 'http';
  const host = VM_IP || bindHost;
  console.log('────────────────────────────────────────────');
  console.log(' Asset Tracking System (production)');
  console.log(` App → ${scheme}://${host}:${WEB_PORT}`);
  if (!tls && behindProxy) {
    console.log(' TLS is terminated by the reverse proxy. This process listens on 127.0.0.1 only.');
  }
  console.log(' Press Ctrl+C to stop');
  console.log('────────────────────────────────────────────\n');

  const args = ['-m', 'uvicorn', 'app.main:app', '--host', bindHost, '--port', String(WEB_PORT)];
  if (tls) args.push('--ssl-certfile', tls.cert, '--ssl-keyfile', tls.key);
  // One process on purpose: sign-in limits and the daily health job live in this process.
  spawnProc('app', python, args, BACKEND, { FRONTEND_DIST: dist, APP_ENV: 'production' });

  process.on('SIGINT', () => shutdown(0));
  process.on('SIGTERM', () => shutdown(0));
}

function ensureProject() {
  if (!fs.existsSync(path.join(BACKEND, 'app', 'main.py'))) {
    fail('backend/app/main.py not found. Run node start.js from the project root.');
  }
  if (!fs.existsSync(path.join(FRONTEND, 'package.json'))) {
    fail('frontend/package.json not found. Run node start.js from the project root.');
  }
  if (!which(isWin ? 'npm.cmd' : 'npm') && !which('npm')) {
    fail('npm was not found. Install Node.js from https://nodejs.org and try again.');
  }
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

function spawnProc(label, command, args, cwd, extraEnv = {}) {
  const child = spawn(command, args, {
    cwd,
    shell: false,
    env: { ...process.env, FORCE_COLOR: '1', ...extraEnv },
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

async function main() {
  ensureProject();
  ensureEnv();
  const python = ensureVenv();
  const viteJs = ensureFrontend();

  if (PRODUCTION) {
    await startProduction(python, viteJs);
    return;
  }

  if (await portInUse(API_PORT)) freePort(API_PORT);
  if (await portInUse(WEB_PORT)) freePort(WEB_PORT);
  await new Promise((r) => setTimeout(r, 800));

  function portBusyHint(port) {
    if (isWin) {
      return (
        `Port ${port} is still busy. Close the other process or run:\n` +
        `  netstat -ano | findstr ":${port}"\n` +
        `  taskkill /F /PID <pid>`
      );
    }
    return (
      `Port ${port} is still busy. Close the other process or run:\n` +
      `  lsof -i tcp:${port}\n` +
      `  kill <pid>`
    );
  }

  if (await portInUse(API_PORT)) {
    fail(portBusyHint(API_PORT));
  }
  if (await portInUse(WEB_PORT)) {
    fail(portBusyHint(WEB_PORT));
  }

  const webUrl = VM_IP
    ? `http://${VM_IP}:${WEB_PORT}`
    : WEB_HOST === '0.0.0.0' || WEB_HOST === '::'
      ? `http://<this-machine-ip>:${WEB_PORT}`
      : `http://${WEB_HOST}:${WEB_PORT}`;

  console.log('────────────────────────────────────────────');
  console.log(' Asset Tracking System');
  console.log(` Backend  → http://${API_HOST}:${API_PORT}`);
  console.log(` Frontend → ${webUrl}`);
  console.log(` API docs → http://${API_HOST}:${API_PORT}/docs`);
  console.log(' Press Ctrl+C to stop both');
  console.log('────────────────────────────────────────────\n');

  // No --reload here: on Windows the reloader parent often exits and kills this launcher.
  spawnProc(
    'api',
    python,
    ['-m', 'uvicorn', 'app.main:app', '--host', API_HOST, '--port', String(API_PORT)],
    BACKEND,
  );

  // Run Vite via node (avoids Windows npm.cmd spawn EINVAL).
  // Pass API_PORT so the Vite proxy stays on the same port as Uvicorn.
  spawnProc(
    'web',
    process.execPath,
    [viteJs, '--host', WEB_HOST, '--port', String(WEB_PORT)],
    FRONTEND,
    { API_PORT: String(API_PORT) },
  );

  process.on('SIGINT', () => shutdown(0));
  process.on('SIGTERM', () => shutdown(0));
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
