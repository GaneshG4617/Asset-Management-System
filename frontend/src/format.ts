const ACRONYMS = new Set([
  'AC',
  'CPU',
  'DC',
  'DDR',
  'DDR3',
  'DDR4',
  'DDR5',
  'DVD',
  'GPU',
  'HDD',
  'HDMI',
  'IPS',
  'JIO',
  'LAN',
  'LCD',
  'LED',
  'LG',
  'NVME',
  'OLED',
  'OS',
  'PCIE',
  'PP',
  'PSU',
  'R45',
  'RAM',
  'RJ45',
  'RTX',
  'SATA',
  'SSD',
  'TP',
  'TV',
  'USB',
  'VGA',
  'WAN',
  'WIFI',
]);

function formatWord(word: string) {
  const upper = word.toUpperCase();
  if (ACRONYMS.has(upper)) return upper;
  if (/^\d+$/.test(word)) return word;
  if (/^\d+v$/i.test(word)) return `${word.slice(0, -1)}V`;
  return word.charAt(0).toUpperCase() + word.slice(1).toLowerCase();
}

export function formatAssetTypeName(name?: string | null) {
  if (!name) return '';
  return name
    .trim()
    .replace(/[A-Za-z0-9]+|[^A-Za-z0-9]+/g, (token) =>
      /[A-Za-z0-9]/.test(token) ? formatWord(token) : token,
    );
}

export function typeNameFromAssetCode(assetCode?: string | null) {
  const match = assetCode?.match(/^AST-([A-Z0-9]+)-/i);
  return match ? formatAssetTypeName(match[1]) : '';
}

export function assignedAssetTypeName(a: {
  asset_code?: string | null;
  asset_type_name?: string | null;
}) {
  return formatAssetTypeName(a.asset_type_name) || typeNameFromAssetCode(a.asset_code) || '—';
}

export function formatBrandModel(brand?: string | null, model?: string | null) {
  return [brand, model]
    .filter(Boolean)
    .map((part) => formatAssetTypeName(part))
    .join(' ')
    .replace(/\s+/g, ' ')
    .trim();
}

export const WARRANTY_PERIODS = [
  { months: 3, label: '3 months' },
  { months: 6, label: '6 months' },
  { months: 12, label: '1 year' },
  { months: 24, label: '2 years' },
  { months: 36, label: '3 years' },
  { months: 60, label: '5 years' },
] as const;

export function warrantyPeriodLabel(months?: number | null) {
  if (!months) return 'No warranty';
  return WARRANTY_PERIODS.find((period) => period.months === months)?.label ?? `${months} months`;
}

export function addMonths(isoDate: string, months: number) {
  const [year, month, day] = isoDate.split('-').map(Number);
  if (!year || !month || !day) return '';
  const cursor = new Date(Date.UTC(year, month - 1 + months, 1));
  const lastDay = new Date(Date.UTC(cursor.getUTCFullYear(), cursor.getUTCMonth() + 1, 0)).getUTCDate();
  cursor.setUTCDate(Math.min(day, lastDay));
  return cursor.toISOString().slice(0, 10);
}

export function formatFileSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function fileFormatLabel(name: string, contentType?: string | null) {
  const ext = name.includes('.') ? name.split('.').pop()?.toUpperCase() : '';
  if (contentType === 'application/pdf' || ext === 'PDF') return 'PDF';
  if (contentType === 'image/jpeg' || ext === 'JPG' || ext === 'JPEG') return 'JPG';
  if (contentType === 'image/png' || ext === 'PNG') return 'PNG';
  if (contentType === 'image/webp' || ext === 'WEBP') return 'WEBP';
  return ext || 'FILE';
}

export function isPdfAttachment(name: string, contentType?: string | null) {
  return fileFormatLabel(name, contentType) === 'PDF';
}

export function isOtherAssetType(type: { code?: string | null; name?: string | null }) {
  return type.code?.toUpperCase() === 'OTHER' || type.name?.trim().toLowerCase() === 'other';
}

export function assetSelectLabel(a: {
  asset_code: string;
  asset_type_name?: string | null;
  brand: string;
  model: string;
}) {
  const type = formatAssetTypeName(a.asset_type_name);
  const detail = `${a.asset_code} — ${a.brand} ${a.model}`.replace(/\s+/g, ' ').trim();
  return type ? `${type} · ${detail}` : detail;
}
