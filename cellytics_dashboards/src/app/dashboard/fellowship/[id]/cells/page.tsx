'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import { ErrorAlert } from '@/components/ErrorAlert';
import { SuccessAlert } from '@/components/SuccessAlert';
import { LoadingSpinner } from '@/components/LoadingSpinner';
import { Button } from '@/components/Button';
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
  submitted: 'bg-green-100 text-green-700',
  late: 'bg-yellow-100 text-yellow-700',
  missing: 'bg-red-100 text-red-700',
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

  if (isLoading) {
    return (
      <div className="flex h-screen items-center justify-center">
        <LoadingSpinner />
      </div>
    );
  }

  return (
    <div className="h-screen overflow-y-auto bg-slate-50">
      <div className="mx-auto w-full max-w-[1500px] px-4 py-5 sm:px-6 lg:px-7">
        <Link href={`/dashboard/fellowship/${fellowshipId}`}>
          <Button variant="secondary" className="mb-4">← Back to Dashboard</Button>
        </Link>

        <div className="mb-5 flex flex-wrap items-start justify-between gap-4 rounded-lg border border-gray-200 bg-white p-5 shadow-sm">
          <div>
            <h1 className="font-serif text-2xl font-bold text-navy">Cells</h1>
            <p className="mt-1 text-slate-500">
              Report status for the week of {new Date(`${weekStart}T00:00:00`).toLocaleDateString()}
            </p>
          </div>
          <Button onClick={() => setShowCreate(true)} disabled={seniorCells.length === 0}
            title={seniorCells.length === 0 ? 'Create a senior cell first' : undefined}>
            Create Cell
          </Button>
        </div>

        {success && <SuccessAlert message={success} onClose={() => setSuccess(null)} />}
        {error && <ErrorAlert message={error} onClose={() => setError(null)} />}

        <div className="mb-5 flex flex-wrap gap-2">
          {([['', `All (${rows.length})`], ['submitted', `On time (${counts.submitted})`],
            ['late', `Late (${counts.late})`], ['missing', `No report (${counts.missing})`]] as const).map(
            ([value, label]) => (
              <button
                key={value}
                onClick={() => setFilter(value)}
                className={`rounded-full px-4 py-2 text-sm font-semibold transition-colors ${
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
          <div className="overflow-x-auto rounded-lg border border-gray-200 bg-white shadow-sm">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase text-slate-600">
                <tr>
                  <th className="px-4 py-3">Cell</th>
                  <th className="px-4 py-3">Senior cell</th>
                  <th className="px-4 py-3">Leader</th>
                  <th className="px-4 py-3">Login code</th>
                  <th className="px-4 py-3">Meets</th>
                  <th className="px-4 py-3">This week</th>
                  <th className="px-4 py-3 text-right">Attendance</th>
                  <th className="px-4 py-3 text-right">Souls won</th>
                  <th className="px-4 py-3 text-right">Collections</th>
                  <th className="px-4 py-3">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {visible.map((cell) => (
                  <tr key={cell.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3 font-semibold text-slate-900">{cell.name}</td>
                    <td className="px-4 py-3 text-slate-700">{cell.senior_cell_name}</td>
                    <td className="px-4 py-3 text-slate-700">{cell.leader_name || <span className="text-slate-400">Unassigned</span>}</td>
                    <td className="px-4 py-3 font-mono text-slate-700">{cell.login_code || '—'}</td>
                    <td className="px-4 py-3 capitalize text-slate-700">
                      {cell.default_meeting_day}{cell.meeting_time ? ` ${cell.meeting_time}` : ''}
                    </td>
                    <td className="px-4 py-3">
                      <span className={`rounded-full px-3 py-1 text-xs font-bold ${STATUS_STYLE[cell.weekStatus]}`}>
                        {STATUS_LABEL[cell.weekStatus]}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right text-slate-700">{cell.report ? formatNumber(cell.report.total_attendance) : '—'}</td>
                    <td className="px-4 py-3 text-right text-slate-700">{cell.report ? formatNumber(cell.report.souls_won) : '—'}</td>
                    <td className="px-4 py-3 text-right text-slate-700">{cell.report ? formatMoney(cell.report.finance_total) : '—'}</td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-3">
                        {cell.report ? (
                          <Link href={`/dashboard/fellowship/${fellowshipId}/reports/${cell.report.id}`}
                            className="font-semibold text-navy hover:text-gold">
                            View report
                          </Link>
                        ) : (
                          <button onClick={() => nudge(cell)} disabled={busyId === cell.id}
                            className="font-semibold text-navy hover:text-gold disabled:opacity-50">
                            Send reminder
                          </button>
                        )}
                        <button onClick={() => regenerate(cell)} disabled={busyId === cell.id}
                          className="text-slate-600 hover:text-navy disabled:opacity-50">
                          New code
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <CreateUnitModal
        kind="cell"
        isOpen={showCreate}
        onClose={() => setShowCreate(false)}
        onSubmit={createCell}
        seniorCells={seniorCells}
      />
    </div>
  );
}
