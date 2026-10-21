import { useEffect } from 'react';
import { scheduleSessionTouch } from '../api/client';

/**
 * Sign out the open browser after this long with no mouse, keyboard, touch or
 * scroll activity. The server enforces the same 2 hours on its own. This
 * timer is only the convenience for a tab that is still open, and it also
 * tells the server about real input so a person filling in a form is not
 * treated as idle.
 */
export const IDLE_LIMIT_MS = 2 * 60 * 60 * 1000;

const LAST_ACTIVITY_KEY = 'ams.lastActivity';
const CHECK_EVERY_MS = 30 * 1000;
// Writing on every mouse move is wasteful; once every few seconds is plenty.
const RECORD_AT_MOST_EVERY_MS = 5 * 1000;
const ACTIVITY_EVENTS = ['mousedown', 'mousemove', 'keydown', 'touchstart', 'scroll', 'wheel'] as const;

function readLastActivity(): number | null {
  try {
    const value = Number(localStorage.getItem(LAST_ACTIVITY_KEY));
    return Number.isFinite(value) && value > 0 ? value : null;
  } catch {
    return null;
  }
}

function writeLastActivity(at: number) {
  try {
    localStorage.setItem(LAST_ACTIVITY_KEY, String(at));
  } catch {
    /* storage unavailable: this tab still tracks its own activity */
  }
}

export function clearIdleTracking() {
  try {
    localStorage.removeItem(LAST_ACTIVITY_KEY);
  } catch {
    /* nothing to clear */
  }
}

/**
 * Calls onIdle once the user has been inactive for IDLE_LIMIT_MS. Activity is shared
 * through localStorage, so working in one tab keeps the other tabs signed in too.
 */
export function useIdleLogout(active: boolean, onIdle: () => void, limitMs: number = IDLE_LIMIT_MS) {
  useEffect(() => {
    if (!active) return undefined;
    let localLast = Date.now();
    let lastWrite = 0;
    const previous = readLastActivity();
    // Signing in clears the timestamp (clearIdleTracking), so an old value here means the
    // app was reopened after the user had already been away too long.
    if (previous === null) writeLastActivity(localLast);
    else if (Date.now() - previous >= limitMs) {
      const expired = window.setTimeout(onIdle, 0);
      return () => window.clearTimeout(expired);
    } else localLast = previous;

    function record() {
      const now = Date.now();
      localLast = now;
      scheduleSessionTouch();
      if (now - lastWrite >= RECORD_AT_MOST_EVERY_MS) {
        lastWrite = now;
        writeLastActivity(now);
      }
    }

    function check() {
      const shared = readLastActivity() ?? localLast;
      const last = Math.max(shared, localLast);
      if (Date.now() - last >= limitMs) onIdle();
    }

    for (const name of ACTIVITY_EVENTS) window.addEventListener(name, record, { passive: true });
    const timer = window.setInterval(check, Math.min(CHECK_EVERY_MS, limitMs));
    return () => {
      for (const name of ACTIVITY_EVENTS) window.removeEventListener(name, record);
      window.clearInterval(timer);
    };
  }, [active, onIdle, limitMs]);
}
