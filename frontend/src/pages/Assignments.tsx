import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import { assetSelectLabel, formatAssetTypeName } from '../format';
import PageHeader from '../components/PageHeader';
import SearchBar from '../components/SearchBar';
import { matchesSearch } from '../search';
import type { AssetListItem, Assignment, Employee } from '../types';

export default function Assignments() {
  const { canRead, canWrite } = useAuth();
  const canEdit = canWrite('assignments');
  const [params] = useSearchParams();
  const [items, setItems] = useState<Assignment[]>([]);
  const [assets, setAssets] = useState<AssetListItem[]>([]);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [error, setError] = useState('');
  const [q, setQ] = useState('');
  const [showForm, setShowForm] = useState(canEdit && Boolean(params.get('asset_id')));
  const [form, setForm] = useState({
    asset_id: params.get('asset_id') || '',
    employee_id: '',
    assigned_date: new Date().toISOString().slice(0, 10),
    condition: 'Refurbished',
    remarks: '',
  });

  async function load() {
    const [asns, available, emps] = await Promise.all([
      api<Assignment[]>('/api/assignments'),
      canRead('assets')
        ? api<AssetListItem[]>('/api/assets?status=AVAILABLE')
        : Promise.resolve([] as AssetListItem[]),
      canRead('employees')
        ? api<Employee[]>('/api/employees?status=Active')
        : Promise.resolve([] as Employee[]),
    ]);
    setItems(asns);
    setAssets(available);
    setEmployees(emps);
  }

  useEffect(() => {
    void load().catch((e) => setError(e.message));
  }, []);

  const visible = useMemo(
    () =>
      items.filter((a) =>
        matchesSearch(q, [
          a.assignment_code,
          a.asset_code,
          a.asset_type_name,
          a.brand,
          a.model,
          `${a.brand} ${a.model}`,
          a.employee_name,
          a.employee_code,
          a.assigned_date,
          a.returned_date,
          a.is_current ? 'Current' : '',
          a.assigned_by,
        ]),
      ),
    [items, q],
  );

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError('');
    try {
      await api('/api/assignments', {
        method: 'POST',
        body: JSON.stringify({
          asset_id: Number(form.asset_id),
          employee_id: Number(form.employee_id),
          assigned_date: form.assigned_date,
          condition: form.condition,
          remarks: form.remarks || null,
        }),
      });
      setShowForm(false);
      setForm({
        asset_id: '',
        employee_id: '',
        assigned_date: new Date().toISOString().slice(0, 10),
        condition: 'Refurbished',
        remarks: '',
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed');
    }
  }

  return (
    <div>
      <PageHeader
        title="Assignments"
        subtitle="Assign available assets to employees"
        actions={
          canEdit ? (
            <button type="button" className="btn primary" onClick={() => setShowForm((v) => !v)}>
              {showForm ? 'Cancel' : 'Assign asset'}
            </button>
          ) : undefined
        }
      />
      {error ? <div className="alert error">{error}</div> : null}

      {showForm && canEdit ? (
        <form className="panel form-grid" onSubmit={onSubmit}>
          <label>
            Available asset
            <select
              required
              value={form.asset_id}
              onChange={(e) => setForm({ ...form, asset_id: e.target.value })}
            >
              <option value="">Select…</option>
              {assets.map((a) => (
                <option key={a.id} value={a.id}>
                  {assetSelectLabel(a)}
                </option>
              ))}
            </select>
          </label>
          <label>
            Employee
            <select
              required
              value={form.employee_id}
              onChange={(e) => setForm({ ...form, employee_id: e.target.value })}
            >
              <option value="">Select…</option>
              {employees.map((e) => (
                <option key={e.id} value={e.id}>
                  {e.employee_code} — {e.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Assignment date
            <input
              type="date"
              required
              value={form.assigned_date}
              onChange={(e) => setForm({ ...form, assigned_date: e.target.value })}
            />
          </label>
          <label>
            Condition
            <select value={form.condition} onChange={(e) => setForm({ ...form, condition: e.target.value })}>
              <option>New</option>
              <option>Refurbished</option>
              <option>Fair</option>
            </select>
          </label>
          <label className="full">
            Remarks
            <input value={form.remarks} onChange={(e) => setForm({ ...form, remarks: e.target.value })} />
          </label>
          <div className="form-actions full">
            <button className="btn primary" type="submit">
              Assign
            </button>
          </div>
        </form>
      ) : null}

      <SearchBar
        value={q}
        onChange={setQ}
        placeholder="Search assignment, asset, employee, assigned, returned, by"
      />

      <section className="panel">
        <table>
          <thead>
            <tr>
              <th>Assignment</th>
              <th>Asset</th>
              <th>Employee</th>
              <th>Assigned</th>
              <th>Returned</th>
              <th>By</th>
            </tr>
          </thead>
          <tbody>
            {visible.length === 0 ? (
              <tr>
                <td colSpan={6} className="muted">
                  No assignments found.
                </td>
              </tr>
            ) : (
              visible.map((a) => (
                <tr key={a.id}>
                  <td>{a.assignment_code}</td>
                  <td>
                    <Link to={`/assets/${a.asset_id}`}>{a.asset_code}</Link>
                    <div className="muted">
                      {[formatAssetTypeName(a.asset_type_name), `${a.brand} ${a.model}`.trim()]
                        .filter(Boolean)
                        .join(' · ')}
                    </div>
                  </td>
                  <td>
                    {a.employee_name}
                    <div className="muted">{a.employee_code}</div>
                  </td>
                  <td>{a.assigned_date}</td>
                  <td>{a.returned_date || (a.is_current ? 'Current' : '—')}</td>
                  <td>{a.assigned_by || '—'}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </section>
    </div>
  );
}
