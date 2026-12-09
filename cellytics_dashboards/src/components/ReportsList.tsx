'use client';

/**
 * Reports in the signed-in user's scope, newest first, with the filters a
 * pastor actually uses: what still needs review, and which week.
 */

import Link from 'next/link';
import { useCallback, useEffect, useState } from 'react';
import { Button } from '@/components/Button';
import { ErrorAlert } from '@/components/ErrorAlert';
import { LoadingSpinner } from '@/components/LoadingSpinner';
import { ReviewBadge } from '@/components/ReportView';
import { apiClient, downloadFile, getErrorMessage } from '@/lib/api';
import { formatDate, formatMoney, formatNumber } from '@/utils/format';
import type { ReportList, ReviewStatus } from '@/types/report';

const PAGE = 50;

const REVIEW_FILTERS: { value: ReviewStatus | ''; label: string }[] = [
  { value: 'pending', label: 'To review' },
  { value: 'changes_requested', label: 'Sent back' },
  { value: 'approved', label: 'Approved' },
  { value: '', label: 'All' },
];

export interface ReportsScope {
  zone_id?: string;
  fellowship_id?: string;
  senior_cell_id?: string;
}

export function ReportsList({ scope, initialReview = 'pending' }: { scope: ReportsScope; initialReview?: ReviewStatus | '' }) {
  const [review, setReview] = useState<ReviewStatus | ''>(initialReview);
  const [week, setWeek] = useState('');
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<ReportList | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [exporting, setExporting] = useState(false);

  const params = {
    ...scope,
    review_status: review || undefined,
    week_start: week || undefined,
  };
  const key = JSON.stringify(params);

  const load = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const { data } = await apiClient.get<ReportList>('/api/reports', {
        params: { ...JSON.parse(key), limit: PAGE, offset },
      });
      setData(data);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setIsLoading(false);
    }
  }, [key, offset]);

  useEffect(() => {
    load();
  }, [load]);

  const exportCsv = async () => {
    setExporting(true);
    try {
      await downloadFile('/api/reports/export.csv', params, 'cell-reports.csv');
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setExporting(false);
    }
  };

  /** Week inputs give any day; reports are keyed by the Monday. */
  const toMonday = (value: string) => {
    if (!value) return '';
    const d = new Date(`${value}T00:00:00`);
    d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
    const pad = (n: number) => String(n).padStart(2, '0');
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  };

  const reports = data?.reports ?? [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-wrap items-end gap-3">
          <div className="inline-flex rounded-lg border border-gray-200 bg-white p-1">
            {REVIEW_FILTERS.map((f) => (
              <button
                key={f.label}
                onClick={() => {
                  setReview(f.value);
                  setOffset(0);
                }}
                className={`rounded-md px-3 py-1.5 text-sm font-medium ${
                  review === f.value ? 'bg-navy text-white' : 'text-slate-600 hover:text-navy'
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>
          <label className="text-sm text-slate-600">
            <span className="sr-only">Week</span>
            <input
              type="date"
              value={week}
              onChange={(e) => {
                setWeek(toMonday(e.target.value));
                setOffset(0);
              }}
              className="rounded-lg border-gray-300 py-1.5 text-sm"
              aria-label="Week containing"
            />
          </label>
          {week && (
            <button className="text-sm text-slate-500 underline" onClick={() => setWeek('')}>
              Any week
            </button>
          )}
        </div>
        <Button variant="secondary" onClick={exportCsv} loading={exporting}>
          Export CSV
        </Button>
      </div>

      {error && <ErrorAlert message={error} onClose={() => setError(null)} />}

      <div className="overflow-hidden rounded-lg border border-gray-200 bg-white">
        {isLoading && !data ? (
          <div className="py-16">
            <LoadingSpinner />
          </div>
        ) : reports.length === 0 ? (
          <p className="px-5 py-14 text-center text-sm text-slate-500">
            {review === 'pending' ? 'Nothing waiting for review.' : 'No reports match these filters.'}
          </p>
        ) : (
          <div className={`overflow-x-auto ${isLoading ? 'opacity-60' : ''}`}>
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-2 font-medium">Cell</th>
                  <th className="px-3 py-2 font-medium">Meeting</th>
                  <th className="px-3 py-2 text-right font-medium">Attendance</th>
                  <th className="px-3 py-2 text-right font-medium">Souls</th>
                  <th className="px-3 py-2 text-right font-medium">Giving</th>
                  <th className="px-3 py-2 font-medium">Photos</th>
                  <th className="px-5 py-2 font-medium">Review</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {reports.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50">
                    <td className="px-5 py-2.5">
                      <Link href={`/dashboard/reports/${r.id}`} className="font-medium text-navy hover:underline">
                        {r.cell_name}
                      </Link>
                      <p className="text-xs text-slate-500">
                        {r.senior_cell_name}
                        {r.cell_leader_name ? ` · ${r.cell_leader_name}` : ''}
                      </p>
                    </td>
                    <td className="px-3 py-2.5">
                      {formatDate(r.meeting_date)}
                      {r.status === 'late' && <span className="ml-1.5 text-xs text-slate-500">late</span>}
                    </td>
                    <td className="px-3 py-2.5 text-right tabular-nums">{formatNumber(r.total_attendance)}</td>
                    <td className="px-3 py-2.5 text-right tabular-nums">{r.souls_won}</td>
                    <td className="px-3 py-2.5 text-right tabular-nums">{formatMoney(r.finance_total, r.currency)}</td>
                    <td className="px-3 py-2.5 tabular-nums text-slate-600">{r.photo_count || '—'}</td>
                    <td className="px-5 py-2.5">
                      <ReviewBadge status={r.review_status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {data && (offset > 0 || data.count === PAGE) && (
        <div className="flex items-center justify-end gap-2">
          <Button variant="secondary" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
            Newer
          </Button>
          <Button variant="secondary" disabled={data.count < PAGE} onClick={() => setOffset(offset + PAGE)}>
            Older
          </Button>
        </div>
      )}
    </div>
  );
}
