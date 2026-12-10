/** Shape of GET /api/admin/system (see services/system_service.py). */

export interface SystemHealth {
  database_ms: number;
  database_bytes: number | null;
  migration: string | null;
  storage: 'Cloudflare R2' | 'Appwrite' | 'Database';
  storage_problem: string | null;
  photos_in_database: number;
  photo_bytes_in_database: number;
  photo_fallbacks_7d: number;
  push_configured: boolean;
  reminder_hour: number | null;
  environment: string;
}

export interface AdoptionRow {
  role: string;
  total: number;
  signed_in: number;
  active_30d: number;
  one_time_pin: number;
  locked: number;
}

export interface PulseRow {
  fellowship_id: string;
  fellowship: string;
  zone: string;
  cells: number;
  reported: number;
  late: number;
  awaiting_review: number;
  sent_back: number;
  leaders: number;
  leaders_signed_in: number;
}

export interface SystemPerson {
  id: string;
  name: string;
  role: string;
  phone: string;
  unit: string;
  last_login: string | null;
  locked_until?: string | null;
}

export interface UnitWithoutLeader {
  type: 'fellowship' | 'senior_cell' | 'cell';
  id: string;
  name: string;
  parent: string;
}

export interface ReportRef {
  id: string;
  cell: string;
  fellowship: string;
  meeting_date: string;
  submitted_at: string;
}

export interface ActivityEvent {
  type: 'sign_in' | 'report' | 'approved' | 'sent_back';
  at: string;
  who: string;
  role: string;
  detail: string;
  report_id?: string;
}

export interface SystemOverview {
  generated_at: string;
  week_start: string;
  health: SystemHealth;
  counts: { zones: number; fellowships: number; senior_cells: number; cells: number; users: number };
  adoption: AdoptionRow[];
  pulse: PulseRow[];
  pulse_totals: { cells: number; reported: number; late: number; awaiting_review: number; sent_back: number; offline_synced: number };
  attention: {
    never_signed_in: SystemPerson[];
    never_signed_in_total: number;
    locked: SystemPerson[];
    units_without_leader: UnitWithoutLeader[];
    units_without_leader_total: number;
    overdue_reviews: ReportRef[];
  };
  activity: ActivityEvent[];
}

/** GET /api/admin/tree */
export interface TreeCell {
  id: string;
  name: string;
  login_code: string | null;
  default_meeting_day: string | null;
  meeting_time: string | null;
  is_active: boolean;
  leaders: string[];
}

export interface TreeSeniorCell {
  id: string;
  name: string;
  login_code: string | null;
  leaders: string[];
  cells: TreeCell[];
}

export interface TreeFellowship {
  id: string;
  name: string;
  location: string | null;
  login_code: string | null;
  leaders: string[];
  senior_cells: TreeSeniorCell[];
}

export interface TreeZone {
  id: string;
  name: string;
  location: string | null;
  description: string | null;
  login_code: string | null;
  admins: string[];
  pastors: string[];
  fellowships: TreeFellowship[];
}

export type UnitType = 'zone' | 'fellowship' | 'senior_cell' | 'cell';
