'use client';

/**
 * Set up senior cells and their cells in one go, then hand out the logins.
 *
 * With `seniorCellId` it adds cells to that senior cell only (what a senior
 * cell leader can do); without it, it adds whole senior cells to a fellowship.
 */

import { useState } from 'react';
import { Button } from '@/components/Button';
import { ErrorAlert } from '@/components/ErrorAlert';
import { apiClient, getErrorMessage } from '@/lib/api';
import type { IssuedLogin } from '@/types/report';

const DAYS = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'];

interface CellDraft {
  key: number;
  name: string;
  leader_name: string;
  leader_phone: string;
  default_meeting_day: string;
}

interface SeniorCellDraft {
  key: number;
  name: string;
  leader_name: string;
  leader_phone: string;
  cells: CellDraft[];
}

let nextKey = 1;
const newCell = (): CellDraft => ({
  key: nextKey++,
  name: '',
  leader_name: '',
  leader_phone: '',
  default_meeting_day: 'monday',
});
const newSeniorCell = (): SeniorCellDraft => ({
  key: nextKey++,
  name: '',
  leader_name: '',
  leader_phone: '',
  cells: [newCell()],
});

const clean = (s: string) => s.trim() || null;

function AddRow({ onClick, children }: { onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-sm font-medium text-navy hover:bg-slate-100"
    >
      <span className="flex h-5 w-5 items-center justify-center rounded-full border border-navy/40 text-base leading-none">
        +
      </span>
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
      className="h-9 w-9 shrink-0 rounded-md text-slate-400 hover:bg-red-50 hover:text-red-600"
    >
      ×
    </button>
  );
}

function CellRows({ cells, onChange }: { cells: CellDraft[]; onChange: (cells: CellDraft[]) => void }) {
  const update = (key: number, patch: Partial<CellDraft>) =>
    onChange(cells.map((c) => (c.key === key ? { ...c, ...patch } : c)));

  return (
    <div className="space-y-2">
      {cells.map((cell, i) => (
        <div key={cell.key} className="flex flex-wrap items-center gap-2 sm:flex-nowrap">
          <input
            value={cell.name}
            onChange={(e) => update(cell.key, { name: e.target.value })}
            placeholder={`Cell ${i + 1} name`}
            aria-label="Cell name"
            className="min-w-0 flex-1 text-sm"
          />
          <input
            value={cell.leader_name}
            onChange={(e) => update(cell.key, { leader_name: e.target.value })}
            placeholder="Leader's name"
            aria-label="Cell leader's name"
            className="min-w-0 flex-1 text-sm"
          />
          <input
            type="tel"
            value={cell.leader_phone}
            onChange={(e) => update(cell.key, { leader_phone: e.target.value })}
            placeholder="Leader's phone"
            aria-label="Cell leader's phone"
            className="w-40 rounded-lg border-gray-300 text-sm"
          />
          <select
            value={cell.default_meeting_day}
            onChange={(e) => update(cell.key, { default_meeting_day: e.target.value })}
            aria-label="Meeting day"
            className="w-32 text-sm capitalize"
          >
            {DAYS.map((d) => (
              <option key={d} value={d}>
                {d[0].toUpperCase() + d.slice(1)}
              </option>
            ))}
          </select>
          <RemoveButton
            label="Remove this cell"
            onClick={() => onChange(cells.filter((c) => c.key !== cell.key))}
          />
        </div>
      ))}
      <AddRow onClick={() => onChange([...cells, newCell()])}>Add a cell</AddRow>
    </div>
  );
}

export function IssuedLogins({ logins, onDone }: { logins: IssuedLogin[]; onDone: () => void }) {
  const [copied, setCopied] = useState<string | null>(null);

  const message = (l: IssuedLogin) =>
    `Cellytics login for ${l.unit_name} (${l.unit_type === 'cell' ? 'cell' : 'senior cell'})\n` +
    `Login code: ${l.login_code}\n` +
    (l.initial_pin ? `One-time PIN: ${l.initial_pin}\nYou will choose your own PIN when you first sign in.` : '');

  const copy = async (id: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(id);
      setTimeout(() => setCopied(null), 2000);
    } catch {
      setCopied(null);
    }
  };

  const downloadCsv = () => {
    const esc = (v: string | null) => `"${(v ?? '').replace(/"/g, '""')}"`;
    const rows = [
      ['Type', 'Unit', 'Under', 'Leader', 'Phone', 'Login code', 'One-time PIN'],
      ...logins.map((l) => [
        l.unit_type === 'cell' ? 'Cell' : 'Senior cell',
        l.unit_name,
        l.parent_name,
        l.leader_name,
        l.leader_phone,
        l.login_code,
        l.initial_pin,
      ]),
    ];
    const blob = new Blob([rows.map((r) => r.map(esc).join(',')).join('\n')], { type: 'text/csv' });
    const href = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = href;
    a.download = 'cellytics-logins.csv';
    a.click();
    URL.revokeObjectURL(href);
  };

  return (
    <div className="space-y-4">
      <div className="rounded-md border border-gold/40 bg-gold/10 px-4 py-3 text-sm text-navy">
        These one-time PINs are shown only now. Send each leader their own login privately, or download the list
        before you close this.
      </div>
      <div className="overflow-x-auto rounded-lg border border-gray-200">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-4 py-2 font-medium">Unit</th>
              <th className="px-3 py-2 font-medium">Leader</th>
              <th className="px-3 py-2 font-medium">Code</th>
              <th className="px-3 py-2 font-medium">PIN</th>
              <th className="px-4 py-2" />
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {logins.map((l) => {
              const phone = (l.leader_phone || '').replace(/\D/g, '');
              return (
                <tr key={l.unit_id}>
                  <td className="px-4 py-2">
                    <p className="font-medium text-navy">{l.unit_name}</p>
                    <p className="text-xs text-slate-500">
                      {l.unit_type === 'cell' ? 'Cell' : 'Senior cell'} · {l.parent_name}
                    </p>
                  </td>
                  <td className="px-3 py-2">
                    {l.leader_name || <span className="text-slate-400">Not set</span>}
                    {l.leader_phone && <p className="text-xs tabular-nums text-slate-500">{l.leader_phone}</p>}
                  </td>
                  <td className="px-3 py-2 font-mono font-semibold text-navy">{l.login_code}</td>
                  <td className="px-3 py-2 font-mono tracking-widest text-navy">{l.initial_pin || '—'}</td>
                  <td className="whitespace-nowrap px-4 py-2 text-right">
                    <button
                      type="button"
                      onClick={() => copy(l.unit_id, message(l))}
                      className="rounded px-2 py-1 text-xs font-medium text-navy hover:bg-slate-100"
                    >
                      {copied === l.unit_id ? 'Copied' : 'Copy'}
                    </button>
                    {phone && l.initial_pin && (
                      <a
                        href={`https://wa.me/${phone}?text=${encodeURIComponent(message(l))}`}
                        target="_blank"
                        rel="noreferrer"
                        className="rounded px-2 py-1 text-xs font-medium text-navy hover:bg-slate-100"
                      >
                        WhatsApp
                      </a>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button variant="secondary" onClick={downloadCsv}>
          Download list (CSV)
        </Button>
        <Button onClick={onDone}>Done</Button>
      </div>
    </div>
  );
}

export function StructureBuilder({
  fellowshipId,
  seniorCellId,
  onCreated,
  onCancel,
}: {
  fellowshipId: string;
  seniorCellId?: string;
  onCreated: () => void;
  onCancel: () => void;
}) {
  const [seniorCells, setSeniorCells] = useState<SeniorCellDraft[]>([newSeniorCell()]);
  const [cells, setCells] = useState<CellDraft[]>([newCell()]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [issued, setIssued] = useState<IssuedLogin[] | null>(null);

  const updateSc = (key: number, patch: Partial<SeniorCellDraft>) =>
    setSeniorCells((list) => list.map((s) => (s.key === key ? { ...s, ...patch } : s)));

  const cellPayload = (list: CellDraft[]) =>
    list
      .filter((c) => c.name.trim())
      .map((c) => ({
        name: c.name.trim(),
        leader_name: clean(c.leader_name),
        leader_phone: clean(c.leader_phone),
        default_meeting_day: c.default_meeting_day,
      }));

  const submit = async () => {
    const senior_cells = seniorCellId
      ? [{ id: seniorCellId, cells: cellPayload(cells) }]
      : seniorCells
          .filter((s) => s.name.trim())
          .map((s) => ({
            name: s.name.trim(),
            leader_name: clean(s.leader_name),
            leader_phone: clean(s.leader_phone),
            cells: cellPayload(s.cells),
          }));

    if (senior_cells.length === 0 || (seniorCellId && senior_cells[0].cells.length === 0)) {
      setError(seniorCellId ? 'Name at least one cell.' : 'Name at least one senior cell.');
      return;
    }

    setSaving(true);
    setError(null);
    try {
      const { data } = await apiClient.post<IssuedLogin[]>('/api/admin/structure', {
        fellowship_id: fellowshipId,
        senior_cells,
      });
      setIssued(data);
      onCreated();
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  if (issued) return <IssuedLogins logins={issued} onDone={onCancel} />;

  return (
    <div className="space-y-4">
      {error && <ErrorAlert message={error} onClose={() => setError(null)} />}

      {seniorCellId ? (
        <CellRows cells={cells} onChange={setCells} />
      ) : (
        <>
          {seniorCells.map((sc, i) => (
            <fieldset key={sc.key} className="rounded-lg border border-gray-200 p-4">
              <legend className="px-1 text-xs font-medium uppercase tracking-wide text-slate-500">
                Senior cell {i + 1}
              </legend>
              <div className="flex flex-wrap items-center gap-2 sm:flex-nowrap">
                <input
                  value={sc.name}
                  onChange={(e) => updateSc(sc.key, { name: e.target.value })}
                  placeholder="Senior cell name"
                  aria-label="Senior cell name"
                  className="min-w-0 flex-1 text-sm font-medium"
                />
                <input
                  value={sc.leader_name}
                  onChange={(e) => updateSc(sc.key, { leader_name: e.target.value })}
                  placeholder="Leader's name"
                  aria-label="Senior cell leader's name"
                  className="min-w-0 flex-1 text-sm"
                />
                <input
                  type="tel"
                  value={sc.leader_phone}
                  onChange={(e) => updateSc(sc.key, { leader_phone: e.target.value })}
                  placeholder="Leader's phone"
                  aria-label="Senior cell leader's phone"
                  className="w-40 rounded-lg border-gray-300 text-sm"
                />
                {seniorCells.length > 1 && (
                  <RemoveButton
                    label="Remove this senior cell"
                    onClick={() => setSeniorCells((list) => list.filter((s) => s.key !== sc.key))}
                  />
                )}
              </div>
              <div className="mt-3 border-l-2 border-slate-100 pl-4">
                <CellRows cells={sc.cells} onChange={(next) => updateSc(sc.key, { cells: next })} />
              </div>
            </fieldset>
          ))}
          <AddRow onClick={() => setSeniorCells((list) => [...list, newSeniorCell()])}>Add a senior cell</AddRow>
        </>
      )}

      <p className="text-xs text-slate-500">
        Leaders with a phone number get an account and a one-time PIN. You can add a leader later from Users.
      </p>
      <div className="flex gap-2">
        <Button onClick={submit} loading={saving}>
          Create and issue logins
        </Button>
        <Button variant="secondary" onClick={onCancel} disabled={saving}>
          Cancel
        </Button>
      </div>
    </div>
  );
}
