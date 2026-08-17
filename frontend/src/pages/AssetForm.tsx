import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import PageHeader from '../components/PageHeader';
import type { AssetDetail, AssetType, Vendor } from '../types';

type SpecField = {
  key: string;
  label: string;
  placeholder?: string;
  options?: string[];
};

type TypeProfile = {
  heading: string;
  brandLabel: string;
  modelLabel: string;
  serialLabel: string;
  specs: SpecField[];
};

function profileFor(code: string | undefined): TypeProfile {
  const computer: TypeProfile = {
    heading: 'Computer specifications',
    brandLabel: 'Brand',
    modelLabel: 'Model',
    serialLabel: 'Serial number',
    specs: [
      { key: 'processor', label: 'Processor', placeholder: 'e.g. Intel i5' },
      { key: 'generation', label: 'Generation', placeholder: 'e.g. 12th Gen' },
      { key: 'ram', label: 'RAM', placeholder: 'e.g. 16 GB' },
      { key: 'ram_type', label: 'RAM type', options: ['DDR3', 'DDR4', 'DDR5'] },
      { key: 'storage', label: 'Storage', placeholder: 'e.g. 512 GB' },
      { key: 'storage_type', label: 'Storage type', options: ['SSD', 'HDD', 'NVMe'] },
      { key: 'gpu', label: 'GPU' },
      { key: 'gpu_memory', label: 'GPU memory' },
      { key: 'operating_system', label: 'Operating system' },
    ],
  };

  switch (code) {
    case 'CPU':
      return computer;
    case 'MONITOR':
      return {
        heading: 'Monitor specifications',
        brandLabel: 'Brand',
        modelLabel: 'Model',
        serialLabel: 'Serial number',
        specs: [
          { key: 'screen_size', label: 'Screen size', placeholder: 'e.g. 24 inch' },
          { key: 'resolution', label: 'Resolution', placeholder: 'e.g. 1920x1080' },
          { key: 'panel_type', label: 'Panel type', options: ['IPS', 'VA', 'TN', 'OLED'] },
          { key: 'ports', label: 'Ports', placeholder: 'e.g. HDMI, DP, VGA' },
        ],
      };
    case 'KEYBD':
    case 'MOUSE':
    case 'MOUSEWL':
      return {
        heading: 'Peripheral specifications',
        brandLabel: 'Brand',
        modelLabel: 'Model',
        serialLabel: 'Serial number',
        specs: [
          {
            key: 'connection_type',
            label: 'Connection type',
            options: ['Wired', 'Wireless', 'Bluetooth'],
          },
        ],
      };
    case 'SSD':
    case 'HDD':
      return {
        heading: 'Storage specifications',
        brandLabel: 'Brand',
        modelLabel: 'Model',
        serialLabel: 'Serial number',
        specs: [
          { key: 'storage_capacity', label: 'Capacity', placeholder: 'e.g. 1 TB' },
          { key: 'storage_type', label: 'Type', options: ['SSD', 'HDD', 'NVMe'] },
          { key: 'interface', label: 'Interface', options: ['SATA', 'NVMe', 'USB', 'PCIe'] },
        ],
      };
    case 'RAM':
      return {
        heading: 'RAM specifications',
        brandLabel: 'Brand',
        modelLabel: 'Model',
        serialLabel: 'Serial number',
        specs: [
          { key: 'storage_capacity', label: 'Capacity', placeholder: 'e.g. 8 GB' },
          { key: 'ram_type', label: 'RAM type', options: ['DDR3', 'DDR4', 'DDR5'] },
          { key: 'interface', label: 'Interface', placeholder: 'e.g. DIMM, SODIMM' },
        ],
      };
    case 'PWRCABLE':
    case 'HDMITV':
    case 'R45':
    case 'DLINKCAT':
    case 'NETCABLE':
    case 'VGA':
      return {
        heading: 'Cable specifications',
        brandLabel: 'Brand',
        modelLabel: 'Model / variant',
        serialLabel: 'Serial / batch number',
        specs: [
          { key: 'cable_type', label: 'Cable type' },
          { key: 'length', label: 'Length', placeholder: 'e.g. 1.5 m' },
          { key: 'connector', label: 'Connector' },
        ],
      };
    case 'ROUTER':
    case 'WIFIUSB':
    case 'TPLINKADP':
    case 'DLINKPP':
      return {
        heading: 'Network specifications',
        brandLabel: 'Brand',
        modelLabel: 'Model',
        serialLabel: 'Serial number',
        specs: [
          { key: 'ports', label: 'Ports' },
          { key: 'interface', label: 'Interface' },
          {
            key: 'connection_type',
            label: 'Connection type',
            options: ['Wired', 'Wireless', 'Both'],
          },
        ],
      };
    case 'CHARGE':
    case 'LENVCHG':
    case 'ADAC5V':
    case 'ADAC12':
    case 'PSU':
    case 'PSUGEN':
    case 'PS2PIN':
    case 'PS3PIN':
      return {
        heading: 'Power specifications',
        brandLabel: 'Brand',
        modelLabel: 'Model',
        serialLabel: 'Serial number',
        specs: [
          { key: 'connector', label: 'Connector / pin type' },
          { key: 'length', label: 'Cable length' },
        ],
      };
    case 'TEL':
    case 'JIOBOX':
    case 'TVFITBOX':
    case 'SPKTV':
    case 'BLUESPK':
      return {
        heading: 'Device specifications',
        brandLabel: 'Brand',
        modelLabel: 'Model',
        serialLabel: 'Serial number',
        specs: [
          { key: 'ports', label: 'Ports' },
          {
            key: 'connection_type',
            label: 'Connection type',
            options: ['Wired', 'Wireless', 'Bluetooth'],
          },
        ],
      };
    case 'WIN10PRO':
    case 'MSOFFPP':
      return {
        heading: 'License details',
        brandLabel: 'Publisher',
        modelLabel: 'Edition',
        serialLabel: 'License key',
        specs: [],
      };
    case 'OTHER':
      return {
        heading: 'Other details',
        brandLabel: 'Brand',
        modelLabel: 'Model',
        serialLabel: 'Serial number',
        specs: [],
      };
    default:
      return {
        heading: 'Specifications',
        brandLabel: 'Brand',
        modelLabel: 'Model',
        serialLabel: 'Serial number',
        specs: [],
      };
  }
}

export default function AssetForm() {
  const navigate = useNavigate();
  const { canRead } = useAuth();
  const [types, setTypes] = useState<AssetType[]>([]);
  const [vendors, setVendors] = useState<Vendor[]>([]);
  const [error, setError] = useState('');
  const [customTypeName, setCustomTypeName] = useState('');
  const [notes, setNotes] = useState('');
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
    condition: 'Refurbished',
  });
  const [specs, setSpecs] = useState<Record<string, string>>({});

  useEffect(() => {
    const requests: Promise<unknown>[] = [
      api<AssetType[]>('/api/assets/types').then((t) => {
        const normal = t.filter(
          (x) => x.code?.toUpperCase() !== 'OTHER' && x.name?.trim().toLowerCase() !== 'other',
        );
        const other = t.filter(
          (x) => x.code?.toUpperCase() === 'OTHER' || x.name?.trim().toLowerCase() === 'other',
        );
        setTypes([...normal, ...other]);
      }),
    ];
    if (canRead('vendors')) {
      requests.push(api<Vendor[]>('/api/vendors').then(setVendors));
    }
    Promise.all(requests).catch((e) => setError(e.message));
  }, [canRead]);

  const selectedType = useMemo(
    () => types.find((t) => String(t.id) === form.asset_type_id),
    [types, form.asset_type_id],
  );

  const isOtherType = selectedType?.code === 'OTHER';
  const profile = useMemo(() => profileFor(selectedType?.code), [selectedType]);

  function onTypeChange(value: string) {
    setForm((current) => ({ ...current, asset_type_id: value }));
    setCustomTypeName('');
    setSpecs({});
    setNotes('');
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError('');
    if (!form.asset_type_id) {
      setError('Please select an asset type');
      return;
    }
    if (isOtherType && !customTypeName.trim()) {
      setError('Please enter the asset type name');
      return;
    }
    try {
      const specPayload: Record<string, unknown> = {
        ...Object.fromEntries(Object.entries(specs).filter(([, v]) => v.trim() !== '')),
      };
      if (notes.trim()) specPayload.other_details = { notes: notes.trim() };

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
          specifications: Object.keys(specPayload).length ? specPayload : null,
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
        subtitle="Choose the asset type first. The form fields will match that type."
        actions={
          <Link className="btn" to="/assets">
            Cancel
          </Link>
        }
      />
      {error ? <div className="alert error">{error}</div> : null}
      <form className="panel form-grid" onSubmit={onSubmit}>
        <label className="field-short">
          Asset type
          <select required value={form.asset_type_id} onChange={(e) => onTypeChange(e.target.value)}>
            <option value="">Select asset type</option>
            {types.map((t) => (
              <option key={t.id} value={t.id}>
                {t.name}
              </option>
            ))}
          </select>
        </label>
        {isOtherType ? (
          <label className="field-short">
            Enter asset type
            <input
              required
              value={customTypeName}
              onChange={(e) => setCustomTypeName(e.target.value)}
              placeholder="Type the asset type name"
            />
          </label>
        ) : null}

        {selectedType ? (
          <>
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
              {profile.brandLabel}
              <input
                required
                value={form.brand}
                onChange={(e) => setForm({ ...form, brand: e.target.value })}
              />
            </label>
            <label>
              {profile.modelLabel}
              <input
                required
                value={form.model}
                onChange={(e) => setForm({ ...form, model: e.target.value })}
              />
            </label>
            <label>
              {profile.serialLabel}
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
              <select
                value={form.condition}
                onChange={(e) => setForm({ ...form, condition: e.target.value })}
              >
                <option>New</option>
                <option>Refurbished</option>
                <option>Fair</option>
                <option>Damaged</option>
              </select>
            </label>

            {profile.specs.length > 0 || isOtherType ? (
              <>
                <h3 className="full">{profile.heading}</h3>
                {profile.specs.map((field) => (
                  <label key={field.key}>
                    {field.label}
                    {field.options ? (
                      <select
                        value={specs[field.key] || ''}
                        onChange={(e) => setSpecs({ ...specs, [field.key]: e.target.value })}
                      >
                        <option value="">Select</option>
                        {field.options.map((option) => (
                          <option key={option} value={option}>
                            {option}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <input
                        value={specs[field.key] || ''}
                        onChange={(e) => setSpecs({ ...specs, [field.key]: e.target.value })}
                        placeholder={field.placeholder}
                      />
                    )}
                  </label>
                ))}
                {isOtherType ? (
                  <label className="full">
                    Additional details
                    <input
                      value={notes}
                      onChange={(e) => setNotes(e.target.value)}
                      placeholder="Any extra details for this asset"
                    />
                  </label>
                ) : null}
              </>
            ) : null}

            <div className="form-actions full">
              <button className="btn primary" type="submit">
                Create asset
              </button>
            </div>
          </>
        ) : (
          <p className="muted full">Select an asset type to see the matching fields.</p>
        )}
      </form>
    </div>
  );
}
