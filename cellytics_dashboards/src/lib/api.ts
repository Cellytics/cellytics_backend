/**
 * One axios instance for every backend call. It:
 *  - attaches the JWT from localStorage,
 *  - signs the user out when the token is rejected (401),
 *  - sends users who still have an admin-issued PIN to the PIN screen (403 PIN_CHANGE_REQUIRED),
 *  - turns FastAPI error payloads into readable messages.
 *
 * Never call `fetch` directly for backend requests; use `apiClient`.
 */

import axios, { AxiosError } from 'axios';
import { API_BASE_URL, AUTH_TOKEN_KEY, USER_KEY } from '@/utils/constants';

export { API_BASE_URL };

export const PIN_CHANGE_REQUIRED = 'PIN_CHANGE_REQUIRED';
export const AUTH_EVENT = 'cellytics:auth';

export type AuthEventDetail = { type: 'expired' } | { type: 'pin-change-required' };

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  // No default Content-Type: axios picks JSON for objects and multipart for
  // FormData. Forcing JSON here makes it turn photo uploads into JSON, which
  // drops the file.
  timeout: 30_000,
});

const emitAuthEvent = (detail: AuthEventDetail) => {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent<AuthEventDetail>(AUTH_EVENT, { detail }));
  }
};

apiClient.interceptors.request.use((config) => {
  if (typeof window !== 'undefined') {
    const token = window.localStorage.getItem(AUTH_TOKEN_KEY);
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
  }
  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError<{ detail?: unknown }>) => {
    const status = error.response?.status;
    const isLoginCall = error.config?.url?.includes('/api/auth/login');

    if (status === 401 && !isLoginCall) {
      window.localStorage.removeItem(AUTH_TOKEN_KEY);
      window.localStorage.removeItem(USER_KEY);
      emitAuthEvent({ type: 'expired' });
    } else if (status === 403 && error.response?.data?.detail === PIN_CHANGE_REQUIRED) {
      emitAuthEvent({ type: 'pin-change-required' });
    }
    return Promise.reject(error);
  }
);

export const isApiError = (error: unknown): error is AxiosError<{ detail?: unknown }> =>
  axios.isAxiosError(error);

/** A user-facing message for any error thrown by apiClient. */
export const getErrorMessage = (error: unknown): string => {
  if (!isApiError(error)) {
    return error instanceof Error ? error.message : 'An unexpected error occurred';
  }
  if (!error.response) {
    return error.code === 'ECONNABORTED'
      ? 'The server took too long to respond. Please try again.'
      : 'Cannot reach the server. Check your connection and try again.';
  }

  const detail = error.response.data?.detail;
  if (typeof detail === 'string') {
    if (detail === PIN_CHANGE_REQUIRED) return 'Please choose a new PIN to continue.';
    return detail;
  }
  // FastAPI validation errors: [{loc: [...], msg: "..."}]
  if (Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((d: { loc?: unknown[]; msg?: string }) => {
        const field = Array.isArray(d.loc) ? d.loc[d.loc.length - 1] : undefined;
        const msg = (d.msg || 'Invalid value').replace(/^Value error, /, '');
        return field && field !== 'body' ? `${String(field).replace(/_/g, ' ')}: ${msg}` : msg;
      })
      .join('; ');
  }

  switch (error.response.status) {
    case 403:
      return "You don't have permission to do that.";
    case 404:
      return 'Not found.';
    case 429:
      return 'Too many attempts. Please wait a few minutes and try again.';
    case 503:
      return 'This feature is temporarily unavailable.';
    default:
      return error.response.status >= 500
        ? 'Something went wrong on the server. Please try again.'
        : error.message;
  }
};

/** Download a file (e.g. CSV export) from an authenticated endpoint. */
export const downloadFile = async (
  url: string,
  params: Record<string, string | undefined>,
  fallbackName: string
): Promise<void> => {
  const cleanParams = Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== undefined && v !== '')
  );
  const response = await apiClient.get<Blob>(url, { params: cleanParams, responseType: 'blob' });
  const disposition = String(response.headers['content-disposition'] || '');
  const match = disposition.match(/filename="?([^";]+)"?/);
  const href = window.URL.createObjectURL(response.data);
  const link = document.createElement('a');
  link.href = href;
  link.download = match?.[1] || fallbackName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(href);
};

/**
 * Photos the backend stores itself come back as absolute links to the
 * backend host. Load them through this site's /api proxy instead, for the
 * same reason the API calls go through it. Other links are left alone.
 */
export const mediaUrl = (url: string | null | undefined): string | undefined => {
  if (!url) return undefined;
  if (url.startsWith('data:') || url.startsWith('blob:') || url.startsWith('/')) return url;
  try {
    const parsed = new URL(url);
    return parsed.pathname.startsWith('/api/') ? parsed.pathname + parsed.search : url;
  } catch {
    return url;
  }
};
