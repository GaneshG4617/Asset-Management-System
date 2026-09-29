import { useEffect, useRef } from 'react';
import { SILENT_REFRESH_EVENT } from './silentRefresh';

export function useSilentRefresh(refresh: () => void | Promise<void>, enabled = true) {
  const refreshRef = useRef(refresh);
  refreshRef.current = refresh;

  useEffect(() => {
    if (!enabled) return;
    const onTick = () => {
      void refreshRef.current();
    };
    window.addEventListener(SILENT_REFRESH_EVENT, onTick);
    return () => window.removeEventListener(SILENT_REFRESH_EVENT, onTick);
  }, [enabled]);
}
