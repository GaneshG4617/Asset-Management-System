import { useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import type { ModuleKey } from '../types';
import BrandLogo from './BrandLogo';
import SilentRefreshHost from '../refresh/SilentRefreshHost';

const links: { to: string; label: string; end?: boolean; module?: ModuleKey }[] = [
  { to: '/', label: 'Dashboard', end: true, module: 'dashboard' },
  { to: '/employees', label: 'Employees', module: 'employees' },
  { to: '/vendors', label: 'Vendors', module: 'vendors' },
  { to: '/assets', label: 'Assets', module: 'assets' },
  { to: '/software', label: 'Software', module: 'software' },
  { to: '/assignments', label: 'Assignments', module: 'assignments' },
  { to: '/repairs', label: 'Repairs', module: 'repairs' },
  { to: '/returns', label: 'Returns', module: 'returns' },
  { to: '/reports', label: 'Reports', module: 'reports' },
  { to: '/settings', label: 'Settings' },
];

function IconMenu() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" aria-hidden="true">
      <path d="M4 7h16M4 12h16M4 17h16" />
    </svg>
  );
}

export default function Layout() {
  const { logout, canRead } = useAuth();
  const navigate = useNavigate();
  const visible = links.filter((link) => !link.module || canRead(link.module));
  const [sidebarOpen, setSidebarOpen] = useState(() => {
    const stored = localStorage.getItem('ams-sidebar');
    if (stored === 'hidden') return false;
    if (stored === 'open') return true;
    return window.innerWidth > 860;
  });

  function setOpen(next: boolean) {
    setSidebarOpen(next);
    localStorage.setItem('ams-sidebar', next ? 'open' : 'hidden');
  }

  function onNavClick() {
    if (window.innerWidth <= 860) setSidebarOpen(false);
  }

  return (
    <div className={`app-shell${sidebarOpen ? '' : ' is-collapsed'}`}>
      <SilentRefreshHost />
      <aside className="sidebar">
        <div className="brand">
          <BrandLogo size={38} />
          <div>
            <strong>Asset Management</strong>
            <small>Lifecycle Tracking</small>
          </div>
          <button
            type="button"
            className="sidebar-toggle"
            aria-label="Hide sidebar"
            aria-expanded={sidebarOpen}
            onClick={() => setOpen(false)}
          >
            <IconMenu />
          </button>
        </div>
        <nav>
          {visible.map((link) => (
            <NavLink
              key={link.to}
              to={link.to}
              end={link.end}
              className={({ isActive }) => (isActive ? 'nav-link active' : 'nav-link')}
              onClick={onNavClick}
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
      {sidebarOpen ? (
        <button
          type="button"
          className="sidebar-backdrop"
          aria-label="Close menu"
          onClick={() => setSidebarOpen(false)}
        />
      ) : null}
      <main className="main">
        <Outlet />
      </main>
      {!sidebarOpen ? (
        <button
          type="button"
          className="sidebar-fab"
          aria-label="Show sidebar"
          onClick={() => setOpen(true)}
        >
          <IconMenu />
        </button>
      ) : null}
    </div>
  );
}
