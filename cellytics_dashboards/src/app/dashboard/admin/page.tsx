'use client';

import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { Page } from '@/components/Page';
import { Button } from '@/components/Button';
import { ErrorAlert } from '@/components/ErrorAlert';
import { SuccessAlert } from '@/components/SuccessAlert';
import { LoadingSpinner } from '@/components/LoadingSpinner';
import { CredentialsNotice, type IssuedCredentials } from '@/components/CredentialsNotice';
import { ROLE_LABEL } from '@/components/Sidebar';
import { apiClient, getErrorMessage } from '@/lib/api';
import { formatDate, formatWeek } from '@/utils/format';
import type { PinIssuedResponse } from '@/types/zone';
import type { ActivityEvent, SystemHealth, SystemOverview, SystemPerson } from '@/types/system';

// ── Small helpers ────────────────────────────────────────────────────────────

function ago(iso: string | null | undefined) {
  if (!iso) return 'Never';
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (minutes < 1) return 'just now';
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  return days < 14 ? `${days} d ago` : formatDate(iso);
}

function bytes(n: number | null | undefined) {
  if (n == null) return '—';
  if (n < 1024 * 1024) return `${Math.max(1, Math.round(n / 1024))} KB`;
  if (n < 1024 ** 3) return `${(n / 1024 ** 2).toFixed(1)} MB`;
  return `${(n / 1024 ** 3).toFixed(2)} GB`;
}

const pct = (part: number, whole: number) => (whole ? Math.round((part / whole) * 100) : 0);

type Level = 'ok' | 'warn' | 'bad' | 'off';
const LEVEL: Record<Level, { dot: string; text: string }> = {
  ok: { dot: 'bg-green-600', text: 'OK' },
  warn: { dot: 'bg-amber-500', text: 'Check' },
  bad: { dot: 'bg-red-600', text: 'Problem' },
  off: { dot: 'bg-slate-400', text: 'Off' },
};

function Status({ level, label }: { level: Level; label?: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-700">
      <span className={`h-2 w-2 rounded-full ${LEVEL[level].dot}`} aria-hidden />
      {label ?? LEVEL[level].text}
    </span>
  );
}

function Section({ title, note, children }: { title: string; note?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section className="rounded-lg border border-gray-200 bg-white">
      <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-gray-100 px-4 py-3 sm:px-5">
        <h2 className="font-medium text-navy">{title}</h2>
        {note && <p className="text-xs text-slate-500">{note}</p>}
      </div>
      {children}
    </section>
  );
}

function Meter({ value, max }: { value: number; max: number }) {
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-20 overflow-hidden rounded-full bg-slate-100 sm:w-28" aria-hidden>
        <div className="h-full rounded-full bg-navy" style={{ width: `${pct(value, max)}%` }} />
      </div>
      <span className="tabular-nums text-slate-700">{value}/{max}</span>
    </div>
  );
}

const th = 'px-4 py-2 font-medium sm:px-5';
const td = 'px-4 py-2.5 sm:px-5';

// ── Sections ─────────────────────────────────────────────────────────────────

function Health({ h }: { h: SystemHealth }) {
  const rows: { name: string; level: Level; status?: string; detail: React.ReactNode }[] = [
    {
      name: 'Database',
      level: h.database_ms > 1500 ? 'warn' : 'ok',
      detail: <>Answered in {h.database_ms} ms · {bytes(h.database_bytes)}{h.migration ? <> · schema {h.migration}</> : null}</>,
    },
    {
      name: 'Photo storage',
      level: h.storage_problem ? 'bad' : h.storage === 'Database' ? 'warn' : 'ok',
      detail: h.storage_problem
        ? <>{h.storage} is not answering: {h.storage_problem}</>
        : h.storage === 'Database'
          ? <>No outside storage set up; photos are kept in the database ({bytes(h.photo_bytes_in_database)})</>
          : <>{h.storage}{h.photo_fallbacks_7d > 0 && <> · {h.photo_fallbacks_7d} photo{h.photo_fallbacks_7d === 1 ? '' : 's'} fell back to the database this week</>}</>,
    },
    {
      name: 'Push notifications',
      level: h.push_configured ? 'ok' : 'off',
      status: h.push_configured ? 'On' : 'Off',
      detail: h.push_configured ? 'Firebase is set up' : 'No Firebase credentials; reminders reach leaders only inside the app',
    },
    {
      name: 'Saturday reminder',
      level: h.reminder_hour == null ? 'off' : 'ok',
      status: h.reminder_hour == null ? 'Off' : 'On',
      detail: h.reminder_hour == null ? 'Disabled' : `Sent at ${String(h.reminder_hour).padStart(2, '0')}:00 to cells that have not reported`,
    },
  ];

  return (
    <Section title="Health" note={h.environment}>
      <ul className="divide-y divide-gray-100">
        {rows.map((r) => (
          <li key={r.name} className="grid gap-1 px-4 py-3 text-sm sm:grid-cols-[11rem_6rem_1fr] sm:items-center sm:gap-4 sm:px-5">
            <span className="font-medium text-slate-900">{r.name}</span>
            <Status level={r.level} label={r.status} />
            <span className="text-slate-600">{r.detail}</span>
          </li>
        ))}
      </ul>
    </Section>
  );
}

function Tiles({ data }: { data: SystemOverview }) {
  const t = data.pulse_totals;
  const leaders = data.adoption.find((a) => a.role === 'cell_leader');
  const tiles = [
    { label: 'Cells reported this week', value: `${t.reported} of ${t.cells}`, sub: `${pct(t.reported, t.cells)}%${t.late ? ` · ${t.late} late` : ''}` },
    { label: 'Cell leaders signed in', value: leaders ? `${leaders.signed_in} of ${leaders.total}` : '—', sub: leaders ? `${leaders.active_30d} active in the last 30 days` : '' },
    { label: 'Waiting for review', value: String(t.awaiting_review), sub: `${data.attention.overdue_reviews.length} older than 3 days` },
    { label: 'People', value: String(data.counts.users), sub: `${data.counts.fellowships} fellowships · ${data.counts.cells} cells` },
  ];
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      {tiles.map((tile) => (
        <div key={tile.label} className="rounded-lg border border-gray-200 bg-white p-4">
          <p className="text-xs text-slate-500">{tile.label}</p>
          <p className="mt-1 text-2xl font-semibold tabular-nums text-navy">{tile.value}</p>
          {tile.sub && <p className="mt-0.5 text-xs text-slate-500">{tile.sub}</p>}
        </div>
      ))}
    </div>
  );
}

function Pulse({ data }: { data: SystemOverview }) {
  const multiZone = data.counts.zones > 1;
  return (
    <Section title="Reporting this week" note={`Week of ${formatWeek(data.week_start)}`}>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[640px] text-left text-sm">
          <thead className="text-xs text-slate-500">
            <tr>
              <th className={th}>Fellowship</th>
              <th className={th}>Reported</th>
              <th className={`${th} text-right`}>Late</th>
              <th className={`${th} text-right`}>To review</th>
              <th className={`${th} text-right`}>Sent back</th>
              <th className={th}>Leaders signed in</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {data.pulse.map((p) => (
              <tr key={p.fellowship_id}>
                <td className={td}>
                  <Link href={`/dashboard/fellowship/${p.fellowship_id}`} className="font-medium text-slate-900 hover:text-navy hover:underline">
                    {p.fellowship}
                  </Link>
                  {multiZone && <span className="block text-xs text-slate-500">{p.zone}</span>}
                </td>
                <td className={td}><Meter value={p.reported} max={p.cells} /></td>
                <td className={`${td} text-right tabular-nums`}>{p.late || '—'}</td>
                <td className={`${td} text-right tabular-nums`}>{p.awaiting_review || '—'}</td>
                <td className={`${td} text-right tabular-nums`}>{p.sent_back || '—'}</td>
                <td className={td}><Meter value={p.leaders_signed_in} max={p.leaders} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {data.pulse_totals.offline_synced > 0 && (
        <p className="border-t border-gray-100 px-4 py-2 text-xs text-slate-500 sm:px-5">
          {data.pulse_totals.offline_synced} report{data.pulse_totals.offline_synced === 1 ? ' was' : 's were'} written offline and sent later.
        </p>
      )}
    </Section>
  );
}

function Adoption({ data }: { data: SystemOverview }) {
  return (
    <Section title="Who is using it" note="Active = signed in within 30 days">
      <div className="overflow-x-auto">
        <table className="w-full min-w-[520px] text-left text-sm">
          <thead className="text-xs text-slate-500">
            <tr>
              <th className={th}>Role</th>
              <th className={`${th} text-right`}>People</th>
              <th className={`${th} text-right`}>Ever signed in</th>
              <th className={`${th} text-right`}>Active</th>
              <th className={`${th} text-right`}>On one-time PIN</th>
              <th className={`${th} text-right`}>Locked</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100 tabular-nums">
            {data.adoption.map((a) => (
              <tr key={a.role}>
                <td className={`${td} font-medium text-slate-900`}>{ROLE_LABEL[a.role] ?? a.role}</td>
                <td className={`${td} text-right`}>{a.total}</td>
                <td className={`${td} text-right`}>{a.signed_in}</td>
                <td className={`${td} text-right`}>{a.active_30d}</td>
                <td className={`${td} text-right`}>{a.one_time_pin || '—'}</td>
                <td className={`${td} text-right ${a.locked ? 'font-medium text-red-700' : ''}`}>{a.locked || '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Section>
  );
}

function PersonRow({ p, busy, actions }: { p: SystemPerson; busy: boolean; actions: { label: string; run: () => void }[] }) {
  return (
    <li className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-2.5 text-sm sm:px-5">
      <div className="min-w-0">
        <p className="font-medium text-slate-900">{p.name}</p>
        <p className="text-xs text-slate-500">
          {ROLE_LABEL[p.role] ?? p.role}{p.unit && <> · {p.unit}</>} · {p.phone}
        </p>
      </div>
      <div className="flex gap-4">
        {actions.map((a) => (
          <button key={a.label} onClick={a.run} disabled={busy}
            className="font-medium text-navy hover:underline disabled:opacity-50">
            {a.label}
          </button>
        ))}
      </div>
    </li>
  );
}

const UNIT_LABEL = { fellowship: 'Fellowship', senior_cell: 'Senior cell', cell: 'Cell' };

function Attention({ data, busyId, onUnlock, onResetPin }: {
  data: SystemOverview;
  busyId: string | null;
  onUnlock: (p: SystemPerson) => void;
  onResetPin: (p: SystemPerson) => void;
}) {
  const a = data.attention;
  const [showAll, setShowAll] = useState(false);
  const neverShown = showAll ? a.never_signed_in : a.never_signed_in.slice(0, 8);
  const nothing = !a.locked.length && !a.never_signed_in_total && !a.units_without_leader_total && !a.overdue_reviews.length;

  return (
    <Section title="Needs attention">
      {nothing && <p className="px-4 py-6 text-sm text-slate-500 sm:px-5">Nothing needs attention.</p>}

      {a.locked.length > 0 && (
        <div>
          <h3 className="bg-slate-50 px-4 py-2 text-xs font-medium text-slate-600 sm:px-5">Locked out after wrong PINs ({a.locked.length})</h3>
          <ul className="divide-y divide-gray-100">
            {a.locked.map((p) => (
              <PersonRow key={p.id} p={p} busy={busyId === p.id} actions={[
                { label: 'Unlock', run: () => onUnlock(p) },
                { label: 'New PIN', run: () => onResetPin(p) },
              ]} />
            ))}
          </ul>
        </div>
      )}

      {a.overdue_reviews.length > 0 && (
        <div>
          <h3 className="bg-slate-50 px-4 py-2 text-xs font-medium text-slate-600 sm:px-5">Reports waiting more than 3 days for review ({a.overdue_reviews.length})</h3>
          <ul className="divide-y divide-gray-100">
            {a.overdue_reviews.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center justify-between gap-x-4 px-4 py-2.5 text-sm sm:px-5">
                <span>
                  <span className="font-medium text-slate-900">{r.cell}</span>
                  <span className="text-slate-500"> · {r.fellowship} · sent {ago(r.submitted_at)}</span>
                </span>
                <Link href={`/dashboard/reports/${r.id}`} className="font-medium text-navy hover:underline">Open</Link>
              </li>
            ))}
          </ul>
        </div>
      )}

      {a.units_without_leader_total > 0 && (
        <div>
          <h3 className="bg-slate-50 px-4 py-2 text-xs font-medium text-slate-600 sm:px-5">No leader assigned ({a.units_without_leader_total})</h3>
          <ul className="divide-y divide-gray-100">
            {a.units_without_leader.map((u) => (
              <li key={u.id} className="px-4 py-2.5 text-sm sm:px-5">
                <span className="font-medium text-slate-900">{u.name}</span>
                <span className="text-slate-500"> · {UNIT_LABEL[u.type]}{u.parent && <> in {u.parent}</>}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {a.never_signed_in_total > 0 && (
        <div>
          <h3 className="bg-slate-50 px-4 py-2 text-xs font-medium text-slate-600 sm:px-5">
            Never signed in ({a.never_signed_in_total})
          </h3>
          <ul className="divide-y divide-gray-100">
            {neverShown.map((p) => (
              <PersonRow key={p.id} p={p} busy={busyId === p.id} actions={[{ label: 'New PIN', run: () => onResetPin(p) }]} />
            ))}
          </ul>
          {a.never_signed_in.length > neverShown.length && (
            <button onClick={() => setShowAll(true)} className="w-full border-t border-gray-100 px-4 py-2.5 text-sm font-medium text-navy hover:bg-slate-50">
              Show all {a.never_signed_in.length}
            </button>
          )}
        </div>
      )}
    </Section>
  );
}

const EVENT_TEXT: Record<ActivityEvent['type'], string> = {
  sign_in: 'signed in',
  report: 'sent a report for',
  approved: 'approved the report for',
  sent_back: 'sent back the report for',
};

function Activity({ events }: { events: ActivityEvent[] }) {
  return (
    <Section title="Recent activity">
      {events.length === 0 ? (
        <p className="px-4 py-6 text-sm text-slate-500 sm:px-5">No activity yet.</p>
      ) : (
        <ol className="divide-y divide-gray-100">
          {events.map((e, i) => (
            <li key={`${e.type}-${e.at}-${i}`} className="flex gap-3 px-4 py-2.5 text-sm sm:px-5">
              <span className="w-20 shrink-0 text-xs leading-5 text-slate-500">{ago(e.at)}</span>
              <span className="min-w-0 text-slate-700">
                <span className="font-medium text-slate-900">{e.who || 'Someone'}</span> {EVENT_TEXT[e.type]}{' '}
                {e.report_id ? (
                  <Link href={`/dashboard/reports/${e.report_id}`} className="text-navy hover:underline">{e.detail}</Link>
                ) : e.type === 'sign_in' ? (
                  e.detail && <span className="text-slate-500">({e.detail})</span>
                ) : e.detail}
              </span>
            </li>
          ))}
        </ol>
      )}
    </Section>
  );
}

// ── Page ─────────────────────────────────────────────────────────────────────

export default function SystemPage() {
  const [data, setData] = useState<SystemOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [issued, setIssued] = useState<IssuedCredentials | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    setRefreshing(true);
    try {
      const { data } = await apiClient.get<SystemOverview>('/api/admin/system');
      setData(data);
      setError(null);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const act = async (p: SystemPerson, run: () => Promise<void>) => {
    setBusyId(p.id);
    setError(null);
    setSuccess(null);
    try {
      await run();
      await load();
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusyId(null);
    }
  };

  const unlock = (p: SystemPerson) =>
    act(p, async () => {
      await apiClient.post(`/api/admin/users/${p.id}/unlock`);
      setSuccess(`${p.name} can sign in again with their current PIN.`);
    });

  const resetPin = (p: SystemPerson) => {
    if (!window.confirm(`Give ${p.name} a new one-time PIN? Their current PIN stops working.`)) return;
    act(p, async () => {
      const { data } = await apiClient.post<PinIssuedResponse>(`/api/admin/users/${p.id}/reset-pin`);
      setIssued({ name: data.name, phone: p.phone, login_code: data.login_code, initial_pin: data.initial_pin });
    });
  };

  return (
    <Page
      title="System"
      subtitle={data ? `Updated ${new Date(data.generated_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}` : undefined}
      actions={<Button variant="secondary" onClick={load} loading={refreshing}>Refresh</Button>}
    >
      {error && <ErrorAlert message={error} onClose={() => setError(null)} />}
      {success && <SuccessAlert message={success} onClose={() => setSuccess(null)} />}
      {issued && (
        <div className="mb-4">
          <CredentialsNotice credentials={issued} />
          <button onClick={() => setIssued(null)} className="mt-2 text-sm text-slate-500 hover:text-navy">Dismiss</button>
        </div>
      )}

      {loading ? (
        <LoadingSpinner />
      ) : data && (
        <div className="space-y-5">
          <Tiles data={data} />
          <Health h={data.health} />
          <div className="grid gap-5 2xl:grid-cols-[3fr_2fr]">
            <div className="min-w-0 space-y-5">
              <Pulse data={data} />
              <Adoption data={data} />
            </div>
            <div className="min-w-0 space-y-5">
              <Attention data={data} busyId={busyId} onUnlock={unlock} onResetPin={resetPin} />
              <Activity events={data.activity} />
            </div>
          </div>
        </div>
      )}
    </Page>
  );
}
