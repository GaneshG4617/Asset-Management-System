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
  'NVME',
  'OLED',
  'OS',
  'PCIE',
  'PP',
  'PSU',
  'R45',
  'RAM',
  'RJ45',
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
