import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { Link, useParams } from 'react-router-dom';
import { api } from '../api/client';
import { useAuth } from '../auth/AuthContext';
import { formatAssetTypeName } from '../format';
import AssignmentTarget, { sameDepartment, type AssignmentKind } from '../components/AssignmentTarget';
import PageHeader from '../components/PageHeader';
import StatusBadge from '../components/StatusBadge';
import type { AssetDetail as AssetDetailType, Employee } from '../types';

type Modal = 'return' | 'reassign' | 'repair' | 'dump' | null;

export default function AssetDetail() {
  const { id } = useParams();
  const { canRead, canWrite } = useAuth();
  const [asset, setAsset] = useState<AssetDetailType | null>(null);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [error, setError] = useState('');
  const [modal, setModal] = useState<Modal>(null);
  const [busy, setBusy] = useState(false);
  const [newEmployeeId, setNewEmployeeId] = useState('');
  const [kind, setKind] = useState<AssignmentKind>('employee');
  const [teamDepartment, setTeamDepartment] = useState('');
  const [memberIds, setMemberIds] = useState<string[]>([]);
  const [editMembers, setEditMembers] = useState(false);
  const [savingMembers, setSavingMembers] = useState(false);

  const teamEmployees = useMemo(
    () =>
      employees.filter(
        (e) =>
          e.status === 'Active' &&
          sameDepartment(e.department, asset?.current_assignment?.team_department),
      ),
    [employees, asset?.current_assignment?.team_department],
  );
  const allTeamSelected =
    teamEmployees.length > 0 && teamEmployees.every((emp) => memberIds.includes(String(emp.id)));
  const someTeamSelected = teamEmployees.some((emp) => memberIds.includes(String(emp.id)));

  async function load() {
    const data = await api<AssetDetailType>(`/api/assets/${id}`);
    setAsset(data);
  }

  useEffect(() => {
    const requests: Promise<unknown>[] = [load()];
    if (canRead('employees')) {
      requests.push(
        api<Employee[]>('/api/employees').then((emps) =>
          setEmployees(emps.filter((e) => e.status === 'Active')),
        ),
      );
    }
    Promise.all(requests).catch((e) => setError(e.message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  async function submitReturn(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!asset) return;
    const fd = new FormData(e.currentTarget);
    setBusy(true);
    setError('');
    try {
      await api('/api/returns', {
        method: 'POST',
        body: JSON.stringify({
          asset_id: asset.id,
          return_date: fd.get('return_date'),
          condition: fd.get('condition'),
          accessories: {
            charger: fd.get('charger') === 'on',
            bag: fd.get('bag') === 'on',
            mouse: fd.get('mouse') === 'on',
          },
          remarks: fd.get('remarks') || null,
        }),
      });
      setModal(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed');
    } finally {
      setBusy(false);
    }
  }

  async function submitReassign(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!asset) return;
    if (kind === 'employee' && !newEmployeeId) {
      setError('Please select an employee');
      return;
    }
    if (kind === 'team' && (!teamDepartment || memberIds.length === 0)) {
      setError('Select a team and at least one member');
      return;
    }
    const fd = new FormData(e.currentTarget);
    setBusy(true);
    setError('');
    try {
      await api('/api/reassign', {
        method: 'POST',
        body: JSON.stringify(
          kind === 'team'
            ? {
                asset_id: asset.id,
                kind: 'team',
                team_department: teamDepartment,
                member_ids: memberIds.map(Number).filter((id) => Number.isInteger(id) && id > 0),
                reassignment_date: fd.get('reassignment_date'),
                reason: fd.get('reason') || null,
                condition: fd.get('condition') || null,
              }
            : {
                asset_id: asset.id,
                kind: 'employee',
                new_employee_id: Number(newEmployeeId),
                reassignment_date: fd.get('reassignment_date'),
                reason: fd.get('reason') || null,
                condition: fd.get('condition') || null,
              },
        ),
      });
      setModal(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed');
    } finally {
      setBusy(false);
    }
  }

  async function saveMembers() {
    if (!asset?.current_assignment) return;
    if (memberIds.length === 0) {
      setError('Select at least one team member');
      return;
    }
    setSavingMembers(true);
    setError('');
    try {
      await api(`/api/assignments/${asset.current_assignment.id}/members`, {
        method: 'PATCH',
        body: JSON.stringify({
          member_ids: memberIds.map(Number).filter((id) => Number.isInteger(id) && id > 0),
        }),
      });
      setEditMembers(false);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed');
    } finally {
      setSavingMembers(false);
    }
  }

  async function submitRepair(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!asset) return;
    const fd = new FormData(e.currentTarget);
    setBusy(true);
    setError('');
    try {
      await api('/api/repairs', {
        method: 'POST',
        body: JSON.stringify({
          asset_id: asset.id,
          repair_date: fd.get('repair_date'),
          problem: fd.get('problem'),
          repair_vendor: fd.get('repair_vendor') || null,
          repair_cost: fd.get('repair_cost') ? Number(fd.get('repair_cost')) : null,
          remarks: fd.get('remarks') || null,
        }),
      });
      setModal(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed');
    } finally {
      setBusy(false);
    }
  }

  async function submitDump(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!asset) return;
    const fd = new FormData(e.currentTarget);
    setBusy(true);
    setError('');
    try {
      await api('/api/dump', {
        method: 'POST',
        body: JSON.stringify({
          asset_id: asset.id,
          dump_date: fd.get('dump_date'),
          reason: fd.get('reason'),
          condition: fd.get('condition') || 'Damaged',
          remarks: fd.get('remarks') || null,
        }),
      });
      setModal(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed');
    } finally {
      setBusy(false);
    }
  }

  if (!asset && !error) return <p className="muted">Loading…</p>;
  if (!asset) return <div className="alert error">{error}</div>;

  const canReturn = asset.status === 'ASSIGNED';
  const canReassign = asset.status === 'ASSIGNED';
  const canRepair = !['DUMPED', 'UNDER_REPAIR'].includes(asset.status);
  const canDump = asset.status !== 'DUMPED';
  const canAssign = asset.status === 'AVAILABLE';

  const today = new Date().toISOString().slice(0, 10);
  const specEntries = asset.specifications
    ? [
        ...Object.entries(asset.specifications).filter(
          ([k, v]) =>
            !['id', 'asset_id', 'other_details'].includes(k) &&
            v !== null &&
            v !== undefined &&
            v !== '',
        ),
        ...Object.entries(asset.specifications.other_details || {}).filter(
          ([, v]) => v !== null && v !== undefined && v !== '',
        ),
      ]
    : [];

  return (
    <div>
      <PageHeader
        title={asset.asset_code}
        subtitle={`${asset.brand} ${asset.model}`}
        actions={
          <>
            {canWrite('assets') && asset.status !== 'DUMPED' ? (
              <Link className="btn primary" to={`/assets/${asset.id}/edit`}>
                Edit details
              </Link>
            ) : null}
            <Link className="btn" to="/assets">
              Back to assets
            </Link>
          </>
        }
      />
      {error ? <div className="alert error">{error}</div> : null}

      <div className="asset-hero panel">
        <div>
          <StatusBadge status={asset.status} />
          <p>
            {asset.current_assignment
              ? asset.current_assignment.assignment_kind === 'team'
                ? `Team: ${asset.current_assignment.team_department}`
                : `Employee: ${asset.current_assignment.employee_name} (${asset.current_assignment.employee_code})`
              : 'Not currently assigned'}
          </p>
        </div>
        <div className="action-row">
          {canAssign && canWrite('assignments') ? (
            <Link className="btn primary" to={`/assignments?asset_id=${asset.id}`}>
              Assign
            </Link>
          ) : null}
          {canReturn && canWrite('returns') ? (
            <button type="button" className="btn" onClick={() => setModal('return')}>
              Return
            </button>
          ) : null}
          {canReassign && canWrite('assignments') ? (
            <button type="button" className="btn" onClick={() => {
              setNewEmployeeId('');
              setKind('employee');
              setTeamDepartment('');
              setMemberIds([]);
              setModal('reassign');
            }}>
              Reassign
            </button>
          ) : null}
          {canRepair && canWrite('repairs') ? (
            <button type="button" className="btn primary" onClick={() => setModal('repair')}>
              Repair
            </button>
          ) : null}
          {canDump && canWrite('assets') ? (
            <button type="button" className="btn danger" onClick={() => setModal('dump')}>
              Dump
            </button>
          ) : null}
        </div>
      </div>

      <div className="two-col">
        <section className="panel">
          <h2>Basic information</h2>
          <dl className="detail-list">
            <div>
              <dt>Type</dt>
              <dd>{formatAssetTypeName(asset.asset_type.name)}</dd>
            </div>
            <div>
              <dt>Serial</dt>
              <dd>{asset.serial_number}</dd>
            </div>
            <div>
              <dt>Vendor</dt>
              <dd>{asset.vendor_name || '—'}</dd>
            </div>
            <div>
              <dt>Purchase</dt>
              <dd>
                {asset.purchase_date || '—'}
                {asset.purchase_cost != null ? ` · ₹${asset.purchase_cost}` : ''}
              </dd>
            </div>
            <div>
              <dt>Received</dt>
              <dd>{asset.received_date || '—'}</dd>
            </div>
            <div>
              <dt>Location</dt>
              <dd>{asset.location || '—'}</dd>
            </div>
            <div>
              <dt>Condition</dt>
              <dd>{asset.condition}</dd>
            </div>
            {asset.notes ? (
              <div className="full">
                <dt>Notes</dt>
                <dd style={{ whiteSpace: 'pre-wrap' }}>{asset.notes}</dd>
              </div>
            ) : null}
          </dl>
        </section>

        <section className="panel">
          <h2>Specifications</h2>
          {specEntries.length === 0 ? (
            <p className="muted">No specifications recorded.</p>
          ) : (
            <dl className="detail-list">
              {specEntries.map(([k, v]) => (
                <div key={k}>
                  <dt>{k.replaceAll('_', ' ')}</dt>
                  <dd>{String(v)}</dd>
                </div>
              ))}
            </dl>
          )}
        </section>
      </div>

      {asset.current_assignment ? (
        <section className="panel">
          <h2>Current assignment</h2>
          {asset.current_assignment.assignment_kind === 'team' ? (
            <>
              <dl className="detail-list inline assignment-facts">
                <div>
                  <dt>Team</dt>
                  <dd>Team {asset.current_assignment.team_department}</dd>
                </div>
                <div>
                  <dt>Date</dt>
                  <dd>{asset.current_assignment.assigned_date}</dd>
                </div>
                <div>
                  <dt>Assignment</dt>
                  <dd>{asset.current_assignment.assignment_code}</dd>
                </div>
              </dl>
              {(asset.current_assignment.members || []).length > 0 && !editMembers ? (
                <div className="assignment-members">
                  <span className="field-label">
                    Members ({(asset.current_assignment.members || []).length})
                  </span>
                  <div className="member-chips">
                    {(asset.current_assignment.members || []).map((m) => (
                      <Link key={m.id} className="member-chip" to={`/employees/${m.id}`}>
                        <span className="member-option-name">{m.name}</span>
                        {m.employee_code ? (
                          <span className="member-option-code">{m.employee_code}</span>
                        ) : null}
                      </Link>
                    ))}
                  </div>
                </div>
              ) : null}
            </>
          ) : (
            <dl className="detail-list inline">
              <div>
                <dt>Employee</dt>
                <dd>
                  {asset.current_assignment.employee_id ? (
                    <Link to={`/employees/${asset.current_assignment.employee_id}`}>
                      {asset.current_assignment.employee_name}
                    </Link>
                  ) : (
                    asset.current_assignment.employee_name
                  )}
                </dd>
              </div>
              <div>
                <dt>Code</dt>
                <dd>{asset.current_assignment.employee_code}</dd>
              </div>
              <div>
                <dt>Date</dt>
                <dd>{asset.current_assignment.assigned_date}</dd>
              </div>
              <div>
                <dt>Assignment</dt>
                <dd>{asset.current_assignment.assignment_code}</dd>
              </div>
            </dl>
          )}
          {asset.current_assignment.assignment_kind === 'team' && canWrite('assignments') ? (
            editMembers ? (
              <div className="member-editor">
                <div className="member-picker">
                  {teamEmployees.length > 0 ? (
                    <label className="checkbox member-select-all">
                      <input
                        type="checkbox"
                        checked={allTeamSelected}
                        ref={(el) => {
                          if (el) el.indeterminate = someTeamSelected && !allTeamSelected;
                        }}
                        onChange={() =>
                          setMemberIds(allTeamSelected ? [] : teamEmployees.map((emp) => String(emp.id)))
                        }
                      />
                      <span className="member-option-name">Select all</span>
                    </label>
                  ) : null}
                  <div className="member-picker-list">
                    {teamEmployees.map((emp) => {
                      const id = String(emp.id);
                      const checked = memberIds.includes(id);
                      return (
                        <label key={emp.id} className="checkbox">
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() =>
                              setMemberIds(
                                checked ? memberIds.filter((item) => item !== id) : [...memberIds, id],
                              )
                            }
                          />
                          <span className="member-option-text">
                            <span className="member-option-code">{emp.employee_code}</span>
                            <span className="member-option-name">{emp.name}</span>
                          </span>
                        </label>
                      );
                    })}
                  </div>
                </div>
                <div className="form-actions">
                  <button type="button" className="btn primary" disabled={savingMembers} onClick={() => void saveMembers()}>
                    Save members
                  </button>
                  <button type="button" className="btn" onClick={() => setEditMembers(false)}>
                    Cancel
                  </button>
                </div>
              </div>
            ) : (
              <div className="form-actions">
                <button
                  type="button"
                  className="btn"
                  onClick={() => {
                    setMemberIds((asset.current_assignment?.members || []).map((m) => String(m.id)));
                    setEditMembers(true);
                  }}
                >
                  Edit members
                </button>
              </div>
            )
          ) : null}
        </section>
      ) : null}

      <section className="panel">
        <h2>Asset history</h2>
        <ul className="timeline">
          {asset.history.map((h) => (
            <li key={h.id}>
              <div className="timeline-date">
                {h.timestamp ? new Date(h.timestamp).toLocaleDateString() : '—'}
              </div>
              <div>
                <strong>{h.action.replaceAll('_', ' ')}</strong>
                <p>{h.description}</p>
                {h.performed_by ? <small className="muted">by {h.performed_by}</small> : null}
              </div>
            </li>
          ))}
        </ul>
      </section>

      {modal ? (
        <div className="modal-backdrop" onClick={() => setModal(null)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            {modal === 'return' ? (
              <form onSubmit={submitReturn}>
                <h3>Return asset</h3>
                <label>
                  Return date
                  <input name="return_date" type="date" defaultValue={today} required />
                </label>
                <label>
                  Condition
                  <select name="condition" defaultValue="Refurbished">
                    <option>Refurbished</option>
                    <option>Fair</option>
                    <option>Damaged</option>
                  </select>
                </label>
                <div className="checkbox-row">
                  <label>
                    <input name="charger" type="checkbox" defaultChecked /> Charger
                  </label>
                  <label>
                    <input name="bag" type="checkbox" /> Bag
                  </label>
                  <label>
                    <input name="mouse" type="checkbox" /> Mouse
                  </label>
                </div>
                <label>
                  Remarks
                  <textarea name="remarks" rows={3} />
                </label>
                <div className="form-actions">
                  <button type="button" className="btn" onClick={() => setModal(null)}>
                    Cancel
                  </button>
                  <button className="btn primary" disabled={busy}>
                    Confirm return
                  </button>
                </div>
              </form>
            ) : null}

            {modal === 'reassign' ? (
              <form onSubmit={submitReassign}>
                <h3>Reassign asset</h3>
                <p className="muted">
                  Current: {asset.current_assignment?.employee_name || '—'}
                </p>
                <AssignmentTarget
                  employees={employees}
                  kind={kind}
                  employeeId={newEmployeeId}
                  teamDepartment={teamDepartment}
                  memberIds={memberIds}
                  excludeEmployeeId={asset.current_assignment?.employee_id}
                  onKindChange={(next) => {
                    setKind(next);
                    setNewEmployeeId('');
                    setTeamDepartment('');
                    setMemberIds([]);
                  }}
                  onEmployeeIdChange={setNewEmployeeId}
                  onTeamDepartmentChange={setTeamDepartment}
                  onMemberIdsChange={setMemberIds}
                />
                <label>
                  Reassignment date
                  <input name="reassignment_date" type="date" defaultValue={today} required />
                </label>
                <label>
                  Reason
                  <input name="reason" placeholder="Employee Exit" />
                </label>
                <label>
                  Condition
                  <input name="condition" defaultValue={asset.condition} />
                </label>
                <div className="form-actions">
                  <button type="button" className="btn" onClick={() => setModal(null)}>
                    Cancel
                  </button>
                  <button className="btn primary" disabled={busy}>
                    Confirm reassign
                  </button>
                </div>
              </form>
            ) : null}

            {modal === 'repair' ? (
              <form onSubmit={submitRepair}>
                <h3>Send for repair</h3>
                <label>
                  Repair date
                  <input name="repair_date" type="date" defaultValue={today} required />
                </label>
                <label>
                  Problem
                  <textarea name="problem" rows={3} required />
                </label>
                <label>
                  Repair vendor
                  <input name="repair_vendor" />
                </label>
                <label>
                  Estimated cost
                  <input name="repair_cost" type="number" step="0.01" />
                </label>
                <label>
                  Remarks
                  <textarea name="remarks" rows={2} />
                </label>
                <div className="form-actions">
                  <button type="button" className="btn" onClick={() => setModal(null)}>
                    Cancel
                  </button>
                  <button className="btn primary" disabled={busy}>
                    Send to repair
                  </button>
                </div>
              </form>
            ) : null}

            {modal === 'dump' ? (
              <form onSubmit={submitDump}>
                <h3>Dump asset</h3>
                <p className="alert warning">Asset will remain in the database permanently.</p>
                <label>
                  Dump date
                  <input name="dump_date" type="date" defaultValue={today} required />
                </label>
                <label>
                  Reason
                  <input name="reason" required placeholder="Beyond Repair" />
                </label>
                <label>
                  Condition
                  <select name="condition" defaultValue="Damaged">
                    <option>Damaged</option>
                    <option>Beyond Repair</option>
                    <option>Obsolete</option>
                  </select>
                </label>
                <label>
                  Remarks
                  <textarea name="remarks" rows={2} />
                </label>
                <div className="form-actions">
                  <button type="button" className="btn" onClick={() => setModal(null)}>
                    Cancel
                  </button>
                  <button className="btn danger" disabled={busy}>
                    Confirm dump
                  </button>
                </div>
              </form>
            ) : null}
          </div>
        </div>
      ) : null}
    </div>
  );
}
