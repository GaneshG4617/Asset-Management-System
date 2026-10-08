import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import type { AssetHealth as AssetHealthData } from '../types';
import AssetHealth from './AssetHealth';

function health(overrides: Partial<AssetHealthData> = {}): AssetHealthData {
  return {
    asset_id: 7,
    status: 'HEALTHY',
    summary: 'No significant health issues detected.',
    reasons: [],
    indicators: [],
    repair_count: 1,
    repair_cost: '2000.00',
    purchase_cost: '80000.00',
    ...overrides,
  };
}

function renderHealth(
  value: AssetHealthData | null,
  options: { loading?: boolean; error?: boolean; onRetry?: () => void } = {},
) {
  return render(
    <AssetHealth
      health={value}
      loading={options.loading ?? false}
      error={options.error ?? false}
      onRetry={options.onRetry ?? (() => undefined)}
    />,
  );
}

describe('AssetHealth', () => {
  it('shows a loading line without health details', () => {
    renderHealth(null, { loading: true });

    const region = screen.getByRole('region', { name: 'Asset health' });
    expect(region).toHaveAttribute('aria-busy', 'true');
    expect(within(region).getByText('Loading…')).toBeInTheDocument();
    expect(within(region).queryByText('Healthy')).not.toBeInTheDocument();
    expect(within(region).queryByRole('button', { name: 'Retry' })).not.toBeInTheDocument();
  });

  it('shows a retryable error without replacing the card', async () => {
    const user = userEvent.setup();
    const onRetry = vi.fn();
    renderHealth(null, { error: true, onRetry });

    expect(screen.getByRole('heading', { name: 'Asset health' })).toBeInTheDocument();
    expect(screen.getByText('Unable to load health information.')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Retry' }));
    expect(onRetry).toHaveBeenCalledOnce();
  });

  it('renders a healthy asset with no repair warning', () => {
    renderHealth(health());

    const region = screen.getByRole('region', { name: 'Asset health' });
    expect(within(region).getByText('Healthy')).toHaveClass('badge-green');
    expect(within(region).getByText('No significant health issues detected.')).toBeInTheDocument();
    expect(within(region).queryByRole('list')).not.toBeInTheDocument();
    expect(within(region).getByText('Total Repair Cost').closest('div')).toHaveTextContent('₹2,000');
    expect(within(region).getByText('Total No. Of Repairs').closest('div')).toHaveTextContent('1');
    expect(within(region).queryByText('Warranty')).not.toBeInTheDocument();
    expect(within(region).queryByText('Active')).not.toBeInTheDocument();
    expect(within(region).queryByText('Some checks could not run')).not.toBeInTheDocument();
    expect(within(region).getByText('Repairs (last 12 months)').closest('div')).toHaveTextContent('0');
    expect(within(region).queryByText('Asset age')).not.toBeInTheDocument();
    expect(within(region).queryByText('Age source')).not.toBeInTheDocument();
  });

  it('renders attention reasons', () => {
    renderHealth(
      health({
        status: 'ATTENTION',
        summary: 'This asset has conditions that should be reviewed.',
        reasons: ['Asset condition is Damaged', '3 completed repairs recorded'],
        repair_count: 3,
        repair_cost: '10000.00',
      }),
    );

    const region = screen.getByRole('region', { name: 'Asset health' });
    expect(region).toHaveClass('is-attention');
    expect(within(region).getByText('Attention')).toHaveClass('badge-amber');
    expect(within(region).getByText('Asset condition is Damaged')).toBeInTheDocument();
    expect(within(region).getByText('3 completed repairs recorded')).toBeInTheDocument();
    expect(within(region).queryByText('Expires in 20 days')).not.toBeInTheDocument();
    expect(within(region).queryByText('Expiring soon')).not.toBeInTheDocument();
  });

  it('renders critical reasons and cost', () => {
    renderHealth(
      health({
        status: 'CRITICAL',
        summary: 'This asset has a significant health problem.',
        reasons: [
          '5 completed repairs recorded',
          'Repair cost is 56.3% of purchase cost',
        ],
        repair_count: 5,
        repair_cost: '45000.00',
      }),
    );

    const region = screen.getByRole('region', { name: 'Asset health' });
    expect(region).toHaveClass('is-critical');
    expect(within(region).getByText('Critical')).toHaveClass('badge-red');
    expect(within(region).queryByText('Warranty has expired')).not.toBeInTheDocument();
    expect(within(region).getByText('5 completed repairs recorded')).toBeInTheDocument();
    expect(within(region).getByText('Repair cost is 56.3% of purchase cost')).toBeInTheDocument();
    expect(within(region).getByText('Total Repair Cost').closest('div')).toHaveTextContent('₹45,000');
    expect(within(region).queryByText('Expired')).not.toBeInTheDocument();
  });

  it('shows zero repairs without crashing', () => {
    renderHealth(
      health({
        repair_count: 0,
        repair_cost: '0.00',
        purchase_cost: null,
      }),
    );

    const region = screen.getByRole('region', { name: 'Asset health' });
    expect(within(region).getByText('Healthy')).toBeInTheDocument();
    expect(within(region).getByText('Total Repair Cost').closest('div')).toHaveTextContent('₹0');
    expect(within(region).getByText('Total No. Of Repairs').closest('div')).toHaveTextContent('0');
    expect(within(region).queryByText('No warranty')).not.toBeInTheDocument();
    expect(within(region).queryByRole('list')).not.toBeInTheDocument();
  });

  it('never shows warranty in the health card', () => {
    renderHealth(
      health({
        repair_count: 0,
        repair_cost: '0.00',
      }),
    );

    const region = screen.getByRole('region', { name: 'Asset health' });
    expect(within(region).getByText('Healthy')).toBeInTheDocument();
    expect(within(region).getByText('No significant health issues detected.')).toBeInTheDocument();
    expect(within(region).queryByText('Expired')).not.toBeInTheDocument();
    expect(within(region).queryByRole('list')).not.toBeInTheDocument();
  });

  it('does not present an unknown repair total as zero', () => {
    renderHealth(health({ repair_count: 2, repair_cost: null }));

    expect(screen.getByText('Total Repair Cost').closest('div')).toHaveTextContent('Not available');
    expect(screen.getByText('Total No. Of Repairs').closest('div')).toHaveTextContent('2');
  });

  it('keeps the current assessment visible while a later refresh is loading', () => {
    renderHealth(health({ status: 'CRITICAL', summary: 'This asset has a significant health problem.' }), {
      loading: true,
    });

    expect(screen.getByText('Critical')).toBeInTheDocument();
    expect(screen.queryByText('Loading…')).not.toBeInTheDocument();
  });

  it('shows laptop age from the first active date without hiding repair totals', () => {
    renderHealth(
      health({
        asset_age_years: '4.2000',
        age_source: 'FIRST_ACTIVE_DATE',
        age_date: '2022-03-20',
        useful_life_years: '5.00',
      }),
    );

    const region = screen.getByRole('region', { name: 'Asset health' });
    expect(within(region).getByText('Asset age').closest('div')).toHaveTextContent('4.2 years');
    expect(within(region).getByText('Age source').closest('div')).toHaveTextContent('First Active Date');
    expect(within(region).getByText('Expected life').closest('div')).toHaveTextContent('5 years');
    expect(within(region).getByText('Total Repair Cost')).toBeInTheDocument();
    expect(within(region).getByText('Total No. Of Repairs')).toBeInTheDocument();
    expect(within(region).queryByRole('list')).not.toBeInTheDocument();
  });

  it('shows purchase date when that date is the age source', () => {
    renderHealth(
      health({
        asset_age_years: '2.0000',
        age_source: 'PURCHASE_DATE',
        useful_life_years: null,
      }),
    );

    const region = screen.getByRole('region', { name: 'Asset health' });
    expect(within(region).getByText('Age source').closest('div')).toHaveTextContent('Purchase Date');
    expect(within(region).getByText('Asset age').closest('div')).toHaveTextContent('2 years');
    expect(within(region).queryByText('Expected life')).not.toBeInTheDocument();
  });

  it('shows an in-service source and the approaching-life reason', () => {
    renderHealth(
      health({
        status: 'ATTENTION',
        summary: 'This asset has conditions that should be reviewed.',
        reasons: ['Asset is approaching the end of its expected useful life.'],
        asset_age_years: '4.8000',
        age_source: 'IN_SERVICE_DATE',
        useful_life_years: '5',
      }),
    );

    const region = screen.getByRole('region', { name: 'Asset health' });
    expect(within(region).getByText('Attention')).toHaveClass('badge-amber');
    expect(within(region).getByText('In-Service Date')).toBeInTheDocument();
    expect(within(region).getByText('Asset is approaching the end of its expected useful life.')).toBeInTheDocument();
    expect(within(region).getByText('Total Repair Cost')).toBeInTheDocument();
  });

  it('shows the exceeded-life reason beside the existing critical styling', () => {
    renderHealth(
      health({
        status: 'CRITICAL',
        summary: 'This asset has a significant health problem.',
        reasons: ['Asset condition is Damaged', 'Asset has exceeded its expected useful life.'],
        asset_age_years: '6',
        age_source: 'FIRST_ACTIVE_DATE',
        useful_life_years: '5',
      }),
    );

    const region = screen.getByRole('region', { name: 'Asset health' });
    expect(region).toHaveClass('is-critical');
    expect(within(region).getByText('Critical')).toHaveClass('badge-red');
    expect(within(region).getByText('Asset condition is Damaged')).toBeInTheDocument();
    expect(within(region).getByText('Asset has exceeded its expected useful life.')).toBeInTheDocument();
    expect(within(region).getByText('First Active Date')).toBeInTheDocument();
  });

  it('shows a dumped or lost asset as out of service', () => {
    renderHealth(
      health({
        status: 'OUT_OF_SERVICE',
        summary: 'This asset is no longer in service. Health checks do not apply.',
        reasons: ['Asset has been dumped'],
        missing_data: [],
      }),
    );

    const region = screen.getByRole('region', { name: 'Asset health' });
    expect(region).toHaveClass('is-out-of-service');
    expect(within(region).getByText('Out of service')).toHaveClass('badge-slate');
    expect(within(region).getByText('Asset has been dumped')).toBeInTheDocument();
    expect(
      within(region).getByText('This asset is no longer in service. Health checks do not apply.'),
    ).toBeInTheDocument();
  });

  it('lists checks that could not run', () => {
    renderHealth(
      health({
        summary: 'No issues found, but some checks could not run.',
        missing_data: [
          'Asset age is unknown: no in-service or purchase date is recorded',
          'Expected useful life is not set for this asset type (Assets > Manage types)',
        ],
      }),
    );

    const region = screen.getByRole('region', { name: 'Asset health' });
    expect(within(region).getByText('No issues found, but some checks could not run.')).toBeInTheDocument();
    expect(within(region).getByText('Some checks could not run')).toBeInTheDocument();
    const gaps = within(region).getByRole('list', { name: 'Checks that could not run' });
    expect(within(gaps).getAllByRole('listitem')).toHaveLength(2);
    expect(
      within(gaps).getByText('Expected useful life is not set for this asset type (Assets > Manage types)'),
    ).toBeInTheDocument();
  });

  it('shows recent repairs and marks a partial repair total', () => {
    renderHealth(
      health({
        status: 'ATTENTION',
        summary: 'This asset has conditions that should be reviewed.',
        reasons: ['2 completed repairs in the last 12 months'],
        repair_count: 3,
        recent_repair_count: 2,
        repairs_without_cost: 1,
        repair_cost: '6000.00',
      }),
    );

    const region = screen.getByRole('region', { name: 'Asset health' });
    expect(within(region).getByText('Repairs (last 12 months)').closest('div')).toHaveTextContent('2');
    const cost = within(region).getByText('Total Repair Cost').closest('div');
    expect(cost).toHaveTextContent('₹6,000');
    expect(cost).toHaveTextContent('Partial: 1 of 3 repairs has no cost');
  });

  it('does not add a partial note when no repair has a cost', () => {
    renderHealth(health({ repair_count: 2, repair_cost: null, repairs_without_cost: 2 }));

    const cost = screen.getByText('Total Repair Cost').closest('div');
    expect(cost).toHaveTextContent('Not available');
    expect(cost).not.toHaveTextContent('Partial');
  });

  it('shows the depreciated current value when it can be worked out', () => {
    renderHealth(
      health({
        status: 'ATTENTION',
        summary: 'This asset has conditions that should be reviewed.',
        reasons: ['Repair cost is 52.3% of current value'],
        current_value: '34400.00',
      }),
    );

    const region = screen.getByRole('region', { name: 'Asset health' });
    const value = within(region).getByText('Current value').closest('div');
    expect(value).toHaveTextContent('₹34,400');
    expect(value).toHaveTextContent('Straight-line, 5% residual');
    expect(within(region).getByText('Repair cost is 52.3% of current value')).toBeInTheDocument();
  });

  it('hides current value when it cannot be worked out', () => {
    renderHealth(health({ current_value: null }));

    expect(screen.queryByText('Current value')).not.toBeInTheDocument();
  });

  it('explains that lifecycle is not tracked and hides age and value', () => {
    renderHealth(
      health({
        lifecycle_tracked: false,
        asset_age_years: '6.0000',
        age_source: 'PURCHASE_DATE',
        useful_life_years: '5.00',
        current_value: '4000.00',
      }),
    );

    const region = screen.getByRole('region', { name: 'Asset health' });
    expect(within(region).getByText(/Lifecycle is not tracked for this asset type/)).toBeInTheDocument();
    expect(within(region).queryByText('Asset age')).not.toBeInTheDocument();
    expect(within(region).queryByText('Expected life')).not.toBeInTheDocument();
    expect(within(region).queryByText('Current value')).not.toBeInTheDocument();
  });

  it('does not show the untracked note for an out-of-service asset', () => {
    renderHealth(
      health({
        status: 'OUT_OF_SERVICE',
        summary: 'This asset is no longer in service. Health checks do not apply.',
        reasons: ['Asset is marked Lost'],
        lifecycle_tracked: false,
      }),
    );

    expect(screen.queryByText(/Lifecycle is not tracked/)).not.toBeInTheDocument();
  });

  it('shows an open repair estimate that is not used by the checks', () => {
    renderHealth(
      health({
        status: 'ATTENTION',
        summary: 'This asset has conditions that should be reviewed.',
        reasons: ['Asset is currently under repair'],
        open_repair_cost: '12500.00',
      }),
    );

    const fact = screen.getByText('Open repair cost (estimate)').closest('div');
    expect(fact).toHaveTextContent('₹12,500');
    expect(fact).toHaveTextContent('Not used in health checks');
  });

  it('hides the open repair estimate when no cost is recorded', () => {
    renderHealth(health({ open_repair_cost: null }));

    expect(screen.queryByText('Open repair cost (estimate)')).not.toBeInTheDocument();
  });
});
