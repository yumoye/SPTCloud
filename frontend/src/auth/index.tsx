import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api } from '../api';
import { authEnabled, cognito, getIdToken } from './cognito';

interface User {
  name: string;
  /** Whether the user may start tasks and the GPU server. The server checks it again. */
  canRun: boolean;
  /** Whether this deployment has AWS Batch */
  batch: boolean;
}

interface Session {
  /** undefined while the session is being checked, null when nobody is signed in */
  user: User | null | undefined;
  /** Reads the session again after a sign-in. */
  refresh: () => Promise<boolean>;
  logout: () => Promise<void>;
}

const Context = createContext<Session | null>(null);

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<Session['user']>(undefined);

  const refresh = useCallback(async () => {
    if (authEnabled && !(await getIdToken())) {
      setUser(null);
      return false;
    }
    // A failure here must not lock the user out: the server checks every request anyway.
    const me = await api.me().catch(() => undefined);
    setUser({ name: me?.name ?? '', canRun: me?.can_run ?? true, batch: me?.batch ?? false });
    return true;
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const logout = useCallback(async () => {
    await cognito.signOut();
    setUser(null);
  }, []);

  const value = useMemo(() => ({ user, refresh, logout }), [user, refresh, logout]);
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function useSession() {
  const value = useContext(Context);
  if (!value) throw new Error('useSession needs a SessionProvider');
  return value;
}
