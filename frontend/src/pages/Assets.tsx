import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import { formatAssetTypeName } from '../format';
import FilterMenu from '../components/FilterMenu';
import PageHeader from '../components/PageHeader';
import SearchBar from '../components/SearchBar';
import StatusBadge from '../components/StatusBadge';
import { matchesSearch } from '../search';
import type { AssetListItem, AssetType, Vendor } from '../types';

export default function Assets() {
  const { canRead, canWrite } = useAuth();
  const canEdit = canWrite('assets');
  const [params] = useSearchParams();
  const [items, setItems] = useState<AssetListItem[]>([]);
  const [types, setTypes] = useState<AssetType[]>([]);
  const [vendors, setVendors] = useState<Vendor[]>([]);
  const [q, setQ] = useState('');
  const [status, setStatus] = useState(params.get('status') || '');
  const [assetTypeId, setAssetTypeId] = useState('');
  const [vendorId, setVendorId] = useState('');
  const [error, setError] = useState('');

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
      .catch((e) => setError(e.message));
    if (canRead('vendors')) {
      api<Vendor[]>('/api/vendors').then(setVendors).catch((e) => setError(e.message));
    }
  }, [canRead]);

  useEffect(() => {
    setStatus(params.get('status') || '');
  }, [params]);

  useEffect(() => {
    const query = new URLSearchParams();
    if (status) query.set('status', status);
    if (assetTypeId) query.set('asset_type_id', assetTypeId);
    if (vendorId) query.set('vendor_id', vendorId);
    api<AssetListItem[]>(`/api/assets?${query}`)
      .then(setItems)
      .catch((e) => setError(e.message));
  }, [status, assetTypeId, vendorId]);

  const visible = useMemo(
    () =>
      items.filter((a) =>
        matchesSearch(q, [
          a.asset_code,
          a.asset_type_name,
          a.asset_type_code,
          a.brand,
          a.model,
          `${a.brand} ${a.model}`,
          a.serial_number,
          a.status,
          a.current_employee_name,
          a.current_employee_code,
          a.location,
        ]),
      ),
    [items, q],
  );

  return (
    <div>
      <PageHeader
        title="Assets"
        subtitle="Search and manage physical assets"
        actions={
          canEdit ? (
            <Link className="btn primary" to="/assets/new">
              Add asset
            </Link>
          ) : undefined
        }
      />
      {error ? <div className="alert error">{error}</div> : null}

      <SearchBar
        value={q}
        onChange={setQ}
        placeholder="Search asset ID, type, brand, model, serial, status, employee, location"
      >
        <FilterMenu
          label="Status"
          value={status}
          options={[
            { value: '', label: 'All' },
            ...['AVAILABLE', 'ASSIGNED', 'UNDER_REPAIR', 'DUMPED', 'LOST'].map((s) => ({
              value: s,
              label: s.replaceAll('_', ' '),
            })),
          ]}
          onChange={setStatus}
        />
        <FilterMenu
          label="Type"
          value={assetTypeId}
          options={[
            { value: '', label: 'All' },
            ...types.map((t) => ({ value: String(t.id), label: formatAssetTypeName(t.name) })),
          ]}
          onChange={setAssetTypeId}
        />
        <FilterMenu
          label="Vendor"
          value={vendorId}
          options={[
            { value: '', label: 'All' },
            ...vendors.map((v) => ({ value: String(v.id), label: v.name })),
          ]}
          onChange={setVendorId}
        />
      </SearchBar>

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
            {visible.length === 0 ? (
              <tr>
                <td colSpan={7} className="muted">
                  No assets found.
                </td>
              </tr>
            ) : (
              visible.map((a) => (
                <tr key={a.id}>
                  <td>
                    <Link to={`/assets/${a.id}`}>{a.asset_code}</Link>
                  </td>
                  <td>{formatAssetTypeName(a.asset_type_name)}</td>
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
