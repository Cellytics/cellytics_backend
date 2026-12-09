/**
 * CONSTANTS
 * 
 * Centralize all magic strings and configuration values here.
 * Makes it easy to change things later.
 */

// The browser calls the API on this site's own address; next.config.js passes
// /api/* on to the backend. Some networks cannot reach the backend host
// directly but can reach this site, so nothing in the browser talks to it.
export const API_BASE_URL = '';

// Auth storage key
export const AUTH_TOKEN_KEY = 'auth_token';
export const USER_KEY = 'user';

// Key for the zone a system admin is currently viewing
export const ACTIVE_ZONE_KEY = 'active_zone_id';

// Roles that use the web dashboard. Cell and senior cell leaders use the mobile app.
export const ZONE_ROLES = ['zonal_admin', 'zonal_pastor', 'system_admin'] as const;

// Colors from Tailwind config
export const COLORS = {
  gold: '#C9A646',
  navy: '#10295B',
  green: '#10B981',
  orange: '#F97316',
  red: '#EF4444',
};

// Public routes (routes that don't require authentication)
export const PUBLIC_ROUTES = ['/', '/login', '/change-pin'];

// Auth endpoints
export const AUTH_ENDPOINTS = {
  login: '/api/auth/login',
  me: '/api/auth/me',
  changePin: '/api/auth/change-pin',
};

// Dashboard endpoints - these match your FastAPI routes
export const DASHBOARD_ENDPOINTS = {
  cell: '/api/dashboards/cell',
  seniorCell: '/api/dashboards/senior-cell',
  fellowship: '/api/dashboards/fellowship',
  zone: '/api/dashboards/zone',
};
