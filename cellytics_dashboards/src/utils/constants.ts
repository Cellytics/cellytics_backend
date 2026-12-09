// The browser calls the API on this site's own address; next.config.js passes
// /api/* on to the backend. Some networks cannot reach the backend host
// directly but can reach this site, so nothing in the browser talks to it.
export const API_BASE_URL = '';

// Auth storage key
export const AUTH_TOKEN_KEY = 'auth_token';
export const USER_KEY = 'user';

// Key for the zone a system admin is currently viewing
export const ACTIVE_ZONE_KEY = 'active_zone_id';

// Roles that see the whole zone.
export const ZONE_ROLES = ['zonal_admin', 'zonal_pastor', 'system_admin'] as const;

// Auth endpoints
export const AUTH_ENDPOINTS = {
  login: '/api/auth/login',
  me: '/api/auth/me',
  changePin: '/api/auth/change-pin',
};
