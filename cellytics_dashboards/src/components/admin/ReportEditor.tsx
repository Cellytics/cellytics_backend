'use client';

import { useState, type FormEvent } from 'react';
import { Button } from '@/components/Button';
import { ErrorAlert } from '@/components/ErrorAlert';
import { Field, Modal, inputClass } from '@/components/Modal';
import { apiClient, getErrorMessage } from '@/lib/api';
import type { ReportDetail } from '@/types/report';

const COUNTS: [keyof ReportDetail, string][] = [
  ['total_attendance', 'Attendance'],
  ['first_timers', 'First timers'],
  ['new_members', 'New members'],
  ['number_saved', 'Saved'],
  ['filled_holy_ghost', 'Filled with the Holy Ghost'],
  ['souls_won', 'Souls won'],
  ['souls_retained', 'Souls retained'],
  ['souls_on_tracker', 'On the tracker'],
];

const MONEY: [keyof ReportDetail, string][] = [
  ['finance_offerings', 'Offerings'],
  ['finance_tithes', 'Tithes'],
  ['finance_thanksgiving', 'Thanksgiving'],
  ['finance_seed', 'Seed'],
  ['finance_partnership', 'Partnership'],
  ['finance_first_fruits', 'First fruits'],
];

const TEXT: [keyof ReportDetail, string][] = [
  ['testimonies', 'Testimonies'],
  ['challenges', 'Challenges'],
  ['monthly_plans', 'Monthly plans'],
  ['other_info', 'Other information'],
  ['pastors_remarks', "Pastor's remarks"],
];

const SINGLE: [keyof ReportDetail, string][] = [
  ['meeting_date', ''], ['meeting_type', ''], ['meeting_duration', ''], ['finance_collected_by', ''],
  ['currency', ''], ['status', ''], ['review_status', ''],
];

const KEYS = [...COUNTS, ...MONEY, ...TEXT, ...SINGLE].map(([k]) => k);
const NUMERIC = new Set<keyof ReportDetail>([...COUNTS, ...MONEY].map(([k]) => k).concat('meeting_duration'));

const asText = (v: unknown) => (v === null || v === undefined ? '' : String(v));

/** The super admin's correction of any report, outside the leader's edit limits. */
export function ReportEditor({ report, onClose, onSaved }: {
  report: ReportDetail;
  onClose: () => void;
  onSaved: (updated: ReportDetail) => void;
}) {
  const [v, setV] = useState<Record<string, string>>(() =>
    Object.fromEntries(KEYS.map((k) => [k, asText(report[k])])));
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const set = (k: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
    setV((old) => ({ ...old, [k]: e.target.value }));

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    const body: Record<string, unknown> = {};
    for (const k of KEYS) {
      if (v[k] === asText(report[k])) continue;
      if (NUMERIC.has(k)) {
        if (v[k].trim() === '' || Number.isNaN(Number(v[k])) || Number(v[k]) < 0) {
          return setError('Numbers must be zero or more');
        }
        body[k] = k.startsWith('finance_') ? v[k].trim() : Math.round(Number(v[k]));
      } else {
        body[k] = v[k];
      }
    }
    if (!Object.keys(body).length) return onClose();

    setSaving(true);
    try {
      const { data } = await apiClient.patch<ReportDetail>(`/api/reports/${report.id}`, body);
      onSaved(data);
      onClose();
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  const number = (k: keyof ReportDetail, label: string, step = '1') => (
    <Field key={k} label={label}>
      <input type="number" min="0" step={step} inputMode="decimal" value={v[k]} onChange={set(k)} className={`${inputClass} tabular-nums`} />
    </Field>
  );

  return (
    <Modal title={`Correct ${report.cell_name}'s report`} onClose={onClose} wide>
      <form onSubmit={submit} className="space-y-6">
        {error && <ErrorAlert message={error} onClose={() => setError(null)} />}
        <p className="text-sm text-slate-600">
          Only what you change is saved. The leader&apos;s own edit limits are not used up.
        </p>

        <fieldset className="grid gap-3 sm:grid-cols-3">
          <legend className="mb-2 text-sm font-medium text-navy">Meeting</legend>
          <Field label="Date" hint="Must stay in the same week">
            <input type="date" value={v.meeting_date} onChange={set('meeting_date')} className={inputClass} />
          </Field>
          <Field label="Type">
            <input value={v.meeting_type} onChange={set('meeting_type')} className={inputClass} />
          </Field>
          {number('meeting_duration', 'Minutes')}
        </fieldset>

        <fieldset className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <legend className="mb-2 text-sm font-medium text-navy">People</legend>
          {COUNTS.map(([k, label]) => number(k, label))}
        </fieldset>

        <fieldset className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          <legend className="mb-2 text-sm font-medium text-navy">Giving ({v.currency || 'XAF'})</legend>
          {MONEY.map(([k, label]) => number(k, label, '0.01'))}
          <Field label="Collected by">
            <input value={v.finance_collected_by} onChange={set('finance_collected_by')} className={inputClass} />
          </Field>
          <Field label="Currency">
            <input value={v.currency} onChange={(e) => setV({ ...v, currency: e.target.value.toUpperCase().slice(0, 3) })}
              className={`${inputClass} uppercase`} />
          </Field>
        </fieldset>

        <fieldset className="space-y-3">
          <legend className="mb-2 text-sm font-medium text-navy">Notes</legend>
          {TEXT.map(([k, label]) => (
            <Field key={k} label={label}>
              <textarea value={v[k]} onChange={set(k)} rows={2} className={inputClass} />
            </Field>
          ))}
        </fieldset>

        <fieldset className="grid gap-3 sm:grid-cols-2">
          <legend className="mb-2 text-sm font-medium text-navy">Status</legend>
          <Field label="Submission">
            <select value={v.status} onChange={set('status')} className={inputClass}>
              <option value="submitted">On time</option>
              <option value="late">Late</option>
            </select>
          </Field>
          <Field label="Review">
            <select value={v.review_status} onChange={set('review_status')} className={inputClass}>
              <option value="pending">Waiting for review</option>
              <option value="approved">Approved</option>
              <option value="changes_requested">Sent back</option>
            </select>
          </Field>
        </fieldset>

        <div className="sticky bottom-0 -mx-5 flex justify-end gap-2 border-t border-gray-200 bg-white px-5 py-3">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" loading={saving}>Save corrections</Button>
        </div>
      </form>
    </Modal>
  );
}
