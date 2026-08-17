import { useEffect, useState, type FormEvent } from 'react';
import { api } from '../../api/client';
import { ACCESS_OPTIONS, MODULES } from '../../auth/access';
import { IconEye, IconEyeOff } from '../icons';
import type { AccessLevel, ModuleKey, User } from '../../types';

type AccessMap = Record<ModuleKey, AccessLevel | 'none'>;

function emptyAccess(): AccessMap {
  return MODULES.reduce((acc, mod) => {
    acc[mod.key] = 'none';
    return acc;
  }, {} as AccessMap);
}

function fromUser(user: User): AccessMap {
  const next = emptyAccess();
  for (const mod of MODULES) {
    const level = user.permissions?.[mod.key];
    next[mod.key] = level === 'both' ? 'write' : (level ?? 'none');
  }
  return next;
}

function compact(access: AccessMap): Partial<Record<ModuleKey, AccessLevel>> {
  const out: Partial<Record<ModuleKey, AccessLevel>> = {};
  for (const mod of MODULES) {
    const level = access[mod.key];
    if (level !== 'none') out[mod.key] = level;
  }
  return out;
}

function summarize(user: User): string {
  if (user.role === 'Admin') return 'Full access';
  const parts = MODULES.filter((mod) => {
    const level = user.permissions?.[mod.key];
    return level && level !== 'none';
  }).map((mod) => `${mod.label}: ${user.permissions?.[mod.key]}`);
  return parts.length ? parts.join(' · ') : 'No module access';
}

function AccessGrid({
  value,
  onChange,
  disabled,
}: {
  value: AccessMap;
  onChange: (next: AccessMap) => void;
  disabled?: boolean;
}) {
  return (
    <div className="access-grid full">
      {MODULES.map((mod) => (
        <label key={mod.key}>
          {mod.label}
          <select
            value={value[mod.key]}
            disabled={disabled}
            onChange={(e) =>
              onChange({ ...value, [mod.key]: e.target.value as AccessLevel | 'none' })
            }
          >
            {ACCESS_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </label>
      ))}
    </div>
  );
}

export default function AccountsPanel() {
  const [accounts, setAccounts] = useState<User[]>([]);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [access, setAccess] = useState<AccessMap>(emptyAccess);
  const [savingId, setSavingId] = useState<number | null>(null);
  const [edits, setEdits] = useState<Record<number, AccessMap>>({});

  async function load() {
    const rows = await api<User[]>('/api/users');
    setAccounts(rows);
    setEdits(Object.fromEntries(rows.map((row) => [row.id, fromUser(row)])));
  }

  useEffect(() => {
    void load().catch((err) => setError(err instanceof Error ? err.message : 'Failed to load accounts'));
  }, []);

  async function onCreate(e: FormEvent) {
    e.preventDefault();
    setError('');
    setMessage('');
    try {
      await api('/api/users', {
        method: 'POST',
        body: JSON.stringify({
          full_name: name.trim(),
          email: email.trim(),
          password,
          permissions: compact(access),
        }),
      });
      setName('');
      setEmail('');
      setPassword('');
      setAccess(emptyAccess());
      setMessage('Account created.');
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not create account');
    }
  }

  async function onSave(user: User) {
    setError('');
    setMessage('');
    setSavingId(user.id);
    try {
      await api(`/api/users/${user.id}`, {
        method: 'PUT',
        body: JSON.stringify({
          is_active: user.is_active,
          permissions: user.role === 'Admin' ? undefined : compact(edits[user.id] ?? fromUser(user)),
        }),
      });
      setMessage('Account updated.');
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not update account');
    } finally {
      setSavingId(null);
    }
  }

  async function onToggleActive(user: User) {
    setError('');
    setMessage('');
    try {
      const updated = await api<User>(`/api/users/${user.id}`, {
        method: 'PUT',
        body: JSON.stringify({ is_active: !user.is_active }),
      });
      setAccounts((rows) => rows.map((row) => (row.id === updated.id ? updated : row)));
      setMessage(updated.is_active ? 'Account activated.' : 'Account deactivated.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not update account');
    }
  }

  return (
    <>
      <form className="panel form-grid accounts-panel" onSubmit={onCreate} autoComplete="off">
        <h2 className="full">Create account</h2>
        <p className="muted full">
          New accounts can sign in. Choose Read or Write per module. Write also allows Read.
        </p>
        {message ? <div className="alert success full">{message}</div> : null}
        {error ? <div className="alert error full">{error}</div> : null}
        <label>
          Full name
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            autoComplete="off"
            name="created_user_name"
            required
          />
        </label>
        <label>
          Email
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            autoComplete="off"
            name="created_user_email"
            required
          />
        </label>
        <label>
          Password
          <span className="password-field">
            <input
              type={showPassword ? 'text' : 'password'}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="new-password"
              name="created_user_password"
              minLength={6}
              required
            />
            <button
              type="button"
              className="password-toggle"
              onClick={() => setShowPassword((v) => !v)}
              aria-label={showPassword ? 'Hide password' : 'Show password'}
            >
              {showPassword ? <IconEyeOff /> : <IconEye />}
            </button>
          </span>
        </label>
        <AccessGrid value={access} onChange={setAccess} />
        <div className="form-actions full">
          <button className="btn primary" type="submit">
            Create account
          </button>
        </div>
      </form>

      <section className="panel accounts-panel">
        <h2>Accounts</h2>
        {accounts.length === 0 ? (
          <p className="muted">No accounts yet.</p>
        ) : (
          <div className="accounts-list">
            {accounts.map((account) => (
              <article key={account.id} className="account-card">
                <header>
                  <div>
                    <strong>{account.full_name}</strong>
                    <p>
                      {account.email} · {account.role}
                      {account.is_active ? '' : ' · Inactive'}
                    </p>
                    <p className="muted">{summarize(account)}</p>
                  </div>
                  <button type="button" className="btn" onClick={() => void onToggleActive(account)}>
                    {account.is_active ? 'Deactivate' : 'Activate'}
                  </button>
                </header>
                {account.role === 'Admin' ? (
                  <p className="muted">Admins always have full access.</p>
                ) : (
                  <>
                    <AccessGrid
                      value={edits[account.id] ?? fromUser(account)}
                      onChange={(next) => setEdits((prev) => ({ ...prev, [account.id]: next }))}
                    />
                    <div className="form-actions">
                      <button
                        type="button"
                        className="btn primary"
                        disabled={savingId === account.id}
                        onClick={() => void onSave(account)}
                      >
                        Save access
                      </button>
                    </div>
                  </>
                )}
              </article>
            ))}
          </div>
        )}
      </section>
    </>
  );
}
