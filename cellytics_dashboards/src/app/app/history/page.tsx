'use client';

import Link from 'next/link';
import { useAuth } from '@/context/AuthContext';
import { useSync } from '@/components/leader/AppShell';
import { ScreenHeader } from '@/components/leader/ScreenHeader';
import { useCached } from '@/lib/leader';
import { formatMoney } from '@/utils/format';
import type { ReportList, ReviewStatus } from '@/types/report';

const REVIEW: Record<ReviewStatus, { label: string; style: string }> = {
  pending: { label: 'Sent', style: 'bg-slate-100 text-slate-600' },
  approved: { label: 'Approved', style: 'bg-forest-green/15 text-emerald-800' },
  changes_requested: { label: 'Changes requested', style: 'bg-orange-accent/15 text-orange-800' },
};

export default function HistoryPage() {
  const { user } = useAuth();
  const { sentVersion, waiting } = useSync();
  const { data, error, isStale } = useCached<ReportList>(
    user?.cell_id ? '/api/reports' : null,
    { cell_id: user?.cell_id, limit: 60 },
    sentVersion
  );

  return (
    <div>
      <ScreenHeader title="Reports" />
      <div className="space-y-2 px-4">
        {isStale && <p className="text-xs text-slate-500">Showing the last saved list. Connect to refresh.</p>}

        {waiting.map((w) => (
          <div key={w.client_id} className="rounded-2xl border border-dashed border-gray-300 px-4 py-3">
            <p className="text-sm font-semibold text-slate-800">
              {new Date(`${w.meeting_date}T00:00:00`).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' })}
            </p>
            <p className="text-xs text-slate-500">{w.error ? 'Not accepted, open Home to fix it' : 'Waiting to send'}</p>
          </div>
        ))}

        {data?.reports.map((r) => (
          <Link key={r.id} href={`/app/history/${r.id}`} className="flex items-center gap-3 rounded-2xl bg-white px-4 py-3 active:bg-slate-50">
            <div className="w-11 shrink-0 text-center">
              <p className="font-serif text-xl leading-none text-navy">{r.meeting_date?.slice(8, 10)}</p>
              <p className="text-[11px] uppercase text-slate-500">
                {r.meeting_date ? new Date(`${r.meeting_date.slice(0, 10)}T00:00:00`).toLocaleDateString(undefined, { month: 'short' }) : ''}
              </p>
            </div>
            <div className="min-w-0 flex-1">
              <p className="text-sm text-slate-800">
                {r.total_attendance} present · {r.souls_won} soul{r.souls_won === 1 ? '' : 's'}
              </p>
              <p className="text-xs tabular-nums text-slate-500">{formatMoney(r.finance_total, r.currency)}</p>
            </div>
            <span className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-semibold ${REVIEW[r.review_status].style}`}>
              {r.status === 'late' && r.review_status === 'pending' ? 'Sent late' : REVIEW[r.review_status].label}
            </span>
          </Link>
        ))}

        {data && data.reports.length === 0 && waiting.length === 0 && (
          <p className="py-16 text-center text-sm text-slate-500">Your sent reports will appear here.</p>
        )}
        {!data && error && <p className="py-16 text-center text-sm text-slate-500">{error}</p>}
      </div>
    </div>
  );
}
