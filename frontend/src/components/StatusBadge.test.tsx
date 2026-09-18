import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import StatusBadge from './StatusBadge';

describe('StatusBadge', () => {
  it('renders a known status with its mapped color class', () => {
    render(<StatusBadge status="AVAILABLE" />);
    const badge = screen.getByText('AVAILABLE');
    expect(badge).toHaveClass('badge', 'badge-green');
  });

  it('humanizes an unmapped enum-style status by replacing underscores', () => {
    render(<StatusBadge status="UNDER_REPAIR" />);
    expect(screen.getByText('UNDER REPAIR')).toHaveClass('badge-amber');
  });

  it('uses the friendly label override for warranty statuses', () => {
    render(<StatusBadge status="EXPIRING_SOON" />);
    expect(screen.getByText('Expiring soon')).toHaveClass('badge-amber');
  });

  it('falls back to a slate badge for a completely unknown status', () => {
    render(<StatusBadge status="SOMETHING_NEW" />);
    expect(screen.getByText('SOMETHING NEW')).toHaveClass('badge-slate');
  });
});
