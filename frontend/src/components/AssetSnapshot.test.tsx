import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import AssetSnapshot from './AssetSnapshot';
import type { AssetDetail } from '../types';

function asset(overrides: Partial<AssetDetail> = {}): AssetDetail {
  return {
    id: 7,
    asset_code: 'AST-CPU-00001',
    asset_type: { id: 1, code: 'CPU', name: 'CPU' },
    vendor_id: 1,
    vendor_name: 'Tech Supplies',
    brand: 'Dell',
    model: 'Latitude 5440',
    serial_number: 'SN-1',
    purchase_date: '2025-04-10',
    purchase_cost: '80000.00',
    received_date: '2025-04-12',
    location: 'Mumbai Office',
    status: 'ASSIGNED',
    condition: 'Good',
    notes: null,
    warranty_months: 36,
    warranty_expiry_date: '2028-04-10',
    warranty_status: 'ACTIVE',
    warranty_days_remaining: 560,
    attachments: [],
    specifications: null,
    repair_summary: { count: 4, total_cost: '18500.00' },
    current_assignment: {
      id: 1,
      assignment_code: 'ASN-00001',
      assignment_kind: 'employee',
      employee_id: 3,
      employee_code: 'EMP003',
      employee_name: 'Rahul Sharma',
      assigned_date: '2025-05-01',
      condition: 'Good',
      remarks: null,
    },
    history: [
      {
        id: 1,
        action: 'PURCHASED',
        description: 'Purchased from vendor',
        performed_by: 'Admin',
        timestamp: '2025-04-10T00:00:00Z',
        from_employee_name: null,
        to_employee_name: null,
      },
    ],
    ...overrides,
  };
}

describe('AssetSnapshot', () => {
  it('shows the current state of an assigned asset', () => {
    render(<AssetSnapshot asset={asset()} />);

    expect(screen.getByRole('region', { name: 'Asset snapshot' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Dell Latitude 5440' })).toBeInTheDocument();
    expect(screen.getByText('AST-CPU-00001')).toBeInTheDocument();
    expect(screen.getByText('Assigned')).toBeInTheDocument();
    expect(screen.getByText('Good')).toBeInTheDocument();
    expect(screen.getByText('Rahul Sharma')).toBeInTheDocument();
    expect(screen.getByText('Mumbai Office')).toBeInTheDocument();
    expect(screen.getByText('₹80,000')).toBeInTheDocument();
    expect(screen.getByText('10/04/2025')).toBeInTheDocument();
    expect(screen.getByText('Active')).toBeInTheDocument();
    expect(screen.getByText('560 days remaining')).toBeInTheDocument();
    expect(screen.queryByText('Repairs')).not.toBeInTheDocument();
    expect(screen.queryByText('Repair cost')).not.toBeInTheDocument();
    expect(screen.queryByText('Purchased from vendor')).not.toBeInTheDocument();
  });

  it('shows a team assignment by department', () => {
    render(
      <AssetSnapshot
        asset={asset({
          current_assignment: {
            id: 2,
            assignment_code: 'ASN-00002',
            assignment_kind: 'team',
            team_department: 'Marketing',
            employee_id: null,
            employee_code: null,
            employee_name: 'Team: Marketing',
            assigned_date: '2025-05-10',
            condition: null,
            remarks: null,
          },
        })}
      />,
    );

    expect(screen.getByText('Team Marketing')).toBeInTheDocument();
  });

  it('shows safe labels when optional data is missing', () => {
    render(
      <AssetSnapshot
        asset={asset({
          status: 'AVAILABLE',
          condition: '',
          location: null,
          purchase_date: null,
          purchase_cost: null,
          warranty_status: 'NONE',
          warranty_days_remaining: null,
          warranty_expiry_date: null,
          current_assignment: null,
          repair_summary: { count: 0, total_cost: '0.00' },
          history: [],
          attachments: [],
        })}
      />,
    );

    expect(screen.getByText('Available')).toBeInTheDocument();
    expect(screen.getByText('Not assigned')).toBeInTheDocument();
    expect(screen.getAllByText('Not specified')).toHaveLength(2);
    expect(screen.getAllByText('Not available')).toHaveLength(2);
    expect(screen.getByText('No warranty')).toBeInTheDocument();
    expect(screen.queryByText(/days remaining/)).not.toBeInTheDocument();
    expect(screen.queryByText('Repairs')).not.toBeInTheDocument();
    expect(screen.queryByText('Repair cost')).not.toBeInTheDocument();
  });

  it('shows under repair, dumped, and expired warranty without crashing', () => {
    const { rerender } = render(
      <AssetSnapshot
        asset={asset({
          status: 'UNDER_REPAIR',
          current_assignment: null,
          repair_summary: { count: 1, total_cost: null },
        })}
      />,
    );
    expect(screen.getByText('Under Repair')).toBeInTheDocument();
    expect(screen.getByText('Not assigned')).toBeInTheDocument();
    expect(screen.queryByText('Repair cost')).not.toBeInTheDocument();

    rerender(
      <AssetSnapshot
        asset={asset({
          status: 'DUMPED',
          warranty_status: 'EXPIRED',
          warranty_days_remaining: -12,
          current_assignment: null,
          repair_summary: { count: 0, total_cost: 0 },
        })}
      />,
    );
    expect(screen.getByText('Dumped')).toBeInTheDocument();
    expect(screen.getByText('Expired')).toBeInTheDocument();
    expect(screen.queryByText(/days remaining/)).not.toBeInTheDocument();
    expect(screen.queryByText('Repairs')).not.toBeInTheDocument();
  });

  it('says the warranty expires today when no days remain', () => {
    render(
      <AssetSnapshot
        asset={asset({
          warranty_status: 'EXPIRING_SOON',
          warranty_days_remaining: 0,
        })}
      />,
    );
    expect(screen.getByText('Expiring soon')).toBeInTheDocument();
    expect(screen.getByText('Expires today')).toBeInTheDocument();
  });

  it('shows the asset type and serial number', () => {
    render(<AssetSnapshot asset={asset({ asset_type: { id: 2, code: 'MONITOR', name: 'monitor' } })} />);

    expect(screen.getByText('Asset type').closest('div')).toHaveTextContent('Monitor');
    expect(screen.getByText('Serial number').closest('div')).toHaveTextContent('SN-1');
  });

  it('shows the dump date and reason only for a dumped asset', () => {
    const { rerender } = render(
      <AssetSnapshot asset={asset({ dumped_at: '2026-01-15', dump_reason: 'Motherboard failed' })} />,
    );
    expect(screen.queryByText('Dumped on')).not.toBeInTheDocument();
    expect(screen.queryByText('Dump reason')).not.toBeInTheDocument();

    rerender(
      <AssetSnapshot
        asset={asset({
          status: 'DUMPED',
          current_assignment: null,
          dumped_at: '2026-01-15',
          dump_reason: 'Motherboard failed',
        })}
      />,
    );
    expect(screen.getByText('Dumped on').closest('div')).not.toHaveTextContent('Not available');
    expect(screen.getByText('Dump reason').closest('div')).toHaveTextContent('Motherboard failed');

    rerender(<AssetSnapshot asset={asset({ status: 'DUMPED', dumped_at: null, dump_reason: null })} />);
    expect(screen.getByText('Dumped on').closest('div')).toHaveTextContent('Not available');
    expect(screen.getByText('Dump reason').closest('div')).toHaveTextContent('Not specified');
  });

  it('shows the lost date and reason only for a lost asset', () => {
    const { rerender } = render(<AssetSnapshot asset={asset()} />);
    expect(screen.queryByText('Lost on')).not.toBeInTheDocument();

    rerender(
      <AssetSnapshot
        asset={asset({
          status: 'LOST',
          current_assignment: null,
          lost_at: '2026-02-03',
          lost_reason: 'Left in a taxi',
        })}
      />,
    );
    expect(screen.getByText('Lost on').closest('div')).not.toHaveTextContent('Not available');
    expect(screen.getByText('Lost reason').closest('div')).toHaveTextContent('Left in a taxi');

    rerender(<AssetSnapshot asset={asset({ status: 'LOST', lost_at: null, lost_reason: null })} />);
    expect(screen.getByText('Lost on').closest('div')).toHaveTextContent('Not available');
    expect(screen.getByText('Lost reason').closest('div')).toHaveTextContent('Not specified');
  });
});
