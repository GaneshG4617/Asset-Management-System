import type { ReactNode } from 'react';
import { formatInr } from '../format';
import type { AssetHealth as AssetHealthData } from '../types';
import StatusBadge from './StatusBadge';

function HealthFact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

function repairCostLabel(health: AssetHealthData) {
  if (health.repair_count === 0) return formatInr(0);
  if (health.repair_cost == null || health.repair_cost === '') return 'Not available';
  return formatInr(health.repair_cost);
}

function uncostedNote(health: AssetHealthData) {
  const missing = health.repairs_without_cost ?? 0;
  if (missing <= 0 || health.repair_cost == null || health.repair_cost === '') return null;
  const noun = health.repair_count === 1 ? 'repair' : 'repairs';
  return `Partial: ${missing} of ${health.repair_count} ${noun} ${missing === 1 ? 'has' : 'have'} no cost`;
}

const AGE_SOURCE_LABELS: Record<string, string> = {
  FIRST_ACTIVE_DATE: 'First Active Date',
  IN_SERVICE_DATE: 'In-Service Date',
  PURCHASE_DATE: 'Purchase Date',
};

function formatYears(value: string | number | null | undefined) {
  if (value == null || value === '') return null;
  const years = Number(value);
  if (!Number.isFinite(years) || years < 0) return null;
  const shown = Math.round(years * 10) / 10;
  const text = Number.isInteger(shown) ? String(shown) : shown.toFixed(1);
  return `${text} ${shown === 1 ? 'year' : 'years'}`;
}

export default function AssetHealth({
  health,
  loading,
  error,
  onRetry,
}: {
  health: AssetHealthData | null;
  loading: boolean;
  error: boolean;
  onRetry: () => void;
}) {
  const tone = health ? health.status.toLowerCase().replaceAll('_', '-') : '';
  const costNote = health ? uncostedNote(health) : null;
  const missingData = health?.missing_data ?? [];
  const ageLabel = health ? formatYears(health.asset_age_years) : null;
  const sourceLabel = health?.age_source ? AGE_SOURCE_LABELS[health.age_source] : null;
  const lifeLabel = health ? formatYears(health.useful_life_years) : null;
  const lifecycleTracked = health?.lifecycle_tracked !== false;
  const showAge = lifecycleTracked && Boolean(ageLabel && sourceLabel);
  const hasOpenRepairCost = health?.open_repair_cost != null && health.open_repair_cost !== '';
  const hasCurrentValue = lifecycleTracked && health?.current_value != null && health.current_value !== '';

  return (
    <section className={`panel asset-card asset-health${tone ? ` is-${tone}` : ''}`} aria-label="Asset health" aria-busy={loading}>
      <header className="asset-card-head">
        <span className="asset-card-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
            <path d="M12 20s-7-4.4-7-9a4 4 0 0 1 7-2 4 4 0 0 1 7 2c0 4.6-7 9-7 9z" />
          </svg>
        </span>
        <div>
          <p className="asset-card-kicker">Health</p>
          <h2>Asset health</h2>
        </div>
      </header>

      {loading && !health ? <p className="muted">Loading…</p> : null}

      {!loading && error && !health ? (
        <div className="health-fallback">
          <p className="muted">Unable to load health information.</p>
          <button type="button" className="btn compact" onClick={onRetry}>
            Retry
          </button>
        </div>
      ) : null}

      {health ? (
        <>
          <div className="health-status">
            <StatusBadge status={health.status} />
            <p className="health-summary">{health.summary}</p>
          </div>
          {health.reasons.length > 0 ? (
            <ul className="health-reasons">
              {health.reasons.map((reason) => (
                <li key={reason}>{reason}</li>
              ))}
            </ul>
          ) : null}
          {missingData.length > 0 ? (
            <div className="health-gaps">
              <p className="health-gaps-title">Some checks could not run</p>
              <ul aria-label="Checks that could not run">
                {missingData.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </div>
          ) : null}
          {health.status !== 'OUT_OF_SERVICE' && !lifecycleTracked ? (
            <p className="health-note">
              Lifecycle is not tracked for this asset type, so age, expected life and current value are not checked.
            </p>
          ) : null}
          <dl className="snapshot-grid">
            <HealthFact label="Total Repair Cost">
              {repairCostLabel(health)}
              {costNote ? <span className="snapshot-sub">{costNote}</span> : null}
            </HealthFact>
            <HealthFact label="Total No. Of Repairs">{health.repair_count}</HealthFact>
            <HealthFact label="Repairs (last 12 months)">{health.recent_repair_count ?? 0}</HealthFact>
            {hasOpenRepairCost ? (
              <HealthFact label="Open repair cost (estimate)">
                {formatInr(health.open_repair_cost)}
                <span className="snapshot-sub">Not used in health checks</span>
              </HealthFact>
            ) : null}
            {hasCurrentValue ? (
              <HealthFact label="Current value">
                {formatInr(health.current_value)}
                <span className="snapshot-sub">Straight-line, 5% residual</span>
              </HealthFact>
            ) : null}
            {showAge ? (
              <>
                <HealthFact label="Asset age">{ageLabel}</HealthFact>
                <HealthFact label="Age source">{sourceLabel}</HealthFact>
                {lifeLabel ? <HealthFact label="Expected life">{lifeLabel}</HealthFact> : null}
              </>
            ) : null}
          </dl>
        </>
      ) : null}
    </section>
  );
}
