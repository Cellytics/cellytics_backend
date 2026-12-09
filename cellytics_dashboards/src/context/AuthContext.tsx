/**
 * AUTH CONTEXT
 *
 * Global auth state: the signed-in user, login/logout, and PIN change.
 *
 * - On load, a saved session is re-validated against GET /api/auth/me so a
 *   revoked or expired token signs the user out instead of half-working.
 * - The API client emits events when the server rejects the token or demands
 *   a PIN change; this provider reacts by signing out or routing to /change-pin.
 */

'use client';

import React, { createContext, useCallback, useContext, useEffect, useState, ReactNode } from 'react';
import { useRouter } from 'next/navigation';
import { AUTH_EVENT, apiClient, getErrorMessage, type AuthEventDetail } from '@/lib/api';
import { AUTH_ENDPOINTS, AUTH_TOKEN_KEY, USER_KEY } from '@/utils/constants';
import type { AuthContextType, LoginRequest, LoginResponse, User } from '@/types/auth';

const AuthContext = createContext<AuthContextType | undefined>(undefined);

const saveSession = (token: string, user: User) => {
  localStorage.setItem(AUTH_TOKEN_KEY, token);
  localStorage.setItem(USER_KEY, JSON.stringify(user));
};

const clearSession = () => {
  localStorage.removeItem(AUTH_TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
};

/** Cell leaders use the light app under /app, with its own sign-in screens. */
const inLeaderApp = () => typeof window !== 'undefined' && window.location.pathname.startsWith('/app');

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const router = useRouter();

  // Restore and re-validate a saved session
  useEffect(() => {
    const restore = async () => {
      const token = localStorage.getItem(AUTH_TOKEN_KEY);
      if (!token) {
        setIsLoading(false);
        return;
      }
      try {
        const cached = localStorage.getItem(USER_KEY);
        if (cached) setUser(JSON.parse(cached));
        const { data } = await apiClient.get<User>(AUTH_ENDPOINTS.me);
        localStorage.setItem(USER_KEY, JSON.stringify(data));
        setUser(data);
      } catch {
        // 401 is handled by the interceptor event; anything else (offline)
        // keeps the cached user so the dashboard can still try to load.
        if (!localStorage.getItem(AUTH_TOKEN_KEY)) setUser(null);
      } finally {
        setIsLoading(false);
      }
    };
    restore();
  }, []);

  // React to auth events raised by the API client
  useEffect(() => {
    const onAuthEvent = (event: Event) => {
      const detail = (event as CustomEvent<AuthEventDetail>).detail;
      if (detail.type === 'expired') {
        clearSession();
        setUser(null);
        setError('Your session has ended. Please sign in again.');
        router.push(inLeaderApp() ? '/app/login' : '/login');
      } else if (detail.type === 'pin-change-required') {
        setUser((current) => (current ? { ...current, must_change_pin: true } : current));
        router.push(inLeaderApp() ? '/app/pin' : '/change-pin');
      }
    };
    window.addEventListener(AUTH_EVENT, onAuthEvent);
    return () => window.removeEventListener(AUTH_EVENT, onAuthEvent);
  }, [router]);

  const login = useCallback(async (code: string, pin: string) => {
    setError(null);
    try {
      const { data } = await apiClient.post<LoginResponse>(AUTH_ENDPOINTS.login, {
        code: code.trim(),
        pin,
      } satisfies LoginRequest);
      saveSession(data.access_token, data.user);
      setUser(data.user);
      return data.user;
    } catch (err) {
      const message = getErrorMessage(err);
      setError(message);
      throw new Error(message);
    }
  }, []);

  const changePin = useCallback(async (currentPin: string, newPin: string) => {
    try {
      const { data } = await apiClient.post<LoginResponse>(AUTH_ENDPOINTS.changePin, {
        current_pin: currentPin,
        new_pin: newPin,
      });
      saveSession(data.access_token, data.user);
      setUser(data.user);
      return data.user;
    } catch (err) {
      throw new Error(getErrorMessage(err));
    }
  }, []);

  /** Replace the signed-in user after a profile change. */
  const updateUser = useCallback((next: User) => {
    localStorage.setItem(USER_KEY, JSON.stringify(next));
    setUser(next);
  }, []);

  const logout = useCallback(() => {
    clearSession();
    setUser(null);
    setError(null);
  }, []);

  const value: AuthContextType = {
    user,
    isLoading,
    isAuthenticated: !!user,
    mustChangePin: !!user?.must_change_pin,
    login,
    changePin,
    updateUser,
    logout,
    error,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}
