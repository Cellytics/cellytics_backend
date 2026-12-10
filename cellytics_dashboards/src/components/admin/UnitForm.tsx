'use client';

import { useState, type FormEvent } from 'react';
import { Button } from '@/components/Button';
import { ErrorAlert } from '@/components/ErrorAlert';
import { Field, Modal, inputClass } from '@/components/Modal';
import { CredentialsNotice, type IssuedCredentials } from '@/components/CredentialsNotice';
import { apiClient, getErrorMessage } from '@/lib/api';
import type { UnitType } from '@/types/system';

export const UNIT_LABEL: Record<UnitType, string> = {
  zone: 'Zone',
  fellowship: 'Fellowship',
  senior_cell: 'Senior cell',
  cell: 'Cell',
};

const ENDPOINT: Record<UnitType, string> = {
  zone: '/api/admin/zones',
  fellowship: '/api/admin/fellowships',
  senior_cell: '/api/admin/senior-cells',
  cell: '/api/admin/cells',
};

const PARENT: Partial<Record<UnitType, { key: string; label: string }>> = {
  fellowship: { key: 'zone_id', label: 'Zone' },
  senior_cell: { key: 'fellowship_id', label: 'Fellowship' },
  cell: { key: 'senior_cell_id', label: 'Senior cell' },
};

const DAYS = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'];

export interface UnitValues {
  id?: string;
  name: string;
  location?: string | null;
  description?: string | null;
  parent_id?: string;
  default_meeting_day?: string | null;
  meeting_time?: string | null;
  login_code?: string | null;
}

/** Create a unit, or edit one: rename, move to another parent, choose its code. */
export function UnitForm({ type, initial, parents, onClose, onSaved }: {
  type: UnitType;
  initial: UnitValues;
  /** Possible parents, labelled with their own parent for clarity. */
  parents: { id: string; label: string }[];
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const editing = Boolean(initial.id);
  const [v, setV] = useState({
    name: initial.name ?? '',
    location: initial.location ?? '',
    description: initial.description ?? '',
    parent_id: initial.parent_id ?? '',
    default_meeting_day: initial.default_meeting_day ?? 'monday',
    meeting_time: initial.meeting_time ?? '',
    login_code: initial.login_code ?? '',
    leader_name: '',
    leader_phone: '',
  });
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [issued, setIssued] = useState<IssuedCredentials | null>(null);
  const parent = PARENT[type];
  const set = (k: keyof typeof v) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
    setV((old) => ({ ...old, [k]: e.target.value }));

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!v.name.trim()) return setError('Give it a name');
    if (parent && !v.parent_id) return setError(`Choose the ${parent.label.toLowerCase()}`);
    const phone = v.leader_phone.replace(/[\s-]/g, '');
    if (phone && !/^\+\d{7,15}$/.test(phone)) return setError('Phone must be in international format, e.g. +237670000000');

    const body: Record<string, unknown> = { name: v.name.trim() };
    if (type === 'zone' || type === 'fellowship') body.location = v.location.trim() || null;
    if (type === 'zone') body.description = v.description.trim() || null;
    if (parent) body[parent.key] = v.parent_id;
    if (type === 'cell') {
      body.default_meeting_day = v.default_meeting_day;
      body.meeting_time = v.meeting_time || null;
    }
    if (editing) {
      const code = v.login_code.trim().toUpperCase();
      if (!code) return setError('A unit needs a login code');
      if (code !== (initial.login_code ?? '').toUpperCase()) body.login_code = code;
      if (parent && v.parent_id === initial.parent_id) delete body[parent.key];
    } else if (type !== 'zone' && phone) {
      body.leader_name = v.leader_name.trim() || undefined;
      body.leader_phone = phone;
    }

    setSaving(true);
    try {
      const { data } = editing
        ? await apiClient.patch(`${ENDPOINT[type]}/${initial.id}`, body)
        : await apiClient.post(ENDPOINT[type], body);
      const leader = (data as { leader?: IssuedCredentials | null }).leader;
      const message = editing ? `${v.name.trim()} saved.` : `${v.name.trim()} created with code ${data.login_code}.`;
      if (leader) {
        setIssued(leader);
        onSaved(message);
      } else {
        onSaved(message);
        onClose();
      }
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  const title = `${editing ? 'Edit' : 'New'} ${UNIT_LABEL[type].toLowerCase()}`;

  if (issued) {
    return (
      <Modal title={title} onClose={onClose}>
        <p className="mb-4 text-sm text-slate-700">Created. Share the leader&apos;s login privately:</p>
        <CredentialsNotice credentials={issued} />
        <div className="mt-5 flex justify-end"><Button onClick={onClose}>Done</Button></div>
      </Modal>
    );
  }

  return (
    <Modal title={title} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {error && <ErrorAlert message={error} onClose={() => setError(null)} />}
        <Field label="Name">
          <input value={v.name} onChange={set('name')} className={inputClass} autoFocus />
        </Field>

        {parent && (
          <Field label={parent.label} hint={editing ? 'Changing this moves it, with everything and everyone under it.' : undefined}>
            <select value={v.parent_id} onChange={set('parent_id')} className={inputClass}>
              <option value="">Choose…</option>
              {parents.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
            </select>
          </Field>
        )}

        {(type === 'zone' || type === 'fellowship') && (
          <Field label="Location">
            <input value={v.location} onChange={set('location')} className={inputClass} />
          </Field>
        )}
        {type === 'zone' && (
          <Field label="Description">
            <textarea value={v.description} onChange={set('description')} rows={2} className={inputClass} />
          </Field>
        )}

        {type === 'cell' && (
          <div className="grid grid-cols-2 gap-3">
            <Field label="Meeting day">
              <select value={v.default_meeting_day} onChange={set('default_meeting_day')} className={`${inputClass} capitalize`}>
                {DAYS.map((d) => <option key={d} value={d}>{d[0].toUpperCase() + d.slice(1)}</option>)}
              </select>
            </Field>
            <Field label="Meeting time">
              <input type="time" value={v.meeting_time} onChange={set('meeting_time')} className={inputClass} />
            </Field>
          </div>
        )}

        {editing && (
          <Field label="Login code" hint="Letters, digits, - or _. The old code stops working when you save.">
            <input value={v.login_code} onChange={set('login_code')} className={`${inputClass} font-mono uppercase`} />
          </Field>
        )}

        {!editing && type !== 'zone' && (
          <fieldset className="space-y-2 rounded-md border border-gray-200 p-3">
            <legend className="px-1 text-sm font-medium text-slate-700">{type === 'fellowship' ? 'Pastor' : 'Leader'} (optional)</legend>
            <input value={v.leader_name} onChange={set('leader_name')} placeholder="Full name" className={inputClass} />
            <input value={v.leader_phone} onChange={set('leader_phone')} placeholder="+237670000000" inputMode="tel" className={inputClass} />
          </fieldset>
        )}

        <div className="flex justify-end gap-2 pt-1">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" loading={saving}>{editing ? 'Save' : 'Create'}</Button>
        </div>
      </form>
    </Modal>
  );
}
