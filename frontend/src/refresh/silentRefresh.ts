import { beginBackgroundActivity, endBackgroundActivity } from '../api/client';

export const SILENT_REFRESH_EVENT = 'ams:silent-refresh';
export const SILENT_REFRESH_MS = 20_000;

export function shouldPauseSilentRefresh(doc: Document = document): boolean {
  if (doc.visibilityState === 'hidden') return true;
  const active = doc.activeElement;
  if (active instanceof HTMLElement) {
    const tag = active.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || active.isContentEditable) {
      return true;
    }
  }
  return Boolean(doc.querySelector('.modal-backdrop, dialog[open], [aria-modal="true"]'));
}

function emitBackgroundRefresh(): void {
  beginBackgroundActivity();
  try {
    window.dispatchEvent(new Event(SILENT_REFRESH_EVENT));
  } finally {
    endBackgroundActivity();
  }
}

export function emitSilentRefresh(): void {
  if (shouldPauseSilentRefresh()) return;
  emitBackgroundRefresh();
}

export function startSilentRefresh(onTick?: () => void | Promise<void>): () => void {
  let timer: number | undefined;

  const tick = () => {
    if (shouldPauseSilentRefresh()) return;
    beginBackgroundActivity();
    try {
      void onTick?.();
      window.dispatchEvent(new Event(SILENT_REFRESH_EVENT));
    } finally {
      endBackgroundActivity();
    }
  };

  const stopTimer = () => {
    if (timer !== undefined) window.clearInterval(timer);
    timer = undefined;
  };

  const startTimer = () => {
    stopTimer();
    timer = window.setInterval(tick, SILENT_REFRESH_MS);
  };

  const onVisibility = () => {
    if (document.hidden) {
      stopTimer();
      return;
    }
    tick();
    startTimer();
  };

  startTimer();
  document.addEventListener('visibilitychange', onVisibility);
  window.addEventListener('online', tick);

  return () => {
    stopTimer();
    document.removeEventListener('visibilitychange', onVisibility);
    window.removeEventListener('online', tick);
  };
}
