const COLORS: Record<string, string> = {
  AVAILABLE: 'badge-green',
  ASSIGNED: 'badge-blue',
  UNDER_REPAIR: 'badge-amber',
  DUMPED: 'badge-slate',
  LOST: 'badge-red',
  Admin: 'badge-blue',
  User: 'badge-slate',
  Active: 'badge-green',
  Inactive: 'badge-slate',
  'In Progress': 'badge-amber',
  Completed: 'badge-green',
  UPDATED: 'badge-blue',
};

export default function StatusBadge({ status }: { status: string }) {
  return <span className={`badge ${COLORS[status] || 'badge-slate'}`}>{status.replaceAll('_', ' ')}</span>;
}
