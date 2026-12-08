import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { fetchCurrentUser, loginUser, logoutUser, registerUser } from '../api/auth';
import { getStoredAuthToken, setStoredAuthToken } from '../api/client';
import type { AuthUser, LoginPayload, RegisterPayload } from '../types';

interface AuthContextValue {
  user: AuthUser | null;
  isBootstrapping: boolean;
  isAuthModalOpen: boolean;
  openAuthModal: (defaultTab?: 'login' | 'register') => void;
  closeAuthModal: () => void;
  authModalTab: 'login' | 'register';
  signIn: (payload: LoginPayload) => Promise<AuthUser>;
  register: (payload: RegisterPayload) => Promise<AuthUser>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [isBootstrapping, setIsBootstrapping] = useState<boolean>(Boolean(getStoredAuthToken()));
  const [isAuthModalOpen, setIsAuthModalOpen] = useState<boolean>(false);
  const [authModalTab, setAuthModalTab] = useState<'login' | 'register'>('login');

  useEffect(() => {
    const token = getStoredAuthToken();
    if (!token) {
      setIsBootstrapping(false);
      return;
    }

    fetchCurrentUser()
      .then((profile) => setUser(profile))
      .catch(() => {
        setStoredAuthToken(null);
        setUser(null);
      })
      .finally(() => setIsBootstrapping(false));
  }, []);

  useEffect(() => {
    const handleUnauthorized = () => {
      setUser(null);
      queryClient.clear();
    };
    window.addEventListener('seatlock:unauthorized', handleUnauthorized);
    return () => window.removeEventListener('seatlock:unauthorized', handleUnauthorized);
  }, [queryClient]);

  const openAuthModal = useCallback((defaultTab: 'login' | 'register' = 'login') => {
    setAuthModalTab(defaultTab);
    setIsAuthModalOpen(true);
  }, []);

  const closeAuthModal = useCallback(() => {
    setIsAuthModalOpen(false);
  }, []);

  const signIn = useCallback(
    async (payload: LoginPayload) => {
      const session = await loginUser(payload);
      setUser(session.user);
      setIsAuthModalOpen(false);
      queryClient.invalidateQueries();
      return session.user;
    },
    [queryClient]
  );

  const register = useCallback(
    async (payload: RegisterPayload) => {
      const session = await registerUser(payload);
      setUser(session.user);
      setIsAuthModalOpen(false);
      queryClient.invalidateQueries();
      return session.user;
    },
    [queryClient]
  );

  const signOut = useCallback(async () => {
    await logoutUser();
    try {
      window.localStorage.removeItem('seatlock_active_hold_ref');
    } catch {
      // Ignore
    }
    setUser(null);
    queryClient.clear();
  }, [queryClient]);

  return (
    <AuthContext.Provider
      value={{
        user,
        isBootstrapping,
        isAuthModalOpen,
        openAuthModal,
        closeAuthModal,
        authModalTab,
        signIn,
        register,
        signOut,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used inside AuthProvider');
  }
  return ctx;
}
