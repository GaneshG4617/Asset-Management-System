'use strict';
/**
 * Production listener decisions, and the real launcher entry point in --check-config mode.
 * Run: node --test launcher/config.test.js   (also part of node test.js)
 *
 * HTTPS cases use a throwaway self-signed certificate made with openssl in a temp folder.
 * It exists only for these checks; it is never a way to serve employees.
 */

const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const fs = require('node:fs');
const net = require('node:net');
const os = require('node:os');
const path = require('node:path');
const { after, before, describe, it } = require('node:test');

const {
  ConfigError,
  PRODUCTION_APP_URL,
  assertBindable,
  databaseTarget,
  developmentApiProxyTarget,
  frontendApiUrlFiles,
  isPrivateAddress,
  resolveAppMode,
  resolveProductionListener,
  tcpConnects,
  uvicornArgs,
  venvInterpreter,
} = require('./config');

const ROOT = path.resolve(__dirname, '..');
const VM = '192.168.1.128';
const readFile = (file) => fs.readFileSync(file, 'utf8');

function listener(env, envFile = {}, extra = {}) {
  return resolveProductionListener({ env, envFile, backendDir: extra.backendDir || os.tmpdir(), readFile, now: extra.now });
}

function refuses(env, pattern, envFile = {}, extra = {}) {
  assert.throws(() => listener(env, envFile, extra), (err) => {
    assert.ok(err instanceof ConfigError, `expected ConfigError, got ${err}`);
    assert.match(err.message, pattern);
    return true;
  });
}

const OPENSSL = (() => {
  const probe = spawnSync('openssl', ['version'], { encoding: 'utf8', windowsHide: true });
  return probe.status === 0;
})();
const NEEDS_OPENSSL = OPENSSL ? false : 'openssl is not installed, so no test certificate can be made';

let certDir;
function makePair(name, days = 365) {
  const cert = path.join(certDir, `${name}-cert.pem`);
  const key = path.join(certDir, `${name}-key.pem`);
  const result = spawnSync(
    'openssl',
    ['req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', key, '-out', cert, '-days', String(days), '-subj', '/CN=startup-test.invalid'],
    // Keep Git for Windows from rewriting /CN=... into a file path.
    { encoding: 'utf8', windowsHide: true, env: { ...process.env, MSYS_NO_PATHCONV: '1', MSYS2_ARG_CONV_EXCL: '*' } },
  );
  assert.equal(result.status, 0, result.stderr);
  return { cert, key };
}

let pair;
let otherPair;
before(() => {
  certDir = fs.mkdtempSync(path.join(os.tmpdir(), 'ams-startup-test-'));
  if (OPENSSL) {
    pair = makePair('a');
    otherPair = makePair('b');
  }
});
after(() => {
  fs.rmSync(certDir, { recursive: true, force: true });
});

describe('A. no certificate, no proxy, no HTTP opt-in', () => {
  it('refuses a wildcard network bind and lists the supported setups', () => {
    refuses({ WEB_HOST: '0.0.0.0' }, /will not serve sign-in over plain HTTP/);
    try {
      listener({ WEB_HOST: '0.0.0.0' });
    } catch (err) {
      assert.match(err.message, /SSL_CERTFILE and SSL_KEYFILE/);
      assert.match(err.message, /REVERSE_PROXY=1/);
      assert.match(err.message, /ALLOW_INSECURE_HTTP=1 and WEB_HOST/);
      assert.match(err.message, /192\.168\.1\.128/);
    }
  });

  it('refuses the VM address too', () => {
    refuses({ WEB_HOST: VM }, /will not serve sign-in over plain HTTP/);
  });

  it('treats ALLOW_INSECURE_HTTP=0 and an empty value as off', () => {
    refuses({ WEB_HOST: VM, ALLOW_INSECURE_HTTP: '0' }, /will not serve sign-in/);
    refuses({ WEB_HOST: VM, ALLOW_INSECURE_HTTP: '' }, /will not serve sign-in/);
  });

  it('lets the environment switch off an opt-in left in backend/.env', () => {
    refuses({ WEB_HOST: VM, ALLOW_INSECURE_HTTP: '0' }, /will not serve sign-in/, { ALLOW_INSECURE_HTTP: '1' });
  });

  it('still allows a loopback-only start without any setting', () => {
    const plan = listener({ WEB_HOST: '127.0.0.1' });
    assert.equal(plan.mode, 'loopback-http');
    assert.equal(plan.bindHost, '127.0.0.1');
  });
});

describe('B. ALLOW_INSECURE_HTTP=1 on the VM address', () => {
  it('permits production on the employee-facing address and port', () => {
    const plan = listener({ WEB_HOST: VM, VM_IP: VM, ALLOW_INSECURE_HTTP: '1' });
    assert.equal(plan.mode, 'insecure-http');
    assert.equal(plan.bindHost, VM);
    assert.equal(plan.port, 5173);
    assert.equal(plan.url, 'http://192.168.1.128:5173');
    assert.equal(plan.tls, null);
  });

  it('logs a prominent warning about unencrypted traffic', () => {
    const plan = listener({ WEB_HOST: VM, ALLOW_INSECURE_HTTP: '1' });
    const text = plan.warnings.join('\n');
    assert.match(text, /WARNING: UNENCRYPTED HTTP IS ENABLED/);
    assert.match(text, /Passwords, sign-in tokens/);
    assert.match(text, /private address is not protection/);
  });

  it('accepts the opt-in from backend/.env', () => {
    assert.equal(listener({ WEB_HOST: VM }, { ALLOW_INSECURE_HTTP: '1' }).mode, 'insecure-http');
  });

  it('runs one uvicorn process on that address only, ignoring forwarded headers', () => {
    const args = uvicornArgs(listener({ WEB_HOST: VM, ALLOW_INSECURE_HTTP: '1' }));
    assert.deepEqual(args, ['-m', 'uvicorn', 'app.main:app', '--host', VM, '--port', '5173', '--no-proxy-headers']);
    assert.ok(!args.includes('8000'));
    assert.ok(!args.includes('--reload'));
    assert.ok(!args.some((arg) => arg.startsWith('--ssl')));
  });

  it('keeps a custom test port', () => {
    assert.equal(listener({ WEB_HOST: VM, WEB_PORT: '5174', ALLOW_INSECURE_HTTP: '1' }).port, 5174);
  });

  it('needs one specific address, not every interface', () => {
    refuses({ WEB_HOST: '0.0.0.0', ALLOW_INSECURE_HTTP: '1' }, /one private LAN address/);
    refuses({ WEB_HOST: '::', ALLOW_INSECURE_HTTP: '1' }, /one private LAN address/);
  });

  it('needs an IP address, not a host name', () => {
    refuses({ WEB_HOST: 'assets.example', ALLOW_INSECURE_HTTP: '1' }, /IP address, not the name/);
  });

  it('refuses public addresses', () => {
    refuses({ WEB_HOST: '8.8.8.8', ALLOW_INSECURE_HTTP: '1' }, /not a private LAN address/);
    refuses({ WEB_HOST: '172.32.0.1', ALLOW_INSECURE_HTTP: '1' }, /not a private LAN address/);
  });

  it('refuses a displayed address that differs from the listener (the old 192.168.1.100 default)', () => {
    refuses({ WEB_HOST: VM, VM_IP: '192.168.1.100', ALLOW_INSECURE_HTTP: '1' }, /VM_IP=192\.168\.1\.100 does not match/);
  });

  it('stops on a value that only looks like yes', () => {
    refuses({ WEB_HOST: VM, ALLOW_INSECURE_HTTP: 'true' }, /ALLOW_INSECURE_HTTP must be 1 or 0, not "true"/);
    refuses({ WEB_HOST: VM, ALLOW_INSECURE_HTTP: '1 # on' }, /must be 1 or 0/);
  });

  it('notes that the opt-in does nothing on loopback', () => {
    const plan = listener({ WEB_HOST: '127.0.0.1', ALLOW_INSECURE_HTTP: '1' });
    assert.equal(plan.mode, 'loopback-http');
    assert.match(plan.notes.join(' '), /has no effect/);
  });
});

describe('C. HTTPS with a certificate and key', { skip: NEEDS_OPENSSL }, () => {
  it('starts HTTPS on the configured address without the HTTP opt-in', () => {
    const plan = listener({ WEB_HOST: '0.0.0.0', VM_IP: VM, SSL_CERTFILE: pair.cert, SSL_KEYFILE: pair.key });
    assert.equal(plan.mode, 'https');
    assert.equal(plan.bindHost, '0.0.0.0');
    assert.equal(plan.url, 'https://192.168.1.128:5173');
    assert.deepEqual(plan.warnings, []);
    const args = uvicornArgs(plan);
    assert.deepEqual(args.slice(-4), ['--ssl-certfile', pair.cert, '--ssl-keyfile', pair.key]);
    assert.ok(!args.includes('--no-proxy-headers'));
  });

  it('reads the certificate settings from backend/.env with paths relative to backend/', () => {
    const plan = listener(
      { WEB_HOST: '0.0.0.0' },
      { SSL_CERTFILE: path.basename(pair.cert), SSL_KEYFILE: path.basename(pair.key) },
      { backendDir: certDir },
    );
    assert.equal(plan.tls.cert, pair.cert);
    assert.equal(plan.tls.key, pair.key);
  });

  it('warns, without stopping, when the certificate is expired or close to it', () => {
    const env = { WEB_HOST: '0.0.0.0', SSL_CERTFILE: pair.cert, SSL_KEYFILE: pair.key };
    const soon = listener(env, {}, { now: new Date(Date.now() + 340 * 86_400_000) });
    assert.match(soon.warnings.join(' '), /expires on/);
    const later = listener(env, {}, { now: new Date(Date.now() + 400 * 86_400_000) });
    assert.match(later.warnings.join(' '), /expired on/);
  });

  it('rejects a key that belongs to another certificate', () => {
    refuses({ WEB_HOST: '0.0.0.0', SSL_CERTFILE: pair.cert, SSL_KEYFILE: otherPair.key }, /does not belong to the certificate/);
  });

  it('rejects certificates combined with the HTTP opt-in', () => {
    refuses(
      { WEB_HOST: VM, SSL_CERTFILE: pair.cert, SSL_KEYFILE: pair.key, ALLOW_INSECURE_HTTP: '1' },
      /cannot be combined with SSL_CERTFILE/,
    );
  });
});

describe('D. REVERSE_PROXY=1', () => {
  it('binds to 127.0.0.1 even when WEB_HOST is a network address', () => {
    for (const host of ['0.0.0.0', VM]) {
      const plan = listener({ WEB_HOST: host, REVERSE_PROXY: '1' });
      assert.equal(plan.mode, 'reverse-proxy');
      assert.equal(plan.bindHost, '127.0.0.1');
      assert.ok(!uvicornArgs(plan).includes('--no-proxy-headers'), 'a real proxy still forwards client addresses');
    }
  });

  it('keeps a loopback WEB_HOST as given', () => {
    assert.equal(listener({ WEB_HOST: '::1', REVERSE_PROXY: '1' }).bindHost, '::1');
  });

  it('cannot be overridden by the HTTP opt-in, from either source', () => {
    refuses({ WEB_HOST: VM, REVERSE_PROXY: '1', ALLOW_INSECURE_HTTP: '1' }, /cannot be combined with REVERSE_PROXY/);
    refuses({ WEB_HOST: VM, REVERSE_PROXY: '1' }, /cannot be combined with REVERSE_PROXY/, { ALLOW_INSECURE_HTTP: '1' });
    refuses({ WEB_HOST: VM }, /cannot be combined with REVERSE_PROXY/, { REVERSE_PROXY: '1', ALLOW_INSECURE_HTTP: '1' });
  });

  it('stops on a malformed proxy switch', () => {
    refuses({ WEB_HOST: VM, REVERSE_PROXY: 'yes' }, /REVERSE_PROXY must be 1 or 0/);
  });
});

describe('E. invalid configuration', () => {
  it('needs both certificate settings', () => {
    refuses({ WEB_HOST: '0.0.0.0', SSL_CERTFILE: 'cert.pem' }, /must be set together \(only SSL_CERTFILE/);
    refuses({ WEB_HOST: '0.0.0.0', SSL_KEYFILE: 'key.pem' }, /must be set together \(only SSL_KEYFILE/);
  });

  it('names a certificate file that does not exist', () => {
    refuses(
      { WEB_HOST: '0.0.0.0', SSL_CERTFILE: path.join(certDir, 'missing.pem'), SSL_KEYFILE: path.join(certDir, 'missing.key') },
      /SSL_CERTFILE cannot be read at .*missing\.pem/,
    );
  });

  it('rejects files that are not a certificate and key', () => {
    const junk = path.join(certDir, 'junk.pem');
    fs.writeFileSync(junk, 'not a certificate');
    refuses({ WEB_HOST: '0.0.0.0', SSL_CERTFILE: junk, SSL_KEYFILE: junk }, /not a PEM certificate/);
  });

  it('rejects a key file that is not a private key', { skip: NEEDS_OPENSSL }, () => {
    refuses({ WEB_HOST: '0.0.0.0', SSL_CERTFILE: pair.cert, SSL_KEYFILE: pair.cert }, /not an unencrypted PEM private key/);
  });

  it('rejects a bad port', () => {
    refuses({ WEB_HOST: VM, WEB_PORT: 'http', ALLOW_INSECURE_HTTP: '1' }, /WEB_PORT must be a port number/);
    refuses({ WEB_HOST: VM, WEB_PORT: '70000', ALLOW_INSECURE_HTTP: '1' }, /WEB_PORT must be a port number/);
  });

  it('rejects an API address baked into the production build', () => {
    refuses({ WEB_HOST: VM, ALLOW_INSECURE_HTTP: '1', VITE_API_URL: 'http://localhost:8000' }, /VITE_API_URL must not be set/);
  });

  it('never falls back to development for an unknown APP_MODE', () => {
    assert.equal(resolveAppMode({}), 'development');
    assert.equal(resolveAppMode({ APP_MODE: 'development' }), 'development');
    assert.equal(resolveAppMode({ APP_MODE: 'production' }), 'production');
    assert.equal(resolveAppMode({ APP_MODE: ' Production ' }), 'production');
    for (const value of ['prod', 'live', 'true']) {
      assert.throws(() => resolveAppMode({ APP_MODE: value }), /APP_MODE must be "production" or "development"/);
    }
  });

  it('rejects a bind address that is not on this machine', () => {
    const plan = listener({ WEB_HOST: VM, ALLOW_INSECURE_HTTP: '1' });
    const interfaces = { eth0: [{ address: '10.1.2.3', family: 'IPv4' }], lo: [{ address: '127.0.0.1', family: 'IPv4' }] };
    assert.throws(() => assertBindable(plan, interfaces), /WEB_HOST=192\.168\.1\.128 is not an address of this machine/);
    assertBindable(plan, { ens18: [{ address: VM, family: 'IPv4' }] });
    assertBindable(listener({ WEB_HOST: '127.0.0.1' }), {});
  });
});

describe('development API proxy when PostgreSQL is unreachable', () => {
  it('uses the production app when this computer cannot open the database port', () => {
    assert.equal(
      developmentApiProxyTarget({ reachable: false, env: {} }),
      PRODUCTION_APP_URL,
    );
    assert.equal(PRODUCTION_APP_URL, 'http://192.168.1.128:5173');
  });

  it('keeps the local API when the database port is open', () => {
    assert.equal(developmentApiProxyTarget({ reachable: true, env: {} }), '');
  });

  it('lets API_PROXY_TARGET override the automatic choice', () => {
    assert.equal(
      developmentApiProxyTarget({
        reachable: true,
        env: { API_PROXY_TARGET: 'http://192.168.1.128:5173' },
      }),
      'http://192.168.1.128:5173',
    );
  });

  it('tcpConnects is true for a listening port and false for a closed one', async () => {
    const server = net.createServer();
    await new Promise((resolve, reject) => {
      server.once('error', reject);
      server.listen(0, '127.0.0.1', resolve);
    });
    const { port } = server.address();
    try {
      assert.equal(await tcpConnects('127.0.0.1', port, 1000), true);
      assert.equal(await tcpConnects('127.0.0.1', 1, 400), false);
    } finally {
      await new Promise((resolve) => server.close(resolve));
    }
  });
});

describe('database target shown before start', () => {
  it('follows the environment, then backend/.env, then the API defaults', () => {
    assert.deepEqual(databaseTarget({}, {}), { name: 'asset_tracking', host: 'localhost', port: '5432' });
    assert.deepEqual(databaseTarget({}, { DB_NAME: 'asset_tracking', DB_HOST: '192.168.1.160' }), {
      name: 'asset_tracking',
      host: '192.168.1.160',
      port: '5432',
    });
    assert.deepEqual(
      databaseTarget({ DB_NAME: 'asset_tracking_restore_test' }, { DB_NAME: 'asset_tracking', DB_HOST: '192.168.1.160' }),
      { name: 'asset_tracking_restore_test', host: '192.168.1.160', port: '5432' },
    );
  });
});

describe('F. frontend API address', () => {
  it('finds a stale VITE_API_URL in frontend env files, and ignores empty ones', () => {
    const dir = fs.mkdtempSync(path.join(certDir, 'frontend-'));
    fs.writeFileSync(path.join(dir, '.env'), 'VITE_API_URL=\n');
    fs.writeFileSync(path.join(dir, '.env.production'), '# old\nVITE_API_URL="http://192.168.1.100:8000"\n');
    assert.deepEqual(frontendApiUrlFiles(dir, readFile), ['.env.production']);
  });

  it('knows private ranges', () => {
    for (const ip of ['10.0.0.1', '172.16.0.1', '172.31.255.255', '192.168.1.128', 'fd12:3456::1']) assert.ok(isPrivateAddress(ip), ip);
    for (const ip of ['8.8.8.8', '172.32.0.1', '169.254.1.1', '100.64.0.1', '2001:db8::1', '127.0.0.1']) assert.ok(!isPrivateAddress(ip), ip);
  });
});

// The real launcher, copied to a temp folder so a developer's backend/.env cannot change the outcome.
describe('launcher entry point (--check-config)', () => {
  const CONTROLLED = ['APP_MODE', 'WEB_HOST', 'WEB_PORT', 'VM_IP', 'SSL_CERTFILE', 'SSL_KEYFILE', 'REVERSE_PROXY', 'ALLOW_INSECURE_HTTP', 'VITE_API_URL'];
  let copy;

  before(() => {
    copy = fs.mkdtempSync(path.join(os.tmpdir(), 'ams-launcher-'));
    fs.mkdirSync(path.join(copy, 'launcher'));
    for (const file of ['start.js', 'start-vm.js', path.join('launcher', 'config.js')]) {
      fs.copyFileSync(path.join(ROOT, file), path.join(copy, file));
    }
  });
  after(() => fs.rmSync(copy, { recursive: true, force: true }));

  function launch(script, env) {
    const base = { ...process.env };
    for (const key of Object.keys(base)) if (CONTROLLED.includes(key.toUpperCase())) delete base[key];
    return spawnSync(process.execPath, [script, '--check-config'], {
      cwd: copy,
      env: { ...base, ...env },
      encoding: 'utf8',
      windowsHide: true,
      timeout: 30_000,
    });
  }

  function privateLocalAddress() {
    for (const entries of Object.values(os.networkInterfaces())) {
      for (const entry of entries || []) {
        if (entry.family === 'IPv4' && !entry.internal && isPrivateAddress(entry.address)) return entry.address;
      }
    }
    return null;
  }

  it('start-vm.js refuses network HTTP by default and explains the options', () => {
    const run = launch('start-vm.js', {});
    assert.equal(run.status, 1);
    assert.match(run.stderr, /will not serve sign-in over plain HTTP on a network address \(WEB_HOST=0\.0\.0\.0\)/);
    assert.match(run.stderr, /ALLOW_INSECURE_HTTP=1/);
    assert.doesNotMatch(run.stdout, /Configuration is valid/);
  });

  it('start-vm.js accepts the opt-in on a private address of this machine and warns', { skip: privateLocalAddress() ? false : 'this machine has no private IPv4 address' }, () => {
    const host = privateLocalAddress();
    const run = launch('start-vm.js', { ALLOW_INSECURE_HTTP: '1', WEB_HOST: host });
    assert.equal(run.status, 0, run.stderr);
    assert.match(run.stdout, new RegExp(`App → http://${host.replace(/\./g, '\\.')}:5173`));
    assert.match(run.stdout, /\(insecure-http\)\. No other port is opened/);
    assert.match(run.stderr, /\[security\]\s+WARNING: UNENCRYPTED HTTP IS ENABLED/);
  });

  it('start-vm.js names the database it would write to, without credentials', () => {
    fs.mkdirSync(path.join(copy, 'backend'), { recursive: true });
    const envFile = path.join(copy, 'backend', '.env');
    fs.writeFileSync(envFile, 'DB_HOST=192.168.1.160\nDB_NAME=asset_tracking\nDB_PASSWORD=not-for-output-7f3a\n');
    try {
      const run = launch('start-vm.js', { WEB_HOST: '127.0.0.1', DB_NAME: 'asset_tracking_restore_test' });
      assert.equal(run.status, 0, run.stderr);
      assert.match(run.stdout, /Database → asset_tracking_restore_test on 192\.168\.1\.160:5432/);
      assert.doesNotMatch(run.stdout + run.stderr, /not-for-output-7f3a/);
    } finally {
      fs.rmSync(envFile);
    }
  });

  it('start-vm.js stops when WEB_HOST is not an address of this machine', { skip: Object.values(os.networkInterfaces()).flat().some((e) => e && e.address === VM) ? 'this machine is the VM' : false }, () => {
    const run = launch('start-vm.js', { ALLOW_INSECURE_HTTP: '1', WEB_HOST: VM });
    assert.equal(run.status, 1);
    assert.match(run.stderr, /WEB_HOST=192\.168\.1\.128 is not an address of this machine/);
  });

  it('start-vm.js never runs development mode', () => {
    const run = launch('start-vm.js', { APP_MODE: 'development', WEB_HOST: '0.0.0.0' });
    assert.equal(run.status, 1);
    assert.match(run.stderr, /always runs production/);
  });

  it('start.js stops on an unknown APP_MODE instead of starting development servers', () => {
    const run = launch('start.js', { APP_MODE: 'prod', WEB_HOST: '0.0.0.0' });
    assert.equal(run.status, 1);
    assert.match(run.stderr, /APP_MODE must be "production" or "development"/);
  });

  it('start-vm.js reads the opt-in and refusals from backend/.env', () => {
    fs.mkdirSync(path.join(copy, 'backend'), { recursive: true });
    const envFile = path.join(copy, 'backend', '.env');
    fs.writeFileSync(envFile, 'ALLOW_INSECURE_HTTP=1\nREVERSE_PROXY=1\n');
    try {
      const run = launch('start-vm.js', { WEB_HOST: VM });
      assert.equal(run.status, 1);
      assert.match(run.stderr, /cannot be combined with REVERSE_PROXY/);
    } finally {
      fs.rmSync(envFile);
    }
  });
});

describe('virtual environment interpreter', () => {
  const root = path.join(os.tmpdir(), 'ams-venv-interpreter');
  const windowsPy = path.join(root, '.venv', 'Scripts', 'python.exe');
  const linuxPy = path.join(root, '.venv', 'bin', 'python');

  it('selects Scripts/python.exe on Windows', () => {
    const found = venvInterpreter({
      platform: 'win32',
      backendDir: root,
      exists: (file) => file === windowsPy,
    });
    assert.equal(found, windowsPy);
  });

  it('selects bin/python on Linux', () => {
    const found = venvInterpreter({
      platform: 'linux',
      backendDir: root,
      exists: (file) => file === linuxPy,
    });
    assert.equal(found, linuxPy);
  });

  it('returns null when this operating system has no environment yet', () => {
    assert.equal(
      venvInterpreter({ platform: 'linux', backendDir: root, exists: () => false }),
      null,
    );
    assert.equal(
      venvInterpreter({ platform: 'win32', backendDir: root, exists: () => false }),
      null,
    );
  });

  it('refuses a Windows environment on Linux', () => {
    assert.throws(
      () => venvInterpreter({
        platform: 'linux',
        backendDir: root,
        exists: (file) => file === windowsPy,
      }),
      (err) => {
        assert.ok(err instanceof ConfigError);
        assert.match(err.message, /created on Windows/);
        assert.match(err.message, /backend[/\\]\.venv[/\\]bin[/\\]python/);
        return true;
      },
    );
  });

  it('refuses a Linux environment on Windows', () => {
    assert.throws(
      () => venvInterpreter({
        platform: 'win32',
        backendDir: root,
        exists: (file) => file === linuxPy,
      }),
      (err) => {
        assert.ok(err instanceof ConfigError);
        assert.match(err.message, /created on Linux or macOS/);
        assert.match(err.message, /Scripts[/\\]python\.exe/);
        return true;
      },
    );
  });

  it('prefers the native interpreter when both layouts are present', () => {
    const found = venvInterpreter({
      platform: 'linux',
      backendDir: root,
      exists: (file) => file === windowsPy || file === linuxPy,
    });
    assert.equal(found, linuxPy);
  });

  it('rejects an unsupported operating system', () => {
    assert.throws(
      () => venvInterpreter({ platform: 'sunos', backendDir: root, exists: () => false }),
      /supported on Windows, Linux, and macOS/,
    );
  });
});
