import { useMemo, useState } from 'react';
import SearchableSelect from './SearchableSelect';
import type { Employee } from '../types';

export type AssignmentKind = 'employee' | 'team';

export function normalizeDepartment(value: string) {
  return value.normalize('NFC').trim().replace(/\s+/g, ' ');
}

export function sameDepartment(left: string | null | undefined, right: string | null | undefined) {
  return normalizeDepartment(left || '').toLowerCase() === normalizeDepartment(right || '').toLowerCase();
}

export default function AssignmentTarget({
  employees,
  kind,
  employeeId,
  teamDepartment,
  memberIds,
  excludeEmployeeId,
  onKindChange,
  onEmployeeIdChange,
  onTeamDepartmentChange,
  onMemberIdsChange,
}: {
  employees: Employee[];
  kind: AssignmentKind;
  employeeId: string;
  teamDepartment: string;
  memberIds: string[];
  excludeEmployeeId?: number | null;
  onKindChange: (kind: AssignmentKind) => void;
  onEmployeeIdChange: (id: string) => void;
  onTeamDepartmentChange: (department: string) => void;
  onMemberIdsChange: (ids: string[]) => void;
}) {
  const [memberQuery, setMemberQuery] = useState('');

  const departments = useMemo(() => {
    const names = new Map<string, string>();
    for (const employee of employees) {
      if (employee.status !== 'Active') continue;
      const name = normalizeDepartment(employee.department);
      if (!name) continue;
      const key = name.toLowerCase();
      if (!names.has(key)) names.set(key, name);
    }
    return [...names.values()].sort((a, b) => a.localeCompare(b));
  }, [employees]);

  const teamMembers = useMemo(
    () => employees.filter((e) => e.status === 'Active' && sameDepartment(e.department, teamDepartment)),
    [employees, teamDepartment],
  );

  const visibleMembers = useMemo(() => {
    const q = memberQuery.trim().toLowerCase();
    if (!q) return teamMembers;
    return teamMembers.filter(
      (e) =>
        e.name.toLowerCase().includes(q) ||
        e.employee_code.toLowerCase().includes(q),
    );
  }, [teamMembers, memberQuery]);

  const visibleIds = useMemo(() => visibleMembers.map((emp) => String(emp.id)), [visibleMembers]);
  const allVisibleSelected =
    visibleIds.length > 0 && visibleIds.every((id) => memberIds.includes(id));
  const someVisibleSelected = visibleIds.some((id) => memberIds.includes(id));

  function toggleSelectAll() {
    onMemberIdsChange(
      allVisibleSelected
        ? memberIds.filter((id) => !visibleIds.includes(id))
        : [...new Set([...memberIds, ...visibleIds])],
    );
  }

  return (
    <>
      <div className="full">
        <span className="field-label">Assign to</span>
        <div className="kind-toggle" role="group" aria-label="Assign to">
          <button
            type="button"
            className={`btn${kind === 'employee' ? ' primary' : ''}`}
            onClick={() => onKindChange('employee')}
          >
            Employee
          </button>
          <button
            type="button"
            className={`btn${kind === 'team' ? ' primary' : ''}`}
            onClick={() => onKindChange('team')}
          >
            Team
          </button>
        </div>
      </div>

      {kind === 'employee' ? (
        <label>
          Employee
          <SearchableSelect
            required
            value={employeeId}
            placeholder="Select…"
            options={employees
              .filter((e) => e.id !== excludeEmployeeId)
              .map((e) => ({
                value: String(e.id),
                label: `${e.employee_code} — ${e.name}`,
              }))}
            onChange={onEmployeeIdChange}
          />
        </label>
      ) : (
        <>
          <label>
            Team
            <SearchableSelect
              required
              value={teamDepartment}
              placeholder="Select department"
              options={departments.map((dept) => ({ value: dept, label: dept }))}
              onChange={(next) => {
                onTeamDepartmentChange(next);
                onMemberIdsChange([]);
              }}
            />
          </label>
          <div className="full">
            <span className="field-label">Team members</span>
            {!teamDepartment ? (
              <p className="muted">Select a team to see its members.</p>
            ) : teamMembers.length === 0 ? (
              <p className="muted">No active employees in this team.</p>
            ) : (
              <>
                <div className="member-picker">
                  {teamMembers.length > 6 ? (
                    <div className="member-picker-bar">
                      <input
                        type="search"
                        value={memberQuery}
                        placeholder="Search members"
                        autoComplete="off"
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') e.preventDefault();
                        }}
                        onChange={(e) => setMemberQuery(e.target.value)}
                      />
                    </div>
                  ) : null}
                  {visibleMembers.length > 0 ? (
                    <label className="checkbox member-select-all">
                      <input
                        type="checkbox"
                        checked={allVisibleSelected}
                        ref={(el) => {
                          if (el) el.indeterminate = someVisibleSelected && !allVisibleSelected;
                        }}
                        onChange={toggleSelectAll}
                      />
                      <span className="member-option-name">Select all</span>
                    </label>
                  ) : null}
                  <div className="member-picker-list">
                    {visibleMembers.length === 0 ? (
                      <p className="muted">No matching members.</p>
                    ) : (
                      visibleMembers.map((emp) => {
                        const id = String(emp.id);
                        const checked = memberIds.includes(id);
                        return (
                          <label key={emp.id} className="checkbox">
                            <input
                              type="checkbox"
                              value={id}
                              checked={checked}
                              onChange={() =>
                                onMemberIdsChange(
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
                      })
                    )}
                  </div>
                </div>
                <p className="muted member-picker-meta">
                  {memberIds.length} of {teamMembers.length} selected
                </p>
              </>
            )}
          </div>
        </>
      )}
    </>
  );
}
