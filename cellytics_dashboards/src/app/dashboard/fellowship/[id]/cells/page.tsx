'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import { ErrorAlert } from '@/components/ErrorAlert';
import { SuccessAlert } from '@/components/SuccessAlert';
import { LoadingSpinner } from '@/components/LoadingSpinner';
import { Button } from '@/components/Button';
import { Page } from '@/components/Page';
import CreateUnitModal, { type CreateUnitResult, type CreateUnitValues } from '@/components/CreateUnitModal';
import { apiClient, getErrorMessage } from '@/lib/api';
import { currentWeekStart, formatMoney, formatNumber } from '@/utils/format';
import type { CellResponse, ReportsResponse, SeniorCellResponse, ZoneReport } from '@/types/zone';

type WeekStatus = 'submitted' | 'late' | 'missing';

interface CellRow extends CellResponse {
  senior_cell_name: string;
  report?: ZoneReport;
  weekStatus: WeekStatus;
}

const STATUS_STYLE: Record<WeekStatus, string> = {
  submitted: 'bg-green-50 text-green-700',
  late: 'bg-amber-50 text-amber-800',
  missing: 'bg-red-50 text-red-700',
};
const STATUS_LABEL: Record<WeekStatus, string> = {
  submitted: 'On time',
  late: 'Late',
  missing: 'No report',
};

export default function CellsPage() {
  const params = useParams();
  const fellowshipId = params?.id as string;

  const [seniorCells, setSeniorCells] = useState<SeniorCellResponse[]>([]);
  const [rows, setRows] = useState<CellRow[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [filter, setFilter] = useState<WeekStatus | ''>('');
  const [showCreate, setShowCreate] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const weekStart = useMemo(currentWeekStart, []);

  const load = useCallback(async () => {
    if (!fellowshipId) return;
    setError(null);
    try {
      const [scRes, cellRes, reportRes] = await Promise.all([
        apiClient.get<SeniorCellResponse[]>('/api/admin/senior-cells', { params: { fellowship_id: fellowshipId } }),
        apiClient.get<CellResponse[]>('/api/admin/cells', { params: { fellowship_id: fellowshipId } }),
        apiClient.get<ReportsResponse>('/api/reports', {
          params: { fellowship_id: fellowshipId, week_start: weekStart, limit: 500 },
        }),
      ]);
      const scNames = new Map(scRes.data.map((sc) => [sc.id, sc.name]));
      const reportByCell = new Map(reportRes.data.reports.map((r) => [r.cell_id, r]));
      setSeniorCells(scRes.data);
      setRows(
        cellRes.data.map((cell) => {
          const report = reportByCell.get(cell.id);
          return {
            ...cell,
            senior_cell_name: scNames.get(cell.senior_cell_id) ?? '',
            report,
            weekStatus: !report ? 'missing' : report.status === 'late' ? 'late' : 'submitted',
          };
        })
      );
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setIsLoading(false);
    }
  }, [fellowshipId, weekStart]);

  useEffect(() => {
    load();
  }, [load]);

  const createCell = async (values: CreateUnitValues): Promise<CreateUnitResult> => {
    try {
      const { data } = await apiClient.post<CreateUnitResult>('/api/admin/cells', values);
      await load();
      return data;
    } catch (err) {
      throw new Error(getErrorMessage(err));
    }
  };

  const regenerate = async (cell: CellRow) => {
    if (!window.confirm(`Issue a new login code for ${cell.name}? The old code will stop working immediately.`)) return;
    setBusyId(cell.id);
    setError(null);
    try {
      const { data } = await apiClient.patch<CellResponse>(`/api/admin/cells/${cell.id}/regenerate-code`);
      setSuccess(`New login code for ${cell.name}: ${data.login_code}`);
      await load();
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusyId(null);
    }
  };

  const nudge = async (cell: CellRow) => {
    setBusyId(cell.id);
    setError(null);
    try {
      const { data } = await apiClient.post<{ leader_name: string }>(
        `/api/notifications/send-nudge/${cell.id}`,
        { message: `Reminder: please submit this week's report for ${cell.name}.` }
      );
      setSuccess(`Reminder sent to ${data.leader_name}.`);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusyId(null);
    }
  };

  const visible = filter ? rows.filter((r) => r.weekStatus === filter) : rows;
  const counts = rows.reduce(
    (acc, r) => ({ ...acc, [r.weekStatus]: acc[r.weekStatus] + 1 }),
    { submitted: 0, late: 0, missing: 0 } as Record<WeekStatus, number>
  );

  const actions = (cell: CellRow) => (
    <div className="flex flex-wrap gap-4">
      {cell.report ? (
        <Link href={`/dashboard/reports/${cell.report.id}`} className="font-medium text-navy hover:underline">
          View report
        </Link>
      ) : (
        <button onClick={() => nudge(cell)} disabled={busyId === cell.id}
          className="font-medium text-navy hover:underline disabled:opacity-50">
          Send reminder
        </button>
      )}
      <button onClick={() => regenerate(cell)} disabled={busyId === cell.id}
        className="text-slate-600 hover:text-navy disabled:opacity-50">
        New code
      </button>
    </div>
  );

  const badge = (cell: CellRow) => (
    <span className={`whitespace-nowrap rounded px-2 py-0.5 text-xs font-medium ${STATUS_STYLE[cell.weekStatus]}`}>
      {STATUS_LABEL[cell.weekStatus]}
    </span>
  );

  return (
    <Page
      wide
      eyebrow={<Link href={`/dashboard/fellowship/${fellowshipId}`} className="hover:text-navy">← Fellowship</Link>}
      title="Cells"
      subtitle={`Week of ${new Date(`${weekStart}T00:00:00`).toLocaleDateString()}`}
      actions={
        <Button onClick={() => setShowCreate(true)} disabled={seniorCells.length === 0}
          title={seniorCells.length === 0 ? 'Create a senior cell first' : undefined}>
          New cell
        </Button>
      }
    >
      {isLoading ? <LoadingSpinner /> : (<>

        {success && <SuccessAlert message={success} onClose={() => setSuccess(null)} />}
        {error && <ErrorAlert message={error} onClose={() => setError(null)} />}

        <div className="mb-5 flex flex-wrap gap-2">
          {([['', `All (${rows.length})`], ['submitted', `On time (${counts.submitted})`],
            ['late', `Late (${counts.late})`], ['missing', `No report (${counts.missing})`]] as const).map(
            ([value, label]) => (
              <button
                key={value}
                onClick={() => setFilter(value)}
                aria-pressed={filter === value}
                className={`rounded-full px-3 py-1.5 text-sm ${
                  filter === value ? 'bg-navy text-white' : 'border border-gray-200 bg-white text-slate-700 hover:bg-slate-50'
                }`}
              >
                {label}
              </button>
            )
          )}
        </div>

        {visible.length === 0 ? (
          <div className="rounded-lg border border-gray-200 bg-white p-6 text-center text-slate-500">
            {rows.length === 0
              ? seniorCells.length === 0
                ? 'No senior cells yet. Create a senior cell first, then add cells to it.'
                : 'No cells yet.'
              : 'No cells match this filter.'}
          </div>
        ) : (
          <>
          <ul className="divide-y divide-gray-100 rounded-lg border border-gray-200 bg-white md:hidden">
            {visible.map((cell) => (
              <li key={cell.id} className="space-y-1 px-4 py-3 text-sm">
                <div className="flex items-start justify-between gap-3">
                  <p className="font-medium text-slate-900">{cell.name}</p>
                  {badge(cell)}
                </div>
                <p className="text-xs text-slate-500">
                  {cell.senior_cell_name} · {cell.leader_name || 'No leader'}
                  {cell.login_code && <> · <span className="font-mono">{cell.login_code}</span></>}
                </p>
                {cell.report && (
                  <p className="text-xs text-slate-600">
                    {formatNumber(cell.report.total_attendance)} attended · {formatNumber(cell.report.souls_won)} souls · {formatMoney(cell.report.finance_total, cell.report.currency)}
                  </p>
                )}
                <div className="pt-1">{actions(cell)}</div>
              </li>
            ))}
          </ul>

          <div className="hidden overflow-x-auto rounded-lg border border-gray-200 bg-white md:block">
            <table className="w-full text-left text-sm">
              <thead className="text-xs text-slate-500">
                <tr className="border-b border-gray-100">
                  <th className="px-4 py-2.5 font-medium">Cell</th>
                  <th className="px-4 py-2.5 font-medium">Senior cell</th>
                  <th className="px-4 py-2.5 font-medium">Leader</th>
                  <th className="px-4 py-2.5 font-medium">Login code</th>
                  <th className="px-4 py-2.5 font-medium">Meets</th>
                  <th className="px-4 py-2.5 font-medium">This week</th>
                  <th className="px-4 py-2.5 text-right font-medium">Attendance</th>
                  <th className="px-4 py-2.5 text-right font-medium">Souls won</th>
                  <th className="px-4 py-2.5 text-right font-medium">Collections</th>
                  <th className="px-4 py-2.5 font-medium"><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {visible.map((cell) => (
                  <tr key={cell.id}>
                    <td className="px-4 py-2.5 font-medium text-slate-900">{cell.name}</td>
                    <td className="px-4 py-2.5 text-slate-700">{cell.senior_cell_name}</td>
                    <td className="px-4 py-2.5 text-slate-700">{cell.leader_name || <span className="text-slate-400">No leader</span>}</td>
                    <td className="px-4 py-2.5 font-mono text-slate-700">{cell.login_code || '—'}</td>
                    <td className="px-4 py-2.5 capitalize text-slate-700">
                      {cell.default_meeting_day}{cell.meeting_time ? ` ${cell.meeting_time}` : ''}
                    </td>
                    <td className="px-4 py-2.5">{badge(cell)}</td>
                    <td className="px-4 py-2.5 text-right tabular-nums text-slate-700">{cell.report ? formatNumber(cell.report.total_attendance) : '—'}</td>
                    <td className="px-4 py-2.5 text-right tabular-nums text-slate-700">{cell.report ? formatNumber(cell.report.souls_won) : '—'}</td>
                    <td className="whitespace-nowrap px-4 py-2.5 text-right tabular-nums text-slate-700">{cell.report ? formatMoney(cell.report.finance_total, cell.report.currency) : '—'}</td>
                    <td className="px-4 py-2.5">{actions(cell)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          </>
        )}
      </>)}

      <CreateUnitModal
        kind="cell"
        isOpen={showCreate}
        onClose={() => setShowCreate(false)}
        onSubmit={createCell}
        seniorCells={seniorCells}
      />
    </Page>
  );
}
