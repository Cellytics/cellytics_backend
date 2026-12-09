'use client';

import { useState } from 'react';
import { useAuth } from '@/context/AuthContext';
import { PlusIcon } from '@/components/leader/icons';
import { ScreenHeader } from '@/components/leader/ScreenHeader';
import { apiClient, getErrorMessage } from '@/lib/api';
import { useCached, type Member } from '@/lib/leader';

const inputClass =
  'w-full rounded-xl border border-gray-200 bg-slate-50 px-3 py-2.5 text-[16px] focus:border-navy focus:bg-white focus:ring-0';

interface Row {
  name: string;
  phone: string;
}

export default function MembersPage() {
  const { user } = useAuth();
  const url = user?.cell_id ? `/api/cells/${user.cell_id}/members` : null;
  const { data: members, setData, error: loadError, isStale } = useCached<Member[]>(url);
  const [rows, setRows] = useState<Row[]>([]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const saveNew = async () => {
    const toAdd = rows.filter((r) => r.name.trim());
    if (!url || toAdd.length === 0) return;
    setSaving(true);
    setError(null);
    const added: Member[] = [];
    try {
      for (const r of toAdd) {
        const { data } = await apiClient.post<Member>(url, { name: r.name.trim(), phone: r.phone.trim() || null });
        added.push(data);
      }
      setRows([]);
    } catch (err) {
      setError(getErrorMessage(err));
      // Keep only the rows that did not go through.
      setRows(rows.slice(added.length));
    } finally {
      if (added.length) {
        setData([...(members ?? []), ...added].sort((a, b) => a.name.localeCompare(b.name)));
      }
      setSaving(false);
    }
  };

  const remove = async (m: Member) => {
    if (!url || !window.confirm(`Remove ${m.name} from the cell list?`)) return;
    try {
      await apiClient.delete(`${url}/${m.id}`);
      setData((members ?? []).filter((x) => x.id !== m.id));
    } catch (err) {
      setError(getErrorMessage(err));
    }
  };

  const list = members ?? [];

  return (
    <div>
      <ScreenHeader title="Members" />
      <div className="space-y-4 px-4">
        <p className="text-sm text-slate-500">
          {list.length} member{list.length === 1 ? '' : 's'} in {user?.cell_name}
          {isStale ? ' (last saved list)' : ''}
        </p>

        <section className="space-y-2 rounded-2xl bg-white p-4">
          {rows.map((r, i) => (
            <div key={i} className="space-y-2 rounded-xl border border-gray-100 p-3">
              <div className="flex gap-2">
                <input
                  value={r.name}
                  onChange={(e) => setRows(rows.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))}
                  placeholder="Full name"
                  aria-label="Full name"
                  className={inputClass}
                  autoFocus={i === rows.length - 1}
                />
                <button
                  type="button"
                  onClick={() => setRows(rows.filter((_, j) => j !== i))}
                  aria-label="Remove row"
                  className="h-11 w-11 shrink-0 rounded-xl text-xl text-slate-400"
                >
                  ×
                </button>
              </div>
              <input
                type="tel"
                value={r.phone}
                onChange={(e) => setRows(rows.map((x, j) => (j === i ? { ...x, phone: e.target.value } : x)))}
                placeholder="Phone (optional)"
                aria-label="Phone"
                className={inputClass}
              />
            </div>
          ))}
          <button
            type="button"
            onClick={() => setRows([...rows, { name: '', phone: '' }])}
            className="flex w-full items-center justify-center gap-1.5 rounded-xl border border-dashed border-navy/30 py-2.5 text-sm font-semibold text-navy"
          >
            <PlusIcon /> Add a member
          </button>
          {rows.some((r) => r.name.trim()) && (
            <button
              onClick={saveNew}
              disabled={saving}
              className="w-full rounded-xl bg-navy py-3 text-sm font-semibold text-white disabled:opacity-60"
            >
              {saving ? 'Saving…' : 'Save'}
            </button>
          )}
          {error && <p className="text-sm text-red-700">{error}</p>}
        </section>

        {list.length > 0 && (
          <ul className="divide-y divide-gray-100 rounded-2xl bg-white">
            {list.map((m) => (
              <li key={m.id} className="flex items-center gap-3 px-4 py-3">
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-slate-100 text-sm font-semibold text-navy">
                  {m.name.charAt(0).toUpperCase()}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-slate-900">{m.name}</p>
                  {m.phone && (
                    <a href={`tel:${m.phone}`} className="text-xs tabular-nums text-slate-500">
                      {m.phone}
                    </a>
                  )}
                </div>
                <button onClick={() => remove(m)} className="text-xs font-medium text-slate-400">
                  Remove
                </button>
              </li>
            ))}
          </ul>
        )}
        {!members && loadError && <p className="text-center text-sm text-slate-500">{loadError}</p>}
      </div>
    </div>
  );
}
