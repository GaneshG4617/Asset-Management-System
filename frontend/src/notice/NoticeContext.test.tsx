import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { NoticeProvider, useNotice } from './NoticeContext';

function Trigger({ message }: { message: string }) {
  const { notify } = useNotice();
  return (
    <button type="button" onClick={() => notify(message)}>
      Do it
    </button>
  );
}

describe('NoticeProvider', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('announces a success message and hides it after a few seconds', () => {
    vi.useFakeTimers();
    render(
      <NoticeProvider>
        <Trigger message="AST-1 returned." />
      </NoticeProvider>,
    );
    act(() => screen.getByRole('button', { name: 'Do it' }).click());
    expect(screen.getByRole('status')).toHaveTextContent('AST-1 returned.');

    act(() => vi.advanceTimersByTime(5000));
    expect(screen.getByRole('status')).toBeEmptyDOMElement();
  });

  it('can be dismissed straight away', async () => {
    const user = userEvent.setup();
    render(
      <NoticeProvider>
        <Trigger message="Vendor Acme added." />
      </NoticeProvider>,
    );
    await user.click(screen.getByRole('button', { name: 'Do it' }));
    await user.click(screen.getByRole('button', { name: 'Dismiss' }));
    expect(screen.queryByText('Vendor Acme added.')).not.toBeInTheDocument();
  });

  it('does nothing without a provider, so pages work in isolation', async () => {
    const user = userEvent.setup();
    render(<Trigger message="ignored" />);
    await user.click(screen.getByRole('button', { name: 'Do it' }));
    expect(screen.queryByText('ignored')).not.toBeInTheDocument();
  });
});
