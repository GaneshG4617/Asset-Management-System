import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import { formatAssetTypeName } from '../format';
import PageHeader from '../components/PageHeader';
import type { AssetDetail, AssetType, Vendor } from '../types';

type SpecField = {
  key: string;
  label: string;
  placeholder?: string;
  options?: string[];
};

type SpecSection = {
  heading: string;
  fields: SpecField[];
};

type TypeProfile = {
  heading: string;
  brandLabel: string;
  modelLabel: string;
  serialLabel: string;
  help?: string;
  specs: SpecField[];
  sections?: SpecSection[];
};

const SPEC_COLUMNS = new Set([
  'processor',
  'generation',
  'ram',
  'ram_type',
  'storage',
  'storage_type',
  'gpu',
  'gpu_memory',
  'operating_system',
  'screen_size',
  'resolution',
  'panel_type',
  'ports',
  'connection_type',
  'storage_capacity',
  'interface',
  'cable_type',
  'length',
  'connector',
]);

const NOT_APPLICABLE = 'Not Applicable';
const ENTER_MANUALLY = '__enter_manually__';

const PROCESSOR_OPTIONS = [
  'Intel Core i3',
  'Intel Core i5',
  'Intel Core i7',
  'Intel Core i9',
  'AMD Ryzen 3',
  'AMD Ryzen 5',
  'AMD Ryzen 7',
  'AMD Ryzen 9',
  'Apple M1',
  'Apple M2',
  'Apple M3',
];

const GENERATION_OPTIONS = [
  '8th Gen',
  '9th Gen',
  '10th Gen',
  '11th Gen',
  '12th Gen',
  '13th Gen',
  '14th Gen',
  'Ryzen 5000',
  'Ryzen 7000',
  'Ryzen 8000',
];

const RAM_SIZE_OPTIONS = ['4 GB', '8 GB', '16 GB', '32 GB', '64 GB'];
const RAM_TYPE_OPTIONS = ['DDR3', 'DDR4', 'DDR5'];
const STORAGE_SIZE_OPTIONS = ['128 GB', '256 GB', '512 GB', '1 TB', '2 TB'];
const STORAGE_TYPE_OPTIONS = ['SSD', 'HDD', 'NVMe'];
const GPU_OPTIONS = ['Integrated', 'Intel Iris Xe', 'NVIDIA GeForce GTX', 'NVIDIA GeForce RTX', 'AMD Radeon'];
const GPU_MEMORY_OPTIONS = ['Shared', '2 GB', '4 GB', '6 GB', '8 GB', '12 GB', '16 GB'];
const OS_OPTIONS = ['Windows 10', 'Windows 10 Pro', 'Windows 11', 'Windows 11 Pro', 'Ubuntu', 'macOS'];
const LAPTOP_SCREEN_OPTIONS = ['13 inch', '14 inch', '15.6 inch', '16 inch', '17 inch'];
const DESKTOP_SCREEN_OPTIONS = ['19 inch', '21.5 inch', '22 inch', '24 inch', '27 inch', '32 inch'];
const RESOLUTION_OPTIONS = ['1366x768', '1920x1080', '2560x1440', '3840x2160'];
const PANEL_OPTIONS = ['IPS', 'VA', 'TN', 'OLED'];
const CONNECTION_OPTIONS = ['Wired', 'Wireless', 'Bluetooth'];
const ADAPTER_WATTAGE_OPTIONS = ['45W', '65W', '90W', '100W', '120W', '135W', '180W'];
const ADAPTER_CONNECTOR_OPTIONS = ['USB-C', 'Barrel 4.5 mm', 'Barrel 7.4 mm', 'MagSafe'];
const SCREEN_BRAND_OPTIONS = ['Dell', 'HP', 'Lenovo', 'Samsung', 'LG', 'Acer', 'ASUS'];
const PERIPHERAL_BRAND_OPTIONS = ['Dell', 'HP', 'Lenovo', 'Logitech', 'Microsoft'];

const computerSpecs: SpecField[] = [
  { key: 'processor', label: 'Processor', options: PROCESSOR_OPTIONS },
  { key: 'generation', label: 'Generation', options: GENERATION_OPTIONS },
  { key: 'ram', label: 'RAM', options: RAM_SIZE_OPTIONS },
  { key: 'ram_type', label: 'RAM type', options: RAM_TYPE_OPTIONS },
  { key: 'storage', label: 'Storage', options: STORAGE_SIZE_OPTIONS },
  { key: 'storage_type', label: 'Storage type', options: STORAGE_TYPE_OPTIONS },
  { key: 'gpu', label: 'GPU', options: GPU_OPTIONS },
  { key: 'gpu_memory', label: 'GPU memory', options: GPU_MEMORY_OPTIONS },
  { key: 'operating_system', label: 'Operating system', options: OS_OPTIONS },
];

function profileFor(code: string | undefined): TypeProfile {
  const computer: TypeProfile = {
    heading: 'Computer specifications',
    brandLabel: 'Brand',
    modelLabel: 'Model',
    serialLabel: 'Serial number',
    specs: computerSpecs,
  };

  switch (code) {
    case 'CPU':
      return computer;
    case 'LAPTOP':
      return {
        heading: 'Laptop specifications',
        brandLabel: 'Brand',
        modelLabel: 'Model',
        serialLabel: 'Serial number',
        help: 'Register the laptop and its adapter together.',
        specs: [
          ...computerSpecs,
          { key: 'screen_size', label: 'Screen size', options: LAPTOP_SCREEN_OPTIONS },
          { key: 'resolution', label: 'Resolution', options: RESOLUTION_OPTIONS },
        ],
        sections: [
          {
            heading: 'Adapter',
            fields: [
              { key: 'adapter_brand', label: 'Adapter brand', options: SCREEN_BRAND_OPTIONS },
              { key: 'adapter_model', label: 'Adapter model' },
              { key: 'adapter_wattage', label: 'Wattage', options: ADAPTER_WATTAGE_OPTIONS },
              { key: 'adapter_connector', label: 'Connector', options: ADAPTER_CONNECTOR_OPTIONS },
            ],
          },
        ],
      };
    case 'DESKTOP':
      return {
        heading: 'Desktop kit',
        brandLabel: 'Brand',
        modelLabel: 'Model',
        serialLabel: 'Serial number',
        help: 'A desktop kit includes screen, CPU, keyboard, and mouse.',
        specs: [],
        sections: [
          {
            heading: 'CPU',
            fields: computerSpecs,
          },
          {
            heading: 'Screen',
            fields: [
              { key: 'screen_brand', label: 'Screen brand', options: SCREEN_BRAND_OPTIONS },
              { key: 'screen_model', label: 'Screen model' },
              { key: 'screen_size', label: 'Screen size', options: DESKTOP_SCREEN_OPTIONS },
              { key: 'resolution', label: 'Resolution', options: RESOLUTION_OPTIONS },
              { key: 'panel_type', label: 'Panel type', options: PANEL_OPTIONS },
            ],
          },
          {
            heading: 'Keyboard',
            fields: [
              { key: 'keyboard_brand', label: 'Keyboard brand', options: PERIPHERAL_BRAND_OPTIONS },
              { key: 'keyboard_model', label: 'Keyboard model' },
              {
                key: 'keyboard_connection',
                label: 'Connection',
                options: CONNECTION_OPTIONS,
              },
            ],
          },
          {
            heading: 'Mouse',
            fields: [
              { key: 'mouse_brand', label: 'Mouse brand', options: PERIPHERAL_BRAND_OPTIONS },
              { key: 'mouse_model', label: 'Mouse model' },
              {
                key: 'mouse_connection',
                label: 'Connection',
                options: CONNECTION_OPTIONS,
              },
            ],
          },
        ],
      };
    case 'MONITOR':
      return {
        heading: 'Monitor specifications',
        brandLabel: 'Brand',
        modelLabel: 'Model',
        serialLabel: 'Serial number',
        specs: [
          { key: 'screen_size', label: 'Screen size', options: DESKTOP_SCREEN_OPTIONS },
          { key: 'resolution', label: 'Resolution', options: RESOLUTION_OPTIONS },
          { key: 'panel_type', label: 'Panel type', options: PANEL_OPTIONS },
          { key: 'ports', label: 'Ports', options: ['HDMI', 'DisplayPort', 'HDMI + DP', 'HDMI + VGA', 'Multiple'] },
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
          { key: 'storage_capacity', label: 'Capacity', options: STORAGE_SIZE_OPTIONS },
          { key: 'storage_type', label: 'Type', options: STORAGE_TYPE_OPTIONS },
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
          { key: 'storage_capacity', label: 'Capacity', options: RAM_SIZE_OPTIONS },
          { key: 'ram_type', label: 'RAM type', options: RAM_TYPE_OPTIONS },
          { key: 'interface', label: 'Interface', options: ['DIMM', 'SODIMM'] },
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

function isListedSpec(value: string, options: string[]) {
  return !value || value === NOT_APPLICABLE || options.includes(value);
}

function SpecInput({
  field,
  specs,
  setSpecs,
}: {
  field: SpecField;
  specs: Record<string, string>;
  setSpecs: (next: Record<string, string>) => void;
}) {
  const value = specs[field.key] || '';
  const [forcedManual, setForcedManual] = useState(false);
  const setValue = (next: string) => setSpecs({ ...specs, [field.key]: next });

  if (!field.options) {
    return (
      <label>
        {field.label}
        <input value={value} onChange={(e) => setValue(e.target.value)} placeholder={field.placeholder} />
      </label>
    );
  }

  const listed = isListedSpec(value, field.options);
  const manual = forcedManual || Boolean(value && !listed);

  return (
    <label>
      <span className="spec-choice-head">
        {field.label}
        {manual ? (
          <button
            type="button"
            className="spec-choice-back"
            onClick={() => {
              setForcedManual(false);
              setValue('');
            }}
          >
            Choose from list
          </button>
        ) : null}
      </span>
      {manual ? (
        <input
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder="Type the specification"
          autoFocus={forcedManual}
        />
      ) : (
        <select
          value={listed ? value : ''}
          onChange={(e) => {
            if (e.target.value === ENTER_MANUALLY) {
              setForcedManual(true);
              setValue('');
              return;
            }
            setForcedManual(false);
            setValue(e.target.value);
          }}
        >
          <option value="">Select</option>
          <option value={NOT_APPLICABLE}>{NOT_APPLICABLE}</option>
          {field.options.map((option) => (
            <option key={option} value={option}>
              {option}
            </option>
          ))}
          <option value={ENTER_MANUALLY}>Enter manually</option>
        </select>
      )}
    </label>
  );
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
      const columns: Record<string, string> = {};
      const extra: Record<string, string> = {};
      for (const [key, value] of Object.entries(specs)) {
        if (!value.trim()) continue;
        if (SPEC_COLUMNS.has(key)) columns[key] = value.trim();
        else extra[key] = value.trim();
      }
      if (notes.trim()) extra.notes = notes.trim();
      const specPayload =
        Object.keys(columns).length || Object.keys(extra).length
          ? {
              ...columns,
              ...(Object.keys(extra).length ? { other_details: extra } : {}),
            }
          : null;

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
          specifications: specPayload,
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
                {formatAssetTypeName(t.name)}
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

            {profile.help ? <p className="muted full">{profile.help}</p> : null}

            {profile.specs.length > 0 || isOtherType ? (
              <>
                <h3 className="full">{profile.heading}</h3>
                {profile.specs.map((field) => (
                  <SpecInput key={field.key} field={field} specs={specs} setSpecs={setSpecs} />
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

            {profile.sections?.map((section) => (
              <div key={section.heading} className="full form-grid">
                <h3 className="full">{section.heading}</h3>
                {section.fields.map((field) => (
                  <SpecInput key={field.key} field={field} specs={specs} setSpecs={setSpecs} />
                ))}
              </div>
            ))}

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
