import { createContext, useContext, useState, useCallback, useEffect, type ReactNode } from 'react';
import type { UserRole } from '../types';

interface AuthState {
  token: string | null;
  user: { sub: string; role: UserRole; tenant_id: string } | null;
  isAuthenticated: boolean;
}

interface AuthContextType extends AuthState {
  login: (token: string, user: { sub: string; role: UserRole; tenant_id: string }) => void;
  logout: () => void;
}

const AuthContext = createContext<AuthContextType | null>(null);

function decodeToken(token: string): { sub: string; role: UserRole; tenant_id: string; exp: number } | null {
  try {
    const payload = token.split('.')[1];
    return JSON.parse(atob(payload));
  } catch {
    return null;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>(() => {
    const token = localStorage.getItem('auth_token');
    if (token) {
      const decoded = decodeToken(token);
      if (decoded && decoded.exp * 1000 > Date.now()) {
        return { token, user: decoded, isAuthenticated: true };
      }
      localStorage.removeItem('auth_token');
    }
    return { token: null, user: null, isAuthenticated: false };
  });

  const login = useCallback((token: string, user: { sub: string; role: UserRole; tenant_id: string }) => {
    localStorage.setItem('auth_token', token);
    localStorage.setItem('tenant_id', user.tenant_id);
    setState({ token, user, isAuthenticated: true });
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem('auth_token');
    localStorage.removeItem('tenant_id');
    setState({ token: null, user: null, isAuthenticated: false });
  }, []);

  // Check token expiration
  useEffect(() => {
    if (state.token) {
      const decoded = decodeToken(state.token);
      if (decoded) {
        const timeLeft = decoded.exp * 1000 - Date.now();
        if (timeLeft <= 0) {
          logout();
        } else {
          const timer = setTimeout(logout, timeLeft);
          return () => clearTimeout(timer);
        }
      }
    }
  }, [state.token, logout]);

  return (
    <AuthContext.Provider value={{ ...state, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}
