'use client';

import Link from 'next/link';
import { useAuth } from '@/context/AuthContext';
import { useSync } from '@/components/leader/AppShell';
import { BellIcon, CloudOffIcon } from '@/components/leader/icons';
import { Streak } from '@/components/leader/Streak';
import { lastDay, useCached, type CellDashboard, type NotificationList } from '@/lib/leader';
import { discardFromOutbox, retryItem } from '@/lib/outbox';
import type { ReportList } from '@/types/report';

function WaitingReports() {
  const { waiting, online, syncing, syncNow } = useSync();
  if (waiting.length === 0) return null;
  const refused = waiting.filter((w) => w.error);
  const pending = waiting.length - refused.length;

  return (
    <div className="space-y-2">
      {pending > 0 && (
        <div className="flex items-center gap-3 rounded-xl border border-gray-200 bg-white px-4 py-3">
          <span className="text-slate-500">
            <CloudOffIcon />
          </span>
          <p className="flex-1 text-sm text-slate-700">
            {pending} report{pending === 1 ? '' : 's'} saved on this phone.{' '}
            {online ? 'Sending…' : 'It will send when you are back online.'}
          </p>
          {online && (
            <button
              onClick={syncNow}
              disabled={syncing}
              className="text-sm font-semibold text-navy disabled:opacity-50"
            >
              {syncing ? 'Sending' : 'Send now'}
            </button>
          )}
        </div>
      )}
      {refused.map((item) => (
        <div key={item.client_id} className="rounded-xl border border-orange-accent/40 bg-orange-accent/10 px-4 py-3">
          <p className="text-sm font-medium text-slate-900">
            Report for {new Date(`${item.meeting_date}T00:00:00`).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })} was not accepted
          </p>
          <p className="mt-0.5 text-sm text-slate-700">{item.error}</p>
          <div className="mt-2 flex gap-4 text-sm font-semibold">
            <Link href={`/app/report?draft=${item.client_id}`} className="text-navy">
              Fix it
            </Link>
            <button className="text-navy" onClick={() => { retryItem(item.client_id); syncNow(); }}>
              Try again
            </button>
            <button
              className="text-slate-500"
              onClick={() => window.confirm('Discard this report? It has not been sent.') && discardFromOutbox(item.client_id)}
            >
              Discard
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}

function ThisWeek({ dashboard }: { dashboard: CellDashboard }) {
  const { sentVersion, waiting } = useSync();
  const { data } = useCached<ReportList>(
    '/api/reports',
    { cell_id: dashboard.cell_id, week_start: dashboard.week_start, limit: 1 },
    sentVersion
  );
  const report = data?.reports[0];
  const queued = waiting.some((w) => !w.report_id && w.payload.cell_id === dashboard.cell_id && !w.error);
  const deadline = lastDay(dashboard.week_start).toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'short' });

  if (report) {
    const sentBack = report.review_status === 'changes_requested';
    return (
      <section className="rounded-2xl bg-white p-5 shadow-[0_1px_0_rgba(16,41,91,0.06)]">
        <p className="text-xs font-medium uppercase tracking-[0.14em] text-slate-500">This week</p>
        <h2 className="mt-1 font-serif text-2xl text-navy">
          {sentBack ? 'Changes requested' : report.review_status === 'approved' ? 'Report approved' : 'Report sent'}
        </h2>
        <p className="mt-1 text-sm text-slate-600">
          {report.status === 'late' ? 'Sent after the deadline. ' : 'Sent on time. '}
          {report.total_attendance} present, {report.souls_won} soul{report.souls_won === 1 ? '' : 's'} won.
        </p>
        <div className="mt-4 flex gap-2">
          <Link href={`/app/history/${report.id}`} className="flex-1 rounded-xl border border-gray-200 py-2.5 text-center text-sm font-semibold text-navy">
            View
          </Link>
          {report.edits_remaining > 0 && (
            <Link
              href={`/app/report?edit=${report.id}`}
              className={`flex-1 rounded-xl py-2.5 text-center text-sm font-semibold ${
                sentBack ? 'bg-navy text-white' : 'border border-gray-200 text-navy'
              }`}
            >
              {sentBack ? 'Correct and resend' : `Edit (${report.edits_remaining} left)`}
            </Link>
          )}
        </div>
      </section>
    );
  }

  return (
    <section className="rounded-2xl bg-white p-5 shadow-[0_1px_0_rgba(16,41,91,0.06)]">
      <p className="text-xs font-medium uppercase tracking-[0.14em] text-slate-500">This week</p>
      <h2 className="mt-1 font-serif text-2xl text-navy">{queued ? 'Report saved' : 'Report not sent yet'}</h2>
      <p className="mt-1 text-sm text-slate-600">
        {queued ? 'It is on this phone and will send by itself.' : `Send it by ${deadline}.`}
      </p>
      {!queued && (
        <Link href="/app/report" className="mt-4 block rounded-xl bg-navy py-3 text-center text-sm font-semibold text-white">
          Write this week’s report
        </Link>
      )}
    </section>
  );
}

export default function LeaderHome() {
  const { user } = useAuth();
  const { sentVersion } = useSync();
  const dashboard = useCached<CellDashboard>(user?.cell_id ? `/api/dashboards/cell/${user.cell_id}` : null, undefined, sentVersion);
  const alerts = useCached<NotificationList>('/api/notifications', { limit: 20 });

  const sentBack = alerts.data?.notifications.find((n) => !n.is_read && n.type === 'report_review');
  const firstName = user?.name?.split(' ')[0] ?? '';

  return (
    <div className="space-y-4 px-4 pt-[max(env(safe-area-inset-top),1rem)]">
      <header className="flex items-center justify-between pb-1">
        <p className="font-serif text-sm font-bold tracking-[0.22em] text-navy">CELLYTICS</p>
        <Link href="/app/alerts" className="relative p-1 text-navy" aria-label="Messages">
          <BellIcon />
          {(alerts.data?.unread_count ?? 0) > 0 && (
            <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-gold px-1 text-[10px] font-bold text-navy">
              {alerts.data?.unread_count}
            </span>
          )}
        </Link>
      </header>

      <div>
        <h1 className="font-serif text-3xl text-navy">Hello, {firstName}</h1>
        <p className="text-sm text-slate-500">{user?.cell_name}{user?.senior_cell_name ? ` · ${user.senior_cell_name}` : ''}</p>
      </div>

      <WaitingReports />

      {sentBack && (
        <Link
          href={sentBack.data.report_id ? `/app/history/${sentBack.data.report_id}` : '/app/alerts'}
          className="block rounded-xl border border-orange-accent/40 bg-orange-accent/10 px-4 py-3"
        >
          <p className="text-sm font-semibold text-slate-900">Your pastor sent a report back</p>
          <p className="mt-0.5 line-clamp-2 text-sm text-slate-700">{sentBack.message}</p>
        </Link>
      )}

      {dashboard.data ? (
        <>
          <ThisWeek dashboard={dashboard.data} />
          <Streak weeks={dashboard.data.submission_streak} />
          <p className="px-1 text-xs text-slate-500">
            Your cell meets on {dashboard.data.default_meeting_day.charAt(0).toUpperCase() + dashboard.data.default_meeting_day.slice(1)}s.
            Reports for a week close on Saturday night.
          </p>
        </>
      ) : dashboard.error ? (
        <p className="rounded-xl bg-white p-5 text-sm text-slate-600">{dashboard.error}</p>
      ) : (
        <div className="h-40 animate-pulse rounded-2xl bg-white" />
      )}
    </div>
  );
}
