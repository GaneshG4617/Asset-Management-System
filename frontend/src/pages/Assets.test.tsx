import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../api/client';
import type { AssetListItem, AssetType } from '../types';
import Assets from './Assets';

vi.mock('../api/client', () => ({
  api: vi.fn(),
}));

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({
    canRead: () => true,
    canWrite: () => true,
  }),
}));

const mockedApi = vi.mocked(api);

function item(overrides: Partial<AssetListItem> = {}): AssetListItem {
  return {
    id: 1,
    asset_code: 'AST-LAP-00001',
    asset_type_code: 'LAPTOP',
    asset_type_name: 'Laptop',
    brand: 'Dell',
    model: 'Latitude 5440',
    serial_number: 'SN-1',
    vendor_name: null,
    status: 'AVAILABLE',
    condition: 'Fair',
    location: null,
    purchase_date: null,
    warranty_status: 'NONE',
    current_employee_name: null,
    current_employee_code: null,
    health_status: 'HEALTHY',
    health_reason: null,
    ...overrides,
  };
}

const types: AssetType[] = [
  { id: 3, code: 'VGA', name: 'VGA CABLE', useful_life_years: null, track_lifecycle: false, asset_count: 0 },
  { id: 4, code: 'LAPTOP', name: 'Laptop', useful_life_years: '5.00', track_lifecycle: true, asset_count: 2 },
];

const assetPaths: string[] = [];

function mockApi(rows: AssetListItem[]) {
  assetPaths.length = 0;
  mockedApi.mockImplementation((path: string) => {
    if (path === '/api/assets/types') return Promise.resolve(types);
    if (path === '/api/vendors') return Promise.resolve([]);
    if (path.startsWith('/api/assets?')) {
      assetPaths.push(path);
      return Promise.resolve(rows);
    }
    if (path.startsWith('/api/assets/types/')) return Promise.resolve({});
    return Promise.reject(new Error(`unexpected ${path}`));
  });
}

function renderAt(url: string) {
  return render(
    <MemoryRouter initialEntries={[url]}>
      <Routes>
        <Route path="/assets" element={<Assets />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe('Assets page health', () => {
  beforeEach(() => {
    mockedApi.mockReset();
  });

  it('shows a health badge with the first reason as a tooltip', async () => {
    mockApi([
      item(),
      item({
        id: 2,
        asset_code: 'AST-LAP-00002',
        serial_number: 'SN-2',
        health_status: 'CRITICAL',
        health_reason: 'Asset is marked Obsolete',
      }),
    ]);

    renderAt('/assets');

    const table = await screen.findByRole('table');
    expect(within(table).getByRole('columnheader', { name: 'Health' })).toBeInTheDocument();
    const critical = await within(table).findByText('Critical');
    expect(critical).toHaveClass('badge-red');
    expect(critical.closest('td')).toHaveAttribute('title', 'Asset is marked Obsolete');
    expect(within(table).getByText('Healthy')).toHaveClass('badge-green');
  });

  it('applies the health filter from the URL to the request', async () => {
    mockApi([item({ health_status: 'ATTENTION' })]);

    renderAt('/assets?health=ATTENTION');

    await waitFor(() => expect(assetPaths.some((path) => path.includes('health=ATTENTION'))).toBe(true));
  });

  it('hides the edit action for a lost asset', async () => {
    mockApi([item({ status: 'LOST', health_status: 'OUT_OF_SERVICE' })]);

    renderAt('/assets');

    expect(await screen.findByText('Out of service')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Edit AST-LAP-00001' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Delete AST-LAP-00001' })).toBeInTheDocument();
  });

  it('switches lifecycle tracking for a type from Manage types', async () => {
    const user = userEvent.setup();
    mockApi([item()]);

    renderAt('/assets');
    await user.click(await screen.findByRole('button', { name: 'Manage types' }));

    const vga = screen.getByRole('checkbox', { name: 'Track lifecycle for VGA Cable' });
    const laptop = screen.getByRole('checkbox', { name: 'Track lifecycle for Laptop' });
    expect(vga).not.toBeChecked();
    expect(laptop).toBeChecked();

    await user.click(vga);

    await waitFor(() =>
      expect(mockedApi).toHaveBeenCalledWith('/api/assets/types/3', {
        method: 'PATCH',
        body: JSON.stringify({ track_lifecycle: true }),
      }),
    );
  });
});
