'use client';

import { useState } from 'react';

export interface IssuedCredentials {
  name: string;
  phone?: string | null;
  login_code?: string | null;
  initial_pin: string;
}

/**
 * Shows a newly issued login code + one-time PIN. The PIN is not stored
 * anywhere readable, so this is the only time it can be seen.
 */
export function CredentialsNotice({ credentials }: { credentials: IssuedCredentials }) {
  const [copied, setCopied] = useState(false);
  const text =
    `Cellytics login for ${credentials.name}\n` +
    `Login code: ${credentials.login_code ?? '(ask your administrator)'}\n` +
    `One-time PIN: ${credentials.initial_pin}\n` +
    'You will be asked to choose your own PIN when you first sign in.';

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="rounded-md border border-amber-200 bg-amber-50 p-4">
      <p className="text-sm font-semibold text-amber-900">{credentials.name}</p>
      {credentials.phone && <p className="text-xs text-amber-800">{credentials.phone}</p>}
      <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
        <dt className="text-slate-600">Login code</dt>
        <dd className="font-mono font-semibold text-navy">{credentials.login_code ?? '—'}</dd>
        <dt className="text-slate-600">One-time PIN</dt>
        <dd className="font-mono font-semibold tracking-widest text-navy">{credentials.initial_pin}</dd>
      </dl>
      <p className="mt-3 text-xs text-amber-800">
        Share these privately with the person. This PIN is shown only once; they must choose their own PIN at first sign-in.
      </p>
      <button
        type="button"
        onClick={copy}
        className="mt-3 rounded border border-amber-300 bg-white px-3 py-1 text-xs font-semibold text-amber-900 hover:bg-amber-100"
      >
        {copied ? 'Copied' : 'Copy message'}
      </button>
    </div>
  );
}
