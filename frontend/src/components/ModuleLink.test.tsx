import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { ModuleKey } from '../types';
import ModuleLink from './ModuleLink';
import TableRowLink from './TableRowLink';

let readable: ModuleKey[] = [];

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({
    canRead: (module: ModuleKey) => readable.includes(module),
  }),
}));

function renderInRouter(node: React.ReactNode) {
  return render(<MemoryRouter>{node}</MemoryRouter>);
}

describe('ModuleLink', () => {
  beforeEach(() => {
    readable = [];
  });

  it('links when the module can be read', () => {
    readable = ['assets'];
    renderInRouter(
      <ModuleLink module="assets" to="/assets/7">
        AST-7
      </ModuleLink>,
    );
    expect(screen.getByRole('link', { name: 'AST-7' })).toHaveAttribute('href', '/assets/7');
  });

  it('shows plain text without read access', () => {
    renderInRouter(
      <ModuleLink module="assets" to="/assets/7" className="cell-primary">
        AST-7
      </ModuleLink>,
    );
    expect(screen.queryByRole('link')).toBeNull();
    expect(screen.getByText('AST-7')).toHaveClass('cell-primary');
  });

  it('makes a table row clickable only with read access', () => {
    const table = (
      <table>
        <tbody>
          <TableRowLink module="assets" to="/assets/7">
            <td>AST-7</td>
          </TableRowLink>
        </tbody>
      </table>
    );
    const { unmount } = renderInRouter(table);
    expect(screen.getByRole('row')).not.toHaveClass('table-row-link');
    unmount();

    readable = ['assets'];
    renderInRouter(table);
    expect(screen.getByRole('row')).toHaveClass('table-row-link');
  });
});
