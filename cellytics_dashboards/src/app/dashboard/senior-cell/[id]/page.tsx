'use client';

/**
 * A senior cell at a glance: its numbers, its cells (with logins), and its
 * reports to review. Senior cell leaders land here; pastors reach it from
 * their fellowship's breakdown.
 */

import { useCallback, useEffect, useState } from 'react';
import { useParams } from 'next/navigation';
import { Button } from '@/components/Button';
import { ErrorAlert } from '@/components/ErrorAlert';
import { Overview } from '@/components/Overview';
import { Page } from '@/components/Page';
import { ReportsList } from '@/components/ReportsList';
import { StructureBuilder } from '@/components/StructureBuilder';
import { SuccessAlert } from '@/components/SuccessAlert';
import { useAuth } from '@/context/AuthContext';
import { apiClient, getErrorMessage } from '@/lib/api';
import type { CellResponse, SeniorCellResponse } from '@/types/zone';

type Tab = 'overview' | 'cells' | 'reports';

const TABS: { value: Tab; label: string }[] = [
  { value: 'overview', label: 'Overview' },
  { value: 'cells', label: 'Cells' },
  { value: 'reports', label: 'Reports' },
];

const DAYS = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'];

function CellsPanel({ seniorCell }: { seniorCell: SeniorCellResponse }) {
  const [cells, setCells] = useState<CellResponse[] | null>(null);
  const [adding, setAdding] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const { data } = await apiClient.get<CellResponse[]>('/api/admin/cells', {
        params: { senior_cell_id: seniorCell.id },
      });
      setCells(data);
    } catch (err) {
      setError(getErrorMessage(err));
    }
  }, [seniorCell.id]);

  useEffect(() => {
    load();
  }, [load]);

  const setDay = async (cell: CellResponse, day: string) => {
    setBusyId(cell.id);
    try {
      await apiClient.patch(`/api/admin/cells/${cell.id}`, { default_meeting_day: day });
      setCells((list) => list?.map((c) => (c.id === cell.id ? { ...c, default_meeting_day: day } : c)) ?? null);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusyId(null);
    }
  };

  const newCode = async (cell: CellResponse) => {
    if (!window.confirm(`Issue a new login code for ${cell.name}? The old code stops working immediately.`)) return;
    setBusyId(cell.id);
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

  return (
    <div className="space-y-4">
      {success && <SuccessAlert message={success} onClose={() => setSuccess(null)} />}
      {error && <ErrorAlert message={error} onClose={() => setError(null)} />}

      {adding ? (
        <section className="rounded-lg border border-gray-200 bg-white p-5">
          <h2 className="mb-4 font-serif text-lg text-navy">Add cells to {seniorCell.name}</h2>
          <StructureBuilder
            fellowshipId={seniorCell.fellowship_id}
            seniorCellId={seniorCell.id}
            onCreated={load}
            onCancel={() => setAdding(false)}
          />
        </section>
      ) : (
        <div className="flex justify-end">
          <Button onClick={() => setAdding(true)}>Add cells</Button>
        </div>
      )}

      <div className="overflow-hidden rounded-lg border border-gray-200 bg-white">
        {cells === null ? (
          <p className="px-5 py-10 text-center text-sm text-slate-500">Loading cells…</p>
        ) : cells.length === 0 ? (
          <p className="px-5 py-10 text-center text-sm text-slate-500">No cells yet. Add the first one above.</p>
        ) : (
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-5 py-2 font-medium">Cell</th>
                <th className="px-3 py-2 font-medium">Login code</th>
                <th className="px-3 py-2 font-medium">Meets on</th>
                <th className="px-5 py-2" />
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {cells.map((cell) => (
                <tr key={cell.id}>
                  <td className="px-5 py-2.5">
                    <p className="font-medium text-navy">{cell.name}</p>
                    <p className="text-xs text-slate-500">{cell.leader_name || 'No leader yet'}</p>
                  </td>
                  <td className="px-3 py-2.5 font-mono text-navy">{cell.login_code || '—'}</td>
                  <td className="px-3 py-2.5">
                    <select
                      value={cell.default_meeting_day || 'monday'}
                      onChange={(e) => setDay(cell, e.target.value)}
                      disabled={busyId === cell.id}
                      aria-label={`Meeting day for ${cell.name}`}
                      className="py-1 text-sm"
                    >
                      {DAYS.map((d) => (
                        <option key={d} value={d}>
                          {d[0].toUpperCase() + d.slice(1)}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td className="px-5 py-2.5 text-right">
                    <button
                      onClick={() => newCode(cell)}
                      disabled={busyId === cell.id}
                      className="rounded px-2 py-1 text-xs font-medium text-navy hover:bg-slate-100 disabled:opacity-50"
                    >
                      New code
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}

export default function SeniorCellDashboardPage() {
  const params = useParams();
  const seniorCellId = params?.id as string;
  const { user } = useAuth();
  const [seniorCell, setSeniorCell] = useState<SeniorCellResponse | null>(null);
  const [tab, setTab] = useState<Tab>('overview');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!seniorCellId) return;
    apiClient
      .get<SeniorCellResponse>(`/api/admin/senior-cells/${seniorCellId}`)
      .then(({ data }) => setSeniorCell(data))
      .catch((err) => setError(getErrorMessage(err)));
  }, [seniorCellId]);

  const isLeader = user?.role === 'senior_cell_leader';

  return (
    <Page
      eyebrow={isLeader ? `Welcome, ${user?.name}` : 'Senior cell'}
      title={seniorCell?.name ?? user?.senior_cell_name ?? 'Senior cell'}
      subtitle={!isLeader && seniorCell?.leader_name ? `Led by ${seniorCell.leader_name}` : undefined}
    >
      {error && <ErrorAlert message={error} />}

      <nav className="mb-6 flex gap-6 border-b border-gray-200" aria-label="Sections">
        {TABS.map((t) => (
          <button
            key={t.value}
            onClick={() => setTab(t.value)}
            aria-current={tab === t.value ? 'page' : undefined}
            className={`-mb-px border-b-2 pb-2.5 text-sm font-medium ${
              tab === t.value ? 'border-gold text-navy' : 'border-transparent text-slate-500 hover:text-navy'
            }`}
          >
            {t.label}
          </button>
        ))}
      </nav>

      {tab === 'overview' && <Overview scope="senior-cell" id={seniorCellId} />}
      {tab === 'cells' && seniorCell && <CellsPanel seniorCell={seniorCell} />}
      {tab === 'reports' && <ReportsList scope={{ senior_cell_id: seniorCellId }} />}
    </Page>
  );
}
