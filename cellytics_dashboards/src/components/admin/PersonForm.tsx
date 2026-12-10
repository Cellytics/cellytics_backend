'use client';

import { useMemo, useState, type FormEvent } from 'react';
import { Button } from '@/components/Button';
import { ErrorAlert } from '@/components/ErrorAlert';
import { Field, Modal, inputClass } from '@/components/Modal';
import { CredentialsNotice, type IssuedCredentials } from '@/components/CredentialsNotice';
import { ROLE_LABEL } from '@/components/Sidebar';
import { apiClient, getErrorMessage } from '@/lib/api';
import type { TreeZone } from '@/types/system';
import type { ZoneUser } from '@/types/zone';

export type PersonRole = 'cell_leader' | 'senior_cell_leader' | 'fellowship_pastor' | 'zonal_pastor' | 'zonal_admin';

export const UNIT_KEY: Record<PersonRole, 'cell_id' | 'senior_cell_id' | 'fellowship_id' | 'zone_id'> = {
  cell_leader: 'cell_id',
  senior_cell_leader: 'senior_cell_id',
  fellowship_pastor: 'fellowship_id',
  zonal_pastor: 'zone_id',
  zonal_admin: 'zone_id',
};

export type UnitOptions = Record<'zone_id' | 'fellowship_id' | 'senior_cell_id' | 'cell_id', { id: string; label: string }[]>;

/** Every unit in the tree, labelled with where it sits. */
export function unitOptionsFromTree(tree: TreeZone[]): UnitOptions {
  const out: UnitOptions = { zone_id: [], fellowship_id: [], senior_cell_id: [], cell_id: [] };
  const many = tree.length > 1;
  for (const z of tree) {
    out.zone_id.push({ id: z.id, label: z.name });
    for (const f of z.fellowships) {
      out.fellowship_id.push({ id: f.id, label: many ? `${f.name} · ${z.name}` : f.name });
      for (const sc of f.senior_cells) {
        out.senior_cell_id.push({ id: sc.id, label: `${sc.name} · ${f.name}` });
        for (const c of sc.cells) out.cell_id.push({ id: c.id, label: `${c.name} · ${sc.name} · ${f.name}` });
      }
    }
  }
  return out;
}

/** Add a person, or edit one: details, role and unit, and (super admin) a personal login code. */
export function PersonForm({ person, roles, units, fixed, presetUnitId, canSetCode, onClose, onSaved }: {
  person?: ZoneUser;
  roles: PersonRole[];
  units: UnitOptions;
  /** Preset role and unit, e.g. when adding a leader from the structure page. */
  fixed?: { role: PersonRole; unitId: string; unitName: string };
  /** Unit to start with when the role can still be chosen. */
  presetUnitId?: string;
  canSetCode: boolean;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const editing = Boolean(person);
  const startRole = (fixed?.role ?? person?.role ?? roles[0]) as PersonRole;
  const startUnit = fixed?.unitId ?? (person ? (person[UNIT_KEY[startRole]] ?? '') : presetUnitId ?? '');
  const [v, setV] = useState({
    name: person?.name ?? '',
    phone: person?.phone ?? '',
    role: startRole,
    unitId: startUnit,
    code: person?.login_code ?? '',
  });
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [issued, setIssued] = useState<IssuedCredentials | null>(null);
  const unitKey = UNIT_KEY[v.role];
  const options = useMemo(() => units[unitKey] ?? [], [units, unitKey]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    const phone = v.phone.replace(/[\s-]/g, '');
    if (!v.name.trim()) return setError('Enter their name');
    if (!/^\+\d{7,15}$/.test(phone)) return setError('Phone must be in international format, e.g. +237670000000');
    if (!v.unitId) return setError('Choose where they serve');

    setSaving(true);
    try {
      if (!person) {
        const { data } = await apiClient.post<{ name: string; phone: string; login_code?: string | null; initial_pin: string }>(
          '/api/admin/users', { role: v.role, name: v.name.trim(), phone, [unitKey]: v.unitId },
        );
        setIssued({ name: data.name, phone: data.phone, login_code: data.login_code, initial_pin: data.initial_pin });
        onSaved(`${data.name} added.`);
        return;
      }
      const body: Record<string, unknown> = {};
      if (v.name.trim() !== person.name) body.name = v.name.trim();
      if (phone !== person.phone) body.phone = phone;
      if (v.role !== person.role) body.role = v.role;
      if (v.role !== person.role || v.unitId !== person[unitKey]) body[unitKey] = v.unitId;
      const code = v.code.trim().toUpperCase();
      if (canSetCode && code !== (person.login_code ?? '').toUpperCase()) body.login_code = code || null;
      if (Object.keys(body).length) await apiClient.patch(`/api/admin/users/${person.id}`, body);
      onSaved(`${v.name.trim()} saved.`);
      onClose();
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  const title = editing ? `Edit ${person!.name}` : fixed ? `Add leader for ${fixed.unitName}` : 'Add a person';

  if (issued) {
    return (
      <Modal title={title} onClose={onClose}>
        <p className="mb-4 text-sm text-slate-700">Share this login privately. The PIN is shown only once.</p>
        <CredentialsNotice credentials={issued} />
        <div className="mt-5 flex justify-end"><Button onClick={onClose}>Done</Button></div>
      </Modal>
    );
  }

  return (
    <Modal title={title} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {error && <ErrorAlert message={error} onClose={() => setError(null)} />}
        <Field label="Full name">
          <input value={v.name} onChange={(e) => setV({ ...v, name: e.target.value })} className={inputClass} autoFocus />
        </Field>
        <Field label="Phone">
          <input value={v.phone} onChange={(e) => setV({ ...v, phone: e.target.value })} placeholder="+237670000000"
            inputMode="tel" className={inputClass} />
        </Field>

        {!fixed && (
          <>
            <Field label="Role">
              <select value={v.role} className={inputClass}
                onChange={(e) => {
                  const role = e.target.value as PersonRole;
                  const sameKind = UNIT_KEY[role] === UNIT_KEY[v.role];
                  setV({ ...v, role, unitId: person && role === person.role ? (person[UNIT_KEY[role]] ?? '') : sameKind ? v.unitId : '' });
                }}>
                {roles.map((r) => <option key={r} value={r}>{ROLE_LABEL[r]}</option>)}
              </select>
            </Field>
            <Field label="Serves in" hint={editing ? 'Changing role or unit signs them out once.' : undefined}>
              <select value={v.unitId} onChange={(e) => setV({ ...v, unitId: e.target.value })} className={inputClass}>
                <option value="">Choose…</option>
                {options.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
              </select>
            </Field>
          </>
        )}

        {editing && canSetCode && (
          <Field label="Personal login code" hint="Leave empty to sign in with their unit's code.">
            <input value={v.code} onChange={(e) => setV({ ...v, code: e.target.value })}
              className={`${inputClass} font-mono uppercase`} />
          </Field>
        )}

        <div className="flex justify-end gap-2 pt-1">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" loading={saving}>{editing ? 'Save' : 'Add'}</Button>
        </div>
      </form>
    </Modal>
  );
}
