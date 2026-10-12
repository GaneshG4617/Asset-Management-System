import type { ReactNode } from 'react';
import StatusBadge from './StatusBadge';
import {
  formatAssetTypeName,
  formatBrandModel,
  formatInr,
  formatSnapshotDate,
  friendlyStatus,
  warrantyRemainingLabel,
} from '../format';
import type { AssetDetail } from '../types';

function SnapshotFact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

function assignedTo(asset: AssetDetail) {
  const current = asset.current_assignment;
  if (!current) return 'Not assigned';
  if (current.assignment_kind === 'team') {
    const team = current.team_department?.trim();
    return team ? `Team ${team}` : 'Not assigned';
  }
  return current.employee_name?.trim() || 'Not assigned';
}

export default function AssetSnapshot({ asset }: { asset: AssetDetail }) {
  const name = formatBrandModel(asset.brand, asset.model) || 'Unnamed asset';
  const remaining = warrantyRemainingLabel(asset.warranty_days_remaining);
  const dumped = asset.status === 'DUMPED';
  const lost = asset.status === 'LOST';

  return (
    <section className="panel asset-card asset-snapshot" aria-label="Asset snapshot">
      <header className="asset-card-head">
        <span className="asset-card-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
            <rect x="4" y="3.5" width="16" height="17" rx="2" />
            <path d="M8 8h8M8 12h5M8 16h3" />
          </svg>
        </span>
        <div className="snapshot-identity">
          <p className="asset-card-kicker">Asset snapshot</p>
          <h2>{name}</h2>
          <p className="snapshot-code">{asset.asset_code}</p>
        </div>
      </header>

      <dl className="snapshot-grid">
        <SnapshotFact label="Status">
          <StatusBadge status={asset.status} label={friendlyStatus(asset.status)} />
        </SnapshotFact>
        <SnapshotFact label="Asset type">{formatAssetTypeName(asset.asset_type?.name) || 'Not specified'}</SnapshotFact>
        <SnapshotFact label="Serial number">{asset.serial_number?.trim() || 'Not specified'}</SnapshotFact>
        <SnapshotFact label="Condition">{asset.condition?.trim() || 'Not specified'}</SnapshotFact>
        <SnapshotFact label="Assigned to">{assignedTo(asset)}</SnapshotFact>
        <SnapshotFact label="Location">{asset.location?.trim() || 'Not specified'}</SnapshotFact>
        <SnapshotFact label="Purchase cost">{formatInr(asset.purchase_cost)}</SnapshotFact>
        <SnapshotFact label="Purchase date">{formatSnapshotDate(asset.purchase_date)}</SnapshotFact>
        <SnapshotFact label="Warranty">
          <StatusBadge status={asset.warranty_status || 'NONE'} />
          {remaining ? <span className="snapshot-sub">{remaining}</span> : null}
        </SnapshotFact>
        {dumped ? (
          <>
            <SnapshotFact label="Dumped on">{formatSnapshotDate(asset.dumped_at)}</SnapshotFact>
            <SnapshotFact label="Dump reason">{asset.dump_reason?.trim() || 'Not specified'}</SnapshotFact>
          </>
        ) : null}
        {lost ? (
          <>
            <SnapshotFact label="Lost on">{formatSnapshotDate(asset.lost_at)}</SnapshotFact>
            <SnapshotFact label="Lost reason">{asset.lost_reason?.trim() || 'Not specified'}</SnapshotFact>
          </>
        ) : null}
      </dl>
    </section>
  );
}
