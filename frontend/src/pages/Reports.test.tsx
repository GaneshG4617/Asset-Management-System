import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../api/client';
import type { AssetType } from '../types';
import Reports from './Reports';

vi.mock('../api/client', () => ({
  api: vi.fn(),
}));

const mockedApi = vi.mocked(api);

const types: AssetType[] = [
  { id: 1, code: 'ADAPTER', name: 'Adapter' },
  { id: 2, code: 'SPEAKER', name: 'Blue Speaker' },
  { id: 3, code: 'CAMERA', name: 'Camera' },
  { id: 4, code: 'CART', name: 'Cartridges 2 Pack' },
  { id: 5, code: 'CHARGE', name: 'Charge' },
  { id: 6, code: 'LAPTOP', name: 'Laptop' },
  { id: 7, code: 'MONITOR', name: 'monitor' },
  { id: 8, code: 'MOUSE', name: 'mouse' },
  { id: 9, code: 'PRINTER', name: 'Printer' },
];

const rows = [
  { asset_code: 'AST-LAP-00001', asset_type: 'Laptop', status: 'AVAILABLE', employee: 'Asha' },
  { asset_code: 'AST-CAM-00002', asset_type: 'Camera', status: 'ASSIGNED', employee: 'Ravi' },
];

function mockApi() {
  mockedApi.mockImplementation((path: string) => {
    if (path === '/api/assets/types') return Promise.resolve(types);
    if (path.startsWith('/api/reports/complete-assets')) return Promise.resolve(rows);
    if (path.startsWith('/api/reports/')) return Promise.resolve([]);
    return Promise.reject(new Error(`unexpected ${path}`));
  });
}

describe('Reports type filter', () => {
  beforeEach(() => {
    mockedApi.mockReset();
    mockApi();
  });

  it('places the searchable type menu between search and status and filters rows', async () => {
    const user = userEvent.setup();
    render(<Reports />);

    expect(await screen.findByText('AST-LAP-00001')).toBeInTheDocument();
    expect(screen.getByText('AST-CAM-00002')).toBeInTheDocument();

    const form = document.querySelector('form.toolbar.filters');
    expect(form).not.toBeNull();
    const controls = [...form!.querySelectorAll('input, button')].map((node) =>
      node.getAttribute('aria-label') || node.textContent?.trim(),
    );
    const searchAt = controls.indexOf('Search this report');
    const typeAt = controls.findIndex((label) => label?.startsWith('Type'));
    const statusAt = controls.findIndex((label) => label?.startsWith('Status'));
    expect(searchAt).toBeGreaterThanOrEqual(0);
    expect(typeAt).toBeGreaterThan(searchAt);
    expect(statusAt).toBeGreaterThan(typeAt);
    expect(screen.queryByRole('button', { name: 'Period' })).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Type' }));
    const list = screen.getByRole('listbox', { name: 'Type' });
    expect(within(list).getByPlaceholderText('Type to search')).toBeInTheDocument();
    expect(within(list).getByRole('option', { name: 'All' })).toBeInTheDocument();
    expect(within(list).getByRole('option', { name: 'Camera' })).toBeInTheDocument();
    expect(within(list).getByRole('option', { name: 'Cartridges 2 Pack' })).toBeInTheDocument();

    await user.click(within(list).getByRole('option', { name: 'Laptop' }));

    await waitFor(() => {
      expect(screen.getByText('AST-LAP-00001')).toBeInTheDocument();
      expect(screen.queryByText('AST-CAM-00002')).not.toBeInTheDocument();
    });
    expect(screen.getByText(/Showing 1 of 2 rows/)).toHaveTextContent('Laptop');
  });
});
