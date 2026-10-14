/** charger, bag, and mouse are the only accessory names the app records. */

export const ACCESSORY_NAMES = ['charger', 'bag', 'mouse'] as const;

export type AccessoryName = (typeof ACCESSORY_NAMES)[number];

export const ACCESSORY_LABELS: Record<AccessoryName, string> = {
  charger: 'Charger',
  bag: 'Bag',
  mouse: 'Mouse',
};

export type AccessoryChecklist = Record<string, boolean>;

export function emptyAccessories(): Record<AccessoryName, boolean> {
  return { charger: false, bag: false, mouse: false };
}

export function accessoriesFromForm(
  fd: FormData,
  issued: AccessoryChecklist | null | undefined,
): AccessoryChecklist | undefined {
  if (issued == null) return undefined;
  const returned: AccessoryChecklist = {};
  for (const name of ACCESSORY_NAMES) returned[name] = fd.get(name) === 'on';
  return returned;
}

function label(name: string): string {
  return ACCESSORY_LABELS[name as AccessoryName] ?? name;
}

export function formatAccessories(value: AccessoryChecklist | null | undefined): string {
  if (value == null) return 'Not recorded';
  const issued = ACCESSORY_NAMES.filter((name) => value[name]);
  if (issued.length === 0) return 'None';
  return issued.map((name) => ACCESSORY_LABELS[name]).join(', ');
}

export function accessoryResult(missing?: string[], unexpected?: string[]): string {
  const parts: string[] = [];
  if (missing?.length) parts.push(`Missing: ${missing.map(label).join(', ')}`);
  if (unexpected?.length) parts.push(`Unexpected: ${unexpected.map(label).join(', ')}`);
  return parts.join('. ');
}
