'use client';

import { Suspense, useEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { useAuth } from '@/context/AuthContext';
import { useSync } from '@/components/leader/AppShell';
import { CameraIcon, ImageIcon, PlusIcon } from '@/components/leader/icons';
import { apiClient, getErrorMessage, mediaUrl } from '@/lib/api';
import { defaultMeetingDate, isoDay, MEETING_TYPES, meetingWeekLabel, type CellDashboard } from '@/lib/leader';
import { addToOutbox, newClientId, readOutbox, type OutboxPhoto } from '@/lib/outbox';
import { photoDateProblem, preparePhoto, type PhotoSource } from '@/lib/photos';
import { DEFAULT_CURRENCY } from '@/utils/format';
import type { ReportDetail } from '@/types/report';

const DRAFT_KEY = 'cellytics:report-draft';
const MAX_PHOTOS = 2;
const MAX_TEACHERS = 4;

const ATTENDANCE = [
  ['total_attendance', 'Total present'],
  ['first_timers', 'First timers'],
  ['new_members', 'New members'],
  ['filled_holy_ghost', 'Filled with the Holy Ghost'],
  ['number_saved', 'Saved in the meeting'],
  ['souls_won', 'Souls won this week'],
  ['souls_retained', 'Souls retained'],
  ['souls_on_tracker', 'On the soul tracker'],
] as const;

const GIVING = [
  ['finance_offerings', 'Offerings'],
  ['finance_tithes', 'Tithes'],
  ['finance_thanksgiving', 'Thanksgiving'],
  ['finance_seed', 'Seed'],
  ['finance_partnership', 'Partnership'],
  ['finance_first_fruits', 'First fruits'],
] as const;

type NumberKey = (typeof ATTENDANCE)[number][0] | (typeof GIVING)[number][0];

interface Activity {
  activity_name: string;
  duration_minutes: string;
  handler: string;
}
interface Soul {
  name: string;
  phone: string;
  is_first_timer: boolean;
}

interface FormState {
  meeting_date: string;
  meeting_type: string;
  meeting_duration: string;
  numbers: Partial<Record<NumberKey, string>>;
  teachers: string[];
  activities: Activity[];
  souls: Soul[];
  finance_collected_by: string;
  testimonies: string;
  challenges: string;
  monthly_plans: string;
  other_info: string;
}

const blankForm = (meetingDate: string): FormState => ({
  meeting_date: meetingDate,
  meeting_type: 'Bible Study',
  meeting_duration: '90',
  numbers: {},
  teachers: [''],
  activities: [],
  souls: [],
  finance_collected_by: '',
  testimonies: '',
  challenges: '',
  monthly_plans: '',
  other_info: '',
});

const str = (v: unknown) => (v === null || v === undefined || v === 0 ? '' : String(v));

function fromReport(r: Pick<ReportDetail, NumberKey> & Partial<ReportDetail> & { meeting_date: string | null }): FormState {
  const numbers: FormState['numbers'] = {};
  [...ATTENDANCE, ...GIVING].forEach(([k]) => (numbers[k] = str(r[k])));
  return {
    meeting_date: (r.meeting_date || '').slice(0, 10),
    meeting_type: r.meeting_type || 'Bible Study',
    meeting_duration: str(r.meeting_duration) || '90',
    numbers,
    teachers: r.bible_class_teachers?.length ? [...r.bible_class_teachers] : [''],
    activities: (r.activities || []).map((a) => ({
      activity_name: a.activity_name,
      duration_minutes: str(a.duration_minutes),
      handler: a.handler || '',
    })),
    souls: (r.soul_winning_records || []).map((s) => ({
      name: s.name,
      phone: s.phone || '',
      is_first_timer: !!s.is_first_timer,
    })),
    finance_collected_by: r.finance_collected_by || '',
    testimonies: r.testimonies || '',
    challenges: r.challenges || '',
    monthly_plans: r.monthly_plans || '',
    other_info: r.other_info || '',
  };
}

function Card({ title, hint, children }: { title: string; hint?: string; children: React.ReactNode }) {
  return (
    <section className="rounded-2xl bg-white p-4">
      <h2 className="font-serif text-lg text-navy">{title}</h2>
      {hint && <p className="mt-0.5 text-xs text-slate-500">{hint}</p>}
      <div className="mt-3 space-y-3">{children}</div>
    </section>
  );
}

const inputClass =
  'w-full rounded-xl border border-gray-200 bg-slate-50 px-3 py-2.5 text-[16px] text-slate-900 focus:border-navy focus:bg-white focus:ring-0';

function NumberField({
  label,
  value,
  onChange,
  prefix,
}: {
  label: string;
  value: string | undefined;
  onChange: (v: string) => void;
  prefix?: string;
}) {
  return (
    <label className="block">
      <span className="text-xs text-slate-600">{label}</span>
      <div className="relative mt-1">
        {prefix && (
          <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-xs font-semibold text-slate-400">
            {prefix}
          </span>
        )}
        <input
          inputMode="numeric"
          value={value ?? ''}
          onChange={(e) => onChange(e.target.value.replace(/[^\d]/g, ''))}
          placeholder="0"
          className={`${inputClass} tabular-nums ${prefix ? 'pl-12' : ''}`}
        />
      </div>
    </label>
  );
}

function AddButton({ onClick, children, disabled }: { onClick: () => void; children: React.ReactNode; disabled?: boolean }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className="flex w-full items-center justify-center gap-1.5 rounded-xl border border-dashed border-navy/30 py-2.5 text-sm font-semibold text-navy disabled:opacity-40"
    >
      <PlusIcon />
      {children}
    </button>
  );
}

function RemoveButton({ onClick, label }: { onClick: () => void; label: string }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl text-xl text-slate-400 active:bg-slate-100"
    >
      ×
    </button>
  );
}

function ReportForm() {
  const router = useRouter();
  const search = useSearchParams();
  const draftId = search.get('draft');
  // A refused correction reopened from the outbox is still a correction.
  const [editId] = useState<string | null>(
    () => search.get('edit') || (draftId ? readOutbox().find((i) => i.client_id === draftId)?.report_id ?? null : null)
  );
  const { user } = useAuth();
  const { syncNow } = useSync();
  const currency = user?.preferred_currency || DEFAULT_CURRENCY;

  const [form, setForm] = useState<FormState | null>(null);
  const [photos, setPhotos] = useState<OutboxPhoto[]>([]);
  const [clientId] = useState(() => draftId || newClientId());
  const [loadError, setLoadError] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [photoBusy, setPhotoBusy] = useState(false);
  const [saving, setSaving] = useState(false);
  const cameraInput = useRef<HTMLInputElement>(null);
  const galleryInput = useRef<HTMLInputElement>(null);

  // Start from: the report being corrected, a refused outbox item, a saved draft, or blank.
  useEffect(() => {
    if (editId && !draftId) {
      apiClient
        .get<ReportDetail>(`/api/reports/${editId}`)
        .then(({ data }) => {
          setForm(fromReport(data));
          setPhotos(data.photos.map((p) => ({ dataUrl: '', url: p.url, taken_at: p.taken_at ?? null, source: p.source ?? 'gallery' })));
        })
        .catch((err) => setLoadError(getErrorMessage(err)));
      return;
    }
    if (draftId) {
      const item = readOutbox().find((i) => i.client_id === draftId);
      if (item) {
        setForm(item.payload.__form as FormState);
        setPhotos(item.photos);
        return;
      }
    }
    try {
      const saved = JSON.parse(localStorage.getItem(DRAFT_KEY) || 'null');
      if (saved?.cell_id === user?.cell_id && saved.form) {
        setForm(saved.form);
        return;
      }
    } catch {
      /* no draft */
    }
    let meetingDay: string | undefined;
    try {
      const cached = localStorage.getItem(`cellytics:cache:/api/dashboards/cell/${user?.cell_id}:{}`);
      meetingDay = cached ? (JSON.parse(cached) as CellDashboard).default_meeting_day : undefined;
    } catch {
      /* use Monday */
    }
    setForm(blankForm(defaultMeetingDate(meetingDay)));
  }, [editId, draftId, user?.cell_id]);

  // Keep an unsent new report on the phone while it is being written.
  useEffect(() => {
    if (!form || editId || draftId) return;
    try {
      localStorage.setItem(DRAFT_KEY, JSON.stringify({ cell_id: user?.cell_id, form }));
    } catch {
      /* storage full */
    }
  }, [form, editId, draftId, user?.cell_id]);

  const givingTotal = useMemo(
    () => GIVING.reduce((sum, [k]) => sum + Number(form?.numbers[k] || 0), 0),
    [form]
  );

  if (loadError) {
    return (
      <div className="p-6 text-center">
        <p className="text-sm text-slate-600">{loadError}</p>
        <Link href="/app" className="mt-4 inline-block text-sm font-semibold text-navy">
          Back home
        </Link>
      </div>
    );
  }
  if (!form) return <div className="m-4 h-64 animate-pulse rounded-2xl bg-white" />;

  const set = (patch: Partial<FormState>) => setForm({ ...form, ...patch });
  const setNumber = (key: NumberKey, value: string) => set({ numbers: { ...form.numbers, [key]: value } });

  const addPhoto = async (file: File | undefined, source: PhotoSource) => {
    if (!file) return;
    setPhotoBusy(true);
    setProblem(null);
    try {
      const photo = await preparePhoto(file, source);
      const issue = photoDateProblem(photo.taken_at, form.meeting_date);
      if (issue) setProblem(issue);
      else setPhotos((list) => [...list, photo].slice(0, MAX_PHOTOS));
    } catch (err) {
      setProblem(err instanceof Error ? err.message : 'That photo could not be used.');
    } finally {
      setPhotoBusy(false);
    }
  };

  const submit = () => {
    setProblem(null);
    if (!form.meeting_date) return setProblem('Choose the meeting date.');
    if (form.meeting_date > isoDay(new Date())) return setProblem('The meeting date cannot be in the future.');
    if (!form.numbers.total_attendance) return setProblem('Enter how many people were present.');
    const badPhoto = photos.map((p) => photoDateProblem(p.taken_at, form.meeting_date)).find(Boolean);
    if (badPhoto) return setProblem(badPhoto);

    const n = (k: NumberKey) => Number(form.numbers[k] || 0);
    const payload: Record<string, unknown> = {
      cell_id: user?.cell_id,
      meeting_date: form.meeting_date,
      meeting_week: meetingWeekLabel(form.meeting_date),
      meeting_type: form.meeting_type,
      meeting_duration: Number(form.meeting_duration || 0),
      bible_class_teachers: form.teachers.map((t) => t.trim()).filter(Boolean),
      activities: form.activities
        .filter((a) => a.activity_name.trim())
        .map((a) => ({
          activity_name: a.activity_name.trim(),
          duration_minutes: Number(a.duration_minutes || 0),
          handler: a.handler.trim() || null,
        })),
      soul_winning_records: form.souls
        .filter((s) => s.name.trim())
        .map((s) => ({ name: s.name.trim(), phone: s.phone.trim() || null, is_first_timer: s.is_first_timer })),
      currency,
      finance_collected_by: form.finance_collected_by.trim() || null,
      testimonies: form.testimonies.trim() || null,
      challenges: form.challenges.trim() || null,
      monthly_plans: form.monthly_plans.trim() || null,
      other_info: form.other_info.trim() || null,
      // Kept so a refused report can be reopened exactly as it was written.
      __form: form,
    };
    ATTENDANCE.forEach(([k]) => (payload[k] = n(k)));
    GIVING.forEach(([k]) => (payload[k] = n(k)));

    setSaving(true);
    try {
      addToOutbox({
        client_id: clientId,
        report_id: editId || undefined,
        cell_name: user?.cell_name || '',
        meeting_date: form.meeting_date,
        created_at: new Date().toISOString(),
        payload,
        photos,
      });
      if (!editId && !draftId) localStorage.removeItem(DRAFT_KEY);
      syncNow();
      router.replace('/app');
    } catch (err) {
      setSaving(false);
      setProblem(err instanceof Error ? err.message : 'The report could not be saved.');
    }
  };

  return (
    <div>
      <header
        className="sticky top-0 z-10 flex items-center justify-between border-b border-gray-200 bg-[#F6F5F1]/95 px-4 pb-3 backdrop-blur"
        style={{ paddingTop: 'max(env(safe-area-inset-top), 0.75rem)' }}
      >
        <button onClick={() => router.back()} className="text-sm font-medium text-slate-600">
          Cancel
        </button>
        <h1 className="font-serif text-lg text-navy">{editId ? 'Correct report' : 'Weekly report'}</h1>
        <span className="w-12" />
      </header>

      <div className="space-y-3 p-4">
        <Card title="The meeting">
          <label className="block">
            <span className="text-xs text-slate-600">Date of the meeting</span>
            <input
              type="date"
              value={form.meeting_date}
              max={isoDay(new Date())}
              disabled={!!editId}
              onChange={(e) => set({ meeting_date: e.target.value })}
              className={`${inputClass} mt-1`}
            />
          </label>
          <div className="grid grid-cols-2 gap-3">
            <label className="block">
              <span className="text-xs text-slate-600">Type</span>
              <select
                value={form.meeting_type}
                onChange={(e) => set({ meeting_type: e.target.value })}
                className={`${inputClass} mt-1`}
              >
                {[...new Set([...MEETING_TYPES, form.meeting_type])].map((t) => (
                  <option key={t}>{t}</option>
                ))}
              </select>
            </label>
            <NumberField
              label="Length (minutes)"
              value={form.meeting_duration}
              onChange={(v) => set({ meeting_duration: v })}
            />
          </div>
        </Card>

        <Card title="Attendance">
          <div className="grid grid-cols-2 gap-3">
            {ATTENDANCE.map(([key, label]) => (
              <NumberField key={key} label={label} value={form.numbers[key]} onChange={(v) => setNumber(key, v)} />
            ))}
          </div>
        </Card>

        <Card title="Bible class teachers" hint="Up to four.">
          {form.teachers.map((t, i) => (
            <div key={i} className="flex gap-2">
              <input
                value={t}
                onChange={(e) => set({ teachers: form.teachers.map((x, j) => (j === i ? e.target.value : x)) })}
                placeholder={`Teacher ${i + 1}`}
                aria-label={`Teacher ${i + 1}`}
                className={inputClass}
              />
              {form.teachers.length > 1 && (
                <RemoveButton label="Remove teacher" onClick={() => set({ teachers: form.teachers.filter((_, j) => j !== i) })} />
              )}
            </div>
          ))}
          <AddButton
            disabled={form.teachers.length >= MAX_TEACHERS}
            onClick={() => set({ teachers: [...form.teachers, ''] })}
          >
            Add a teacher
          </AddButton>
        </Card>

        <Card title="Activities">
          {form.activities.map((a, i) => {
            const update = (patch: Partial<Activity>) =>
              set({ activities: form.activities.map((x, j) => (j === i ? { ...x, ...patch } : x)) });
            return (
              <div key={i} className="space-y-2 rounded-xl border border-gray-100 p-3">
                <div className="flex gap-2">
                  <input
                    value={a.activity_name}
                    onChange={(e) => update({ activity_name: e.target.value })}
                    placeholder="Activity, e.g. Praise and worship"
                    aria-label="Activity"
                    className={inputClass}
                  />
                  <RemoveButton label="Remove activity" onClick={() => set({ activities: form.activities.filter((_, j) => j !== i) })} />
                </div>
                <div className="grid grid-cols-[1fr_7rem] gap-2">
                  <input
                    value={a.handler}
                    onChange={(e) => update({ handler: e.target.value })}
                    placeholder="Led by"
                    aria-label="Led by"
                    className={inputClass}
                  />
                  <input
                    inputMode="numeric"
                    value={a.duration_minutes}
                    onChange={(e) => update({ duration_minutes: e.target.value.replace(/[^\d]/g, '') })}
                    placeholder="Minutes"
                    aria-label="Minutes"
                    className={inputClass}
                  />
                </div>
              </div>
            );
          })}
          <AddButton onClick={() => set({ activities: [...form.activities, { activity_name: '', duration_minutes: '', handler: '' }] })}>
            Add an activity
          </AddButton>
        </Card>

        <Card title="Souls won" hint="Name and phone of each person, for follow-up.">
          {form.souls.map((s, i) => {
            const update = (patch: Partial<Soul>) =>
              set({ souls: form.souls.map((x, j) => (j === i ? { ...x, ...patch } : x)) });
            return (
              <div key={i} className="space-y-2 rounded-xl border border-gray-100 p-3">
                <div className="flex gap-2">
                  <input
                    value={s.name}
                    onChange={(e) => update({ name: e.target.value })}
                    placeholder="Name"
                    aria-label="Name"
                    className={inputClass}
                  />
                  <RemoveButton label="Remove person" onClick={() => set({ souls: form.souls.filter((_, j) => j !== i) })} />
                </div>
                <input
                  type="tel"
                  value={s.phone}
                  onChange={(e) => update({ phone: e.target.value })}
                  placeholder="Phone"
                  aria-label="Phone"
                  className={inputClass}
                />
                <label className="flex items-center gap-2 text-sm text-slate-700">
                  <input
                    type="checkbox"
                    checked={s.is_first_timer}
                    onChange={(e) => update({ is_first_timer: e.target.checked })}
                    className="h-5 w-5 rounded border-gray-300 text-navy"
                  />
                  First time at the cell
                </label>
              </div>
            );
          })}
          <AddButton onClick={() => set({ souls: [...form.souls, { name: '', phone: '', is_first_timer: false }] })}>
            Add a person
          </AddButton>
        </Card>

        <Card title="Giving" hint={`Amounts in ${currency}. You can change the currency in Profile.`}>
          <div className="grid grid-cols-2 gap-3">
            {GIVING.map(([key, label]) => (
              <NumberField key={key} label={label} value={form.numbers[key]} onChange={(v) => setNumber(key, v)} prefix={currency} />
            ))}
          </div>
          <div className="flex justify-between border-t border-gray-100 pt-3 text-sm">
            <span className="text-slate-600">Total</span>
            <span className="font-semibold tabular-nums text-navy">
              {currency} {givingTotal.toLocaleString()}
            </span>
          </div>
          <label className="block">
            <span className="text-xs text-slate-600">Collected by</span>
            <input
              value={form.finance_collected_by}
              onChange={(e) => set({ finance_collected_by: e.target.value })}
              className={`${inputClass} mt-1`}
            />
          </label>
        </Card>

        <Card title="Photos" hint="One or two photos from this meeting. Gallery photos must be from the meeting week.">
          {photos.length > 0 && (
            <div className="grid grid-cols-2 gap-2">
              {photos.map((p, i) => (
                <figure key={p.url || i} className="relative">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={p.dataUrl || mediaUrl(p.url)} alt={`Meeting photo ${i + 1}`} className="aspect-[4/3] w-full rounded-xl object-cover" />
                  <button
                    type="button"
                    onClick={() => setPhotos(photos.filter((_, j) => j !== i))}
                    aria-label="Remove photo"
                    className="absolute right-1.5 top-1.5 flex h-8 w-8 items-center justify-center rounded-full bg-black/55 text-lg text-white"
                  >
                    ×
                  </button>
                  <figcaption className="mt-1 text-[11px] text-slate-500">
                    {p.taken_at
                      ? new Date(p.taken_at).toLocaleString(undefined, { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
                      : 'Date unknown'}
                  </figcaption>
                </figure>
              ))}
            </div>
          )}
          {photos.length < MAX_PHOTOS && (
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                disabled={photoBusy}
                onClick={() => cameraInput.current?.click()}
                className="flex items-center justify-center gap-2 rounded-xl bg-slate-100 py-3 text-sm font-semibold text-navy disabled:opacity-50"
              >
                <CameraIcon /> Take photo
              </button>
              <button
                type="button"
                disabled={photoBusy}
                onClick={() => galleryInput.current?.click()}
                className="flex items-center justify-center gap-2 rounded-xl bg-slate-100 py-3 text-sm font-semibold text-navy disabled:opacity-50"
              >
                <ImageIcon /> From gallery
              </button>
            </div>
          )}
          <input
            ref={cameraInput}
            type="file"
            accept="image/*"
            capture="environment"
            hidden
            onChange={(e) => {
              addPhoto(e.target.files?.[0], 'camera');
              e.target.value = '';
            }}
          />
          <input
            ref={galleryInput}
            type="file"
            accept="image/*"
            hidden
            onChange={(e) => {
              addPhoto(e.target.files?.[0], 'gallery');
              e.target.value = '';
            }}
          />
        </Card>

        <Card title="Notes">
          {(
            [
              ['testimonies', 'Testimonies'],
              ['challenges', 'Challenges'],
              ['monthly_plans', 'Plans'],
              ['other_info', 'Anything else'],
            ] as const
          ).map(([key, label]) => (
            <label key={key} className="block">
              <span className="text-xs text-slate-600">{label}</span>
              <textarea
                rows={3}
                value={form[key]}
                onChange={(e) => set({ [key]: e.target.value } as Partial<FormState>)}
                className={`${inputClass} mt-1`}
              />
            </label>
          ))}
        </Card>

        {problem && (
          <p role="alert" className="rounded-xl bg-orange-accent/10 px-4 py-3 text-sm text-slate-800">
            {problem}
          </p>
        )}

        <button
          type="button"
          onClick={submit}
          disabled={saving}
          className="w-full rounded-xl bg-navy py-3.5 text-base font-semibold text-white disabled:opacity-60"
        >
          {editId ? 'Send correction' : 'Send report'}
        </button>
        <p className="pb-2 text-center text-xs text-slate-500">
          No connection? It is saved on this phone and sends by itself.
        </p>
      </div>
    </div>
  );
}

export default function ReportPage() {
  return (
    <Suspense fallback={<div className="m-4 h-64 animate-pulse rounded-2xl bg-white" />}>
      <ReportForm />
    </Suspense>
  );
}
