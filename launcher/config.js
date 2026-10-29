'use strict';
/**
 * How the production launcher may listen. Plain functions, so every branch is covered by
 * launcher/config.test.js without starting anything.
 *
 * Production serves the built app and the API from one uvicorn process on WEB_PORT.
 * A listener on a network address needs exactly one of:
 *   SSL_CERTFILE + SSL_KEYFILE  HTTPS on WEB_HOST.
 *   REVERSE_PROXY=1             Plain HTTP on 127.0.0.1 only; the proxy serves HTTPS.
 *   ALLOW_INSECURE_HTTP=1       Plain HTTP on one private LAN address. Nothing is encrypted.
 * A loopback listener needs none of them. Anything else stops the start with a reason.
 *
 * Settings come from the process environment first (systemd, the shell), then backend/.env.
 * A variable that is set in the environment wins even when it is empty.
 */

const crypto = require('crypto');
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
// Warn this long before the HTTPS certificate expires.
const CERT_WARN_DAYS = 30;

const SUPPORTED_MODES_HELP = [
  'Choose one supported production setup:',
  '  1. HTTPS: set SSL_CERTFILE and SSL_KEYFILE to a certificate and key that employee browsers trust.',
  '  2. Reverse proxy: set REVERSE_PROXY=1. The app listens on 127.0.0.1 and the proxy serves HTTPS.',
  '  3. Internal HTTP without encryption: set ALLOW_INSECURE_HTTP=1 and WEB_HOST to this server\'s',
  '     private LAN address (for example WEB_HOST=192.168.1.128). Passwords and sign-in tokens',
  '     then cross the network in clear text.',
  'See README.md, "Internal Linux VM".',
].join('\n');

function setting(name, env, envFile) {
  if (Object.prototype.hasOwnProperty.call(env, name) && env[name] !== undefined) return String(env[name]);
  if (envFile && Object.prototype.hasOwnProperty.call(envFile, name)) return String(envFile[name]);
  return undefined;
}

/** 1 turns a switch on; 0 or empty leaves it off. Anything else is a typo worth stopping for. */
function flag(name, env, envFile) {
  const raw = (setting(name, env, envFile) ?? '').trim();
  if (raw === '' || raw === '0') return false;
  if (raw === '1') return true;
  throw new ConfigError(`${name} must be 1 or 0, not "${raw}".`);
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

function isPrivateAddress(host) {
  const version = net.isIP(host);
  if (version === 4) {
    const [a, b] = host.split('.').map(Number);
    return a === 10 || (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168);
  }
  if (version === 6) {
    // Unique local addresses, fc00::/7.
    return /^f[cd][0-9a-f]{0,2}:/i.test(host);
  }
  return false;
}

/**
 * Certificate and key paths, checked before uvicorn sees them. null when neither is set.
 * readFile(path) returns the file's text or throws.
 */
function resolveTls({ env, envFile, backendDir, readFile, now = new Date() }) {
  const cert = (setting('SSL_CERTFILE', env, envFile) ?? '').trim();
  const key = (setting('SSL_KEYFILE', env, envFile) ?? '').trim();
  if (!cert && !key) return null;
  if (!cert || !key) {
    throw new ConfigError(
      `SSL_CERTFILE and SSL_KEYFILE must be set together (only ${cert ? 'SSL_CERTFILE' : 'SSL_KEYFILE'} is set).`,
    );
  }
  const resolve = (file) => (path.isAbsolute(file) ? file : path.join(backendDir, file));
  const files = { cert: resolve(cert), key: resolve(key) };
  const read = (name, file) => {
    try {
      return readFile(file);
    } catch (err) {
      throw new ConfigError(
        `${name} cannot be read at ${file} (${err.code || err.message}). ` +
          'Point it at an existing file this service account can read. Relative paths start at backend/.',
      );
    }
  };
  const certText = read('SSL_CERTFILE', files.cert);
  const keyText = read('SSL_KEYFILE', files.key);

  let certificate;
  try {
    certificate = new crypto.X509Certificate(certText);
  } catch (err) {
    throw new ConfigError(`SSL_CERTFILE at ${files.cert} is not a PEM certificate (${err.message}).`);
  }
  let privateKey;
  try {
    privateKey = crypto.createPrivateKey(keyText);
  } catch (err) {
    throw new ConfigError(
      `SSL_KEYFILE at ${files.key} is not an unencrypted PEM private key (${err.message}).`,
    );
  }
  if (!certificate.checkPrivateKey(privateKey)) {
    throw new ConfigError(`SSL_KEYFILE at ${files.key} does not belong to the certificate in SSL_CERTFILE.`);
  }

  const warnings = [];
  const expires = new Date(certificate.validTo);
  const daysLeft = Math.floor((expires.getTime() - now.getTime()) / 86_400_000);
  if (daysLeft < 0) {
    warnings.push(`The HTTPS certificate expired on ${expires.toISOString().slice(0, 10)}. Browsers will reject it.`);
  } else if (daysLeft <= CERT_WARN_DAYS) {
    warnings.push(
      `The HTTPS certificate expires on ${expires.toISOString().slice(0, 10)} (${daysLeft} day${daysLeft === 1 ? '' : 's'}).`,
    );
  }
  return { ...files, warnings };
}

const INSECURE_HTTP_WARNING = [
  '================================================================================',
  ' WARNING: UNENCRYPTED HTTP IS ENABLED (ALLOW_INSECURE_HTTP=1)',
  ' Passwords, sign-in tokens, and every page of asset and employee data cross the',
  ' network in clear text. Anyone who can capture traffic on this network can read',
  ' them and reuse a captured token until that session ends (logout, 2 hours idle,',
  ' or 8 hours). A private address is not protection by itself. Move to HTTPS',
  ' (SSL_CERTFILE/SSL_KEYFILE or REVERSE_PROXY=1) as soon as a certificate is available.',
  '================================================================================',
];

/**
 * Decide the production listener, or throw ConfigError with what to change.
 *
 * Returns { mode, bindHost, port, url, tls, warnings, notes } where mode is one of
 * "https", "reverse-proxy", "loopback-http", or "insecure-http".
 */
function resolveProductionListener({ env, envFile = {}, backendDir, readFile, now }) {
  const host = (env.WEB_HOST ?? DEFAULT_WEB_HOST).trim();
  const port = parsePort('WEB_PORT', env.WEB_PORT, DEFAULT_WEB_PORT);
  const vmIp = (env.VM_IP ?? '').trim();
  const behindProxy = flag('REVERSE_PROXY', env, envFile);
  const allowInsecureHttp = flag('ALLOW_INSECURE_HTTP', env, envFile);
  const loopback = LOOPBACK_HOSTS.has(host);

  if ((env.VITE_API_URL ?? '').trim()) {
    throw new ConfigError(
      'VITE_API_URL must not be set in production. The API is served from the same address as the app, ' +
        'so the browser calls /api on that address. Remove VITE_API_URL from the environment.',
    );
  }

  const tls = resolveTls({ env, envFile, backendDir, readFile, now });

  if (allowInsecureHttp && tls) {
    throw new ConfigError(
      'ALLOW_INSECURE_HTTP=1 cannot be combined with SSL_CERTFILE/SSL_KEYFILE. ' +
        'Remove ALLOW_INSECURE_HTTP to serve HTTPS, or remove the certificate settings to serve internal HTTP.',
    );
  }
  if (allowInsecureHttp && behindProxy) {
    throw new ConfigError(
      'ALLOW_INSECURE_HTTP=1 cannot be combined with REVERSE_PROXY=1. ' +
        'Behind a proxy the app stays on 127.0.0.1; remove ALLOW_INSECURE_HTTP. ' +
        'Without a proxy, remove REVERSE_PROXY.',
    );
  }

  const shown = (bind) => vmIp || bind;

  if (tls) {
    return {
      mode: 'https',
      bindHost: host,
      port,
      url: `https://${shown(host)}:${port}`,
      tls: { cert: tls.cert, key: tls.key },
      warnings: tls.warnings,
      notes: [],
    };
  }

  if (behindProxy) {
    const bindHost = loopback ? host : '127.0.0.1';
    return {
      mode: 'reverse-proxy',
      bindHost,
      port,
      url: `http://${bindHost}:${port}`,
      tls: null,
      warnings: [],
      notes: [`TLS is terminated by the reverse proxy. This process listens on ${bindHost} only.`],
    };
  }

  if (loopback) {
    return {
      mode: 'loopback-http',
      bindHost: host,
      port,
      url: `http://${host}:${port}`,
      tls: null,
      warnings: [],
      notes: allowInsecureHttp ? [`ALLOW_INSECURE_HTTP=1 has no effect: WEB_HOST=${host} is reachable from this machine only.`] : [],
    };
  }

  if (!allowInsecureHttp) {
    throw new ConfigError(
      `Production will not serve sign-in over plain HTTP on a network address (WEB_HOST=${host}) ` +
        `unless that is chosen explicitly.\n${SUPPORTED_MODES_HELP}`,
    );
  }

  if (WILDCARD_HOSTS.has(host)) {
    throw new ConfigError(
      `ALLOW_INSECURE_HTTP=1 needs WEB_HOST set to one private LAN address of this server, not ${host || 'an empty value'}, ` +
        'so plain HTTP is offered on that interface only. Example: WEB_HOST=192.168.1.128',
    );
  }
  if (net.isIP(host) === 0) {
    throw new ConfigError(
      `ALLOW_INSECURE_HTTP=1 needs WEB_HOST to be an IP address, not the name "${host}". Example: WEB_HOST=192.168.1.128`,
    );
  }
  if (!isPrivateAddress(host)) {
    throw new ConfigError(
      `ALLOW_INSECURE_HTTP=1 is refused on ${host}, which is not a private LAN address ` +
        '(10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, or IPv6 fc00::/7). Use HTTPS on this address.',
    );
  }
  if (vmIp && vmIp !== host) {
    throw new ConfigError(
      `VM_IP=${vmIp} does not match WEB_HOST=${host}. Employees would be sent to an address the app does not listen on. ` +
        'Set both to this server\'s LAN address, or leave VM_IP unset.',
    );
  }

  return {
    mode: 'insecure-http',
    bindHost: host,
    port,
    url: `http://${host}:${port}`,
    tls: null,
    warnings: INSECURE_HTTP_WARNING,
    notes: [],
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
  const args = ['-m', 'uvicorn', 'app.main:app', '--host', listener.bindHost, '--port', String(listener.port)];
  if (listener.tls) args.push('--ssl-certfile', listener.tls.cert, '--ssl-keyfile', listener.tls.key);
  // Nothing sits in front of internal HTTP, so no client may claim another address
  // with X-Forwarded-For and dodge the per-computer sign-in limits.
  if (listener.mode === 'insecure-http') args.push('--no-proxy-headers');
  return args;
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
 * True when TCP to host:port completes before timeoutMs. Used only to decide
 * whether this development process can open PostgreSQL itself. Credentials
 * are never sent.
 */
function tcpConnects(host, port, timeoutMs = 3000, connect = net.connect) {
  return new Promise((resolve) => {
    let settled = false;
    let socket;
    const finish = (ok) => {
      if (settled) return;
      settled = true;
      if (socket) {
        try {
          socket.destroy();
        } catch {
          /* already closed */
        }
      }
      resolve(Boolean(ok));
    };
    try {
      socket = connect({ host, port: Number(port) });
    } catch {
      resolve(false);
      return;
    }
    socket.setTimeout(Math.max(1, Number(timeoutMs) || 3000));
    socket.once('connect', () => finish(true));
    socket.once('timeout', () => finish(false));
    socket.once('error', () => finish(false));
  });
}

/**
 * Where the Vite /api proxy should send development requests.
 * An explicit API_PROXY_TARGET always wins. Otherwise a machine that cannot
 * open the database port uses the production app, which already has a path
 * to PostgreSQL. An empty string means proxy to the local API.
 */
function developmentApiProxyTarget({ reachable, env = {}, fallback = PRODUCTION_APP_URL } = {}) {
  const explicit = (env.API_PROXY_TARGET || '').trim();
  if (explicit) return explicit;
  if (!reachable) return fallback;
  return '';
}

module.exports = {
  ConfigError,
  INSECURE_HTTP_WARNING,
  PRODUCTION_APP_URL,
  assertBindable,
  databaseTarget,
  developmentApiProxyTarget,
  flag,
  frontendApiUrlFiles,
  isPrivateAddress,
  resolveAppMode,
  resolveProductionListener,
  resolveTls,
  tcpConnects,
  uvicornArgs,
  venvInterpreter,
};
