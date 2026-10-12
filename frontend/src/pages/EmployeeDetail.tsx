import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { api } from '../api/client';
import PageHeader from '../components/PageHeader';
import StatusBadge from '../components/StatusBadge';
import { assignedAssetTypeName, formatBrandModel, formatDisplayDate } from '../format';
import { useSilentRefresh } from '../refresh/useSilentRefresh';
import type { EmployeeDetail as EmployeeDetailType } from '../types';
import ModuleLink from '../components/ModuleLink';

export default function EmployeeDetail() {
  const { id } = useParams();
  const [emp, setEmp] = useState<EmployeeDetailType | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api<EmployeeDetailType>(`/api/employees/${id}`)
      .then(setEmp)
      .catch((e) => setError(e.message));
  }, [id]);

  useSilentRefresh(() => {
    if (!id) return;
    return api<EmployeeDetailType>(`/api/employees/${id}`)
      .then((next) => {
        setEmp(next);
        setError('');
      })
      .catch(() => undefined);
  });

  if (error) return <div className="alert error">{error}</div>;
  if (!emp) return <p className="muted">Loading…</p>;

  return (
    <div>
      <PageHeader
        title={emp.name}
        subtitle={`${emp.employee_code} · ${emp.department} · ${emp.designation}`}
        actions={
          <Link className="btn" to="/employees">
            Back
          </Link>
        }
      />
      <div className="employee-detail">
        <section className="panel employee-profile">
          <h2>Profile</h2>
          <dl className="detail-list">
            <div>
              <dt>Email</dt>
              <dd>{emp.email}</dd>
            </div>
            <div>
              <dt>Location</dt>
              <dd>{emp.location}</dd>
            </div>
            <div>
              <dt>Joining date</dt>
              <dd>{formatDisplayDate(emp.joining_date)}</dd>
            </div>
            <div>
              <dt>Status</dt>
              <dd>
                <StatusBadge status={emp.status} />
              </dd>
            </div>
          </dl>
        </section>
        <section className="panel">
          <h2>Assigned assets</h2>
          {emp.assigned_assets.length === 0 ? (
            <p className="muted">No assets currently assigned.</p>
          ) : (
            <table className="employee-assets-table">
              <thead>
                <tr>
                  <th>Asset</th>
                  <th>Assigned as</th>
                  <th>Assigned</th>
                </tr>
              </thead>
              <tbody>
                {emp.assigned_assets.map((a) => (
                  <tr key={a.asset_id}>
                    <td>
                      <ModuleLink module="assets" to={`/assets/${a.asset_id}`}>{a.asset_code}</ModuleLink>
                      <div className="muted">
                        {[assignedAssetTypeName(a), formatBrandModel(a.brand, a.model)]
                          .filter(Boolean)
                          .join(' · ')}
                      </div>
                    </td>
                    <td>
                      <span className={`assignment-kind ${a.team_department ? 'is-team' : 'is-personal'}`}>
                        {a.team_department ? `Team ${a.team_department}` : 'Employee only'}
                      </span>
                    </td>
                    <td>{formatDisplayDate(a.assigned_date)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      </div>
    </div>
  );
}
