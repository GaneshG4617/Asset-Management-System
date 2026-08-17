import { useState, type FormEvent } from 'react';
import { api } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import AccountsPanel from '../components/settings/AccountsPanel';
import PageHeader from '../components/PageHeader';

export default function Settings() {
  const { user, isAdmin } = useAuth();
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
    <div className="settings-page">
      <PageHeader title="Settings" subtitle="Account preferences" />
      <section className="panel narrow">
        <h2>Signed in as</h2>
        <p>
          <strong>{user?.full_name}</strong>
          <br />
          {user?.email} · {user?.role}
        </p>
      </section>
      <form className="panel narrow form-grid" onSubmit={onSubmit}>
        <h2 className="full">Change password</h2>
        {message ? <div className="alert success full">{message}</div> : null}
        {error ? <div className="alert error full">{error}</div> : null}
        <label className="full">
          Current password
          <input name="current_password" type="password" required />
        </label>
        <label className="full">
          New password
          <input name="new_password" type="password" minLength={6} required />
        </label>
        <div className="form-actions full">
          <button className="btn primary" type="submit">
            Update password
          </button>
        </div>
      </form>
      {isAdmin ? <AccountsPanel /> : null}
    </div>
  );
}
