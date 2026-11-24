'use client';

import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react';
import { Header } from '@/components/Header';
import { LoadingSpinner } from '@/components/LoadingSpinner';
import { ErrorAlert } from '@/components/ErrorAlert';
import { SuccessAlert } from '@/components/SuccessAlert';
import { Button } from '@/components/Button';
import { CredentialsNotice, type IssuedCredentials } from '@/components/CredentialsNotice';
import { useActiveZone } from '@/lib/useActiveZone';
import { apiClient, getErrorMessage } from '@/lib/api';
import type { CellResponse, FellowshipResponse, PinIssuedResponse, SeniorCellResponse, ZoneUser } from '@/types/zone';

const ROLE_LABEL: Record<string, string> = {
  system_admin: 'System admin',
  zonal_admin: 'Zonal admin',
  zonal_pastor: 'Zonal pastor',
  fellowship_pastor: 'Fellowship pastor',
  senior_cell_leader: 'Senior cell leader',
  cell_leader: 'Cell leader',
};

type Unit = { id: string; name: string };

interface Structure {
  fellowships: FellowshipResponse[];
  seniorCells: SeniorCellResponse[];
  cells: CellResponse[];
}

const inputClass = 'w-full rounded border border-gray-300 px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-gold';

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
    <form onSubmit={submit} className="mb-6 space-y-3 rounded-lg border border-gray-200 bg-white p-5 shadow-sm">
      <h2 className="font-semibold text-navy">Add user</h2>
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
        <Button type="submit" loading={saving}>Create user</Button>
      </div>
    </form>
  );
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

  return (
    <div className="flex h-screen flex-col overflow-hidden">
      <Header pageTitle="Users" subtitle="Leaders and pastors in this zone" />
      <div className="flex-1 overflow-y-auto bg-slate-50 p-8">
        {error && <ErrorAlert message={error} onClose={() => setError(null)} />}
        {success && <SuccessAlert message={success} onClose={() => setSuccess(null)} />}
        {issued && (
          <div className="mb-6">
            <CredentialsNotice credentials={issued} />
            <button onClick={() => setIssued(null)} className="mt-2 text-sm text-slate-600 hover:text-navy">Dismiss</button>
          </div>
        )}

        {isLoading ? (
          <LoadingSpinner />
        ) : !zoneId ? (
          <p className="text-slate-600">No zone selected.</p>
        ) : (
          <>
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search name, phone, code or unit"
                className="w-full max-w-sm rounded border border-gray-300 px-3 py-2 text-sm" />
              {!showAdd && <Button onClick={() => setShowAdd(true)}>Add user</Button>}
            </div>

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

            <div className="overflow-x-auto rounded-lg border border-gray-200 bg-white shadow-sm">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50 text-xs font-semibold uppercase text-slate-600">
                  <tr>
                    <th className="px-4 py-3">Name</th>
                    <th className="px-4 py-3">Role</th>
                    <th className="px-4 py-3">Unit</th>
                    <th className="px-4 py-3">Phone</th>
                    <th className="px-4 py-3">Login code</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Last login</th>
                    <th className="px-4 py-3">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100">
                  {visible.map((u) => (
                    <tr key={u.id} className={u.is_active ? '' : 'bg-slate-50 text-slate-400'}>
                      <td className="px-4 py-3 font-semibold">{u.name}</td>
                      <td className="px-4 py-3">{ROLE_LABEL[u.role] ?? u.role}</td>
                      <td className="px-4 py-3">{unitName(u) || '—'}</td>
                      <td className="px-4 py-3">{u.phone}</td>
                      <td className="px-4 py-3 font-mono">{u.login_code || '—'}</td>
                      <td className="px-4 py-3">
                        {!u.is_active ? (
                          <span className="rounded-full bg-slate-200 px-2 py-0.5 text-xs">Inactive</span>
                        ) : u.is_locked ? (
                          <span className="rounded-full bg-red-100 px-2 py-0.5 text-xs text-red-700">Locked</span>
                        ) : u.must_change_pin ? (
                          <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs text-amber-800">Awaiting first login</span>
                        ) : (
                          <span className="rounded-full bg-green-100 px-2 py-0.5 text-xs text-green-700">Active</span>
                        )}
                      </td>
                      <td className="px-4 py-3">{u.last_login ? new Date(u.last_login).toLocaleDateString() : 'Never'}</td>
                      <td className="px-4 py-3">
                        <div className="flex flex-wrap gap-3">
                          {u.is_active && (
                            <button onClick={() => resetPin(u)} disabled={busyId === u.id}
                              className="font-semibold text-navy hover:text-gold disabled:opacity-50">
                              Reset PIN
                            </button>
                          )}
                          <button onClick={() => setActive(u, !u.is_active)} disabled={busyId === u.id}
                            className="text-slate-600 hover:text-navy disabled:opacity-50">
                            {u.is_active ? 'Deactivate' : 'Reactivate'}
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                  {visible.length === 0 && (
                    <tr><td colSpan={8} className="px-4 py-6 text-center text-slate-500">No users found.</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
