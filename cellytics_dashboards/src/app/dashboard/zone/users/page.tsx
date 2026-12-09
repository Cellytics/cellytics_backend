'use client';

import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react';
import { Page } from '@/components/Page';
import { ROLE_LABEL } from '@/components/Sidebar';
import { LoadingSpinner } from '@/components/LoadingSpinner';
import { ErrorAlert } from '@/components/ErrorAlert';
import { SuccessAlert } from '@/components/SuccessAlert';
import { Button } from '@/components/Button';
import { CredentialsNotice, type IssuedCredentials } from '@/components/CredentialsNotice';
import { useActiveZone } from '@/lib/useActiveZone';
import { apiClient, getErrorMessage } from '@/lib/api';
import type { CellResponse, FellowshipResponse, PinIssuedResponse, SeniorCellResponse, ZoneUser } from '@/types/zone';

type Unit = { id: string; name: string };

interface Structure {
  fellowships: FellowshipResponse[];
  seniorCells: SeniorCellResponse[];
  cells: CellResponse[];
}

const inputClass = 'w-full px-3 py-2';

function AddUserForm({ zoneId, structure, onCreated, onCancel }: {
  zoneId: string;
  structure: Structure;
  onCreated: (issued: IssuedCredentials) => void;
  onCancel: () => void;
}) {
  const [role, setRole] = useState('cell_leader');
  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');
  const [unitId, setUnitId] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const units: Unit[] = useMemo(() => {
    if (role === 'fellowship_pastor') return structure.fellowships;
    if (role === 'senior_cell_leader') return structure.seniorCells;
    if (role === 'cell_leader') return structure.cells;
    return [];
  }, [role, structure]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    const body: Record<string, string> = { role, name: name.trim(), phone: phone.replace(/[\s-]/g, '') };
    if (role === 'zonal_pastor' || role === 'zonal_admin') body.zone_id = zoneId;
    else if (!unitId) return setError('Choose the unit this person leads');
    else body[{ fellowship_pastor: 'fellowship_id', senior_cell_leader: 'senior_cell_id', cell_leader: 'cell_id' }[role]!] = unitId;

    setSaving(true);
    try {
      const { data } = await apiClient.post<{ name: string; phone: string; login_code?: string | null; initial_pin: string }>(
        '/api/admin/users', body
      );
      onCreated({ name: data.name, phone: data.phone, login_code: data.login_code, initial_pin: data.initial_pin });
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={submit} className="mb-6 space-y-3 rounded-lg border border-gray-200 bg-white p-4 sm:p-5">
      <h2 className="font-medium text-navy">Add a person</h2>
      {error && <ErrorAlert message={error} onClose={() => setError(null)} />}
      <div className="grid gap-3 md:grid-cols-2">
        <select value={role} onChange={(e) => { setRole(e.target.value); setUnitId(''); }} className={inputClass}>
          {['cell_leader', 'senior_cell_leader', 'fellowship_pastor', 'zonal_pastor'].map((r) => (
            <option key={r} value={r}>{ROLE_LABEL[r]}</option>
          ))}
        </select>
        {units.length > 0 || !['zonal_pastor', 'zonal_admin'].includes(role) ? (
          <select value={unitId} onChange={(e) => setUnitId(e.target.value)} className={inputClass}>
            <option value="">Select unit…</option>
            {units.map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}
          </select>
        ) : <div />}
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Full name" className={inputClass} required />
        <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+237670000000" className={inputClass} required inputMode="tel" />
      </div>
      <div className="flex justify-end gap-2">
        <Button type="button" variant="secondary" onClick={onCancel}>Cancel</Button>
        <Button type="submit" loading={saving}>Create</Button>
      </div>
    </form>
  );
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

export default function UsersPage() {
  const { zoneId } = useActiveZone();
  const [users, setUsers] = useState<ZoneUser[]>([]);
  const [structure, setStructure] = useState<Structure>({ fellowships: [], seniorCells: [], cells: [] });
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [issued, setIssued] = useState<IssuedCredentials | null>(null);
  const [showAdd, setShowAdd] = useState(false);
  const [query, setQuery] = useState('');
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!zoneId) {
      setIsLoading(false);
      return;
    }
    setError(null);
    try {
      const [usersRes, fellowshipsRes] = await Promise.all([
        apiClient.get<ZoneUser[]>('/api/admin/users', { params: { zone_id: zoneId } }),
        apiClient.get<FellowshipResponse[]>('/api/admin/fellowships', { params: { zone_id: zoneId } }),
      ]);
      const perFellowship = await Promise.all(
        fellowshipsRes.data.map(async (f) => {
          const [sc, cells] = await Promise.all([
            apiClient.get<SeniorCellResponse[]>('/api/admin/senior-cells', { params: { fellowship_id: f.id } }),
            apiClient.get<CellResponse[]>('/api/admin/cells', { params: { fellowship_id: f.id } }),
          ]);
          return { seniorCells: sc.data, cells: cells.data };
        })
      );
      setUsers(usersRes.data);
      setStructure({
        fellowships: fellowshipsRes.data,
        seniorCells: perFellowship.flatMap((p) => p.seniorCells),
        cells: perFellowship.flatMap((p) => p.cells),
      });
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setIsLoading(false);
    }
  }, [zoneId]);

  useEffect(() => {
    load();
  }, [load]);

  const unitName = useMemo(() => {
    const names = new Map<string, string>();
    structure.fellowships.forEach((u) => names.set(u.id, u.name));
    structure.seniorCells.forEach((u) => names.set(u.id, u.name));
    structure.cells.forEach((u) => names.set(u.id, u.name));
    return (u: ZoneUser) =>
      names.get(u.cell_id ?? '') ?? names.get(u.senior_cell_id ?? '') ?? names.get(u.fellowship_id ?? '') ?? '';
  }, [structure]);

  const resetPin = async (u: ZoneUser) => {
    if (!window.confirm(`Reset the PIN for ${u.name}? They will be signed out and must use the new one-time PIN.`)) return;
    setBusyId(u.id);
    setError(null);
    try {
      const { data } = await apiClient.post<PinIssuedResponse>(`/api/admin/users/${u.id}/reset-pin`);
      setIssued({ name: data.name, phone: u.phone, login_code: data.login_code, initial_pin: data.initial_pin });
      await load();
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusyId(null);
    }
  };

  const setActive = async (u: ZoneUser, active: boolean) => {
    if (!active && !window.confirm(`Deactivate ${u.name}? They will be signed out and unable to log in.`)) return;
    setBusyId(u.id);
    setError(null);
    try {
      await apiClient.patch(`/api/admin/users/${u.id}`, { is_active: active });
      setSuccess(`${u.name} ${active ? 'reactivated' : 'deactivated'}.`);
      await load();
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusyId(null);
    }
  };

  const visible = users.filter((u) => {
    const q = query.trim().toLowerCase();
    return !q || [u.name, u.phone, u.login_code ?? '', unitName(u)].some((v) => v.toLowerCase().includes(q));
  });

  const actions = (u: ZoneUser) => (
    <div className="flex flex-wrap gap-4">
      {u.is_active && (
        <button onClick={() => resetPin(u)} disabled={busyId === u.id}
          className="font-medium text-navy hover:underline disabled:opacity-50">
          New PIN
        </button>
      )}
      <button onClick={() => setActive(u, !u.is_active)} disabled={busyId === u.id}
        className="text-slate-600 hover:text-navy disabled:opacity-50">
        {u.is_active ? 'Deactivate' : 'Reactivate'}
      </button>
    </div>
  );

  return (
    <Page
      title="People"
      subtitle="Leaders and pastors in this zone"
      actions={zoneId && !showAdd ? <Button onClick={() => setShowAdd(true)}>Add person</Button> : undefined}
    >
      {error && <ErrorAlert message={error} onClose={() => setError(null)} />}
      {success && <SuccessAlert message={success} onClose={() => setSuccess(null)} />}
      {issued && (
        <div className="mb-6">
          <CredentialsNotice credentials={issued} />
          <button onClick={() => setIssued(null)} className="mt-2 text-sm text-slate-500 hover:text-navy">Dismiss</button>
        </div>
      )}

      {isLoading ? (
        <LoadingSpinner />
      ) : !zoneId ? (
        <p className="text-slate-600">No zone selected.</p>
      ) : (
        <>
          {showAdd && (
            <AddUserForm
              zoneId={zoneId}
              structure={structure}
              onCancel={() => setShowAdd(false)}
              onCreated={(creds) => {
                setIssued(creds);
                setShowAdd(false);
                load();
              }}
            />
          )}

          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search name, phone, code or unit"
            type="search" className="mb-4 w-full px-3 py-2 sm:max-w-sm" />

          {visible.length === 0 ? (
            <p className="rounded-lg border border-gray-200 bg-white px-4 py-6 text-center text-sm text-slate-500">No one matches.</p>
          ) : (
            <>
              {/* Phones: one card per person */}
              <ul className="divide-y divide-gray-100 rounded-lg border border-gray-200 bg-white md:hidden">
                {visible.map((u) => (
                  <li key={u.id} className={`space-y-1 px-4 py-3 text-sm ${u.is_active ? '' : 'text-slate-400'}`}>
                    <div className="flex items-start justify-between gap-3">
                      <p className="font-medium text-slate-900">{u.name}</p>
                      <StatusBadge u={u} />
                    </div>
                    <p className="text-xs text-slate-500">
                      {ROLE_LABEL[u.role] ?? u.role}{unitName(u) && <> · {unitName(u)}</>}
                    </p>
                    <p className="text-xs text-slate-500">
                      {u.phone}{u.login_code && <> · <span className="font-mono">{u.login_code}</span></>}
                      {' · '}{u.last_login ? `last in ${new Date(u.last_login).toLocaleDateString()}` : 'never signed in'}
                    </p>
                    <div className="pt-1">{actions(u)}</div>
                  </li>
                ))}
              </ul>

              {/* Larger screens: table */}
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
                      <th className="px-4 py-2.5 font-medium"><span className="sr-only">Actions</span></th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100">
                    {visible.map((u) => (
                      <tr key={u.id} className={u.is_active ? '' : 'text-slate-400'}>
                        <td className="px-4 py-2.5 font-medium">{u.name}</td>
                        <td className="px-4 py-2.5">{ROLE_LABEL[u.role] ?? u.role}</td>
                        <td className="px-4 py-2.5">{unitName(u) || '—'}</td>
                        <td className="whitespace-nowrap px-4 py-2.5">{u.phone}</td>
                        <td className="px-4 py-2.5 font-mono">{u.login_code || '—'}</td>
                        <td className="px-4 py-2.5"><StatusBadge u={u} /></td>
                        <td className="whitespace-nowrap px-4 py-2.5">{u.last_login ? new Date(u.last_login).toLocaleDateString() : 'Never'}</td>
                        <td className="px-4 py-2.5">{actions(u)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </>
      )}
    </Page>
  );
}
