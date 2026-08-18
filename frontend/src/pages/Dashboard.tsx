import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import { formatAssetTypeName } from '../format';
import StatusBadge from '../components/StatusBadge';
import { IconAssign, IconAudit, IconInventory, IconLifecycle, IconRepair } from '../components/login/icons';
import type { DashboardData, ModuleKey } from '../types';

function IconCheck() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M20 7.5 9.75 17.2 4.5 12.2" />
    </svg>
  );
}

function IconDump() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M4 7h16M9 7V5a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2M7 7l1 13h8l1-13" />
    </svg>
  );
}

const STATS: {
  key: string;
  label: string;
  icon: ReactNode;
  href: string;
}[] = [
  { key: 'TOTAL', label: 'Total assets', icon: <IconInventory />, href: '/assets' },
  { key: 'AVAILABLE', label: 'Available', icon: <IconCheck />, href: '/assets?status=AVAILABLE' },
  { key: 'ASSIGNED', label: 'Assigned', icon: <IconAssign />, href: '/assets?status=ASSIGNED' },
  { key: 'UNDER_REPAIR', label: 'Under repair', icon: <IconRepair />, href: '/assets?status=UNDER_REPAIR' },
  { key: 'DUMPED', label: 'Dumped', icon: <IconDump />, href: '/assets?status=DUMPED' },
];

function relativeTime(iso: string) {
  const delta = Date.now() - new Date(iso).getTime();
  const minutes = Math.max(0, Math.floor(delta / 60000));
  if (minutes < 1) return 'Just now';
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  if (days < 7) return `${days}d ago`;
  return new Date(iso).toLocaleDateString();
}

export default function Dashboard() {
  const { canRead, canWrite } = useAuth();
  const [data, setData] = useState<DashboardData | null>(null);
  const [error, setError] = useState('');
  const [showEmptyTypes, setShowEmptyTypes] = useState(false);
  const canOpenAssets = canRead('assets');

  useEffect(() => {
    api<DashboardData>('/api/dashboard')
      .then(setData)
      .catch((e) => setError(e.message));
  }, []);

  const counts = useMemo(() => {
    const map = Object.fromEntries((data?.by_status || []).map((s) => [s.status, s.count]));
    return {
      TOTAL: data?.total_assets ?? 0,
      AVAILABLE: map.AVAILABLE || 0,
      ASSIGNED: map.ASSIGNED || 0,
      UNDER_REPAIR: map.UNDER_REPAIR || 0,
      DUMPED: map.DUMPED || 0,
    };
  }, [data]);

  const typeGroups = useMemo(() => {
    const featuredCodes = ['LAPTOP', 'DESKTOP'];
    const featured = featuredCodes.map((code) => {
      const match = data?.by_type.find((t) => t.type_code === code);
      return match ?? { type_code: code, type_name: code === 'LAPTOP' ? 'Laptop' : 'Desktop', count: 0 };
    });
    const rest = (data?.by_type || []).filter((t) => !featuredCodes.includes(t.type_code));
    return {
      featured,
      withCount: rest.filter((t) => t.count > 0),
      empty: rest.filter((t) => t.count === 0),
    };
  }, [data]);

  const typeRows = [...typeGroups.featured, ...typeGroups.withCount, ...(showEmptyTypes ? typeGroups.empty : [])];
  const maxTypeCount = Math.max(1, ...typeRows.map((t) => t.count));

  const quickLinks: { to: string; label: string; hint: string; icon: ReactNode; module: ModuleKey }[] = [
    {
      to: canWrite('assets') ? '/assets/new' : '/assets',
      label: canWrite('assets') ? 'Add asset' : 'Assets',
      hint: canWrite('assets') ? 'Register a new item' : 'Browse inventory',
      icon: <IconInventory />,
      module: 'assets',
    },
    { to: '/assignments', label: 'Assignments', hint: 'Issue to employees', icon: <IconAssign />, module: 'assignments' },
    { to: '/repairs', label: 'Repairs', hint: 'Track service work', icon: <IconRepair />, module: 'repairs' },
    { to: '/returns', label: 'Returns', hint: 'Take items back', icon: <IconLifecycle />, module: 'returns' },
    { to: '/reports', label: 'Reports', hint: 'Export records', icon: <IconAudit />, module: 'reports' },
  ];
  const visibleQuick = quickLinks.filter((link) => canRead(link.module));

  return (
    <div className="dashboard">
      <header className="dash-intro">
        <h1>Dashboard</h1>
      </header>

      {error ? <div className="alert error">{error}</div> : null}

      <section className="dash-stats" aria-label="Asset status">
        {STATS.map((item) => {
          const className = 'dash-stat';
          const inner = (
            <>
              <span className="dash-stat-top">
                <span className="dash-stat-icon">{item.icon}</span>
                <span className="dash-stat-label">{item.label}</span>
              </span>
              <strong>{data ? counts[item.key as keyof typeof counts] : '—'}</strong>
            </>
          );
          return canOpenAssets ? (
            <Link className={className} to={item.href} key={item.key}>
              {inner}
            </Link>
          ) : (
            <article className={className} key={item.key}>
              {inner}
            </article>
          );
        })}
      </section>

      {visibleQuick.length > 0 ? (
        <section className="dash-quick-block">
          <header className="dash-quick-head">
            <h2>Quick access</h2>
          </header>
          <nav className="dash-quick" aria-label="Quick access">
            {visibleQuick.map((link) => (
              <Link to={link.to} key={link.to}>
                <span className="dash-quick-icon">{link.icon}</span>
                <span>
                  <strong>{link.label}</strong>
                  <small>{link.hint}</small>
                </span>
              </Link>
            ))}
          </nav>
        </section>
      ) : null}

      <section className="dash-panels">
        <article className="dash-card">
          <header className="dash-card-head">
            <span className="dash-kicker">
              <IconInventory />
              Catalogue
            </span>
            <h2>Asset types</h2>
          </header>
          {!data ? (
            <p className="muted">Loading…</p>
          ) : (
            <>
              <ul className="dash-types">
                {typeRows.map((t) => (
                  <li key={t.type_code}>
                    <div className="dash-type-row">
                      <span>{formatAssetTypeName(t.type_name)}</span>
                      <em>{t.count}</em>
                    </div>
                    <div className="dash-type-bar">
                      <span style={{ width: `${t.count ? Math.max(10, (t.count / maxTypeCount) * 100) : 0}%` }} />
                    </div>
                  </li>
                ))}
              </ul>
              {typeGroups.empty.length > 0 ? (
                <button type="button" className="dash-more" onClick={() => setShowEmptyTypes((v) => !v)}>
                  {showEmptyTypes ? 'Hide empty types' : `Show ${typeGroups.empty.length} empty types`}
                </button>
              ) : null}
            </>
          )}
        </article>

        <article className="dash-card">
          <header className="dash-card-head">
            <span className="dash-kicker">
              <IconAudit />
              Timeline
            </span>
            <h2>Recent activity</h2>
          </header>
          {!data ? (
            <p className="muted">Loading…</p>
          ) : data.recent_activity.length === 0 ? (
            <p className="muted">No activity yet.</p>
          ) : (
            <ul className="dash-feed">
              {data.recent_activity.map((a) => (
                <li key={a.id}>
                  <div>
                    <div className="dash-feed-top">
                      <strong>
                        {a.brand} {a.model}
                      </strong>
                      <Link to={`/assets/${a.asset_id}`}>
                        <code>{a.asset_code}</code>
                      </Link>
                    </div>
                    <p>{a.description}</p>
                    <time dateTime={a.timestamp}>{relativeTime(a.timestamp)}</time>
                  </div>
                  <StatusBadge status={a.action} />
                </li>
              ))}
            </ul>
          )}
        </article>
      </section>
    </div>
  );
}
