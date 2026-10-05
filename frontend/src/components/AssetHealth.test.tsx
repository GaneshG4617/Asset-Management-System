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
    warranty_status: 'ACTIVE',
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
    expect(within(region).getByText('Active')).toHaveClass('badge-green');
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
        warranty_status: 'EXPIRING_SOON',
        warranty_note: 'Expires in 20 days',
      }),
    );

    const region = screen.getByRole('region', { name: 'Asset health' });
    expect(region).toHaveClass('is-attention');
    expect(within(region).getByText('Attention')).toHaveClass('badge-amber');
    expect(within(region).getByText('Asset condition is Damaged')).toBeInTheDocument();
    expect(within(region).getByText('3 completed repairs recorded')).toBeInTheDocument();
    expect(within(region).getByText('Expires in 20 days')).toBeInTheDocument();
    expect(within(region).getByText('Expiring soon')).toHaveClass('badge-amber');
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
        warranty_status: 'EXPIRED',
      }),
    );

    const region = screen.getByRole('region', { name: 'Asset health' });
    expect(region).toHaveClass('is-critical');
    expect(within(region).getByText('Critical')).toHaveClass('badge-red');
    expect(within(region).queryByText('Warranty has expired')).not.toBeInTheDocument();
    expect(within(region).getByText('5 completed repairs recorded')).toBeInTheDocument();
    expect(within(region).getByText('Repair cost is 56.3% of purchase cost')).toBeInTheDocument();
    expect(within(region).getByText('Total Repair Cost').closest('div')).toHaveTextContent('₹45,000');
    expect(within(region).getByText('Expired')).toHaveClass('badge-red');
  });

  it('shows zero repairs and no warranty without crashing', () => {
    renderHealth(
      health({
        repair_count: 0,
        repair_cost: '0.00',
        purchase_cost: null,
        warranty_status: 'NONE',
      }),
    );

    const region = screen.getByRole('region', { name: 'Asset health' });
    expect(within(region).getByText('Healthy')).toBeInTheDocument();
    expect(within(region).getByText('Total Repair Cost').closest('div')).toHaveTextContent('₹0');
    expect(within(region).getByText('Total No. Of Repairs').closest('div')).toHaveTextContent('0');
    expect(within(region).getByText('No warranty')).toHaveClass('badge-slate');
    expect(within(region).queryByRole('list')).not.toBeInTheDocument();
  });

  it('shows an expired warranty beside a healthy result', () => {
    renderHealth(
      health({
        repair_count: 0,
        repair_cost: '0.00',
        warranty_status: 'EXPIRED',
      }),
    );

    const region = screen.getByRole('region', { name: 'Asset health' });
    expect(within(region).getByText('Healthy')).toBeInTheDocument();
    expect(within(region).getByText('No significant health issues detected.')).toBeInTheDocument();
    expect(within(region).getByText('Expired')).toHaveClass('badge-red');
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
});
