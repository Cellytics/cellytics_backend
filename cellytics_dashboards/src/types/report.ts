/** Reports and dashboard overview, as the API returns them. */

export type Period = 'week' | 'month' | 'year';
export type OverviewScope = 'zone' | 'fellowship' | 'senior-cell';
export type ReviewStatus = 'pending' | 'approved' | 'changes_requested';

export interface OverviewTotals {
  reports: number;
  attendance: number;
  first_timers: number;
  new_members: number;
  souls_won: number;
  filled_holy_ghost: number;
  giving: number;
  currency: string;
  giving_other_currencies: Record<string, number>;
  cells: number;
  groups: number;
  submission_rate: number;
  on_time: number;
  late: number;
}

export interface TrendWeek {
  week_start: string;
  reports: number;
  attendance: number;
  first_timers: number;
  souls_won: number;
  giving: number;
  submission_rate: number;
}

export interface BreakdownRow {
  id: string;
  name: string | null;
  leader_name: string | null;
  cells: number;
  reports: number;
  submission_rate: number;
  reported_this_week: number;
  attendance: number;
  first_timers: number;
  souls_won: number;
  giving: number;
  currency: string;
  pending_review: number;
}

/** The best fellowship, senior cell or cell in the latest week with reports. */
export interface TopOfWeek {
  id: string;
  name: string | null;
  leader_name: string | null;
  week_start: string;
  is_this_week: boolean;
  cells: number;
  reports: number;
  submission_rate: number;
  attendance: number;
  first_timers: number;
  souls_won: number;
  giving: number;
  currency: string;
}

export interface MissingCell {
  cell_id: string;
  cell_name: string;
  leader_name: string | null;
  group_name: string | null;
}

export interface Overview {
  period: Period;
  period_start: string;
  period_end: string;
  weeks_in_period: number;
  totals: OverviewTotals;
  this_week: { week_start: string; on_time: number; late: number; missing: number; missing_cells: MissingCell[] };
  trend: TrendWeek[];
  breakdown: BreakdownRow[];
  top_of_week: TopOfWeek | null;
  review: { pending: number; approved: number; changes_requested: number };
}

export interface ReportSummary {
  id: string;
  cell_id: string;
  cell_name: string;
  cell_leader_name: string | null;
  senior_cell_id: string;
  senior_cell_name: string;
  fellowship_id: string;
  fellowship_name: string;
  zone_id: string;
  zone_name: string;
  status: 'submitted' | 'late';
  review_status: ReviewStatus;
  meeting_date: string | null;
  submitted_at: string | null;
  week_start_date: string;
  total_attendance: number;
  first_timers: number;
  filled_holy_ghost: number;
  new_members: number;
  number_saved: number;
  souls_won: number;
  currency: string;
  finance_offerings?: number;
  finance_tithes?: number;
  finance_thanksgiving?: number;
  finance_seed?: number;
  finance_partnership?: number;
  finance_first_fruits?: number;
  finance_total: number;
  photo_count: number;
  edit_count: number;
  edits_remaining: number;
}

export interface ReportPhoto {
  url: string;
  taken_at?: string | null;
  source?: 'camera' | 'gallery' | null;
}

export interface ActivityRecord {
  activity_name: string;
  duration_minutes: number;
  handler?: string | null;
}

export interface SoulRecord {
  name: string;
  phone?: string | null;
  is_first_timer?: boolean;
  follow_up_date?: string | null;
  response?: string | null;
}

export interface ReportDetail extends ReportSummary {
  submitted_by_name: string | null;
  week_end_date: string | null;
  actual_meeting_day: string | null;
  submission_deadline: string | null;
  synced_from_offline: boolean;
  meeting_type: string | null;
  meeting_duration: string | null;
  bible_class_teachers: string[];
  activities: ActivityRecord[];
  souls_retained: number;
  souls_on_tracker: number;
  finance_collected_by: string | null;
  testimonies: string | null;
  monthly_plans: string | null;
  challenges: string | null;
  soul_winning_records: SoulRecord[];
  pastors_remarks: string | null;
  other_info: string | null;
  photos: ReportPhoto[];
  review_remark: string | null;
  reviewed_by_name: string | null;
  reviewed_at: string | null;
}

export interface ReportList {
  count: number;
  offset: number;
  limit: number;
  reports: ReportSummary[];
}

export interface IssuedLogin {
  unit_type: 'senior_cell' | 'cell';
  unit_id: string;
  unit_name: string;
  parent_name: string;
  login_code: string;
  leader_name: string | null;
  leader_phone: string | null;
  initial_pin: string | null;
}
