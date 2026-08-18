import { useState, type FormEvent } from 'react';
import { api } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import AccountsPanel from '../components/settings/AccountsPanel';
import PageHeader from '../components/PageHeader';
import StatusBadge from '../components/StatusBadge';

type Tab = 'profile' | 'users';

export default function Settings() {
  const { user, isAdmin } = useAuth();
  const [tab, setTab] = useState<Tab>('profile');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setMessage('');
    setError('');
    const fd = new FormData(e.currentTarget);
    try {
      await api('/api/auth/change-password', {
        method: 'POST',
        body: JSON.stringify({
          current_password: fd.get('current_password'),
          new_password: fd.get('new_password'),
        }),
      });
      setMessage('Password updated successfully.');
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
              <input name="current_password" type="password" autoComplete="current-password" required />
            </label>
            <label>
              New password
              <input name="new_password" type="password" minLength={6} autoComplete="new-password" required />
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
