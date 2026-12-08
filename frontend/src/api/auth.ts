import { apiClient, setStoredAuthToken } from './client';
import type {
  AuthSessionResponse,
  AuthUser,
  LoginPayload,
  RegisterPayload,
} from '../types';

export async function loginUser(payload: LoginPayload): Promise<AuthSessionResponse> {
  const res = await apiClient<AuthSessionResponse>('/auth/login', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
  setStoredAuthToken(res.accessToken);
  return res;
}

export async function registerUser(payload: RegisterPayload): Promise<AuthSessionResponse> {
  const res = await apiClient<AuthSessionResponse>('/auth/register', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
  setStoredAuthToken(res.accessToken);
  return res;
}

export async function fetchCurrentUser(): Promise<AuthUser> {
  return apiClient<AuthUser>('/auth/me');
}

export async function logoutUser(): Promise<void> {
  try {
    await apiClient<{ success: boolean }>('/auth/logout', { method: 'POST' });
  } finally {
    setStoredAuthToken(null);
  }
}
