import { render, screen, waitFor, within } from '@testing-library/react';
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

  it('shows health counts and the assets that need attention', async () => {
    mockedApi.mockResolvedValue({
      ...dashboard,
      health_counts: { healthy: 5, attention: 2, critical: 1, out_of_service: 3 },
      needs_attention: [
        {
          asset_id: 21,
          asset_code: 'AST-MON-00002',
          brand: 'Dell',
          model: 'P2422H',
          status: 'ASSIGNED',
          health_status: 'CRITICAL',
          reason: 'Repair cost is 104.7% of current value',
        },
      ],
    } satisfies DashboardData);

    render(
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<Dashboard />} />
        </Routes>
      </MemoryRouter>,
    );

    const section = await screen.findByRole('region', { name: 'Asset health' });
    const counts = within(section).getByRole('list', { name: 'Health counts' });
    const critical = within(counts).getByText('Critical').closest('a');
    expect(critical).toHaveAttribute('href', '/assets?health=CRITICAL');
    expect(critical).toHaveTextContent('1');
    expect(within(counts).getByText('Out of service').closest('a')).toHaveTextContent('3');

    const row = within(section).getByText('Repair cost is 104.7% of current value').closest('a');
    expect(row).toHaveAttribute('href', '/assets/21');
    expect(row).toHaveTextContent('AST-MON-00002');
  });

  it('says all tracked assets are healthy when nothing needs attention', async () => {
    mockedApi.mockResolvedValue({
      ...dashboard,
      health_counts: { healthy: 4, attention: 0, critical: 0, out_of_service: 0 },
      needs_attention: [],
    } satisfies DashboardData);

    render(
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<Dashboard />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText('All tracked assets are healthy.')).toBeInTheDocument();
  });

  it('labels health and found events in recent activity', async () => {
    mockedApi.mockResolvedValue({
      ...dashboard,
      recent_activity: [
        { ...dashboard.recent_activity[0], id: 8, action: 'HEALTH_CHANGED', description: 'Health changed' },
        { ...dashboard.recent_activity[0], id: 9, action: 'FOUND', description: 'Marked found' },
      ],
    } satisfies DashboardData);

    render(
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<Dashboard />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText('Health changed', { selector: '.badge' })).toHaveClass('badge-amber');
    expect(screen.getByText('Found', { selector: '.badge' })).toHaveClass('badge-green');
  });

  it('counts lost assets in their own status card', async () => {
    mockedApi.mockResolvedValue({
      ...dashboard,
      total_assets: 3,
      by_status: [
        { status: 'AVAILABLE', count: 2 },
        { status: 'LOST', count: 1 },
      ],
    } satisfies DashboardData);

    render(
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<Dashboard />} />
        </Routes>
      </MemoryRouter>,
    );

    const stats = await screen.findByRole('region', { name: 'Asset status' });
    const lost = within(stats).getByText('Lost').closest('a');
    expect(lost).toHaveAttribute('href', '/assets?status=LOST');
    await waitFor(() => expect(lost).toHaveTextContent('1'));
  });
});
