'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { Page } from '@/components/Page';
import { Button } from '@/components/Button';
import { ErrorAlert } from '@/components/ErrorAlert';
import { SuccessAlert } from '@/components/SuccessAlert';
import { LoadingSpinner } from '@/components/LoadingSpinner';
import { ActionMenu, type Action } from '@/components/admin/ActionMenu';
import { UNIT_LABEL, UnitForm, type UnitValues } from '@/components/admin/UnitForm';
import { PersonForm, unitOptionsFromTree, type PersonRole } from '@/components/admin/PersonForm';
import { apiClient, getErrorMessage } from '@/lib/api';
import type { TreeCell, TreeFellowship, TreeSeniorCell, TreeZone, UnitType } from '@/types/system';

const PATH: Record<UnitType, string> = {
  zone: 'zones', fellowship: 'fellowships', senior_cell: 'senior-cells', cell: 'cells',
};

type Editing = { type: UnitType; initial: UnitValues };
type AddingLeader = { role: PersonRole; unitId: string; unitName: string; roles: PersonRole[] };

function Leaders({ names, empty = 'No leader' }: { names: string[]; empty?: string }) {
  return names.length
    ? <span>{names.join(', ')}</span>
    : <span className="text-amber-700">{empty}</span>;
}

function Code({ code }: { code: string | null }) {
  return code ? <span className="font-mono text-slate-600">{code}</span> : null;
}

function Chevron({ open }: { open: boolean }) {
  return (
    <svg viewBox="0 0 20 20" className={`h-4 w-4 shrink-0 text-slate-400 ${open ? 'rotate-90' : ''}`} fill="none"
      stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d="M8 5l5 5-5 5" />
    </svg>
  );
}

const matches = (q: string, ...values: (string | null | undefined)[]) =>
  values.some((v) => v?.toLowerCase().includes(q));

export default function StructurePage() {
  const [tree, setTree] = useState<TreeZone[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState<Set<string>>(new Set());
  const [editing, setEditing] = useState<Editing | null>(null);
  const [addingLeader, setAddingLeader] = useState<AddingLeader | null>(null);

  const load = useCallback(async () => {
    try {
      const { data } = await apiClient.get<TreeZone[]>('/api/admin/tree');
      setTree(data);
      setError(null);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const units = useMemo(() => unitOptionsFromTree(tree), [tree]);
  const parentsFor = (type: UnitType) =>
    type === 'fellowship' ? units.zone_id : type === 'senior_cell' ? units.fellowship_id : type === 'cell' ? units.senior_cell_id : [];

  const toggle = (id: string) =>
    setOpen((s) => {
      const next = new Set(s);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const done = (message: string) => {
    setSuccess(message);
    load();
  };

  const run = async (fn: () => Promise<string>) => {
    setError(null);
    setSuccess(null);
    try {
      done(await fn());
    } catch (err) {
      setError(getErrorMessage(err));
    }
  };

  const newCode = (type: UnitType, id: string, name: string) => {
    if (!window.confirm(`Give ${name} a new random login code? The old one stops working immediately.`)) return;
    run(async () => {
      const { data } = await apiClient.patch<{ login_code: string }>(`/api/admin/${PATH[type]}/${id}/regenerate-code`);
      return `New code for ${name}: ${data.login_code}`;
    });
  };

  const remove = (type: UnitType, id: string, name: string) => {
    const note = type === 'cell'
      ? 'A cell with reports is deactivated instead, so its history is kept.'
      : `It must be empty first.`;
    if (!window.confirm(`Delete ${UNIT_LABEL[type].toLowerCase()} ${name}? ${note}`)) return;
    run(async () => {
      const { data } = await apiClient.delete<{ message: string }>(`/api/admin/${PATH[type]}/${id}`);
      return data.message ?? `${name} deleted.`;
    });
  };

  const setCellActive = (cell: TreeCell, active: boolean) =>
    run(async () => {
      await apiClient.patch(`/api/admin/cells/${cell.id}`, { is_active: active });
      return `${cell.name} ${active ? 'reactivated' : 'deactivated'}.`;
    });

  const unitActions = (type: UnitType, unit: { id: string; name: string }, edit: UnitValues, extra: Action[] = []): Action[] => [
    { label: 'Edit or move', run: () => setEditing({ type, initial: edit }) },
    ...extra,
    { label: 'New random code', run: () => newCode(type, unit.id, unit.name) },
    { label: 'Delete', run: () => remove(type, unit.id, unit.name), danger: true },
  ];

  const q = query.trim().toLowerCase();
  const cellMatches = (c: TreeCell) => matches(q, c.name, c.login_code, ...c.leaders);
  const scMatches = (sc: TreeSeniorCell) => matches(q, sc.name, sc.login_code, ...sc.leaders) || sc.cells.some(cellMatches);
  const fMatches = (f: TreeFellowship) => matches(q, f.name, f.login_code, ...f.leaders) || f.senior_cells.some(scMatches);
  const isOpen = (id: string) => (q ? true : open.has(id));

  const counts = useMemo(() => tree.reduce((acc, z) => {
    acc.fellowships += z.fellowships.length;
    z.fellowships.forEach((f) => {
      acc.seniorCells += f.senior_cells.length;
      f.senior_cells.forEach((sc) => { acc.cells += sc.cells.filter((c) => c.is_active).length; });
    });
    return acc;
  }, { fellowships: 0, seniorCells: 0, cells: 0 }), [tree]);

  const renderCell = (cell: TreeCell, sc: TreeSeniorCell) => (
    <li key={cell.id} className={`flex items-center gap-3 py-2 pl-14 pr-3 text-sm sm:pl-16 ${cell.is_active ? '' : 'text-slate-400'}`}>
      <div className="min-w-0 flex-1">
        <p className="font-medium text-slate-900">
          {cell.name}
          {!cell.is_active && <span className="ml-2 rounded bg-slate-100 px-1.5 py-0.5 text-xs font-normal text-slate-600">Inactive</span>}
        </p>
        <p className="text-xs text-slate-500">
          <Leaders names={cell.leaders} /> · <Code code={cell.login_code} />
          {cell.default_meeting_day && <span className="capitalize"> · {cell.default_meeting_day}{cell.meeting_time ? ` ${cell.meeting_time}` : ''}</span>}
        </p>
      </div>
      <ActionMenu label={cell.name} actions={unitActions('cell', cell, {
        id: cell.id, name: cell.name, parent_id: sc.id, default_meeting_day: cell.default_meeting_day,
        meeting_time: cell.meeting_time, login_code: cell.login_code,
      }, [
        ...(cell.leaders.length ? [] : [{ label: 'Add leader', run: () => setAddingLeader({ role: 'cell_leader', unitId: cell.id, unitName: cell.name, roles: ['cell_leader'] }) }]),
        cell.is_active
          ? { label: 'Deactivate', run: () => setCellActive(cell, false) }
          : { label: 'Reactivate', run: () => setCellActive(cell, true) },
      ])} />
    </li>
  );

  const renderSeniorCell = (sc: TreeSeniorCell, f: TreeFellowship) => {
    const cells = q ? sc.cells.filter((c) => cellMatches(c) || matches(q, sc.name)) : sc.cells;
    return (
      <li key={sc.id}>
        <div className="flex items-center gap-2 py-2 pl-8 pr-3 sm:pl-9">
          <button onClick={() => toggle(sc.id)} className="flex min-w-0 flex-1 items-center gap-2 text-left" aria-expanded={isOpen(sc.id)}>
            <Chevron open={isOpen(sc.id)} />
            <span className="min-w-0">
              <span className="block text-sm font-medium text-slate-900">{sc.name}
                <span className="ml-2 text-xs font-normal text-slate-500">{sc.cells.length} cell{sc.cells.length === 1 ? '' : 's'}</span>
              </span>
              <span className="block text-xs text-slate-500"><Leaders names={sc.leaders} /> · <Code code={sc.login_code} /></span>
            </span>
          </button>
          <ActionMenu label={sc.name} actions={unitActions('senior_cell', sc, {
            id: sc.id, name: sc.name, parent_id: f.id, login_code: sc.login_code,
          }, [
            { label: 'Add cell', run: () => setEditing({ type: 'cell', initial: { name: '', parent_id: sc.id } }) },
            ...(sc.leaders.length ? [] : [{ label: 'Add leader', run: () => setAddingLeader({ role: 'senior_cell_leader', unitId: sc.id, unitName: sc.name, roles: ['senior_cell_leader'] }) }]),
          ])} />
        </div>
        {isOpen(sc.id) && (
          cells.length
            ? <ul className="divide-y divide-gray-100 border-t border-gray-100 bg-slate-50/60">{cells.map((c) => renderCell(c, sc))}</ul>
            : <p className="border-t border-gray-100 bg-slate-50/60 py-2 pl-14 text-xs text-slate-500 sm:pl-16">No cells yet.</p>
        )}
      </li>
    );
  };

  const renderFellowship = (f: TreeFellowship, z: TreeZone) => {
    const seniors = q ? f.senior_cells.filter((sc) => scMatches(sc) || matches(q, f.name)) : f.senior_cells;
    const cellCount = f.senior_cells.reduce((n, sc) => n + sc.cells.length, 0);
    return (
      <li key={f.id}>
        <div className="flex items-center gap-2 px-3 py-3">
          <button onClick={() => toggle(f.id)} className="flex min-w-0 flex-1 items-center gap-2 text-left" aria-expanded={isOpen(f.id)}>
            <Chevron open={isOpen(f.id)} />
            <span className="min-w-0">
              <span className="block font-medium text-navy">{f.name}
                <span className="ml-2 text-xs font-normal text-slate-500">
                  {f.senior_cells.length} senior cell{f.senior_cells.length === 1 ? '' : 's'} · {cellCount} cell{cellCount === 1 ? '' : 's'}
                </span>
              </span>
              <span className="block text-xs text-slate-500">
                <Leaders names={f.leaders} empty="No pastor" /> · <Code code={f.login_code} />{f.location && <> · {f.location}</>}
              </span>
            </span>
          </button>
          <Link href={`/dashboard/fellowship/${f.id}`} className="hidden text-sm text-navy hover:underline sm:block">Dashboard</Link>
          <ActionMenu label={f.name} actions={unitActions('fellowship', f, {
            id: f.id, name: f.name, location: f.location, parent_id: z.id, login_code: f.login_code,
          }, [
            { label: 'Add senior cell', run: () => setEditing({ type: 'senior_cell', initial: { name: '', parent_id: f.id } }) },
            ...(f.leaders.length ? [] : [{ label: 'Add pastor', run: () => setAddingLeader({ role: 'fellowship_pastor', unitId: f.id, unitName: f.name, roles: ['fellowship_pastor'] }) }]),
          ])} />
        </div>
        {isOpen(f.id) && (
          seniors.length
            ? <ul className="divide-y divide-gray-100 border-t border-gray-100">{seniors.map((sc) => renderSeniorCell(sc, f))}</ul>
            : <p className="border-t border-gray-100 py-2 pl-9 text-xs text-slate-500">No senior cells yet.</p>
        )}
      </li>
    );
  };

  return (
    <Page
      title="Structure"
      subtitle={loading ? undefined : `${tree.length} zone${tree.length === 1 ? '' : 's'} · ${counts.fellowships} fellowships · ${counts.seniorCells} senior cells · ${counts.cells} active cells`}
      actions={<Button onClick={() => setEditing({ type: 'zone', initial: { name: '' } })}>New zone</Button>}
    >
      {error && <ErrorAlert message={error} onClose={() => setError(null)} />}
      {success && <SuccessAlert message={success} onClose={() => setSuccess(null)} />}

      <input type="search" value={query} onChange={(e) => setQuery(e.target.value)}
        placeholder="Find a unit, code or leader" className="mb-5 w-full px-3 py-2 sm:max-w-sm" />

      {loading ? <LoadingSpinner /> : (
        <div className="space-y-5">
          {tree.map((z) => {
            const fellowships = q ? z.fellowships.filter(fMatches) : z.fellowships;
            if (q && !fellowships.length && !matches(q, z.name, z.login_code)) return null;
            return (
              <section key={z.id} className="rounded-lg border border-gray-200 bg-white">
                <div className="flex items-start gap-3 border-b border-gray-100 px-4 py-4">
                  <div className="min-w-0 flex-1">
                    <h2 className="font-serif text-xl text-navy">{z.name}</h2>
                    <p className="mt-0.5 text-xs text-slate-500">
                      Code <Code code={z.login_code} />
                      {' · '}Admin: <Leaders names={z.admins} empty="none" />
                      {' · '}Pastor: <Leaders names={z.pastors} empty="none" />
                      {z.location && <> · {z.location}</>}
                    </p>
                  </div>
                  <ActionMenu label={z.name} actions={unitActions('zone', z, {
                    id: z.id, name: z.name, location: z.location, description: z.description, login_code: z.login_code,
                  }, [
                    { label: 'Add fellowship', run: () => setEditing({ type: 'fellowship', initial: { name: '', parent_id: z.id } }) },
                    { label: 'Add zonal admin or pastor', run: () => setAddingLeader({ role: 'zonal_admin', unitId: z.id, unitName: z.name, roles: ['zonal_admin', 'zonal_pastor'] }) },
                  ])} />
                </div>
                {fellowships.length
                  ? <ul className="divide-y divide-gray-100">{fellowships.map((f) => renderFellowship(f, z))}</ul>
                  : <p className="px-4 py-4 text-sm text-slate-500">No fellowships yet.</p>}
              </section>
            );
          })}
          {!tree.length && <p className="text-sm text-slate-500">No zones yet.</p>}
        </div>
      )}

      {editing && (
        <UnitForm
          type={editing.type}
          initial={editing.initial}
          parents={parentsFor(editing.type)}
          onClose={() => setEditing(null)}
          onSaved={done}
        />
      )}
      {addingLeader && (
        <PersonForm
          roles={addingLeader.roles}
          units={units}
          fixed={addingLeader.roles.length === 1 ? addingLeader : undefined}
          presetUnitId={addingLeader.unitId}
          canSetCode
          onClose={() => setAddingLeader(null)}
          onSaved={done}
        />
      )}
    </Page>
  );
}
