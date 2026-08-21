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
