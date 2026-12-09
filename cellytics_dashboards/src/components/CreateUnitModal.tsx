'use client';

/**
 * Create a fellowship, senior cell or cell, optionally with its leader.
 * After success it shows the unit's login code and, if a leader was created,
 * their one-time PIN.
 */

import { useState, type FormEvent } from 'react';
import { Button } from './Button';
import { ErrorAlert } from './ErrorAlert';
import { CredentialsNotice, type IssuedCredentials } from './CredentialsNotice';

export type UnitKind = 'fellowship' | 'senior_cell' | 'cell';

export interface CreateUnitValues {
  name: string;
  location?: string;
  senior_cell_id?: string;
  default_meeting_day?: string;
  meeting_time?: string;
  leader_name?: string;
  leader_phone?: string;
}

export interface CreateUnitResult {
  id: string;
  name: string;
  login_code?: string | null;
  leader?: IssuedCredentials | null;
}

interface Props {
  kind: UnitKind;
  isOpen: boolean;
  onClose: () => void;
  onSubmit: (values: CreateUnitValues) => Promise<CreateUnitResult>;
  /** Parent senior cells to choose from (cells only). */
  seniorCells?: { id: string; name: string }[];
}

const LABELS: Record<UnitKind, { title: string; leader: string }> = {
  fellowship: { title: 'Fellowship', leader: 'Pastor' },
  senior_cell: { title: 'Senior Cell', leader: 'Leader' },
  cell: { title: 'Cell', leader: 'Leader' },
};

const DAYS = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'];

const inputClass = 'w-full px-3 py-2 disabled:bg-gray-100';

const empty: CreateUnitValues = {
  name: '', location: '', senior_cell_id: '', default_meeting_day: 'monday',
  meeting_time: '', leader_name: '', leader_phone: '',
};

export function CreateUnitModal({ kind, isOpen, onClose, onSubmit, seniorCells = [] }: Props) {
  const [values, setValues] = useState<CreateUnitValues>(empty);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [result, setResult] = useState<CreateUnitResult | null>(null);
  const labels = LABELS[kind];

  if (!isOpen) return null;

  const set = (field: keyof CreateUnitValues) =>
    (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
      setValues((v) => ({ ...v, [field]: e.target.value }));

  const close = () => {
    setValues(empty);
    setError(null);
    setResult(null);
    onClose();
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!values.name?.trim()) {
      setError(`${labels.title} name is required`);
      return;
    }
    const seniorCellId = values.senior_cell_id || (seniorCells.length === 1 ? seniorCells[0].id : '');
    if (kind === 'cell' && !seniorCellId) {
      setError('Choose the senior cell this cell belongs to');
      return;
    }
    const phone = values.leader_phone?.replace(/[\s-]/g, '');
    if (phone && !/^\+\d{7,15}$/.test(phone)) {
      setError('Leader phone must be in international format, e.g. +237670000000');
      return;
    }

    setSaving(true);
    try {
      const payload: CreateUnitValues = {
        name: values.name.trim(),
        leader_name: values.leader_name?.trim() || undefined,
        leader_phone: phone || undefined,
      };
      if (kind === 'fellowship') payload.location = values.location?.trim() || undefined;
      if (kind === 'cell') {
        payload.senior_cell_id = seniorCellId;
        payload.default_meeting_day = values.default_meeting_day;
        payload.meeting_time = values.meeting_time || undefined;
      }
      setResult(await onSubmit(payload));
    } catch (err) {
      setError(err instanceof Error ? err.message : `Failed to create ${labels.title.toLowerCase()}`);
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      <div className="fixed inset-0 z-40 bg-black/50" onClick={close} />
      <div className="fixed inset-0 z-50 flex items-end justify-center sm:items-center sm:p-4" role="dialog" aria-modal="true">
        <div className="max-h-[92vh] w-full overflow-y-auto rounded-t-lg bg-white shadow-lg sm:max-w-md sm:rounded-lg">
          <div className="flex items-center justify-between border-b border-gray-200 px-5 py-4">
            <h2 className="text-lg font-medium text-navy">
              {result ? `${labels.title} created` : `Create ${labels.title}`}
            </h2>
            <button onClick={close} aria-label="Close" className="-m-1 rounded p-1 text-slate-500 hover:text-slate-800">
              <svg viewBox="0 0 16 16" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.75" aria-hidden>
                <path d="M4 4l8 8M12 4l-8 8" />
              </svg>
            </button>
          </div>

          {result ? (
            <div className="space-y-4 px-5 py-5">
              <p className="text-sm text-slate-700">
                <strong>{result.name}</strong> was created
                {result.login_code ? <> with login code <strong className="font-mono">{result.login_code}</strong></> : null}.
              </p>
              {result.leader && <CredentialsNotice credentials={result.leader} />}
              <div className="flex justify-end">
                <Button onClick={close}>Done</Button>
              </div>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-4 px-5 py-5">
              {error && <ErrorAlert message={error} onClose={() => setError(null)} />}

              <div>
                <label className="mb-1 block text-sm font-medium text-slate-700">{labels.title} name *</label>
                <input value={values.name} onChange={set('name')} className={inputClass} disabled={saving} autoFocus />
              </div>

              {kind === 'fellowship' && (
                <div>
                  <label className="mb-1 block text-sm font-medium text-slate-700">Location</label>
                  <input value={values.location} onChange={set('location')} className={inputClass} disabled={saving} />
                </div>
              )}

              {kind === 'cell' && (
                <>
                  {seniorCells.length !== 1 && (
                    <div>
                      <label className="mb-1 block text-sm font-medium text-slate-700">Senior cell *</label>
                      <select value={values.senior_cell_id} onChange={set('senior_cell_id')} className={inputClass} disabled={saving}>
                        <option value="">Select…</option>
                        {seniorCells.map((sc) => (
                          <option key={sc.id} value={sc.id}>{sc.name}</option>
                        ))}
                      </select>
                    </div>
                  )}
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="mb-1 block text-sm font-medium text-slate-700">Meeting day</label>
                      <select value={values.default_meeting_day} onChange={set('default_meeting_day')} className={inputClass} disabled={saving}>
                        {DAYS.map((d) => (
                          <option key={d} value={d}>{d[0].toUpperCase() + d.slice(1)}</option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="mb-1 block text-sm font-medium text-slate-700">Meeting time</label>
                      <input type="time" value={values.meeting_time} onChange={set('meeting_time')} className={inputClass} disabled={saving} />
                    </div>
                  </div>
                </>
              )}

              <fieldset className="rounded border border-gray-200 p-3">
                <legend className="px-1 text-sm font-medium text-slate-700">{labels.leader} (optional)</legend>
                <p className="mb-2 text-xs text-slate-500">
                  Add a phone number to create their account now. You will get a one-time PIN to share with them.
                </p>
                <div className="space-y-2">
                  <input value={values.leader_name} onChange={set('leader_name')} placeholder="Full name"
                    className={inputClass} disabled={saving} />
                  <input value={values.leader_phone} onChange={set('leader_phone')} placeholder="+237670000000"
                    className={inputClass} disabled={saving} inputMode="tel" />
                </div>
              </fieldset>

              <div className="flex gap-3 pt-2">
                <Button type="button" variant="secondary" onClick={close} disabled={saving} className="flex-1">Cancel</Button>
                <Button type="submit" loading={saving} className="flex-1">Create</Button>
              </div>
            </form>
          )}
        </div>
      </div>
    </>
  );
}

export default CreateUnitModal;
