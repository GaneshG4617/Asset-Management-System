import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { changePassword } from '../api/client';
import { NoticeProvider } from '../notice/NoticeContext';
import Settings from './Settings';

vi.mock('../api/client', () => ({
  api: vi.fn(),
  changePassword: vi.fn(),
}));

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({
    user: { id: 2, email: 'asha@test.com', full_name: 'Asha Rao', role: 'User', is_active: true, permissions: {} },
    isAdmin: false,
  }),
}));

const mockedChange = vi.mocked(changePassword);

function renderSettings() {
  return render(
    <NoticeProvider>
      <Settings />
    </NoticeProvider>,
  );
}

describe('Settings password change', () => {
  beforeEach(() => {
    mockedChange.mockReset();
  });

  it('confirms the change, clears the form and shows no error', async () => {
    const user = userEvent.setup();
    mockedChange.mockResolvedValue(undefined);
    renderSettings();

    const current = screen.getByLabelText('Current password');
    const next = screen.getByLabelText('New password');
    await user.type(current, 'OldPass123!');
    await user.type(next, 'NewPass456!');
    await user.click(screen.getByRole('button', { name: 'Update password' }));

    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Password changed.'));
    expect(mockedChange).toHaveBeenCalledWith('OldPass123!', 'NewPass456!');
    expect(current).toHaveValue('');
    expect(next).toHaveValue('');
    expect(document.querySelector('.alert.error')).toBeNull();
  });

  it('shows the server error next to the form', async () => {
    const user = userEvent.setup();
    mockedChange.mockRejectedValue(new Error('Current password is incorrect'));
    renderSettings();

    await user.type(screen.getByLabelText('Current password'), 'wrong-pass');
    await user.type(screen.getByLabelText('New password'), 'NewPass456!');
    await user.click(screen.getByRole('button', { name: 'Update password' }));

    expect(await screen.findByText('Current password is incorrect')).toHaveClass('alert', 'error');
  });
});
