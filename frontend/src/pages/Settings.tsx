import { useState, type FormEvent } from 'react';
import { api } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import AccountsPanel from '../components/settings/AccountsPanel';
import { IconEye, IconEyeOff } from '../components/icons';
import PageHeader from '../components/PageHeader';
import StatusBadge from '../components/StatusBadge';

type Tab = 'profile' | 'users';

export default function Settings() {
  const { user, isAdmin } = useAuth();
  const [tab, setTab] = useState<Tab>('profile');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [showCurrent, setShowCurrent] = useState(false);
  const [showNew, setShowNew] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setMessage('');
    setError('');
    const fd = new FormData(e.currentTarget);
    const currentPassword = String(fd.get('current_password') || '');
    const newPassword = String(fd.get('new_password') || '');
    if (newPassword === currentPassword) {
      setError('New password must be different from the current password.');
      return;
    }
    try {
      await api('/api/auth/change-password', {
        method: 'POST',
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
        }),
      });
      setMessage('Password updated successfully.');
      setShowCurrent(false);
      setShowNew(false);
      e.currentTarget.reset();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed');
    }
  }

  return (
    <div>
      <PageHeader
        title="Settings"
        subtitle={isAdmin ? 'Your account and workspace users' : 'Your account'}
      />

      {isAdmin ? (
        <div className="settings-tabs" role="tablist" aria-label="Settings sections">
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'profile'}
            className={tab === 'profile' ? 'active' : ''}
            onClick={() => setTab('profile')}
          >
            Profile
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'users'}
            className={tab === 'users' ? 'active' : ''}
            onClick={() => setTab('users')}
          >
            Users
          </button>
        </div>
      ) : null}

      {tab === 'profile' || !isAdmin ? (
        <div className="two-col">
          <section className="panel">
            <h2>Account</h2>
            <dl className="detail-list">
              <div>
                <dt>Name</dt>
                <dd>{user?.full_name}</dd>
              </div>
              <div>
                <dt>Email</dt>
                <dd>{user?.email}</dd>
              </div>
              <div>
                <dt>Role</dt>
                <dd>
                  <StatusBadge status={user?.role === 'Admin' ? 'Admin' : 'User'} />
                </dd>
              </div>
            </dl>
          </section>

          <form className="panel form-grid" onSubmit={onSubmit}>
            <h2 className="full">Password</h2>
            {message ? <div className="alert success full">{message}</div> : null}
            {error ? <div className="alert error full">{error}</div> : null}
            <label>
              Current password
              <span className="password-field">
                <input
                  name="current_password"
                  type={showCurrent ? 'text' : 'password'}
                  autoComplete="current-password"
                  required
                />
                <button
                  type="button"
                  className="password-toggle"
                  onClick={() => setShowCurrent((v) => !v)}
                  aria-label={showCurrent ? 'Hide current password' : 'Show current password'}
                >
                  {showCurrent ? <IconEyeOff /> : <IconEye />}
                </button>
              </span>
            </label>
            <label>
              New password
              <span className="password-field">
                <input
                  name="new_password"
                  type={showNew ? 'text' : 'password'}
                  minLength={6}
                  autoComplete="new-password"
                  required
                />
                <button
                  type="button"
                  className="password-toggle"
                  onClick={() => setShowNew((v) => !v)}
                  aria-label={showNew ? 'Hide new password' : 'Show new password'}
                >
                  {showNew ? <IconEyeOff /> : <IconEye />}
                </button>
              </span>
            </label>
            <div className="form-actions">
              <button className="btn primary" type="submit">
                Update password
              </button>
            </div>
          </form>
        </div>
      ) : (
        <AccountsPanel />
      )}
    </div>
  );
}
