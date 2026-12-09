'use client';

import { useState, type FormEvent } from 'react';
import { Button } from '@/components/Button';
import { ErrorAlert } from '@/components/ErrorAlert';
import { useAuth } from '@/context/AuthContext';
import { isWeakPin } from '@/utils/pin';

const inputClass = {
  dashboard:
    'w-full rounded-lg border border-gray-300 px-4 py-2 tracking-[0.4em] outline-none focus:border-transparent focus:ring-2 focus:ring-gold disabled:bg-gray-100',
  leader:
    'w-full rounded-xl border border-gray-300 bg-white px-4 py-3.5 text-lg tracking-[0.5em] outline-none focus:border-navy focus:ring-2 focus:ring-gold/60 disabled:bg-gray-100',
};

/**
 * Choose a first PIN after a one-time PIN, or change an existing one.
 * Used by the dashboard and by the leader app, each in its own style.
 */
export function PinChangeForm({
  variant,
  onDone,
  onSignOut,
}: {
  variant: 'dashboard' | 'leader';
  onDone: () => void;
  onSignOut: () => void;
}) {
  const { mustChangePin, changePin } = useAuth();
  const [currentPin, setCurrentPin] = useState('');
  const [newPin, setNewPin] = useState('');
  const [confirmPin, setConfirmPin] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const digits = (value: string) => value.replace(/\D/g, '').slice(0, 6);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    if (!/^\d{6}$/.test(currentPin) || !/^\d{6}$/.test(newPin)) {
      setError('PINs must be exactly 6 digits.');
      return;
    }
    if (newPin !== confirmPin) {
      setError('The new PINs do not match.');
      return;
    }
    if (newPin === currentPin) {
      setError('Choose a PIN that is different from your current one.');
      return;
    }
    if (isWeakPin(newPin)) {
      setError('That PIN is too easy to guess. Avoid repeated or sequential digits.');
      return;
    }

    setSaving(true);
    try {
      await changePin(currentPin, newPin);
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not change PIN.');
    } finally {
      setSaving(false);
    }
  };

  const field = (id: string, label: string, value: string, set: (v: string) => void, hint?: string) => (
    <div>
      <label htmlFor={id} className="mb-1 block text-sm font-medium text-gray-700">
        {label}
      </label>
      <input
        id={id}
        type="password"
        inputMode="numeric"
        autoComplete={id === 'current' ? 'current-password' : 'new-password'}
        value={value}
        onChange={(e) => set(digits(e.target.value))}
        disabled={saving}
        className={inputClass[variant]}
      />
      {hint && <p className="mt-1 text-xs text-gray-500">{hint}</p>}
    </div>
  );

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      {error && <ErrorAlert message={error} onClose={() => setError(null)} />}
      {field('current', mustChangePin ? 'One-time PIN' : 'Current PIN', currentPin, setCurrentPin)}
      {field('new', 'New PIN', newPin, setNewPin, '6 digits. Avoid 123456, 111111 and similar.')}
      {field('confirm', 'Confirm new PIN', confirmPin, setConfirmPin)}

      {variant === 'leader' ? (
        <button
          type="submit"
          disabled={saving}
          className="w-full rounded-xl bg-navy py-3.5 text-base font-semibold text-white disabled:opacity-60"
        >
          {saving ? 'Saving…' : 'Save PIN'}
        </button>
      ) : (
        <Button type="submit" fullWidth loading={saving} disabled={saving}>
          Save PIN
        </Button>
      )}
      <button type="button" onClick={onSignOut} className="w-full py-2 text-center text-sm text-gray-600 hover:text-navy">
        Sign out
      </button>
    </form>
  );
}
