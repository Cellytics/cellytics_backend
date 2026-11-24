/** Shared display formatting. Amounts are in the zone's currency (XAF). */

export const CURRENCY = 'XAF';

export const formatNumber = (value: number | null | undefined) => (value ?? 0).toLocaleString();

export const formatMoney = (value: number | null | undefined) =>
  `${CURRENCY} ${Math.round(value ?? 0).toLocaleString()}`;

/** Monday of the current week as YYYY-MM-DD (matches the backend's week_start_date). */
export const currentWeekStart = (): string => {
  const now = new Date();
  const monday = new Date(now.getFullYear(), now.getMonth(), now.getDate() - ((now.getDay() + 6) % 7));
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${monday.getFullYear()}-${pad(monday.getMonth() + 1)}-${pad(monday.getDate())}`;
};
