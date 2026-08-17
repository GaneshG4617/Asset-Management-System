import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import type { ModuleKey } from '../types';
import BrandLogo from './BrandLogo';

const links: { to: string; label: string; end?: boolean; module?: ModuleKey }[] = [
  { to: '/', label: 'Dashboard', end: true, module: 'dashboard' },
  { to: '/employees', label: 'Employees', module: 'employees' },
  { to: '/vendors', label: 'Vendors', module: 'vendors' },
  { to: '/assets', label: 'Assets', module: 'assets' },
  { to: '/assignments', label: 'Assignments', module: 'assignments' },
  { to: '/repairs', label: 'Repairs', module: 'repairs' },
  { to: '/returns', label: 'Returns', module: 'returns' },
  { to: '/reports', label: 'Reports', module: 'reports' },
  { to: '/settings', label: 'Settings' },
];

export default function Layout() {
  const { logout, canRead } = useAuth();
  const navigate = useNavigate();
  const visible = links.filter((link) => !link.module || canRead(link.module));

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <BrandLogo size={38} />
          <div>
            <strong>Asset Management</strong>
            <small>Lifecycle Tracking</small>
          </div>
        </div>
        <nav>
          {visible.map((link) => (
            <NavLink
              key={link.to}
              to={link.to}
              end={link.end}
              className={({ isActive }) => (isActive ? 'nav-link active' : 'nav-link')}
            >
              {link.label}
            </NavLink>
          ))}
        </nav>
        <button
          type="button"
          className="logout-btn"
          onClick={() => {
            logout();
            navigate('/login');
          }}
        >
          Log out
        </button>
      </aside>
      <main className="main">
        <Outlet />
      </main>
    </div>
  );
}
