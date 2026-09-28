import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../api/client';
import type { AssetDetail as AssetDetailType } from '../types';
import AssetDetail from './AssetDetail';

vi.mock('../api/client', () => ({
  api: vi.fn(),
  downloadFile: vi.fn(),
  fetchAuthorizedBlob: vi.fn(),
  triggerBlobDownload: vi.fn(),
}));

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({
    canRead: () => true,
    canWrite: () => true,
  }),
}));

const mockedApi = vi.mocked(api);

function detail(overrides: Partial<AssetDetailType> = {}): AssetDetailType {
  return {
    id: 7,
    asset_code: 'AST-CPU-00001',
    asset_type: { id: 1, code: 'CPU', name: 'CPU' },
    vendor_id: 1,
    vendor_name: 'Tech Supplies',
    brand: 'Dell',
    model: 'Latitude 5440',
    serial_number: 'SN-AVAILABLE-001',
    purchase_date: '2025-04-10',
    purchase_cost: '80000.00',
    received_date: '2025-04-12',
    location: 'Mumbai Office',
    status: 'ASSIGNED',
    condition: 'Refurbished',
    notes: null,
    warranty_months: 12,
    warranty_expiry_date: '2026-04-10',
    warranty_status: 'ACTIVE',
    warranty_days_remaining: 40,
    attachments: [],
    specifications: {
      processor: 'Intel Core i5',
      ram: '16 GB',
    },
    repair_summary: { count: 1, total_cost: '1500.00' },
    current_assignment: {
      id: 4,
      assignment_code: 'ASN-00004',
      assignment_kind: 'employee',
      employee_id: 9,
      employee_code: 'EMP009',
      employee_name: 'Rahul Sharma',
      assigned_date: '2025-05-01',
      condition: 'Refurbished',
      remarks: null,
    },
    history: [
      {
        id: 1,
        action: 'PURCHASED',
        description: 'Purchased from Tech Supplies',
        performed_by: 'Admin User',
        timestamp: '2025-04-10T10:00:00Z',
        from_employee_name: null,
        to_employee_name: null,
      },
      {
        id: 2,
        action: 'ASSIGNED',
        description: 'Assigned to Rahul Sharma',
        performed_by: 'Admin User',
        timestamp: '2025-05-01T10:00:00Z',
        from_employee_name: null,
        to_employee_name: 'Rahul Sharma',
      },
    ],
    ...overrides,
  };
}

function renderPage() {
  return render(
    <MemoryRouter initialEntries={['/assets/7']}>
      <Routes>
        <Route path="/assets/:id" element={<AssetDetail />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe('AssetDetail page', () => {
  beforeEach(() => {
    mockedApi.mockReset();
  });

  it('keeps snapshot, assignment, history, specifications, and attachments together', async () => {
    mockedApi.mockImplementation((path: string) => {
      if (path === '/api/assets/7') return Promise.resolve(detail());
      if (path === '/api/employees') return Promise.resolve([]);
      return Promise.reject(new Error(`unexpected ${path}`));
    });

    renderPage();

    const snapshot = await screen.findByRole('region', { name: 'Asset snapshot' });
    expect(snapshot).toBeInTheDocument();
    expect(snapshot.compareDocumentPosition(screen.getByRole('heading', { name: 'Asset history' }))).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING,
    );
    expect(screen.getByRole('heading', { name: 'Dell Latitude 5440' })).toBeInTheDocument();
    expect(screen.getAllByText('Rahul Sharma').length).toBeGreaterThan(0);
    expect(screen.getByRole('heading', { name: 'Current assignment' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Rahul Sharma' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Asset history' })).toBeInTheDocument();
    expect(screen.getByText('Purchased from Tech Supplies')).toBeInTheDocument();
    expect(screen.getByText('Assigned to Rahul Sharma')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Specifications' })).toBeInTheDocument();
    expect(screen.getByText('Intel Core i5')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Attachments' })).toBeInTheDocument();
    expect(screen.getByText('No warranty card on this asset.')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Edit details' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Return' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Reassign' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Repair' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Dump' })).toBeInTheDocument();
  });

  it('still loads when the asset has history but no assignment, repairs, warranty, or attachments', async () => {
    mockedApi.mockImplementation((path: string) => {
      if (path === '/api/assets/7') {
        return Promise.resolve(
          detail({
            status: 'AVAILABLE',
            condition: 'Refurbished',
            location: null,
            purchase_date: null,
            purchase_cost: null,
            warranty_status: 'NONE',
            warranty_days_remaining: null,
            warranty_expiry_date: null,
            warranty_months: null,
            current_assignment: null,
            repair_summary: { count: 0, total_cost: '0.00' },
            attachments: [],
            specifications: null,
          }),
        );
      }
      if (path === '/api/employees') return Promise.resolve([]);
      return Promise.reject(new Error(`unexpected ${path}`));
    });

    renderPage();

    expect(await screen.findByText('Not assigned')).toBeInTheDocument();
    expect(screen.getByText('Not specified')).toBeInTheDocument();
    expect(screen.getAllByText('Not available').length).toBeGreaterThan(0);
    expect(screen.getAllByText('No warranty').length).toBeGreaterThan(0);
    expect(screen.getByText('Repair cost').closest('div')).toHaveTextContent('₹0');
    expect(screen.queryByRole('heading', { name: 'Current assignment' })).not.toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Asset history' })).toBeInTheDocument();
    expect(screen.getByText('Purchased from Tech Supplies')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Attachments' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Assign' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Return' })).not.toBeInTheDocument();
  });

  it('hides edit and lifecycle actions that do not apply to a dumped asset', async () => {
    mockedApi.mockImplementation((path: string) => {
      if (path === '/api/assets/7') {
        return Promise.resolve(
          detail({
            status: 'DUMPED',
            current_assignment: null,
            repair_summary: { count: 2, total_cost: '4000' },
          }),
        );
      }
      if (path === '/api/employees') return Promise.resolve([]);
      return Promise.reject(new Error(`unexpected ${path}`));
    });

    renderPage();

    expect(await screen.findByText('Dumped')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Edit details' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Repair' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Dump' })).not.toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Asset history' })).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText('Repair cost').closest('div')).toHaveTextContent('₹4,000');
    });
  });
});
