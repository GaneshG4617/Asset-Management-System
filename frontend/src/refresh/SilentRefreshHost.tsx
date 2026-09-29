import { useEffect } from 'react';
import { useAuth } from '../auth/AuthContext';
import { startSilentRefresh } from './silentRefresh';

export default function SilentRefreshHost() {
  const { user, refresh } = useAuth();

  useEffect(() => {
    if (!user) return;
    return startSilentRefresh(() => refresh({ silent: true }));
  }, [user, refresh]);

  return null;
}
