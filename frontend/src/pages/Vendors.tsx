import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import { IconEdit, IconTrash } from '../components/icons';
import PageHeader from '../components/PageHeader';
import SearchBar from '../components/SearchBar';
import StatusBadge from '../components/StatusBadge';
import TableRowLink from '../components/TableRowLink';
import { matchesSearch } from '../search';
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

function toForm(vendor: Vendor) {
  return {
    name: vendor.name,
    contact_person: vendor.contact_person || '',
    email: vendor.email || '',
    phone: vendor.phone || '',
    address: vendor.address || '',
    gst_number: vendor.gst_number || '',
    status: vendor.status,
  };
}

export default function Vendors() {
  const { canWrite } = useAuth();
  const canEdit = canWrite('vendors');
  const [items, setItems] = useState<Vendor[]>([]);
  const [q, setQ] = useState('');
  const [showForm, setShowForm] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [form, setForm] = useState(emptyForm);
  const [error, setError] = useState('');

  async function load() {
    setItems(await api<Vendor[]>('/api/vendors'));
  }

  useEffect(() => {
    void load().catch((e) => setError(e.message));
  }, []);

  const visible = useMemo(
    () =>
      items.filter((vendor) =>
        matchesSearch(q, [
          vendor.vendor_code,
          vendor.name,
          vendor.contact_person,
          vendor.phone,
          vendor.status,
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

  function startEdit(vendor: Vendor) {
    setError('');
    setEditingId(vendor.id);
    setForm(toForm(vendor));
    setShowForm(true);
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError('');
    const payload = {
      ...form,
      email: form.email || null,
    };
    try {
      if (editingId) {
        await api(`/api/vendors/${editingId}`, {
          method: 'PUT',
          body: JSON.stringify(payload),
        });
      } else {
        await api('/api/vendors', {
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

  async function onDelete(vendor: Vendor) {
    const ok = window.confirm(
      `Remove ${vendor.name} (${vendor.vendor_code}) from the vendor list?`,
    );
    if (!ok) return;
    setError('');
    try {
      await api(`/api/vendors/${vendor.id}`, { method: 'DELETE' });
      if (editingId === vendor.id) closeForm();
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
          canEdit ? (
            <button type="button" className="btn primary" onClick={startCreate}>
              {showForm && editingId === null ? 'Cancel' : 'Add vendor'}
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
            aria-labelledby="vendor-form-title"
            onClick={(e) => e.stopPropagation()}
          >
            <h3 id="vendor-form-title">{editingId ? 'Edit vendor' : 'Add vendor'}</h3>
            {error ? <div className="alert error">{error}</div> : null}
            <form className="form-grid" onSubmit={onSubmit}>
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
        placeholder="Search code, name, contact, phone, status"
      />

      <section className="panel">
        <div className="table-scroll">
        <table className="vendors-table">
          <thead>
            <tr>
              <th>Code</th>
              <th>Name</th>
              <th>Contact</th>
              <th>Phone</th>
              <th>Status</th>
              {canEdit ? <th className="col-actions">Actions</th> : null}
            </tr>
          </thead>
          <tbody>
            {visible.length === 0 ? (
              <tr>
                <td colSpan={canEdit ? 6 : 5} className="muted">
                  No vendors found.
                </td>
              </tr>
            ) : (
              visible.map((vendor) => (
                <TableRowLink key={vendor.id} to={`/vendors/${vendor.id}`}>
                  <td>
                    <Link to={`/vendors/${vendor.id}`}>{vendor.vendor_code}</Link>
                  </td>
                  <td>{vendor.name}</td>
                  <td>{vendor.contact_person || '—'}</td>
                  <td>{vendor.phone || '—'}</td>
                  <td>
                    <StatusBadge status={vendor.status} />
                  </td>
                  {canEdit ? (
                    <td className="col-actions">
                      <div className="table-actions">
                        <button
                          type="button"
                          className="icon-btn edit"
                          title="Edit"
                          aria-label={`Edit ${vendor.name}`}
                          onClick={() => startEdit(vendor)}
                        >
                          <IconEdit />
                        </button>
                        <button
                          type="button"
                          className="icon-btn delete"
                          title="Delete"
                          aria-label={`Delete ${vendor.name}`}
                          onClick={() => void onDelete(vendor)}
                        >
                          <IconTrash />
                        </button>
                      </div>
                    </td>
                  ) : null}
                </TableRowLink>
              ))
            )}
          </tbody>
        </table>
        </div>
      </section>
    </div>
  );
}
