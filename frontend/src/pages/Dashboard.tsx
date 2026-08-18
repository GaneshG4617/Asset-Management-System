import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import { formatAssetTypeName } from '../format';
import PageHeader from '../components/PageHeader';
import StatusBadge from '../components/StatusBadge';
import type { DashboardData } from '../types';

const STATUS_ORDER = ['AVAILABLE', 'ASSIGNED', 'UNDER_REPAIR', 'DUMPED', 'LOST'];

export default function Dashboard() {
  const [data, setData] = useState<DashboardData | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api<DashboardData>('/api/dashboard')
      .then(setData)
      .catch((e) => setError(e.message));
  }, []);

  const statusMap = Object.fromEntries((data?.by_status || []).map((s) => [s.status, s.count]));
  const featuredTypes = [
    { type_code: 'LAPTOP', type_name: 'Laptop' },
    { type_code: 'DESKTOP', type_name: 'Desktop' },
  ];
  const typeRows = data
    ? [
        ...featuredTypes.map((featured) => {
          const match = data.by_type.find((t) => t.type_code === featured.type_code);
          return match ?? { ...featured, count: 0 };
        }),
        ...data.by_type.filter((t) => t.type_code !== 'LAPTOP' && t.type_code !== 'DESKTOP'),
      ]
    : [];

  return (
    <div>
      <PageHeader title="Dashboard" subtitle="Current state of all assets" />
      {error ? <div className="alert error">{error}</div> : null}
      {!data ? (
        <p className="muted">Loading…</p>
      ) : (
        <>
          <div className="stat-grid">
            <div className="stat-card hero-stat">
              <span>Total Assets</span>
              <strong>{data.total_assets}</strong>
            </div>
            {STATUS_ORDER.map((status) => (
              <div className="stat-card" key={status}>
                <span>{status.replaceAll('_', ' ')}</span>
                <strong>{statusMap[status] || 0}</strong>
              </div>
            ))}
          </div>

          <div className="two-col">
            <section className="panel">
              <h2>Asset types</h2>
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Type</th>
                      <th>Count</th>
                    </tr>
                  </thead>
                  <tbody>
                    {typeRows.map((t) => (
                      <tr
                        key={t.type_code}
                        className={
                          t.type_code === 'LAPTOP' || t.type_code === 'DESKTOP' ? 'row-featured' : undefined
                        }
                      >
                        <td>{formatAssetTypeName(t.type_name)}</td>
                        <td>{t.count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            <section className="panel">
              <h2>Recent activity</h2>
              {data.recent_activity.length === 0 ? (
                <p className="muted">No activity yet.</p>
              ) : (
                <ul className="activity-list">
                  {data.recent_activity.map((a) => (
                    <li key={a.id}>
                      <div>
                        <strong>
                          {a.brand} {a.model}
                        </strong>{' '}
                        <Link to={`/assets/${a.asset_id}`}>
                          <code>{a.asset_code}</code>
                        </Link>
                        <div className="muted">{a.description}</div>
                      </div>
                      <StatusBadge status={a.action} />
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        </>
      )}
    </div>
  );
}
