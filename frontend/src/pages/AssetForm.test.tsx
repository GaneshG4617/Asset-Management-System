import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../api/client';
import type { AssetDetail, AssetType } from '../types';
import { NoticeProvider } from '../notice/NoticeContext';
import AssetForm from './AssetForm';

vi.mock('../api/client', () => ({
  api: vi.fn(),
  downloadFile: vi.fn(),
  fetchAuthorizedBlob: vi.fn(),
  triggerBlobDownload: vi.fn(),
}));

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({
    canRead: () => false,
    canWrite: () => true,
  }),
}));

const mockedApi = vi.mocked(api);

const types: AssetType[] = [
  { id: 5, code: 'MOUSE', name: 'mouse', useful_life_years: '3.00', track_lifecycle: true, asset_count: 6 },
];

function stockCountMouse(overrides: Partial<AssetDetail> = {}): AssetDetail {
  return {
    id: 9,
    asset_code: 'AST-MOUSE-00006',
    asset_type: types[0],
    vendor_id: null,
    vendor_name: null,
    brand: 'Not recorded',
    model: 'Not recorded',
    serial_number: null,
    purchase_date: null,
    purchase_cost: null,
    received_date: null,
    location: null,
    status: 'AVAILABLE',
    condition: 'New',
    notes: null,
    warranty_months: null,
    warranty_expiry_date: null,
    warranty_status: 'NONE',
    attachments: [],
    specifications: null,
    current_assignment: null,
    history: [],
    ...overrides,
  };
}

function renderAt(url: string, asset?: AssetDetail) {
  mockedApi.mockImplementation((path: string) => {
    if (path === '/api/assets/types') return Promise.resolve(types);
    if (asset && path === `/api/assets/${asset.id}`) return Promise.resolve(asset);
    return Promise.reject(new Error(`unexpected ${path}`));
  });
  return render(
    <NoticeProvider>
      <MemoryRouter initialEntries={[url]}>
        <Routes>
          <Route path="/assets/new" element={<AssetForm />} />
          <Route path="/assets/:id/edit" element={<AssetForm />} />
        </Routes>
      </MemoryRouter>
    </NoticeProvider>,
  );
}

describe('AssetForm', () => {
  beforeEach(() => {
    mockedApi.mockReset();
  });

  it('starts a new asset as New and requires its serial number', async () => {
    const user = userEvent.setup();
    renderAt('/assets/new');
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Asset type' }), '5');

    expect(screen.getByRole('combobox', { name: 'Condition' })).toHaveValue('New');
    expect(screen.getByRole('textbox', { name: 'Serial number' })).toBeRequired();
  });

  it('lets a stock-count asset be saved before its serial is recorded', async () => {
    renderAt('/assets/9/edit', stockCountMouse());

    const serial = await screen.findByPlaceholderText('Not recorded yet');
    expect(serial).not.toBeRequired();
    expect(serial).toHaveValue('');
  });

  it('keeps a recorded serial required when editing', async () => {
    renderAt('/assets/9/edit', stockCountMouse({ serial_number: 'MS-123' }));

    expect(await screen.findByDisplayValue('MS-123')).toBeRequired();
  });
});
