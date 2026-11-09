import { Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider, useAuth } from './auth/AuthContext';
import { canRead, canWrite, firstReadablePath } from './auth/access';
import Layout from './components/Layout';
import AssetDetail from './pages/AssetDetail';
import AssetForm from './pages/AssetForm';
import Assets from './pages/Assets';
import Assignments from './pages/Assignments';
import Dashboard from './pages/Dashboard';
import EmployeeDetail from './pages/EmployeeDetail';
import Employees from './pages/Employees';
import Login from './pages/Login';
import Repairs from './pages/Repairs';
import Reports from './pages/Reports';
import Returns from './pages/Returns';
import Settings from './pages/Settings';
import Software from './pages/Software';
import SoftwareDetail from './pages/SoftwareDetail';
import SoftwareForm from './pages/SoftwareForm';
import VendorDetail from './pages/VendorDetail';
import Vendors from './pages/Vendors';
import type { ModuleKey } from './types';

function Protected({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) return <div className="boot">Loading…</div>;
  if (!user) return <Navigate to="/login" replace />;
  return children;
}

function ModuleRoute({
  module,
  write,
  children,
}: {
  module: ModuleKey;
  write?: boolean;
  children: React.ReactNode;
}) {
  const { user } = useAuth();
  const allowed = write ? canWrite(user, module) : canRead(user, module);
  if (!allowed) return <Navigate to={firstReadablePath(user)} replace />;
  return children;
}

function HomeRoute() {
  const { user } = useAuth();
  if (!canRead(user, 'dashboard')) return <Navigate to={firstReadablePath(user)} replace />;
  return <Dashboard />;
}

export default function App() {
  return (
    <AuthProvider>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route
          path="/"
          element={
            <Protected>
              <Layout />
            </Protected>
          }
        >
          <Route index element={<HomeRoute />} />
          <Route
            path="employees"
            element={
              <ModuleRoute module="employees">
                <Employees />
              </ModuleRoute>
            }
          />
          <Route
            path="employees/:id"
            element={
              <ModuleRoute module="employees">
                <EmployeeDetail />
              </ModuleRoute>
            }
          />
          <Route
            path="vendors"
            element={
              <ModuleRoute module="vendors">
                <Vendors />
              </ModuleRoute>
            }
          />
          <Route
            path="vendors/:id"
            element={
              <ModuleRoute module="vendors">
                <VendorDetail />
              </ModuleRoute>
            }
          />
          <Route
            path="assets"
            element={
              <ModuleRoute module="assets">
                <Assets />
              </ModuleRoute>
            }
          />
          <Route
            path="assets/new"
            element={
              <ModuleRoute module="assets" write>
                <AssetForm />
              </ModuleRoute>
            }
          />
          <Route
            path="assets/:id/edit"
            element={
              <ModuleRoute module="assets" write>
                <AssetForm />
              </ModuleRoute>
            }
          />
          <Route
            path="assets/:id"
            element={
              <ModuleRoute module="assets">
                <AssetDetail />
              </ModuleRoute>
            }
          />
          <Route
            path="software"
            element={
              <ModuleRoute module="software">
                <Software />
              </ModuleRoute>
            }
          />
          <Route
            path="software/new"
            element={
              <ModuleRoute module="software" write>
                <SoftwareForm />
              </ModuleRoute>
            }
          />
          <Route
            path="software/:id/edit"
            element={
              <ModuleRoute module="software" write>
                <SoftwareForm />
              </ModuleRoute>
            }
          />
          <Route
            path="software/:id"
            element={
              <ModuleRoute module="software">
                <SoftwareDetail />
              </ModuleRoute>
            }
          />
          <Route
            path="assignments"
            element={
              <ModuleRoute module="assignments">
                <Assignments />
              </ModuleRoute>
            }
          />
          <Route
            path="repairs"
            element={
              <ModuleRoute module="repairs">
                <Repairs />
              </ModuleRoute>
            }
          />
          <Route
            path="returns"
            element={
              <ModuleRoute module="returns">
                <Returns />
              </ModuleRoute>
            }
          />
          <Route
            path="reports"
            element={
              <ModuleRoute module="reports">
                <Reports />
              </ModuleRoute>
            }
          />
          <Route path="settings" element={<Settings />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AuthProvider>
  );
}
