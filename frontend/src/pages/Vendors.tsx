import { useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import PageHeader from '../components/PageHeader';
import StatusBadge from '../components/StatusBadge';
import type { Vendor } from '../types';

const emptyForm = {
  name: '',
  contact_person: '',
  email: '',
  phone: '',
  address: '',
  gst_number: '',
  status: 'Active',
};

export default function Vendors() {
  const [items, setItems] = useState<Vendor[]>([]);
  const [q, setQ] = useState('');
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState(emptyForm);
  const [error, setError] = useState('');

  async function load() {
    const params = new URLSearchParams();
    if (q) params.set('q', q);
    setItems(await api<Vendor[]>(`/api/vendors?${params}`));
  }

  useEffect(() => {
    void load().catch((e) => setError(e.message));
  }, []);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError('');
    try {
      await api('/api/vendors', {
        method: 'POST',
        body: JSON.stringify({
          ...form,
          email: form.email || null,
        }),
      });
      setForm(emptyForm);
      setShowForm(false);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed');
    }
  }

  return (
    <div>
      <PageHeader
        title="Vendors"
        subtitle="Where assets came from"
        actions={
          <button type="button" className="btn primary" onClick={() => setShowForm((v) => !v)}>
            {showForm ? 'Cancel' : 'Add vendor'}
          </button>
        }
      />
      {error ? <div className="alert error">{error}</div> : null}

      {showForm ? (
        <form className="panel form-grid" onSubmit={onSubmit}>
          {(
            [
              ['name', 'Name'],
              ['contact_person', 'Contact person'],
              ['email', 'Email'],
              ['phone', 'Phone'],
              ['address', 'Address'],
              ['gst_number', 'GST number'],
            ] as const
          ).map(([field, label]) => (
            <label key={field}>
              {label}
              <input
                required={field === 'name'}
                value={form[field]}
                onChange={(e) => setForm({ ...form, [field]: e.target.value })}
              />
            </label>
          ))}
          <div className="form-actions">
            <button className="btn primary" type="submit">
              Save
            </button>
          </div>
        </form>
      ) : null}

      <div className="toolbar">
        <input
          placeholder="Search vendors…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && void load()}
        />
        <button type="button" className="btn" onClick={() => void load()}>
          Search
        </button>
      </div>

      <section className="panel">
        <table>
          <thead>
            <tr>
              <th>Code</th>
              <th>Name</th>
              <th>Contact</th>
              <th>Phone</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {items.length === 0 ? (
              <tr>
                <td colSpan={5} className="muted">
                  No vendors found.
                </td>
              </tr>
            ) : (
              items.map((v) => (
                <tr key={v.id}>
                  <td>
                    <Link to={`/vendors/${v.id}`}>{v.vendor_code}</Link>
                  </td>
                  <td>{v.name}</td>
                  <td>{v.contact_person || '—'}</td>
                  <td>{v.phone || '—'}</td>
                  <td>
                    <StatusBadge status={v.status} />
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </section>
    </div>
  );
}
