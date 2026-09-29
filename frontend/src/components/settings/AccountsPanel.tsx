import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { api } from '../../api/client';
import { useAuth } from '../../auth/AuthContext';
import { ACCESS_OPTIONS, MODULES } from '../../auth/access';
import SearchBar from '../SearchBar';
import { IconEdit, IconEye, IconEyeOff, IconTrash } from '../icons';
import StatusBadge from '../StatusBadge';
import { matchesSearch } from '../../search';
import { useSilentRefresh } from '../../refresh/useSilentRefresh';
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
    const level = String(user.permissions?.[mod.key] ?? '');
    if (level === 'write' || level === 'both') next[mod.key] = 'write';
    else if (level === 'read') next[mod.key] = 'read';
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

function accessLabel(user: User) {
  if (user.role === 'Admin') return 'All modules';
  let read = 0;
  let write = 0;
  for (const mod of MODULES) {
    const level = String(user.permissions?.[mod.key] ?? '');
    if (level === 'write' || level === 'both') write += 1;
    else if (level === 'read') read += 1;
  }
  if (!read && !write) return 'None';
  const parts: string[] = [];
  if (write) parts.push(`${write} write`);
  if (read) parts.push(`${read} read`);
  return parts.join(', ');
}

function AccessFields({
  value,
  onChange,
}: {
  value: AccessMap;
  onChange: (next: AccessMap) => void;
}) {
  return (
    <div className="full">
      <table className="settings-access-table">
        <thead>
          <tr>
            <th>Module</th>
            <th>Access</th>
          </tr>
        </thead>
        <tbody>
          {MODULES.map((mod) => (
            <tr key={mod.key}>
              <td>{mod.label}</td>
              <td>
                <select
                  className="settings-access-select"
                  value={value[mod.key]}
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
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted">Write includes Read. None hides the module from that user.</p>
    </div>
  );
}

export default function AccountsPanel() {
  const { refresh } = useAuth();
  const [accounts, setAccounts] = useState<User[]>([]);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState<User | null>(null);
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [isActive, setIsActive] = useState(true);
  const [role, setRole] = useState<'Admin' | 'User'>('User');
  const [access, setAccess] = useState<AccessMap>(emptyAccess);
  const [saving, setSaving] = useState(false);
  const [q, setQ] = useState('');

  async function load() {
    const rows = await api<User[]>('/api/users');
    setAccounts(rows);
    setError('');
  }

  useEffect(() => {
    void load().catch((err) => setError(err instanceof Error ? err.message : 'Failed to load accounts'));
  }, []);

  useSilentRefresh(() => load().catch(() => undefined));

  const visible = useMemo(
    () =>
      accounts.filter((account) =>
        matchesSearch(q, [
          account.full_name,
          account.email,
          account.role,
          account.is_active ? 'Active' : 'Inactive',
          accessLabel(account),
        ]),
      ),
    [accounts, q],
  );

  const currentAdmin = useMemo(
    () => accounts.find((account) => account.role === 'Admin' && account.is_active) ?? null,
    [accounts],
  );

  const transferringAdmin =
    role === 'Admin' && (!editing || editing.id !== currentAdmin?.id || !editing.is_active);

  function closeForm() {
    setShowForm(false);
    setEditing(null);
    setName('');
    setEmail('');
    setPassword('');
    setShowPassword(false);
    setIsActive(true);
    setRole('User');
    setAccess(emptyAccess());
  }

  function startCreate() {
    if (showForm && !editing) {
      closeForm();
      return;
    }
    setError('');
    setMessage('');
    setEditing(null);
    setName('');
    setEmail('');
    setPassword('');
    setIsActive(true);
    setRole('User');
    setAccess(emptyAccess());
    setShowForm(true);
  }

  function startEdit(user: User) {
    setError('');
    setMessage('');
    setEditing(user);
    setName(user.full_name);
    setEmail(user.email);
    setPassword('');
    setIsActive(user.is_active);
    setRole(user.role === 'Admin' ? 'Admin' : 'User');
    setAccess(fromUser(user));
    setShowForm(true);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError('');
    setMessage('');
    const makingAdmin = role === 'Admin' && (!editing || editing.role !== 'Admin' || !editing.is_active);
    if (makingAdmin) {
      const who = currentAdmin && currentAdmin.id !== editing?.id ? currentAdmin.full_name : 'The current Admin';
      const ok = window.confirm(
        `Warning: only one Admin is allowed.\n\n${who} will become a User with access to all modules. After that, you can delete that account.\n\nContinue?`,
      );
      if (!ok) return;
    }
    setSaving(true);
    try {
      if (editing) {
        await api(`/api/users/${editing.id}`, {
          method: 'PUT',
          body: JSON.stringify({
            is_active: isActive,
            role,
            permissions: role === 'Admin' ? undefined : compact(access),
          }),
        });
        setMessage(makingAdmin ? 'Admin role transferred.' : 'Account updated.');
      } else {
        await api('/api/users', {
          method: 'POST',
          body: JSON.stringify({
            full_name: name.trim(),
            email: email.trim(),
            password,
            role,
            permissions: role === 'Admin' ? {} : compact(access),
          }),
        });
        setMessage(makingAdmin ? 'Admin role transferred.' : 'Account created.');
      }
      closeForm();
      await load();
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save account');
    } finally {
      setSaving(false);
    }
  }

  async function onDelete(account: User) {
    if (account.role === 'Admin' && account.is_active) {
      setError('Promote another user to Admin first, then you can delete this account.');
      return;
    }
    if (!window.confirm(`Delete ${account.full_name}? This cannot be undone.`)) return;
    setError('');
    setMessage('');
    try {
      await api(`/api/users/${account.id}`, { method: 'DELETE' });
      if (editing?.id === account.id) closeForm();
      setMessage('Account deleted.');
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not delete account');
    }
  }

  return (
    <>
      {message ? <div className="alert success">{message}</div> : null}
      {error ? <div className="alert error">{error}</div> : null}

      <div className="panel-toolbar">
        <h2>Users</h2>
        <button type="button" className="btn primary" onClick={startCreate}>
          {showForm && !editing ? 'Cancel' : 'Add account'}
        </button>
      </div>

      {showForm ? (
        <form className="panel form-grid" onSubmit={onSubmit} autoComplete="off">
          <h2 className="full">{editing ? `Edit ${editing.full_name}` : 'Add account'}</h2>
          {editing ? (
            <>
              <label>
                Name
                <input value={name} disabled />
              </label>
              <label>
                Email
                <input value={email} disabled />
              </label>
              <label>
                Status
                <select value={isActive ? 'Active' : 'Inactive'} onChange={(e) => setIsActive(e.target.value === 'Active')}>
                  <option>Active</option>
                  <option>Inactive</option>
                </select>
              </label>
              <label>
                Role
                <select value={role} onChange={(e) => setRole(e.target.value === 'Admin' ? 'Admin' : 'User')}>
                  <option value="User">User</option>
                  <option value="Admin">Admin</option>
                </select>
              </label>
              {transferringAdmin ? (
                <div className="alert warning full" role="alert">
                  Warning: {currentAdmin?.full_name || 'The current Admin'} will lose Admin access and become a User.
                  After saving, that account can be deleted. There can only be one Admin.
                </div>
              ) : role === 'Admin' ? (
                <p className="muted full">This account is the current Admin and has access to every module.</p>
              ) : (
                <AccessFields value={access} onChange={setAccess} />
              )}
            </>
          ) : (
            <>
              <div className="alert warning full admin-rule-note" role="status">
                <strong>Only one Admin is allowed.</strong>
                {currentAdmin ? (
                  <>
                    {' '}
                    Current Admin: {currentAdmin.full_name}. If you make this new account Admin,{' '}
                    {currentAdmin.full_name} becomes a User with access to all modules and can then be deleted. The
                    Admin account cannot be deleted until the role is transferred.
                  </>
                ) : (
                  <>
                    {' '}
                    Making this account Admin transfers the role from the current Admin, who then becomes a User and
                    can be deleted.
                  </>
                )}
              </div>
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
              <label>
                Role
                <select value={role} onChange={(e) => setRole(e.target.value === 'Admin' ? 'Admin' : 'User')}>
                  <option value="User">User</option>
                  <option value="Admin">Admin</option>
                </select>
              </label>
              {role === 'Admin' ? null : <AccessFields value={access} onChange={setAccess} />}
            </>
          )}
          <div className="form-actions">
            <button className="btn primary" type="submit" disabled={saving}>
              {editing ? 'Save' : 'Create account'}
            </button>
            <button className="btn" type="button" onClick={closeForm}>
              Cancel
            </button>
          </div>
        </form>
      ) : null}

      <SearchBar
        value={q}
        onChange={setQ}
        placeholder="Search name, email, role, status, access"
      />

      <section className="panel">
        <div className="table-scroll">
        <table className="accounts-table">
          <thead>
            <tr>
              <th>Name</th>
              <th>Email</th>
              <th>Role</th>
              <th>Status</th>
              <th>Access</th>
              <th className="col-actions">Actions</th>
            </tr>
          </thead>
          <tbody>
            {visible.length === 0 ? (
              <tr>
                <td colSpan={6} className="muted">
                  No accounts found.
                </td>
              </tr>
            ) : (
              visible.map((account) => (
                <tr key={account.id}>
                  <td>{account.full_name}</td>
                  <td>{account.email}</td>
                  <td>
                    <StatusBadge status={account.role} />
                  </td>
                  <td>
                    <StatusBadge status={account.is_active ? 'Active' : 'Inactive'} />
                  </td>
                  <td>{accessLabel(account)}</td>
                  <td className="col-actions">
                    <div className="table-actions">
                      <button
                        type="button"
                        className="icon-btn edit"
                        title="Edit"
                        aria-label={`Edit ${account.full_name}`}
                        onClick={() => startEdit(account)}
                      >
                        <IconEdit />
                      </button>
                      <button
                        type="button"
                        className="icon-btn delete"
                        title={
                          account.role === 'Admin' && account.is_active
                            ? 'The current Admin cannot be deleted. Make another user Admin first.'
                            : 'Delete'
                        }
                        aria-label={`Delete ${account.full_name}`}
                        disabled={account.role === 'Admin' && account.is_active}
                        onClick={() => void onDelete(account)}
                      >
                        <IconTrash />
                      </button>
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
        </div>
      </section>
    </>
  );
}
