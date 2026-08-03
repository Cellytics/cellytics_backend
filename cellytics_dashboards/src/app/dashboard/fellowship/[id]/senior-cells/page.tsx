'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import { ErrorAlert } from '@/components/ErrorAlert';
import { LoadingSpinner } from '@/components/LoadingSpinner';
import { Button } from '@/components/Button';
import CreateSeniorCellModal from '@/components/CreateSeniorCellModal';
import { useAuth } from '@/context/AuthContext';
import { API_BASE_URL } from '@/lib/api';
import { AUTH_TOKEN_KEY } from '@/utils/constants';

interface SeniorCellData {
  id: string;
  name: string;
  leader_name: string;
  total_cells: number;
  cells_reported: number;
  submission_rate: number;
  total_attendance: number;
  total_souls_won: number;
  total_finances: number;
}

interface SeniorCellsResponse {
  fellowship_id: string;
  fellowship_name: string;
  senior_cells: SeniorCellData[];
}

const formatNumber = (value: number) => value.toLocaleString();
const formatMoney = (value: number) => `XAF ${Math.round(value).toLocaleString()}`;

function SeniorCellCard({ cell, fellowshipId }: { cell: SeniorCellData; fellowshipId: string }) {
  const status = cell.submission_rate >= 80 ? 'success' : cell.submission_rate >= 60 ? 'warning' : 'critical';
  const statusColors = {
    success: 'bg-green-100 text-green-700',
    warning: 'bg-yellow-100 text-yellow-700',
    critical: 'bg-red-100 text-red-700',
  };

  return (
    <div className="rounded-lg border border-gray-200 bg-white p-5 shadow-sm hover:shadow-md transition-shadow">
      <div className="flex items-start justify-between">
        <div>
          <h3 className="font-semibold text-navy">{cell.name}</h3>
          <p className="text-xs text-slate-500">{cell.leader_name}</p>
        </div>
        <span className={`rounded-full px-3 py-1 text-xs font-bold ${statusColors[status]}`}>
          {Math.round(cell.submission_rate)}%
        </span>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-3">
        <div>
          <p className="text-[11px] text-slate-500">Cells</p>
          <p className="font-bold text-navy">{cell.cells_reported}/{cell.total_cells}</p>
        </div>
        <div>
          <p className="text-[11px] text-slate-500">Attendance</p>
          <p className="font-bold text-navy">{formatNumber(cell.total_attendance)}</p>
        </div>
        <div>
          <p className="text-[11px] text-slate-500">Souls Won</p>
          <p className="font-bold text-navy">{formatNumber(cell.total_souls_won)}</p>
        </div>
        <div>
          <p className="text-[11px] text-slate-500">Collections</p>
          <p className="font-bold text-navy">{formatMoney(cell.total_finances)}</p>
        </div>
      </div>

      <Link href={`/dashboard/fellowship/${fellowshipId}/senior-cells/${cell.id}`}>
        <Button variant="secondary" className="mt-4 w-full text-sm">
          View Details
        </Button>
      </Link>
    </div>

      <div className="mt-4 grid grid-cols-2 gap-2">
        <Link href={`/dashboard/fellowship/${fellowshipId}/senior-cells/${cell.id}`}>
          <Button variant="secondary" className="w-full text-sm">View Details</Button>
        </Link>
        <Button
          variant="secondary"
          className="w-full text-sm"
          onClick={async () => {
            const cascade = window.confirm('Also regenerate child cell codes? Click OK to cascade.');
            const token = localStorage.getItem(AUTH_TOKEN_KEY);
            try {
              const resp = await fetch(`${API_BASE_URL}/api/admin/senior-cells/${cell.id}/regenerate-code?cascade=${cascade}`, { method: 'PATCH', headers: { 'Authorization': `Bearer ${token}` } });
              if (!resp.ok) throw new Error('Failed to regenerate senior cell code');
              const data = await resp.json();
              alert(`New code: ${data.login_code}`);
              window.location.reload();
            } catch (e) {
              alert(e instanceof Error ? e.message : 'Error');
            }
          }}
        >
          Regenerate Code
        </Button>
      </div>
  const fellowshipId = params?.id as string;

  const [data, setData] = useState<SeniorCellsResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [isCreating, setIsCreating] = useState(false);

  useEffect(() => {
    if (!fellowshipId) return;

    const loadSeniorCells = async () => {
      setIsLoading(true);
      setError(null);
      try {
        const response = await fetch(
          `${API_BASE_URL}/api/dashboards/fellowship/${fellowshipId}/senior-cells`,
          {
            headers: {
              'Authorization': `Bearer ${localStorage.getItem(AUTH_TOKEN_KEY)}`,
            },
          }
        );
        if (!response.ok) {
          throw new Error('Failed to load senior cells');
        }

        const result = await response.json();
        setData(result);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load senior cells');
      } finally {
        setIsLoading(false);
      }
    };

    loadSeniorCells();
  }, [fellowshipId]);

  if (authLoading || isLoading) {
    return (
      <div className="flex h-screen items-center justify-center">
        <LoadingSpinner />
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-5">
        <ErrorAlert message={error} />
      </div>
    );
  }

  if (!data || data.senior_cells.length === 0) {
    return (
      <div className="p-5">
        <div className="rounded-lg border border-gray-200 bg-white p-6 text-center">
          <p className="text-slate-500">No senior cells found in this fellowship</p>
          <div className="mt-4">
            <Button onClick={() => setShowCreate(true)}>Create Senior Cell</Button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="h-screen overflow-y-auto bg-slate-50">
      <div className="mx-auto w-full max-w-[1500px] px-4 py-5 sm:px-6 lg:px-7">
        <div className="mb-5">
          <Link href={`/dashboard/fellowship/${fellowshipId}`}>
            <Button variant="secondary" className="mb-4">← Back to Dashboard</Button>
          </Link>
          <div className="rounded-lg border border-gray-200 bg-white p-5 shadow-sm">
            <h1 className="font-serif text-2xl font-bold text-navy">{data.fellowship_name} - Senior Cells</h1>
            <p className="mt-1 text-slate-500">Manage and monitor all senior cells in this fellowship</p>
            <div className="mt-4">
              <Button onClick={() => setShowCreate(true)}>Create Senior Cell</Button>
            </div>
          </div>
        </div>

        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {data.senior_cells.map((cell) => (
            <SeniorCellCard key={cell.id} cell={cell} fellowshipId={fellowshipId} />
          ))}
        </div>
      </div>
      <CreateSeniorCellModal
        isOpen={showCreate}
        onClose={() => setShowCreate(false)}
        onSubmit={async (name: string, leader_phone?: string) => {
          if (!fellowshipId) throw new Error('Missing fellowship');
          setIsCreating(true);
          try {
            const response = await fetch(`${API_BASE_URL}/api/admin/senior-cells`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ name, fellowship_id: fellowshipId, leader_phone }),
            });
            if (!response.ok) {
              const text = await response.text();
              throw new Error(text || 'Failed to create senior cell');
            }
            const result = await response.json();
            await (async () => {
              setData((prev) => prev ? { ...prev, senior_cells: [...prev.senior_cells, { id: result.id, name: result.name, leader_name: null, total_cells: 0, cells_reported: 0, submission_rate: 0, total_attendance: 0, total_souls_won: 0, total_finances: 0 } ] } : prev);
            })();
            return result;
          } finally {
            setIsCreating(false);
          }
        }}
        isLoading={isCreating}
      />
    </div>
  );
}
