export function matchesSearch(term: string, values: Array<string | number | null | undefined>): boolean {
  const q = term.trim().toLowerCase();
  if (!q) return true;
  return values.some((value) => {
    const raw = String(value ?? '').toLowerCase();
    return raw.includes(q) || raw.replaceAll('_', ' ').includes(q);
  });
}
