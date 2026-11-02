import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../api/client';
import type { AssetDetail as AssetDetailType, AssetHealth } from '../types';
import { NoticeProvider } from '../notice/NoticeContext';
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

function healthyHealth(overrides: Partial<AssetHealth> = {}): AssetHealth {
  return {
    asset_id: 7,
    status: 'HEALTHY',
    summary: 'This asset has no significant health concerns.',
    reasons: [],
    indicators: [],
    repair_count: 0,
    repair_cost: '0.00',
    purchase_cost: '80000.00',
    ...overrides,
  };
}

function mockPage(asset: AssetDetailType, health: AssetHealth | Error = healthyHealth()) {
  mockedApi.mockImplementation((path: string) => {
    if (path === '/api/assets/7') return Promise.resolve(asset);
    if (path === '/api/assets/7/health') {
      if (health instanceof Error) return Promise.reject(health);
      return Promise.resolve(health);
    }
    if (path === '/api/employees') return Promise.resolve([]);
    return Promise.reject(new Error(`unexpected ${path}`));
  });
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
    mockPage(detail());

    renderPage();

    const snapshot = await screen.findByRole('region', { name: 'Asset snapshot' });
    const health = await screen.findByRole('region', { name: 'Asset health' });
    expect(snapshot.compareDocumentPosition(health)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(await within(health).findByText('Healthy')).toBeInTheDocument();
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

  it('shows Not recorded for a stock-count asset without a serial', async () => {
    mockPage(detail({ serial_number: null, status: 'AVAILABLE', current_assignment: null }));

    renderPage();

    const serial = await screen.findByText('Serial');
    expect(within(serial.closest('div') as HTMLElement).getByText('Not recorded')).toBeInTheDocument();
  });

  it('still loads when the asset has history but no assignment, repairs, warranty, or attachments', async () => {
    mockPage(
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
      healthyHealth({
        purchase_cost: null,
        repair_count: 0,
        repair_cost: '0.00',
      }),
    );

    renderPage();

    expect(await screen.findByText('Not assigned')).toBeInTheDocument();
    const snapshot = screen.getByRole('region', { name: 'Asset snapshot' });
    const health = screen.getByRole('region', { name: 'Asset health' });
    expect(screen.getByText('Not specified')).toBeInTheDocument();
    expect(screen.getAllByText('Not available').length).toBeGreaterThan(0);
    expect(within(snapshot).getByText('No warranty')).toBeInTheDocument();
    expect(await within(health).findByText('Total Repair Cost')).toBeInTheDocument();
    expect(within(health).queryByText('No warranty')).not.toBeInTheDocument();
    expect(within(snapshot).queryByText('Repair cost')).not.toBeInTheDocument();
    expect(within(snapshot).queryByText('Repairs')).not.toBeInTheDocument();
    expect(within(health).getByText('Total Repair Cost').closest('div')).toHaveTextContent('₹0');
    expect(within(health).getByText('Total No. Of Repairs').closest('div')).toHaveTextContent('0');
    expect(screen.queryByRole('heading', { name: 'Current assignment' })).not.toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Asset history' })).toBeInTheDocument();
    expect(screen.getByText('Purchased from Tech Supplies')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Attachments' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Assign' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Return' })).not.toBeInTheDocument();
  });

  it('hides edit and lifecycle actions that do not apply to a dumped asset', async () => {
    mockPage(
      detail({
        status: 'DUMPED',
        current_assignment: null,
        repair_summary: { count: 2, total_cost: '4000' },
      }),
      healthyHealth(),
    );

    renderPage();

    expect(await screen.findByText('Dumped')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Edit details' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Repair' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Dump' })).not.toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Asset history' })).toBeInTheDocument();
    expect(within(screen.getByRole('region', { name: 'Asset snapshot' })).queryByText('Repair cost')).not.toBeInTheDocument();
    expect(within(screen.getByRole('region', { name: 'Asset snapshot' })).queryByText('Repairs')).not.toBeInTheDocument();
  });

  it('keeps the asset page working when health cannot be loaded', async () => {
    const user = userEvent.setup();
    let healthCalls = 0;
    mockedApi.mockImplementation((path: string) => {
      if (path === '/api/assets/7') return Promise.resolve(detail());
      if (path === '/api/assets/7/health') {
        healthCalls += 1;
        if (healthCalls === 1) return Promise.reject(new Error('health down'));
        return Promise.resolve(
          healthyHealth({
            status: 'CRITICAL',
            summary: 'This asset has a significant health problem.',
            reasons: ['5 completed repairs recorded'],
            repair_count: 5,
            repair_cost: '45000.00',
          }),
        );
      }
      if (path === '/api/employees') return Promise.resolve([]);
      return Promise.reject(new Error(`unexpected ${path}`));
    });

    renderPage();

    expect(await screen.findByText('Unable to load health information.')).toBeInTheDocument();
    expect(screen.getByRole('region', { name: 'Asset snapshot' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Asset history' })).toBeInTheDocument();
    expect(screen.getByText('Purchased from Tech Supplies')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Return' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Repair' })).toBeInTheDocument();
    expect(screen.queryByText('health down')).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Retry' }));

    const health = await screen.findByRole('region', { name: 'Asset health' });
    expect(within(health).getByText('Critical')).toBeInTheDocument();
    expect(within(health).queryByText('Expired')).not.toBeInTheDocument();
    expect(within(health).getByText('5 completed repairs recorded')).toBeInTheDocument();
    expect(within(health).queryByText('Warranty has expired')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Return' })).toBeInTheDocument();
  });

  it('offers Mark as lost for an assigned asset and posts the form', async () => {
    const user = userEvent.setup();
    mockPage(detail());
    renderPage();

    await user.click(await screen.findByRole('button', { name: 'Mark as lost' }));
    expect(screen.getByText(/The current assignment will be closed/)).toBeInTheDocument();
    await user.type(screen.getByRole('textbox', { name: 'Reason' }), 'Left in a taxi');
    await user.click(screen.getByRole('button', { name: 'Confirm lost' }));

    const call = mockedApi.mock.calls.find(([path]) => path === '/api/lost');
    expect(call).toBeDefined();
    const body = JSON.parse(String((call?.[1] as RequestInit | undefined)?.body));
    expect(body).toMatchObject({ asset_id: 7, reason: 'Left in a taxi', remarks: null });
    expect(body.lost_date).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  });

  it('shows Mark as found for a lost asset and hides actions that do not apply', async () => {
    const user = userEvent.setup();
    mockPage(
      detail({
        status: 'LOST',
        current_assignment: null,
        lost_at: '2026-02-03',
        lost_reason: 'Left in a taxi',
      }),
    );
    renderPage();

    expect(await screen.findByRole('button', { name: 'Mark as found' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Mark as lost' })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Edit details' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Repair' })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Assign' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Dump' })).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Mark as found' }));
    await user.selectOptions(screen.getByRole('combobox', { name: 'Condition' }), 'Fair');
    await user.click(screen.getByRole('button', { name: 'Confirm found' }));

    const call = mockedApi.mock.calls.find(([path]) => path === '/api/found');
    expect(call).toBeDefined();
    expect(JSON.parse(String((call?.[1] as RequestInit | undefined)?.body))).toMatchObject({
      asset_id: 7,
      condition: 'Fair',
      remarks: null,
    });
  });

  it('does not offer Mark as lost while the asset is under repair', async () => {
    mockPage(detail({ status: 'UNDER_REPAIR', current_assignment: null }));
    renderPage();

    expect(await screen.findByText('Under Repair')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Mark as lost' })).not.toBeInTheDocument();
  });
});

describe('AssetDetail action feedback', () => {
  beforeEach(() => {
    mockedApi.mockReset();
  });

  function mockAction(path: string, result: () => Promise<unknown>) {
    const asset = detail();
    mockedApi.mockImplementation((requested: string) => {
      if (requested === '/api/assets/7') return Promise.resolve(asset);
      if (requested === '/api/assets/7/health') return Promise.resolve(healthyHealth());
      if (requested === '/api/employees') return Promise.resolve([]);
      if (requested === path) return result();
      return Promise.reject(new Error(`unexpected ${requested}`));
    });
  }

  async function markLost() {
    const user = userEvent.setup();
    render(
      <NoticeProvider>
        <MemoryRouter initialEntries={['/assets/7']}>
          <Routes>
            <Route path="/assets/:id" element={<AssetDetail />} />
          </Routes>
        </MemoryRouter>
      </NoticeProvider>,
    );
    await user.click(await screen.findByRole('button', { name: 'Mark as lost' }));
    await user.type(screen.getByRole('textbox', { name: 'Reason' }), 'Left in a taxi');
    await user.click(screen.getByRole('button', { name: 'Confirm lost' }));
  }

  it('shows a failed action error inside the open window, not behind it', async () => {
    mockAction('/api/lost', () => Promise.reject(new Error('Lost date cannot be before the current assignment date')));
    await markLost();

    const message = await screen.findByText('Lost date cannot be before the current assignment date');
    expect(message.closest('.modal')).not.toBeNull();
    expect(screen.getByRole('button', { name: 'Confirm lost' })).toBeInTheDocument();
  });

  it('confirms a successful action with a notice', async () => {
    mockAction('/api/lost', () => Promise.resolve({ id: 7, asset_code: 'AST-CPU-00001', status: 'LOST' }));
    await markLost();

    expect(await screen.findByText('AST-CPU-00001 marked as lost.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Confirm lost' })).not.toBeInTheDocument();
  });
});

describe('AssetDetail return form', () => {
  beforeEach(() => {
    mockedApi.mockReset();
  });

  it('starts at the asset’s current condition instead of a fixed default', async () => {
    const user = userEvent.setup();
    mockPage(detail({ condition: 'Fair' }));
    renderPage();

    await user.click(await screen.findByRole('button', { name: 'Return' }));
    expect(screen.getByRole('combobox', { name: 'Condition' })).toHaveValue('Fair');
  });
});
