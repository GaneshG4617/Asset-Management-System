import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../api/client';
import PageHeader from '../components/PageHeader';
import type { AssetDetail, AssetType, Vendor } from '../types';

export default function AssetForm() {
  const navigate = useNavigate();
  const [types, setTypes] = useState<AssetType[]>([]);
  const [vendors, setVendors] = useState<Vendor[]>([]);
  const [error, setError] = useState('');
  const [customTypeName, setCustomTypeName] = useState('');
  const [form, setForm] = useState({
    asset_type_id: '',
    vendor_id: '',
    brand: '',
    model: '',
    serial_number: '',
    purchase_date: '',
    purchase_cost: '',
    received_date: '',
    location: '',
    condition: 'Good',
  });
  const [specs, setSpecs] = useState<Record<string, string>>({});

  useEffect(() => {
    Promise.all([api<AssetType[]>('/api/assets/types'), api<Vendor[]>('/api/vendors')])
      .then(([t, v]) => {
        const normal = t.filter(
          (x) => x.code?.toUpperCase() !== 'OTHER' && x.name?.trim().toLowerCase() !== 'other',
        );
        const other = t.filter(
          (x) => x.code?.toUpperCase() === 'OTHER' || x.name?.trim().toLowerCase() === 'other',
        );
        const ordered = [...normal, ...other];
        setTypes(ordered);
        setVendors(v);
        if (ordered[0]) setForm((f) => ({ ...f, asset_type_id: String(ordered[0].id) }));
      })
      .catch((e) => setError(e.message));
  }, []);

  const selectedType = useMemo(
    () => types.find((t) => String(t.id) === form.asset_type_id),
    [types, form.asset_type_id],
  );

  const isOtherType = selectedType?.code === 'OTHER';

  const specFields = useMemo(() => {
    const code = selectedType?.code;
    if (code === 'CPU') {
      return [
        'processor',
        'generation',
        'ram',
        'ram_type',
        'storage',
        'storage_type',
        'gpu',
        'gpu_memory',
        'operating_system',
      ];
    }
    if (code === 'MONITOR') return ['screen_size', 'resolution', 'panel_type', 'ports'];
    if (code === 'KEYBD' || code === 'MOUSE' || code === 'MOUSEWL') return ['connection_type'];
    if (code === 'SSD' || code === 'HDD' || code === 'RAM') {
      return ['storage_capacity', 'storage_type', 'interface'];
    }
    if (
      code === 'PWRCABLE' ||
      code === 'HDMITV' ||
      code === 'R45' ||
      code === 'DLINKCAT' ||
      code === 'NETCABLE' ||
      code === 'VGA'
    ) {
      return ['cable_type', 'length', 'connector'];
    }
    return [];
  }, [selectedType]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError('');
    if (isOtherType && !customTypeName.trim()) {
      setError('Please enter the asset type name');
      return;
    }
    try {
      const specifications = Object.fromEntries(
        Object.entries(specs).filter(([, v]) => v.trim() !== ''),
      );
      const created = await api<AssetDetail>('/api/assets', {
        method: 'POST',
        body: JSON.stringify({
          asset_type_id: Number(form.asset_type_id),
          custom_asset_type_name: isOtherType ? customTypeName.trim() : null,
          vendor_id: form.vendor_id ? Number(form.vendor_id) : null,
          brand: form.brand,
          model: form.model,
          serial_number: form.serial_number,
          purchase_date: form.purchase_date || null,
          purchase_cost: form.purchase_cost ? Number(form.purchase_cost) : null,
          received_date: form.received_date || null,
          location: form.location || null,
          condition: form.condition,
          specifications: Object.keys(specifications).length ? specifications : null,
        }),
      });
      navigate(`/assets/${created.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed');
    }
  }

  return (
    <div>
      <PageHeader
        title="Add asset"
        subtitle="Creates PURCHASED → RECEIVED → AVAILABLE history"
        actions={
          <Link className="btn" to="/assets">
            Cancel
          </Link>
        }
      />
      {error ? <div className="alert error">{error}</div> : null}
      <form className="panel form-grid" onSubmit={onSubmit}>
        <label>
          Asset type
          <select
            required
            value={form.asset_type_id}
            onChange={(e) => {
              setForm({ ...form, asset_type_id: e.target.value });
              setCustomTypeName('');
            }}
          >
            {types.map((t) => (
              <option key={t.id} value={t.id}>
                {t.name}
              </option>
            ))}
          </select>
        </label>
        {isOtherType ? (
          <label>
            Enter asset type
            <input
              required
              value={customTypeName}
              onChange={(e) => setCustomTypeName(e.target.value)}
              placeholder="Type the asset type name"
            />
          </label>
        ) : (
          <div />
        )}
        <label>
          Vendor
          <select
            value={form.vendor_id}
            onChange={(e) => setForm({ ...form, vendor_id: e.target.value })}
          >
            <option value="">Select vendor</option>
            {vendors.map((v) => (
              <option key={v.id} value={v.id}>
                {v.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Brand
          <input required value={form.brand} onChange={(e) => setForm({ ...form, brand: e.target.value })} />
        </label>
        <label>
          Model
          <input required value={form.model} onChange={(e) => setForm({ ...form, model: e.target.value })} />
        </label>
        <label>
          Serial number
          <input
            required
            value={form.serial_number}
            onChange={(e) => setForm({ ...form, serial_number: e.target.value })}
          />
        </label>
        <label>
          Purchase date
          <input
            type="date"
            value={form.purchase_date}
            onChange={(e) => setForm({ ...form, purchase_date: e.target.value })}
          />
        </label>
        <label>
          Purchase cost
          <input
            type="number"
            step="0.01"
            value={form.purchase_cost}
            onChange={(e) => setForm({ ...form, purchase_cost: e.target.value })}
          />
        </label>
        <label>
          Received date
          <input
            type="date"
            value={form.received_date}
            onChange={(e) => setForm({ ...form, received_date: e.target.value })}
          />
        </label>
        <label>
          Location
          <input value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} />
        </label>
        <label>
          Condition
          <select value={form.condition} onChange={(e) => setForm({ ...form, condition: e.target.value })}>
            <option>New</option>
            <option>Good</option>
            <option>Fair</option>
            <option>Damaged</option>
          </select>
        </label>

        {specFields.length > 0 ? (
          <>
            <h3 className="full">Specifications</h3>
            {specFields.map((field) => (
              <label key={field}>
                {field.replaceAll('_', ' ')}
                <input
                  value={specs[field] || ''}
                  onChange={(e) => setSpecs({ ...specs, [field]: e.target.value })}
                />
              </label>
            ))}
          </>
        ) : null}

        <div className="form-actions full">
          <button className="btn primary" type="submit">
            Create asset
          </button>
        </div>
      </form>
    </div>
  );
}
