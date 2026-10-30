'use strict';
/**
 * How the production launcher may listen. Plain functions, so every branch is covered by
 * launcher/config.test.js without starting anything.
 *
 * Production serves the built app and the API from one uvicorn process on WEB_HOST:WEB_PORT,
 * over plain HTTP. The app runs on the internal VM only, so there is no HTTPS, certificate,
 * or reverse-proxy setting. Passwords and sign-in tokens are not encrypted on the network.
 *
 * Settings come from the process environment first (systemd, the shell), then backend/.env.
 * A variable that is set in the environment wins even when it is empty.
 */

const net = require('net');
const path = require('path');

class ConfigError extends Error {
  constructor(message) {
    super(message);
    this.name = 'ConfigError';
  }
}

const LOOPBACK_HOSTS = new Set(['127.0.0.1', 'localhost', '::1']);
const WILDCARD_HOSTS = new Set(['', '0.0.0.0', '::']);
const DEFAULT_WEB_HOST = '127.0.0.1';
const DEFAULT_WEB_PORT = 5173;
// HTTPS settings from earlier versions. They are not read any more; the start notes them.
const RETIRED_SETTINGS = ['SSL_CERTFILE', 'SSL_KEYFILE', 'REVERSE_PROXY', 'ALLOW_INSECURE_HTTP'];

function setting(name, env, envFile) {
  if (Object.prototype.hasOwnProperty.call(env, name) && env[name] !== undefined) return String(env[name]);
  if (envFile && Object.prototype.hasOwnProperty.call(envFile, name)) return String(envFile[name]);
  return undefined;
}

/** development (node start.js) or production (node start-vm.js). Unknown values never fall back to development. */
function resolveAppMode(env) {
  const raw = (env.APP_MODE ?? '').trim().toLowerCase();
  if (raw === '' || raw === 'development') return 'development';
  if (raw === 'production') return 'production';
  throw new ConfigError(
    `APP_MODE must be "production" or "development", not "${env.APP_MODE}". ` +
      'Use node start-vm.js for the production server and node start.js for development.',
  );
}

function parsePort(name, raw, fallback) {
  const text = (raw ?? '').trim();
  if (text === '') return fallback;
  const port = Number(text);
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    throw new ConfigError(`${name} must be a port number from 1 to 65535, not "${raw}".`);
  }
  return port;
}

/**
 * Decide the production listener, or throw ConfigError with what to change.
 *
 * Returns { bindHost, port, url, notes }. The listener is always plain HTTP.
 */
function resolveProductionListener({ env, envFile = {} }) {
  const host = (env.WEB_HOST ?? DEFAULT_WEB_HOST).trim();
  const port = parsePort('WEB_PORT', env.WEB_PORT, DEFAULT_WEB_PORT);
  const vmIp = (env.VM_IP ?? '').trim();
  const wildcard = WILDCARD_HOSTS.has(host);

  if ((env.VITE_API_URL ?? '').trim()) {
    throw new ConfigError(
      'VITE_API_URL must not be set in production. The API is served from the same address as the app, ' +
        'so the browser calls /api on that address. Remove VITE_API_URL from the environment.',
    );
  }
  if (vmIp && !wildcard && !LOOPBACK_HOSTS.has(host) && vmIp !== host) {
    throw new ConfigError(
      `VM_IP=${vmIp} does not match WEB_HOST=${host}. Employees would be sent to an address the app does not listen on. ` +
        'Set both to this server\'s LAN address, or leave VM_IP unset.',
    );
  }

  const retired = RETIRED_SETTINGS.filter((name) => (setting(name, env, envFile) ?? '').trim());
  const shown = wildcard ? vmIp || '<this-machine-ip>' : host;
  return {
    bindHost: host || '0.0.0.0',
    port,
    url: `http://${shown}:${port}`,
    notes: retired.length
      ? [`${retired.join(', ')} ${retired.length === 1 ? 'is' : 'are'} no longer used. The app serves plain HTTP only.`]
      : [],
  };
}

/**
 * The database the API will open, resolved like backend/app/core/config.py (environment,
 * then backend/.env, then its defaults). Name and host only; credentials are never read here.
 */
function databaseTarget(env, envFile = {}) {
  const pick = (name, fallback) => (setting(name, env, envFile) ?? '').trim() || fallback;
  return { name: pick('DB_NAME', 'asset_tracking'), host: pick('DB_HOST', 'localhost'), port: pick('DB_PORT', '5432') };
}

/** Addresses of this machine, from os.networkInterfaces(). */
function localAddresses(interfaces) {
  const found = new Set();
  for (const entries of Object.values(interfaces || {})) {
    for (const entry of entries || []) {
      if (entry && entry.address) found.add(entry.address.split('%')[0]);
    }
  }
  return found;
}

/** A specific bind address must belong to this machine; wildcards and loopback always do. */
function assertBindable(listener, interfaces) {
  const host = listener.bindHost;
  if (WILDCARD_HOSTS.has(host) || LOOPBACK_HOSTS.has(host) || net.isIP(host) === 0) return;
  if (!localAddresses(interfaces).has(host)) {
    throw new ConfigError(
      `WEB_HOST=${host} is not an address of this machine. ` +
        'Check `ip -brief address` and set WEB_HOST to this server\'s LAN address.',
    );
  }
}

/** The single production process. No other port is opened. */
function uvicornArgs(listener) {
  // Nothing sits in front of the app, so no client may claim another address
  // with X-Forwarded-For and dodge the per-computer sign-in limits.
  return ['-m', 'uvicorn', 'app.main:app', '--host', listener.bindHost, '--port', String(listener.port), '--no-proxy-headers'];
}

const FRONTEND_ENV_FILES = ['.env', '.env.local', '.env.production', '.env.production.local'];

/** frontend/.env* files that set VITE_API_URL. The production build overrides them with an empty value. */
function frontendApiUrlFiles(frontendDir, readFile) {
  const found = [];
  for (const name of FRONTEND_ENV_FILES) {
    let text;
    try {
      text = readFile(path.join(frontendDir, name));
    } catch {
      continue;
    }
    for (const line of text.split(/\r?\n/)) {
      const match = /^\s*VITE_API_URL\s*=\s*(.*?)\s*$/.exec(line);
      if (match && match[1].replace(/^(['"])(.*)\1$/, '$2').trim()) found.push(name);
    }
  }
  return found;
}

const NATIVE_VENV = {
  win32: ['Scripts', 'python.exe'],
  linux: ['bin', 'python'],
  darwin: ['bin', 'python'],
};

/**
 * Python inside backend/.venv for this operating system.
 * Returns null when that environment has not been created yet.
 * A Windows environment is never selected on Linux or macOS, and the reverse is never selected on Windows.
 */
function venvInterpreter({ platform, backendDir, exists }) {
  const nativeParts = NATIVE_VENV[platform];
  if (!nativeParts) {
    throw new ConfigError(
      `Python environments are supported on Windows, Linux, and macOS. This system is ${platform}.`,
    );
  }
  const native = path.join(backendDir, '.venv', ...nativeParts);
  if (exists(native)) return native;

  const foreignParts = platform === 'win32' ? ['bin', 'python'] : ['Scripts', 'python.exe'];
  const foreign = path.join(backendDir, '.venv', ...foreignParts);
  if (exists(foreign)) {
    const expected = path.join('backend', '.venv', ...nativeParts);
    const found = platform === 'win32' ? 'Linux or macOS' : 'Windows';
    throw new ConfigError(
      `backend/.venv was created on ${found} (${foreign}). Remove that backend/.venv folder and start again. ` +
        `This computer needs ${expected}.`,
    );
  }
  return null;
}

const PRODUCTION_APP_URL = 'http://192.168.1.128:5173';

/**
 * Why TCP to host:port did not complete before timeoutMs: null when it connected,
 * "timeout" when nothing answered, otherwise the socket error code (ECONNREFUSED,
 * ENOTFOUND, ...). Used only to decide whether this development process can open
 * PostgreSQL itself. Credentials are never sent.
 */
function tcpFailure(host, port, timeoutMs = 3000, connect = net.connect) {
  return new Promise((resolve) => {
    let settled = false;
    let socket;
    const finish = (reason) => {
      if (settled) return;
      settled = true;
      if (socket) {
        try {
          socket.destroy();
        } catch {
          /* already closed */
        }
      }
      resolve(reason);
    };
    try {
      socket = connect({ host, port: Number(port) });
    } catch (err) {
      resolve(err.code || err.message);
      return;
    }
    socket.setTimeout(Math.max(1, Number(timeoutMs) || 3000));
    socket.once('connect', () => finish(null));
    socket.once('timeout', () => finish('timeout'));
    socket.once('error', (err) => finish(err.code || err.message));
  });
}

const UNREACHABLE_CAUSES = {
  timeout: (db) =>
    `Nothing answered. A firewall on ${db.host}, or between this computer and it, is most likely dropping port ${db.port}.`,
  ECONNREFUSED: (db) =>
    `${db.host} refused the connection. PostgreSQL is stopped there, or its listen_addresses does not include this network.`,
  ENOTFOUND: (db) => `The host name ${db.host} could not be resolved.`,
};

/**
 * Why development stops before installing or starting anything when PostgreSQL
 * cannot be opened. The API would start, but sign-in and every data call would
 * answer 503. reason comes from tcpFailure.
 */
function unreachableDatabaseMessage(db, reason) {
  const where = `${db.host}:${db.port}`;
  const cause = UNREACHABLE_CAUSES[reason] ? UNREACHABLE_CAUSES[reason](db) : `The connection failed (${reason}).`;
  return [
    `PostgreSQL at ${where} (database ${db.name}) is not reachable from this computer. ${cause}`,
    'The API and web servers were not started, because sign-in and every data call would fail with 503.',
    `Fix the connection to ${where} (firewall, listen_addresses, pg_hba.conf), or change DB_HOST in backend/.env ` +
      'to a database this computer can reach. API_PROXY_TARGET sends /api to another running app instead.',
  ].join('\n');
}

/**
 * Where the Vite /api proxy should send development requests.
 * An empty string means the local API. That API uses the database named in
 * backend/.env, including the company database. API_PROXY_TARGET is an
 * explicit override. A closed database port does not switch the proxy to
 * another application.
 */
function developmentApiProxyTarget({ env = {} } = {}) {
  return (env.API_PROXY_TARGET || '').trim();
}

module.exports = {
  ConfigError,
  PRODUCTION_APP_URL,
  assertBindable,
  databaseTarget,
  developmentApiProxyTarget,
  frontendApiUrlFiles,
  resolveAppMode,
  resolveProductionListener,
  tcpFailure,
  unreachableDatabaseMessage,
  uvicornArgs,
  venvInterpreter,
};
