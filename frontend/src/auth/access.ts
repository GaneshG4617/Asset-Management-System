import type { AccessLevel, ModuleKey, User } from '../types';

export const MODULES: { key: ModuleKey; label: string }[] = [
  { key: 'dashboard', label: 'Dashboard' },
  { key: 'employees', label: 'Employees' },
  { key: 'vendors', label: 'Vendors' },
  { key: 'assets', label: 'Assets' },
  { key: 'software', label: 'Software' },
  { key: 'assignments', label: 'Assignments' },
  { key: 'repairs', label: 'Repairs' },
  { key: 'returns', label: 'Returns' },
  { key: 'reports', label: 'Reports' },
];

export const ACCESS_OPTIONS: { value: AccessLevel | 'none'; label: string }[] = [
  { value: 'none', label: 'None' },
  { value: 'read', label: 'Read' },
  { value: 'write', label: 'Write' },
];

const READ_LEVELS = new Set(['read', 'write', 'both']);
const WRITE_LEVELS = new Set(['write', 'both']);

export function isAdmin(user: User | null | undefined): boolean {
  return user?.role === 'Admin';
}

export function canRead(user: User | null | undefined, module: ModuleKey): boolean {
  if (!user) return false;
  if (isAdmin(user)) return true;
  return READ_LEVELS.has(user.permissions?.[module] ?? '');
}

export function canWrite(user: User | null | undefined, module: ModuleKey): boolean {
  if (!user) return false;
  if (isAdmin(user)) return true;
  return WRITE_LEVELS.has(user.permissions?.[module] ?? '');
}

export function firstReadablePath(user: User | null | undefined): string {
  if (canRead(user, 'dashboard')) return '/';
  const match = MODULES.find((mod) => mod.key !== 'dashboard' && canRead(user, mod.key));
  return match ? `/${match.key}` : '/settings';
}
