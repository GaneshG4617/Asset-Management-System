import type { SoftwareProductDetail } from '../types';
import StatusBadge from './StatusBadge';

type Level = 'critical' | 'warning' | null;

function normalize(level?: string | null): Level {
  const value = level?.toLowerCase();
  if (value === 'critical') return 'critical';
  if (value === 'warning') return 'warning';
  return null;
}

/**
 * Software health comes from the server, beside the subscription. It is separate from hardware
 * health: no repair or useful-life inputs.
 */
export default function SoftwareHealth({ product }: { product: SoftwareProductDetail }) {
  const level = normalize(product.health_level);
  const tone = level === 'critical' ? 'critical' : level === 'warning' ? 'attention' : 'healthy';
  const summary =
    level === 'critical'
      ? 'This software needs action.'
      : level === 'warning'
        ? 'This software has items to review.'
        : 'No concerns found for this software.';

  const plans = product.subscriptions.filter((sub) => sub.health_reasons.length > 0);
  const productOnly = product.health_reasons.filter(
    (reason) => !plans.some((sub) => sub.health_reasons.includes(reason)),
  );

  return (
    <section className={`panel asset-card asset-health is-${tone}`} aria-label="Software health">
      <header className="asset-card-head">
        <span className="asset-card-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
            <path d="M12 20s-7-4.4-7-9a4 4 0 0 1 7-2 4 4 0 0 1 7 2c0 4.6-7 9-7 9z" />
          </svg>
        </span>
        <div>
          <p className="asset-card-kicker">Health</p>
          <h2>Software health</h2>
        </div>
      </header>

      <div className="health-status">
        {level === 'critical' ? (
          <StatusBadge status="CRITICAL" />
        ) : level === 'warning' ? (
          <StatusBadge status="ATTENTION" label="Warning" />
        ) : (
          <StatusBadge status="HEALTHY" />
        )}
        <p className="health-summary">{summary}</p>
      </div>

      {productOnly.length > 0 ? (
        <ul className="health-reasons">
          {productOnly.map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
      ) : null}
      {plans.map((sub) => (
        <div key={sub.id} className="health-gaps">
          <p className="health-gaps-title">{sub.plan_name}</p>
          <ul aria-label={`Health notes for ${sub.plan_name}`}>
            {sub.health_reasons.map((reason) => (
              <li key={reason}>{reason}</li>
            ))}
          </ul>
        </div>
      ))}
    </section>
  );
}
