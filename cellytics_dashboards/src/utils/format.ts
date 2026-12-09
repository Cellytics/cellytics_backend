/** Shared display formatting. */

export const DEFAULT_CURRENCY = 'XAF';

export const formatNumber = (value: number | null | undefined) => (value ?? 0).toLocaleString();

/** An amount in the currency it was reported in (XAF unless the report says otherwise). */
export const formatMoney = (value: number | null | undefined, currency: string = DEFAULT_CURRENCY) =>
  `${currency} ${Math.round(value ?? 0).toLocaleString()}`;

export const formatDate = (iso: string | null | undefined, withTime = false) => {
  if (!iso) return '—';
  const date = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);
  if (Number.isNaN(date.getTime())) return '—';
  return date.toLocaleDateString(undefined, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    ...(withTime ? { hour: '2-digit', minute: '2-digit' } : {}),
  });
};

/** "12 May" for a week starting on that Monday. */
export const formatWeek = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { day: 'numeric', month: 'short' });

/** Monday of the current week as YYYY-MM-DD (matches the backend's week_start_date). */
export const currentWeekStart = (): string => {
  const now = new Date();
  const monday = new Date(now.getFullYear(), now.getMonth(), now.getDate() - ((now.getDay() + 6) % 7));
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${monday.getFullYear()}-${pad(monday.getMonth() + 1)}-${pad(monday.getDate())}`;
};
