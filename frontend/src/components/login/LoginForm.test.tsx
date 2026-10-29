import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError, sendResetOtp } from '../../api/client';
import LoginForm from './LoginForm';

vi.mock('../../api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../api/client')>();
  return {
    ...actual,
    checkHealth: vi.fn(async () => ({ ok: true, status: 200, message: 'ok' })),
    sendResetOtp: vi.fn(),
    verifyResetOtp: vi.fn(),
    resetPasswordWithToken: vi.fn(),
    takeSessionEndedNote: vi.fn(() => null),
  };
});

vi.mock('../../auth/AuthContext', () => ({
  useAuth: () => ({ login: vi.fn() }),
}));

function renderForm() {
  return render(
    <MemoryRouter>
      <LoginForm />
    </MemoryRouter>,
  );
}

describe('LoginForm forgot password', () => {
  beforeEach(() => {
    vi.mocked(sendResetOtp).mockReset();
  });

  it('stays on sign in when the email has no account', async () => {
    vi.mocked(sendResetOtp).mockRejectedValue(
      new ApiError('No account exists for this email.', 404),
    );
    const user = userEvent.setup();
    renderForm();

    await user.type(screen.getByLabelText('Email'), 'missing@test.com');
    await user.click(screen.getByRole('button', { name: 'Forgot password?' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'No account exists for this email.',
    );
    expect(screen.getByRole('heading', { name: 'Welcome back' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Enter the code' })).not.toBeInTheDocument();
    expect(sendResetOtp).toHaveBeenCalledWith('missing@test.com');
  });

  it('opens the code page only after a reset code is sent', async () => {
    vi.mocked(sendResetOtp).mockResolvedValue({
      message: 'A 6-digit code has been sent to this email. The code expires in 10 minutes.',
    });
    const user = userEvent.setup();
    renderForm();

    await user.type(screen.getByLabelText('Email'), 'admin@company.com');
    await user.click(screen.getByRole('button', { name: 'Forgot password?' }));

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Enter the code' })).toBeInTheDocument();
    });
    expect(screen.queryByRole('heading', { name: 'Welcome back' })).not.toBeInTheDocument();
    expect(screen.getByText(/A 6-digit code was sent to admin@company.com/)).toBeInTheDocument();
  });
});
