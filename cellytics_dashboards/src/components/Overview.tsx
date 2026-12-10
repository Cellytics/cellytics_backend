'use client';

/**
 * The numbers block shared by the zone, fellowship and senior cell dashboards.
 * Everything comes from GET /api/dashboards/overview/{scope}/{id}: real reports only.
 */

import Link from 'next/link';
import { useCallback, useEffect, useState } from 'react';
import { ErrorAlert } from '@/components/ErrorAlert';
import { LoadingSpinner } from '@/components/LoadingSpinner';
import { apiClient, getErrorMessage } from '@/lib/api';
import { formatDate, formatMoney, formatNumber, formatWeek } from '@/utils/format';
import type { BreakdownRow, Overview as OverviewData, OverviewScope, Period, TopOfWeek, TrendWeek } from '@/types/report';

const PERIODS: { value: Period; label: string }[] = [
  { value: 'week', label: 'This week' },
  { value: 'month', label: 'This month' },
  { value: 'year', label: 'This year' },
];

/** What a row in the breakdown is called at each level. */
const GROUP_LABEL: Record<OverviewScope, string> = {
  zone: 'Fellowship',
  fellowship: 'Senior cell',
  'senior-cell': 'Cell',
};

export function useOverview(scope: OverviewScope, id: string | null | undefined, period: Period) {
  const [data, setData] = useState<OverviewData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const load = useCallback(async () => {
    if (!id) return;
    setIsLoading(true);
    setError(null);
    try {
      const { data } = await apiClient.get<OverviewData>(`/api/dashboards/overview/${scope}/${id}`, {
        params: { period },
      });
      setData(data);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setIsLoading(false);
    }
  }, [scope, id, period]);

  useEffect(() => {
    load();
  }, [load]);

  return { data, error, isLoading, reload: load };
}

export function PeriodTabs({ value, onChange }: { value: Period; onChange: (p: Period) => void }) {
  return (
    <div role="tablist" aria-label="Period" className="inline-flex rounded-lg border border-gray-200 bg-white p-1">
      {PERIODS.map((p) => (
        <button
          key={p.value}
          role="tab"
          aria-selected={value === p.value}
          onClick={() => onChange(p.value)}
          className={`rounded-md px-3 py-1.5 text-sm font-medium ${
            value === p.value ? 'bg-navy text-white' : 'text-slate-600 hover:text-navy'
          }`}
        >
          {p.label}
        </button>
      ))}
    </div>
  );
}

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-lg border border-gray-200 bg-white px-4 py-3">
      <p className="text-xs font-medium text-slate-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums text-navy">{value}</p>
      {hint && <p className="mt-0.5 text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

type Metric = 'attendance' | 'souls_won' | 'giving' | 'submission_rate';

const METRICS: { value: Metric; label: string }[] = [
  { value: 'attendance', label: 'Attendance' },
  { value: 'souls_won', label: 'Souls won' },
  { value: 'giving', label: 'Giving' },
  { value: 'submission_rate', label: 'Reports in' },
];

/** Twelve weeks of one measure as bars. One series, so no legend; the tab names it. */
export function TrendChart({ trend, currency }: { trend: TrendWeek[]; currency: string }) {
  const [metric, setMetric] = useState<Metric>('attendance');
  const [hover, setHover] = useState<number | null>(null);

  const show = (v: number) =>
    metric === 'giving' ? formatMoney(v, currency) : metric === 'submission_rate' ? `${v}%` : formatNumber(v);

  const values = trend.map((w) => w[metric]);
  const max = metric === 'submission_rate' ? 100 : Math.max(...values, 1);
  const W = 640;
  const H = 200;
  const pad = { top: 12, right: 8, bottom: 24, left: 8 };
  const plotH = H - pad.top - pad.bottom;
  const slot = (W - pad.left - pad.right) / Math.max(trend.length, 1);
  const barW = Math.min(28, slot - 6);
  const empty = values.every((v) => v === 0);

  return (
    <section className="rounded-lg border border-gray-200 bg-white p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-serif text-lg text-navy">Last 12 weeks</h2>
        <div className="flex gap-1 text-sm">
          {METRICS.map((m) => (
            <button
              key={m.value}
              onClick={() => setMetric(m.value)}
              className={`rounded-md px-2.5 py-1 ${
                metric === m.value ? 'bg-slate-100 font-medium text-navy' : 'text-slate-500 hover:text-navy'
              }`}
            >
              {m.label}
            </button>
          ))}
        </div>
      </div>

      <div className="relative mt-4">
        {empty ? (
          <p className="py-16 text-center text-sm text-slate-500">No reports in these weeks yet.</p>
        ) : (
          <svg viewBox={`0 0 ${W} ${H}`} className="h-52 w-full" role="img" aria-label={`${metric} per week`}>
            {[0.5, 1].map((f) => (
              <line
                key={f}
                x1={pad.left}
                x2={W - pad.right}
                y1={pad.top + plotH * (1 - f)}
                y2={pad.top + plotH * (1 - f)}
                stroke="#E5E7EB"
                strokeDasharray="2 4"
              />
            ))}
            <line x1={pad.left} x2={W - pad.right} y1={pad.top + plotH} y2={pad.top + plotH} stroke="#CBD5E1" />
            {trend.map((w, i) => {
              const v = values[i];
              const h = v > 0 ? Math.max((v / max) * plotH, 3) : 0;
              const x = pad.left + slot * i + (slot - barW) / 2;
              const last = i === trend.length - 1;
              return (
                <g
                  key={w.week_start}
                  onMouseEnter={() => setHover(i)}
                  onMouseLeave={() => setHover(null)}
                >
                  {/* Hit target is the whole column, not just the bar */}
                  <rect x={pad.left + slot * i} y={pad.top} width={slot} height={plotH} fill="transparent" />
                  <path
                    d={roundedTop(x, pad.top + plotH - h, barW, h, 4)}
                    fill={last ? '#C9A646' : '#10295B'}
                    opacity={hover === null || hover === i ? 1 : 0.45}
                  />
                  {(i % 2 === 1 || last) && (
                    <text x={x + barW / 2} y={H - 6} textAnchor="middle" className="fill-slate-400 text-[11px]">
                      {formatWeek(w.week_start)}
                    </text>
                  )}
                </g>
              );
            })}
          </svg>
        )}
        {hover !== null && trend[hover] && (
          <div
            className="pointer-events-none absolute top-0 -translate-x-1/2 rounded-md bg-navy px-2.5 py-1.5 text-xs text-white shadow"
            style={{ left: `${((hover + 0.5) / trend.length) * 100}%` }}
          >
            <p className="text-white/70">Week of {formatWeek(trend[hover].week_start)}</p>
            <p className="font-semibold">{show(values[hover])}</p>
            <p className="text-white/70">{trend[hover].reports} report(s)</p>
          </div>
        )}
      </div>
    </section>
  );
}

/** A bar with only its top corners rounded, anchored to the baseline. */
function roundedTop(x: number, y: number, w: number, h: number, r: number) {
  if (h <= 0) return '';
  const rr = Math.min(r, h, w / 2);
  return `M${x},${y + h} V${y + rr} Q${x},${y} ${x + rr},${y} H${x + w - rr} Q${x + w},${y} ${x + w},${y + rr} V${y + h} Z`;
}

/** Which unit the banner celebrates at each level. */
const TOP_LABEL: Record<OverviewScope, string> = {
  zone: 'Top fellowship',
  fellowship: 'Top senior cell',
  'senior-cell': 'Top cell',
};

function TopBanner({ top, scope, href }: { top: TopOfWeek; scope: OverviewScope; href?: string | null }) {
  const initials = (top.name || '?')
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]!.toUpperCase())
    .join('');
  const facts = [
    scope === 'senior-cell' ? null : `${top.submission_rate}% of cells reported`,
    `${formatNumber(top.attendance)} attendance`,
    `${formatNumber(top.souls_won)} soul${top.souls_won === 1 ? '' : 's'} won`,
    top.first_timers ? `${formatNumber(top.first_timers)} first timer${top.first_timers === 1 ? '' : 's'}` : null,
  ].filter(Boolean);

  const body = (
    <>
      <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full border-2 border-gold bg-white text-base font-semibold text-navy">
        {initials}
      </div>
      <div className="min-w-0 flex-1">
        <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-gold">
          {TOP_LABEL[scope]} of {top.is_this_week ? 'the week' : 'last week'}
        </p>
        <p className="mt-0.5 truncate text-lg font-semibold">{top.name}</p>
        <p className="text-sm text-white/75">
          {top.leader_name && <span className="text-white/90">{top.leader_name} · </span>}
          {facts.join(' · ')}
        </p>
      </div>
      <p className="hidden shrink-0 text-xs text-white/60 sm:block">Week of {formatWeek(top.week_start)}</p>
    </>
  );

  const cls = 'flex items-center gap-4 rounded-lg bg-navy px-5 py-4 text-white';
  return href ? (
    <Link href={href} className={`${cls} hover:bg-navy/95`}>
      {body}
    </Link>
  ) : (
    <section className={cls}>{body}</section>
  );
}

function ThisWeek({ data }: { data: OverviewData }) {
  const { on_time, late, missing, missing_cells, week_start } = data.this_week;
  const total = on_time + late + missing;
  const pct = (n: number) => (total ? (n / total) * 100 : 0);
  return (
    <section className="rounded-lg border border-gray-200 bg-white p-5">
      <h2 className="font-serif text-lg text-navy">This week</h2>
      <p className="text-xs text-slate-500">Week of {formatDate(week_start)}</p>

      <div className="mt-4 flex h-2.5 overflow-hidden rounded-full bg-slate-100" aria-hidden>
        <div className="bg-forest-green" style={{ width: `${pct(on_time)}%` }} />
        <div className="ml-0.5 bg-gold" style={{ width: `${pct(late)}%` }} />
      </div>
      <dl className="mt-3 grid grid-cols-3 gap-2 text-sm">
        <div>
          <dt className="flex items-center gap-1.5 text-slate-500">
            <span className="h-2 w-2 rounded-full bg-forest-green" /> On time
          </dt>
          <dd className="font-semibold tabular-nums text-navy">{on_time}</dd>
        </div>
        <div>
          <dt className="flex items-center gap-1.5 text-slate-500">
            <span className="h-2 w-2 rounded-full bg-gold" /> Late
          </dt>
          <dd className="font-semibold tabular-nums text-navy">{late}</dd>
        </div>
        <div>
          <dt className="flex items-center gap-1.5 text-slate-500">
            <span className="h-2 w-2 rounded-full bg-slate-200" /> Not in yet
          </dt>
          <dd className="font-semibold tabular-nums text-navy">{missing}</dd>
        </div>
      </dl>

      {missing_cells.length > 0 && (
        <div className="mt-4 border-t border-gray-100 pt-3">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Waiting on</p>
          <ul className="mt-2 max-h-56 space-y-1.5 overflow-y-auto pr-1 text-sm">
            {missing_cells.map((c) => (
              <li key={c.cell_id} className="flex justify-between gap-3">
                <span className="truncate text-slate-800">{c.cell_name}</span>
                <span className="shrink-0 truncate text-slate-500">{c.leader_name || c.group_name || ''}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

function Breakdown({
  rows,
  scope,
  hrefFor,
}: {
  rows: BreakdownRow[];
  scope: OverviewScope;
  hrefFor?: (row: BreakdownRow) => string | null;
}) {
  if (rows.length === 0) return null;
  return (
    <section className="overflow-hidden rounded-lg border border-gray-200 bg-white">
      <h2 className="px-5 pt-5 font-serif text-lg text-navy">By {GROUP_LABEL[scope].toLowerCase()}</h2>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-5 py-2 font-medium">{GROUP_LABEL[scope]}</th>
              {scope !== 'senior-cell' && <th className="px-3 py-2 text-right font-medium">Cells</th>}
              <th className="px-3 py-2 text-right font-medium">Reports in</th>
              <th className="px-3 py-2 text-right font-medium">Attendance</th>
              <th className="px-3 py-2 text-right font-medium">Souls</th>
              <th className="px-3 py-2 text-right font-medium">Giving</th>
              <th className="px-5 py-2 text-right font-medium">To review</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {rows.map((row) => {
              const href = hrefFor?.(row);
              return (
                <tr key={row.id} className="hover:bg-slate-50">
                  <td className="px-5 py-2.5">
                    {href ? (
                      <Link href={href} className="font-medium text-navy hover:underline">
                        {row.name}
                      </Link>
                    ) : (
                      <span className="font-medium text-navy">{row.name}</span>
                    )}
                    {row.leader_name && <p className="text-xs text-slate-500">{row.leader_name}</p>}
                  </td>
                  {scope !== 'senior-cell' && <td className="px-3 py-2.5 text-right tabular-nums">{row.cells}</td>}
                  <td className="px-3 py-2.5 text-right tabular-nums">
                    {scope === 'senior-cell' ? row.reports : `${row.submission_rate}%`}
                  </td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{formatNumber(row.attendance)}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{formatNumber(row.souls_won)}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{formatMoney(row.giving, row.currency)}</td>
                  <td className="px-5 py-2.5 text-right tabular-nums">
                    {row.pending_review > 0 ? (
                      <span className="rounded-full bg-gold/15 px-2 py-0.5 text-xs font-semibold text-navy">
                        {row.pending_review}
                      </span>
                    ) : (
                      <span className="text-slate-400">—</span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export function Overview({
  scope,
  id,
  hrefFor,
  reviewHref,
}: {
  scope: OverviewScope;
  id: string | null | undefined;
  /** Where a breakdown row links to, if anywhere. */
  hrefFor?: (row: BreakdownRow) => string | null;
  /** Where "reports waiting for review" links to. */
  reviewHref?: string;
}) {
  const [period, setPeriod] = useState<Period>('month');
  const { data, error, isLoading } = useOverview(scope, id, period);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <PeriodTabs value={period} onChange={setPeriod} />
        {data && (
          <p className="text-sm text-slate-500">
            {formatDate(data.period_start)} – {formatDate(data.period_end)}
          </p>
        )}
      </div>

      {error && <ErrorAlert message={error} />}
      {isLoading && !data && (
        <div className="py-16">
          <LoadingSpinner />
        </div>
      )}

      {data && (
        <div className={`space-y-5 ${isLoading ? 'opacity-60' : ''}`}>
          {data.review.pending > 0 && reviewHref && (
            <Link
              href={reviewHref}
              className="flex items-center justify-between rounded-lg border border-gold/40 bg-gold/10 px-4 py-3 text-sm text-navy hover:bg-gold/15"
            >
              <span>
                <strong>{data.review.pending}</strong> report{data.review.pending === 1 ? '' : 's'} waiting for review
              </span>
              <span aria-hidden>→</span>
            </Link>
          )}

          {data.top_of_week && (
            <TopBanner
              top={data.top_of_week}
              scope={scope}
              href={(() => {
                const row = data.breakdown.find((r) => r.id === data.top_of_week?.id);
                return row && hrefFor ? hrefFor(row) : null;
              })()}
            />
          )}

          <div className="grid grid-cols-2 gap-3 lg:grid-cols-6">
            <Stat
              label="Reports in"
              value={`${data.totals.submission_rate}%`}
              hint={`${data.totals.reports} of ${data.totals.cells * data.weeks_in_period}`}
            />
            <Stat label="Attendance" value={formatNumber(data.totals.attendance)} />
            <Stat label="First timers" value={formatNumber(data.totals.first_timers)} />
            <Stat label="New members" value={formatNumber(data.totals.new_members)} />
            <Stat label="Souls won" value={formatNumber(data.totals.souls_won)} />
            <Stat
              label="Giving"
              value={formatMoney(data.totals.giving, data.totals.currency)}
              hint={Object.entries(data.totals.giving_other_currencies || {})
                .map(([c, v]) => `+ ${formatMoney(v, c)}`)
                .join(' ') || undefined}
            />
          </div>

          <div className="grid gap-5 lg:grid-cols-3">
            <div className="lg:col-span-2">
              <TrendChart trend={data.trend} currency={data.totals.currency} />
            </div>
            <ThisWeek data={data} />
          </div>

          <Breakdown rows={data.breakdown} scope={scope} hrefFor={hrefFor} />
        </div>
      )}
    </div>
  );
}
