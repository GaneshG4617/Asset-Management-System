import { act, render } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { clearIdleTracking, IDLE_LIMIT_MS, useIdleLogout } from './idleTimeout';

const LIMIT = 60_000;

function Watcher({ active, onIdle }: { active: boolean; onIdle: () => void }) {
  useIdleLogout(active, onIdle, LIMIT);
  return null;
}

describe('useIdleLogout', () => {
  it('keeps a signed-in person for at least two hours', () => {
    expect(IDLE_LIMIT_MS).toBeGreaterThanOrEqual(2 * 60 * 60 * 1000);
  });

  beforeEach(() => {
    vi.useFakeTimers();
    localStorage.clear();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('signs out after the limit with no activity', () => {
    const onIdle = vi.fn();
    render(<Watcher active onIdle={onIdle} />);

    act(() => vi.advanceTimersByTime(LIMIT - 1_000));
    expect(onIdle).not.toHaveBeenCalled();
    act(() => vi.advanceTimersByTime(31_000));
    expect(onIdle).toHaveBeenCalled();
  });

  it('keeps the user signed in while they are active', () => {
    const onIdle = vi.fn();
    render(<Watcher active onIdle={onIdle} />);

    for (let i = 0; i < 6; i += 1) {
      act(() => vi.advanceTimersByTime(20_000));
      act(() => {
        window.dispatchEvent(new KeyboardEvent('keydown'));
      });
    }
    expect(onIdle).not.toHaveBeenCalled();
  });

  it('counts activity in another tab', () => {
    const onIdle = vi.fn();
    render(<Watcher active onIdle={onIdle} />);

    act(() => vi.advanceTimersByTime(50_000));
    localStorage.setItem('ams.lastActivity', String(Date.now()));
    act(() => vi.advanceTimersByTime(40_000));
    expect(onIdle).not.toHaveBeenCalled();
  });

  it('signs out at once when reopened after being away too long', () => {
    localStorage.setItem('ams.lastActivity', String(Date.now() - LIMIT - 5_000));
    const onIdle = vi.fn();
    render(<Watcher active onIdle={onIdle} />);
    act(() => vi.advanceTimersByTime(1));
    expect(onIdle).toHaveBeenCalledTimes(1);
  });

  it('a fresh sign-in starts a new idle period', () => {
    localStorage.setItem('ams.lastActivity', String(Date.now() - LIMIT - 5_000));
    clearIdleTracking();
    const onIdle = vi.fn();
    render(<Watcher active onIdle={onIdle} />);
    act(() => vi.advanceTimersByTime(30_000));
    expect(onIdle).not.toHaveBeenCalled();
  });

  it('does nothing while signed out', () => {
    const onIdle = vi.fn();
    render(<Watcher active={false} onIdle={onIdle} />);
    act(() => vi.advanceTimersByTime(LIMIT * 3));
    expect(onIdle).not.toHaveBeenCalled();
  });
});
