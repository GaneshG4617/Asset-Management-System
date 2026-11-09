import { render, screen, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../api/client';
import type { SoftwareProductDetail } from '../types';
import { product, subscription } from '../test/softwareFixtures';
import SoftwareDetail from './SoftwareDetail';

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

function mockPage(data: SoftwareProductDetail) {
  mockedApi.mockImplementation((path: string) => {
    if (path === '/api/software/products/5') return Promise.resolve(data);
    if (path === '/api/employees') return Promise.resolve([]);
    return Promise.reject(new Error(`unexpected ${path}`));
  });
}

function renderPage() {
  return render(
    <MemoryRouter initialEntries={['/software/5']}>
      <Routes>
        <Route path="/software/:id" element={<SoftwareDetail />} />
      </Routes>
    </MemoryRouter>,
  );
}

async function statusPanel() {
  return screen.findByLabelText('Subscription status');
}

describe('SoftwareDetail effective status', () => {
  beforeEach(() => {
    mockedApi.mockReset();
  });

  it('shows the effective status from the server, with the stored status in the current term', async () => {
    // Stored ACTIVE, but the server calculated EXPIRED (auto-renew off, date passed).
    mockPage(
      product([
        subscription({
          stored_status: 'ACTIVE',
          effective_status: 'EXPIRED',
          renewal_state: 'OVERDUE',
          auto_renew: false,
          days_until_renewal: -4,
        }),
      ]),
    );
    renderPage();

    const hero = within(await statusPanel());
    expect(hero.getByText('Expired')).toHaveClass('badge', 'badge-red');
    expect(hero.getByText('Overdue')).toBeInTheDocument();

    const term = within(screen.getByLabelText('Current term'));
    expect(term.getByText('Stored status').nextElementSibling).toHaveTextContent('Active');
  });

  it('shows awaiting confirmation without calling it expired', async () => {
    mockPage(
      product([
        subscription({
          effective_status: 'ACTIVE',
          renewal_state: 'AWAITING_CONFIRMATION',
          auto_renew: true,
          days_until_renewal: -2,
          renewal_date: '2025-12-01',
          health_level: 'warning',
          health_reasons: ['Renewal date has passed and is awaiting confirmation'],
        }),
      ]),
    );
    renderPage();

    const hero = within(await statusPanel());
    expect(hero.getByText('Active')).toHaveClass('badge-green');
    expect(hero.getByText('Awaiting confirmation')).toBeInTheDocument();
    expect(hero.queryByText('Expired')).not.toBeInTheDocument();
    expect(screen.queryByText('Expired')).not.toBeInTheDocument();
  });

  it('renders the other renewal states as secondary text', async () => {
    mockPage(product([subscription({ renewal_state: 'MISSING', renewal_date: null, days_until_renewal: null })]));
    renderPage();
    expect(await within(await statusPanel()).findByText('Missing renewal date')).toBeInTheDocument();
  });

  it('offers Assign, Reassign and Revoke, never Return', async () => {
    mockPage(
      product([
        subscription({
          allocations: [
            {
              id: 1,
              subscription_id: 11,
              product_id: 5,
              product_name: 'Figma',
              plan_name: 'Organization',
              target_type: 'EMPLOYEE',
              employee_id: 3,
              employee_name: 'Rahul Sharma',
              department: null,
              label: null,
              quantity: 1,
              allocated_at: '2025-05-01T10:00:00Z',
              revoked_at: null,
              notes: null,
              is_open: true,
            },
          ],
        }),
      ]),
    );
    renderPage();

    const hero = within(await statusPanel());
    expect(hero.getByRole('button', { name: 'Assign' })).toBeInTheDocument();
    expect(hero.getByRole('button', { name: 'Reassign' })).toBeInTheDocument();
    expect(hero.getByRole('button', { name: 'Revoke' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /return/i })).not.toBeInTheDocument();
  });

  it('lists previous terms from the renewal terms', async () => {
    mockPage(
      product([
        subscription({
          renewal_terms: [
            {
              id: 1,
              subscription_id: 11,
              renewed_at: '2025-01-01T00:00:00Z',
              actor_email: 'admin@example.com',
              performed_by: 'Admin User',
              previous_plan_name: 'Starter',
              new_plan_name: 'Organization',
              previous_start_date: '2024-01-01',
              new_start_date: '2025-01-01',
              previous_renewal_date: '2025-01-01',
              new_renewal_date: '2026-01-01',
              previous_billing_cycle: 'ANNUAL',
              new_billing_cycle: 'ANNUAL',
              previous_custom_cycle_months: null,
              new_custom_cycle_months: null,
              license_model: 'PER_SEAT',
              currency: 'USD',
              previous_unit_price: '100.00',
              new_unit_price: '120.00',
              previous_period_cost: '1000.00',
              new_period_cost: '1200.00',
              previous_seat_count: 10,
              new_seat_count: 10,
              auto_renew: true,
              contract_reference: null,
              purchase_order_reference: null,
            },
          ],
        }),
      ]),
    );
    renderPage();

    const terms = within(await screen.findByLabelText('Previous terms'));
    expect(terms.getByText('Starter')).toBeInTheDocument();
    expect(terms.getByText('$1,000')).toBeInTheDocument();
    expect(terms.getByText('$1,200')).toBeInTheDocument();
  });
});

describe('SoftwareDetail budget versus actual', () => {
  beforeEach(() => {
    mockedApi.mockReset();
  });

  it('labels a budget as estimated and does not present it as actual spend', async () => {
    mockPage(
      product([
        subscription({
          license_model: 'USAGE',
          billing_cycle: 'USAGE',
          seat_count: null,
          unit_price: null,
          period_cost: null,
          monthly_recurring: null,
          annualized_recurring: null,
          current_period_spend: null,
          actual_usage_spend: null,
          budget_amount: '500.00',
          estimated_usage_spend: '500.00',
          spend_basis: 'BUDGET',
        }),
      ]),
    );
    renderPage();

    const cost = within(await screen.findByLabelText('Cost'));
    const budget = cost.getByText('Budget (estimated)').nextElementSibling as HTMLElement;
    expect(budget).toHaveTextContent('$500');
    const actual = cost.getByText('Actual usage').nextElementSibling as HTMLElement;
    expect(actual).toHaveTextContent('Not reported');
    expect(actual).not.toHaveTextContent('$500');
  });

  it('shows actual usage spend under the Actual label', async () => {
    mockPage(
      product([
        subscription({
          license_model: 'USAGE',
          billing_cycle: 'USAGE',
          seat_count: null,
          unit_price: null,
          period_cost: null,
          current_period_spend: '320.00',
          actual_usage_spend: '320.00',
          budget_amount: '500.00',
          estimated_usage_spend: null,
          spend_basis: 'ACTUAL',
        }),
      ]),
    );
    renderPage();

    const cost = within(await screen.findByLabelText('Cost'));
    expect(cost.getByText('Actual usage').nextElementSibling).toHaveTextContent('$320');
    expect(cost.getByText('Budget (estimated)').nextElementSibling).toHaveTextContent('$500');
  });
});
