import { useEffect, useMemo, useState } from 'react';
import { api } from '../api/client';
import FilterMenu from '../components/FilterMenu';
import PageHeader from '../components/PageHeader';
import SearchBar from '../components/SearchBar';
import StatusBadge from '../components/StatusBadge';
import { formatAssetTypeName, isOtherAssetType } from '../format';
import { matchesSearch } from '../search';
import { useSilentRefresh } from '../refresh/useSilentRefresh';
import type { AssetType } from '../types';

function isStatusColumn(name: string) {
  return name.toLowerCase().includes('status');
}

function isMembersColumn(name: string) {
  return name.toLowerCase() === 'members';
}

const MEMBERS_PREVIEW_COUNT = 2;

function columnLabel(name: string) {
  const labels: Record<string, string> = {
    ram: 'RAM',
    ssd: 'SSD',
    generation: 'Generation',
  };
  return labels[name] ?? name.replaceAll('_', ' ');
}

const REPORTS = [
  {
    key: 'complete-assets',
    tab: 'All assets',
    title: 'Complete Asset Report',
    description: 'All assets with type, location, vendor, status, and current employee',
  },
  {
    key: 'employee-assets',
    tab: 'By employee',
    title: 'Employee Asset Report',
    description: 'Currently assigned assets by employee and location',
  },
  {
    key: 'team-assets',
    tab: 'By Team',
    title: 'Team Asset Report',
    description: 'Currently assigned assets by team and location',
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

const REPORTS_WITH_TYPE = new Set<ReportKey>([
  'complete-assets',
  'employee-assets',
  'team-assets',
  'vendor-assets',
  'dumped',
]);

function sortAssetTypes(types: AssetType[]) {
  const normal = types.filter((type) => !isOtherAssetType(type));
  const other = types.filter((type) => isOtherAssetType(type));
  normal.sort((a, b) => formatAssetTypeName(a.name).localeCompare(formatAssetTypeName(b.name)));
  return [...normal, ...other];
}

function reportQuery(key: ReportKey, format?: string) {
  const params = new URLSearchParams({ period: 'all' });
  if (format) params.set('format', format);
  return `/api/reports/${key}?${params}`;
}

export default function Reports() {
  const [active, setActive] = useState<ReportKey>('complete-assets');
  const [rows, setRows] = useState<Record<string, string>[]>([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [downloadOpen, setDownloadOpen] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [q, setQ] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const [types, setTypes] = useState<AssetType[]>([]);
  const [statusFilter, setStatusFilter] = useState('');
  const [expandedMembers, setExpandedMembers] = useState<Set<string>>(new Set());

  async function load(key: ReportKey, silent = false) {
    if (!silent) {
      setActive(key);
      if (key !== active) setQ('');
      setTypeFilter('');
      setStatusFilter('');
      setLoading(true);
      setError('');
      setExpandedMembers(new Set());
    }
    try {
      const data = await api<Record<string, string>[]>(reportQuery(key));
      setRows(data);
      if (silent) setError('');
    } catch (err) {
      if (silent) return;
      setError(err instanceof Error ? err.message : 'Failed');
      setRows([]);
    } finally {
      if (!silent) setLoading(false);
    }
  }

  function toggleMembers(rowKey: string) {
    setExpandedMembers((prev) => {
      const next = new Set(prev);
      if (next.has(rowKey)) next.delete(rowKey);
      else next.add(rowKey);
      return next;
    });
  }

  useEffect(() => {
    void load('complete-assets');
    api<AssetType[]>('/api/assets/types')
      .then((next) => setTypes(sortAssetTypes(next)))
      .catch(() => setTypes([]));
  }, []);

  useSilentRefresh(() => load(active, true));

  async function download(format: 'xlsx' | 'pdf') {
    setDownloadOpen(false);
    setDownloading(true);
    setError('');
    try {
      const blob = await api<Blob>(reportQuery(active, format));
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
  const columns = useMemo(() => (rows[0] ? Object.keys(rows[0]) : []), [rows]);
  const showTypeFilter = REPORTS_WITH_TYPE.has(active);
  const typeColumn = showTypeFilter && columns.includes('asset_type') ? 'asset_type' : '';
  const typeOptions = useMemo(() => {
    const fromCatalog = types.map((type) => ({
      value: String(type.id),
      label: formatAssetTypeName(type.name),
    }));
    const source = fromCatalog.length
      ? fromCatalog
      : [...new Set(rows.map((row) => row.asset_type).filter(Boolean))]
          .sort((a, b) => a.localeCompare(b))
          .map((name) => ({ value: name, label: name }));
    return [{ value: '', label: 'All' }, ...source];
  }, [types, rows]);
  const typeLabel = typeFilter
    ? (typeOptions.find((option) => option.value === typeFilter)?.label ?? '')
    : '';
  const statusColumn = useMemo(() => columns.find(isStatusColumn), [columns]);
  const statusOptions = useMemo(() => {
    if (!statusColumn) return [];
    const values = new Set<string>();
    for (const row of rows) {
      if (row[statusColumn]) values.add(row[statusColumn]);
    }
    return [...values].sort();
  }, [rows, statusColumn]);
  const visible = useMemo(
    () =>
      rows.filter((row) => {
        if (typeColumn && typeLabel && formatAssetTypeName(row[typeColumn]) !== typeLabel) return false;
        if (statusColumn && statusFilter && row[statusColumn] !== statusFilter) return false;
        return matchesSearch(q, columns.map((c) => row[c]));
      }),
    [rows, q, columns, typeColumn, typeLabel, statusColumn, statusFilter],
  );
  return (
    <div>
      <PageHeader title="Reports" subtitle="Operational reports you can view and download" />
      {error ? <div className="alert error">{error}</div> : null}

      <section className="panel report-panel">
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

        <div className="report-body">
          <div className="panel-toolbar">
            <div>
              <h2>{current?.title}</h2>
              <p className="muted">{current?.description}</p>
            </div>
          </div>

          <SearchBar value={q} onChange={setQ} placeholder="Search this report">
            {showTypeFilter ? (
              <FilterMenu
                label="Type"
                value={typeFilter}
                options={typeOptions}
                onChange={setTypeFilter}
                disabled={loading}
              />
            ) : null}
            {statusColumn ? (
              <FilterMenu
                label="Status"
                value={statusFilter}
                options={[
                  { value: '', label: 'All' },
                  ...statusOptions.map((s) => ({ value: s, label: s.replaceAll('_', ' ') })),
                ]}
                onChange={setStatusFilter}
                disabled={loading}
              />
            ) : null}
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
          </SearchBar>

          {loading ? (
            <p className="report-empty">Loading report…</p>
          ) : rows.length === 0 ? (
            <p className="report-empty">No rows in this report.</p>
          ) : (
            <>
              <p className="muted page-stats-count report-count">
                Showing {visible.length} of {rows.length} {rows.length === 1 ? 'row' : 'rows'}
                {q.trim() ? ` matching “${q.trim()}”` : ''}
                {typeLabel ? ` · ${typeLabel}` : ''}
                {statusFilter ? ` · ${statusFilter.replaceAll('_', ' ')}` : ''}
              </p>
              <div className="table-scroll report-table">
                <table className="table-align-center">
                  <thead>
                    <tr>
                      {columns.map((c) => (
                        <th key={c}>{columnLabel(c)}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {visible.length === 0 ? (
                      <tr>
                        <td colSpan={columns.length} className="muted">
                          No rows found.
                        </td>
                      </tr>
                    ) : (
                      visible.map((row, idx) => {
                        const rowKey = columns.map((c) => row[c]).join('||') || String(idx);
                        return (
                          <tr key={rowKey}>
                            {columns.map((c) => (
                              <td key={c}>
                                {isStatusColumn(c) && row[c] ? (
                                  <StatusBadge status={row[c]} />
                                ) : isMembersColumn(c) && row[c] ? (
                                  (() => {
                                    const names = row[c]
                                      .split(',')
                                      .map((name) => name.trim())
                                      .filter(Boolean);
                                    const expanded = expandedMembers.has(rowKey);
                                    const shown = expanded ? names : names.slice(0, MEMBERS_PREVIEW_COUNT);
                                    const remaining = names.length - shown.length;
                                    return (
                                      <span className="member-list">
                                        {shown.map((name, i) => (
                                          <span className="member-line" key={i}>
                                            {name}
                                            {i < shown.length - 1 || remaining > 0 ? ',' : ''}
                                          </span>
                                        ))}
                                        {remaining > 0 ? (
                                          <button
                                            type="button"
                                            className="member-more-link"
                                            onClick={() => toggleMembers(rowKey)}
                                          >
                                            +{remaining} more
                                          </button>
                                        ) : names.length > MEMBERS_PREVIEW_COUNT ? (
                                          <button
                                            type="button"
                                            className="member-more-link"
                                            onClick={() => toggleMembers(rowKey)}
                                          >
                                            Show less
                                          </button>
                                        ) : null}
                                      </span>
                                    );
                                  })()
                                ) : (
                                  row[c] || '—'
                                )}
                              </td>
                            ))}
                          </tr>
                        );
                      })
                    )}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </div>
      </section>

      {downloadOpen ? (
        <div className="modal-backdrop" onClick={() => setDownloadOpen(false)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <h3>Download report</h3>
            <p className="muted">
              {current?.title}. Choose Excel or PDF.
            </p>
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
