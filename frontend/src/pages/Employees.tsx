import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import { IconEdit, IconTrash } from '../components/icons';
import PageHeader from '../components/PageHeader';
import SearchBar from '../components/SearchBar';
import StatusBadge from '../components/StatusBadge';
import { matchesSearch } from '../search';
import type { Employee } from '../types';

const emptyForm = {
  employee_code: '',
  name: '',
  email: '',
  department: '',
  designation: '',
  location: '',
  joining_date: '',
  status: 'Active',
};

function toForm(emp: Employee) {
  return {
    employee_code: emp.employee_code,
    name: emp.name,
    email: emp.email,
    department: emp.department,
    designation: emp.designation,
    location: emp.location,
    joining_date: emp.joining_date ? emp.joining_date.slice(0, 10) : '',
    status: emp.status,
  };
}

export default function Employees() {
  const { canWrite } = useAuth();
  const canEdit = canWrite('employees');
  const [items, setItems] = useState<Employee[]>([]);
  const [q, setQ] = useState('');
  const [showForm, setShowForm] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [form, setForm] = useState(emptyForm);
  const [error, setError] = useState('');

  async function load() {
    setItems(await api<Employee[]>('/api/employees'));
  }

  useEffect(() => {
    void load().catch((e) => setError(e.message));
  }, []);

  const visible = useMemo(
    () =>
      items.filter((emp) =>
        matchesSearch(q, [
          emp.employee_code,
          emp.name,
          emp.department,
          emp.designation,
          emp.location,
          emp.status,
        ]),
      ),
    [items, q],
  );

  function closeForm() {
    setShowForm(false);
    setEditingId(null);
    setForm(emptyForm);
  }

  function startCreate() {
    if (showForm && editingId === null) {
      closeForm();
      return;
    }
    setError('');
    setEditingId(null);
    setForm(emptyForm);
    setShowForm(true);
  }

  function startEdit(emp: Employee) {
    setError('');
    setEditingId(emp.id);
    setForm(toForm(emp));
    setShowForm(true);
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError('');
    const payload = {
      ...form,
      joining_date: form.joining_date || null,
    };
    try {
      if (editingId) {
        await api(`/api/employees/${editingId}`, {
          method: 'PUT',
          body: JSON.stringify(payload),
        });
      } else {
        await api('/api/employees', {
          method: 'POST',
          body: JSON.stringify(payload),
        });
      }
      closeForm();
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed');
    }
  }

  async function onDelete(emp: Employee) {
    const ok = window.confirm(
      `Remove ${emp.name} (${emp.employee_code}) from the employee list? Use this when they leave the company.`,
    );
    if (!ok) return;
    setError('');
    try {
      await api(`/api/employees/${emp.id}`, { method: 'DELETE' });
      if (editingId === emp.id) closeForm();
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
          canEdit ? (
            <button type="button" className="btn primary" onClick={startCreate}>
              {showForm && editingId === null ? 'Cancel' : 'Add employee'}
            </button>
          ) : undefined
        }
      />
      {error && !showForm ? <div className="alert error">{error}</div> : null}

      {showForm ? (
        <div className="modal-backdrop" onClick={closeForm}>
          <div
            className="modal form-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="employee-form-title"
            onClick={(e) => e.stopPropagation()}
          >
            <h3 id="employee-form-title">{editingId ? 'Edit employee' : 'Add employee'}</h3>
            {error ? <div className="alert error">{error}</div> : null}
            <form className="form-grid" onSubmit={onSubmit}>
              <label>
                Employee code
                <input
                  required
                  value={form.employee_code}
                  onChange={(e) => setForm({ ...form, employee_code: e.target.value })}
                  placeholder="e.g. EMP00125"
                />
              </label>
              {(['name', 'email', 'department', 'designation', 'location'] as const).map((field) => (
                <label key={field}>
                  {field.replace('_', ' ')}
                  <input
                    required={field !== 'location'}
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
              <div className="form-actions full">
                <button className="btn primary" type="submit">
                  {editingId ? 'Update' : 'Save'}
                </button>
                <button className="btn" type="button" onClick={closeForm}>
                  Cancel
                </button>
              </div>
            </form>
          </div>
        </div>
      ) : null}

      <SearchBar
        value={q}
        onChange={setQ}
        placeholder="Search code, name, department, designation, location, status"
      />

      <section className="panel">
        <table className="table-align-center">
          <thead>
            <tr>
              <th>Code</th>
              <th>Name</th>
              <th>Department</th>
              <th>Designation</th>
              <th>Location</th>
              <th>Status</th>
              {canEdit ? <th className="col-actions">Actions</th> : null}
            </tr>
          </thead>
          <tbody>
            {visible.length === 0 ? (
              <tr>
                <td colSpan={canEdit ? 7 : 6} className="muted">
                  No employees found.
                </td>
              </tr>
            ) : (
              visible.map((emp) => (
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
                  {canEdit ? (
                    <td className="col-actions">
                      <div className="table-actions">
                        <button
                          type="button"
                          className="icon-btn edit"
                          title="Edit"
                          aria-label={`Edit ${emp.name}`}
                          onClick={() => startEdit(emp)}
                        >
                          <IconEdit />
                        </button>
                        <button
                          type="button"
                          className="icon-btn delete"
                          title="Delete"
                          aria-label={`Delete ${emp.name}`}
                          onClick={() => void onDelete(emp)}
                        >
                          <IconTrash />
                        </button>
                      </div>
                    </td>
                  ) : null}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </section>
    </div>
  );
}
