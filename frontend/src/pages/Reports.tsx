import { useState } from 'react';
import { api } from '../api/client';
import PageHeader from '../components/PageHeader';

const REPORTS = [
  {
    key: 'complete-assets',
    title: 'Complete Asset Report',
    description: 'All assets with type, vendor, status, and current employee',
  },
  {
    key: 'employee-assets',
    title: 'Employee Asset Report',
    description: 'Currently assigned assets by employee',
  },
  {
    key: 'vendor-assets',
    title: 'Vendor Asset Report',
    description: 'Assets grouped by purchase vendor and cost',
  },
  {
    key: 'repairs',
    title: 'Repair Report',
    description: 'Repair tickets with problem, cost, and status',
  },
  {
    key: 'dumped',
    title: 'Dumped Asset Report',
    description: 'Disposed assets with dump reason',
  },
] as const;

export default function Reports() {
  const [active, setActive] = useState<(typeof REPORTS)[number]['key']>('complete-assets');
  const [rows, setRows] = useState<Record<string, string>[]>([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  async function load(key: (typeof REPORTS)[number]['key']) {
    setActive(key);
    setLoading(true);
    setError('');
    try {
      const data = await api<Record<string, string>[]>(`/api/reports/${key}`);
      setRows(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed');
      setRows([]);
    } finally {
      setLoading(false);
    }
  }

  function downloadCsv() {
    void (async () => {
      try {
        const blob = await api<Blob>(`/api/reports/${active}?format=csv`);
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `${active}.csv`;
        a.click();
        URL.revokeObjectURL(url);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'CSV download failed');
      }
    })();
  }

  const columns = rows[0] ? Object.keys(rows[0]) : [];

  return (
    <div>
      <PageHeader title="Reports" subtitle="Five core operational reports" />
      {error ? <div className="alert error">{error}</div> : null}

      <div className="report-grid">
        {REPORTS.map((r) => (
          <button
            key={r.key}
            type="button"
            className={`report-card ${active === r.key ? 'active' : ''}`}
            onClick={() => void load(r.key)}
          >
            <strong>{r.title}</strong>
            <span>{r.description}</span>
          </button>
        ))}
      </div>

      <section className="panel">
        <div className="panel-toolbar">
          <h2>{REPORTS.find((r) => r.key === active)?.title}</h2>
          <div className="page-actions">
            <button type="button" className="btn" onClick={() => void load(active)}>
              Refresh
            </button>
            <button type="button" className="btn primary" onClick={downloadCsv} disabled={!rows.length}>
              Export CSV
            </button>
          </div>
        </div>
        {loading ? (
          <p className="muted">Loading…</p>
        ) : rows.length === 0 ? (
          <p className="muted">Select a report or no rows available.</p>
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  {columns.map((c) => (
                    <th key={c}>{c.replaceAll('_', ' ')}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((row, idx) => (
                  <tr key={idx}>
                    {columns.map((c) => (
                      <td key={c}>{row[c] ?? '—'}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
