import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';

/**
 * Short success notices after an action finishes ("Asset returned.").
 *
 * Errors stay next to the form that caused them; a notice only confirms that
 * something worked. It stays visible across page changes, so a save that opens
 * another page still shows what happened.
 */

const VISIBLE_MS = 4500;

type NoticeApi = { notify: (message: string) => void };

// Without a provider (for example in a page test) notices are simply not shown.
const NoticeContext = createContext<NoticeApi>({ notify: () => undefined });

export function NoticeProvider({ children }: { children: ReactNode }) {
  const [notice, setNotice] = useState<{ id: number; message: string } | null>(null);
  const nextId = useRef(1);

  const notify = useCallback((message: string) => {
    setNotice({ id: nextId.current++, message });
  }, []);

  useEffect(() => {
    if (!notice) return;
    const timer = window.setTimeout(() => setNotice(null), VISIBLE_MS);
    return () => window.clearTimeout(timer);
  }, [notice]);

  const value = useMemo(() => ({ notify }), [notify]);

  return (
    <NoticeContext.Provider value={value}>
      {children}
      <div className="notice-region" role="status" aria-live="polite">
        {notice ? (
          <div className="notice" key={notice.id}>
            <span>{notice.message}</span>
            <button type="button" className="notice-close" aria-label="Dismiss" onClick={() => setNotice(null)}>
              ×
            </button>
          </div>
        ) : null}
      </div>
    </NoticeContext.Provider>
  );
}

export function useNotice(): NoticeApi {
  return useContext(NoticeContext);
}
