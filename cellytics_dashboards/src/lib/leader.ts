'use client';

/**
 * Data for the leader app. Each GET is remembered on the phone, so screens
 * open instantly and still show the last known numbers when offline.
 */

import { useCallback, useEffect, useState } from 'react';
import { apiClient, getErrorMessage } from '@/lib/api';

export interface CellDashboard {
  cell_id: string;
  cell_name: string;
  week_start: string;
  week_end: string;
  has_submitted_this_week: boolean;
  status: 'submitted' | 'late' | 'NO_REPORT' | string;
  submission_streak: number;
  default_meeting_day: string;
  meeting_time: string | null;
}

export interface AppNotification {
  id: string;
  message: string;
  type: string;
  data: { report_id?: string } & Record<string, unknown>;
  is_read: boolean;
  created_at: string | null;
}

export interface NotificationList {
  unread_count: number;
  notifications: AppNotification[];
}

export interface Member {
  id: string;
  cell_id: string;
  name: string;
  phone: string | null;
  joined_on: string | null;
  is_active: boolean;
}

const cacheKey = (url: string, params?: object) => `cellytics:cache:${url}:${JSON.stringify(params ?? {})}`;

export function useCached<T>(url: string | null, params?: object, version = 0) {
  const paramsKey = JSON.stringify(params ?? {});
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isStale, setIsStale] = useState(false);

  const load = useCallback(async () => {
    if (!url) return;
    const key = cacheKey(url, JSON.parse(paramsKey));
    try {
      const cached = localStorage.getItem(key);
      if (cached) {
        setData(JSON.parse(cached));
        setIsStale(true);
      }
    } catch {
      /* no cache */
    }
    setIsLoading(true);
    try {
      const { data } = await apiClient.get<T>(url, { params: JSON.parse(paramsKey) });
      setData(data);
      setIsStale(false);
      setError(null);
      try {
        localStorage.setItem(key, JSON.stringify(data));
      } catch {
        /* storage full: fine, just not cached */
      }
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setIsLoading(false);
    }
  }, [url, paramsKey]);

  useEffect(() => {
    load();
  }, [load, version]);

  return { data, error, isLoading, isStale, reload: load, setData };
}

export const MEETING_TYPES = ['Bible Study', 'Prayer Meeting', 'Evangelism', 'Planning', 'Fellowship'];

/** YYYY-MM-DD in the phone's calendar. */
export const isoDay = (d: Date) => {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
};

const DAYS = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'];

/** This week's meeting date: the cell's meeting day, or today if that is still ahead. */
export function defaultMeetingDate(meetingDay: string | undefined, today = new Date()) {
  const monday = new Date(today.getFullYear(), today.getMonth(), today.getDate() - ((today.getDay() + 6) % 7));
  const index = Math.max(0, DAYS.indexOf((meetingDay || 'monday').toLowerCase()));
  const meeting = new Date(monday.getFullYear(), monday.getMonth(), monday.getDate() + index);
  return isoDay(meeting > today ? today : meeting);
}

/** "Week 1" to "Week 5" of the month, the way the reports have always counted. */
export const meetingWeekLabel = (iso: string) => `Week ${Math.min(5, Math.floor((Number(iso.slice(8, 10)) - 1) / 7) + 1)}`;

/** Saturday of the week containing `iso`, the last day to send its report. */
export function lastDay(iso: string) {
  const d = new Date(`${iso}T00:00:00`);
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7) + 5);
  return d;
}
