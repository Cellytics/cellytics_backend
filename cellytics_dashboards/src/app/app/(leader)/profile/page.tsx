'use client';

import { useRef, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useAuth } from '@/context/AuthContext';
import { CameraIcon } from '@/components/leader/icons';
import { ScreenHeader } from '@/components/leader/ScreenHeader';
import { apiClient, getErrorMessage, mediaUrl } from '@/lib/api';
import { shrink } from '@/lib/photos';
import { DEFAULT_CURRENCY } from '@/utils/format';
import type { User } from '@/types/auth';

const CURRENCIES: [string, string][] = [
  ['XAF', 'CFA franc (Central Africa)'],
  ['XOF', 'CFA franc (West Africa)'],
  ['NGN', 'Nigerian naira'],
  ['GHS', 'Ghanaian cedi'],
  ['USD', 'US dollar'],
  ['EUR', 'Euro'],
  ['GBP', 'British pound'],
];

const inputClass =
  'mt-1 w-full rounded-xl border border-gray-200 bg-slate-50 px-3 py-2.5 text-[16px] focus:border-navy focus:bg-white focus:ring-0';

export default function ProfilePage() {
  const { user, updateUser, logout } = useAuth();
  const router = useRouter();
  const fileInput = useRef<HTMLInputElement>(null);
  const [name, setName] = useState(user?.name ?? '');
  const [phone, setPhone] = useState(user?.phone ?? '');
  const [email, setEmail] = useState(user?.email ?? '');
  const [currency, setCurrency] = useState(user?.preferred_currency || DEFAULT_CURRENCY);
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  if (!user) return null;
  const initials = user.name.split(/\s+/).map((p) => p[0]).slice(0, 2).join('').toUpperCase();

  const changePhoto = async (file: File | undefined) => {
    if (!file) return;
    setUploading(true);
    setMessage(null);
    try {
      const blob = await (await fetch(await shrink(file))).blob();
      const form = new FormData();
      form.append('file', blob, 'profile.jpg');
      const { data: uploaded } = await apiClient.post<{ url: string }>('/api/uploads/photo', form, { timeout: 120_000 });
      const { data } = await apiClient.patch<User>('/api/users/me', { photo_url: uploaded.url });
      updateUser({ ...user, ...data });
    } catch (err) {
      setMessage({ ok: false, text: getErrorMessage(err) });
    } finally {
      setUploading(false);
    }
  };

  const save = async () => {
    setSaving(true);
    setMessage(null);
    try {
      const changes: Record<string, string> = {};
      if (name.trim() !== user.name) changes.name = name.trim();
      if (phone.trim() !== user.phone) changes.phone = phone.trim();
      if (email.trim() !== (user.email ?? '')) changes.email = email.trim();
      const { data } = Object.keys(changes).length
        ? await apiClient.patch<User>('/api/users/me', changes)
        : { data: user };
      let preferred_currency = data.preferred_currency;
      if (currency !== (user.preferred_currency || DEFAULT_CURRENCY)) {
        await apiClient.put('/api/users/me/settings', { preferred_currency: currency });
        preferred_currency = currency;
      }
      updateUser({ ...user, ...data, preferred_currency });
      setMessage({ ok: true, text: 'Saved.' });
    } catch (err) {
      setMessage({ ok: false, text: getErrorMessage(err) });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div>
      <ScreenHeader title="Profile" />
      <div className="space-y-4 px-4">
        <section className="flex items-center gap-4 rounded-2xl bg-white p-4">
          <button
            type="button"
            onClick={() => fileInput.current?.click()}
            className="relative h-20 w-20 shrink-0 overflow-hidden rounded-full bg-navy text-2xl font-semibold text-gold"
            aria-label="Change photo"
            disabled={uploading}
          >
            {user.photo_url ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={mediaUrl(user.photo_url)} alt="" className="h-full w-full object-cover" />
            ) : (
              <span className="font-serif">{initials}</span>
            )}
            <span className="absolute inset-x-0 bottom-0 flex justify-center bg-black/45 py-0.5 text-white">
              {uploading ? <span className="text-[10px]">…</span> : <CameraIcon />}
            </span>
          </button>
          <input
            ref={fileInput}
            type="file"
            accept="image/*"
            hidden
            onChange={(e) => {
              changePhoto(e.target.files?.[0]);
              e.target.value = '';
            }}
          />
          <div className="min-w-0">
            <p className="truncate font-serif text-xl text-navy">{user.name}</p>
            <p className="text-sm text-slate-500">Cell leader · {user.cell_name}</p>
            {user.code && <p className="font-mono text-xs text-slate-500">Login code {user.code}</p>}
          </div>
        </section>

        <section className="space-y-3 rounded-2xl bg-white p-4">
          <label className="block text-xs text-slate-600">
            Full name
            <input value={name} onChange={(e) => setName(e.target.value)} className={inputClass} autoComplete="name" />
          </label>
          <label className="block text-xs text-slate-600">
            Phone
            <input type="tel" value={phone} onChange={(e) => setPhone(e.target.value)} className={inputClass} autoComplete="tel" />
          </label>
          <label className="block text-xs text-slate-600">
            Email (optional)
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} className={inputClass} autoComplete="email" />
          </label>
          <label className="block text-xs text-slate-600">
            Currency for giving
            <select value={currency} onChange={(e) => setCurrency(e.target.value)} className={inputClass}>
              {CURRENCIES.map(([code, label]) => (
                <option key={code} value={code}>
                  {code} · {label}
                </option>
              ))}
            </select>
          </label>
          {message && (
            <p role="status" className={`text-sm ${message.ok ? 'text-emerald-700' : 'text-red-700'}`}>
              {message.text}
            </p>
          )}
          <button
            onClick={save}
            disabled={saving || !name.trim()}
            className="w-full rounded-xl bg-navy py-3 text-sm font-semibold text-white disabled:opacity-60"
          >
            {saving ? 'Saving…' : 'Save changes'}
          </button>
        </section>

        <section className="divide-y divide-gray-100 rounded-2xl bg-white">
          <Link href="/app/pin" className="block px-4 py-3.5 text-sm font-medium text-navy">
            Change PIN
          </Link>
          <Link href="/app/alerts" className="block px-4 py-3.5 text-sm font-medium text-navy">
            Messages
          </Link>
          <button
            onClick={() => {
              logout();
              router.replace('/app/login');
            }}
            className="block w-full px-4 py-3.5 text-left text-sm font-medium text-red-700"
          >
            Sign out
          </button>
        </section>
      </div>
    </div>
  );
}
