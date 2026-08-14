import { useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import PageHeader from '../components/PageHeader';
import StatusBadge from '../components/StatusBadge';
import type { Employee } from '../types';

const emptyForm = {
  name: '',
  email: '',
  department: '',
  designation: '',
  location: '',
  joining_date: '',
  status: 'Active',
};

export default function Employees() {
  const [items, setItems] = useState<Employee[]>([]);
  const [q, setQ] = useState('');
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState(emptyForm);
  const [error, setError] = useState('');

  async function load() {
    const params = new URLSearchParams();
    if (q) params.set('q', q);
    setItems(await api<Employee[]>(`/api/employees?${params}`));
  }

  useEffect(() => {
    void load().catch((e) => setError(e.message));
  }, []);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError('');
    try {
      await api('/api/employees', {
        method: 'POST',
        body: JSON.stringify({
          ...form,
          joining_date: form.joining_date || null,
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
        title="Employees"
        subtitle="People who can hold assets"
        actions={
          <button type="button" className="btn primary" onClick={() => setShowForm((v) => !v)}>
            {showForm ? 'Cancel' : 'Add employee'}
          </button>
        }
      />
      {error ? <div className="alert error">{error}</div> : null}

      {showForm ? (
        <form className="panel form-grid" onSubmit={onSubmit}>
          {(['name', 'email', 'department', 'designation', 'location'] as const).map((field) => (
            <label key={field}>
              {field.replace('_', ' ')}
              <input
                required={field !== 'location' ? true : false}
                value={form[field]}
                onChange={(e) => setForm({ ...form, [field]: e.target.value })}
              />
            </label>
          ))}
          <label>
            Joining date
            <input
              type="date"
              value={form.joining_date}
              onChange={(e) => setForm({ ...form, joining_date: e.target.value })}
            />
          </label>
          <label>
            Status
            <select value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}>
              <option>Active</option>
              <option>Inactive</option>
            </select>
          </label>
          <div className="form-actions">
            <button className="btn primary" type="submit">
              Save
            </button>
          </div>
        </form>
      ) : null}

      <div className="toolbar">
        <input
          placeholder="Search name, code, email…"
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
              <th>Department</th>
              <th>Designation</th>
              <th>Location</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {items.length === 0 ? (
              <tr>
                <td colSpan={6} className="muted">
                  No employees found.
                </td>
              </tr>
            ) : (
              items.map((emp) => (
                <tr key={emp.id}>
                  <td>
                    <Link to={`/employees/${emp.id}`}>{emp.employee_code}</Link>
                  </td>
                  <td>{emp.name}</td>
                  <td>{emp.department}</td>
                  <td>{emp.designation}</td>
                  <td>{emp.location}</td>
                  <td>
                    <StatusBadge status={emp.status} />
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
