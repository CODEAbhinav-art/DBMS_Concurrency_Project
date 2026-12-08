/**
 * SeatLock API Client
 * 
 * Enforces /api/v1 prefix conventions.
 * Attaches Bearer session token automatically and normalizes FastAPI error envelopes.
 */

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '/api/v1';
const AUTH_TOKEN_KEY = 'seatlock_auth_token';

export function getStoredAuthToken(): string | null {
  try {
    return window.localStorage.getItem(AUTH_TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setStoredAuthToken(token: string | null): void {
  try {
    if (token) {
      window.localStorage.setItem(AUTH_TOKEN_KEY, token);
    } else {
      window.localStorage.removeItem(AUTH_TOKEN_KEY);
    }
  } catch {
    // Ignore storage write failures
  }
}

export class SeatLockApiError extends Error {
  code: string;
  status: number;
  details?: Record<string, unknown>;

  constructor(message: string, code = 'API_ERROR', status = 500, details?: Record<string, unknown>) {
    super(message);
    this.name = 'SeatLockApiError';
    this.code = code;
    this.status = status;
    this.details = details;
  }
}

export async function apiClient<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const url = `${API_BASE_URL}${endpoint.startsWith('/') ? endpoint : `/${endpoint}`}`;

  const headers = new Headers(options.headers || {});
  if (!headers.has('Content-Type') && options.body) {
    headers.set('Content-Type', 'application/json');
  }

  const token = getStoredAuthToken();
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  try {
    const response = await fetch(url, {
      ...options,
      headers,
    });

    if (!response.ok) {
      let errorBody: { code?: string; message?: string; details?: Record<string, unknown> } = {};
      try {
        const body = await response.json();
        errorBody = typeof body.detail === 'object' && body.detail !== null ? body.detail : body;
      } catch {
        // Response was not JSON
      }

      if (response.status === 401 && token && !endpoint.startsWith('/auth/login')) {
        setStoredAuthToken(null);
        window.dispatchEvent(new CustomEvent('seatlock:unauthorized'));
      }

      throw new SeatLockApiError(
        errorBody.message || `Request failed with status ${response.status}`,
        errorBody.code || `HTTP_${response.status}`,
        response.status,
        errorBody.details
      );
    }

    return (await response.json()) as T;
  } catch (err) {
    if (err instanceof SeatLockApiError) {
      throw err;
    }
    // Network or client-side connection failure
    throw new SeatLockApiError(
      err instanceof Error ? err.message : 'Network error connecting to SeatLock API',
      'NETWORK_ERROR',
      0
    );
  }
}
