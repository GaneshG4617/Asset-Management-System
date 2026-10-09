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
  Cancelled: 'badge-slate',
  UPDATED: 'badge-blue',
  PURCHASED: 'badge-green',
  RECEIVED: 'badge-green',
  ADDED_TO_INVENTORY: 'badge-green',
  RETURNED: 'badge-slate',
  REASSIGNED: 'badge-blue',
  SENT_FOR_REPAIR: 'badge-amber',
  RECEIVED_FROM_REPAIR: 'badge-green',
  REPAIR_CANCELLED: 'badge-slate',
  FOUND: 'badge-green',
  HEALTH_CHANGED: 'badge-amber',
  ACTIVE: 'badge-green',
  EXPIRING_SOON: 'badge-amber',
  EXPIRED: 'badge-red',
  NONE: 'badge-slate',
  HEALTHY: 'badge-green',
  ATTENTION: 'badge-amber',
  CRITICAL: 'badge-red',
  OUT_OF_SERVICE: 'badge-slate',
  Assigned: 'badge-blue',
  'Not assigned': 'badge-slate',
  New: 'badge-green',
  Refurbished: 'badge-blue',
  Fair: 'badge-amber',
  Damaged: 'badge-red',
};

const LABELS: Record<string, string> = {
  ACTIVE: 'Active',
  EXPIRING_SOON: 'Expiring soon',
  EXPIRED: 'Expired',
  NONE: 'No warranty',
  HEALTHY: 'Healthy',
  ATTENTION: 'Attention',
  CRITICAL: 'Critical',
  OUT_OF_SERVICE: 'Out of service',
};

export default function StatusBadge({ status, label }: { status: string; label?: string }) {
  return (
    <span className={`badge ${COLORS[status] || 'badge-slate'}`}>
      {label || LABELS[status] || status.replaceAll('_', ' ')}
    </span>
  );
}
