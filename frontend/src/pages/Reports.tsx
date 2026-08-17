import { useEffect, useState } from 'react';
import { api } from '../api/client';
import PageHeader from '../components/PageHeader';

const REPORTS = [
  {
    key: 'complete-assets',
    tab: 'All assets',
    title: 'Complete Asset Report',
    description: 'All assets with type, vendor, status, and current employee',
  },
  {
    key: 'employee-assets',
    tab: 'By employee',
    title: 'Employee Asset Report',
    description: 'Currently assigned assets by employee',
  },
  {
    key: 'vendor-assets',
    tab: 'By vendor',
    title: 'Vendor Asset Report',
    description: 'Assets grouped by purchase vendor and cost',
  },
  {
    key: 'repairs',
    tab: 'Repairs',
    title: 'Repair Report',
    description: 'Repair tickets with problem, cost, and status',
  },
  {
    key: 'dumped',
    tab: 'Dumped',
    title: 'Dumped Asset Report',
    description: 'Disposed assets with dump reason',
  },
] as const;

type ReportKey = (typeof REPORTS)[number]['key'];

export default function Reports() {
  const [active, setActive] = useState<ReportKey>('complete-assets');
  const [rows, setRows] = useState<Record<string, string>[]>([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [downloadOpen, setDownloadOpen] = useState(false);
  const [downloading, setDownloading] = useState(false);

  async function load(key: ReportKey) {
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

  useEffect(() => {
    void load('complete-assets');
  }, []);

  async function download(format: 'xlsx' | 'pdf') {
    setDownloadOpen(false);
    setDownloading(true);
    setError('');
    try {
      const blob = await api<Blob>(`/api/reports/${active}?format=${format}`);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${active.replaceAll('-', '_')}.${format}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Download failed');
    } finally {
      setDownloading(false);
    }
  }

  const current = REPORTS.find((r) => r.key === active);
  const columns = rows[0] ? Object.keys(rows[0]) : [];

  return (
    <div>
      <PageHeader title="Reports" subtitle="Operational reports you can view and download" />
      {error ? <div className="alert error">{error}</div> : null}

      <div className="report-tabs" role="tablist" aria-label="Report type">
        {REPORTS.map((r) => (
          <button
            key={r.key}
            type="button"
            role="tab"
            aria-selected={active === r.key}
            className={active === r.key ? 'active' : ''}
            onClick={() => void load(r.key)}
          >
            {r.tab}
          </button>
        ))}
      </div>

      <section className="panel">
        <div className="panel-toolbar">
          <div>
            <h2>{current?.title}</h2>
            <p className="muted">{current?.description}</p>
          </div>
          <div className="page-actions">
            <button type="button" className="btn" onClick={() => void load(active)} disabled={loading}>
              Refresh
            </button>
            <button
              type="button"
              className="btn primary"
              onClick={() => setDownloadOpen(true)}
              disabled={!rows.length || downloading || loading}
            >
              {downloading ? 'Downloading…' : 'Download'}
            </button>
          </div>
        </div>
        {loading ? (
          <p className="report-empty">Loading report…</p>
        ) : rows.length === 0 ? (
          <p className="report-empty">No rows in this report yet.</p>
        ) : (
          <>
            <p className="hint">{rows.length} {rows.length === 1 ? 'row' : 'rows'}</p>
            <div className="table-scroll report-table">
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
          </>
        )}
      </section>

      {downloadOpen ? (
        <div className="modal-backdrop" onClick={() => setDownloadOpen(false)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <h3>Download report</h3>
            <p className="muted">Choose a file format for {current?.title}.</p>
            <div className="form-actions">
              <button type="button" className="btn" onClick={() => setDownloadOpen(false)}>
                Cancel
              </button>
              <button type="button" className="btn primary" onClick={() => void download('xlsx')}>
                Excel
              </button>
              <button type="button" className="btn primary" onClick={() => void download('pdf')}>
                PDF
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
