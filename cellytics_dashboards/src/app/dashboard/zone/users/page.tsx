'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import { Page } from '@/components/Page';
import { Button } from '@/components/Button';
import { ErrorAlert } from '@/components/ErrorAlert';
import { SuccessAlert } from '@/components/SuccessAlert';
import { LoadingSpinner } from '@/components/LoadingSpinner';
import { CredentialsNotice, type IssuedCredentials } from '@/components/CredentialsNotice';
import { ROLE_LABEL } from '@/components/Sidebar';
import { ActionMenu, type Action } from '@/components/admin/ActionMenu';
import { PersonForm, unitOptionsFromTree, type PersonRole, type UnitOptions } from '@/components/admin/PersonForm';
import { useAuth } from '@/context/AuthContext';
import { useActiveZone } from '@/lib/useActiveZone';
import { apiClient, getErrorMessage } from '@/lib/api';
import type { TreeZone } from '@/types/system';
import type { CellResponse, FellowshipResponse, PinIssuedResponse, SeniorCellResponse, ZoneUser } from '@/types/zone';

const ALL = 'all';
const EMPTY_UNITS: UnitOptions = { zone_id: [], fellowship_id: [], senior_cell_id: [], cell_id: [] };

/** A zonal admin's units, from the per-zone admin endpoints. */
async function loadZoneUnits(zoneId: string, zoneName: string): Promise<UnitOptions> {
  const { data: fellowships } = await apiClient.get<FellowshipResponse[]>('/api/admin/fellowships', { params: { zone_id: zoneId } });
  const per = await Promise.all(fellowships.map(async (f) => {
    const [sc, cells] = await Promise.all([
      apiClient.get<SeniorCellResponse[]>('/api/admin/senior-cells', { params: { fellowship_id: f.id } }),
      apiClient.get<CellResponse[]>('/api/admin/cells', { params: { fellowship_id: f.id } }),
    ]);
    const scName = new Map(sc.data.map((s) => [s.id, s.name]));
    return {
      seniors: sc.data.map((s) => ({ id: s.id, label: `${s.name} · ${f.name}` })),
      cells: cells.data.map((c) => ({ id: c.id, label: `${c.name} · ${scName.get(c.senior_cell_id) ?? ''} · ${f.name}` })),
    };
  }));
  return {
    zone_id: [{ id: zoneId, label: zoneName }],
    fellowship_id: fellowships.map((f) => ({ id: f.id, label: f.name })),
    senior_cell_id: per.flatMap((p) => p.seniors),
    cell_id: per.flatMap((p) => p.cells),
  };
}

function StatusBadge({ u }: { u: ZoneUser }) {
  const [label, style] = !u.is_active
    ? ['Inactive', 'bg-slate-100 text-slate-600']
    : u.is_locked
      ? ['Locked', 'bg-red-50 text-red-700']
      : u.must_change_pin
        ? ['Not signed in yet', 'bg-amber-50 text-amber-800']
        : ['Active', 'bg-green-50 text-green-700'];
  return <span className={`whitespace-nowrap rounded px-2 py-0.5 text-xs ${style}`}>{label}</span>;
}

export default function PeoplePage() {
  const { user } = useAuth();
  const isSystemAdmin = user?.role === 'system_admin';
  const { zoneId, zones } = useActiveZone();
  const [scope, setScope] = useState<string>(ALL);
  const [people, setPeople] = useState<ZoneUser[]>([]);
  const [units, setUnits] = useState<UnitOptions>(EMPTY_UNITS);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [issued, setIssued] = useState<IssuedCredentials | null>(null);
  const [form, setForm] = useState<{ person?: ZoneUser } | null>(null);
  const [query, setQuery] = useState('');
  const [roleFilter, setRoleFilter] = useState('');

  const zoneFilter = isSystemAdmin ? (scope === ALL ? null : scope) : zoneId;

  const load = useCallback(async () => {
    if (!user) return;
    if (!isSystemAdmin && !zoneId) {
      setLoading(false);
      return;
    }
    try {
      const usersReq = apiClient.get<ZoneUser[]>('/api/admin/users', { params: zoneFilter ? { zone_id: zoneFilter } : {} });
      if (isSystemAdmin) {
        const [u, tree] = await Promise.all([usersReq, apiClient.get<TreeZone[]>('/api/admin/tree')]);
        setPeople(u.data);
        setUnits(unitOptionsFromTree(tree.data));
      } else {
        const zoneName = zones.find((z) => z.id === zoneId)?.name ?? 'This zone';
        const [u, zoneUnits] = await Promise.all([usersReq, loadZoneUnits(zoneId!, zoneName)]);
        setPeople(u.data);
        setUnits(zoneUnits);
      }
      setError(null);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [user, isSystemAdmin, zoneId, zoneFilter, zones]);

  useEffect(() => {
    load();
  }, [load]);

  const unitName = useMemo(() => {
    const names = new Map<string, string>();
    Object.values(units).flat().forEach((u) => names.set(u.id, u.label.split(' · ')[0]));
    return (u: ZoneUser) =>
      names.get(u.cell_id ?? '') ?? names.get(u.senior_cell_id ?? '') ?? names.get(u.fellowship_id ?? '') ?? names.get(u.zone_id ?? '') ?? '';
  }, [units]);

  const act = async (fn: () => Promise<string | void>) => {
    setError(null);
    setSuccess(null);
    try {
      const message = await fn();
      if (message) setSuccess(message);
      await load();
    } catch (err) {
      setError(getErrorMessage(err));
    }
  };

  const resetPin = (u: ZoneUser) => {
    if (!window.confirm(`Give ${u.name} a new one-time PIN? They are signed out and their current PIN stops working.`)) return;
    act(async () => {
      const { data } = await apiClient.post<PinIssuedResponse>(`/api/admin/users/${u.id}/reset-pin`);
      setIssued({ name: data.name, phone: u.phone, login_code: data.login_code, initial_pin: data.initial_pin });
    });
  };

  const setActive = (u: ZoneUser, active: boolean) => {
    if (!active && !window.confirm(`Deactivate ${u.name}? They are signed out and cannot sign in. Their reports stay.`)) return;
    act(async () => {
      await apiClient.patch(`/api/admin/users/${u.id}`, { is_active: active });
      return `${u.name} ${active ? 'reactivated' : 'deactivated'}.`;
    });
  };

  const actionsFor = (u: ZoneUser): Action[] => {
    if (u.role === 'system_admin') return [];
    const list: Action[] = [{ label: 'Edit or move', run: () => setForm({ person: u }) }];
    if (u.is_active) list.push({ label: 'New one-time PIN', run: () => resetPin(u) });
    if (u.is_locked) list.push({ label: 'Unlock', run: () => act(async () => {
      await apiClient.post(`/api/admin/users/${u.id}/unlock`);
      return `${u.name} can sign in again with their current PIN.`;
    }) });
    list.push(u.is_active
      ? { label: 'Deactivate', run: () => setActive(u, false), danger: true }
      : { label: 'Reactivate', run: () => setActive(u, true) });
    return list;
  };

  const roles: PersonRole[] = isSystemAdmin
    ? ['cell_leader', 'senior_cell_leader', 'fellowship_pastor', 'zonal_pastor', 'zonal_admin']
    : ['cell_leader', 'senior_cell_leader', 'fellowship_pastor', 'zonal_pastor'];

  const q = query.trim().toLowerCase();
  const visible = people.filter((u) =>
    (!roleFilter || u.role === roleFilter) &&
    (!q || [u.name, u.phone, u.login_code ?? '', unitName(u)].some((v) => v.toLowerCase().includes(q))));

  const actionCell = (u: ZoneUser) => {
    const actions = actionsFor(u);
    return actions.length ? <ActionMenu label={u.name} actions={actions} /> : null;
  };

  return (
    <Page
      title="People"
      subtitle={loading ? undefined : `${people.length} ${people.length === 1 ? 'person' : 'people'}`}
      actions={<Button onClick={() => setForm({})} disabled={loading}>Add person</Button>}
    >
      {error && <ErrorAlert message={error} onClose={() => setError(null)} />}
      {success && <SuccessAlert message={success} onClose={() => setSuccess(null)} />}
      {issued && (
        <div className="mb-5">
          <CredentialsNotice credentials={issued} />
          <button onClick={() => setIssued(null)} className="mt-2 text-sm text-slate-500 hover:text-navy">Dismiss</button>
        </div>
      )}

      <div className="mb-4 flex flex-col gap-2 sm:flex-row sm:flex-wrap">
        <input type="search" value={query} onChange={(e) => setQuery(e.target.value)}
          placeholder="Search name, phone, code or unit" className="w-full px-3 py-2 sm:max-w-xs" />
        <select value={roleFilter} onChange={(e) => setRoleFilter(e.target.value)} className="px-3 py-2" aria-label="Role">
          <option value="">All roles</option>
          {Object.entries(ROLE_LABEL).map(([r, label]) => <option key={r} value={r}>{label}</option>)}
        </select>
        {isSystemAdmin && zones.length > 0 && (
          <select value={scope} onChange={(e) => { setScope(e.target.value); setLoading(true); }} className="px-3 py-2" aria-label="Zone">
            <option value={ALL}>All zones</option>
            {zones.map((z) => <option key={z.id} value={z.id}>{z.name}</option>)}
          </select>
        )}
      </div>

      {loading ? (
        <LoadingSpinner />
      ) : !isSystemAdmin && !zoneId ? (
        <p className="text-slate-600">No zone selected.</p>
      ) : visible.length === 0 ? (
        <p className="rounded-lg border border-gray-200 bg-white px-4 py-6 text-center text-sm text-slate-500">No one matches.</p>
      ) : (
        <>
          <ul className="divide-y divide-gray-100 rounded-lg border border-gray-200 bg-white md:hidden">
            {visible.map((u) => (
              <li key={u.id} className={`flex gap-3 px-4 py-3 text-sm ${u.is_active ? '' : 'text-slate-400'}`}>
                <div className="min-w-0 flex-1 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="font-medium text-slate-900">{u.name}</p>
                    <StatusBadge u={u} />
                  </div>
                  <p className="text-xs text-slate-500">{ROLE_LABEL[u.role] ?? u.role}{unitName(u) && <> · {unitName(u)}</>}</p>
                  <p className="text-xs text-slate-500">
                    {u.phone}{u.login_code && <> · <span className="font-mono">{u.login_code}</span></>}
                    {' · '}{u.last_login ? `last in ${new Date(u.last_login).toLocaleDateString()}` : 'never signed in'}
                  </p>
                </div>
                {actionCell(u)}
              </li>
            ))}
          </ul>

          <div className="hidden overflow-x-auto rounded-lg border border-gray-200 bg-white md:block">
            <table className="w-full text-left text-sm">
              <thead className="text-xs text-slate-500">
                <tr className="border-b border-gray-100">
                  <th className="px-4 py-2.5 font-medium">Name</th>
                  <th className="px-4 py-2.5 font-medium">Role</th>
                  <th className="px-4 py-2.5 font-medium">Unit</th>
                  <th className="px-4 py-2.5 font-medium">Phone</th>
                  <th className="px-4 py-2.5 font-medium">Login code</th>
                  <th className="px-4 py-2.5 font-medium">Status</th>
                  <th className="px-4 py-2.5 font-medium">Last sign-in</th>
                  <th className="px-2 py-2.5"><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {visible.map((u) => (
                  <tr key={u.id} className={u.is_active ? '' : 'text-slate-400'}>
                    <td className="px-4 py-2 font-medium">{u.name}</td>
                    <td className="px-4 py-2">{ROLE_LABEL[u.role] ?? u.role}</td>
                    <td className="px-4 py-2">{unitName(u) || '—'}</td>
                    <td className="whitespace-nowrap px-4 py-2">{u.phone}</td>
                    <td className="px-4 py-2 font-mono">{u.login_code || '—'}</td>
                    <td className="px-4 py-2"><StatusBadge u={u} /></td>
                    <td className="whitespace-nowrap px-4 py-2">{u.last_login ? new Date(u.last_login).toLocaleDateString() : 'Never'}</td>
                    <td className="px-2 py-1 text-right">{actionCell(u)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {form && (
        <PersonForm
          person={form.person}
          roles={roles}
          units={units}
          canSetCode={isSystemAdmin}
          onClose={() => setForm(null)}
          onSaved={(message) => { setSuccess(message); load(); }}
        />
      )}
    </Page>
  );
}
