import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../api/client';
import type { DashboardData } from '../types';
import Dashboard from './Dashboard';

vi.mock('../api/client', () => ({
  api: vi.fn(),
}));

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({
    canRead: () => true,
    canWrite: () => false,
  }),
}));

const mockedApi = vi.mocked(api);

const dashboard: DashboardData = {
  total_assets: 1,
  by_status: [],
  by_type: [],
  recent_activity: [
    {
      id: 4,
      asset_id: 12,
      asset_code: 'AST-LAPTOP-00001',
      brand: 'Dell',
      model: 'Latitude 5410',
      action: 'UPDATED',
      description: 'Updated purchase date, warranty months, specifications',
      timestamp: new Date().toISOString(),
    },
  ],
};

describe('Dashboard recent activity', () => {
  beforeEach(() => {
    mockedApi.mockReset();
    mockedApi.mockResolvedValue(dashboard);
  });

  it('opens the asset when any part of the activity card is clicked', async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/assets/:id" element={<div>Asset page</div>} />
        </Routes>
      </MemoryRouter>,
    );

    const description = await screen.findByText(/updated purchase date/i);
    expect(screen.getByRole('link', { name: /dell latitude 5410/i })).toHaveAttribute(
      'href',
      '/assets/12',
    );

    await user.click(description);

    expect(await screen.findByText('Asset page')).toBeInTheDocument();
  });
});
