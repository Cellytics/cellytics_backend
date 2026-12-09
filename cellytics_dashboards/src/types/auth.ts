/**
 * AUTH TYPES — match the FastAPI auth responses.
 */

export type UserRole =
  | 'cell_leader'
  | 'senior_cell_leader'
  | 'fellowship_pastor'
  | 'zonal_pastor'
  | 'zonal_admin'
  | 'system_admin';

export interface User {
  id: string;
  phone: string;
  code?: string | null;
  name: string;
  role: UserRole;
  zone_id?: string | null;
  fellowship_id?: string | null;
  senior_cell_id?: string | null;
  cell_id?: string | null;
  zone_name?: string | null;
  fellowship_name?: string | null;
  senior_cell_name?: string | null;
  cell_name?: string | null;
  email?: string | null;
  photo_url?: string | null;
  preferred_locale?: string | null;
  preferred_currency?: string | null;
  is_active: boolean;
  must_change_pin?: boolean;
  last_login?: string | null;
}

export interface LoginRequest {
  code: string;
  pin: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface AuthContextType {
  user: User | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  mustChangePin: boolean;
  login: (code: string, pin: string) => Promise<User>;
  changePin: (currentPin: string, newPin: string) => Promise<User>;
  updateUser: (user: User) => void;
  logout: () => void;
  error: string | null;
}
