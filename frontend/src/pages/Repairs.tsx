import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import { assetSelectLabel } from '../format';
import PageHeader from '../components/PageHeader';
import SearchBar from '../components/SearchBar';
import SearchableSelect from '../components/SearchableSelect';
import StatusBadge from '../components/StatusBadge';
import { matchesSearch } from '../search';
import type { AssetListItem, Repair } from '../types';

export default function Repairs() {
  const { canRead, canWrite } = useAuth();
  const canEdit = canWrite('repairs');
  const [items, setItems] = useState<Repair[]>([]);
  const [assets, setAssets] = useState<AssetListItem[]>([]);
  const [error, setError] = useState('');
  const [q, setQ] = useState('');
  const [showForm, setShowForm] = useState(false);
  const [completeId, setCompleteId] = useState<number | null>(null);
  const [assetId, setAssetId] = useState('');

  async function load() {
    const [repairs, allAssets] = await Promise.all([
      api<Repair[]>('/api/repairs'),
      canRead('assets')
        ? api<AssetListItem[]>('/api/assets')
        : Promise.resolve([] as AssetListItem[]),
    ]);
    setItems(repairs);
    setAssets(allAssets.filter((a) => !['DUMPED', 'UNDER_REPAIR'].includes(a.status)));
  }

  useEffect(() => {
    void load().catch((e) => setError(e.message));
  }, []);

  const visible = useMemo(
    () =>
      items.filter((r) =>
        matchesSearch(q, [
          r.asset_code,
          r.brand,
          r.model,
          r.problem,
          r.repair_date,
          r.repair_vendor,
          r.repair_cost,
          r.repair_cost != null ? `₹${r.repair_cost}` : '',
          r.status,
        ]),
      ),
    [items, q],
  );

  async function onCreate(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    setError('');
    try {
      await api('/api/repairs', {
        method: 'POST',
        body: JSON.stringify({
          asset_id: Number(fd.get('asset_id')),
          repair_date: fd.get('repair_date'),
          problem: fd.get('problem'),
          repair_vendor: fd.get('repair_vendor') || null,
          repair_cost: fd.get('repair_cost') ? Number(fd.get('repair_cost')) : null,
          remarks: fd.get('remarks') || null,
        }),
      });
      setShowForm(false);
      setAssetId('');
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed');
    }
  }

  async function onComplete(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (completeId == null) return;
    const fd = new FormData(e.currentTarget);
    setError('');
    try {
      await api(`/api/repairs/${completeId}/complete`, {
        method: 'POST',
        body: JSON.stringify({
          returned_date: fd.get('returned_date'),
          repair_cost: fd.get('repair_cost') ? Number(fd.get('repair_cost')) : null,
          restore_to_employee: fd.get('restore_to_employee') === 'on',
          remarks: fd.get('remarks') || null,
        }),
      });
      setCompleteId(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed');
    }
  }

  const today = new Date().toISOString().slice(0, 10);

  return (
    <div>
      <PageHeader
        title="Repairs"
        subtitle="Track assets sent for repair"
        actions={
          canEdit ? (
            <button type="button" className="btn primary" onClick={() => setShowForm((v) => !v)}>
              {showForm ? 'Cancel' : 'Send for repair'}
            </button>
          ) : undefined
        }
      />
      {error ? <div className="alert error">{error}</div> : null}

      {showForm && canEdit ? (
        <form className="panel form-grid" onSubmit={onCreate}>
          <label>
            Asset
            <SearchableSelect
              required
              name="asset_id"
              value={assetId}
              placeholder="Select…"
              options={assets.map((a) => ({ value: String(a.id), label: assetSelectLabel(a) }))}
              onChange={setAssetId}
            />
          </label>
          <label>
            Repair date
            <input name="repair_date" type="date" defaultValue={today} required />
          </label>
          <label className="full">
            Problem
            <textarea name="problem" rows={3} required />
          </label>
          <label>
            Repair vendor
            <input name="repair_vendor" />
          </label>
          <label>
            Cost
            <input name="repair_cost" type="number" step="0.01" />
          </label>
          <div className="form-actions full">
            <button className="btn primary" type="submit">
              Create repair
            </button>
          </div>
        </form>
      ) : null}

      <SearchBar
        value={q}
        onChange={setQ}
        placeholder="Search asset, problem, sent, vendor, cost, status"
      />

      <section className="panel">
        <table>
          <thead>
            <tr>
              <th>Asset</th>
              <th>Problem</th>
              <th>Sent</th>
              <th>Vendor</th>
              <th>Cost</th>
              <th>Status</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {visible.length === 0 ? (
              <tr>
                <td colSpan={7} className="muted">
                  No repairs found.
                </td>
              </tr>
            ) : (
              visible.map((r) => (
                <tr key={r.id}>
                  <td>
                    <Link to={`/assets/${r.asset_id}`}>{r.asset_code}</Link>
                  </td>
                  <td>{r.problem}</td>
                  <td>{r.repair_date}</td>
                  <td>{r.repair_vendor || '—'}</td>
                  <td>{r.repair_cost != null ? `₹${r.repair_cost}` : '—'}</td>
                  <td>
                    <StatusBadge status={r.status} />
                  </td>
                  <td>
                    {canEdit && r.status !== 'Completed' ? (
                      <button type="button" className="btn" onClick={() => setCompleteId(r.id)}>
                        Complete
                      </button>
                    ) : (
                      r.returned_date || '—'
                    )}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </section>

      {completeId != null ? (
        <div className="modal-backdrop" onClick={() => setCompleteId(null)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <form onSubmit={onComplete}>
              <h3>Complete repair</h3>
              <label>
                Returned date
                <input name="returned_date" type="date" defaultValue={today} required />
              </label>
              <label>
                Final cost
                <input name="repair_cost" type="number" step="0.01" />
              </label>
              <label className="checkbox">
                <input name="restore_to_employee" type="checkbox" /> Restore to assigned employee if still open
              </label>
              <label>
                Remarks
                <textarea name="remarks" rows={2} />
              </label>
              <div className="form-actions">
                <button type="button" className="btn" onClick={() => setCompleteId(null)}>
                  Cancel
                </button>
                <button className="btn primary">Mark completed</button>
              </div>
            </form>
          </div>
        </div>
      ) : null}
    </div>
  );
}
