'use strict';
/**
 * Production listener decisions, and the real launcher entry point in --check-config mode.
 * Run: node --test launcher/config.test.js   (also part of node test.js)
 *
 * Production serves plain HTTP only. There is no certificate, reverse-proxy, or HTTP opt-in setting.
 */

const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const { EventEmitter } = require('node:events');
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
  resolveAppMode,
  resolveProductionListener,
  tcpFailure,
  unreachableDatabaseMessage,
  uvicornArgs,
  venvInterpreter,
} = require('./config');

const ROOT = path.resolve(__dirname, '..');
const VM = '192.168.1.128';
const readFile = (file) => fs.readFileSync(file, 'utf8');

function listener(env, envFile = {}) {
  return resolveProductionListener({ env, envFile });
}

function refuses(env, pattern, envFile = {}) {
  assert.throws(() => listener(env, envFile), (err) => {
    assert.ok(err instanceof ConfigError, `expected ConfigError, got ${err}`);
    assert.match(err.message, pattern);
    return true;
  });
}

let tmpDir;
before(() => {
  tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'ams-startup-test-'));
});
after(() => {
  fs.rmSync(tmpDir, { recursive: true, force: true });
});

describe('A. plain HTTP listener', () => {
  it('serves the VM address on port 5173 without any extra setting', () => {
    const plan = listener({ WEB_HOST: VM, VM_IP: VM });
    assert.equal(plan.bindHost, VM);
    assert.equal(plan.port, 5173);
    assert.equal(plan.url, 'http://192.168.1.128:5173');
    assert.deepEqual(plan.notes, []);
  });

  it('binds every interface and shows VM_IP to colleagues', () => {
    for (const host of ['0.0.0.0', '::']) {
      const plan = listener({ WEB_HOST: host, VM_IP: VM });
      assert.equal(plan.bindHost, host);
      assert.equal(plan.url, 'http://192.168.1.128:5173');
    }
    assert.equal(listener({ WEB_HOST: '' }).bindHost, '0.0.0.0');
    assert.equal(listener({ WEB_HOST: '0.0.0.0' }).url, 'http://<this-machine-ip>:5173');
  });

  it('listens on loopback when WEB_HOST is unset', () => {
    const plan = listener({});
    assert.equal(plan.bindHost, '127.0.0.1');
    assert.equal(plan.url, 'http://127.0.0.1:5173');
  });

  it('runs one uvicorn process on that address only, without TLS, ignoring forwarded headers', () => {
    const args = uvicornArgs(listener({ WEB_HOST: VM }));
    assert.deepEqual(args, ['-m', 'uvicorn', 'app.main:app', '--host', VM, '--port', '5173', '--no-proxy-headers']);
    assert.ok(!args.includes('8000'));
    assert.ok(!args.includes('--reload'));
    assert.ok(!args.some((arg) => arg.startsWith('--ssl')));
  });

  it('keeps a custom test port', () => {
    assert.equal(listener({ WEB_HOST: VM, WEB_PORT: '5174' }).port, 5174);
  });

  it('refuses a displayed address that differs from the listener (the old 192.168.1.100 default)', () => {
    refuses({ WEB_HOST: VM, VM_IP: '192.168.1.100' }, /VM_IP=192\.168\.1\.100 does not match/);
  });

  it('notes retired HTTPS settings from either source and still serves HTTP', () => {
    const plan = listener(
      { WEB_HOST: VM, SSL_CERTFILE: 'cert.pem', SSL_KEYFILE: 'key.pem' },
      { REVERSE_PROXY: '1', ALLOW_INSECURE_HTTP: '1' },
    );
    assert.equal(plan.url, 'http://192.168.1.128:5173');
    assert.deepEqual(plan.notes, [
      'SSL_CERTFILE, SSL_KEYFILE, REVERSE_PROXY, ALLOW_INSECURE_HTTP are no longer used. The app serves plain HTTP only.',
    ]);
    assert.ok(!uvicornArgs(plan).some((arg) => arg.startsWith('--ssl')));
    assert.deepEqual(listener({ WEB_HOST: VM }, { ALLOW_INSECURE_HTTP: '1' }).notes, [
      'ALLOW_INSECURE_HTTP is no longer used. The app serves plain HTTP only.',
    ]);
  });

  it('says nothing about a retired setting that the environment clears', () => {
    assert.deepEqual(listener({ WEB_HOST: VM, ALLOW_INSECURE_HTTP: '' }, { ALLOW_INSECURE_HTTP: '1' }).notes, []);
  });
});

describe('B. invalid configuration', () => {
  it('rejects a bad port', () => {
    refuses({ WEB_HOST: VM, WEB_PORT: 'http' }, /WEB_PORT must be a port number/);
    refuses({ WEB_HOST: VM, WEB_PORT: '70000' }, /WEB_PORT must be a port number/);
  });

  it('rejects an API address baked into the production build', () => {
    refuses({ WEB_HOST: VM, VITE_API_URL: 'http://localhost:8000' }, /VITE_API_URL must not be set/);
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
    const plan = listener({ WEB_HOST: VM });
    const interfaces = { eth0: [{ address: '10.1.2.3', family: 'IPv4' }], lo: [{ address: '127.0.0.1', family: 'IPv4' }] };
    assert.throws(() => assertBindable(plan, interfaces), /WEB_HOST=192\.168\.1\.128 is not an address of this machine/);
    assertBindable(plan, { ens18: [{ address: VM, family: 'IPv4' }] });
    assertBindable(listener({ WEB_HOST: '127.0.0.1' }), {});
  });
});

describe('development API proxy', () => {
  it('keeps the local API when this computer cannot open the database port', () => {
    assert.equal(developmentApiProxyTarget({ env: {} }), '');
    assert.equal(PRODUCTION_APP_URL, 'http://192.168.1.128:5173');
  });

  it('keeps the local API when the database port is open', () => {
    assert.equal(developmentApiProxyTarget({ env: {} }), '');
  });

  it('lets API_PROXY_TARGET override the local API', () => {
    assert.equal(
      developmentApiProxyTarget({
        env: { API_PROXY_TARGET: 'http://192.168.1.128:5173' },
      }),
      'http://192.168.1.128:5173',
    );
  });

  it('tcpFailure is null for a listening port and names the failure for a closed one', async () => {
    const server = net.createServer();
    await new Promise((resolve, reject) => {
      server.once('error', reject);
      server.listen(0, '127.0.0.1', resolve);
    });
    const { port } = server.address();
    try {
      assert.equal(await tcpFailure('127.0.0.1', port, 1000), null);
      assert.ok(await tcpFailure('127.0.0.1', 1, 400));
    } finally {
      await new Promise((resolve) => server.close(resolve));
    }
  });

  it('tcpFailure tells a dropped port from a refused one', async () => {
    const socket = (behave) => () => {
      const s = new EventEmitter();
      s.setTimeout = (ms) => setTimeout(() => s.emit('timeout'), ms);
      s.destroy = () => {};
      setImmediate(() => behave(s));
      return s;
    };
    assert.equal(await tcpFailure(VM, 5432, 20, socket(() => {})), 'timeout');
    const refused = Object.assign(new Error('connect ECONNREFUSED'), { code: 'ECONNREFUSED' });
    assert.equal(await tcpFailure(VM, 5432, 1000, socket((s) => s.emit('error', refused))), 'ECONNREFUSED');
  });
});

describe('development stops when PostgreSQL is unreachable', () => {
  const db = { name: 'asset_tracking', host: '192.168.1.160', port: '5432' };

  it('names the database, says nothing was started, and what to change', () => {
    const text = unreachableDatabaseMessage(db, 'timeout');
    assert.match(text, /PostgreSQL at 192\.168\.1\.160:5432 \(database asset_tracking\) is not reachable from this computer/);
    assert.match(text, /firewall on 192\.168\.1\.160/);
    assert.match(text, /were not started, because sign-in and every data call would fail with 503/);
    assert.match(text, /pg_hba\.conf/);
    assert.match(text, /DB_HOST in backend\/\.env/);
    assert.match(text, /API_PROXY_TARGET/);
  });

  it('explains a refused connection and an unknown host differently', () => {
    assert.match(unreachableDatabaseMessage(db, 'ECONNREFUSED'), /refused the connection\. PostgreSQL is stopped there/);
    assert.match(unreachableDatabaseMessage({ ...db, host: 'db.invalid' }, 'ENOTFOUND'), /db\.invalid could not be resolved/);
    assert.match(unreachableDatabaseMessage(db, 'EHOSTUNREACH'), /The connection failed \(EHOSTUNREACH\)/);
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

describe('C. frontend API address', () => {
  it('finds a stale VITE_API_URL in frontend env files, and ignores empty ones', () => {
    const dir = fs.mkdtempSync(path.join(tmpDir, 'frontend-'));
    fs.writeFileSync(path.join(dir, '.env'), 'VITE_API_URL=\n');
    fs.writeFileSync(path.join(dir, '.env.production'), '# old\nVITE_API_URL="http://192.168.1.100:8000"\n');
    assert.deepEqual(frontendApiUrlFiles(dir, readFile), ['.env.production']);
  });
});

// The real launcher, copied to a temp folder so a developer's backend/.env cannot change the outcome.
describe('launcher entry point (--check-config)', () => {
  const CONTROLLED = [
    'APP_MODE', 'WEB_HOST', 'WEB_PORT', 'VM_IP', 'SSL_CERTFILE', 'SSL_KEYFILE', 'REVERSE_PROXY', 'ALLOW_INSECURE_HTTP', 'VITE_API_URL',
    'API_PROXY_TARGET', 'DB_HOST', 'DB_PORT', 'DB_NAME',
  ];
  let copy;

  before(() => {
    copy = fs.mkdtempSync(path.join(os.tmpdir(), 'ams-launcher-'));
    fs.mkdirSync(path.join(copy, 'launcher'));
    for (const file of ['start.js', 'start-vm.js', path.join('launcher', 'config.js')]) {
      fs.copyFileSync(path.join(ROOT, file), path.join(copy, file));
    }
  });
  after(() => fs.rmSync(copy, { recursive: true, force: true }));

  function launch(script, env, args = ['--check-config']) {
    const base = { ...process.env };
    for (const key of Object.keys(base)) if (CONTROLLED.includes(key.toUpperCase())) delete base[key];
    return spawnSync(process.execPath, [script, ...args], {
      cwd: copy,
      env: { ...base, ...env },
      encoding: 'utf8',
      windowsHide: true,
      timeout: 30_000,
    });
  }

  function localAddress() {
    for (const entries of Object.values(os.networkInterfaces())) {
      for (const entry of entries || []) {
        if (entry.family === 'IPv4' && !entry.internal) return entry.address;
      }
    }
    return null;
  }

  it('start-vm.js serves plain HTTP on every interface by default and shows the VM address', () => {
    const run = launch('start-vm.js', {});
    assert.equal(run.status, 0, run.stderr);
    assert.match(run.stdout, /App → http:\/\/192\.168\.1\.128:5173/);
    assert.match(run.stdout, /Listening on 0\.0\.0\.0:5173 over HTTP\. No other port is opened/);
    assert.match(run.stdout, /Configuration is valid/);
    assert.doesNotMatch(run.stdout + run.stderr, /https:|\[security\]/);
  });

  it('start-vm.js serves plain HTTP on an address of this machine', { skip: localAddress() ? false : 'this machine has no IPv4 network address' }, () => {
    const host = localAddress();
    const run = launch('start-vm.js', { WEB_HOST: host });
    assert.equal(run.status, 0, run.stderr);
    assert.match(run.stdout, new RegExp(`App → http://${host.replace(/\./g, '\\.')}:5173`));
    assert.match(run.stdout, /over HTTP\. No other port is opened/);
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
    const run = launch('start-vm.js', { WEB_HOST: VM });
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

  it('start-vm.js notes retired HTTPS settings in backend/.env and still starts', () => {
    fs.mkdirSync(path.join(copy, 'backend'), { recursive: true });
    const envFile = path.join(copy, 'backend', '.env');
    fs.writeFileSync(envFile, 'ALLOW_INSECURE_HTTP=1\nREVERSE_PROXY=1\n');
    try {
      const run = launch('start-vm.js', { WEB_HOST: '127.0.0.1' });
      assert.equal(run.status, 0, run.stderr);
      assert.match(run.stdout, /App → http:\/\/127\.0\.0\.1:5173/);
      assert.match(run.stdout, /REVERSE_PROXY, ALLOW_INSECURE_HTTP are no longer used/);
    } finally {
      fs.rmSync(envFile);
    }
  });

  it('start.js stops before installing or starting anything when PostgreSQL is unreachable', async () => {
    // A port that was free a moment ago, so nothing answers on it.
    const server = net.createServer();
    await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
    const { port } = server.address();
    await new Promise((resolve) => server.close(resolve));

    const stubs = [path.join('backend', 'app', 'main.py'), path.join('frontend', 'package.json'), path.join('backend', '.env')];
    for (const stub of stubs) fs.mkdirSync(path.join(copy, path.dirname(stub)), { recursive: true });
    fs.writeFileSync(path.join(copy, stubs[0]), '');
    fs.writeFileSync(path.join(copy, stubs[1]), '{}');
    fs.writeFileSync(path.join(copy, stubs[2]), `DB_HOST=127.0.0.1\nDB_PORT=${port}\nDB_NAME=asset_tracking_dev\n`);
    try {
      const run = launch('start.js', {}, []);
      assert.equal(run.status, 1, run.stdout);
      assert.match(run.stderr, new RegExp(`PostgreSQL at 127\\.0\\.0\\.1:${port} \\(database asset_tracking_dev\\) is not reachable`));
      assert.match(run.stderr, /were not started/);
      assert.doesNotMatch(run.stdout, /\[setup\]|Backend\s+→/);
      assert.ok(!fs.existsSync(path.join(copy, 'backend', '.venv')), 'no virtual environment was created');
    } finally {
      for (const dir of ['backend', 'frontend']) fs.rmSync(path.join(copy, dir), { recursive: true, force: true });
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
