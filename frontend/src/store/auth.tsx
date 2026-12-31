/**
 * Authentication context. Persists token + user in localStorage
 * ("factoryvision_auth"), exposes login/logout and role helpers.
 */
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import { useNavigate } from 'react-router-dom';
import {
  clearStoredAuth,
  login as apiLogin,
  readStoredAuth,
  UNAUTHORIZED_EVENT,
  writeStoredAuth,
} from '@/api/client';
import { wsManager } from '@/api/useWebSocket';
import type { Role } from '@/api/types';

export interface AuthState {
  token: string;
  username: string;
  role: Role;
}

interface AuthContextValue {
  auth: AuthState | null;
  login: (username: string, password: string) => Promise<void>;
  logout: () => void;
  canManage: () => boolean;
  hasRole: (...roles: Role[]) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function loadInitial(): AuthState | null {
  const stored = readStoredAuth();
  if (!stored) return null;
  return {
    token: stored.token,
    username: stored.username,
    role: (stored.role === 'admin' || stored.role === 'operator' ? stored.role : 'viewer') as Role,
  };
}

export function AuthProvider({ children }: { children: ReactNode }): JSX.Element {
  const [auth, setAuth] = useState<AuthState | null>(loadInitial);
  const navigate = useNavigate();

  useEffect(() => {
    const onUnauthorized = (): void => {
      clearStoredAuth();
      setAuth(null);
      wsManager.stop();
      navigate('/login', { replace: true });
    };
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
  }, [navigate]);

  const login = useCallback(async (username: string, password: string) => {
    const res = await apiLogin(username, password);
    const state: AuthState = {
      token: res.access_token,
      username: res.username,
      role: res.role,
    };
    writeStoredAuth({
      token: state.token,
      username: state.username,
      role: state.role,
    });
    setAuth(state);
    wsManager.reconnect();
  }, []);

  const logout = useCallback(() => {
    clearStoredAuth();
    setAuth(null);
    wsManager.stop();
    navigate('/login', { replace: true });
  }, [navigate]);

  const hasRole = useCallback(
    (...roles: Role[]) => auth !== null && roles.includes(auth.role),
    [auth],
  );

  const canManage = useCallback(() => hasRole('admin', 'operator'), [hasRole]);

  const value = useMemo<AuthContextValue>(
    () => ({ auth, login, logout, canManage, hasRole }),
    [auth, login, logout, canManage, hasRole],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>');
  return ctx;
}
