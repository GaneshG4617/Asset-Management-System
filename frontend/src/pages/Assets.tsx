import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import PageHeader from '../components/PageHeader';
import StatusBadge from '../components/StatusBadge';
import type { AssetListItem, AssetType, Vendor } from '../types';

export default function Assets() {
  const [items, setItems] = useState<AssetListItem[]>([]);
  const [types, setTypes] = useState<AssetType[]>([]);
  const [vendors, setVendors] = useState<Vendor[]>([]);
  const [q, setQ] = useState('');
  const [status, setStatus] = useState('');
  const [assetTypeId, setAssetTypeId] = useState('');
  const [vendorId, setVendorId] = useState('');
  const [brand, setBrand] = useState('');
  const [error, setError] = useState('');

  async function load() {
    const params = new URLSearchParams();
    if (q) params.set('q', q);
    if (status) params.set('status', status);
    if (assetTypeId) params.set('asset_type_id', assetTypeId);
    if (vendorId) params.set('vendor_id', vendorId);
    if (brand) params.set('brand', brand);
    setItems(await api<AssetListItem[]>(`/api/assets?${params}`));
  }

  useEffect(() => {
    Promise.all([
      api<AssetType[]>('/api/assets/types'),
      api<Vendor[]>('/api/vendors'),
      load(),
    ]).catch((e) => setError(e.message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    api<AssetType[]>('/api/assets/types')
      .then((t) => {
        const normal = t.filter(
          (x) => x.code?.toUpperCase() !== 'OTHER' && x.name?.trim().toLowerCase() !== 'other',
        );
        const other = t.filter(
          (x) => x.code?.toUpperCase() === 'OTHER' || x.name?.trim().toLowerCase() === 'other',
        );
        setTypes([...normal, ...other]);
      })
      .catch(() => undefined);
    api<Vendor[]>('/api/vendors').then(setVendors).catch(() => undefined);
  }, []);

  return (
    <div>
      <PageHeader
        title="Assets"
        subtitle="Search and manage physical assets"
        actions={
          <Link className="btn primary" to="/assets/new">
            Add asset
          </Link>
        }
      />
      {error ? <div className="alert error">{error}</div> : null}

      <div className="toolbar filters">
        <input
          placeholder="Asset ID, serial, employee, brand, model, vendor…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && void load()}
        />
        <select value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All statuses</option>
          {['AVAILABLE', 'ASSIGNED', 'UNDER_REPAIR', 'DUMPED', 'LOST'].map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
        <select value={assetTypeId} onChange={(e) => setAssetTypeId(e.target.value)}>
          <option value="">All types</option>
          {types.map((t) => (
            <option key={t.id} value={t.id}>
              {t.name}
            </option>
          ))}
        </select>
        <select value={vendorId} onChange={(e) => setVendorId(e.target.value)}>
          <option value="">All vendors</option>
          {vendors.map((v) => (
            <option key={v.id} value={v.id}>
              {v.name}
            </option>
          ))}
        </select>
        <input placeholder="Brand" value={brand} onChange={(e) => setBrand(e.target.value)} />
        <button type="button" className="btn" onClick={() => void load()}>
          Apply
        </button>
      </div>

      <section className="panel">
        <table>
          <thead>
            <tr>
              <th>Asset ID</th>
              <th>Type</th>
              <th>Brand / Model</th>
              <th>Serial</th>
              <th>Status</th>
              <th>Employee</th>
              <th>Location</th>
            </tr>
          </thead>
          <tbody>
            {items.length === 0 ? (
              <tr>
                <td colSpan={7} className="muted">
                  No assets found.
                </td>
              </tr>
            ) : (
              items.map((a) => (
                <tr key={a.id}>
                  <td>
                    <Link to={`/assets/${a.id}`}>{a.asset_code}</Link>
                  </td>
                  <td>{a.asset_type_name}</td>
                  <td>
                    {a.brand} {a.model}
                  </td>
                  <td>{a.serial_number}</td>
                  <td>
                    <StatusBadge status={a.status} />
                  </td>
                  <td>{a.current_employee_name || '—'}</td>
                  <td>{a.location || '—'}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </section>
    </div>
  );
}
